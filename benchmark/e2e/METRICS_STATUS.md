# E2E Metrics Implementation & Verification Status (`benchmark/e2e`)

**Last Updated:** `2026-12-10`  
**Scope of Live Verification:** Live-verified metrics below are backed by `runs/20261210T163403Z_phase1_rtmp_hls` (Phase 1 `RTMP → SRS → HLS` only). They are **not** yet live-verified across Paths B–E.

**Status Legend (Implementation Maturity vs. Verification Evidence):**
- **Live-verified:** Actual E2E execution evidence demonstrates that the metric collector captures valid raw observations and the calculator produces a valid result.
- **Implemented:** Required collection and calculation logic exists. Unit-test coverage and live E2E verification are tracked separately.
- **Partial:** One or more required collection mechanisms or integrations are not wired, preventing complete metric collection.

**Immediate Execution Priorities:**
1. **`UX-07`:** Controlled interruption E2E verification (`VAL-06`) and negative-control test.
2. **`UX-08`:** Stage A independent calculation verification, followed by Stage B full E2E verification (`VAL-04`).
3. **`UX-06`:** Implement `currentTime` freeze polling in `collector.js` to provide complete stall observations.

---

## 1. UX Metrics (14)

| ID | UX Metric | Status | Reasons | Actions / Proposed |
|---|---|---|---|---|
| `UX-01` | Playback Startup Time | **Live-verified** | `rVFC` captures first rendered frame; `playing_fallback` approximate fallback is available (`20261210T163403Z_phase1_rtmp_hls`). | Complete for Path A (`RTMP → HLS`) — extend live E2E runs across Paths B–E. |
| `UX-02` | Playback Startup Success Rate | **Live-verified** | `browser_driver.py` + `ux_metrics.py` capture playback startup success (`20261210T163403Z_phase1_rtmp_hls`). | Complete for Path A (`RTMP → HLS`) — add repeated cold-start trial loop and extend to Paths B–E. |
| `UX-03` | Glass-to-Glass Latency | **Partial** | `marker_generator.py` and `compute_phase5_timing_metrics()` exist; viewer-side OCR/timecode collection is not wired in `collector.js`. | Wire viewer-side timecode/OCR probe in `collector.js` and run `VAL-03` with derived marker fixture. |
| `UX-04` | Buffering Frequency | **Live-verified** | `collector.js` + `ux_metrics.py` capture post-startup buffering events (`20261210T163403Z_phase1_rtmp_hls`). | Complete for Path A (`RTMP → HLS`) — extend live E2E runs across Paths B–E. |
| `UX-05` | Buffering Duration | **Live-verified** | `collector.js` + `ux_metrics.py` capture buffering start/end times and duration (`20261210T163403Z_phase1_rtmp_hls`). | Complete for Path A (`RTMP → HLS`) — extend live E2E runs across Paths B–E. |
| `UX-06` | Playback Stall Frequency | **Partial** | `compute_phase6_recovery_metrics()` exists (unit-tested); `currentTime` freeze polling is not wired in `collector.js`. | Add 250ms–500ms `currentTime` freeze poller in `collector.js` and run `VAL-04`/`VAL-06`. |
| `UX-07` | Playback Interruption Frequency | **Implemented** | Error/drop events are captured in `collector.js` and calculator exists in `recovery_metrics.py`; live E2E verification is not yet recorded. | 1) Execute controlled publisher-disconnect (`VAL-06`); 2) Confirm interruption event, timestamps & classification; 3) Verify count vs. actual events; 4) Run normal-playback negative control (0 false interruptions); 5) Check for duplicate error/drop double-counting. |
| `UX-08` | Playback Stability | **Implemented** | Interval-union calculator (`merge_intervals()`) exists and is unit-tested; live verification not yet recorded and accuracy depends on contributing inputs (`UX-06`). | **Stage A (Independent):** Test known/overlapping/empty/boundary intervals, denominator, and missing/approximate input quality. **Stage B (Full E2E):** Execute `VAL-04` once `UX-06` is wired, verify intervals/stability, and ensure missing `UX-06` never fabricates `0`. |
| `UX-09` | Recovery Time | **Partial** | Calculator exists in `recovery_metrics.py` (unit-tested); orchestrator interruption/recovery trigger is not wired. | Wire controlled publisher restart trigger in `run_experiment.ps1` and run `VAL-07`. |
| `UX-10` | Recovery Success Rate | **Partial** | Calculator exists in `recovery_metrics.py` (unit-tested); orchestrator interruption/recovery trigger is not wired. | Wire repeated interruption trials in `run_experiment.ps1` and run `VAL-07`. |
| `UX-11` | A/V Synchronization | **Partial** | `compute_phase5_timing_metrics()` exists (unit-tested); A/V synchronization samples are not collected. | Clarify reference clock & measurement methodology first; validate flash/tone marker vs. WebRTC `estimatedPlayoutTimestamp` (not interchangeable without validation) before wiring `VAL-02`. |
| `UX-12` | Network Adaptability | **Partial** | `compute_network_adaptability()` exists (unit-tested for partial & full `VAL-11`); network impairment adapter is not wired. | Implement network impairment adapter (`tc`/proxy) and run `VAL-11`. |
| `UX-13` | Playback Control Responsiveness | **Partial** | Calculator exists in `recovery_metrics.py` (unit-tested); Playwright UI action timing is not wired. | Wire Playwright Play/Pause/Resume/Stop action timestamps in `browser_driver.py` and run `VAL-05`. |
| `UX-16` | Concurrent Viewer Performance | **Partial** | Single-viewer `browser_driver.py` exists; parallel multi-viewer launcher is not wired in `run_experiment.ps1`. | Add parallel viewer launcher in `run_experiment.ps1`; run `VAL-10` (concurrent viewers) and `VAL-15` (HLS/WHEP dual delivery) as separate scenarios with separate evidence. |

