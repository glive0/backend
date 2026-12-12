# Streaming Pipeline E2E Metrics Framework — Architecture Baseline

> [!NOTE]
> **Document Status:** Architecture Baseline (Phase 0 Planning & Feasibility Complete — Not Yet Implemented).  
> This document defines the agreed design direction for the reusable, configuration-driven Streaming E2E Metrics Framework. It is **not** an implemented system; Phase 0 feasibility and planning are complete, and implementation awaits explicit approval.

---

## 1. Objective and Scope

The E2E Metrics Framework is designed to evaluate streaming pipeline performance and delivered media quality from the **viewer's perspective** in a reproducible, configuration-driven manner.

### Primary Objectives

1. Measure the actual viewer experience across supported streaming protocol combinations.
2. Measure audio and video quality delivered to the player.
3. Identify where performance and quality degradation occurs across the streaming pipeline.
4. Compare protocol combinations and infrastructure configurations using consistent measurement methods.
5. Provide reusable measurement scripts that can be extended by engineers or AI agents.
6. Preserve raw measurements and execution evidence for reproducibility and independent analysis.

### Strict Measurement Scope

The framework has **exactly two primary measurement categories**:

- **A. User Experience (UX) Metrics**
- **B. Media Quality Metrics**

Supporting pipeline diagnostics (e.g., FFmpeg logs, SRS/MediaMTX stats, container resource usage) may be collected as supporting evidence to explain metric results, but they are **not** a third primary measurement category.

**Out of Scope:** Generic web application testing, e-commerce or business application testing, database testing, general-purpose browser automation, unrelated functional/UI testing, or building a replacement streaming platform or player.

---

## 2. Current Environment / Existing Capability

The following components are **verified as existing** in the repository and must be reused rather than replaced:

### 2.1 Existing Components

| Layer | Existing Component | Verified Details & Responsibility |
|---|---|---|
| **Media** | Canonical local media fixtures (`benchmark/media/`) | `Media-01` (`fixtures/canonical/Media-01/source.mkv`: 1280x720, 30/1 CFR, H.264/AVC High@L3.1, ~2500.62 kbps, GOP 60, AAC-LC 48 kHz 2ch, ~1800s) and `Media-02` (`fixtures/canonical/Media-02/source.mkv`: 1280x720, 30/1 CFR, H.264/AVC High@L3.1, ~2500.63 kbps, GOP 60, Opus 48 kHz 2ch, ~1800s). Validated via `manifest.json` and `scripts/validate-media.ps1`. |
| **Publisher** | FFmpeg | Local FFmpeg installation used to publish media through selected ingest protocols. |
| **Infrastructure** | SRS (`ossrs/srs:v7.0-b0`) | Streaming server, processing, and HLS/WebRTC delivery (`infra/srs/config/srs.conf`). Note: built with `--ffmpeg-opus=off` and `--sys-ffmpeg=off`. |
| **Infrastructure** | MediaMTX (`bluenviron/mediamtx:1.20.0-ffmpeg`) | Protocol gateway, RTSP/RTSPS push/pull, WHIP/WHEP, and bundled FFmpeg (`8.1.2`) transcoding (`infra/mediamtx/config/mediamtx.yml`). |
| **Infrastructure Mgmt** | Docker Compose | `compose.yaml` (plus `compose.dev.yaml`, `compose.staging.yaml`, `compose.prod.yaml`) managing `srs` and `mediamtx` services. |
| **Player** | Base Player (`benchmark/player/`) | Video.js 10 + React + Vite application supporting **HLS** (`hlsjs` / `native` / `mse`) and **WHEP** (`WebRTC`). Supports non-interactive URL query parameters (`protocol`, `url`, `engine`, `iceServers`, `autoconnect`) and `data-testid` selectors. |
| **Player Diagnostics** | `window.__PLAYER_DIAGNOSTICS__` | Existing read-only snapshot exposing `protocol`, `active`, `status` (`idle` \| `connecting` \| `loading` \| `ready` \| `live` \| `buffering` \| `error`), `error`, and `diagnostics` (`engine`, `dimensions`, `currentTime`, `duration`, `readyState`, `networkStateLabel`, `bufferedSeconds`). |

