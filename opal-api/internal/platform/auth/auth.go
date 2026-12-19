package auth

import (
	"context"
	"crypto"
	"crypto/rsa"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"math/big"
	"net/http"
	"strings"
	"sync"
	"time"

	"opal-api/internal/platform/tenant"
)

// Verifier validates a raw Bearer token and returns the authenticated Principal.
type Verifier interface {
	Verify(ctx context.Context, token string) (tenant.Principal, error)
}

// DevVerifier accepts requests without JWT validation when auth mode is "disabled".
// Uses X-Tenant-ID (or defaultTenant) and X-User-ID for local dev/testing only.
type DevVerifier struct {
	DefaultTenant string
}

func (v DevVerifier) Verify(_ context.Context, _ string) (tenant.Principal, error) {
	tid := v.DefaultTenant
	if tid == "" {
		tid = "tenant_default"
	}
	return tenant.Principal{
		TenantID: tid,
		UserID:   "dev-user",
		Roles:    []string{"admin"},
	}, nil
}

// Middleware authenticates incoming requests using Keycloak JWT (or dev bypass)
// and attaches tenant.Principal to the request context.
func Middleware(verifier Verifier, devMode bool, defaultTenant string, onUnauthorized func(http.ResponseWriter, *http.Request, string), next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		raw := extractBearer(r.Header.Get("Authorization"))
		if devMode {
			tid := strings.TrimSpace(r.Header.Get("X-Tenant-ID"))
			if tid == "" {
				tid = defaultTenant
			}
			if tid == "" {
				tid = "tenant_default"
			}
			uid := strings.TrimSpace(r.Header.Get("X-User-ID"))
			if uid == "" {
				uid = "dev-user"
			}
			next(w, r.WithContext(tenant.WithPrincipal(r.Context(), tenant.Principal{
				TenantID: tid,
				UserID:   uid,
				Roles:    []string{"admin"},
			})))
			return
		}

		if raw == "" {
			onUnauthorized(w, r, "missing bearer token")
			return
		}
		p, err := verifier.Verify(r.Context(), raw)
		if err != nil {
			onUnauthorized(w, r, err.Error())
			return
		}
		next(w, r.WithContext(tenant.WithPrincipal(r.Context(), p)))
	}
}

// KeycloakVerifier validates RS256 JWTs issued by Keycloak using its JWKS endpoint.
// Zero external dependencies (uses stdlib crypto/rsa + encoding/json).
type KeycloakVerifier struct {
	Issuer      string
	Audience    string
	JWKSURL     string
	TenantClaim string // default: "tenant_id"
	CacheTTL    time.Duration
	HTTPClient  *http.Client

	mu        sync.RWMutex
	keys      map[string]*rsa.PublicKey
	fetchedAt time.Time
}

// NewKeycloakVerifier constructs a Keycloak RS256 JWT verifier.
func NewKeycloakVerifier(issuer, audience, jwksURL, tenantClaim string) *KeycloakVerifier {
	if tenantClaim == "" {
		tenantClaim = "tenant_id"
	}
	if jwksURL == "" && issuer != "" {
		jwksURL = strings.TrimRight(issuer, "/") + "/protocol/openid-connect/certs"
	}
	return &KeycloakVerifier{
		Issuer:      strings.TrimRight(issuer, "/"),
		Audience:    audience,
		JWKSURL:     jwksURL,
		TenantClaim: tenantClaim,
		CacheTTL:    5 * time.Minute,
		HTTPClient:  &http.Client{Timeout: 5 * time.Second},
		keys:        make(map[string]*rsa.PublicKey),
	}
}

