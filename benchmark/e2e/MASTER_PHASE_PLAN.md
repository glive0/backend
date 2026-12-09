# Master Implementation Roadmap — Streaming Pipeline E2E Metrics Framework

> [!NOTE]
> **Document Status:** Master Phase Plan (Phases 0–7).  
> Every metric (`UX-*`, `MQ-*`), diagnostic (`DIAG-*`), and validation scenario (`VAL-*`) references `METRICS.md`.

---

## Phase 0 — Architecture, Scope and Feasibility Closure
- **Objective:** Consolidate architecture, complete metric/diagnostic/scenario catalogues, and validate feasibility before implementation.
- **Scope:** Documentation, audit, and environment verification only.
- **Included Metrics / Scenarios / Paths:** All (planning scope).
- **Required Diagnostics:** `DIAG-*` catalogue defined.
- **Prerequisites:** Repository access (`benchmark/media/`, `benchmark/player/`, `compose.yaml`, `infra/`).
- **Dependencies:** None.
- **Deliverables:** `README.md`, `METRICS.md`, `FEASIBILITY.md`, `MASTER_PHASE_PLAN.md`, `TRACEABILITY.md`.
- **Acceptance & Exit Criteria:** All 5 documents consistent, all candidates dispositioned, user approval of roadmap.
- **Risks:** Unverified Chrome headless codec/`rVFC` behavior (deferred to Phase 1 gate).

---

## Phase 1 — Framework Foundation and Walking Skeleton
- **Objective:** Build the minimal E2E harness and prove the full `Resolve → Validate → Approve → Execute → Report` lifecycle.
- **Scope:** YAML schema, resolver/validator, approval gate, run directory, `events.ndjson`, Shell orchestrator + cleanup, `browser_driver.py`, `collector.js`, `player_collector.py`, `RTMP → SRS → HLS` with `Media-01` (single viewer).
- **Included Metrics (7):** `UX-01`, `UX-02`, `UX-04`, `UX-05`, `MQ-01`, `MQ-02`, `MQ-04`.
- **Included Scenarios:** `VAL-01`, `VAL-08`, `VAL-09`.
- **Applicable Paths:** Path A (`RTMP` subset).
- **Required Diagnostics:** `DIAG-PUB-01`, `DIAG-PUB-02`, `DIAG-ING-01`, `DIAG-INF-01`, `DIAG-HST-01`.
- **Prerequisites:** Install Python `playwright`; pass Chrome codec + `rVFC` smoke test.
- **Dependencies:** Phase 0 approval.
- **Deliverables:** `configs/schema/`, `resolver/validate_config.py`, `orchestrator/`, `player/browser_driver.py`, `player/collector.js`, `collectors/player_collector.py`, `metrics/ux_metrics.py`, `metrics/media_quality_metrics.py`, `reporting/result_builder.py`.
- **Acceptance & Exit Criteria:** `RTMP → SRS → HLS` run completes end-to-end, approval gate enforced, `metrics.json` & `summary.md` generated, zero orphan processes.
- **Risks:** Headless Chrome H.264/AAC playback quirks.

---

## Phase 2 — RTMP/RTMPS/SRT and RTSP/RTSPS Generalization
- **Objective:** Generalize protocol adapters and add Path A (complete) and Path B (RTSP/RTSPS Push & On-Demand Pull).
- **Scope:** Declarative `paths.yaml`, ingest/infra/playback adapters, viewer-demand-driven RTSP/RTSPS Pull lifecycle with configurable grace period.
- **Included Metrics:** All Phase 1 metrics (`UX-01`, `UX-02`, `UX-04`, `UX-05`, `MQ-01`, `MQ-02`, `MQ-04`).
- **Included Scenarios:** `VAL-01`, `VAL-12`, `VAL-13`.
- **Applicable Paths:** Path A (RTMP, RTMPS, SRT), Path B (RTSP, RTSPS Push & Pull).
- **Required Diagnostics:** Phase 1 diagnostics + `DIAG-INF-02`, `DIAG-ING-03`.
- **Prerequisites:** Phase 1 complete.
- **Dependencies:** Phase 1.
- **Deliverables:** `configs/paths.yaml`, `adapters/ingest/{rtmp,srt,rtsp}.sh`, `adapters/infrastructure/{srs,mediamtx}.sh`, RTSP Pull lifecycle controller.
- **Acceptance & Exit Criteria:** All Path A & B protocols pass `VAL-01` and `VAL-13` (on-demand pull starts on viewer demand and stops after grace period).
- **Risks:** MediaMTX `api: false` limits direct pull-state polling (use logs/SRS downstream checks).

