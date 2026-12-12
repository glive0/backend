# Streaming Pipeline E2E Metrics, Diagnostics & Validation Catalogue

> [!NOTE]
> **Document Status:** Authoritative Metric & Validation Catalogue (Phase 0 Master Scope).  
> All IDs defined here (`UX-*`, `MQ-*`, `DIAG-*`, `VAL-*`) are the single source of truth across `README.md`, `FEASIBILITY.md`, `MASTER_PHASE_PLAN.md`, and `TRACEABILITY.md`.

---

## 1. Metric Disposition Summary

Every candidate from prior discussions has been audited and assigned an explicit disposition. **No candidate was silently dropped.**

- **Final Primary Metrics:** **23** (**14 UX Metrics** + **9 Media Quality Metrics**)
- **Submetrics:** **1** (`MQ-10` → Submetric of `MQ-01`/`MQ-02`/`MQ-03`)
- **Reclassified to Supporting Diagnostics / Validation Checks:** **3** (`UX-14`, `UX-15`, `MQ-11`)
- **Deferred Candidates (Scope Decision Required):** **2** (`MQ-05`, `MQ-06`)

### 1.1 UX Metric Candidate Dispositions (`UX-01` – `UX-16`)

| ID | Candidate Name | Disposition | Rationale / Distinction |
|---|---|---|---|
| `UX-01` | Playback Startup Time | **Final Primary Metric** | Core viewer wait time from initiation to first rendered frame. |
| `UX-02` | Playback Startup Success Rate | **Final Primary Metric** | Reliability of cold-start playback across repeated trials. |
| `UX-03` | Glass-to-Glass Latency | **Final Primary Metric** | End-to-end source-to-viewer delay. |
| `UX-04` | Buffering Frequency | **Final Primary Metric** | Count of post-startup buffer-exhaustion (`waiting`) episodes. |
| `UX-05` | Buffering Duration | **Final Primary Metric** | Cumulative buffering time and rebuffer ratio. |
| `UX-06` | Playback Stall Frequency | **Final Primary Metric** | Distinct from `UX-04`: `currentTime` freeze > threshold without an explicit buffering/network-empty event (e.g., decoder stall). |
| `UX-07` | Playback Interruption Frequency | **Final Primary Metric** | Distinct from `UX-04`/`UX-06`: stream-level drop, fatal error, or publisher disconnect interrupting active playback. |
| `UX-08` | Playback Stability | **Final Primary Metric** | Composite stability rate over long-duration runs (% of active time without stalls/interruptions). |
| `UX-09` | Recovery Time | **Final Primary Metric** | Elapsed time from interruption trigger to stable playback resumption. |
| `UX-10` | Recovery Success Rate | **Final Primary Metric** | Distinct from `UX-09`: % of interruption trials that successfully recover within timeout. |
| `UX-11` | A/V Synchronization | **Final Primary Metric** | Audio/video presentation timing offset and drift. |
| `UX-12` | Network Adaptability | **Final Primary Metric** | Playback continuity and bitrate/FPS adaptation under controlled network impairment. |
| `UX-13` | Playback Control Responsiveness | **Final Primary Metric** | Latency of Play/Pause/Resume/Stop UI actions to actual media state change. |
| `UX-14` | Session Establishment Time | **Supporting Pipeline Diagnostic** (`DIAG-ING-02`) | Measures signaling/handshake time (WHIP/WHEP/RTMP/RTSP); contributes to `UX-01` but is an infrastructure/transport diagnostic, not a viewer-perceived frame metric. |
| `UX-15` | Session Termination and Cleanup Time | **End-to-End Validation Check** (`VAL-09`) | Operational resource-leak and teardown check, not a viewer-experience metric. |
| `UX-16` | Concurrent Viewer Performance | **Final Primary Metric** | Viewer-side UX degradation (`UX-01`, `UX-04`, `MQ-02`) as concurrent viewer count scales. |

