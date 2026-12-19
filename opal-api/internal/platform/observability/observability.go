package observability

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"log/slog"
	"net/http"
	"runtime/debug"
	"sort"
	"sync"
	"sync/atomic"
	"time"

	"opal-api/internal/platform/apperror"
	"opal-api/internal/platform/tenant"
)

type reqIDKey struct{}

// RequestID returns the correlation ID attached to ctx, if any.
func RequestID(ctx context.Context) string {
	id, _ := ctx.Value(reqIDKey{}).(string)
	return id
}

// Metrics collects lightweight Prometheus-compatible service metrics (zero external deps).
type Metrics struct {
	inFlight   atomic.Int64
	panics     atomic.Uint64
	eventsPub  atomic.Uint64
	mu         sync.Mutex
	reqCount   map[string]uint64
	reqDurMS   map[string]float64
	reqDurHits map[string]uint64
}

func NewMetrics() *Metrics {
	return &Metrics{
		reqCount:   make(map[string]uint64),
		reqDurMS:   make(map[string]float64),
		reqDurHits: make(map[string]uint64),
	}
}

func (m *Metrics) IncEventsPublished() {
	m.eventsPub.Add(1)
}

func (m *Metrics) recordRequest(method, path string, status int, dur time.Duration) {
	key := fmt.Sprintf(`method="%s",path="%s",status="%d"`, method, path, status)
	dkey := fmt.Sprintf(`method="%s",path="%s"`, method, path)
	m.mu.Lock()
	defer m.mu.Unlock()
	m.reqCount[key]++
	m.reqDurMS[dkey] += float64(dur.Microseconds()) / 1000.0
	m.reqDurHits[dkey]++
}

// ServeMetrics writes Prometheus text exposition format on GET /metrics.
func (m *Metrics) ServeMetrics(w http.ResponseWriter, _ *http.Request) {
	w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
	_, _ = fmt.Fprintf(w, "# HELP opal_api_in_flight_requests Current in-flight HTTP requests.\n")
	_, _ = fmt.Fprintf(w, "# TYPE opal_api_in_flight_requests gauge\n")
	_, _ = fmt.Fprintf(w, "opal_api_in_flight_requests %d\n", m.inFlight.Load())

	_, _ = fmt.Fprintf(w, "# HELP opal_api_panics_total Total recovered HTTP panics.\n")
	_, _ = fmt.Fprintf(w, "# TYPE opal_api_panics_total counter\n")
	_, _ = fmt.Fprintf(w, "opal_api_panics_total %d\n", m.panics.Load())

	_, _ = fmt.Fprintf(w, "# HELP opal_api_async_events_published_total Total async domain events published.\n")
	_, _ = fmt.Fprintf(w, "# TYPE opal_api_async_events_published_total counter\n")
	_, _ = fmt.Fprintf(w, "opal_api_async_events_published_total %d\n", m.eventsPub.Load())

	m.mu.Lock()
	defer m.mu.Unlock()

	keys := make([]string, 0, len(m.reqCount))
	for k := range m.reqCount {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	_, _ = fmt.Fprintf(w, "# HELP opal_api_http_requests_total Total HTTP requests.\n")
	_, _ = fmt.Fprintf(w, "# TYPE opal_api_http_requests_total counter\n")
	for _, k := range keys {
		_, _ = fmt.Fprintf(w, "opal_api_http_requests_total{%s} %d\n", k, m.reqCount[k])
	}

	dkeys := make([]string, 0, len(m.reqDurHits))
	for k := range m.reqDurHits {
		dkeys = append(dkeys, k)
	}
	sort.Strings(dkeys)
	_, _ = fmt.Fprintf(w, "# HELP opal_api_http_request_duration_ms_sum Sum of HTTP request durations in ms.\n")
	_, _ = fmt.Fprintf(w, "# TYPE opal_api_http_request_duration_ms_sum counter\n")
	for _, k := range dkeys {
		_, _ = fmt.Fprintf(w, "opal_api_http_request_duration_ms_sum{%s} %.3f\n", k, m.reqDurMS[k])
	}
	_, _ = fmt.Fprintf(w, "# HELP opal_api_http_request_duration_ms_count Count of HTTP requests timed.\n")
	_, _ = fmt.Fprintf(w, "# TYPE opal_api_http_request_duration_ms_count counter\n")
	for _, k := range dkeys {
		_, _ = fmt.Fprintf(w, "opal_api_http_request_duration_ms_count{%s} %d\n", k, m.reqDurHits[k])
	}
}

// Middleware attaches X-Request-ID, recovers panics, records Prometheus metrics,
// and emits one structured JSON log entry per request.
func Middleware(logger *slog.Logger, metrics *Metrics, writeErr func(http.ResponseWriter, *http.Request, *apperror.Error), next http.Handler) http.Handler {
	if logger == nil {
		logger = slog.Default()
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		reqID := r.Header.Get("X-Request-ID")
		if reqID == "" {
			reqID = "req_" + randomHex(8)
		}
		w.Header().Set("X-Request-ID", reqID)
		r = r.WithContext(context.WithValue(r.Context(), reqIDKey{}, reqID))

		start := time.Now()
		rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
		if metrics != nil {
			metrics.inFlight.Add(1)
			defer metrics.inFlight.Add(-1)
		}

		defer func() {
			if rv := recover(); rv != nil {
				if metrics != nil {
					metrics.panics.Add(1)
				}
				logger.Error("http_panic_recovered",
					"request_id", reqID,
					"method", r.Method,
					"path", r.URL.Path,
					"panic", fmt.Sprint(rv),
					"stack", string(debug.Stack()),
				)
				writeErr(rec, r, apperror.Internal("internal server error"))
			}

			dur := time.Since(start)
			if metrics != nil {
				metrics.recordRequest(r.Method, r.URL.Path, rec.status, dur)
			}
			attrs := []any{
				"request_id", reqID,
				"method", r.Method,
				"path", r.URL.Path,
				"status", rec.status,
				"duration_ms", dur.Milliseconds(),
			}
			if p, ok := tenant.FromContext(r.Context()); ok {
				attrs = append(attrs, "tenant_id", p.TenantID, "user_id", p.UserID)
			}
			logger.Info("http_request", attrs...)
		}()

		next.ServeHTTP(rec, r)
	})
}

type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

func randomHex(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}
