# Master Tracker, Benchmark Sets & 16-Category Insights Architecture

**Status:** Approved Target Architecture (`1.0.0`)  
**Workspace:** `D:\oplbackend\benchmark\e2e`  
**Database:** MongoDB Atlas — `e2e_metrics`

---

## 1. Initial Repository & Live Database Audit

### 1.1 Existing MongoDB Collections & Live Counts
1. `metric_definitions` (`23` docs) — Unique `uniq_metric_id` (`14` UX + `9` MQ).
2. `pipeline_paths` (`9` docs) — Unique `uniq_path_slug` (`rtmp_hls`, `rtmps_hls`, `srt_hls`, `rtsp_hls`, `rtsps_hls`, `whip_hls`, `whip_whep`, `path_e_hls`, `path_e_whep`).
3. `variation_definitions` (`13` docs) — Unique `uniq_var_id` (`VAR-01`–`VAR-13`).
4. `sweeps` (`13` docs) — Indexes: `uniq_sweep_id`, `idx_status_created`.
5. `e2e_runs` (`40` docs) — Indexes: `uniq_run_id`, `idx_sweep_ts`, `idx_path_ts`, `idx_commit_ts`.
6. `metric_observations` (`920` docs) — Indexes: `uniq_run_metric`, `idx_metric_valid_path_ts`, `idx_metric_valid_var`, `idx_metric_valid_commit`.
7. `analysis_reports` (`13` docs) — Indexes: `uniq_report_id`, `idx_type_gen`, `idx_sweep_type`.

### 1.2 Document Relationships & Lifecycle Audit
- **Run & Sweep Lifecycle:** `matrix_sweep.py` creates `sweeps` via `upsert_sweep()`, executes each trial via `comprehensive_runner.run_comprehensive_pipeline()` in an ephemeral temp dir, persists `e2e_runs` + `23` `metric_observations` via `mongo_sink.persist_run_from_dir()`, and writes an `ofat_sweep_summary` to `analysis_reports`.
- **Reproducibility & Provenance:** `e2e_runs` stores `provenance` (`git_commit`, `git_branch`, `resolved_config_sha256`, `media_fixture_id`, `is_derived_media`), `compute_capacity`, `server_config_snapshot`, `deployment_topology`, `stage_summaries`, and `evidence_refs`.
- **Reporting:** `aggregate.py` (`aggregate_metric_values`) and `compare.py` (`render_comparison_markdown`) provide basic statistical helpers; `analysis_reports` currently stores only `ofat_sweep_summary`.
- **Test Coverage:** `44` passing unit/integration tests across `9` test files (`tests/test_*.py`).
- **Identified Gaps Addressed by This Architecture:**
  1. No top-level `master_trackers` initiative or `benchmark_sets` immutable generation entity exists.
  2. `sweeps`, `e2e_runs`, `metric_observations`, and `analysis_reports` lack `master_tracker_id` / `benchmark_set_id` links.
  3. No path-to-variation applicability matrix frozen inside a set's execution scope.
  4. No `insights` collection or modular 16-category (`INS-01`–`INS-16`) analytical engine.
  5. No cross-set regression/comparability engine or dependency-aware archival/purge workflow.

---

## 2. Collection Relationship Diagram

```mermaid
erDiagram
    master_trackers ||--o{ benchmark_sets : "owns (master_tracker_id)"
    benchmark_sets ||--o{ sweeps : "scopes (benchmark_set_id)"
    benchmark_sets ||--o{ e2e_runs : "captures (benchmark_set_id)"
    sweeps ||--o{ e2e_runs : "groups (sweep_id)"
    e2e_runs ||--|{ metric_observations : "measures 23 (run_id)"
    benchmark_sets ||--o{ insights : "evaluates (benchmark_set_id)"
    master_trackers ||--o{ analysis_reports : "summarizes (master_tracker_id)"
    metric_definitions ||--o{ metric_observations : "defines (metric_id)"
    pipeline_paths ||--o{ e2e_runs : "routes (path_slug)"
    variation_definitions ||--o{ sweeps : "parameterizes (var_id)"
```