### 2.2 Supported Pipeline Paths

All five pipeline paths below are **verified as functionally passing** in `benchmark/README.md`:

```text
Local Media → Publisher → Ingest Protocol → Streaming Infrastructure → Playback Protocol → Base Player → Metrics Collection
```

- **Path A — RTMP / RTMPS / SRT to HLS:**  
  `Local Media → FFmpeg Publisher → RTMP / RTMPS / SRT → SRS → HLS → Base Player (Video.js)`
- **Path B — RTSP / RTSPS to HLS:**  
  `Local Media → FFmpeg Publisher → RTSP / RTSPS (Push/Pull) → MediaMTX → SRS → HLS → Base Player (Video.js)`  
  *On-Demand Pull Operational Constraint (RTSP/RTSPS Pull):*
  - Start pulling and forwarding the RTSP/RTSPS stream to SRS only when at least one viewer requests the stream.
  - Stop pulling after the last viewer disconnects, subject to a configurable grace period.
  - Do not assume MediaMTX `sourceOnDemand` alone initiates a path-level RTMP forwarder.
  - The orchestration design must coordinate viewer demand, MediaMTX pulling, forwarding to SRS, and cleanup.
- **Path C — WHIP to HLS:**  
  `Local Media → FFmpeg Publisher → WHIP → MediaMTX → FFmpeg (-c:v copy -c:a aac) → SRS → HLS → Base Player (Video.js)`  
  *(Required because `ossrs/srs:v7.0-b0` lacks Opus-to-AAC transcoding.)*
- **Path D — WHIP to WHEP:**  
  `Local Media → FFmpeg Publisher → WHIP → MediaMTX → WHEP → Base Player (Video.js)`
- **Path E — WHIP Dual Delivery:**  
  Single WHIP publisher providing simultaneous delivery to:
  1. `WHIP → MediaMTX → SRS → HLS → Base Player`
  2. `WHIP → MediaMTX → WHEP → Base Player`  
  Each playback target must have independently collected viewer metrics while sharing the publisher and execution timeline.

### Architecture Constraints

- Ingest and playback protocols are independent configuration choices; not every ingest protocol maps to every playback protocol.
- Path validity and intermediate infrastructure requirements must be validated declaratively before execution rather than hardcoded in the core engine.
- Canonical fixtures (`Media-01`, `Media-02`) must not be modified; any marker-bearing media for advanced metrics must be generated as separate derived fixtures.

---

## 3. Proposed Framework Baseline

The proposed framework is a lightweight, configuration-driven CLI test and measurement harness organized into **seven decoupled layers**:

```mermaid
flowchart TD
    C["Layer 1: Configuration (YAML)"] --> R["Layer 2: Resolver & Validator (Python)"]
    R --> O["Layer 3: Execution Orchestrator (Shell)"]
    O --> A["Layer 4: Protocol & Infra Adapters (Shell)"]
    O --> P["Layer 5: Player Driver & Browser Collector (Playwright + JS)"]
    O --> M["Layer 6: Measurement Collectors (Player / Media / Pipeline)"]
    M --> Rep["Layer 7: Metric Calculation & Reporting (Python)"]
```

1. **Layer 1 — Configuration:** Declarative YAML experiment manifests defining identity, media, publisher, path, viewers, scenario, measurement, impairment, and evidence settings.
2. **Layer 2 — Resolver and Validator:** Loads YAML configs, applies reusable profiles, validates schema, checks media availability, enforces codec/protocol compatibility (e.g., requiring Opus-to-AAC for `Media-02` on `WHIP → HLS`), and outputs `config.resolved.yaml`. Fails fast before execution on invalid configs.
3. **Layer 3 — Execution Orchestrator:** Manages run directories, environment capture, Docker Compose readiness, FFmpeg publisher lifecycle, ingest verification, browser/player sessions, optional interruption triggers, and guaranteed cleanup on failure or exit.
4. **Layer 4 — Protocol and Infrastructure Adapters:** Isolates protocol-specific logic into **Ingest** (`rtmp`, `rtmps`, `srt`, `rtsp`, `rtsps`, `whip`), **Infrastructure** (`srs`, `mediamtx`, `compose`), **Playback** (`hls`, `whep`), and **Impairment** adapters.
5. **Layer 5 — Player Driver and Browser Collector:** Uses Playwright (driving Chrome) and an injected JavaScript collector to automate the existing Base Player without modifying it initially. Supports multiple concurrent viewers for Dual Delivery. Responsibilities are strictly separated:
   - **`collector.js`:** Executes inside Chrome, captures browser-side and player-side observations, and samples relevant playback state and telemetry.
   - **`browser_driver.py`:** Controls Chrome through Playwright, launches the player, configures and controls playback, and coordinates experiment actions and browser session lifecycle.
   - **`player_collector.py`:** Retrieves observations collected by `collector.js`, persists the observations, and normalizes the collected data into the framework's common telemetry format without duplicating browser-side sampling or browser control responsibilities.