func (v *KeycloakVerifier) Verify(ctx context.Context, token string) (tenant.Principal, error) {
	parts := strings.Split(token, ".")
	if len(parts) != 3 {
		return tenant.Principal{}, errors.New("malformed jwt")
	}

	headerBytes, err := base64.RawURLEncoding.DecodeString(parts[0])
	if err != nil {
		return tenant.Principal{}, errors.New("invalid jwt header encoding")
	}
	var hdr struct {
		Alg string `json:"alg"`
		Kid string `json:"kid"`
	}
	if err := json.Unmarshal(headerBytes, &hdr); err != nil {
		return tenant.Principal{}, errors.New("invalid jwt header")
	}
	if hdr.Alg != "RS256" {
		return tenant.Principal{}, fmt.Errorf("unsupported jwt alg: %s", hdr.Alg)
	}

	pubKey, err := v.getKey(ctx, hdr.Kid)
	if err != nil {
		return tenant.Principal{}, err
	}

	sig, err := base64.RawURLEncoding.DecodeString(parts[2])
	if err != nil {
		return tenant.Principal{}, errors.New("invalid jwt signature encoding")
	}
	digest := sha256.Sum256([]byte(parts[0] + "." + parts[1]))
	if err := rsa.VerifyPKCS1v15(pubKey, crypto.SHA256, digest[:], sig); err != nil {
		return tenant.Principal{}, errors.New("invalid jwt signature")
	}

	payloadBytes, err := base64.RawURLEncoding.DecodeString(parts[1])
	if err != nil {
		return tenant.Principal{}, errors.New("invalid jwt payload encoding")
	}
	var claims map[string]any
	if err := json.Unmarshal(payloadBytes, &claims); err != nil {
		return tenant.Principal{}, errors.New("invalid jwt payload")
	}

	now := time.Now().Unix()
	if exp, ok := claimInt64(claims, "exp"); ok && now >= exp {
		return tenant.Principal{}, errors.New("jwt expired")
	}
	if nbf, ok := claimInt64(claims, "nbf"); ok && now < nbf {
		return tenant.Principal{}, errors.New("jwt not yet valid")
	}
	if v.Issuer != "" {
		if iss, _ := claims["iss"].(string); strings.TrimRight(iss, "/") != v.Issuer {
			return tenant.Principal{}, errors.New("invalid jwt issuer")
		}
	}
	if v.Audience != "" && !hasAudience(claims["aud"], v.Audience) {
		return tenant.Principal{}, errors.New("invalid jwt audience")
	}

	tenantID, _ := claims[v.TenantClaim].(string)
	tenantID = strings.TrimSpace(tenantID)
	if tenantID == "" {
		return tenant.Principal{}, fmt.Errorf("missing required claim: %s", v.TenantClaim)
	}
	userID, _ := claims["sub"].(string)

	return tenant.Principal{
		TenantID: tenantID,
		UserID:   userID,
		Roles:    extractRealmRoles(claims),
	}, nil
}

func (v *KeycloakVerifier) getKey(ctx context.Context, kid string) (*rsa.PublicKey, error) {
	v.mu.RLock()
	k, ok := v.keys[kid]
	fresh := time.Since(v.fetchedAt) < v.CacheTTL
	v.mu.RUnlock()
	if ok && fresh {
		return k, nil
	}

	if err := v.refreshJWKS(ctx); err != nil {
		return nil, fmt.Errorf("jwks refresh failed: %w", err)
	}

	v.mu.RLock()
	defer v.mu.RUnlock()
	k, ok = v.keys[kid]
	if !ok {
		return nil, errors.New("signing key not found")
	}
	return k, nil
}

func (v *KeycloakVerifier) refreshJWKS(ctx context.Context) error {
	if v.JWKSURL == "" {
		return errors.New("jwks url not configured")
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, v.JWKSURL, nil)
	if err != nil {
		return err
	}
	resp, err := v.HTTPClient.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("jwks endpoint returned %d", resp.StatusCode)
	}

	var doc struct {
		Keys []struct {
			Kty string `json:"kty"`
			Kid string `json:"kid"`
			N   string `json:"n"`
			E   string `json:"e"`
		} `json:"keys"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&doc); err != nil {
		return err
	}

	parsed := make(map[string]*rsa.PublicKey, len(doc.Keys))
	for _, jwk := range doc.Keys {
		if jwk.Kty != "RSA" || jwk.Kid == "" {
			continue
		}
		nb, err := base64.RawURLEncoding.DecodeString(jwk.N)
		if err != nil {
			continue
		}
		eb, err := base64.RawURLEncoding.DecodeString(jwk.E)
		if err != nil {
			continue
		}
		e := 0
		for _, b := range eb {
			e = (e << 8) | int(b)
		}
		if e == 0 {
			continue
		}
		parsed[jwk.Kid] = &rsa.PublicKey{
			N: new(big.Int).SetBytes(nb),
			E: e,
		}
	}

	v.mu.Lock()
	v.keys = parsed
	v.fetchedAt = time.Now()
	v.mu.Unlock()
	return nil
}

func extractBearer(h string) string {
	if len(h) > 7 && strings.EqualFold(h[:7], "Bearer ") {
		return strings.TrimSpace(h[7:])
	}
	return ""
}

func claimInt64(claims map[string]any, key string) (int64, bool) {
	v, ok := claims[key]
	if !ok {
		return 0, false
	}
	f, ok := v.(float64)
	if !ok {
		return 0, false
	}
	return int64(f), true
}

func hasAudience(aud any, want string) bool {
	switch t := aud.(type) {
	case string:
		return t == want
	case []any:
		for _, item := range t {
			if s, ok := item.(string); ok && s == want {
				return true
			}
		}
	}
	return false
}

func extractRealmRoles(claims map[string]any) []string {
	ra, ok := claims["realm_access"].(map[string]any)
	if !ok {
		return nil
	}
	raw, ok := ra["roles"].([]any)
	if !ok {
		return nil
	}
	roles := make([]string, 0, len(raw))
	for _, r := range raw {
		if s, ok := r.(string); ok {
			roles = append(roles, s)
		}
	}
	return roles
}