---

## 3. Core Architectural Rules
- **10 Collections Total:** Existing `7` collections preserved + `master_trackers`, `benchmark_sets`, `insights`.
- **No Unbounded Embedding:** Trackers never embed set/run/insight arrays; sets never embed run/observation arrays; insights reference `source_run_ids`, `source_sweep_ids`, `source_observation_ids`, and `source_insight_ids`.
- **Configuration Immutability:** `benchmark_sets` freezes `configuration_snapshot` (infra, player, media, paths, variations, metrics, framework + SHA-256 hashes) and `applicability_matrix`. Once `status` leaves `draft`/`validated`, configuration cannot mutate silently.
- **Lifecycle Separation:** Execution completion (`execution_complete`) is distinct from analysis completion (`completed`).
- **16 Insight Categories (`INS-01`–`INS-16`):** Modular 5-layer engine (`Layer 1 Descriptive`, `Layer 2 Comparative`, `Layer 3 Relationship & Behaviour`, `Layer 4 Statistical Validation`, `Layer 5 Optimization`) with deterministic IDs, `evaluation_status`, `measurement_quality`, derived `confidence`, and supersession (`lifecycle.supersedes_insight_id`).
- **Archival & Governance:** Permanent retention by default; lifecycle `active` → `archived` → `pending_deletion_review` → `approved_for_deletion` → `purged` with dependency checks blocking baseline/referenced deletion.

---

## 4. Migration & Compatibility Strategy
- **Backward Compatibility:** All new fields (`master_tracker_id`, `benchmark_set_id`) on `sweeps`, `e2e_runs`, `metric_observations`, and `analysis_reports` are optional/nullable so all `40` existing `e2e_runs` and `920` `metric_observations` remain valid and readable without forced mutation.
- **Non-Destructive Migration (`reporting/mongo_migration.py`):** Idempotently creates the `3` new collections and additive indexes. Historical runs are **not** auto-assigned to a tracker without explicit operator provenance confirmation (`backfill_historical_set()`).
- **Rollback Strategy:** Drop only the `3` new collections (`master_trackers`, `benchmark_sets`, `insights`) and newly added indexes if ever needed; existing `7` collections and historical documents remain untouched.

---

## 5. Incremental Path-Level Execution & Lifecycle Refinement

### 5.1 Updated Lifecycle Diagram (Path-Level vs Benchmark Set-Level)

```mermaid
flowchart LR
    subgraph SetLifecycle["Benchmark Set Lifecycle (MT-001-SET-001)"]
        D[draft] --> V[validated]
        V --> R[running]
        R -->|"All required paths done, 0 failed, 0 missing/invalid"| EC[execution_complete]
        R -->|"Unrecovered trial failures / invalid runs"| P[partial]
        EC --> AR[analysis_running]
        AR -->|"All applicable path, variation, configuration, set & cross-path insights complete (cross-set if ref valid)"| C[completed]
        C --> A[archived]
    end

    subgraph PathLifecycle["Independent Path Execution (per path_slug)"]
        PP[pending] --> PR[running]
        PR --> PEC[execution_complete]
        PEC -->|"Evaluate path + variation + configuration insights"| PC[completed]
        PR -->|"Trial failure"| PF[partial / failed]
    end

    PR -.->|"Updates path_status & coverage"| R
    PC -.->|"Triggers incremental set, config & cross-path refresh"| AR
```

### 5.2 Path-Level vs Benchmark Set-Level Status Model
Inside `benchmark_sets`:
- **`path_status.<path_slug>` (independent per path):**
  - `expected_variations`, `completed_variations`, `expected_runs`, `completed_runs`, `failed_runs`, `missing_observations`
  - `execution_status`: `pending` | `running` | `execution_complete` | `partial` | `failed`
  - `insight_status`: `not_started` | `in_progress` | `completed` | `partial`
