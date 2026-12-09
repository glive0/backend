# Jira Execution Tracker — E2E Viewer Experience Test Suite

- **Jira Space:** `MediaPipelineLayer`
- **Jira Project Key:** `MED`
- **Jira Base URL:** `https://getopensys.atlassian.net/browse/`
- **Last Synchronized:** `2026-12-09T23:45:00+05:30`
- **Sync Status:** Synchronized (0 mismatches)

---

## Phased Execution Tracker (8 Epics + 14 Stories = 22 Issues)

| Phase | Epic / Parent | Feature / Work Item | Jira ID | Jira Status | Local Status | Metrics | Diagnostics | Scenarios | Dependencies | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|
| Phase 0 | `[E2E][Phase 0] Architecture, Scope and Feasibility Closure` | Phase 0 Epic | [MED-8](https://getopensys.atlassian.net/browse/MED-8) | To Do | Complete (Pending Review) | All 23 (planning) | All `DIAG-*` (catalogue) | `VAL-01`..`VAL-15` | Blocks `MED-9` | `README.md`, `METRICS.md`, `FEASIBILITY.md`, `MASTER_PHASE_PLAN.md`, `TRACEABILITY.md` |
| Phase 0 | `MED-8` | `[E2E][P0] Architecture Baseline, Metric Catalogue & Traceability` | [MED-16](https://getopensys.atlassian.net/browse/MED-16) | To Do | Complete | All 23 | All `DIAG-*` | `VAL-01`..`VAL-15` | — | `METRICS.md`, `TRACEABILITY.md`, `MASTER_PHASE_PLAN.md` |
| Phase 0 | `MED-8` | `[E2E][P0] Feasibility Assessment & Prerequisite Verification` | [MED-17](https://getopensys.atlassian.net/browse/MED-17) | To Do | Complete | All 23 | — | — | — | `FEASIBILITY.md` |
| Phase 1 | `[E2E][Phase 1] Framework Foundation and Walking Skeleton` | Phase 1 Epic | [MED-9](https://getopensys.atlassian.net/browse/MED-9) | To Do | Not Started | `UX-01`, `UX-02`, `UX-04`, `UX-05`, `MQ-01`, `MQ-02`, `MQ-04` | `DIAG-PUB-01..02`, `DIAG-ING-01`, `DIAG-INF-01`, `DIAG-HST-01` | `VAL-01`, `VAL-08`, `VAL-09` | Blocked by `MED-8`; Blocks `MED-10` | — |
| Phase 1 | `MED-9` | `[E2E][P1] Config Schema, Resolver, Validator & Approval Gate` | [MED-18](https://getopensys.atlassian.net/browse/MED-18) | To Do | Not Started | — | `DIAG-HST-01` | — | `MED-8` | — |
| Phase 1 | `MED-9` | `[E2E][P1] Orchestrator, Run Directory & Walking Skeleton (RTMP->SRS->HLS)` | [MED-19](https://getopensys.atlassian.net/browse/MED-19) | To Do | Not Started | — | `DIAG-PUB-01..02`, `DIAG-ING-01`, `DIAG-INF-01`, `DIAG-HST-01` | `VAL-01`, `VAL-08`, `VAL-09` | `MED-18` | — |
| Phase 1 | `MED-9` | `[E2E][P1] Player Driver, Collector.js & Basic Metrics Reporting` | [MED-20](https://getopensys.atlassian.net/browse/MED-20) | To Do | Not Started | `UX-01`, `UX-02`, `UX-04`, `UX-05`, `MQ-01`, `MQ-02`, `MQ-04` | — | `VAL-01` | `MED-19` | — |
| Phase 2 | `[E2E][Phase 2] Ingest Protocol Generalization` | Phase 2 Epic | [MED-10](https://getopensys.atlassian.net/browse/MED-10) | To Do | Not Started | Phase 1 metrics (Paths A–B) | Inherited + `DIAG-INF-02`, `DIAG-ING-03` | `VAL-01`, `VAL-12`, `VAL-13` | Blocked by `MED-9`; Blocks `MED-11` | — |
| Phase 2 | `MED-10` | `[E2E][P2] Declarative Path Registry & Path A Adapters (RTMP/RTMPS/SRT)` | [MED-21](https://getopensys.atlassian.net/browse/MED-21) | To Do | Not Started | Phase 1 metrics | Inherited + `DIAG-ING-03` | `VAL-01`, `VAL-12` | `MED-9` | — |
| Phase 2 | `MED-10` | `[E2E][P2] Path B (RTSP/RTSPS) & On-Demand Pull Lifecycle` | [MED-22](https://getopensys.atlassian.net/browse/MED-22) | To Do | Not Started | Phase 1 metrics | `DIAG-INF-02`, `DIAG-ING-03` | `VAL-13` | `MED-21` | — |
| Phase 3 | `[E2E][Phase 3] WHIP/WHEP and Transcoding` | Phase 3 Epic | [MED-11](https://getopensys.atlassian.net/browse/MED-11) | To Do | Not Started | `MQ-08` (+ Phase 1–2) | Inherited + `DIAG-ING-02`, `DIAG-TRN-01` | `VAL-01`, `VAL-12`, `VAL-14` | Blocked by `MED-10`; Blocks `MED-12` | — |
| Phase 3 | `MED-11` | `[E2E][P3] WHIP/WHEP Adapters & Opus-to-AAC Transcoding (Paths C & D)` | [MED-23](https://getopensys.atlassian.net/browse/MED-23) | To Do | Not Started | `MQ-08` | Inherited + `DIAG-ING-02`, `DIAG-TRN-01` | `VAL-01`, `VAL-12`, `VAL-14` | `MED-10` | — |
| Phase 4 | `[E2E][Phase 4] Dual Delivery and Multi-Viewer` | Phase 4 Epic | [MED-12](https://getopensys.atlassian.net/browse/MED-12) | To Do | Not Started | `UX-16` (+ Phase 1–3) | `DIAG-INF-01`, `DIAG-INF-02`, `DIAG-HST-01` | `VAL-08`, `VAL-10`, `VAL-15` | Blocked by `MED-11`; Blocks `MED-13`, `MED-14` | — |
| Phase 4 | `MED-12` | `[E2E][P4] WHIP Dual Delivery (Path E) & Concurrent Viewers` | [MED-24](https://getopensys.atlassian.net/browse/MED-24) | To Do | Not Started | `UX-16` | `DIAG-INF-01`, `DIAG-INF-02`, `DIAG-HST-01` | `VAL-08`, `VAL-10`, `VAL-15` | `MED-11` | — |
| Phase 5 | `[E2E][Phase 5] Advanced Media Quality and Timing` | Phase 5 Epic | [MED-13](https://getopensys.atlassian.net/browse/MED-13) | To Do | Not Started | `UX-03`, `UX-11`, `MQ-03`, `MQ-07`, `MQ-09`, `MQ-12`, `MQ-13` | `DIAG-PUB-01`, `DIAG-TRN-01`, `DIAG-HST-01` | `VAL-02`, `VAL-03` | Blocked by `MED-12`; Parallel w/ `MED-14`; Blocks `MED-15` | — |
| Phase 5 | `MED-13` | `[E2E][P5] Derived Marker Fixtures, G2G Latency & A/V Sync` | [MED-25](https://getopensys.atlassian.net/browse/MED-25) | To Do | Not Started | `UX-03`, `UX-11` | `DIAG-PUB-01`, `DIAG-TRN-01`, `DIAG-HST-01` | `VAL-02`, `VAL-03` | `MED-12` | — |
| Phase 5 | `MED-13` | `[E2E][P5] Audio Continuity, Bitrate & Bitstream Inspection` | [MED-26](https://getopensys.atlassian.net/browse/MED-26) | To Do | Not Started | `MQ-03`, `MQ-07`, `MQ-09`, `MQ-12`, `MQ-13` | `DIAG-PUB-01`, `DIAG-TRN-01`, `DIAG-HST-01` | `VAL-02` | `MED-12` (provides `MQ-03` for full `MED-28`) | — |
| Phase 6 | `[E2E][Phase 6] Recovery, Resilience and Network Adaptability` | Phase 6 Epic | [MED-14](https://getopensys.atlassian.net/browse/MED-14) | To Do | Not Started | `UX-06`..`UX-10`, `UX-12`, `UX-13` | `DIAG-PUB-02`, `DIAG-ING-03`, `DIAG-INF-01` | `VAL-04`..`VAL-07`, `VAL-11` | Blocked by `MED-12`; Parallel w/ `MED-13`; Blocks `MED-15` | — |
| Phase 6 | `MED-14` | `[E2E][P6] Stalls, Interruptions, Stability & Recovery` | [MED-27](https://getopensys.atlassian.net/browse/MED-27) | To Do | Not Started | `UX-06`..`UX-10`, `UX-13` | `DIAG-PUB-02`, `DIAG-ING-03`, `DIAG-INF-01` | `VAL-04`..`VAL-07` | `MED-12` | — |
| Phase 6 | `MED-14` | `[E2E][P6] Network Impairment & Adaptability (UX-12)` | [MED-28](https://getopensys.atlassian.net/browse/MED-28) | To Do | Not Started | `UX-12` | `DIAG-ING-03` | `VAL-11` | `MED-12` (full `VAL-11` needs `MQ-03` from `MED-26`) | — |
| Phase 7 | `[E2E][Phase 7] Experiment Matrix, Aggregation and Benchmark Reporting` | Phase 7 Epic | [MED-15](https://getopensys.atlassian.net/browse/MED-15) | To Do | Not Started | 0 new (all 23 aggregated) | All `DIAG-*` | Full `VAL-01`..`VAL-15` | Blocked by `MED-13`, `MED-14` | — |
| Phase 7 | `MED-15` | `[E2E][P7] Experiment Matrix, Aggregation & Benchmark Reporting` | [MED-29](https://getopensys.atlassian.net/browse/MED-29) | To Do | Not Started | All 23 aggregated | All `DIAG-*` | `VAL-01`..`VAL-15` | `MED-13`, `MED-14` | — |