### 1.2 Media Quality Metric Candidate Dispositions (`MQ-01` – `MQ-13`)

| ID | Candidate Name | Disposition | Rationale / Distinction |
|---|---|---|---|
| `MQ-01` | Delivered Video Resolution | **Final Primary Metric** | Actual decoded/rendered `videoWidth x videoHeight` (not configured resolution). |
| `MQ-02` | Delivered Video FPS | **Final Primary Metric** | Actual rendered frame rate observed at the player. |
| `MQ-03` | Delivered Video Bitrate | **Final Primary Metric** | Actual received/decoded video bitrate at the viewer (not configured publisher bitrate). |
| `MQ-04` | Video Frame Drop Rate | **Final Primary Metric** | Player-side `droppedVideoFrames / totalVideoFrames` (distinct from pipeline-side drops). |
| `MQ-05` | Video Quality Score | **Deferred Candidate** | Perceptual full-reference scoring (VMAF/SSIM) requires synchronized frame-accurate viewer capture; deferred for Phase 5 scope decision. |
| `MQ-06` | Audio Quality Score | **Deferred Candidate** | Perceptual audio scoring (ViSQOL/PESQ) requires synchronized audio capture; deferred for Phase 5 scope decision. |
| `MQ-07` | Audio Continuity | **Final Primary Metric** | Detects audio gaps, starvation, or silence while video is playing. |
| `MQ-08` | Delivered Audio Format | **Final Primary Metric** | Verifies actual delivered audio codec, sample rate, and channels (e.g., AAC-LC vs. Opus). |
| `MQ-09` | Media Integrity | **Final Primary Metric** | Verifies track validity, zero decode errors, and absence of bitstream corruption. |
| `MQ-10` | Video Quality Consistency | **Submetric of `MQ-01`/`MQ-02`/`MQ-03`** | Reported as variance/min-max/IQR of resolution, FPS, and bitrate over the measurement window. |
| `MQ-11` | Audio/Video Stream Validation | **End-to-End Validation Check** (`VAL-02`) | Binary pass/fail check that both audio and video tracks are present and decodable. |
| `MQ-12` | GOP and Keyframe Consistency | **Final Primary Metric** | Actual delivered keyframe interval (crucial for HLS segment boundaries and WebRTC PLI recovery). |
| `MQ-13` | Media Timestamp Continuity | **Final Primary Metric** | PTS/DTS monotonicity and absence of unexpected timestamp jumps/resets. |

---

## 2. Final Primary Metric Catalogue

> [!NOTE]
> **Acceptance Thresholds:** Criteria below distinguish **Baseline Targets** (expected on healthy canonical runs), **Configurable Thresholds** (experiment-level parameters such as `startup_timeout_sec`, `stall_threshold_ms`, `recovery_timeout_sec`), and **Protocol-Specific Expectations** (e.g., HLS segment latency vs. WHEP sub-second latency; AAC-LC on HLS vs. Opus on WHEP).

### 2.1 User Experience (UX) Metrics (14)

