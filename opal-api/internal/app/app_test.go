package app

import (
	"bytes"
	"crypto"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"io"
	"log/slog"
	"math/big"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"opal-api/internal/modules/events"
	"opal-api/internal/platform/apperror"
	"opal-api/internal/platform/auth"
	"opal-api/internal/platform/config"
	"opal-api/internal/platform/messaging"
	"opal-api/internal/platform/observability"
	"opal-api/internal/platform/playback"
)

func newDevTestHandler(hookToken string) (http.Handler, *messaging.MemoryPublisher) {
	cfg := config.Load()
	cfg.AuthMode = "disabled"
	cfg.InternalHookToken = hookToken
	pub := &messaging.MemoryPublisher{}
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	h := NewHandler(cfg, Dependencies{
		EventStore: events.NewMemoryStore(),
		URLs:       playback.NewOriginURLProvider(cfg),
		Publisher:  pub,
		Metrics:    observability.NewMetrics(),
		Logger:     logger,
	})
	return h, pub
}

func doJSON(t *testing.T, h http.Handler, method, path string, body any, headers map[string]string) *httptest.ResponseRecorder {
	t.Helper()
	var buf bytes.Buffer
	if body != nil {
		if err := json.NewEncoder(&buf).Encode(body); err != nil {
			t.Fatalf("encode body: %v", err)
		}
	}
	req := httptest.NewRequest(method, path, &buf)
	req.Header.Set("Content-Type", "application/json")
	for k, v := range headers {
		req.Header.Set(k, v)
	}
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func TestOpsProbesAndMetrics(t *testing.T) {
	h, _ := newDevTestHandler("")

	if rec := doJSON(t, h, "GET", "/healthz", nil, nil); rec.Code != http.StatusOK {
		t.Fatalf("healthz got %d, want 200", rec.Code)
	}
	if rec := doJSON(t, h, "GET", "/readyz", nil, nil); rec.Code != http.StatusOK {
		t.Fatalf("readyz got %d, want 200", rec.Code)
	}
	rec := doJSON(t, h, "GET", "/metrics", nil, nil)
	if rec.Code != http.StatusOK || !strings.Contains(rec.Body.String(), "opal_api_http_requests_total") {
		t.Fatalf("metrics unexpected: %d %s", rec.Code, rec.Body.String())
	}
}

func TestMultiTenantIsolationAndAsyncEvents(t *testing.T) {
	h, pub := newDevTestHandler("")

	// Tenant A creates an event.
	rec := doJSON(t, h, "POST", "/v1/events", map[string]any{
		"title":          "Tenant A Stream",
		"ingestProtocol": "rtmp",
	}, map[string]string{"X-Tenant-ID": "tenant_a"})
	if rec.Code != http.StatusCreated {
		t.Fatalf("create got %d: %s", rec.Code, rec.Body.String())
	}
	if rec.Header().Get("X-Request-ID") == "" {
		t.Fatalf("expected X-Request-ID header")
	}
	var created events.Response
	if err := json.Unmarshal(rec.Body.Bytes(), &created); err != nil {
		t.Fatalf("decode created: %v", err)
	}
	if created.Event.TenantID != "tenant_a" {
		t.Fatalf("tenantId got %q, want tenant_a", created.Event.TenantID)
	}

	// Tenant B cannot see or end Tenant A's event (returns 404).
	rec = doJSON(t, h, "GET", "/v1/events/"+created.Event.ID, nil, map[string]string{"X-Tenant-ID": "tenant_b"})
	if rec.Code != http.StatusNotFound {
		t.Fatalf("cross-tenant GET got %d, want 404", rec.Code)
	}
	var apiErr apperror.Error
	if err := json.Unmarshal(rec.Body.Bytes(), &apiErr); err != nil {
		t.Fatalf("decode error: %v", err)
	}
	if apiErr.Code != "not_found" || apiErr.RequestID == "" {
		t.Fatalf("unexpected error payload: %+v", apiErr)
	}

	// SRS publish -> hls-agent state -> unpublish -> end.
	if rec := doJSON(t, h, "POST", "/internal/hooks/srs", map[string]any{
		"action":    "on_publish",
		"client_id": "c1",
		"stream":    created.Event.StreamKey,
	}, nil); rec.Code != http.StatusOK {
		t.Fatalf("on_publish got %d", rec.Code)
	}
	if rec := doJSON(t, h, "POST", "/internal/streams/"+created.Event.StreamKey+"/state", map[string]any{
		"hlsSeq":      5,
		"lastSegment": "seg-5.ts",
	}, nil); rec.Code != http.StatusOK {
		t.Fatalf("state update got %d", rec.Code)
	}
	if rec := doJSON(t, h, "POST", "/v1/events/"+created.Event.ID+"/end", nil, map[string]string{"X-Tenant-ID": "tenant_a"}); rec.Code != http.StatusOK {
		t.Fatalf("end got %d", rec.Code)
	}
	if rec := doJSON(t, h, "POST", "/internal/hooks/srs", map[string]any{
		"action": "on_publish",
		"stream": created.Event.StreamKey,
	}, nil); rec.Code != http.StatusForbidden {
		t.Fatalf("publish after end got %d, want 403", rec.Code)
	}

	// Expect created, live, state_updated, ended async envelopes.
	if len(pub.Events) != 4 {
		t.Fatalf("published events got %d, want 4", len(pub.Events))
	}
	for _, e := range pub.Events {
		if e.TenantID != "tenant_a" {
			t.Fatalf("event %s had tenant %q, want tenant_a", e.Type, e.TenantID)
		}
	}
}

func TestKeycloakJWTAuth(t *testing.T) {
	priv, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatalf("generate rsa key: %v", err)
	}

	// Mock Keycloak JWKS endpoint.
	jwksSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]any{
			"keys": []map[string]any{{
				"kty": "RSA",
				"kid": "k1",
				"n":   base64.RawURLEncoding.EncodeToString(priv.N.Bytes()),
				"e":   base64.RawURLEncoding.EncodeToString(big.NewInt(int64(priv.E)).Bytes()),
			}},
		})
	}))
	defer jwksSrv.Close()

	cfg := config.Load()
	cfg.AuthMode = "keycloak"
	cfg.KeycloakIssuer = "https://auth.example.com/realms/opal"
	cfg.KeycloakAudience = "opal-api"
	cfg.KeycloakJWKSURL = jwksSrv.URL

	h := NewHandler(cfg, Dependencies{
		EventStore: events.NewMemoryStore(),
		URLs:       playback.NewOriginURLProvider(cfg),
		Verifier:   auth.NewKeycloakVerifier(cfg.KeycloakIssuer, cfg.KeycloakAudience, cfg.KeycloakJWKSURL, "tenant_id"),
		Publisher:  &messaging.MemoryPublisher{},
		Metrics:    observability.NewMetrics(),
		Logger:     slog.New(slog.NewTextHandler(io.Discard, nil)),
	})

	// Missing token -> 401.
	if rec := doJSON(t, h, "GET", "/v1/events", nil, nil); rec.Code != http.StatusUnauthorized {
		t.Fatalf("no token got %d, want 401", rec.Code)
	}

	// Valid Keycloak RS256 JWT with tenant_id claim -> 201.
	tok := signJWT(t, priv, "k1", map[string]any{
		"iss":          cfg.KeycloakIssuer,
		"aud":          cfg.KeycloakAudience,
		"sub":          "user_123",
		"tenant_id":    "tenant_saas_1",
		"exp":          time.Now().Add(time.Hour).Unix(),
		"realm_access": map[string]any{"roles": []string{"creator"}},
	})
	rec := doJSON(t, h, "POST", "/v1/events", map[string]any{"title": "Keycloak Event"}, map[string]string{
		"Authorization": "Bearer " + tok,
	})
	if rec.Code != http.StatusCreated {
		t.Fatalf("valid jwt create got %d: %s", rec.Code, rec.Body.String())
	}
	var created events.Response
	if err := json.Unmarshal(rec.Body.Bytes(), &created); err != nil {
		t.Fatalf("decode: %v", err)
	}
	if created.Event.TenantID != "tenant_saas_1" {
		t.Fatalf("tenantId got %q, want tenant_saas_1", created.Event.TenantID)
	}
}

func signJWT(t *testing.T, priv *rsa.PrivateKey, kid string, claims map[string]any) string {
	t.Helper()
	hdr, _ := json.Marshal(map[string]string{"alg": "RS256", "typ": "JWT", "kid": kid})
	pay, _ := json.Marshal(claims)
	msg := base64.RawURLEncoding.EncodeToString(hdr) + "." + base64.RawURLEncoding.EncodeToString(pay)
	sum := sha256.Sum256([]byte(msg))
	sig, err := rsa.SignPKCS1v15(rand.Reader, priv, crypto.SHA256, sum[:])
	if err != nil {
		t.Fatalf("sign jwt: %v", err)
	}
	return msg + "." + base64.RawURLEncoding.EncodeToString(sig)
}
