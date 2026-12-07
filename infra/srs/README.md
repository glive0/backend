# SRS Infrastructure

## 1. Overview

SRS is the primary media server. It accepts direct RTMP, RTMPS, SRT, and
WHIP publishing, packages streams for HLS, and provides WHEP signaling and
WebRTC playback.

MediaMTX is a dedicated RTSP/RTSPS publisher gateway. It accepts RTSP or
RTSPS publishers and forwards each stream to SRS over the Compose network
using native RTMP. SRS remains responsible for viewer playback.

The flow is:

1. Publishers send media directly to SRS, or publish RTSP/RTSPS through
   MediaMTX.
2. MediaMTX forwards RTSP/RTSPS streams to SRS as RTMP without transcoding.
3. SRS provides HLS and WHEP/WebRTC playback.

## 2. Architecture and Responsibilities

| Component | Responsibilities |
| --- | --- |
| **SRS** | Primary media server; direct RTMP/RTMPS, SRT, and WHIP ingest; HLS packaging and delivery; WHEP/WebRTC playback; RTMP-to-RTC and RTC-to-RTMP bridging; SRT-to-RTMP protocol conversion. |
| **MediaMTX** | RTSP/RTSPS publisher gateway only; accepts RTSP/RTSPS publishers and forwards streams to SRS over native RTMP. It is not a viewer playback server. |

```mermaid
flowchart LR
    pubDirect["RTMP / RTMPS / SRT / WHIP publishers"] --> SRS["SRS primary media server"]
    pubRTSP["RTSP / RTSPS publishers"] --> MTX["MediaMTX publisher gateway"]
    MTX -->|"Native RTMP on Compose network"| SRS
    SRS -->|"HLS over HTTP / HTTPS"| HLS["HLS clients (including lab Base Player)"]
    SRS -->|"WHEP signaling over HTTP / HTTPS"| WHEP["WebRTC viewers"]
    SRS -->|"WebRTC media over UDP 8000"| WHEP
```

RTSP and RTSPS are not native SRS ingest protocols in this deployment.
MediaMTX owns those publisher connections and forwards them to SRS.

## 3. Supported Ingest Protocols

| Protocol | Component | Transport / Port | Purpose |
| --- | --- | --- | --- |
| RTMP | SRS | TCP 1935 | Direct publishing |
| RTMPS | SRS | TCP 1443 | TLS-protected publishing |
| SRT | SRS | UDP 10080 | Direct SRT publishing |
| WHIP | SRS | HTTP TCP 1985 / HTTPS TCP 1990 | WebRTC publishing and signaling |
| RTSP | MediaMTX | TCP 8554 | RTSP publisher gateway |
| RTSPS | MediaMTX | TCP 8322 | TLS-protected RTSP publisher gateway |

Use placeholders for hostnames and credentials; configure real publisher
credentials only in the selected environment.

| Protocol | Representative publisher URL |
| --- | --- |
| RTMP | `rtmp://<host>:1935/live/<stream>` |
| RTMPS | `rtmps://<host>:1443/live/<stream>` |
| SRT | `srt://<host>:10080?streamid=#!::r=live/<stream>,m=publish` |
| WHIP | `https://<host>:1990/rtc/v1/whip/?app=live&stream=<stream>` |
| RTSP | `rtsp://<user>:<password>@<host>:8554/live/<stream>` |
| RTSPS | `rtsps://<user>:<password>@<host>:8322/live/<stream>` |

The SRT publishing stream ID uses the form
`#!::r=<application>/<stream-name>,m=publish`. For example:
`#!::r=live/camera-1,m=publish`.

The Compose overlays publish these service ports on the host. The RTMP host
port can be changed with `SRS_RTMP_PORT`; SRS continues to listen on TCP 1935
inside the Compose network.

## 4. Playback and Delivery

| Output | Transport / port | Representative URL or behavior |
| --- | --- | --- |
| HLS | HTTP TCP 8080 / HTTPS TCP 8088 | `https://<host>:8088/live/<stream>.m3u8` |
| WHEP signaling | HTTP TCP 1985 / HTTPS TCP 1990 | `https://<host>:1990/rtc/v1/whep/?app=live&stream=<stream>` |
| WebRTC media | UDP 8000 | ICE/media transport; the advertised address comes from `SRS_RTC_CANDIDATE`. |

For HTTP playback, replace `https` and port `8088` with `http` and port
`8080`. HTTP WHEP signaling uses port 1985. Use HTTPS signaling when the
viewer page is served over HTTPS. The configured RTC candidate must advertise
an address reachable by viewers, and UDP 8000 must be reachable through the
applicable network firewalls.