| ID | Name | Purpose & Definition | Formula / Unit | Start / End Conditions | Collection Source & Instrumentation | Paths | Fixture | Sampling | Accuracy & Limitations | Feasibility | Phase | Validation | Acceptance Criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `UX-01` | **Playback Startup Time** | Time from playback initiation to first presented video frame | `t_first_frame - t_init` (`ms`) | Start: `autoconnect` / Play click; End: first `requestVideoFrameCallback` (or `playing` + `videoWidth>0`) | `collector.js` (`rVFC`, `window.__PLAYER_DIAGNOSTICS__`) | A–E | `Media-01`/`02` | Per trial | High (`direct` via `rVFC`; `approximate` if `playing` fallback) | Directly measurable | Phase 1 | `VAL-01`, `VAL-03` | Recorded with `direct` status; `t < timeout` |
| `UX-02` | **Playback Startup Success Rate** | % of cold-start trials that render first frame within timeout without fatal error | `(success_trials / total_trials) * 100` (`%`) | Start: trial begin; End: `UX-01` success or `startup_timeout_sec` | `browser_driver.py` + `collector.js` | A–E | `Media-01`/`02` | N repeated trials | High (`direct`) | Directly measurable | Phase 1 | `VAL-01` | 100% on baseline healthy paths |
| `UX-03` | **Glass-to-Glass Latency** | Source-to-viewer end-to-end delay | `t_viewer_render - t_source_encode` (`ms`) | Start: source frame timestamp; End: viewer frame render | Derived marker fixture + `collector.js` frame/OCR or metadata probe | A–E | Derived marker | Periodic (e.g., 1s) | Requires clock sync & derived fixture; `not_measured` without markers | Requires additional instrumentation | Phase 5 | `VAL-03` | Measured with documented clock-skew bound |
| `UX-04` | **Buffering Frequency** | Count of distinct post-startup buffer-exhaustion episodes | `count(waiting -> playing)` (`count`) | Start: after `UX-01`; End: session end | `collector.js` (`waiting`, `playing`, `status === 'buffering'`) | A–E | `Media-01`/`02` | Continuous event | High (`direct`) | Directly measurable | Phase 1 | `VAL-04` | `0` on healthy baseline |
| `UX-05` | **Buffering Duration** | Total post-startup buffering time & rebuffer ratio | `sum(t_playing - t_waiting)` (`ms`), `buf_ms / active_ms` (`%`) | Start: `waiting`; End: `playing` | `collector.js` | A–E | `Media-01`/`02` | Continuous event | High (`direct`) | Directly measurable | Phase 1 | `VAL-04` | Rebuffer ratio `< 1%` on baseline |
| `UX-06` | **Playback Stall Frequency** | Count of `currentTime` freezes > threshold without `waiting` event | `count(freeze > threshold_ms)` (`count`) | Start: `currentTime` unchanged > threshold; End: `currentTime` advances | `collector.js` (250ms–500ms poll of `currentTime`) | A–E | `Media-01`/`02` | 250ms poll | `approximate` (poll-interval quantization) | Directly measurable | Phase 6 | `VAL-04`, `VAL-06` | `0` on healthy baseline |
| `UX-07` | **Playback Interruption Frequency** | Count of stream-level drops or fatal player errors | `count(error \| stream_drop)` (`count`) | Start: active playback; End: session end | `collector.js` (`error-banner`, `status === 'error'`) | A–E | `Media-01`/`02` | Continuous event | High (`direct`) | Directly measurable | Phase 6 | `VAL-06`, `VAL-07` | `0` on healthy baseline |
| `UX-08` | **Playback Stability** | % of scheduled active viewing time free of buffering, stalls, and interruptions (without double-counting overlapping periods). Interruption intervals start at `error`/`stream_drop` and end on stable recovery (or extend through scheduled session end if unrecovered). `scheduled_active_ms` is measured from `UX-01` completion to the configured scheduled session end so unexpected early termination cannot artificially inflate stability. | `(1 - duration(union(buf, stall, interrupt)) / scheduled_active_ms) * 100` (`%`) | Start: `UX-01` complete; End: configured scheduled session end (excludes intentional pre-start & post-termination) | `ux_metrics.py` (interval union of `UX-04`..`UX-07`) | A–E | `Media-01`/`02` | Per run | Inherits lowest quality classification of contributing inputs (e.g., `approximate` if `UX-06` contributes) | Measurable with approximation | Phase 6 | `VAL-04` | `>= 99%` baseline target on healthy long-duration run |
| `UX-09` | **Recovery Time** | Time from controlled interruption trigger to stable playback resumption | `t_stable_resume - t_interrupt` (`ms`) | Start: orchestrator interruption; End: `rVFC` advancing for stability window | Orchestrator `events.ndjson` + `collector.js` | A–E | `Media-01`/`02` | Per interruption | Requires unified host clock | Directly measurable (Phase 6) | Phase 6 | `VAL-07` | Resumes within configured recovery SLA |
| `UX-10` | **Recovery Success Rate** | % of interruption trials that recover within `recovery_timeout_sec` | `(recovered / total_interruptions) * 100` (`%`) | Start: interruption; End: recovery or timeout | Orchestrator + `collector.js` | A–E | `Media-01`/`02` | N trials | High (`direct`) | Directly measurable (Phase 6) | Phase 6 | `VAL-07` | `100%` for supported restart scenarios |
| `UX-11` | **A/V Synchronization** | Audio/video presentation timing offset and drift | `t_audio_present - t_video_present` (`ms`) | Continuous or periodic marker pairs | Derived flash+tone fixture + Web Audio / WebRTC `getStats()` | A–E | Derived marker | Periodic | Requires marker fixture or WebRTC stats | Requires additional instrumentation | Phase 5 | `VAL-02` | `|offset| <= 45ms` |
| `UX-12` | **Network Adaptability** | Playback continuity & bitrate/FPS adaptation under network impairment | Delta in `UX-04`, `UX-08`, `MQ-02` (Phase 6), plus `MQ-03` (once Phase 5 available) | Start: impairment applied; End: steady state | Impairment adapter + `collector.js` | A–E | `Media-01`/`02` | Per impairment step | Phase 6 evaluates continuity/FPS; full bitrate adaptation requires Phase 5 `MQ-03` | Requires additional instrumentation | Phase 6 | `VAL-11` | No fatal error under configured packet loss/bw cap |
| `UX-13` | **Playback Control Responsiveness** | Delay from UI control (Play/Pause/Resume/Stop) to media state change | `t_media_state - t_ui_action` (`ms`) | Start: Playwright click/key; End: `paused`/`playing` event | `browser_driver.py` + `collector.js` | A–E | `Media-01`/`02` | Per action | High (`direct`) | Directly measurable | Phase 6 | `VAL-05` | `< 500ms` for local controls |
| `UX-16` | **Concurrent Viewer Performance** | UX/Quality metrics as a function of concurrent viewer count `N` | Vector of `(UX-01, UX-04, MQ-02)` at `N` viewers | Start: `N` viewers launched; End: steady-state window | Multi-instance `browser_driver.py` + `player_collector.py` | A–E | `Media-01`/`02` | Per concurrency level | Limited by host CPU/RAM for `N` Chrome instances | Directly measurable (host-bounded) | Phase 4 | `VAL-10` | No degradation at target `N` |

