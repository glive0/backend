# E2E Variation Testing Guide (`VAR-01` – `VAR-13`)

**Status:** Frozen Baseline (`2026-12-11`)  
**Objective:** Systematically evaluate and optimize each streaming pipeline path (`Path A`–`Path E`) using **One-Factor-at-a-Time (OFAT)** sweeps. By holding the **Pipeline Path** and all baseline settings constant while varying **one `VAR-*` dimension at a time**, engineers and AI agents can pinpoint exact bottlenecks (e.g., FPS ceiling, bitrate saturation, GOP vs. startup/latency trade-offs, transcoding overhead, or external encoder quirks) across SRS, MediaMTX, and the Base Player.

---

## 1. Constant Pipeline Paths & Output Folder Names

| Path ID | Output Folder (`outputs/<name>/`) | Pipeline Flow | Notes |
|---|---|---|---|
| **Path A** | `rtmp_hls`, `rtmps_hls`, `srt_hls` | `Media → Publisher → RTMP/RTMPS/SRT → SRS → HLS → Base Player` | Direct SRS ingest & HLS delivery. |
| **Path B** | `rtsp_hls`, `rtsps_hls` | `Media → Publisher → RTSP/RTSPS (Push/Pull) → MediaMTX → SRS → HLS → Base Player` | Pull uses orchestrator-managed viewer-demand & grace-period lifecycle. |
| **Path C** | `whip_hls` | `Media → Publisher → WHIP → MediaMTX → FFmpeg (Opus→AAC) → SRS → HLS → Base Player` | Audio transcode bridge for HLS compatibility. |
| **Path D** | `whip_whep` | `Media → Publisher → WHIP → MediaMTX → WHEP → Base Player` | Low-latency WebRTC end-to-end. |
| **Path E** | `path_e_hls`<br>`path_e_whep` | **Dual Delivery (Single WHIP Publisher, Two Separate Playback Flows):**<br>1. `WHIP → MediaMTX → FFmpeg (Opus→AAC) → SRS → HLS → Base Player`<br>2. `WHIP → MediaMTX → WHEP → Base Player` | Shared publisher & `events.ndjson` timeline, **recorded and reported as two separate viewer flows/tables**. |

---

## 2. Frozen Baseline Constants

Hold these values fixed unless that specific `VAR-*` dimension is being swept:

- **Publisher Type:** `ffmpeg_local` *(or `external` for RootEncoder / HaishinKit.swift / OBS / WebBrowser WHIP)*
- **Resolution:** `1280x720`
- **FPS:** `30`
- **Codec:** `H.264 + AAC-LC` *(`H.264 + Opus` for WHEP)*
- **Video Bitrate:** `2500 kbps` (`CBR`, `B-frames: 0`)
- **Audio Bitrate / Format:** `128 kbps`, `48000 Hz`, `stereo`
- **GOP / Keyframe Interval:** `60 frames (2s)`
- **Concurrent Viewers:** `1`
- **Network Conditions:** `Unimpaired (0% loss, uncapped)`
- **Test Duration:** `30s` *(steady-state)*

---

## 3. Frozen Variation Catalogue (`VAR-01` – `VAR-13`)

