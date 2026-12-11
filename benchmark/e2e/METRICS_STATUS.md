# E2E Metrics Implementation & Verification Status (`benchmark/e2e`)

**Last Updated:** `2026-12-11`  
**Scope of Live Verification:** Live-verified metrics below are backed by Path A (`RTMP → SRS → HLS`) runs:
- `runs/20261210T163403Z_phase1_rtmp_hls` (baseline)
- `runs/20261211T155208Z_live_suite1_marker_multiviewer` (marker `UX-03`, controls `UX-13`, multi-viewer `UX-16`, deep media `MQ-03`/`07`/`08`/`09`/`12`/`13`)
- `runs/20261211T154651Z_live_suite2_recovery` (controlled disconnect/restart `UX-07`/`09`/`10`)
- `runs/20261211T155208Z_live_suite3_impairment` (Option-A HTTP throttling proxy `UX-12` / `full_val11`)

*(Note: Paths B–E live verification remains future multi-protocol execution work.)*

**Status Legend:**
- **Live-verified:** Actual E2E execution evidence demonstrates that the metric collector captures valid raw observations and the calculator produces a valid result.
- **Implemented:** Required collection and calculation logic exists. Unit-test coverage and live E2E verification are tracked separately.
- **Partial:** One or more required collection mechanisms or integrations are not wired, preventing complete metric collection.

---

## 1. UX Metrics (14)

| ID | UX Metric | Status | Reasons | Actions / Proposed |
|---|---|---|---|---|
| `UX-01` | Playback Startup Time | **Live-verified** | `rVFC` captures first rendered frame (`2378.5 ms`–`7349 ms`, `direct`, `ok`). | Extend live E2E runs across Paths B–E. |
| `UX-02` | Playback Startup Success Rate | **Live-verified** | `browser_driver.py` + `ux_metrics.py` capture startup success (`100.0 %`, `direct`, `ok`). | Extend across Paths B–E. |
| `UX-03` | Glass-to-Glass Latency | **Live-verified** | `marker_generator.py` 48-bit binary pixel-bar + `collector.js` `<canvas>` decoder (`10109.26 ms`, `direct`, `ok` in `live_suite1`). | Extend to Path D (`WHIP → WHEP`). |
| `UX-04` | Buffering Frequency | **Live-verified** | `collector.js` + `ux_metrics.py` capture post-startup buffering (`0 count`, `direct`, `ok`). | Extend across Paths B–E. |
| `UX-05` | Buffering Duration | **Live-verified** | `collector.js` + `ux_metrics.py` capture buffering duration (`0 ms`, `direct`, `ok`). | Extend across Paths B–E. |
| `UX-06` | Playback Stall Frequency | **Live-verified** | `collector.js` 250ms `currentTime` freeze poller + `recovery_metrics.py` (`0 count`, `approximate`, `ok` in `live_suite1`). | Add induced-stall negative test. |
| `UX-07` | Playback Interruption Frequency | **Live-verified** | `collector.js` error/drop capture + `recovery_metrics.py` (`0 count`, `direct`, `ok` in `live_suite2`). | Extend to fatal error injection (`VAL-06`). |
| `UX-08` | Playback Stability | **Live-verified** | `merge_intervals()` interval-union calculation (`100.0 %`, `direct`, `ok` in `live_suite1`/`2`/`3`). | Run extended `VAL-04` duration. |
| `UX-09` | Recovery Time | **Live-verified** | Controlled publisher disconnect/restart in `run_live_verification.py` (`4061.39 ms`, `direct`, `ok` in `live_suite2`). | Parameterize in `run_experiment.ps1`. |
| `UX-10` | Recovery Success Rate | **Live-verified** | Controlled restart recovery rate (`100.0 %`, `direct`, `ok` in `live_suite2`). | Add multi-trial loop (`VAL-07`). |
| `UX-11` | A/V Synchronization | **Partial** | `compute_phase5_timing_metrics()` and `collector.js` flash/tone hook exist, but `Media-01` audio lacks a periodic 1 kHz sync beep (`not_measured` in `live_suite1`). | Generate a separate derived flash+tone marker fixture (without altering canonical `Media-01`) and run `VAL-02`. |
| `UX-12` | Network Adaptability | **Live-verified** | Option-A `http_impairment_proxy.py` (`600 kbps`) + `compute_network_adaptability()` (`full_val11`: `fps_delta: 17.96`, `bitrate_delta_kbps: -4088.89`, `direct`, `ok` in `live_suite3`). | Add optional WSL2 `tc` / Clumsy for WebRTC/UDP (`WHEP`). |
| `UX-13` | Playback Control Responsiveness | **Live-verified** | `browser_driver.py --test-controls` measures Pause/Play latency (`86.2 ms`–`102.71 ms`, `direct`, `ok` in `live_suite1`). | Extend to Stop/Resume (`VAL-05`). |
| `UX-16` | Concurrent Viewer Performance | **Live-verified** | Parallel Playwright viewers (`viewer_1.json` + `viewer_2.json` in `live_suite1`). | Scale `N` viewers in `VAL-10` and add `VAL-15` Dual Delivery. |