The HLS configuration uses a 2-second fragment duration and a 10-second
playlist window. Those settings do not guarantee end-to-end latency.
Generated HLS files are written to `/dev/shm/srs-hls`, a RAM-backed Compose
tmpfs; they are ephemeral and are not durable storage.

Video.js is the common Base Player used by our labs for HLS playback.

SRS also bridges RTMP to WebRTC and WebRTC to RTMP. These are protocol
bridging paths; they do not imply codec transcoding.

## 5. Media Processing Capabilities and Boundaries

| Implemented | Not currently implemented |
| --- | --- |
| RTMP/RTMPS, SRT, WHIP, RTSP, and RTSPS ingest paths as described above | Codec transcoding |
| SRT-to-RTMP protocol conversion | Multi-resolution or adaptive-bitrate generation |
| RTMP-to-WebRTC and WebRTC-to-RTMP bridging | Persistent recording or replay |
| HLS packaging and delivery | Durable media storage |
| RTSP/RTSPS gateway forwarding through MediaMTX | CDN integration |

Protocol conversion and bridging change how a stream is transported; they do
not transcode its audio or video codecs. HLS output and MediaMTX forwarding
therefore depend on codecs accepted by the receiving SRS path.

## 6. MediaMTX Gateway Behaviour

The gateway uses the official
`bluenviron/mediamtx:1.20.0` image pinned by digest
`sha256:86e63af28616d5e5a18540d7b031b6510bd4cbf1a3c7d224f9e2976f02aefbfb`.
Its release-matched configuration is
[`../mediamtx/config/mediamtx.yml`](../mediamtx/config/mediamtx.yml).

- RTSP encryption is `optional`, so the TCP 8554 listener accepts plain
  RTSP and the TCP 8322 listener accepts RTSPS. RTSP media transport is TCP;
  UDP and multicast transports are not enabled.
- The publisher username and password are injected through Compose as
  `MTX_AUTHINTERNALUSERS_0_USER` and
  `MTX_AUTHINTERNALUSERS_0_PASS`, sourced from
  `MEDIAMTX_PUBLISH_USERNAME` and `MEDIAMTX_PUBLISH_PASSWORD`.
- Native forwarding targets `rtmp://srs:1935/$MTX_PATH`. The path variable
  preserves the publisher path, for example
  `rtsp://<user>:<password>@<host>:8554/live/camera-1` forwards to
  `rtmp://srs:1935/live/camera-1`.
- `overridePublisher: false` prevents a new publisher from replacing an
  active publisher on the same path.
- In the pinned MediaMTX v1.20.0 native forwarder, a failed destination is
  retried every five seconds. A publisher that reconnects starts a new
  forwarding session. See the [MediaMTX operations reference](../mediamtx/README.md)
  for the version-matched upstream references.
- The MediaMTX API, metrics, pprof, playback, recording, and unrelated
  protocols are disabled. The gateway is not configured for RTMP, HLS,
  WebRTC, SRT, or MoQ service.

Plain RTSP does not encrypt media or Basic Auth credentials. Use RTSPS
outside trusted networks and restrict publisher access with network ACLs or
firewall rules.

## 7. Infrastructure and Runtime Configuration

Both components use official images pinned by version and digest:

| Component | Image |
| --- | --- |
| SRS | `ossrs/srs:v7.0-b0@sha256:36c11cac65adac3e392da905d432df6a497e640ad58d177df958bf7e2e96386e` |
| MediaMTX | `bluenviron/mediamtx:1.20.0@sha256:86e63af28616d5e5a18540d7b031b6510bd4cbf1a3c7d224f9e2976f02aefbfb` |

Root Docker Compose files are the deployment authority. The services share
a private, project-scoped `media` bridge network; MediaMTX forwards to SRS
by the service name `srs` and internal RTMP port 1935. The SRS and MediaMTX
configuration files and the certificate directory are mounted read-only.
Configuration file paths can be selected independently; the defaults are
the canonical repository configs.

| Setting | Purpose and default |
| --- | --- |
| `COMPOSE_PROJECT_NAME` | Required unique Compose project name; templates provide an environment-specific value. |
| `SRS_RTMP_BIND_ADDRESS` | Host bind address for published SRS RTMP; templates use `127.0.0.1`. |
| `SRS_RTMP_PORT` | Host port mapped to SRS container TCP 1935; templates use `1935`. |
| `SRS_BIND_ADDRESS` | Host bind address for SRS RTMPS, SRT, API/signaling, HLS, and WebRTC media ports; templates use `127.0.0.1`. |
| `SRS_RTC_CANDIDATE` | Address SRS advertises for WebRTC ICE; templates use `127.0.0.1`. Set a viewer-reachable address where needed. |
| `SRS_MEMORY_LIMIT` | SRS container memory limit; default `2g`. |
| `SRS_HLS_TMPFS_SIZE` | Size limit for `/dev/shm/srs-hls`; default `512m`. |
| `SRS_CONFIG_FILE` | Host-side SRS config path; defaults to `./infra/srs/config/srs.conf`. |
| `MEDIAMTX_BIND_ADDRESS` | Host bind address for MediaMTX TCP 8554 and 8322; templates use `127.0.0.1`. |
| `MEDIAMTX_CONFIG_FILE` | Host-side MediaMTX config path; defaults to `./infra/mediamtx/config/mediamtx.yml`. |
| `MEDIAMTX_CERT_DIR` | Host directory containing `server.crt` and `server.key`, mounted read-only into both containers. |
| `MEDIAMTX_PUBLISH_USERNAME` / `MEDIAMTX_PUBLISH_PASSWORD` | MediaMTX publisher credentials, injected by Compose; use environment-specific secrets outside local development. |

