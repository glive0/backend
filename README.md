# Media Infrastructure

Media Infrastructure is a backend monorepo for Development, Staging, and
Production. SRS is the primary media server; MediaMTX is the dedicated
RTSP/RTSPS publisher gateway. No backend application, placeholder services,
or custom container images are included.

> **Status:** The repository and deployment architecture are prepared, but
> this is not a production-ready deployment. Production hosts, network rules,
> GitHub Environment configuration, branch protections, and live deployment
> validation remain operator prerequisites.

## Repository layout

```text
.
├── .env.example
├── compose.yaml
├── compose.dev.yaml
├── compose.staging.yaml
├── compose.prod.yaml
├── infra/
│   ├── srs/
│   │   ├── config/srs.conf
│   │   └── README.md
│   └── mediamtx/
│       ├── config/mediamtx.yml
│       ├── generate-dev-certs.ps1
│       ├── certificates/README.md
│       ├── README.md
│       └── VALIDATION.md
├── deploy/
│   ├── dev/.env.example
│   ├── staging/.env.example
│   └── production/.env.example
└── .github/workflows/
    ├── ci.yaml
    └── deploy.yaml
```

`compose.yaml` owns common SRS and MediaMTX service configuration and their
private `media` network. The three environment overlays provide
environment-specific host bindings and production restart behavior. Root
Compose owns orchestration; service-specific configuration and documentation
live under `infra/srs/` and `infra/mediamtx/`.

## Branching and environment responsibilities

The promotion path is:

```text
feature/* -> dev -> staging -> main
```

Feature work should merge to `dev` by pull request. Promote `dev` to `staging`
and approved staging releases to `main` through pull requests. `dev` is the
development integration branch, `staging` is the release-candidate branch,
and `main` is production. Do not commit directly to `staging` or `main`.

`main` is the production base. `dev` and `staging` are initialized from the
same base and should advance only through the promotion pull requests above.
Configure GitHub rules to require pull requests and successful CI, prevent
force pushes and deletion, and require appropriate reviews. These settings
must be applied by a repository administrator; this repository does not
configure them.

## Media topology and pinned images

The topology is:

```text
RTSP :8554 / RTSPS :8322
          │
          ▼
      MediaMTX ── native RTMP over private Compose network ──► SRS :1935
                                                               │
                               ┌───────────────────────────────┼──────────────┐
                               ▼                               ▼              ▼
                          HLS :8080/8088               WHIP/WHEP API    ICE/UDP :8000
                                                       :1985/:1990
```

SRS uses the official
`ossrs/srs:v7.0-b0@sha256:36c11cac65adac3e392da905d432df6a497e640ad58d177df958bf7e2e96386e`
image. MediaMTX uses the official
`bluenviron/mediamtx:1.20.0@sha256:86e63af28616d5e5a18540d7b031b6510bd4cbf1a3c7d224f9e2976f02aefbfb`
image. Both manifest digests were checked against Docker Hub on 2026-12-07.
All environments use these same immutable references; neither image is
rebuilt.

SRS owns RTMP/RTMPS, SRT, WHIP, HLS, and WHEP/WebRTC. MediaMTX accepts
RTSP/RTSPS **Publisher Push** on TCP 8554/8322 and supports **Media Pull**
from external RTSP/RTSPS sources, forwarding each `<app>/<stream>` path to
`rtmp://srs:1935/<app>/<stream>` using its native forwarder over the private
Compose network. The MediaMTX service does not publish RTMP, HLS, WebRTC, SRT,
or management listeners. See [`infra/srs/README.md`](infra/srs/README.md) and
[`infra/mediamtx/README.md`](infra/mediamtx/README.md) for all endpoints.

### Final Ingest-to-Delivery Policy

| Ingest Protocol | Path | HLS Delivery | WHEP Delivery |
|---|---|---|---|
| RTSP / RTSPS (Push & Pull) | MediaMTX → RTMP → SRS | Yes | No |
| SRT | SRT → SRS | Yes | No |
| RTMP / RTMPS | RTMP/RTMPS → SRS | Yes | No |
| WHIP | WHIP → SRS | Yes | Yes |

SRS enforces this policy with `rtmp_to_rtc off` (preventing WHEP delivery for
RTSP, RTSPS, SRT, RTMP, and RTMPS) and `rtc_to_rtmp on` (allowing WHIP
ingestion to be packaged as HLS while also serving WHEP directly).

### Future Architecture: On-Demand Media Pull

Continuous pulling of configured external RTSP/RTSPS cameras is not permitted.
The target architecture requires **on-demand pull**:

- External RTSP/RTSPS cameras are pulled only when at least one viewer requests
  playback.
- Multiple viewers share the same active pull session.
- When the last viewer disconnects, MediaMTX stops pulling after a configurable
  idle grace period.

