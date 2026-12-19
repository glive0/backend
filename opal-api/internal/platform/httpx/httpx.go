package httpx

import (
	"crypto/subtle"
	"encoding/json"
	"net/http"
	"strings"

	"opal-api/internal/platform/apperror"
	"opal-api/internal/platform/observability"
)

// Module is implemented by every feature module registered on the server.
type Module interface {
	RegisterRoutes(mux *http.ServeMux)
}

// DecodeJSON decodes a JSON request body capped at 1 MiB.
func DecodeJSON(r *http.Request, dst any) error {
	dec := json.NewDecoder(http.MaxBytesReader(nil, r.Body, 1<<20))
	return dec.Decode(dst)
}

// WriteJSON writes a JSON response with the given status code.
func WriteJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

// WriteError writes a standardized RFC 7807-style error response including requestId.
func WriteError(w http.ResponseWriter, r *http.Request, err *apperror.Error) {
	out := *err
	if r != nil {
		out.RequestID = observability.RequestID(r.Context())
	}
	WriteJSON(w, out.Status, out)
}

// RequireBearer wraps a handler with constant-time Bearer token validation.
// When token is empty (local dev), requests pass through unchecked.
func RequireBearer(token string, next http.HandlerFunc) http.HandlerFunc {
	if token == "" {
		return next
	}
	want := []byte(token)
	return func(w http.ResponseWriter, r *http.Request) {
		got := strings.TrimPrefix(r.Header.Get("Authorization"), "Bearer ")
		if subtle.ConstantTimeCompare([]byte(got), want) != 1 {
			WriteError(w, r, apperror.Unauthorized("invalid internal hook token"))
			return
		}
		next(w, r)
	}
}