| Var ID | Varying Dimension | Frozen Sweep Values | Target Insights |
|---|---|---|---|
| `VAR-01` | **FPS** | `24`, `30`, `50`, `60` | Frame pacing, drop rate (`MQ-02`, `MQ-04`), CPU/latency impact (`UX-03`). |
| `VAR-02` | **Resolution** | `640x360`, `854x480`, `1280x720`, `1920x1080` | Decode/render ceiling (`MQ-01`, `MQ-04`, `UX-01`). |
| `VAR-03` | **Video / Audio Codec** | `H.264+AAC`, `H.264+Opus`, `VP8+Opus`, `VP9+Opus`, `AV1+Opus` *(per path)* | Compatibility (`MQ-08`), transcoding overhead (`DIAG-TRN-01`). |
| `VAR-04` | **Video Bitrate** | `500`, `1000`, `2500`, `4000`, `6000 kbps` | Throughput saturation (`MQ-03`, `UX-04`). |
| `VAR-05` | **GOP / Keyframe Interval** | `30f (1s)`, `60f (2s)`, `120f (4s)` | HLS startup (`UX-01`), G2G latency (`UX-03`), recovery (`UX-09`). |
| `VAR-06` | **Audio Bitrate** | `64`, `128`, `192`, `256 kbps` | Audio continuity (`MQ-07`) and overhead. |
| `VAR-07` | **Concurrent Viewers (`N`)** | `1`, `5`, `10`, `25` *(host-bounded)* | SRS/MediaMTX fan-out scaling (`UX-16` / `VAL-10`). |
| `VAR-08` | **Downlink Impairment (HLS Cap)** | `Uncapped`, `2500`, `1200`, `600 kbps` | Playback resilience & adaptation (`UX-12` / `VAL-11`). |
| `VAR-09` | **Test Duration (Soak)** | `30s`, `5m` *(30m generated when needed)* | Long-run stability (`UX-08`), A/V drift (`UX-11`), PTS resets (`MQ-13`). |
| `VAR-10` | **Publisher Type** | `ffmpeg`, `obs`, `rootencoder`, `haishinkit`, `browser_whip` | Real encoder behavior (`publisher.type: external` skips local FFmpeg). |
| `VAR-11` | **Rate Control & B-Frames** | `CBR` vs `VBR`; `B-frames: 0` vs `2` | CTS/PTS jitter (`MQ-13`), G2G latency (`UX-03`), WebRTC compatibility. |
| `VAR-12` | **Uplink ABR / Congestion** | `Uncapped`, `2500`, `1000 kbps` uplink cap | Encoder-side ABR throttling (`MQ-02`, `MQ-03`, `UX-12`). |
| `VAR-13` | **Audio Sample Rate & Channels** | `44.1 kHz` vs `48 kHz`; `mono` vs `stereo` | Resampling overhead & A/V sync (`UX-11`, `MQ-07`, `MQ-08`). |

---

## 4. How Collection Works Using Existing E2E

1. **Pre-generated Derived Media (`benchmark/media/fixtures/variations/`, git-ignored):** Pre-generated media variants for `VAR-01`–`VAR-06`, `VAR-09` (`30s`, `5m`), `VAR-11`, and `VAR-13` are available via `benchmark/media/scripts/generate-variations.py` (never modifying canonical `Media-01`/`Media-02`). Local FFmpeg publishes these with **`-c copy`**, eliminating live encoder CPU contention.
2. **Live Marker Overlay (`UX-03`):** When measuring G2G latency, `media/marker_generator.py` burns live 48-bit wall-clock timestamps at publish time.
3. **External Publishers (`VAR-10`):** When testing RootEncoder, HaishinKit.swift, OBS, or WebBrowser (WHIP), set `publisher.type: external` so the orchestrator skips launching local FFmpeg and waits for ingest readiness on SRS/MediaMTX.
4. **Metrics Collection & Aggregation:** Each trial runs through `browser_driver.py` + `collector.js`, `media_collector.py`, and `result_builder.py` to produce `runs/<run-id>/metrics.json`. Repeated trials are aggregated via `reporting/aggregate.py` (median, p95, min, max).

---

## 5. Output Format & Storage (`outputs/`)

Raw per-trial evidence stays in `benchmark/e2e/runs/<run-id>/`.  
Table-based sweep reports are stored **Path-wise** under `benchmark/e2e/outputs/` (git-ignored):

```text
benchmark/e2e/outputs/
├── rtmp_hls/
│   ├── VAR-01_fps.md
│   ├── VAR-01_fps.csv
│   └── ... (VAR-02 .. VAR-13)
├── rtmps_hls/
├── srt_hls/
├── rtsp_hls/
├── rtsps_hls/
├── whip_hls/
├── whip_whep/
├── path_e_hls/
└── path_e_whep/
```

Each `VAR-*.md` / `.csv` contains:
- **Heading (Meta Info):** Constant `Path`, all fixed baseline constants, varying `VAR-*` dimension, and trial count.
- **Rows:** 1 row per sweep value (e.g., `24`, `30`, `50`, `60` for `VAR-01`) with the **23 primary metrics** (`UX-01`..`UX-16`, `MQ-01`..`MQ-13`) as columns plus `Run_ID` linking back to `runs/<run-id>/`.

## Comprehensive Baseline Note

For Path A (`rtmp_hls`) 23-metric comprehensive validation (`comprehensive_rtmp_hls.yaml`), Stage 1 uses `viewers[0].count: 1` for an uncontaminated single-viewer baseline while Stage 5 uses `scenario.concurrent_viewers: 2` for `UX-16`. Run `20261212T100638Z_comprehensive_rtmp_hls` is retained in MongoDB Atlas as a historical rejected baseline prior to 6-stage isolation.