---

## Phase 3 — WHIP/WHEP and Transcoding
- **Objective:** Support WebRTC ingest/playback and Opus-to-AAC conversion bridge.
- **Scope:** WHIP publisher adapter, WHEP playback adapter, MediaMTX Opus-to-AAC bridge, WebRTC `getStats()` collection, codec compatibility validation.
- **Included Metrics:** All Phase 1–2 metrics + `MQ-08` (format verification).
- **Included Scenarios:** `VAL-01`, `VAL-12`, `VAL-14`.
- **Applicable Paths:** Path C (`WHIP → MediaMTX → FFmpeg → SRS → HLS`), Path D (`WHIP → MediaMTX → WHEP`).
- **Required Diagnostics:** Phase 2 diagnostics + `DIAG-ING-02`, `DIAG-TRN-01`.
- **Prerequisites:** Phase 2 complete.
- **Dependencies:** Phase 2.
- **Deliverables:** `adapters/ingest/whip.sh`, `adapters/playback/whep.sh`, WebRTC `getStats()` hooks in `collector.js`.
- **Acceptance & Exit Criteria:** `Media-02` (Opus) passes Path C (`WHIP → HLS`) and Path D (`WHIP → WHEP`); `VAL-14` clean WHEP `DELETE` teardown.
- **Risks:** Headless Chrome WebRTC ICE/DTLS quirks on localhost.

---

## Phase 4 — Dual Delivery and Multi-Viewer
- **Objective:** Support simultaneous HLS + WHEP delivery from a single WHIP publisher and multi-viewer concurrency.
- **Scope:** Path E orchestration, parallel `browser_driver.py` instances, independent viewer metrics on shared `events.ndjson` timeline, concurrency scaling.
- **Included Metrics:** Phase 1–3 metrics + `UX-16` (Concurrent Viewer Performance).
- **Included Scenarios:** `VAL-08`, `VAL-10`, `VAL-15`.
- **Applicable Paths:** Path E (and multi-viewer on A–D).
- **Required Diagnostics:** `DIAG-INF-01`, `DIAG-INF-02`, `DIAG-HST-01`.
- **Prerequisites:** Phase 3 complete.
- **Dependencies:** Phase 3.
- **Deliverables:** Multi-viewer orchestrator support, `VAL-15` dual-delivery experiment manifest.
- **Acceptance & Exit Criteria:** Single WHIP publisher serves HLS + WHEP simultaneously with independent `metrics.json` viewer entries.
- **Risks:** Host CPU/RAM ceiling for `N` concurrent Chrome instances.

---

