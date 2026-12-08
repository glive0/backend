# OpalLive Media Infrastructure (`infra/`)

Authoritative reference for the **MediaPipelineLayer** streaming infrastructure composed of **SRS** (`ossrs/srs:v7.0-b0`) and **MediaMTX** (`bluenviron/mediamtx:1.20.0-ffmpeg`).

---

## 1. Infrastructure Overview

- **SRS (Single Instance)** — `ossrs/srs:v7.0-b0@sha256:36c11cac65adac3e392da905d432df6a497e640ad58d177df958bf7e2e96386e`
  - **Role:** Primary RTMP/RTMPS/SRT ingest, HLS packaging (`/dev/shm/srs-hls`, `hls_fragment 2s`, `hls_window 10s`), and HLS origin delivery (`:8080` HTTP / `:8088` HTTPS) for downstream Cloudflare R2/CDN delivery.
  - **Config:** [srs.conf](file:///D:/oplbackend/infra/srs/config/srs.conf)
- **MediaMTX (Single Instance)** — `bluenviron/mediamtx:1.20.0-ffmpeg@sha256:4be33da5a77ca41d9052b58a8fe4708c4908d901bd604253fa56dd3257833809`
  - **Role:** RTSP/RTSPS ingest (`:8554` / `:8322`), WHIP ingest & WHEP playback (`:8889/tcp`, `:8189/udp`), RTMP forwarding (`rtmp://srs:1935/$MTX_PATH`) to SRS, and bundled FFmpeg (`8.1.2`) execution for WHIP-to-HLS (Opus → AAC) transcoding.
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
| **4. RTSP → HLS** | RTSP (`:8554`) | MediaMTX | RTMP forward → SRS | SRS HLS (`:8080`) | HLS → Base Player | **PASS** |
| **5. RTSPS → HLS** | RTSPS (`:8322`) | MediaMTX | RTMP forward → SRS | SRS HLS (`:8080`) | HLS → Base Player | **PASS** |
| **6. WHIP → HLS** | WHIP (`:8889/tcp`, `:8189/udp`) | MediaMTX | RTSP → bundled FFmpeg (`-c:v copy -c:a aac`) → SRS RTMP | SRS HLS (`:8080`) | HLS → Base Player | **PASS** |
| **7. WHIP → WHEP** | WHIP (`:8889/tcp`, `:8189/udp`) | MediaMTX | — | MediaMTX WHEP (`:8889/tcp`, `:8189/udp`) | WHEP → Base Player | **PASS** |
| **8. Simultaneous WHIP → HLS + WHEP** | One WHIP Publisher | MediaMTX | Branch A: bundled FFmpeg → SRS HLS<br>Branch B: MediaMTX WHEP | SRS HLS + MediaMTX WHEP | HLS + WHEP → Base Player | **PASS** |

---

## 3. Infrastructure Capability Matrix

| Capability | SRS | MediaMTX |
|---|---|---|
| **RTMP ingest** | Supported and validated | Not used in current architecture |
| **RTMPS ingest** | Supported and validated | Not used in current architecture |
| **SRT ingest** | Supported and validated | Not used in current architecture |
| **RTSP ingest** | Not used in current architecture | Supported and validated |
| **RTSPS ingest** | Not used in current architecture | Supported and validated |
| **WHIP ingest** | Not used in final selected route | Supported and validated |
| **WHEP playback** | Not used in final selected route | Supported and validated |
| **HLS packaging** | Supported and validated | Not used in current architecture |
| **RTMP forwarding** | Receives forwarded stream | Supported and validated |
| **RTSP stream exposure for FFmpeg** | Not applicable | Supported and validated |
| **Opus-to-AAC conversion** | Not used in current architecture | Bundled FFmpeg processing path |
| **Simultaneous HLS and WHEP delivery** | Participates through HLS branch | Coordinates both branches |

---

## 4. Functional Validation Results

All 10 pre-commit functional checks passed:
- **RTMP / RTMPS / SRT → SRS → HLS:** PASS
- **RTSP / RTSPS → MediaMTX → SRS → HLS:** PASS
- **WHIP → MediaMTX → bundled FFmpeg → SRS → HLS:** PASS
- **WHIP → MediaMTX → WHEP:** PASS
- **Simultaneous WHIP → HLS + WHEP:** PASS
- **Independent viewer reconnect & publisher stop/restart:** PASS

> **Scope note:** This is a functional integration validation only — not performance, load, scalability, high-availability, or capacity certification.

---

## 5. Configuration & Security Notes

- **Environment Overlays:** `deploy/dev/.env.example`, `deploy/staging/.env.example`, `deploy/production/.env.example` define environment-specific bind IPs (`SRS_BIND_ADDRESS`, `MEDIAMTX_BIND_ADDRESS`, `MEDIAMTX_WEBRTC_UDP_BIND_ADDRESS`) and WebRTC ICE candidates (`SRS_RTC_CANDIDATE`, `MEDIAMTX_WEBRTC_ADDITIONAL_HOSTS`).
- **Authentication:** `mediamtx.yml` uses `authMethod: internal` with separate publisher (`publish` + `read`) and viewer (`read` scoped to `~^live/`) permissions. Production authentication integration remains a future task.
- **Deployment Prerequisites:** Staging and production `.env` files must supply real host bind IPs, public WebRTC ICE host IPs, TLS certificates, and rotated credentials before deployment. Never commit private `.env` files or secrets.
