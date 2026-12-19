package events

import (
	"crypto/rand"
	"encoding/hex"
	"errors"
	"net/http"
	"strings"

	"opal-api/internal/platform/apperror"
	"opal-api/internal/platform/httpx"
	"opal-api/internal/platform/messaging"
	"opal-api/internal/platform/observability"
	"opal-api/internal/platform/playback"
	"opal-api/internal/platform/tenant"
)

// Module owns the tenant-scoped /v1/events HTTP routes.
type Module struct {
	store     Store
	urls      playback.URLProvider
	publisher messaging.Publisher
	metrics   *observability.Metrics
	protect   func(http.HandlerFunc) http.HandlerFunc
}

// NewModule constructs an events module.
func NewModule(
	store Store,
	urls playback.URLProvider,
	publisher messaging.Publisher,
	metrics *observability.Metrics,
	protect func(http.HandlerFunc) http.HandlerFunc,
) *Module {
	if protect == nil {
		protect = func(h http.HandlerFunc) http.HandlerFunc { return h }
	}
	return &Module{
		store:     store,
		urls:      urls,
		publisher: publisher,
		metrics:   metrics,
		protect:   protect,
	}
}

func (m *Module) RegisterRoutes(mux *http.ServeMux) {
	mux.HandleFunc("POST /v1/events", m.protect(m.handleCreate))
	mux.HandleFunc("GET /v1/events", m.protect(m.handleList))
	mux.HandleFunc("GET /v1/events/{id}", m.protect(m.handleGet))
	mux.HandleFunc("POST /v1/events/{id}/end", m.protect(m.handleEnd))
}

type createRequest struct {
	Title          string         `json:"title"`
	IngestProtocol IngestProtocol `json:"ingestProtocol"`
	PlaybackMode   PlaybackMode   `json:"playbackMode"`
}

func (m *Module) handleCreate(w http.ResponseWriter, r *http.Request) {
	principal, ok := tenant.FromContext(r.Context())
	if !ok || principal.TenantID == "" {
		httpx.WriteError(w, r, apperror.Unauthorized("missing tenant context"))
		return
	}

	var req createRequest
	if err := httpx.DecodeJSON(r, &req); err != nil {
		httpx.WriteError(w, r, apperror.BadRequest("invalid_json", "invalid JSON body"))
		return
	}

	req.Title = strings.TrimSpace(req.Title)
	if req.Title == "" {
		httpx.WriteError(w, r, apperror.BadRequest("title_required", "title is required"))
		return
	}
	if req.IngestProtocol == "" {
		req.IngestProtocol = ProtocolRTMP
	}
	if !req.IngestProtocol.IsValid() {
		httpx.WriteError(w, r, apperror.BadRequest("invalid_protocol", "unsupported ingestProtocol"))
		return
	}
	if req.PlaybackMode == "" {
		if req.IngestProtocol == ProtocolWHIP {
			req.PlaybackMode = PlaybackDual
		} else {
			req.PlaybackMode = PlaybackHLS
		}
	}
	if !req.PlaybackMode.IsValid() {
		httpx.WriteError(w, r, apperror.BadRequest("invalid_playback_mode", "unsupported playbackMode"))
		return
	}

	ev := Event{
		ID:             "evt_" + randomHex(8),
		TenantID:       principal.TenantID,
		Title:          req.Title,
		Status:         StatusScheduled,
		StreamKey:      "sk_" + randomHex(12),
		IngestProtocol: req.IngestProtocol,
		PlaybackMode:   req.PlaybackMode,
	}

	created, err := m.store.Create(r.Context(), ev)
	if err != nil {
		httpx.WriteError(w, r, apperror.Internal("failed to create event"))
		return
	}

	m.publish(r, "events.created", created.TenantID, map[string]any{
		"eventId":        created.ID,
		"ingestProtocol": created.IngestProtocol,
		"playbackMode":   created.PlaybackMode,
	})

	httpx.WriteJSON(w, http.StatusCreated, m.toResponse(created))
}

func (m *Module) handleList(w http.ResponseWriter, r *http.Request) {
	principal, ok := tenant.FromContext(r.Context())
	if !ok || principal.TenantID == "" {
		httpx.WriteError(w, r, apperror.Unauthorized("missing tenant context"))
		return
	}

	items, err := m.store.List(r.Context(), principal.TenantID)
	if err != nil {
		httpx.WriteError(w, r, apperror.Internal("failed to list events"))
		return
	}

	resp := make([]Response, 0, len(items))
	for _, ev := range items {
		resp = append(resp, m.toResponse(ev))
	}
	httpx.WriteJSON(w, http.StatusOK, map[string]any{"items": resp})
}

func (m *Module) handleGet(w http.ResponseWriter, r *http.Request) {
	principal, ok := tenant.FromContext(r.Context())
	if !ok || principal.TenantID == "" {
		httpx.WriteError(w, r, apperror.Unauthorized("missing tenant context"))
		return
	}

	ev, err := m.store.Get(r.Context(), principal.TenantID, r.PathValue("id"))
	if errors.Is(err, ErrNotFound) {
		httpx.WriteError(w, r, apperror.NotFound("event not found"))
		return
	}
	if err != nil {
		httpx.WriteError(w, r, apperror.Internal("failed to load event"))
		return
	}

	httpx.WriteJSON(w, http.StatusOK, m.toResponse(ev))
}

func (m *Module) handleEnd(w http.ResponseWriter, r *http.Request) {
	principal, ok := tenant.FromContext(r.Context())
	if !ok || principal.TenantID == "" {
		httpx.WriteError(w, r, apperror.Unauthorized("missing tenant context"))
		return
	}

	ev, err := m.store.End(r.Context(), principal.TenantID, r.PathValue("id"))
	if errors.Is(err, ErrNotFound) {
		httpx.WriteError(w, r, apperror.NotFound("event not found"))
		return
	}
	if err != nil {
		httpx.WriteError(w, r, apperror.Internal("failed to end event"))
		return
	}

	m.publish(r, "events.ended", ev.TenantID, map[string]any{"eventId": ev.ID})
	httpx.WriteJSON(w, http.StatusOK, m.toResponse(ev))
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

func (m *Module) toResponse(ev Event) Response {
	return Response{
		Event: ev,
		URLs: m.urls.Resolve(playback.StreamInput{
			StreamKey:      ev.StreamKey,
			IngestProtocol: string(ev.IngestProtocol),
			PlaybackMode:   string(ev.PlaybackMode),
		}),
	}
}

func randomHex(n int) string {
	b := make([]byte, n)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return hex.EncodeToString(b)
}