### 2.2 Media Quality (MQ) Metrics (9)

| ID | Name | Purpose & Definition | Formula / Unit | Start / End Conditions | Collection Source & Instrumentation | Paths | Fixture | Sampling | Accuracy & Limitations | Feasibility | Phase | Validation | Acceptance Criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `MQ-01` | **Delivered Video Resolution** | Actual decoded/rendered video dimensions | `videoWidth x videoHeight` (`px`) | Active playback | `collector.js` (`video.videoWidth`, `videoHeight`, `__PLAYER_DIAGNOSTICS__`) | A–E | `Media-01`/`02` | 1s poll | High (`direct`) | Directly measurable | Phase 1 | `VAL-01`, `VAL-02` | Matches `1280x720` for canonical fixtures |
| `MQ-02` | **Delivered Video FPS** | Actual rendered frame rate at the player | `delta(presentedFrames) / delta(t)` (`fps`) | Active playback | `collector.js` (`rVFC` or `getVideoPlaybackQuality().totalVideoFrames`) | A–E | `Media-01`/`02` | 1s window | High (`direct` via `rVFC`) | Directly measurable | Phase 1 | `VAL-01`, `VAL-02` | `>= 29.0 fps` for 30fps fixtures |
| `MQ-03` | **Delivered Video Bitrate** | Actual received/decoded video bitrate at viewer | `delta(bytesReceived) * 8 / delta(t)` (`kbps`) | Active playback | WebRTC `getStats()` (WHEP); HLS segment/bytes via `media_collector.py` (HLS) | A–E | `Media-01`/`02` | Per segment / 1s | `direct` (WHEP `getStats`), `approximate` (HLS segment size) | Measurable with approximation (HLS) / Direct (WHEP) | Phase 5 | `VAL-01`, `VAL-11` | Within tolerance of source bitrate |
| `MQ-04` | **Video Frame Drop Rate** | % of decoded frames dropped by player/renderer | `(droppedVideoFrames / totalVideoFrames) * 100` (`%`) | Active playback | `collector.js` (`video.getVideoPlaybackQuality()`) | A–E | `Media-01`/`02` | 1s poll | Player-side only; must not be confused with pipeline drops | Directly measurable | Phase 1 | `VAL-01`, `VAL-04` | `< 1%` on healthy baseline |
| `MQ-07` | **Audio Continuity** | % of active playback time with continuous, non-starved audio | `(1 - audio_gap_ms / active_ms) * 100` (`%`) | Active playback | Web Audio `AnalyserNode` + WebRTC `getStats()` (`concealedSamples`) | A–E | `Media-01`/`02` or continuous tone | 100ms–250ms | Cannot be inferred from video; requires audio-aware hook | Requires additional instrumentation | Phase 5 | `VAL-02` | `>= 99.5%` continuity |
| `MQ-08` | **Delivered Audio Format** | Actual delivered audio codec, sample rate, and channels | `{codec, sampleRateHz, channels}` | Stream active | `ffprobe` on captured HLS segments / WebRTC `getStats()` (`codec`) | A–E | `Media-01`/`02` | Once per run | High (`direct`) | Directly measurable | Phase 3 | `VAL-02`, `VAL-12` | Matches protocol expectation: AAC-LC (HLS) or Opus (WHEP) |
| `MQ-09` | **Media Integrity** | Absence of decode errors, corrupt frames, or invalid tracks | `decode_error_count == 0` (`bool`/`count`) | Active playback | `collector.js` (`video.error`, `MediaError`) + `ffprobe` | A–E | `Media-01`/`02` | Continuous | High (`direct`) | Directly measurable | Phase 5 | `VAL-02` | `0` decode/bitstream errors |
| `MQ-12` | **GOP and Keyframe Consistency** | Actual delivered keyframe interval | `mean/max(keyframe_interval_sec)` (`s` / `frames`) | Stream active | `ffprobe -show_frames` on captured HLS segments / WebRTC `keyFramesDecoded` | A–E | `Media-01`/`02` | Per segment / run | Requires segment capture (HLS) or `getStats()` (WHEP) | Requires additional instrumentation | Phase 5 | `VAL-02`, `VAL-12` | Matches configured GOP (2s / 60 frames) |
| `MQ-13` | **Media Timestamp Continuity** | PTS/DTS monotonicity without unexpected jumps/resets | `count(pts_discontinuity)` (`count`) | Stream active | `ffprobe` on captured HLS segments / `collector.js` `currentTime` jumps | A–E | `Media-01`/`02` | Per segment / run | `direct` via `ffprobe` on HLS; `approximate` on WHEP | Requires additional instrumentation | Phase 5 | `VAL-02`, `VAL-07` | `0` unexpected PTS/DTS resets |

