# Phase 0 Feasibility Assessment — Streaming Pipeline E2E Metrics Framework

**Recommendation: Proceed with Conditions**

---

## 1. Executive Summary

The proposed **Streaming Pipeline E2E Metrics Framework** (23 finalized primary metrics: 14 UX + 9 Media Quality, plus 2 deferred perceptual candidates) is **feasible** using the existing repository components (`benchmark/media/`, `benchmark/player/`, `compose.yaml`, `infra/srs/`, `infra/mediamtx/`, and local FFmpeg) without modifying the Base Player or canonical media fixtures.

Phase 1 implementation should **Proceed with Conditions**:
1. **Python `playwright` package** is not yet installed in the local Python 3.15 environment (`ModuleNotFoundError: No module named 'playwright'`).
2. **MediaMTX HTTP API is disabled** (`api: false` in `infra/mediamtx/config/mediamtx.yml`), limiting direct MediaMTX runtime telemetry unless enabled or supplemented by container/log inspection.
3. **Chrome codec & `rVFC` smoke test** is pending: Chrome is installed (`C:\Program Files\Google\Chrome\Application\chrome.exe`), but headless/headed H.264 + AAC/Opus playback and `requestVideoFrameCallback` behavior in Playwright must be verified as the first Phase 1 gate.
4. **Phase 1 delivers 7 directly measurable metrics** (`UX-01`, `UX-02`, `UX-04`, `UX-05`, `MQ-01`, `MQ-02`, `MQ-04`) on `RTMP → SRS → HLS` with `Media-01`.

---

## 2. Environment and Dependency Verification

| Component | Status | Verified Details |
|---|---|---|
| **Python** | **Verified** | `Python 3.15.0` installed; `pyyaml` (`yaml`) is installed. |
| **Python Playwright** | **Missing** | `import playwright` failed (`ModuleNotFoundError: No module named 'playwright'`). Must be installed in Phase 1. |
| **Chrome** | **Verified** | Installed at `C:\Program Files\Google\Chrome\Application\chrome.exe`. |
| **FFmpeg** | **Verified** | `ffmpeg version 9.1-full_build-www.gyan.dev` installed locally. |
| **Docker** | **Verified** | `Docker version 29.9.1, build dfc520d` installed locally. |
| **Node.js** | **Verified** | `v24.21.0` installed (used by `benchmark/player/` Vite dev server). |

---

## 3. Base Player & Browser/Codec Findings

- **Verified Facts (`benchmark/player/README.md`, `benchmark/player/src/mediaDiagnostics.ts`):**
  - Built with Video.js 10 + React + Vite.
  - Supports **non-interactive auto-connect** via URL query parameters: `protocol` (`hls` | `whep`), `url`, `engine`, `iceServers`, `autoconnect=1`.
  - Exposes `data-testid` selectors and `window.__PLAYER_DIAGNOSTICS__` (`protocol`, `active`, `status`, `error`, `diagnostics`).
- **Pending Verification (Assumptions):**
  - Headed/headless Chrome H.264 + AAC-LC (HLS) and H.264 + Opus (WHEP) playback under Python Playwright.
  - `HTMLVideoElement.requestVideoFrameCallback()` and `getVideoPlaybackQuality()` availability in the automated Chrome session.

---

## 4. Complete Metric Feasibility Matrix

### 4.1 User Experience Metrics (`UX-01` – `UX-13`, `UX-16`)

