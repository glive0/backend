# OpalLive Benchmark Workspace (`benchmark/`)

Authoritative overview of the **MediaPipelineLayer** benchmark media, Base Player, and functional E2E validation history.

---

## 1. Directory Structure

- **`benchmark/media/`** — Canonical media fixtures (`Media-01`: 720p30 H.264 + AAC-LC; `Media-02`: 720p30 H.264 + Opus), `manifest.json`, SHA-256 validation (`scripts/validate-media.ps1`), and setup scripts (`scripts/setup-media.ps1`). See [media/README.md](file:///D:/oplbackend/benchmark/media/README.md).
- **`benchmark/player/`** — Base Player (Video.js 10 + React + Vite + Playwright E2E) supporting HLS (`hlsjs`) and WHEP (`WebRTC`) playback with `window.__PLAYER_DIAGNOSTICS__`. See [player/README.md](file:///D:/oplbackend/benchmark/player/README.md).

---

## 2. Consolidated Achievements & Lab History

1. **Canonical Media Integrity (`Media-01`, `Media-02`):** Both fixtures verified against `manifest.json` SHA-256 checksums via `validate-media.ps1`.
2. **SRS Direct Ingest & MediaMTX Gateway (`INFRA_READINESS.md`):**
   - **RTMP, RTMPS, SRT → SRS → HLS → Base Player:** **PASS**
   - **RTSP, RTSPS (Push & Pull) → MediaMTX → SRS → HLS → Base Player:** **PASS**
3. **SRS `v7.0-b0` WHIP-to-HLS Investigation:**
   - Confirmed `ossrs/srs:v7.0-b0` (`7.0.218`) is built with `--ffmpeg-opus=off` and `--sys-ffmpeg=off`.
   - `rtc_to_rtmp` → HLS stalled with `audio_frames: 0` and repeated PLI keyframe requests (`*.ts.tmp` unfinalized, `.m3u8` `404`), whereas direct `RTMP → HLS` passed.
   - `ossrs/srs:6` (`6.0.196`) exhibited the same `--ffmpeg-opus=off` limitation.
4. **MediaMTX WHIP + Opus Solution (Experiments 1–3):**
   - **Experiment 1 (`WHIP → MediaMTX → bundled FFmpeg 8.1.2 (-c:v copy -c:a aac) → SRS → HLS → Base Player`):** **WORKING**
   - **Experiment 2 (`WHIP → MediaMTX → WHEP → Base Player`):** **WORKING** (with `live/` read permission and `MEDIAMTX_WEBRTC_ADDITIONAL_HOSTS`)
   - **Experiment 3 (`Single WHIP Publisher → Simultaneous HLS + WHEP`):** **WORKING** (including independent WHEP/HLS viewer disconnect/reconnect and clean publisher shutdown).
5. **Final Pre-Commit Validation:** All 5 E2E scenarios (RTMP, RTMPS, SRT, RTSP, RTSPS, WHIP→HLS, WHIP→WHEP, and Simultaneous WHIP Dual Delivery) **PASS**.
