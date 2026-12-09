# Traceability Matrices — Streaming Pipeline E2E Metrics Framework

This document provides end-to-end traceability across all **23 finalized metrics**, **5 pipeline paths (A–E)**, **15 validation scenarios (`VAL-01`–`VAL-15`)**, **8 phases (0–7)**, dependencies, and risks.

---

## H1. Metric-to-Phase Matrix

| Metric ID | Name | Category | Phase | Validation Scenario(s) | Collection Source |
|---|---|---|---|---|---|
| `UX-01` | Playback Startup Time | UX | Phase 1 | `VAL-01`, `VAL-03`, `VAL-13`..`15` | `collector.js` (`rVFC`) |
| `UX-02` | Playback Startup Success Rate | UX | Phase 1 | `VAL-01`, `VAL-08`, `VAL-12`..`15` | `browser_driver.py` + `collector.js` |
| `UX-03` | Glass-to-Glass Latency | UX | Phase 5 | `VAL-03`, `VAL-15` | Derived marker + `collector.js` |
| `UX-04` | Buffering Frequency | UX | Phase 1 | `VAL-04`, `VAL-10`, `VAL-11` | `collector.js` (`waiting`→`playing`) |
| `UX-05` | Buffering Duration | UX | Phase 1 | `VAL-04` | `collector.js` |
| `UX-06` | Playback Stall Frequency | UX | Phase 6 | `VAL-04`, `VAL-06` | `collector.js` (`currentTime` poll) |
| `UX-07` | Playback Interruption Frequency | UX | Phase 6 | `VAL-06`, `VAL-07` | `collector.js` (`error-banner`) |
| `UX-08` | Playback Stability | UX | Phase 6 | `VAL-04`, `VAL-11` | `ux_metrics.py` |
| `UX-09` | Recovery Time | UX | Phase 6 | `VAL-07` | Orchestrator + `collector.js` |
| `UX-10` | Recovery Success Rate | UX | Phase 6 | `VAL-07` | Orchestrator + `collector.js` |
| `UX-11` | A/V Synchronization | UX | Phase 5 | `VAL-02` | Derived marker / WebRTC `getStats()` |
| `UX-12` | Network Adaptability | UX | Phase 6 | `VAL-11` | Impairment adapter + `collector.js` (+ Phase 5 `MQ-03` for bitrate) |
| `UX-13` | Playback Control Responsiveness | UX | Phase 6 | `VAL-05` | `browser_driver.py` + `collector.js` |
| `UX-16` | Concurrent Viewer Performance | UX | Phase 4 | `VAL-10`, `VAL-15` | Multi-instance `browser_driver.py` |
| `MQ-01` | Delivered Video Resolution | Media Quality | Phase 1 | `VAL-01`, `VAL-02`, `VAL-15` | `collector.js` |
| `MQ-02` | Delivered Video FPS | Media Quality | Phase 1 | `VAL-01`, `VAL-02`, `VAL-10`, `VAL-15` | `collector.js` (`rVFC`) |
| `MQ-03` | Delivered Video Bitrate | Media Quality | Phase 5 | `VAL-01`, `VAL-11`, `VAL-15` | WebRTC `getStats()` / HLS segments |
| `MQ-04` | Video Frame Drop Rate | Media Quality | Phase 1 | `VAL-01`, `VAL-04`, `VAL-15` | `collector.js` (`getVideoPlaybackQuality`) |
| `MQ-07` | Audio Continuity | Media Quality | Phase 5 | `VAL-02` | Web Audio `AnalyserNode` / `getStats()` |
| `MQ-08` | Delivered Audio Format | Media Quality | Phase 3 | `VAL-02`, `VAL-12` | `ffprobe` / WebRTC `getStats()` |
| `MQ-09` | Media Integrity | Media Quality | Phase 5 | `VAL-02`, `VAL-08` | `collector.js` + `ffprobe` |
| `MQ-12` | GOP and Keyframe Consistency | Media Quality | Phase 5 | `VAL-02`, `VAL-12` | `ffprobe` / WebRTC `getStats()` |
| `MQ-13` | Media Timestamp Continuity | Media Quality | Phase 5 | `VAL-02`, `VAL-07` | `ffprobe` / `collector.js` |

*(Deferred candidates `MQ-05`, `MQ-06` are excluded from Phase 1–7 until a Phase 5 scope decision.)*

---

## H2. Pipeline-to-Capability Matrix

| Path | Publisher | Ingest | Infrastructure | Forwarding / Transcoding | Playback | Applicable Metrics |
|---|---|---|---|---|---|---|
| **Path A** | Local FFmpeg | RTMP / RTMPS / SRT | SRS | Direct | HLS | All 23 finalized metrics |
| **Path B** | Local FFmpeg | RTSP / RTSPS (Push & Pull) | MediaMTX → SRS | Orchestrated RTMP forwarder (on-demand Pull) | HLS | All 23 finalized metrics |
| **Path C** | Local FFmpeg | WHIP | MediaMTX → SRS | MediaMTX bundled FFmpeg (`-c:v copy -c:a aac`) | HLS | All 23 finalized metrics |
| **Path D** | Local FFmpeg | WHIP | MediaMTX | Direct | WHEP | All 23 finalized metrics |
| **Path E** | Local FFmpeg (shared) | WHIP | MediaMTX (+ SRS for HLS) | Dual: FFmpeg→SRS (HLS) + Direct (WHEP) | HLS + WHEP | All 23 finalized metrics (per viewer) |