| ID | Metric | Classification | Required Instrumentation | Phase |
|---|---|---|---|---|
| `UX-01` | Playback Startup Time | **Directly measurable** | `collector.js` (`rVFC` + `__PLAYER_DIAGNOSTICS__`) | Phase 1 |
| `UX-02` | Playback Startup Success Rate | **Directly measurable** | `browser_driver.py` repeated trials + `collector.js` | Phase 1 |
| `UX-03` | Glass-to-Glass Latency | **Requires additional instrumentation** | Derived FFmpeg timecode/marker fixture + host clock sync | Phase 5 |
| `UX-04` | Buffering Frequency | **Directly measurable** | `collector.js` (`waiting` → `playing`) | Phase 1 |
| `UX-05` | Buffering Duration | **Directly measurable** | `collector.js` (`waiting` → `playing` duration) | Phase 1 |
| `UX-06` | Playback Stall Frequency | **Measurable with approximation** | `collector.js` 250ms–500ms `currentTime` freeze poll | Phase 6 |
| `UX-07` | Playback Interruption Frequency | **Directly measurable** | `collector.js` (`error-banner`, `status === 'error'`) | Phase 6 |
| `UX-08` | Playback Stability | **Measurable with approximation** | Derived in `ux_metrics.py` from `UX-04`..`UX-07` (inherits `approximate` when `UX-06` contributes) | Phase 6 |
| `UX-09` | Recovery Time | **Directly measurable** | Orchestrator `events.ndjson` + `collector.js` `rVFC` | Phase 6 |
| `UX-10` | Recovery Success Rate | **Directly measurable** | Repeated interruption trials in orchestrator | Phase 6 |
| `UX-11` | A/V Synchronization | **Requires additional instrumentation** | Derived flash+tone fixture or WebRTC `getStats()` | Phase 5 |
| `UX-12` | Network Adaptability | **Requires additional instrumentation** | Network impairment adapter (`tc`/proxy) + `collector.js` | Phase 6 |
| `UX-13` | Playback Control Responsiveness | **Directly measurable** | `browser_driver.py` action timestamp + `collector.js` | Phase 6 |
| `UX-16` | Concurrent Viewer Performance | **Directly measurable** | Multi-instance `browser_driver.py` (host CPU/RAM bounded) | Phase 4 |

### 4.2 Media Quality Metrics (`MQ-01` – `MQ-04`, `MQ-07` – `MQ-09`, `MQ-12`, `MQ-13`, plus Deferred `MQ-05`, `MQ-06`)

| ID | Metric | Classification | Required Instrumentation | Phase |
|---|---|---|---|---|
| `MQ-01` | Delivered Video Resolution | **Directly measurable** | `collector.js` (`videoWidth`, `videoHeight`) | Phase 1 |
| `MQ-02` | Delivered Video FPS | **Directly measurable** | `collector.js` (`rVFC` / `totalVideoFrames`) | Phase 1 |
| `MQ-03` | Delivered Video Bitrate | **Measurable with approximation** | WebRTC `getStats()` (WHEP); HLS segment capture (HLS) | Phase 5 |
| `MQ-04` | Video Frame Drop Rate | **Directly measurable** | `collector.js` (`getVideoPlaybackQuality()`) | Phase 1 |
| `MQ-05` | Video Quality Score (VMAF/SSIM) | **Requires a scope decision** | Full-reference frame-accurate viewer capture (Deferred) | Deferred |
| `MQ-06` | Audio Quality Score (ViSQOL/PESQ) | **Requires a scope decision** | Full-reference synchronized audio capture (Deferred) | Deferred |
| `MQ-07` | Audio Continuity | **Requires additional instrumentation** | Web Audio `AnalyserNode` / WebRTC `concealedSamples` | Phase 5 |
| `MQ-08` | Delivered Audio Format | **Directly measurable** | `ffprobe` on HLS segments / WebRTC `getStats()` | Phase 3 |
| `MQ-09` | Media Integrity | **Directly measurable** | `collector.js` (`MediaError`) + `ffprobe` | Phase 5 |
| `MQ-12` | GOP and Keyframe Consistency | **Requires additional instrumentation** | `ffprobe -show_frames` on HLS segments / WebRTC `keyFramesDecoded` | Phase 5 |
| `MQ-13` | Media Timestamp Continuity | **Requires additional instrumentation** | `ffprobe` PTS/DTS analysis on HLS segments | Phase 5 |

---

## 5. Infrastructure, Pipeline & Lifecycle Findings

- **SRS (`infra/srs/config/srs.conf`):** `http_api` enabled on `1985` (HTTPS `1990`); `http_server` on `8080`; `hls_path /dev/shm/srs-hls`. Ready for stream readiness and stats polling (`DIAG-ING-01`, `DIAG-INF-01`).
- **MediaMTX (`infra/mediamtx/config/mediamtx.yml`):** `api: false`, `sourceOnDemand: false` (explicitly kept `false` so MediaMTX pulls and forwards to SRS without waiting for a local MediaMTX reader). This **confirms the A1 constraint**: RTSP/RTSPS Pull requires orchestrator-managed viewer-demand and grace-period lifecycle control.
- **Canonical Media (`benchmark/media/manifest.json`):** `Media-01` (AAC-LC) and `Media-02` (Opus) must remain unmodified; derived marker fixtures are required for `UX-03`, `UX-11`, and `MQ-07` in Phase 5.

---

## 6. Final Recommendation

**Proceed with Conditions.** Install Python `playwright`, run the Chrome codec/`rVFC` smoke test as the first Phase 1 task, and proceed against `MASTER_PHASE_PLAN.md`.
