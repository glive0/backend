# MediaMTX Streaming Server (Paths B, C, and D)

MediaMTX handles **RTSP/RTSPS → HLS (Path B)**, **WHIP → HLS (Path C)**, and **WHIP → WHEP (Path D)** independently without forwarding streams to SRS. It uses `bluenviron/mediamtx:1.20.0-ffmpeg` pinned to `sha256:4be33da5a77ca41d9052b58a8fe4708c4908d901bd604253fa56dd3257833809` with [`config/mediamtx.yml`](config/mediamtx.yml).

## Topology and path separation

```text
RTSP :8554 / RTSPS :8322  ──► MediaMTX (live/<key>)      ──► MediaMTX HLS :8888 (/dev/shm/mediamtx-hls/live/)
WHIP :8889                ──► MediaMTX (rtc/<key>)       ──► WHEP :8889 + UDP :8189 (no FFmpeg, no HLS)
WHIP :8889                ──► MediaMTX (hls/<key>)       ──┬► WHEP :8889 (original H.264 + Opus)
                                                           └► FFmpeg (H.264 copy, Opus→AAC) ──► whip_hls/<key> ──► MediaMTX HLS :8888
```

- **HLS (`:8888`):** `hlsVariant: mpegts`, `hlsSegmentDuration: 2s`, `hlsSegmentCount: 8`, `hlsDirectory: /dev/shm/mediamtx-hls`, `hlsAlwaysRemux: false`, `hlsMuxerCloseAfter: 60s`.
- **API (`:9997`) & Metrics (`:9998`):** Enabled with `authMethod: internal` (`publisher` role holds `api` and `metrics` permissions).
- **No SRS forwarding:** `pathDefaults` has no `forward` or `runOnAvailable`; FFmpeg is scoped strictly to `~^hls/.+$`.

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