6. **Layer 6 — Measurement Collectors:** Separates collection by observation point: **Player-side** (events, frame callbacks, decoder/WebRTC stats), **Media-side** (ffprobe, marker timing, audio continuity), and **Pipeline diagnostics** (FFmpeg/SRS/MediaMTX/Docker stats).
7. **Layer 7 — Metric Calculation and Reporting:** Reads preserved raw data to compute normalized metrics, assign quality classifications, and generate `metrics.json`, `summary.md`, and cross-run comparisons.

---

## 4. Technology Selection

| Technology | Primary Responsibility |
|---|---|
| **Shell (PowerShell / Bash)** | CLI entrypoints, orchestration, FFmpeg process control, Docker Compose lifecycle, and cleanup |
| **Python** | Configuration validation, raw telemetry parsing, metric calculations, normalization, aggregation, and reporting |
| **JavaScript** | In-browser player collector (`collector.js`) |
| **Playwright** | Browser automation and Base Player session control |
| **Chrome** | Browser execution (subject to codec and headless/headed verification) |
| **FFmpeg / ffprobe** | Existing publishing, derived marker fixture generation, and media analysis |
| **Docker Compose** | Existing infrastructure lifecycle (`srs`, `mediamtx`) |

*Constraint:* Python is the central analysis and reporting language. Do not introduce Node.js as a second general-purpose analysis layer.

---

## 5. Metric Baseline & Documentation

The framework has **23 finalized primary metrics** (**14 UX Metrics** + **9 Media Quality Metrics**), **9 supporting pipeline diagnostics** (`DIAG-*`), and **15 end-to-end validation scenarios** (`VAL-01`–`VAL-15`).

- **UX Metrics (14):** `UX-01` Startup Time, `UX-02` Startup Success Rate, `UX-03` Glass-to-Glass Latency, `UX-04` Buffering Frequency, `UX-05` Buffering Duration, `UX-06` Playback Stall Frequency, `UX-07` Playback Interruption Frequency, `UX-08` Playback Stability, `UX-09` Recovery Time, `UX-10` Recovery Success Rate, `UX-11` A/V Synchronization, `UX-12` Network Adaptability, `UX-13` Playback Control Responsiveness, `UX-16` Concurrent Viewer Performance.
- **Media Quality Metrics (9):** `MQ-01` Delivered Resolution, `MQ-02` Delivered FPS, `MQ-03` Delivered Bitrate, `MQ-04` Video Frame Drop Rate, `MQ-07` Audio Continuity, `MQ-08` Delivered Audio Format, `MQ-09` Media Integrity, `MQ-12` GOP & Keyframe Consistency, `MQ-13` Media Timestamp Continuity.