---

## 2. MQ Metrics (9)

| ID | MQ Metric | Status | Reasons | Actions / Proposed |
|---|---|---|---|---|
| `MQ-01` | Delivered Video Resolution | **Live-verified** | `collector.js` + `media_quality_metrics.py` capture delivered `videoWidth x videoHeight` (`20261210T163403Z_phase1_rtmp_hls`). | Complete for Path A (`RTMP → HLS`) — extend live E2E runs across Paths B–E. |
| `MQ-02` | Delivered Video FPS | **Live-verified** | `rVFC` in `collector.js` captures delivered video frame progression (`20261210T163403Z_phase1_rtmp_hls`). | Complete for Path A (`RTMP → HLS`) — extend live E2E runs across Paths B–E. |
| `MQ-03` | Delivered Video Bitrate | **Partial** | Calculator supports `direct` WHEP and `approximate` HLS; WebRTC `getStats()` and HLS segment capture are not wired. | Keep separate: wire WebRTC `getStats()` (`direct`) for WHEP in `collector.js`, and segment-based bitrate (`approximate`, using media data & measured segment duration) for HLS in `media_collector.py`. |
| `MQ-04` | Video Frame Drop Rate | **Live-verified** | `collector.js` uses `getVideoPlaybackQuality()` (`droppedVideoFrames / totalVideoFrames`) (`20261210T163403Z_phase1_rtmp_hls`). | Complete for Path A (`RTMP → HLS`) — extend live E2E runs across Paths B–E. |
| `MQ-07` | Audio Continuity | **Partial** | `compute_phase5_mq_metrics()` exists (unit-tested); Web Audio `AnalyserNode` collection is not wired in `collector.js`. | Wire `AnalyserNode` silence/dropout detector in `collector.js` and run `VAL-02`. |
| `MQ-08` | Delivered Audio Format | **Implemented** | `ffprobe` segment inspection (`media_collector.py`) is implemented; live E2E verification is not yet recorded. | Run `VAL-02` & `VAL-12` on HLS (AAC-LC) and WHEP (Opus) to record live evidence. |
| `MQ-09` | Media Integrity | **Implemented** | `collector.js` error capture and `compute_phase5_mq_metrics()` exist (unit-tested); live verification is not yet recorded. | Run `VAL-02` & `VAL-08` to record live E2E evidence. |
| `MQ-12` | GOP and Keyframe Consistency | **Partial** | Calculator exists in `media_quality_metrics.py` (unit-tested); keyframe interval parser is not wired in `media_collector.py`. | Add `ffprobe -show_frames` keyframe interval parser in `media_collector.py` and run `VAL-02`/`VAL-12`. |
| `MQ-13` | Media Timestamp Continuity | **Partial** | Calculator exists in `media_quality_metrics.py` (unit-tested); PTS/DTS jump detector is not wired in `media_collector.py`. | Add PTS/DTS discontinuity detector in `media_collector.py` and run `VAL-02`/`VAL-07`. |

