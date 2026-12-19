# `opal-api`

Multi-tenant SaaS modular Go control-plane API for OpalLive (`Event → Stream URL → SRS / MediaMTX → hls-agent → Cloudflare R2/CDN → Player`).

API-first contract: [api/openapi.yaml](./api/openapi.yaml) (OpenAPI 3.1).

## Architecture (Modular, Microservice-Ready)
```text
opal-api/
├── api/openapi.yaml                # OpenAPI 3.1 contract (API-first source of truth)
├── cmd/opal-api/main.go            # Composition root, JSON slog, graceful shutdown
├── internal/
│   ├── app/                        # Wires platform deps + modules (+ integration tests)
│   ├── platform/                   # Shared plumbing (zero business logic)
│   │   ├── apperror/               # RFC 7807-style typed errors (safe client payloads)
│   │   ├── auth/                   # Keycloak RS256 JWKS JWT verifier + dev bypass
│   │   ├── config/                 # Env-driven config (K8s-ready)
│   │   ├── httpx/                  # Module interface, JSON helpers, Bearer auth
│   │   ├── messaging/              # Async Envelope + Publisher interface (Log / Memory / future NATS)
│   │   ├── observability/          # X-Request-ID, panic recovery, slog, Prometheus /metrics
│   │   ├── playback/               # URLProvider interface + OriginURLProvider (Path A/B/C/D)
│   │   └── tenant/                 # Principal context (tenantId, userId, roles)
│   └── modules/                    # Self-contained modules (extractable to microservices)
│       ├── ops/                    # GET /healthz, GET /readyz, GET /metrics
│       ├── events/                 # Tenant-scoped Event domain, Store interface, /v1/events*
│       └── internalhooks/          # /internal/hooks/{srs,mediamtx/*}, /internal/streams/*/state
├── Dockerfile
├── go.mod
└── README.md
```

## Phase 2 Pluggable Interfaces
- **Data stores:** Swap `events.MemoryStore` for MongoDB (sessions/event history) and add Postgres repositories (users/plans/billing) behind module `Store` interfaces.
- **Async messaging:** Swap `messaging.LogPublisher` for NATS JetStream implementing `messaging.Publisher`.
- **CDN playback:** Swap `playback.OriginURLProvider` for Cloudflare R2 signed CDN URLs implementing `playback.URLProvider`.
- **Auth:** Set `OPAL_API_AUTH_MODE=keycloak`, `KEYCLOAK_ISSUER`, `KEYCLOAK_AUDIENCE` (JWKS auto-derived or via `KEYCLOAK_JWKS_URL`).

## Key Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `OPAL_API_ADDR` | `:8080` | HTTP listen address |
| `OPAL_API_LOG_LEVEL` | `info` | `debug \| info \| warn \| error` |
| `OPAL_API_AUTH_MODE` | `disabled` | `disabled` (dev) \| `keycloak` (staging/prod) |
| `OPAL_API_DEFAULT_TENANT_ID` | `tenant_default` | Fallback tenant in dev mode |
| `KEYCLOAK_ISSUER` | `""` | Keycloak realm issuer URL |
| `KEYCLOAK_AUDIENCE` | `""` | Expected JWT `aud` claim |
| `KEYCLOAK_JWKS_URL` | auto | Overrides `<issuer>/protocol/openid-connect/certs` |
| `KEYCLOAK_TENANT_CLAIM` | `tenant_id` | JWT claim holding tenant ID |
| `OPAL_API_INTERNAL_HOOK_TOKEN` | `""` | Optional Bearer token for `/internal/*` |

## Run & Test

```bash
go test ./...
go run ./cmd/opal-api
docker build -t opal-api:dev ./opal-api
```
