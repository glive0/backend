# MediaMTX RTSP/RTSPS gateway

MediaMTX is a dedicated RTSP/RTSPS publisher gateway, not a viewer playback
server. It uses the official `bluenviron/mediamtx:1.20.0` image pinned to
manifest digest
`sha256:86e63af28616d5e5a18540d7b031b6510bd4cbf1a3c7d224f9e2976f02aefbfb`.
The release-matched configuration is
[`config/mediamtx.yml`](config/mediamtx.yml). No custom image or external
relay process is used.

## Topology and responsibilities

```text
RTSP publisher :8554 ─┐
                      ├─> MediaMTX ── native RTMP on private Compose network ──> SRS :1935
RTSPS publisher :8322 ┘                                                        │
                                                                               ├─ HLS :8080 / :8088
                                                                               └─ WHEP :1985 / :1990 + ICE/UDP :8000
```

MediaMTX publishes only TCP 8554 and 8322 for its gateway role. It has no
public RTMP, HLS, WebRTC, SRT, MoQ, control API, metrics, or recording
listener. Both containers share the project-scoped `media` Docker network.
SRS RTMP 1935 is published separately for direct RTMP ingest/baseline testing;
the gateway forwards directly to `srs:1935` inside the network.

## Publisher path and forwarding

MediaMTX 1.20.0 supports `pathDefaults.forward` with native RTMP destinations.
The configured destination is:

```yaml
forward:
  - dest: rtmp://srs:1935/$MTX_PATH
```

The path variable preserves the complete publisher path. For example:

| Publisher URL | SRS ingest URL | HLS playback URL |
| --- | --- | --- |
| `rtsp://<user>:<password>@<host>:8554/live/camera-1` | `rtmp://srs:1935/live/camera-1` | `https://<host>:8088/live/camera-1.m3u8` |
| `rtsps://<user>:<password>@<host>:8322/live/camera-1` | `rtmp://srs:1935/live/camera-1` | `https://<host>:8088/live/camera-1.m3u8` |

Each distinct `<app>/<stream>` path forwards independently, so paths such as
`live/camera-1` and `live/camera-2` do not collide. A second publisher cannot
replace an active publisher on the same path. MediaMTX's native forwarder
retries a failed destination every five seconds and starts a new forward
when a publisher reconnects. It preserves codecs as far as RTMP and the
receiving SRS configuration allow; it does not transcode.

These settings are from the pinned v1.20.0 configuration and forward
implementation, not a newer release:
[configuration](https://github.com/bluenviron/mediamtx/blob/v1.20.0/mediamtx.yml),
[forwarding reference](https://github.com/bluenviron/mediamtx/blob/v1.20.0/docs/2-features/11-forward.md),
[RTMP destination test](https://github.com/bluenviron/mediamtx/blob/v1.20.0/internal/forward/manager_test.go).

## RTSP, RTSPS, and authentication

The service enables RTSP encryption mode `optional`, which accepts plain
RTSP and RTSPS, and restricts media transport to TCP. The listeners are
TCP 8554 (RTSP) and TCP 8322 (RTSPS). UDP RTP/RTCP and multicast listeners
are not enabled.
Compose applies a 512 MiB MediaMTX memory limit as an initial resource cap;
it is not a measured capacity guarantee.

Internal authentication grants only the configured user permission to
publish. The username and password are injected into MediaMTX through
`MTX_AUTHINTERNALUSERS_0_USER` and
`MTX_AUTHINTERNALUSERS_0_PASS`; no real credentials are stored in the
configuration or repository. For local use, replace the example values in
the ignored environment file. For deployment, configure
`MEDIAMTX_PUBLISH_USERNAME` and `MEDIAMTX_PUBLISH_PASSWORD` as separate
GitHub Environment secrets. Passwords must be 32-128 characters from
letters, digits, underscore, and hyphen; an example generation command is
`openssl rand -hex 32`.

RTSP over plain TCP does not encrypt media or Basic-auth credentials. Use
RTSPS outside trusted networks. Even with RTSPS, use network ACLs to restrict
publisher access to the intended clients.

## TLS certificates

The repeatable local development procedure is in
[`certificates/README.md`](certificates/README.md), with the script at
[`generate-dev-certs.ps1`](generate-dev-certs.ps1). The certificate/key
directory is mounted read-only into both containers. Do not commit generated
private keys or use self-signed development material in Staging or
Production.

For deployment, provision cloud-issued PEM certificate and private key
files on the target host in a protected directory and configure
`MEDIAMTX_CERT_DIR` to its absolute path. The deployment workflow verifies
that both files exist but does not transfer or create production
certificates. Include the required intermediate certificates in
`server.crt`. Recreate SRS and MediaMTX after renewal so both reload the
new files.

## Ports and firewall

Allow only the required ports from intended networks. MediaMTX requires:

| Port | Protocol | Purpose |
| --- | --- | --- |
| 8554 | TCP | RTSP publisher signaling and interleaved media |
| 8322 | TCP | RTSPS publisher signaling and interleaved media |

SRS ports, including HTTP/HTTPS HLS and WHIP/WHEP signaling plus UDP ICE,
are listed in [`infra/srs/README.md`](../srs/README.md). Do not expose
MediaMTX RTMP or other unused listeners.

## Local operation

From the repository root, copy `deploy/dev/.env.example` to
`deploy/dev/.env`, set a unique publisher password, then generate the local
certificate. Start and inspect the development stack:

```powershell
Copy-Item deploy\dev\.env.example deploy\dev\.env
# Edit deploy\dev\.env and set MEDIAMTX_PUBLISH_PASSWORD to a random secret.
.\infra\mediamtx\generate-dev-certs.ps1
docker compose --env-file deploy\dev\.env -f compose.yaml -f compose.dev.yaml config --quiet
docker compose --env-file deploy\dev\.env -f compose.yaml -f compose.dev.yaml up -d --wait --wait-timeout 60
docker compose --env-file deploy\dev\.env -f compose.yaml -f compose.dev.yaml logs --follow mediamtx srs
```

Compose waits for SRS's RTMP health check and for MediaMTX to remain running.
The official MediaMTX image is `scratch`-based and contains no shell or
probe utility, so it has no synthetic in-container health check. Validate
publisher handshake and forwarding using the runtime test register before
considering the gateway ready.

Runtime protocol, codec, TLS, reconnect, stream-isolation, and external Base
Player tests are tracked in
[`VALIDATION.md`](VALIDATION.md). They are not represented as passed until
run against the canonical fixtures and an available Docker host.