- **`coverage` & `analysis` (Benchmark Set level):**
  - `expected_paths`, `completed_paths`, `pending_paths`, `partial_paths`, `failed_paths`
  - `expected_sweeps`, `completed_sweeps`, `expected_runs`, `pending_runs`, `in_progress_runs`, `completed_runs`, `failed_runs`, `missing_metric_observations`, `invalid_runs`, `invalid_observations`
  - `insight_coverage` (`paths_evaluated`, `set_evaluated`), `cross_path_analysis_status` (`not_applicable` | `not_started` | `completed`)
  - **Completion Gate:** `benchmark_sets.status` transitions to `completed` **only** when `completed_paths == expected_paths`, `failed_runs == 0` (at logical-trial level), `missing_metric_observations == 0`, `invalid_runs == 0`, `invalid_observations == 0`, all applicable `path`, `variation`, `configuration`, and `benchmark_set` insights are complete, and eligible `cross_path` analysis is complete (`cross_set` runs conditionally when a valid comparable reference set exists). While additional required paths remain, the set stays `running` (or `partial` if unrecovered failures/invalidities exist).

### 5.3 Incremental Insight Evaluation Strategy (All Six Scopes)

1. **`path` Scope:** Triggered immediately after an individual `path_slug` finishes execution. Evaluates all `16` categories for deterministic `scope_key = "path|pipeline_path=<slug>"`, persisting explicit `insufficient_data`, `not_applicable`, `not_measurable`, or `invalid_data` where appropriate.
2. **`variation` Scope:** Triggered as soon as a sweep (`VAR-XX`) completes for a path (`>= 2` sweep values). Deterministic identity requires `scope_key = "variation|pipeline_path=<slug>|var_id=<VAR-XX>"` (always path-qualified so unrelated pipeline paths are never accidentally combined).
3. **`configuration` Scope:** Triggered when `>= 2` comparable configurations exist within the same `pipeline_path`. Uses a deterministic **comparison-group identity** `scope_key = "configuration|pipeline_path=<slug>|comparison_group=<group_id>"` (where `group_id` is derived deterministically from the sorted compared configuration hashes), preserving all compared configuration hashes in `evidence.compared_config_hashes`. Path-qualification and comparability validation ensure unrelated paths or incomparable configurations cannot share an insight scope.
4. **`benchmark_set` Scope:** Triggered after the first path completes and incrementally refreshed whenever a new path completes or retries resolve (`scope_key = "benchmark_set"`). Only affected categories/scopes are re-evaluated by comparing `source_run_ids` / `source_observation_ids` against the latest active set runs.
5. **`cross_path` Scope (`INS-13`):** Remains `not_applicable` / `insufficient_data` while `< 2` paths have completed runs; becomes eligible and is evaluated/refreshed automatically (`scope_key = "cross_path"`) once `>= 2` paths in the same set have comparable completed runs.
6. **`cross_set` Scope (`INS-14`):** Conditional on a valid comparable `reference_set_id` and `target_set_id` (`scope_key = "cross_set|reference_set_id=<ref>|target_set_id=<tgt>"`); remains `not_applicable` when no valid comparable reference set exists.
7. **Versioning & Supersession Direction:** Regenerating an insight with a new `analysis_version` or refreshed dataset creates the **new** insight with `lifecycle.status = "active"` and `lifecycle.supersedes_insight_id = "<previous_insight_id>"`, while updating the **previous** version to `lifecycle.status = "superseded"`. Historical versions are never silently overwritten, and every version retains full `evidence` provenance (`source_run_ids`, `source_sweep_ids`, `source_observation_ids`, `source_insight_ids`).

### 5.4 Insight Scope & Applicability Matrix (All 16 Categories)

