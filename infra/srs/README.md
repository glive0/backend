# SRS primary media server

SRS is the primary media server in this repository. Root Compose files own
deployment. The official `ossrs/srs:v7.0-b0` image remains pinned to digest
`sha256:36c11cac65adac3e392da905d432df6a497e640ad58d177df958bf7e2e96386e`.
No custom image is built.

## Responsibilities

SRS owns RTMP and RTMPS ingest, SRT ingest, WHIP over HTTP/HTTPS, HLS output
and delivery, and WHEP/WebRTC playback. MediaMTX accepts RTSP/RTSPS publishers
and forwards their streams to SRS over the private Compose network using
native RTMP forwarding. RTSP and RTSPS are not enabled in SRS.

RTMP port 1935 is also published for the direct-RTMP baseline and other
explicit RTMP publishers; MediaMTX reaches the same listener as
`rtmp://srs:1935/<application>/<stream-name>` without traversing the host
port.

## Listeners and playback URLs

| Purpose | Container listener | URL / network |
| --- | --- | --- |
| RTMP ingest | TCP 1935 | `rtmp://<host>:1935/<app>/<stream>` |
| RTMPS ingest | TCP 1443 | `rtmps://<host>:1443/<app>/<stream>` |
| SRT ingest | UDP 10080 | `srt://<host>:10080?streamid=#!::r=<app>/<stream>,m=publish` |
| WHIP signaling | TCP 1985 / 1990 | `/rtc/v1/whip/?app=<app>&stream=<stream>` on HTTP / HTTPS |
| HLS delivery | TCP 8080 / 8088 | `/`-based HLS URL below |
| WebRTC media | UDP 8000 | ICE candidate advertised by `SRS_RTC_CANDIDATE` |
| WHEP signaling | TCP 1985 / 1990 | `/rtc/v1/whep/?app=<app>&stream=<stream>` on HTTP / HTTPS |

For stream `live/camera-1`, HLS is
`http://<host>:8080/live/camera-1.m3u8` or
`https://<host>:8088/live/camera-1.m3u8`. Use HTTPS for browser WHIP/WHEP
when the page is HTTPS. The configured RTC candidate must be reachable by
viewers; open UDP 8000 to the intended client networks.

SRS HTTP API raw/admin endpoints are disabled. HTTP API and HLS CORS are
enabled for browser clients; restrict listener addresses and firewall rules
to the intended ingress networks. The HTTP API is required for WHIP/WHEP.
SRS upstream labels its embedded HTTPS API and streaming server as demo-only
and recommends a reverse proxy in production. This repository keeps the
requested direct SRS HTTPS endpoints and does not add a proxy; treat that
upstream limitation as an explicit production review item.

## RAM-backed HLS

SRS writes HLS output under `/dev/shm/srs-hls`, which is a Compose tmpfs
mount. The embedded HTTP server uses that same directory as its HLS document
root. The initial sizing is `SRS_HLS_TMPFS_SIZE=512m` with a
`SRS_MEMORY_LIMIT=2g` container limit. These are starting resource limits,
not measured capacity guarantees; size them for aggregate bitrate, stream
count, and segment duration before production use.

HLS segments are ephemeral and disappear when the container stops. No
recordings or durable media are configured.

## TLS and operations

SRS reads the shared certificate pair read-only from `MEDIAMTX_CERT_DIR`.
The local development generator and production certificate procedure are
documented in
[`infra/mediamtx/certificates/README.md`](../mediamtx/certificates/README.md).
Never deploy its self-signed development certificate.

The root environment-specific Compose overlays publish the ports listed
above. Development templates bind to loopback. Staging and Production
templates are also safe loopback examples: configure host bind addresses,
candidate IP, certificates, and firewall rules before external use.

Static Compose and YAML validation results, runtime limitations, and the
protocol test register are maintained in
[`infra/mediamtx/VALIDATION.md`](../mediamtx/VALIDATION.md).