Because MediaMTX-to-SRS RTMP forwarding does not act as a local MediaMTX reader,
`sourceOnDemand` is not enabled as a standalone solution. A future
backend-controlled **stream lifecycle manager** will be required to activate and
deactivate MediaMTX pull sources, track active viewers, share sessions,
coordinate HLS readiness, and enforce configurable idle shutdown.

SRS generates HLS under the RAM-backed `/dev/shm/srs-hls` tmpfs. The initial
limits are a 512 MiB HLS tmpfs, a 2 GiB SRS container memory limit, and a
512 MiB MediaMTX container memory limit; these are starting limits, not
capacity guarantees. Measure and size for actual stream concurrency and
aggregate bitrate before production operation.
Media is not persisted.
The pinned SRS release marks its built-in HTTPS API/streaming listeners as
demo-only and recommends a reverse proxy for production. This topology keeps
the requested direct listeners and adds no proxy; review that upstream
limitation before production use.

## Alternate SRS and MediaMTX configurations

The SRS and MediaMTX configuration files are external bind mounts. The
canonical defaults are `infra/srs/config/srs.conf` and
`infra/mediamtx/config/mediamtx.yml`. Set `SRS_CONFIG_FILE` and/or
`MEDIAMTX_CONFIG_FILE` in the selected environment file to use separate
host-side files for an E2E run.

Before restarting the stack, check that both selected files exist and are
readable. The preflight does not parse SRS or MediaMTX configuration syntax;
those parsers report content errors when their respective containers start.

```powershell
.\infra\validate-e2e-config.ps1 -EnvFile deploy\dev\.env
docker compose --env-file deploy\dev\.env -f compose.yaml -f compose.dev.yaml up -d --force-recreate srs mediamtx --wait --wait-timeout 60
```

The validator reports missing, empty, or unreadable files and does not modify
either canonical configuration. Restart only the affected service after a
controlled configuration change:

```powershell
docker compose --env-file deploy\dev\.env -f compose.yaml -f compose.dev.yaml up -d --force-recreate srs
docker compose --env-file deploy\dev\.env -f compose.yaml -f compose.dev.yaml up -d --force-recreate mediamtx
```

Future application components must own their source, Dockerfile, validation,
and image release. Build each component independently and publish to
`ghcr.io/glive0/<component>` with a commit-SHA tag. Promote the same image
digest from Development through Staging to Production; do not rebuild during
promotion. There is no application build workflow until an actual component
and its build requirements exist.

## Local Compose and environment files

Create the actual environment file beside its template. These files are
ignored by Git and should remain at `deploy/<environment>/.env`. The root
`.env.example` is a development convenience template only; use the
environment-specific templates for all documented commands. Replace the
publisher-password placeholder with a random value and generate the local
certificate before starting:

```powershell
Copy-Item deploy\dev\.env.example deploy\dev\.env
openssl rand -hex 32
# Put the generated value in MEDIAMTX_PUBLISH_PASSWORD in deploy\dev\.env.
.\infra\mediamtx\generate-dev-certs.ps1
docker compose `
  -f compose.yaml `
  -f compose.dev.yaml `
  --env-file deploy/dev/.env up -d --wait --wait-timeout 60
```

Staging:

```powershell
Copy-Item deploy\staging\.env.example deploy\staging\.env
# Set a unique publisher password, reachable host addresses, and cloud-issued
# TLS path before starting. Never use the development certificate here.
docker compose `
  -f compose.yaml `
  -f compose.staging.yaml `
  --env-file deploy/staging/.env up -d --wait --wait-timeout 60
```

Production:

```powershell
Copy-Item deploy\production\.env.example deploy\production\.env
# Set a unique publisher password, reachable host addresses, and cloud-issued
# TLS path before starting. Never use the development certificate here.
docker compose `
  -f compose.yaml `
  -f compose.prod.yaml `
  --env-file deploy/production/.env up -d --wait --wait-timeout 60