---

## 3. Category-wise Summary

| Status | UX | MQ | Total |
|---|---|---|---|
| **Live-verified** | 4 | 3 | **7** |
| **Implemented** | 2 | 2 | **4** |
| **Partial** | 8 | 4 | **12** |
| **Total** | **14** | **9** | **23** |

---

## 4. Metric-to-Unit-Test Traceability (`UX-07`, `UX-08`, `MQ-08`, `MQ-09`)

*(Aggregate suite: 20/20 unit tests pass across `benchmark/e2e/tests/test_*.py`.)*

| Metric ID | Test File | Test Function(s) | Result | Coverage |
|---|---|---|---|---|
| `UX-07` | — | `Not found` | — | No dedicated unit test asserts `UX-07` directly (`compute_phase6_recovery_metrics()` computes it). |
| `UX-08` | `test_phase6_recovery.py` | `test_interval_union_no_double_count`, `test_ux08_inherits_approximate_from_ux06` | PASS | Direct (`UX-08` value & `approximate` inheritance) + Supporting (`merge_intervals`). |
| `MQ-08` | — | `Not found` | — | No unit test exercises `probe_media_segment()` directly. |
| `MQ-09` | `test_phase5_mq.py` | `test_unavailable_mq_never_zero` | PASS | Direct (`not_measured` when `decode_error_count` is absent; no positive `0`-error test yet). |

---

## 5. `MQ-08` — HLS vs. WHEP Collection-Method Clarification

- **HLS:** `collectors/media_collector.py` (`probe_media_segment()`) inspects captured `.ts`/`.m4s` segments via `ffprobe` to record actual delivered audio codec, sample rate, and channel count.
- **WHEP:** `probe_media_segment()` does **not** apply to WHEP. Observing received WebRTC audio format requires `RTCPeerConnection.getStats()` (`inbound-rtp` / `codec` stats) or receiver track metadata, which is **not yet wired** in `collector.js`. Negotiated SDP codec information must not be treated as proof of delivered media.

---

## 6. Live E2E Evidence Traceability (Path A Only: `20261210T163403Z_phase1_rtmp_hls`)

| Metric ID | Recorded Result | Supporting Evidence Files (`runs/20261210T163403Z_phase1_rtmp_hls/`) |
|---|---|---|
| `UX-01` | `2642.5 ms` (`direct`, `ok`) | `summary.md`, `metrics.json`, `raw/player/viewer_1.json` (`startup_time_ms`, `first_frame_method: "rVFC"`), `events.ndjson` (`run_started` → `ingest_live`) |
| `UX-02` | `100.0 %` (`direct`, `ok`) | `summary.md`, `metrics.json`, `raw/player/viewer_1.json` (`errors: []`) |
| `UX-04` | `0 count` (`direct`, `ok`) | `summary.md`, `metrics.json`, `raw/player/viewer_1.json` (`buffering_events: []`) |
| `UX-05` | `0 ms` (`direct`, `ok`) | `summary.md`, `metrics.json`, `raw/player/viewer_1.json` (`buffering_events: []`) |
| `MQ-01` | `1280x720 px` (`direct`, `ok`) | `summary.md`, `metrics.json`, `raw/player/viewer_1.json` (`samples[].videoWidth/videoHeight`) |
| `MQ-02` | `28.03 fps` (`direct`, `ok`) | `summary.md`, `metrics.json`, `raw/player/viewer_1.json` (`samples[].rVFCFrameCount`, `t_ms`) |
| `MQ-04` | `4.682 %` (`direct`, `ok`) | `summary.md`, `metrics.json`, `raw/player/viewer_1.json` (`samples[].totalVideoFrames`, `droppedVideoFrames`) |
