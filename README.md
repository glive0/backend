# Media Infrastructure

Media Infrastructure is a backend monorepo foundation for Development,
Staging, and Production. The initial implementation is intentionally limited
to SRS; no backend application, placeholder services, or custom container
images are included.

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
├── infra/srs/
│   ├── config/srs.conf
│   ├── certificates/README.md
│   └── README.md
├── deploy/
│   ├── dev/.env.example
│   ├── staging/.env.example
│   └── production/.env.example
└── .github/workflows/
    ├── ci.yaml
    └── deploy.yaml
```

`compose.yaml` owns common service configuration. The three environment
overlays provide environment-specific port bindings and production restart
behavior. Root Compose owns orchestration; SRS-specific configuration and
documentation live under `infra/srs/`.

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

## SRS and image promotion

SRS uses the official upstream image
`ossrs/srs:v7.0-b0@sha256:36c11cac65adac3e392da905d432df6a497e640ad58d177df958bf7e2e96386e`.
The manifest digest was checked against Docker Hub on 2026-12-07. All
environments use the same pinned image reference; no SRS image is rebuilt.

The current SRS configuration enables RTMP on port 1935 and disables the HTTP
API, HTTP server, and RTC listener. Only RTMP is published. Environment
examples bind it to `127.0.0.1`, which avoids public exposure by default.
Change that address only after reviewing host networking and firewall rules.
TLS is not configured. SRS stores no persistent media or application state in
this configuration. No numeric SRS resource limits are set because expected
stream concurrency and target-host capacity are not yet known; size and
monitor the service before production use.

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
environment-specific templates for all documented commands.

```powershell
Copy-Item deploy\dev\.env.example deploy\dev\.env
docker compose `
  -f compose.yaml `
  -f compose.dev.yaml `
  --env-file deploy/dev/.env up -d
```

Staging:

```powershell
Copy-Item deploy\staging\.env.example deploy\staging\.env
docker compose `
  -f compose.yaml `
  -f compose.staging.yaml `
  --env-file deploy/staging/.env up -d
```

Production:

```powershell
Copy-Item deploy\production\.env.example deploy\production\.env
docker compose `
  -f compose.yaml `
  -f compose.prod.yaml `
  --env-file deploy/production/.env up -d
```

Use the matching environment file and keep its `COMPOSE_PROJECT_NAME`
set to a distinct value (`media-infrastructure-dev`,
`media-infrastructure-staging`, or `media-infrastructure-production`). The
base and each overlay require `COMPOSE_PROJECT_NAME`; missing values fail
Compose configuration rather than falling back to a generic project.
Compose creates separate project networks, preventing accidental
cross-environment service discovery. Keep each environment's data, network,
credentials, deployment host, and `DEPLOY_PATH` isolated. Do not use
production credentials or data in Development or Staging. There are no
runtime secrets in the initial SRS configuration.

## CI/CD and deployment prerequisites

`ci.yaml` checks YAML syntax and validates all three Compose combinations on
pull requests and pushes to `dev`, `staging`, and `main`. It does not build
application images because no application exists.

`deploy.yaml` deploys a pushed revision over SSH to the matching GitHub
Environment (`dev`, `staging`, or `production`). It copies only the selected
Compose files and SRS configuration to
`$DEPLOY_PATH/$GITHUB_SHA/` on the target host, validates the configuration,
pulls the pinned image, then runs `docker compose up -d --wait
--wait-timeout 60`. The workflow records the full SHA in
`$DEPLOY_PATH/.deployed-release` only after Compose reports the service
healthy. If a deployment fails before then, the marker remains the last
verified release; inspect the failed run and live service before assuming
which revision is currently serving.

The target host must support Docker Compose v2.17 or newer for `up --wait`.
The workflow fails if the service does not become healthy within 60 seconds.
It also fails with an explicit prerequisite error until its selected GitHub
Environment and deployment infrastructure are configured.

Configure these values independently in each GitHub Environment:

| Environment variables | Purpose |
| --- | --- |
| `DEPLOY_HOST` | IPv4 address or DNS hostname reachable by the runner |
| `DEPLOY_USER` | Least-privilege SSH user with access to the deployment path and Docker |
| `DEPLOY_PATH` | Non-root absolute path for commit-specific deployment files |
| `COMPOSE_PROJECT_NAME` | Unique Compose project name for this environment |
| `SRS_RTMP_BIND_ADDRESS` | IPv4 interface to bind on the deployment host |
| `SRS_RTMP_PORT` | Host TCP port for RTMP |

Set `COMPOSE_PROJECT_NAME` to the distinct value shown above. Set a different
`DEPLOY_PATH` for each environment; do not share the release directory or
`.deployed-release` marker between environments. The deployment workflow
creates each release directory and its non-secret `.env` from the selected
GitHub Environment variables.

Configure these secrets independently in each Environment:

| Secret | Purpose |
| --- | --- |
| `DEPLOY_SSH_PRIVATE_KEY` | Deployment-only SSH private key |
| `DEPLOY_SSH_KNOWN_HOSTS` | Pre-verified SSH host key entry; the workflow does not trust `ssh-keyscan` output |

The target host must have Docker Engine and Docker Compose v2.17+, and the
SSH user must be authorized to use Docker and write under `DEPLOY_PATH`. The
GitHub runner must be able to reach the host.

The deployment directory is organized per environment and full commit SHA:

```text
$DEPLOY_PATH/
├── .deployed-release
└── <full-commit-sha>/
    ├── .env
    ├── compose.yaml
    ├── compose.<environment-overlay>.yaml
    └── infra/srs/config/srs.conf
```

The `.env` in a release directory is generated by the workflow from that
environment's non-secret GitHub variables. It is not copied from a developer's
local `.env`.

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
docker compose --env-file .env -f compose.yaml -f "$overlay" config --quiet
docker compose --env-file .env -f compose.yaml -f "$overlay" pull
docker compose --env-file .env -f compose.yaml -f "$overlay" up -d --wait --wait-timeout 60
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
private keys, TLS private material, tokens, or cloud credentials. Deliver
deployment secrets through GitHub Environment secrets and the deployment
host's approved secret mechanism; do not put credentials in Compose files or
the repository. Certificate and key extensions are ignored, as is the SRS
certificate directory. If a future deployment needs a public certificate in
that directory, verify it contains no private material and add that specific
public file deliberately; never force-add a private key.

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

The deployment architecture is prepared, but deployment readiness and
production operation have not been verified. This workspace has no running
Docker daemon, so container startup and runtime health checks cannot be
tested here. Branch protections and GitHub Environment policies remain
administrator actions. No application services, GHCR packages, server
credentials, TLS certificates, stateful services, or cloud infrastructure
are provisioned.

When stateful services are introduced, add environment-specific storage and
document tested backup and restore procedures before production use.