---

## 3. Supporting Pipeline Diagnostics (`DIAG-*`)

Diagnostics are **supporting evidence** only—never primary UX or Media Quality metrics.

| Category | ID | Diagnostic | Observation Source | Primary Metrics Explained |
|---|---|---|---|---|
| **Publisher** | `DIAG-PUB-01` | Actual publishing bitrate, FPS, GOP, encoding config | FFmpeg stderr/progress log | `UX-03`, `MQ-02`, `MQ-03`, `MQ-12` |
| **Publisher** | `DIAG-PUB-02` | Publisher connect/disconnect & process health | `publisher_manager.sh` + `events.ndjson` | `UX-02`, `UX-07`, `UX-09` |
| **Ingest & Transport** | `DIAG-ING-01` | Ingest readiness & stream live verification | SRS HTTP API (`1985`) / MediaMTX logs | `UX-02` (separates ingest vs. player failure) |
| **Ingest & Transport** | `DIAG-ING-02` | Session establishment / signaling time (ex-`UX-14`) | `browser_driver.py` / `collector.js` / WHIP-WHEP HTTP timing | `UX-01` |
| **Ingest & Transport** | `DIAG-ING-03` | Packet loss, jitter, throughput, transport errors | WebRTC `getStats()`, FFmpeg/SRT/RTSP logs | `UX-04`, `UX-06`, `MQ-04`, `MQ-07` |
| **Streaming Infra** | `DIAG-INF-01` | SRS active streams, clients, bitrate, health | SRS HTTP API (`/api/v1/streams/`, `/api/v1/clients/`) | `UX-02`, `UX-16`, `MQ-03` |
| **Streaming Infra** | `DIAG-INF-02` | MediaMTX paths, sources, readers, forwarding lifecycle | MediaMTX logs (or API if enabled) | `UX-01`, `UX-02` (Path B/C/D/E) |
| **Transcoding/Fwd** | `DIAG-TRN-01` | Opus-to-AAC conversion performance, errors, delay | MediaMTX bundled FFmpeg logs | `UX-03`, `UX-11`, `MQ-07`, `MQ-08` |
| **Host & Infra** | `DIAG-HST-01` | Host/container CPU, memory, Compose readiness, clock skew | `docker stats`, `environment.json`, host clock | `UX-16`, `MQ-04` |

