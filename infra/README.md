# OpalLive Media Infrastructure (`infra/`)

Authoritative reference for the **MediaPipelineLayer** streaming infrastructure composed of **SRS** (`ossrs/srs:v7.0-b0`) and **MediaMTX** (`bluenviron/mediamtx:1.20.0-ffmpeg`).

---

## 1. Infrastructure Overview

- **SRS (Single Instance)** — `ossrs/srs:v7.0-b0@sha256:36c11cac65adac3e392da905d432df6a497e640ad58d177df958bf7e2e96386e` (Path A exclusively)
  - **Role:** RTMP (`:1935`), RTMPS (`:1443`), and SRT (`:10080/udp`) ingest, HLS packaging (`/dev/shm/srs-hls`, `hls_fragment 2s`, `hls_window 16s`), and HLS origin delivery (`:8080` HTTP / `:8088` HTTPS) for downstream Cloudflare R2/CDN delivery.
  - **Config:** [srs.conf](file:///D:/oplbackend/infra/srs/config/srs.conf)
- **MediaMTX (Single Instance)** — `bluenviron/mediamtx:1.20.0-ffmpeg@sha256:4be33da5a77ca41d9052b58a8fe4708c4908d901bd604253fa56dd3257833809` (Paths B, C, D)
  - **Role:** RTSP/RTSPS ingest & on-demand pull (`:8554` / `:8322`), WHIP ingest & WHEP playback (`:8889/tcp`, `:8189/udp`), independent MediaMTX HLS generation (`/dev/shm/mediamtx-hls`, `:8888/tcp`, `hlsVariant: mpegts`), HTTP API (`:9997`) & Prometheus metrics (`:9998`), and bundled FFmpeg (`8.1.2`) execution for WHIP-to-HLS (Opus → AAC) internal audio conversion (`hls/<key>` → `whip_hls/<key>`). No normal production forwarding to SRS.
  - **Config:** [mediamtx.yml](file:///D:/oplbackend/infra/mediamtx/config/mediamtx.yml)
- **Compose Structure:**
  - Base: [compose.yaml](file:///D:/oplbackend/compose.yaml) (`media` bridge network, tmpfs `/dev/shm/srs-hls`)
  - Overlays: [compose.dev.yaml](file:///D:/oplbackend/compose.dev.yaml), [compose.staging.yaml](file:///D:/oplbackend/compose.staging.yaml), [compose.prod.yaml](file:///D:/oplbackend/compose.prod.yaml)
- **Base Player:** `D:\oplbackend\benchmark\player` (Video.js 10 + React, HLS & WHEP).

---

## 2. Supported Streaming Paths

| Path | Publisher Protocol | Ingest | Forwarding / Processing | Packaging / Delivery | Playback | Result |
|---|---|---|---|---|---|---|
| **1. RTMP → HLS** | RTMP (`:1935`) | SRS | — | SRS HLS (`:8080`) | HLS → Base Player | **PASS** |
| **2. RTMPS → HLS** | RTMPS (`:1443`) | SRS | — | SRS HLS (`:8080`) | HLS → Base Player | **PASS** |
| **3. SRT → HLS** | SRT (`:10080/udp`) | SRS | — | SRS HLS (`:8080`) | HLS → Base Player | **PASS** |
| **4. RTSP → HLS** | RTSP (`:8554`) | MediaMTX (`live/<key>`) | Direct MediaMTX HLS | MediaMTX HLS (`:8888`, `/dev/shm/mediamtx-hls/live/`) | HLS → Base Player | **PASS** |
| **5. RTSPS → HLS** | RTSPS (`:8322`) | MediaMTX (`live/<key>`) | Direct MediaMTX HLS | MediaMTX HLS (`:8888`, `/dev/shm/mediamtx-hls/live/`) | HLS → Base Player | **PASS** |
| **6. WHIP → HLS** | WHIP (`:8889/tcp`, `:8189/udp`) | MediaMTX (`hls/<key>`) | Internal FFmpeg (`-c:v copy -c:a aac`) → `whip_hls/<key>` | MediaMTX HLS (`:8888`, `/dev/shm/mediamtx-hls/whip_hls/`) | HLS → Base Player | **PASS** |
| **7. WHIP → WHEP** | WHIP (`:8889/tcp`, `:8189/udp`) | MediaMTX (`rtc/<key>`) | — | MediaMTX WHEP (`:8889/tcp`, `:8189/udp`) | WHEP → Base Player | **PASS** |
| **8. Simultaneous WHIP → HLS + WHEP** | One WHIP Publisher (`hls/<key>`) | MediaMTX | Branch A: Internal FFmpeg → `whip_hls/<key>` HLS<br>Branch B: Direct WHEP (`hls/<key>`) | MediaMTX HLS (`:8888`) + WHEP (`:8889`) | HLS + WHEP → Base Player | **Verified (see notes)** |

---

## 3. Infrastructure Capability Matrix

| Capability | SRS | MediaMTX |
|---|---|---|
| **RTMP / RTMPS / SRT ingest** | Supported and validated (Path A) | Not used |
| **RTSP / RTSPS ingest** | Not used | Supported and validated (Path B) |
| **WHIP ingest & WHEP playback** | Not used | Supported and validated (Paths C & D) |
| **HLS packaging** | Path A (`/dev/shm/srs-hls`, `:8080`/`:8088`) | Paths B & C (`/dev/shm/mediamtx-hls`, `:8888`) |
| **Opus-to-AAC audio conversion** | Not used | Bundled FFmpeg (`hls/<key>` → `whip_hls/<key>`) |
| **Simultaneous WHIP → HLS + WHEP** | Not used | Single WHIP ingest (`hls/<key>`) feeds both |

---

## 4. Functional Validation Results

- **Path A — RTMP / RTMPS / SRT → SRS → HLS:** PASS (`UX-02: 100.0%`, `0` errors)
- **Path B — RTSP → MediaMTX → HLS:** PASS (`UX-02: 100.0%`, `0` errors, no SRS)
- **Path C — WHIP → MediaMTX (`hls/<key>` → FFmpeg Opus→AAC → `whip_hls/<key>`) → HLS:** PASS (`UX-02: 100.0%`, `0` errors, no SRS)
- **Path D — WHIP → MediaMTX (`rtc/<key>`) → WHEP:** PASS (`UX-02: 100.0%`, `0` errors, no FFmpeg/HLS/SRS)
- **Simultaneous WHIP → WHEP + HLS (5-minute test):** PASS (`1` WHIP publisher, `1` FFmpeg process, `UX-02: 100.0%` on both legs, `0` decode errors, `0` orphan FFmpeg processes after disconnect)

> **Scope note:** This is a functional integration validation only — not performance, load, scalability, high-availability, or capacity certification.

---

## 5. Configuration & Security Notes

- **Environment Overlays:** `deploy/dev/.env.example`, `deploy/staging/.env.example`, `deploy/production/.env.example` define environment-specific bind IPs (`SRS_BIND_ADDRESS`, `MEDIAMTX_BIND_ADDRESS`, `MEDIAMTX_WEBRTC_UDP_BIND_ADDRESS`), memory limits (`SRS_MEMORY_LIMIT`, `MEDIAMTX_MEMORY_LIMIT`), and MediaMTX WebRTC ICE candidates (`MEDIAMTX_WEBRTC_ADDITIONAL_HOSTS`).
- **Kubernetes Readiness:** Both services log to stdout/stderr in the foreground, mount configs and TLS certs read-only, write HLS segments to in-memory tmpfs (`emptyDir: { medium: Memory }`), and run with `no-new-privileges` + `cap_drop: [ALL]`. Keep internal API/metrics ports (`SRS :1985/:1990`, `MediaMTX :9997/:9998`) `ClusterIP`-only with `NetworkPolicy` (SRS probe: `httpGet /api/v1/versions` on `:1985`; MediaMTX probe: `tcpSocket :9997`). Because HLS state lives in per-pod memory, run each origin as a single-replica `StatefulSet` (or `Deployment` with `Recreate`) until edge/origin routing is added.
- **Authentication:** `mediamtx.yml` uses `authMethod: internal` with separate `publisher` (`publish`, `read`, `api`, `metrics`) and `any` (`read` scoped to `~^(live|hls|whip_hls|rtc)/`) permissions. Production authentication integration remains a future task.
- **Deployment Prerequisites:** Staging and production `.env` files must supply real host bind IPs, public WebRTC ICE host IPs, TLS certificates, and rotated credentials before deployment. Never commit private `.env` files or secrets.
