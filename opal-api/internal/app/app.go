package app

import (
	"log/slog"
	"net/http"

	"opal-api/internal/modules/events"
	"opal-api/internal/modules/internalhooks"
	"opal-api/internal/modules/ops"
	"opal-api/internal/platform/apperror"
	"opal-api/internal/platform/auth"
	"opal-api/internal/platform/config"
	"opal-api/internal/platform/httpx"
	"opal-api/internal/platform/messaging"
	"opal-api/internal/platform/observability"
	"opal-api/internal/platform/playback"
)

// Dependencies bundles pluggable infrastructure for opal-api.
// Swap Store (MongoDB/Postgres), Publisher (NATS JetStream), URLProvider (Cloudflare R2),
// and Verifier (Keycloak JWKS) without changing feature modules.
type Dependencies struct {
	EventStore events.Store
	URLs       playback.URLProvider
	Publisher  messaging.Publisher
	Verifier   auth.Verifier
	Metrics    *observability.Metrics
	Logger     *slog.Logger
}

// NewHandler composes all feature modules onto a single HTTP handler.
// Add future modules here (e.g. users, billing, recordings, analytics, webhooks).
func NewHandler(cfg config.Config, deps Dependencies) http.Handler {
	if deps.Metrics == nil {
		deps.Metrics = observability.NewMetrics()
	}
	if deps.Logger == nil {
		deps.Logger = slog.Default()
	}
	if deps.Publisher == nil {
		deps.Publisher = messaging.NewLogPublisher(deps.Logger)
	}
	devMode := cfg.AuthMode != "keycloak"
	if deps.Verifier == nil {
		if devMode {
			deps.Verifier = auth.DevVerifier{DefaultTenant: cfg.DefaultTenantID}
		} else {
			deps.Verifier = auth.NewKeycloakVerifier(
				cfg.KeycloakIssuer,
				cfg.KeycloakAudience,
				cfg.KeycloakJWKSURL,
				cfg.KeycloakTenantClaim,
			)
		}
	}

	protect := func(next http.HandlerFunc) http.HandlerFunc {
		return auth.Middleware(
			deps.Verifier,
			devMode,
			cfg.DefaultTenantID,
			func(w http.ResponseWriter, r *http.Request, msg string) {
				httpx.WriteError(w, r, apperror.Unauthorized(msg))
			},
			next,
		)
	}

	mux := http.NewServeMux()
	modules := []httpx.Module{
		ops.NewModule(deps.Metrics, ops.Check{Name: "events_store", Ping: deps.EventStore.Ping}),
		events.NewModule(deps.EventStore, deps.URLs, deps.Publisher, deps.Metrics, protect),
		internalhooks.NewModule(deps.EventStore, deps.Publisher, deps.Metrics, cfg.InternalHookToken, deps.Logger),
	}

	for _, m := range modules {
		m.RegisterRoutes(mux)
	}

	return observability.Middleware(deps.Logger, deps.Metrics, httpx.WriteError, mux)
}
