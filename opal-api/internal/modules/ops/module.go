package ops

import (
	"context"
	"net/http"

	"opal-api/internal/platform/httpx"
	"opal-api/internal/platform/observability"
)

// Check verifies a dependency is ready to serve traffic.
type Check struct {
	Name string
	Ping func(ctx context.Context) error
}

// Module exposes Kubernetes liveness, readiness, and Prometheus metrics endpoints.
type Module struct {
	checks  []Check
	metrics *observability.Metrics
}

// NewModule constructs an ops module with the given metrics registry and readiness checks.
func NewModule(metrics *observability.Metrics, checks ...Check) *Module {
	return &Module{checks: checks, metrics: metrics}
}

func (m *Module) RegisterRoutes(mux *http.ServeMux) {
	mux.HandleFunc("GET /healthz", m.handleHealthz)
	mux.HandleFunc("GET /readyz", m.handleReadyz)
	if m.metrics != nil {
		mux.HandleFunc("GET /metrics", m.metrics.ServeMetrics)
	}
}

func (m *Module) handleHealthz(w http.ResponseWriter, _ *http.Request) {
	httpx.WriteJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func (m *Module) handleReadyz(w http.ResponseWriter, r *http.Request) {
	for _, c := range m.checks {
		if err := c.Ping(r.Context()); err != nil {
			httpx.WriteJSON(w, http.StatusServiceUnavailable, map[string]string{
				"status": "not_ready",
				"check":  c.Name,
				"error":  err.Error(),
			})
			return
		}
	}
	httpx.WriteJSON(w, http.StatusOK, map[string]string{"status": "ready"})
}