```

Keep `COMPOSE_PROJECT_NAME` distinct (`media-infrastructure-dev`,
`media-infrastructure-staging`, or `media-infrastructure-production`). Each
environment's separate Compose network prevents cross-environment service
discovery. Keep credentials, deployment host, certificate directory, and
`DEPLOY_PATH` isolated. Do not use production credentials or certificates in
Development or Staging. Staging and Production templates intentionally bind
to loopback until an operator configures the correct host addresses and
firewall access.

## CI/CD and deployment prerequisites

`ci.yaml` checks YAML syntax and validates all three Compose combinations on
pull requests and pushes to `dev`, `staging`, and `main`. It does not build
application images because no application exists.

`deploy.yaml` deploys a pushed revision over SSH to the matching GitHub
Environment (`dev`, `staging`, or `production`). It copies the selected
Compose files and both service configurations to
`$DEPLOY_PATH/$GITHUB_SHA/`, validates the configuration, pulls the pinned
images, then runs `docker compose up -d --wait --wait-timeout 60`. Publisher
credentials are kept in a permission-restricted shared file outside the SHA
release directories. Certificates are provisioned separately on the target
host and are never copied from the repository. The workflow records the full
SHA in `$DEPLOY_PATH/.deployed-release` only after the Compose wait succeeds.
SRS has an RTMP health check; MediaMTX uses the official scratch image and
has no in-container probe utility, so protocol readiness still requires
runtime tests.

The target host must support Docker Compose v2.30 or newer for multiple
`--env-file` inputs and `up --wait`. The workflow fails if services do not
reach running/healthy state within 60 seconds. It also fails with an explicit
prerequisite error until its selected GitHub Environment, secrets,
certificates, and deployment infrastructure are configured.

Configure these values independently in each GitHub Environment:

| Environment variables | Purpose |
| --- | --- |
| `DEPLOY_HOST` | IPv4 address or DNS hostname reachable by the runner |
| `DEPLOY_USER` | Least-privilege SSH user with access to the deployment path and Docker |
| `DEPLOY_PATH` | Non-root absolute path for commit-specific deployment files |
| `COMPOSE_PROJECT_NAME` | Unique Compose project name for this environment |
| `SRS_RTMP_BIND_ADDRESS` | IPv4 interface to bind on the deployment host |
| `SRS_RTMP_PORT` | Host TCP port for RTMP |
| `SRS_BIND_ADDRESS` | IPv4 interface for SRS secure ingest, SRT, HLS, API, and ICE ports |
| `SRS_RTC_CANDIDATE` | Viewer-reachable IPv4 candidate advertised by SRS |
| `MEDIAMTX_BIND_ADDRESS` | IPv4 interface for RTSP/RTSPS publisher listeners |
| `MEDIAMTX_CERT_DIR` | Non-root absolute target-host path containing `server.crt` and `server.key` |

Set `COMPOSE_PROJECT_NAME` to the distinct value shown above. Set a different
`DEPLOY_PATH` for each environment; do not share the release directory or
`.deployed-release` marker between environments. The workflow creates each
release's non-secret `.env` from that environment's GitHub variables. Set
`SRS_BIND_ADDRESS`, `MEDIAMTX_BIND_ADDRESS`, and `SRS_RTC_CANDIDATE` to
addresses reachable by intended clients and configure matching firewall
rules. The candidate must be reachable over UDP 8000 for WebRTC media.

Configure these secrets independently in each Environment:

| Secret | Purpose |
| --- | --- |
| `DEPLOY_SSH_PRIVATE_KEY` | Deployment-only SSH private key |
| `DEPLOY_SSH_KNOWN_HOSTS` | Pre-verified SSH host key entry; the workflow does not trust `ssh-keyscan` output |
| `MEDIAMTX_PUBLISH_USERNAME` | Restricted RTSP/RTSPS publisher username |
| `MEDIAMTX_PUBLISH_PASSWORD` | 32-128 character publisher secret (letters, digits, `_`, `-`) |

The target host must have Docker Engine and Docker Compose v2.30+, and the
SSH user must be authorized to use Docker and write under `DEPLOY_PATH`. The
GitHub runner must be able to reach the host. Store the cloud-issued
certificate and matching private key in `MEDIAMTX_CERT_DIR` on the host with
least-privilege permissions. Do not configure the local development
certificate for a deployed environment.

The deployment directory is organized per environment and full commit SHA:

```text
$DEPLOY_PATH/
├── .deployed-release
├── shared/
│   └── mediamtx.env
└── <full-commit-sha>/
    ├── .env
    ├── compose.yaml
    ├── compose.<environment-overlay>.yaml
    ├── infra/srs/config/srs.conf
    └── infra/mediamtx/config/mediamtx.yml