- **Authoritative Metric, Diagnostic & Scenario Catalogue:** See [METRICS.md](file:///D:/oplbackend/benchmark/e2e/METRICS.md)
- **MongoDB Atlas Schema (`e2e_metrics` Single Source of Truth):** See [MONGODB_SCHEMA.md](file:///D:/oplbackend/benchmark/e2e/MONGODB_SCHEMA.md)
- **OFAT Variations & Paths A–E:** See [VARIATIONS.md](file:///D:/oplbackend/benchmark/e2e/VARIATIONS.md)
- **Central Execution Guide:** See [HOW-TO-RUN.md](file:///D:/oplbackend/benchmark/e2e/HOW-TO-RUN.md)
- **Jira Execution Tracker (`MED`):** See [JIRA-TRACKER.md](file:///D:/oplbackend/benchmark/e2e/JIRA-TRACKER.md)
- **Historical Phase 0–3 Planning & Feasibility Archive:** See `benchmark/e2e/archive/` (`FEASIBILITY.md`, `MASTER_PHASE_PLAN.md`, `TRACEABILITY.md`, `METRICS_STATUS.md`, `ENVIRONMENT.md`)

### Measurement Rules & Limitations

- **Quality Classification:** Every metric must be tagged as `direct`, `approximate`, or `not_measured`, with explicit statuses (`ok`, `not_applicable`, `not_measured`, `invalid`). Never record an unavailable metric as `0`.
- **Glass-to-Glass Latency, A/V Sync, and Audio Continuity:** Cannot be credibly measured using ordinary Video.js events alone. They require **derived marker fixtures** (generated via FFmpeg from canonical fixtures, e.g., burned-in timecode, visual flash + audio tone, continuous audio reference) and synchronized host/viewer timing. Runs using derived fixtures must be flagged so they are not compared directly against copy-mode runs.

---

## 6. Experiment Configuration & Execution Lifecycle

### Configuration Design (YAML)

Each experiment manifest (`configs/experiments/*.yaml`) defines: `identity`/`run`, `media`, `publisher`, `path`/`pipeline`, `infrastructure`, `viewers`/`player`, `scenario`, `measurement`, `impairment` (optional), and `evidence`. Reusable profiles (`configs/profiles/*.yaml`) hold common settings, and `configs/paths.yaml` enforces topology and compatibility rules.

Key configuration principles:
- **Independent Deployment & Execution Locations:** `infrastructure.deployment_mode` (`local` | `remote` | `cloud`) and `player.deployment_mode` (`local` | `remote` | `cloud`) are independent, with explicit `infrastructure` endpoints/health/API URLs, `player.url`, TLS, and auth references. Publisher, browser/collector, and orchestrator execution locations are not implicitly tied together.
- **Source vs. Encoding Separation:** `media` specifies immutable canonical `source` fixture properties (`Media-01`, `Media-02`), while `publisher.encoding` specifies optional publisher encoding overrides; actual delivered properties are always measured by collectors.
- **Secrets & Masking:** Secrets use `${VARIABLE_NAME}` references resolved at runtime and validated before execution. Secret values are masked in the approval screen, `config.resolved.yaml`, logs, and reports.

### Execution Lifecycle

`Resolve → Validate → Present Resolved Configuration → User Approval → Execute`

1. **Resolve:** Expand the experiment configuration and resolve applicable profiles and defaults (`config.resolved.yaml`).
2. **Validate:** Check configuration completeness, compatibility, and infrastructure requirements. Validation failures must prevent execution.
3. **Present Resolved Configuration:** Display the fully resolved configuration—making the selected protocol path, media fixture, infrastructure, playback settings, measurement settings, and experiment parameters visible.
4. **User Approval:** Wait for the user to review and approve the resolved configuration. Execution begins only after approval.
5. **Execute:**
   1. Create unique run directory (`runs/<run-id>/`) and capture `environment.json`.
   2. **When `infrastructure.deployment_mode: local`:** Prepare/verify Docker Compose services (`srs`, `mediamtx`) and wait for readiness. **When `remote | cloud`:** Skip local Compose and verify readiness via configured readiness/API/health endpoints.
   3. Start FFmpeg publisher via ingest adapter and verify ingest is live before starting playback.
   4. Start supporting diagnostic collectors.
   5. Launch Base Player via Playwright (`browser_driver.py`) and execute measurement phases (plus optional interruption).
   6. Stop publisher/player, clean up resources, and compute metrics from raw data.

*Failure Classification:* Infrastructure/ingest failures must be classified separately from playback failures. All components emit timestamped events to a unified `events.ndjson` timeline using host-level wall-clock and monotonic timestamps.

---

## 7. Raw Data, Results, and Reporting

Every run produces a self-contained directory:

```text
runs/<run-id>/
├── config.resolved.yaml
├── environment.json
├── events.ndjson
├── raw/
│   ├── player/
│   ├── media/
│   ├── publisher/
│   ├── infrastructure/
│   ├── transport/
│   └── logs/
├── metrics.json
└── summary.md
```

`metrics.json` captures run metadata, configuration dimensions, primary UX and Media Quality metrics (with value, unit, method, quality classification, sample count, and raw evidence links), supporting diagnostics, and execution validity. Reporting supports aggregating repeated trials (median, p95, min, max, startup success rate) and side-by-side protocol comparisons (including separate HLS and WHEP results for Dual Delivery).

---

## 8. Proposed Directory Structure

> [!IMPORTANT]
> The layout below is a **proposed design recommendation**, not an implemented framework. Currently, `benchmark/e2e/` contains only Phase 0 baseline documentation (`README.md`, `METRICS.md`, `FEASIBILITY.md`, `MASTER_PHASE_PLAN.md`, `TRACEABILITY.md`, `JIRA-TRACKER.md`, `HOW-TO-RUN.md`, `ENVIRONMENT.md`, `.gitignore`) and the `.venv/` Python environment.

```text
benchmark/
└── e2e/
    ├── README.md
    ├── METRICS.md
    ├── run.sh
    ├── matrix.sh
    ├── configs/
    │   ├── schema/
    │   ├── paths.yaml
    │   ├── profiles/
    │   └── experiments/
    ├── resolver/
    │   └── validate_config.py
    ├── orchestrator/
    │   ├── run_experiment.sh
    │   ├── compose_manager.sh
    │   ├── publisher_manager.sh
    │   └── cleanup.sh
    ├── adapters/
    │   ├── ingest/
    │   ├── infrastructure/
    │   ├── playback/
    │   └── impairment/
    ├── player/
    │   ├── browser_driver.py
    │   └── collector.js
    ├── collectors/
    │   ├── player_collector.py
    │   ├── media_collector.py
    │   └── pipeline_collector.sh
    ├── metrics/
    │   ├── ux_metrics.py
    │   ├── media_quality_metrics.py
    │   └── recovery_metrics.py
    ├── reporting/
    │   ├── result_builder.py
    │   ├── aggregate.py
    │   └── compare.py
    └── runs/
        └── <run-id>/
```

---

## 9. Implementation Strategy — Future Phases (0–7)

Implementation follows the authoritative eight-phase roadmap in [MASTER_PHASE_PLAN.md](file:///D:/oplbackend/benchmark/e2e/MASTER_PHASE_PLAN.md):

- **Phase 0:** Architecture, Scope & Feasibility Closure
- **Phase 1:** Framework Foundation & Walking Skeleton (`RTMP → SRS → HLS`, 7 metrics)
- **Phase 2:** RTMP/RTMPS/SRT & RTSP/RTSPS Generalization (Paths A–B)
- **Phase 3:** WHIP/WHEP & Transcoding (Paths C–D, +`MQ-08`)
- **Phase 4:** Dual Delivery & Multi-Viewer (Path E, +`UX-16`)
- **Phase 5:** Advanced Media Quality & Timing (+7 metrics: `UX-03`, `UX-11`, `MQ-03`, `MQ-07`, `MQ-09`, `MQ-12`, `MQ-13`)
- **Phase 6:** Recovery, Resilience & Network Adaptability (+7 metrics: `UX-06`–`UX-10`, `UX-12`, `UX-13`)
- **Phase 7:** Experiment Matrix, Aggregation & Benchmark Reporting

---

## 10. Remaining Open Decisions and Implementation Prerequisites

Phase 0 feasibility is complete (see [FEASIBILITY.md](file:///D:/oplbackend/benchmark/e2e/FEASIBILITY.md)). The following open decisions and implementation prerequisites remain before or during execution:

- **Phase 1 Prerequisites:** Python `playwright` (`1.65.3`) is installed in `benchmark/e2e/.venv`, Chrome headed/headless launch is verified, and `requestVideoFrameCallback` / `getVideoPlaybackQuality` API availability is verified. Actual `rVFC` callback progression during live playback under Playwright remains to be evidenced in Phase 1 (`MED-20`).
- **Infrastructure Telemetry:** Decide whether to enable MediaMTX `api: true` in `infra/mediamtx/config/mediamtx.yml` (currently `api: false`) or rely on container logs + SRS downstream API.
- **Deferred Scope (Phase 5):** Decide whether to include perceptual full-reference scoring (`MQ-05` VMAF/SSIM, `MQ-06` ViSQOL/PESQ).

## 11. Corrective Comprehensive 6-Stage Isolation (Path A RTMP → HLS)

`orchestrator/comprehensive_runner.py` isolates each measurement condition under a single `run_id`:
1. **Stage 1 — Clean Baseline:** 1 viewer, uninterrupted playback, no `--test-controls`, no impairment, plus HLS segment inspection (`inspect_hls_stream`).
2. **Stage 2 — Marker G2G & A/V Sync:** Derived marker fixture (`Media-01_sync_marker.mkv`) for `UX-03` and `UX-11`, automatically recording `provenance.is_derived_media: true`.
3. **Stage 3 — Controlled Interruption & Recovery:** Controlled publisher disconnect/restart measuring actual viewer-side resumption (`detect_viewer_recovery`) for `UX-09`/`UX-10` and `UX-07`.
4. **Stage 4 — Playback Control Responsiveness:** Dedicated 1-viewer `--test-controls` run for `UX-13`.
5. **Stage 5 — Concurrent Viewers:** Simultaneous multi-viewer run aggregated via `compute_ux16_concurrent_viewers` for `UX-16`.
6. **Stage 6 — Network Impairment:** Dedicated 1-viewer `http_impairment_proxy.py` run compared against Stage 1 clean baseline (`UX-12`, classified as `single_rendition_impairment_response` on single-rendition HLS).

> **Historical Note:** Run `20261212T100638Z_comprehensive_rtmp_hls` in MongoDB Atlas is preserved as a **historical rejected baseline** from before this 6-stage isolation fix.

## 12. All-Path & All-Variation Extensibility (MongoDB-Only Persistence)

- **Pre-generated Path Configs (`configs/experiments/comprehensive_<path_slug>.yaml`):** All 9 path variants (`rtmp_hls`, `rtmps_hls`, `srt_hls`, `rtsp_hls`, `rtsps_hls`, `whip_hls`, `whip_whep`, `path_e_hls`, `path_e_whep`) have validated experiment configs.
- **Declarative Variation Registry (`configs/variations.yaml` + `resolver/path_registry.py`):** Defines `VAR-01`–`VAR-13`, fixture mappings, and path applicability declaratively; future variation additions require only YAML/MongoDB updates.
- **Dynamic Metric Catalogue (`reporting/mongo_sink.py`):** `load_metric_catalogue()` reads `metric_definitions` from MongoDB Atlas (with static fallback) so future metrics propagate without code rewrites.
- **MongoDB-Only Sweeps (`orchestrator/matrix_sweep.py`):** Runs any `--path <slug|all>` × `--var <VAR-XX|all>` in ephemeral temp directories and persists `sweeps`, `e2e_runs`, `metric_observations`, and `analysis_reports` exclusively to MongoDB Atlas (no permanent local `runs/` or `outputs/`).

## 13. Master Tracker, Benchmark Sets & 16-Category Insights

- **Architecture & Schema:** See [MASTER_TRACKER_ARCHITECTURE.md](file:///D:/oplbackend/benchmark/e2e/MASTER_TRACKER_ARCHITECTURE.md) and [MONGODB_SCHEMA.md](file:///D:/oplbackend/benchmark/e2e/MONGODB_SCHEMA.md).
- **Schema Migration (Additive, Non-Destructive):** `reporting/mongo_migration.py` (`migrate_schema(db)`).
- **Tracker & Set Management:** `reporting/master_tracker.py` & `reporting/benchmark_set.py` (immutable `configuration_snapshot`, `applicability_matrix`, dynamic `coverage`, and lifecycle enforcement).
- **16-Category Insights & Cross-Set Analytics:** `analytics/insights_engine.py` (`INS-01`–`INS-16`) & `analytics/cross_analytics.py` (`7` report types with comparability validation).
- **Archival & Governance:** `reporting/archival.py` (`archive_benchmark_set`, `restore_benchmark_set`, `preview_deletion`, `approve_and_purge_set`).