---

## H3. Scenario-to-Metric Matrix

| Scenario | Primary Metrics | Supporting Diagnostics | Expected Evidence |
|---|---|---|---|
| `VAL-01` | `UX-01`, `UX-02`, `MQ-01`, `MQ-02`, `MQ-04` | `DIAG-PUB-01`, `DIAG-ING-01`, `DIAG-INF-01` | `metrics.json`, `events.ndjson`, player snapshots |
| `VAL-02` | `UX-11`, `MQ-01`, `MQ-02`, `MQ-07`..`09`, `MQ-12`, `MQ-13` | `DIAG-PUB-01`, `DIAG-TRN-01` | `ffprobe` segment logs, `AnalyserNode` logs |
| `VAL-03` | `UX-01`, `UX-03` | `DIAG-ING-02`, `DIAG-TRN-01`, `DIAG-HST-01` | Marker timestamps, `events.ndjson` |
| `VAL-04` | `UX-04`..`08`, `MQ-04` | `DIAG-INF-01`, `DIAG-HST-01` | Long-duration time-series telemetry |
| `VAL-05` | `UX-13` | `DIAG-ING-02` | Playwright action & media state timestamps |
| `VAL-06` | `UX-07` | `DIAG-PUB-02`, `DIAG-INF-01` | Publisher kill event + player error event |
| `VAL-07` | `UX-09`, `UX-10`, `MQ-13` | `DIAG-PUB-02`, `DIAG-ING-01` | Restart event + `rVFC` recovery timeline |
| `VAL-08` | `UX-02`, `MQ-09` | `DIAG-INF-01`, `DIAG-INF-02` | Isolated run directories & stream IDs |
| `VAL-09` | — (Validation check) | `DIAG-PUB-02`, `DIAG-HST-01` | Process table & WHEP `DELETE` logs |
| `VAL-10` | `UX-16`, `UX-01`, `UX-04`, `MQ-02` | `DIAG-INF-01`, `DIAG-HST-01` | Per-viewer `metrics.json` + `docker stats` |
| `VAL-11` | `UX-12`, `UX-04`, `MQ-03` | `DIAG-ING-03` | Impairment schedule + adaptation telemetry |
| `VAL-12` | `UX-02`, `MQ-08`, `MQ-12` | `DIAG-TRN-01` | Resolver rejection logs / `ffprobe` codec check |
| `VAL-13` | `UX-01`, `UX-02` | `DIAG-INF-02` | Viewer demand + pull start/grace-stop events |
| `VAL-14` | `UX-01`, `UX-02` | `DIAG-ING-02`, `DIAG-INF-02` | WHIP/WHEP HTTP & ICE/DTLS logs |
| `VAL-15` | `UX-01`, `UX-03`, `UX-16`, `MQ-01`..`04` | `DIAG-INF-01`, `DIAG-INF-02`, `DIAG-TRN-01` | Shared `events.ndjson` + dual viewer `metrics.json` |

---

## H4. Dependency Matrix

| Component | Prerequisite | Dependent Phases | Blocking Condition |
|---|---|---|---|
| Python `playwright` | `pip install playwright` + Chrome smoke test | Phases 1–7 | Missing package blocks `browser_driver.py` |
| Base Player (`benchmark/player`) | `npm run dev` on `:5173` | Phases 1–7 | Player server not running |
| SRS & MediaMTX (`compose.yaml`) | Docker Desktop running | Phases 1–7 | Compose services unhealthy |
| Derived Marker Fixtures | FFmpeg + Phase 4 complete | Phase 5 | Cannot measure `UX-03`, `UX-11` without markers |
| Impairment Tooling | Phase 4 complete | Phase 6 | Enables Phase 6 continuity/FPS (`UX-12` partial `VAL-11`); full `UX-12` bitrate adaptation & `VAL-11` closure depend on Phase 5 `MQ-03` |

---

## H5. Risk and Feasibility Register

| Risk | Affected Scope | Likelihood | Impact | Mitigation | Status |
|---|---|---|---|---|---|
| Python `playwright` not installed | Phase 1 (`browser_driver.py`) | High (Confirmed) | High | Install `playwright` as Phase 1 prerequisite | Open |
| MediaMTX `api: false` | Phases 2–4 (`DIAG-INF-02`) | High (Confirmed) | Medium | Use container logs + SRS downstream API, or enable `api: true` later | Open |
| Headless Chrome H.264/WebRTC issues | Phases 1, 3 | Medium | High | Run Chrome codec + `rVFC` smoke test at Phase 1 start; allow headed fallback | Open |
| Host/container clock skew | Phase 5 (`UX-03`) | Medium | Medium | Use unified host monotonic clock for orchestrator; document skew bound | Open |
| Host CPU/RAM limit on `N` viewers | Phase 4 (`UX-16`, `VAL-10`) | Medium | Medium | Cap `N` per host profile and record `DIAG-HST-01` | Open |