| Category | `path` | `variation` | `configuration` | `benchmark_set` | `cross_path` | `cross_set` | Required Source Data |
|---|---|---|---|---|---|---|---|
| `INS-01` Performance Summary | Yes | Yes | Yes | Yes | No | No | `status: ok` numeric UX/MQ observations |
| `INS-02` Reliability Analysis | Yes | Yes | Yes | Yes | No | No | `UX-02,04,05,06,07,08,09,10`, `MQ-07,09` |
| `INS-03` Latency Analysis | Yes | Yes | Yes | Yes | No | No | `UX-01,03,09,13` |
| `INS-04` Media Quality Analysis | Yes | Yes | Yes | Yes | No | No | `UX-11`, `MQ-01,02,03,04,07,08,09,12,13` |
| `INS-05` Variation Impact | Yes | Yes | No | Yes | No | No | `sweeps`, `variation`, `>=2` sweep values |
| `INS-06` Configuration Comparison | Yes | No | Yes | Yes | No | No | `>=2` runs + config snapshots |
| `INS-07` Correlation Analysis | Yes | No | No | Yes | No | No | `>=3` paired runs (`numeric_value`) |
| `INS-08` Scalability Analysis | Yes | No | No | Yes | No | No | `UX-16`, `MQ-02` (`VAR-07` / multi-viewer) |
| `INS-09` Network Behaviour | Yes | Yes | No | Yes | No | No | `UX-12`, `UX-04`, `MQ-02,03` (HLS paths) |
| `INS-10` Resource Utilization | Yes | No | No | Yes | No | No | `e2e_runs.resource_telemetry` (else `insufficient_data`) |
| `INS-11` Consistency Analysis | Yes | Yes | Yes | Yes | No | No | `>=2` repeated comparable runs |
| `INS-12` Threshold & Acceptance | Yes | No | Yes | Yes | No | No | Explicit `approved_thresholds` (else `not_applicable`) |
| `INS-13` Cross-Path Comparison | No | No | No | No | Yes | No | `>=2` completed paths in same set |
| `INS-14` Regression Analysis | No | No | No | No | No | Yes | Reference + target set comparable runs |
| `INS-15` Data Quality & Measurement | Yes | No | No | Yes | No | No | `e2e_runs`, `metric_observations`, `evidence_refs` |
| `INS-16` Multi-Objective Optimization | Yes | No | Yes | Yes | No | No | `>=2` runs with multi-objective metrics |

### 5.5 Safe Tracker & Benchmark Set Resolution Logic
1. If `master_tracker_id` and `benchmark_set_id` are explicitly provided: validate both exist, `benchmark_set_id` belongs to `master_tracker_id`, `status` is executable (`validated` | `running` | `partial`), and current `build_configuration_snapshot().overall_snapshot_hash` matches the frozen `configuration_snapshot.overall_snapshot_hash` (abort if drifted).
2. If IDs are omitted: query eligible executable sets (`status in {"validated", "running", "partial"}`).
   - Exactly `1` eligible set → bind to it.
   - `0` or `>1` eligible sets → **abort and require explicit `--master-tracker-id` / `--benchmark-set-id` selection**.
3. Never silently switch sets during execution.

### 5.6 Evidence Retention & Cleanup Sequence
Strict order for every execution attempt (including failed attempts and retries):
`Execute → Collect Evidence → Validate Evidence → Persist MongoDB Records (e2e_runs + 23 metric_observations + stage_summaries + evidence_summary) → Verify Persistence & Evidence References → Cleanup Temp Dir`.
Temporary directories are never removed until MongoDB confirms `persistence_status.state == "complete"` and `23/23` observations + `evidence_summary`.