---

## 4. End-to-End Validation Scenario Catalogue (`VAL-01` – `VAL-15`)

| ID | Scenario | Objective | Paths | Key Metrics | Supporting Diagnostics | Acceptance Criteria |
|---|---|---|---|---|---|---|
| `VAL-01` | **End-to-End Integration** | Verify full publish → infra → playback → metrics flow | A–E | `UX-01`, `UX-02`, `MQ-01`, `MQ-02`, `MQ-04` | `DIAG-PUB-01`, `DIAG-ING-01`, `DIAG-INF-01` | `UX-02 = 100%`, `MQ-01 = 1280x720`, `MQ-02 >= 29fps` |
| `VAL-02` | **Audio/Video Validation** | Verify A/V track presence, codec, sync, and audio continuity | A–E | `UX-11`, `MQ-01`, `MQ-02`, `MQ-07`..`MQ-09`, `MQ-12`, `MQ-13` | `DIAG-PUB-01`, `DIAG-TRN-01` | `MQ-09 = 0` errors, `MQ-07 >= 99.5%`, `|UX-11| <= 45ms` |
| `VAL-03` | **Playback Latency** | Measure startup and G2G latency across protocols | A–E | `UX-01`, `UX-03` | `DIAG-ING-02`, `DIAG-TRN-01`, `DIAG-HST-01` | `UX-01` & `UX-03` recorded with `direct` status |
| `VAL-04` | **Long-Duration Stability** | Verify sustained playback without buffering/stalls/drops | A–E | `UX-04`..`UX-08`, `MQ-04` | `DIAG-INF-01`, `DIAG-HST-01` | `UX-08 >= 99%`, `MQ-04 < 1%` |
| `VAL-05` | **Player Controls** | Verify Start, Pause, Resume, Stop responsiveness | A–E | `UX-13` | `DIAG-ING-02` | `UX-13 < 500ms` |
| `VAL-06` | **Publisher Disconnection** | Verify clean detection of publisher drop | A–E | `UX-07` | `DIAG-PUB-02`, `DIAG-INF-01` | Player reports error/ended; no hang |
| `VAL-07` | **Recovery after Publisher Restart** | Verify playback recovery after controlled publisher restart | A–E | `UX-09`, `UX-10`, `MQ-13` | `DIAG-PUB-02`, `DIAG-ING-01` | `UX-10 = 100%`, `UX-09 <= SLA` |
| `VAL-08` | **Session Isolation** | Verify concurrent/sequential runs do not cross-contaminate | A–E | `UX-02`, `MQ-09` | `DIAG-INF-01`, `DIAG-INF-02` | Zero cross-stream artifacts |
| `VAL-09` | **Session Cleanup** | Verify zero leaked FFmpeg, Chrome, or WHEP sessions (ex-`UX-15`) | A–E | — (Validation check) | `DIAG-PUB-02`, `DIAG-HST-01` | Zero orphan processes/sessions after teardown |
| `VAL-10` | **Concurrent Viewer Behaviour** | Measure UX/Quality as viewer count `N` increases | A–E | `UX-16`, `UX-01`, `UX-04`, `MQ-02` | `DIAG-INF-01`, `DIAG-HST-01` | Target `N` viewers sustained within SLA |
| `VAL-11` | **Network Impairment & Adaptability** | Measure behavior under packet loss / bandwidth cap | A–E | `UX-12`, `UX-04`, `MQ-03` | `DIAG-ING-03` | Graceful adaptation without fatal crash |
| `VAL-12` | **Protocol & Codec Compatibility** | Verify `Media-01` (AAC) and `Media-02` (Opus) path rules | A–E | `UX-02`, `MQ-08`, `MQ-12` | `DIAG-TRN-01` | Invalid combos rejected at Resolve/Validate gate |
| `VAL-13` | **RTSP/RTSPS On-Demand Pull Lifecycle** | Verify viewer-demand-driven pull start & grace-period stop | B | `UX-01`, `UX-02` | `DIAG-INF-02` | Pull starts only on viewer demand; stops after grace period |
| `VAL-14` | **WHIP/WHEP Session Lifecycle** | Verify WHIP publish, WHEP `DELETE` teardown, ICE/DTLS | C, D, E | `UX-01`, `UX-02` | `DIAG-ING-02`, `DIAG-INF-02` | Clean WHIP/WHEP session setup & teardown |
| `VAL-15` | **HLS & WHEP Dual Delivery** | Verify single WHIP publisher serving HLS + WHEP simultaneously | E | `UX-01`, `UX-03`, `UX-16`, `MQ-01`..`MQ-04` | `DIAG-INF-01`, `DIAG-INF-02`, `DIAG-TRN-01` | Independent metrics for both viewers on shared timeline |

