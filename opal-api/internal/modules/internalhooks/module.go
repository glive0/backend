package internalhooks

import (
	"errors"
	"log/slog"
	"net/http"
	"strings"

	"opal-api/internal/modules/events"
	"opal-api/internal/platform/apperror"
	"opal-api/internal/platform/httpx"
	"opal-api/internal/platform/messaging"
	"opal-api/internal/platform/observability"
)

// Module owns internal infra & hls-agent routes (/internal/*).
// Keep these routes ClusterIP-only + NetworkPolicy protected in Kubernetes.
type Module struct {
	events    events.Store
	publisher messaging.Publisher
	metrics   *observability.Metrics
	hookToken string
	logger    *slog.Logger
}

// NewModule constructs an internalhooks module.
func NewModule(eventStore events.Store, publisher messaging.Publisher, metrics *observability.Metrics, hookToken string, logger *slog.Logger) *Module {
	if logger == nil {
		logger = slog.Default()
	}
	return &Module{
		events:    eventStore,
		publisher: publisher,
		metrics:   metrics,
		hookToken: hookToken,
		logger:    logger,
	}
}

func (m *Module) RegisterRoutes(mux *http.ServeMux) {
	mux.HandleFunc("POST /internal/hooks/srs", httpx.RequireBearer(m.hookToken, m.handleSRSHook))
	mux.HandleFunc("POST /internal/hooks/mediamtx/auth", httpx.RequireBearer(m.hookToken, m.handleMediaMTXAuth))
	mux.HandleFunc("POST /internal/hooks/mediamtx/ready", httpx.RequireBearer(m.hookToken, m.handleMediaMTXReady))
	mux.HandleFunc("POST /internal/streams/{streamKey}/state", httpx.RequireBearer(m.hookToken, m.handleStreamState))
}

type srsHookPayload struct {
	Action   string `json:"action"`
	ClientID string `json:"client_id"`
	Stream   string `json:"stream"`
	App      string `json:"app"`
}

func (m *Module) handleSRSHook(w http.ResponseWriter, r *http.Request) {
	var p srsHookPayload
	if err := httpx.DecodeJSON(r, &p); err != nil {
		httpx.WriteJSON(w, http.StatusBadRequest, map[string]any{"code": 1, "error": "invalid payload"})
		return
	}

	streamKey := strings.TrimSpace(p.Stream)
	if streamKey == "" {
		httpx.WriteJSON(w, http.StatusForbidden, map[string]any{"code": 1, "error": "missing stream key"})
		return
	}

	switch p.Action {
	case "on_publish":
		ev, err := m.events.MarkLive(r.Context(), streamKey, p.ClientID)
		if err != nil {
			m.logger.Warn("srs_publish_denied", "streamKey", streamKey, "err", err)
			httpx.WriteJSON(w, http.StatusForbidden, map[string]any{"code": 1, "error": err.Error()})
			return
		}
		m.publish(r, "events.live", ev.TenantID, map[string]any{"eventId": ev.ID, "epoch": ev.Epoch, "source": "srs"})
		httpx.WriteJSON(w, http.StatusOK, map[string]any{"code": 0})
	case "on_unpublish":
		if ev, err := m.events.MarkReconnecting(r.Context(), streamKey); err == nil {
			m.publish(r, "events.reconnecting", ev.TenantID, map[string]any{"eventId": ev.ID, "source": "srs"})
		}
		httpx.WriteJSON(w, http.StatusOK, map[string]any{"code": 0})
	default:
		httpx.WriteJSON(w, http.StatusOK, map[string]any{"code": 0})
	}
}

type mediaMTXAuthPayload struct {
	Action   string `json:"action"` // publish | read | api | metrics
	Path     string `json:"path"`
	Protocol string `json:"protocol"`
	Query    string `json:"query"`
}

func (m *Module) handleMediaMTXAuth(w http.ResponseWriter, r *http.Request) {
	var p mediaMTXAuthPayload
	if err := httpx.DecodeJSON(r, &p); err != nil {
		httpx.WriteError(w, r, apperror.BadRequest("invalid_json", "invalid payload"))
		return
	}

	if p.Action != "publish" {
		httpx.WriteJSON(w, http.StatusOK, map[string]string{"status": "ok"})
		return
	}

	streamKey := extractStreamKey(p.Path)
	ev, err := m.events.GetByStreamKey(r.Context(), streamKey)
	if err != nil || ev.Status == events.StatusEnded {
		httpx.WriteError(w, r, apperror.Unauthorized("publish denied"))
		return
	}
	httpx.WriteJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

type mediaMTXReadyPayload struct {
	Path   string `json:"path"`
	Ready  bool   `json:"ready"`
	Source string `json:"source,omitempty"`
}

func (m *Module) handleMediaMTXReady(w http.ResponseWriter, r *http.Request) {
	var p mediaMTXReadyPayload
	if err := httpx.DecodeJSON(r, &p); err != nil {
		httpx.WriteError(w, r, apperror.BadRequest("invalid_json", "invalid payload"))
		return
	}

	streamKey := extractStreamKey(p.Path)
	if p.Ready {
		ev, err := m.events.MarkLive(r.Context(), streamKey, p.Source)
		if err != nil && !errors.Is(err, events.ErrNotFound) {
			httpx.WriteError(w, r, apperror.Conflict("event_ended", err.Error()))
			return
		}
		if err == nil {
			m.publish(r, "events.live", ev.TenantID, map[string]any{"eventId": ev.ID, "epoch": ev.Epoch, "source": "mediamtx"})
		}
	} else {
		if ev, err := m.events.MarkReconnecting(r.Context(), streamKey); err == nil {
			m.publish(r, "events.reconnecting", ev.TenantID, map[string]any{"eventId": ev.ID, "source": "mediamtx"})
		}
	}
	httpx.WriteJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func (m *Module) handleStreamState(w http.ResponseWriter, r *http.Request) {
	streamKey := r.PathValue("streamKey")
	var upd events.StreamStateUpdate
	if err := httpx.DecodeJSON(r, &upd); err != nil {
		httpx.WriteError(w, r, apperror.BadRequest("invalid_json", "invalid payload"))
		return
	}

	ev, err := m.events.UpdateStreamState(r.Context(), streamKey, upd)
	if errors.Is(err, events.ErrNotFound) {
		httpx.WriteError(w, r, apperror.NotFound("stream not found"))
		return
	}
	if err != nil {
		httpx.WriteError(w, r, apperror.Internal("failed to update state"))
		return
	}

	m.publish(r, "stream.state_updated", ev.TenantID, map[string]any{
		"eventId":     ev.ID,
		"hlsSeq":      ev.HLSSeq,
		"lastSegment": ev.LastSegment,
	})

	httpx.WriteJSON(w, http.StatusOK, map[string]any{
		"eventId":     ev.ID,
		"status":      ev.Status,
		"epoch":       ev.Epoch,
		"hlsSeq":      ev.HLSSeq,
		"lastSegment": ev.LastSegment,
	})
}

func (m *Module) publish(r *http.Request, eventType, tenantID string, payload any) {
	if m.publisher == nil {
		return
	}
	env := messaging.NewEnvelope(eventType, tenantID, observability.RequestID(r.Context()), payload)
	if err := m.publisher.Publish(r.Context(), "opal."+eventType, env); err == nil && m.metrics != nil {
		m.metrics.IncEventsPublished()
	}
}

func extractStreamKey(path string) string {
	path = strings.Trim(strings.TrimSpace(path), "/")
	if idx := strings.LastIndex(path, "/"); idx >= 0 {
		return path[idx+1:]
	}
	return path
}