### 5.7 Failed-Run Retry & Recovery Lifecycle
- **Logical Trial vs Execution Attempt:**
  - **Logical Planned Trial (`trial_id`):** Deterministic identity `<benchmark_set_id>|<path_slug>|<var_id>|<value>|rep<k>` representing one required cell of the frozen `applicability_matrix`.
  - **Individual Execution Attempt (`run_id`):** Every execution (initial or retry) receives a **new unique `run_id`** (`<timestamp>_<path_slug>_<var_id>_<val>_try<n>`), linked via `trial_id`, `attempt_number` (`1, 2, ...`), `retry_of_run_id` (nullable; references the **immediately preceding attempt's `run_id`** so retries form an explicit chain back to `attempt_number: 1`), `sweep_id`, `path_slug`, `variation`, `benchmark_set_id`, and `master_tracker_id`.
- **`max_retries` vs `max_attempts`:** `max_retries` denotes the number of retries allowed **after** the initial attempt (`attempt_number = 1`); therefore `max_attempts = 1 + max_retries` (e.g., `max_retries = 2` allows attempts `1`, `2`, and `3`).
- **Immutability & Permanent Retention:** All attempts (both `status: "failed"` and `status: "completed"`) are **preserved permanently** and never overwritten or deleted.
- **Retry & Resume Semantics:**
  - A failed logical trial may be retried within the same sweep while `attempt_number <= 1 + max_retries`.
  - A partially completed path resumes by querying `trial_id`s in the path's `applicability_matrix` that do not yet have a `status: "completed"` `e2e_runs` attempt.
  - **Coverage Accounting (`expected_runs`, `pending_runs`, `in_progress_runs`, `completed_runs`, `failed_runs`):**
    - `expected_runs`: count of planned logical trials from the frozen `applicability_matrix`.
    - `pending_runs`: count of distinct `trial_id`s with zero execution attempts so far.
    - `in_progress_runs`: count of distinct `trial_id`s with an active `status: "running"` attempt (including active retries after a prior failed attempt).
    - `completed_runs`: count of distinct `trial_id`s with a valid `status: "completed"` attempt.
    - `failed_runs`: count of distinct `trial_id`s whose latest attempt is `status: "failed"` and no retry is currently running (once a retry starts, the `trial_id` moves to `in_progress_runs`; once a retry succeeds, it moves to `completed_runs`).
    - **Exact Reconciliation Invariant:** `expected_runs == pending_runs + in_progress_runs + completed_runs + failed_runs`, while `total_attempt_count` preserves all historical attempts permanently.
  - **Retries Exhausted:** If `attempt_number == 1 + max_retries` ends in `status: "failed"` without a `completed` run, the `trial_id` remains counted in `failed_runs`, the path's `execution_status` becomes `partial` (if other trials succeeded) or `failed`, and the Benchmark Set transitions to `partial` (never `completed`).

### 5.8 Execution Completion vs Measurement Completeness
Presence of `23` `metric_observations` documents per run establishes **persistence completeness**, not that all `23` metrics were successfully measured.

- **Three Explicit Observation Conditions:**
  - **Missing Observation:** Expected `metric_id` document does not exist in `metric_observations` → **blocks** execution completion (`missing_metric_observations > 0`).
  - **Not Measured (`status: "not_measured"`):** Document exists with `value: null` because a valid measurement could not be obtained (never converted to `0`) → **does not block** execution completion if honest/expected, but is tracked in measurement completeness.
  - **Invalid (`status: "invalid"` or `execution_validity.player_session_valid: false`):** Measurement or execution failed validation → **blocks** Benchmark Set `completed` status (`invalid_runs > 0` or `invalid_observations > 0`).
- **Separate Accounting Fields in `benchmark_sets.coverage` & `measurement_completeness`:**
  - `missing_metric_observations` (blocks completion)
  - `valid_measured_observations` (`status: "ok"`)
  - `not_measured_observations` (`status: "not_measured"`)
  - `not_applicable_observations` (`status: "not_applicable"`)
  - `invalid_observations` (`status: "invalid"`)
  - `quality_distribution`: `{direct: <int>, approximate: <int>, not_measured: <int>}`

### 5.9 Dynamic Expected-Run Derivation (359-Run Worked Example)
Expected runs are **never hardcoded**; they are computed deterministically from the frozen `applicability_matrix` and explicitly approved exclusions. Approved exclusions operate at two explicit granularities:
- **Path/Variation level (`excluded_var(p, v)`):** excludes an entire `(path_slug, var_id)` sweep cell.
- **Individual Variation-Value level (`excluded_values(p, v)`):** excludes specific sweep values from `values(p, v)` while retaining the remaining values.
*(Repetition counts are governed directly by `repetitions(p, v)`.)*

$$\text{expected\_runs} = \sum_{p \in \text{Paths}} \sum_{v \in \text{Vars}} \mathbf{1}_{\text{applicable}(p, v)} \times \mathbf{1}_{\neg \text{excluded\_var}(p, v)} \times \bigl|\text{values}(p, v) \setminus \text{excluded\_values}(p, v)\bigr| \times \text{repetitions}(p, v)$$

**Worked Derivation from `configs/variations.yaml` & `resolver/path_registry.py` (`repetitions = 1`, zero exclusions):**
- Baseline values per path across `VAR-01`..`VAR-13` (for standard HLS paths with `1` `VAR-03` codec):
  `VAR-01(4) + VAR-02(4) + VAR-03(1) + VAR-04(5) + VAR-05(3) + VAR-06(4) + VAR-07(4) + VAR-08(4) + VAR-09(1) + VAR-10(1) + VAR-11(3) + VAR-12(3) + VAR-13(3) = 40` runs/path.
- **6 standard HLS paths** (`rtmp_hls`, `rtmps_hls`, `srt_hls`, `rtsp_hls`, `rtsps_hls`, `path_e_hls`): `6 × 40 = 240` runs (`6 × 13 = 78` sweeps).
- **`whip_hls`:** `VAR-03` supports `2` codecs (`H.264+Opus`, `H.264+AAC`, `+1`) → `41` runs (`13` sweeps).
- **2 WHEP paths** (`whip_whep`, `path_e_whep`): `VAR-03` supports `4` codecs (`+3`), and `VAR-08` HLS proxy is `not_applicable` (`-4`) → `39` runs/path × `2 = 78` runs (`2 × 12 = 24` sweeps).
- **Total:** `240 + 41 + 78 = 359` expected runs across `78 + 13 + 24 = 115` sweeps and `9` paths.
- **Sensitivity:** Any change to path applicability, variation value counts, repetitions (`r`), or exclusions deterministically updates `expected_runs` inside a **new** Benchmark Set without altering existing sets.


---

## 6. Implementation Verification Status (`2026-12-12`)

- **Implemented & Automated-Test Verified (`52/52` passing):**
  - 10-collection MongoDB schema + `idx_set_trial` (`benchmark_set_id: 1, trial_id: 1`) (`mongo_migration.py`).
  - `master_trackers` & `benchmark_sets` lifecycle, `resolve_executable_tracker_and_set()`, `excluded_vars` / `excluded_values`, `359`-run dynamic derivation, `expected == pending + in_progress + completed + failed` invariant, and `invalid_runs == 0` / `invalid_observations == 0` completion gate.
  - All 16 insight categories (`INS-01`–`INS-16`), deterministic 6-scope `scope_key`s (`path`, `variation`, `configuration` comparison-group, `benchmark_set`, `cross_path`, `cross_set`), idempotency & `superseded` versioning.
  - `INS-14` cross-set comparability enforcement (`eval_ins_14_regression()` via `check_run_comparability()`) and `compare_benchmark_sets()`, verified with positive, negative, insufficient-data, provenance, and idempotency tests.
  - `matrix_sweep.py` logical-trial retry, recovery, resume, and retry-exhaustion loop, verified via mocked `execute_sweep()` tests.
  - Archival, dependency preview, and guarded purge (`archival.py`).
- **Deferred / Awaiting Execution Authorization:**
  - `INS-10` (Resource Utilization): remains deferred (`insufficient_data`) until host/container CPU & memory telemetry (`e2e_runs.resource_telemetry`) is implemented.
  - Live benchmark execution under `MT-001-SET-001` (`rtmp_hls` and remaining paths): requires separate explicit execution authorization.