## Metric Validity & Measurement Clarifications (Corrective Baseline)

- **`UX-07` (Playback Interruption Frequency):** Counts genuine playback interruptions across applicable stages (including controlled disconnect/restart events in Stage 3), not only Stage 1 error events.
- **`UX-08` (Playback Stability):** Computed over the clean baseline observation window and retains `quality: "approximate"` because `UX-06` stall detection uses 250 ms polling.
- **`UX-09` / `UX-10` (Recovery Time & Success Rate):** Measured strictly from **viewer-side playback resumption** (`rVFCFrameCount` / `currentTime` advancement after `interrupt_t_ms`), never publisher/SRS ingest readiness.
- **`UX-12` (Network Adaptability):** Compares equivalent 1-viewer impaired playback against 1-viewer clean baseline (`fps_delta`, `bitrate_delta_kbps`, `buffering_freq_delta`). Single-rendition HLS runs are explicitly classified as `single_rendition_impairment_response`, not ABR.
- **`UX-16` (Concurrent Viewer Performance):** Aggregates per-viewer `startup_time_ms`, `startup_success`, `fps`, `drop_rate_pct`, `buffering_freq`, `stability_pct`, and `worst_viewer_id`.
- **`MQ-02` (Delivered Video FPS):** Excludes `paused: true` samples and `paused_intervals` from active duration, and is tagged `measurement_type: "browser_rendered_fps"` to distinguish it from media stream FPS.