MediaMTX has a 512 MiB container memory limit. SRS and MediaMTX use
`unless-stopped` restart policies by default; the production overlay changes
both to `always`. SRS has a TCP health check on its RTMP listener. MediaMTX
depends on SRS becoming healthy; the MediaMTX image has no in-container
health-check utility, so Compose checks that it remains running rather than
performing a protocol-level health check.

The SRS memory limit, MediaMTX memory limit, and HLS tmpfs size are initial
configuration limits, not measured capacity guarantees.

## 8. Security and Network Considerations

- Provide a valid certificate and private key in `MEDIAMTX_CERT_DIR`.
  Compose mounts the directory read-only at `/etc/media-certs` for SRS and
  `/certs` for MediaMTX. The SRS config uses this pair for RTMPS and its
  embedded HTTPS listeners; MediaMTX uses it for RTSPS.
- Generate local development certificates with
  [`../mediamtx/generate-dev-certs.ps1`](../mediamtx/generate-dev-certs.ps1)
  as documented in
  [`../mediamtx/certificates/README.md`](../mediamtx/certificates/README.md).
  Never reuse self-signed development certificates in staging or production;
  provision suitable deployment certificates instead.
- MediaMTX publisher authentication is enabled through Compose environment
  variables. Plain RTSP does not protect the credentials in transit; prefer
  RTSPS beyond trusted networks and apply network restrictions.
- SRS's HTTP API listener is enabled on TCP 1985 and HTTPS 1990 because
  WHIP/WHEP signaling uses these endpoints. API authentication is disabled
  in the current config, while `raw_api` and reload access are disabled.
  Bind these ports only to intended networks and restrict them with firewall
  rules; do not treat the listener as a public management endpoint.
- HLS and API CORS are enabled in the SRS config. CORS is not an access
  control boundary; use listener binding and network policy to restrict
  access.
- The host ports in the provided environment templates bind to loopback.
  Configure deliberate host bind addresses and firewall rules before making
  services reachable externally. WebRTC also requires reachable UDP 8000
  and a suitable `SRS_RTC_CANDIDATE`.
- SRS upstream marks its embedded HTTPS API and streaming endpoints as
  demo-only and recommends a reverse proxy for production. This repository
  retains direct HTTPS listeners and does not provide that proxy; review the
  upstream limitation before production use.

## 9. Current Limitations and Future Scope

Current limitations:

- No codec transcoding, adaptive-bitrate generation, recording/replay,
  durable media storage, or CDN integration is configured.
- The validated H.264/Opus RTSP-to-MediaMTX-to-RTMP-to-SRS route is not
  compatible with SRS HLS output: SRS rejects Opus on this RTMP path. No
  transcoder or alternate relay is configured to work around that limit.
- Direct WHIP ingestion and WHEP session establishment were validated for
  the tested H.264/Opus stream, but HLS output was unavailable in that test;
  its cause was not established. Do not infer WHIP ingest failure from the
  missing HLS output.
- No measured maximum concurrency, capacity, or guaranteed end-to-end
  latency is documented.

Potential future work, **not implemented**, may include FFmpeg-based
transcoding, multi-resolution output, persistent storage such as Cloudflare
R2, CDN delivery, recording and replay, and capacity or concurrency
benchmarking.

## 10. Validation and Operational References

- [Root architecture and deployment overview](../../README.md)
- [MediaMTX gateway operations](../mediamtx/README.md)
- [MediaMTX validation register](../mediamtx/VALIDATION.md)
- [Root Compose definition](../../compose.yaml)
- [Development Compose overlay](../../compose.dev.yaml)
- [Staging Compose overlay](../../compose.staging.yaml)
- [Production Compose overlay](../../compose.prod.yaml)
- [Canonical SRS config](./config/srs.conf)

The MediaMTX validation register contains detailed protocol and runtime
evidence. This README summarizes SRS responsibilities, ports, configuration,
security boundaries, and current limitations without duplicating that
register.
