package config

import (
	"os"
	"strings"
	"time"
)

// Config holds all runtime settings loaded from environment variables.
// Defaults align with local docker-compose development; override per K8s env.
type Config struct {
	ListenAddr      string
	ShutdownTimeout time.Duration
	LogLevel        string

	// Auth (Keycloak OIDC/JWT). Set OPAL_API_AUTH_MODE=keycloak in staging/production.
	AuthMode            string // "disabled" (local dev only) | "keycloak"
	DefaultTenantID     string // Used only when AuthMode == "disabled"
	KeycloakIssuer      string
	KeycloakAudience    string
	KeycloakJWKSURL     string
	KeycloakTenantClaim string

	// Optional shared token for internal hooks (/internal/*). Empty disables check in local dev.
	InternalHookToken string

	// Ingest endpoint bases (no trailing slash).
	SRSRTMPIngestBase  string
	SRSRTMPSIngestBase string
	SRSSRTIngestBase   string
	MTXRTSPIngestBase  string
	MTXRTSPSIngestBase string
	MTXWHIPIngestBase  string

	// Playback origin bases (swapped to Cloudflare CDN domain in production).
	SRSHLSPlaybackBase  string
	MTXHLSPlaybackBase  string
	MTXWHEPPlaybackBase string
}

// Load reads configuration from environment variables with safe dev defaults.
func Load() Config {
	return Config{
		ListenAddr:          envOr("OPAL_API_ADDR", ":8080"),
		ShutdownTimeout:     durationOr("OPAL_API_SHUTDOWN_TIMEOUT", 15*time.Second),
		LogLevel:            strings.ToLower(envOr("OPAL_API_LOG_LEVEL", "info")),
		AuthMode:            strings.ToLower(envOr("OPAL_API_AUTH_MODE", "disabled")),
		DefaultTenantID:     envOr("OPAL_API_DEFAULT_TENANT_ID", "tenant_default"),
		KeycloakIssuer:      trimSlash(os.Getenv("KEYCLOAK_ISSUER")),
		KeycloakAudience:    os.Getenv("KEYCLOAK_AUDIENCE"),
		KeycloakJWKSURL:     os.Getenv("KEYCLOAK_JWKS_URL"),
		KeycloakTenantClaim: envOr("KEYCLOAK_TENANT_CLAIM", "tenant_id"),
		InternalHookToken:   os.Getenv("OPAL_API_INTERNAL_HOOK_TOKEN"),
		SRSRTMPIngestBase:   trimSlash(envOr("SRS_RTMP_INGEST_BASE", "rtmp://127.0.0.1:1935/live")),
		SRSRTMPSIngestBase:  trimSlash(envOr("SRS_RTMPS_INGEST_BASE", "rtmps://127.0.0.1:1443/live")),
		SRSSRTIngestBase:    trimSlash(envOr("SRS_SRT_INGEST_BASE", "srt://127.0.0.1:10080")),
		MTXRTSPIngestBase:   trimSlash(envOr("MTX_RTSP_INGEST_BASE", "rtsp://127.0.0.1:8554")),
		MTXRTSPSIngestBase:  trimSlash(envOr("MTX_RTSPS_INGEST_BASE", "rtsps://127.0.0.1:8322")),
		MTXWHIPIngestBase:   trimSlash(envOr("MTX_WHIP_INGEST_BASE", "http://127.0.0.1:8889")),
		SRSHLSPlaybackBase:  trimSlash(envOr("SRS_HLS_PLAYBACK_BASE", "http://127.0.0.1:8080/live")),
		MTXHLSPlaybackBase:  trimSlash(envOr("MTX_HLS_PLAYBACK_BASE", "http://127.0.0.1:8888")),
		MTXWHEPPlaybackBase: trimSlash(envOr("MTX_WHEP_PLAYBACK_BASE", "http://127.0.0.1:8889")),
	}
}

func envOr(key, fallback string) string {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		return v
	}
	return fallback
}

func durationOr(key string, fallback time.Duration) time.Duration {
	v := strings.TrimSpace(os.Getenv(key))
	if v == "" {
		return fallback
	}
	d, err := time.ParseDuration(v)
	if err != nil || d <= 0 {
		return fallback
	}
	return d
}

func trimSlash(s string) string {
	return strings.TrimRight(s, "/")
}