---

## 2. MQ Metrics (9)

| ID | MQ Metric | Status | Reasons | Actions / Proposed |
|---|---|---|---|---|
| `MQ-01` | Delivered Video Resolution | **Live-verified** | `collector.js` + `media_quality_metrics.py` (`1280x720 px`, `direct`, `ok`). | Extend across Paths B–E. |
| `MQ-02` | Delivered Video FPS | **Live-verified** | `rVFC` in `collector.js` (`27.25`–`28.94 fps`, `direct`, `ok`). | Extend across Paths B–E. |
| `MQ-03` | Delivered Video Bitrate | **Live-verified** | `media_collector.py` (`inspect_hls_stream()`) measures HLS segment bitrate (`2940.58`–`7029.47 kbps`, `approximate`, `ok` in `live_suite1`/`3`). | Wire WebRTC `getStats()` (`direct`) for WHEP. |
| `MQ-04` | Video Frame Drop Rate | **Live-verified** | `getVideoPlaybackQuality()` (`2.713 %`, `direct`, `ok` in `live_suite3`). | Extend across Paths B–E. |
| `MQ-07` | Audio Continuity | **Live-verified** | `collector.js` Web Audio `AnalyserNode` + `webkitAudioDecodedByteCount` (`95.0 %`–`98.44 %`, `direct`, `ok`). | Extend across Paths B–E. |
| `MQ-08` | Delivered Audio Format | **Live-verified** | `media_collector.py` (`ffprobe`) on HLS segments (`aac / 48000 Hz / 2ch`, `direct`, `ok` in `live_suite1`/`3`). | Wire WebRTC `getStats()` codec check for WHEP. |
| `MQ-09` | Media Integrity | **Live-verified** | `collector.js` decode error hook + `compute_phase5_mq_metrics()` (`0 errors`, `direct`, `ok`). | Add unit test for `0`-error positive case. |
| `MQ-12` | GOP and Keyframe Consistency | **Live-verified** | `media_collector.py` (`ffprobe` packet keyframe parser: `1.0 s`–`2.0 s`, `direct`, `ok` in `live_suite1`/`3`). | Extend across Paths B–C. |
| `MQ-13` | Media Timestamp Continuity | **Live-verified** | `media_collector.py` (`ffprobe` PTS monotonicity check: `0` resets, `direct`, `ok` in `live_suite1`/`3`). | Test across `VAL-07` restart boundary. |

---

## 3. Category-wise Summary

| Status | UX | MQ | Total |
|---|---|---|---|
| **Live-verified** | 13 | 9 | **22** |
| **Implemented** | 0 | 0 | **0** |
| **Partial** | 1 | 0 | **1** |
| **Total** | **14** | **9** | **23** |