```

The release `.env` contains non-secret deployment settings. The shared
`mediamtx.env` contains publisher credentials and is mode `0600`; it is
outside the SHA directories so release retention does not duplicate secrets.
The cloud-issued certificate/key is also outside the release directories.

### GitHub administration checklist

These settings are not changed by repository files:

- **`dev` branch:** require pull requests from `feature/*`, require the CI
  validation check (select the `validate` job after its first run), prevent
  force pushes and deletion, and require review according to the team's
  policy.
- **`staging` branch:** require promotion pull requests from `dev`, successful
  CI (the `validate` job), appropriate review, and no force pushes or
  deletion.
- **`main` branch:** require promotion pull requests from `staging`, successful
  CI (the `validate` job), required production review, and no force pushes or
  deletion.
- **GitHub Environments:** create `dev`, `staging`, and `production`. Restrict
  each environment to its corresponding branch (`dev`, `staging`, or `main`).
  Configure required reviewers and any self-review restrictions for
  `production`.
- Add the environment variables and secrets listed above separately to each
  environment. Use a pre-verified value for `DEPLOY_SSH_KNOWN_HOSTS`; do not
  replace strict SSH host verification with `ssh-keyscan` at deploy time.

### Identifying and rolling back a deployment

On the target host, the marker contains the last release that completed the
Compose health wait:

```sh
cat "$DEPLOY_PATH/.deployed-release"
```

Use the GitHub Actions history for the corresponding environment to identify
an earlier successful deployment and its full commit SHA. Confirm that its
`$DEPLOY_PATH/<sha>/` directory is present before rolling back. Set
`DEPLOY_PATH` in the host's administrative shell to that environment's
configured deployment path. Run the following on that environment's host,
replacing the placeholders and choosing the matching overlay
(`compose.dev.yaml`, `compose.staging.yaml`, or `compose.prod.yaml`):

```sh
target_sha='<previous-verified-full-commit-sha>'
overlay='compose.prod.yaml'
cd "$DEPLOY_PATH/$target_sha"
docker compose --env-file .env --env-file "$DEPLOY_PATH/shared/mediamtx.env" -f compose.yaml -f "$overlay" config --quiet
docker compose --env-file .env --env-file "$DEPLOY_PATH/shared/mediamtx.env" -f compose.yaml -f "$overlay" pull
docker compose --env-file .env --env-file "$DEPLOY_PATH/shared/mediamtx.env" -f compose.yaml -f "$overlay" up -d --wait --wait-timeout 60
printf '%s\n' "$target_sha" > "$DEPLOY_PATH/.deployed-release.tmp"
mv -f "$DEPLOY_PATH/.deployed-release.tmp" "$DEPLOY_PATH/.deployed-release"
```

The marker is updated only after the previous release passes its health wait.
Rollback is a documented procedure and has not been exercised against a
deployment host.

No automatic release cleanup is configured. Before cleanup, compare candidate
directories with `.deployed-release` and successful deployment history;
retain the current release and every SHA still needed for rollback. Remove
only a specifically verified, obsolete SHA directory at a time. Never use a
wildcard cleanup command against `DEPLOY_PATH`.

The SRS image is public and does not require GHCR credentials. When private
application images are introduced, provision least-privilege GHCR pull access
for deployment hosts and add a component-specific publish workflow.

## Secrets and configuration

Only `.env.example` templates are tracked. Never commit actual `.env` files,
private keys, TLS private material, tokens, or cloud credentials. Publisher
secrets are delivered through GitHub Environment secrets and held in a
mode-restricted shared host file; certificates and private keys are
provisioned separately on the target host. Certificate and key extensions
are ignored, including files in the MediaMTX certificate directory. If a
public-only certificate must be versioned in the future, add a narrowly
scoped ignore exception and review the staged file; never allowlist or force
add private keys. The development certificate is not appropriate for
deployment.

## Validation and current limitations

Validate a configuration locally without starting containers:

```powershell
docker compose --env-file deploy/dev/.env.example -f compose.yaml -f compose.dev.yaml config --quiet
docker compose --env-file deploy/staging/.env.example -f compose.yaml -f compose.staging.yaml config --quiet
docker compose --env-file deploy/production/.env.example -f compose.yaml -f compose.prod.yaml config --quiet
```

Check the required project-name guard by running, with no `COMPOSE_PROJECT_NAME`
in the shell and no root `.env` present:

```powershell
docker compose -f compose.yaml -f compose.staging.yaml config --quiet
docker compose -f compose.yaml -f compose.prod.yaml config --quiet
```

Both commands must fail with a message naming the missing environment-specific
`COMPOSE_PROJECT_NAME`.

The deployment architecture and static configuration are implemented, but
protocol readiness and production operation have not been verified. This
workspace has no running Docker daemon, the canonical MPL-LAB-001 fixtures
and external Base Player are not present in the repository, and OpenSSL is
not installed here. Container startup, certificate handshake, codec
compatibility, playback, latency, recovery, and resource measurements are
therefore blocked. See
[`infra/mediamtx/VALIDATION.md`](infra/mediamtx/VALIDATION.md) for per-test
status and evidence. Branch protections and GitHub Environment policies
remain administrator actions. No production hosts, credentials, or
cloud-issued certificates are provisioned.

When stateful services are introduced, add environment-specific storage and
document tested backup and restore procedures before production use.

## Repository-wide Code Review Graph

The local Code Review Graph helps agents trace source dependencies and assess
change impact across this monorepo. See
[`CODE_REVIEW_GRAPH.md`](CODE_REVIEW_GRAPH.md) for indexing scope,
agent setup, local database handling, and verified commands.