## Phase 5 — Advanced Media Quality and Timing
- **Objective:** Implement marker-based timing, audio continuity, and deep media/bitstream inspection.
- **Scope:** Derived FFmpeg marker fixtures, `media_collector.py` (`ffprobe` on HLS segments), Web Audio `AnalyserNode` for audio continuity.
- **Included Metrics (+7 new):** `UX-03` (G2G), `UX-11` (A/V Sync), `MQ-03` (Bitrate), `MQ-07` (Audio Continuity), `MQ-09` (Integrity), `MQ-12` (GOP), `MQ-13` (Timestamp Continuity). *(Deferred `MQ-05`/`MQ-06` evaluated for scope decision.)*
- **Included Scenarios:** `VAL-02`, `VAL-03`.
- **Applicable Paths:** Paths A–E.
- **Required Diagnostics:** `DIAG-PUB-01`, `DIAG-TRN-01`, `DIAG-HST-01`.
- **Prerequisites:** Phase 4 complete; derived marker fixtures generated without altering canonical `Media-01`/`Media-02`.
- **Dependencies:** Phase 4.
- **Deliverables:** `collectors/media_collector.py`, derived marker fixture generator script, `AnalyserNode` hook in `collector.js`.
- **Acceptance & Exit Criteria:** All 7 new metrics (`UX-03`, `UX-11`, `MQ-03`, `MQ-07`, `MQ-09`, `MQ-12`, `MQ-13`) reported with `direct` or documented `approximate` classification; `MQ-03` explicitly distinguishes `approximate` HLS segment-based measurement from `direct` WHEP `getStats()` measurement.
- **Risks:** Host/container clock skew affecting G2G accuracy.

---

## Phase 6 — Recovery, Resilience and Network Adaptability
- **Objective:** Measure playback stability, controlled interruption recovery, player controls, and network impairment adaptability.
- **Scope:** Impairment adapters (publisher restart, network impairment), stall/interruption/recovery calculators, control responsiveness.
- **Included Metrics (+7 new):** `UX-06`, `UX-07`, `UX-08`, `UX-09`, `UX-10`, `UX-12`, `UX-13`.
- **Included Scenarios:** `VAL-04`, `VAL-05`, `VAL-06`, `VAL-07`, `VAL-11`.
- **Applicable Paths:** Paths A–E.
- **Required Diagnostics:** `DIAG-PUB-02`, `DIAG-ING-03`, `DIAG-INF-01`.
- **Prerequisites:** Phase 4 complete.
- **Dependencies:** Phase 4 (can run in parallel with Phase 5 for recovery, stall, control, and `UX-12` continuity/FPS adaptation; full `UX-12` bitrate-adaptation evaluation using `MQ-03` completes once Phase 5's `MQ-03` collector is available).
- **Deliverables:** `adapters/impairment/`, `metrics/recovery_metrics.py`.
- **Acceptance & Exit Criteria:** Controlled publisher restart recovers within SLA (`VAL-07`, covering `UX-09` and `UX-10`); `VAL-04`, `VAL-05`, and `VAL-06` pass. Phase 6 completes the continuity/FPS portion of `UX-12` and partial `VAL-11` evaluation; full `VAL-11` completion (including `MQ-03` bitrate-adaptation evaluation) requires the Phase 5 `MQ-03` collector.
- **Risks:** Windows network impairment tooling complexity.

---

## Phase 7 — Experiment Matrix, Aggregation and Benchmark Reporting
- **Objective:** Automate multi-protocol experiment matrices, repeated trials, statistical aggregation, and cross-run comparison.
- **Scope:** `matrix.sh`, `reporting/aggregate.py` (median, p95, min, max), `reporting/compare.py`, regression reports.
- **Included Metrics:** All 23 finalized metrics (`UX-01`..`UX-13`, `UX-16`, `MQ-01`..`MQ-04`, `MQ-07`..`MQ-09`, `MQ-12`, `MQ-13`).
- **Included Scenarios:** Full `VAL-01`..`VAL-15` matrix.
- **Applicable Paths:** Paths A–E.
- **Required Diagnostics:** All `DIAG-*`.
- **Prerequisites:** Phase 6 complete.
- **Dependencies:** Phases 1–6.
- **Deliverables:** `matrix.sh`, `reporting/aggregate.py`, `reporting/compare.py`.
- **Acceptance & Exit Criteria:** Automated matrix executes across Paths A–E with reproducible `summary.md` and `metrics.json` comparison tables.
- **Risks:** Long total matrix execution time.
