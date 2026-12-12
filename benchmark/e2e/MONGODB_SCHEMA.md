# MongoDB Atlas Schema & Analytics Architecture (`e2e_metrics`)

> [!NOTE]
> **Document Status:** Finalized Schema Baseline (Pre-Implementation).  
> **Platform:** MongoDB Atlas (`e2e_metrics` database), starting on **M0 Free Tier** and designed to scale to higher Atlas tiers without schema redesign.

---

## 1. Confirmed Architectural Decisions

| Decision | Selection |
|---|---|
| **Database Platform / Tier** | MongoDB Atlas (initial: **M0 Free Tier**, upgradeable without schema changes) |
| **Database Name** | `e2e_metrics` |
| **Authoritative Analytical Store & Reports** | MongoDB Atlas (`metric_observations` + `analysis_reports`) |
| **Raw Evidence & High-Frequency Telemetry** | Local filesystem (`benchmark/e2e/runs/<run-id>/`), referenced by checksum in `e2e_runs` |
| **Retention Policy** | Retain historical results permanently; no routine deletion to stay on M0 |

---

## 2. Seven-Collection Architecture

| # | Collection | Responsibility |
|---|---|---|
| 1 | `sweeps` | Experiment campaign metadata, planned repetitions, and completion/failure tracking. |
| 2 | `e2e_runs` | Authoritative immutable record per execution (config, environment, compute capacity, server snapshot, provenance, validity, artifact refs). **No embedded metrics.** |
| 3 | `metric_observations` | Canonical source of run-level metric results (up to 23 docs/run) with denormalized query dimensions. |
| 4 | `analysis_reports` | Authoritative persistent store for all generated statistical & comparative reports. |
| 5 | `metric_definitions` | Seeded catalogue of all **23 primary metrics** (`UX-01`–`16`, `MQ-01`–`13`). |
| 6 | `pipeline_paths` | Seeded catalogue of the **9 pipeline path variants** (`rtmp_hls`..`path_e_whep`). |
| 7 | `variation_definitions` | Seeded catalogue of **`VAR-01`–`VAR-13`** from `VARIATIONS.md`. |

---

## 3. Collection Schemas & Representative Documents

### 3.1 `sweeps`
States: `planned`, `running`, `completed`, `partial`, `failed`.
```json
{
  "sweep_id": "20261211T175021Z_rtmp_hls_var01",
  "name": "Path A RTMP->HLS FPS Sweep",
  "status": "completed",
  "path_slug": "rtmp_hls",
  "variation": { "var_id": "VAR-01", "dimension": "fps" },
  "planned_values": [24, 30, 50, 60],
  "planned_repetitions": 5,
  "expected_runs": 20,
  "completed_runs": 20,
  "failed_runs": 0,
  "started_at": { "$date": "2026-12-11T17:50:21Z" },
  "completed_at": { "$date": "2026-12-11T17:55:10Z" },
  "created_at": { "$date": "2026-12-11T17:50:20Z" },
  "schema_version": "1.0.0"
}
```

### 3.2 `e2e_runs`
Authoritative execution record; **never duplicates metric values**.
```json
{
  "run_id": "20261211T175021Z_rtmp_hls_var01_60fps",
  "sweep_id": "20261211T175021Z_rtmp_hls_var01",
  "timestamp": { "$date": "2026-12-11T17:50:21Z" },
  "status": "completed",
  "path_slug": "rtmp_hls",
  "variation": { "var_id": "VAR-01", "dimension": "fps", "value": 60 },
  "config": {
    "publisher_type": "ffmpeg_local",
    "resolution": "1280x720",
    "fps": 60,
    "video_codec": "h264",
    "audio_codec": "aac",
    "video_bitrate_kbps": 2500,
    "audio_bitrate_kbps": 128,
    "gop_frames": 120,
    "viewers": 1,
    "duration_sec": 10
  },
  "environment": {
    "srs_version": "7.0.218",
    "mediamtx_version": "1.20.0",
    "ffmpeg_version": "9.1",
    "chrome_version": "158.0.0.0",
    "playwright_version": "1.65.3",
    "python_version": "3.15.0",
    "os": "Windows"
  },
  "compute_capacity": {
    "cpu_cores": 16,
    "ram_total_gb": 32.0,
    "srs_cpu_pct_avg": 4.2,
    "srs_mem_mb_avg": 48.5,
    "host_cpu_pct_avg": 22.1
  },
  "server_config_snapshot": {
    "srs": { "hls_fragment": 2, "hls_window": 10, "hls_storage": "tmpfs" },
    "mediamtx": { "source_on_demand": false, "api": false }
  },
  "deployment_topology": {
    "infra_deployment_mode": "local",
    "player_deployment_mode": "local",
    "network_rtt_ms": 0.5
  },
  "provenance": {
    "git_commit": "69e480a",
    "git_branch": "dev",
    "resolved_config_sha256": "e3b0c442...",
    "framework_version": "0.1.0",
    "collector_version": "0.1.0",
    "media_fixture_id": "var01_fps/720p_60fps.mkv",
    "is_derived_media": true
  },
  "execution_validity": {
    "ingest_verified": true,
    "publisher_healthy": true,
    "player_session_valid": true,
    "invalidating_errors": []
  },
  "evidence_refs": [
    {
      "run_dir_rel": "runs/20261211T175021Z_rtmp_hls_var01_60fps",
      "filename": "metrics.json",
      "artifact_type": "metrics_json",
      "sha256": "a1b2c3...",
      "size_bytes": 3642
    }
  ],
  "persistence_status": {
    "state": "complete",
    "expected_metric_count": 23,
    "persisted_metric_count": 23,
    "missing_metric_ids": [],
    "attempts": 1,
    "last_error": null
  },
  "schema_version": "1.0.0",
  "created_at": { "$date": "2026-12-11T17:50:35Z" }
}
```

### 3.3 `metric_observations`
**23 documents per run** (every expected metric ID must have an observation document, including `not_measured`, `not_applicable`, and `invalid` outcomes; a missing observation document indicates incomplete persistence and must be reconciled). Quality: `direct` | `approximate` | `not_measured`. Status: `ok` | `not_applicable` | `not_measured` | `invalid`. Missing/unavailable values are `null` (**never `0`**).
```json
{
  "run_id": "20261211T175021Z_rtmp_hls_var01_60fps",
  "metric_id": "MQ-08",
  "category": "MQ",
  "name": "Delivered Audio Format",
  "value": { "codec": "aac", "sampleRateHz": 48000, "channels": 2 },
  "numeric_value": null,
  "unit": "codec",
  "quality": "direct",
  "status": "ok",
  "sweep_id": "20261211T175021Z_rtmp_hls_var01",
  "path_slug": "rtmp_hls",
  "timestamp": { "$date": "2026-12-11T17:50:21Z" },
  "git_commit": "69e480a",
  "variation": { "var_id": "VAR-01", "dimension": "fps", "value": 60 },
  "config_dims": {
    "resolution": "1280x720",
    "fps": 60,
    "video_codec": "h264",
    "audio_codec": "aac",
    "video_bitrate_kbps": 2500,
    "audio_bitrate_kbps": 128,
    "gop_frames": 120,
    "viewers": 1,
    "publisher_type": "ffmpeg_local",
    "duration_sec": 10
  },
  "srs_tuning": { "hls_fragment": 2, "hls_window": 10 },
  "is_valid": true,
  "schema_version": "1.0.0"
}
```

### 3.4 `analysis_reports`
Report types: `sweep_summary`, `variation_analysis`, `cross_path_comparison`, `regression_analysis`, `concurrency_analysis`, `infrastructure_tuning`, `multi_objective_optimization`.

**Reproducibility Contract:** `source_run_ids` is the authoritative source boundary; `source_watermark` is supplementary and cannot independently identify the source dataset. Every report preserves `config_snapshot` (configuration dimensions and analysis inputs), `filters`, `analysis_parameters`, `query_version`, and `analysis_version` so re-running against `run_id in source_run_ids` reproduces the exact report even after newer runs are inserted, without duplicating run-level data.
```json
{
  "report_id": "sweep_summary:20261211T175021Z_rtmp_hls_var01:v1",
  "report_type": "sweep_summary",
  "sweep_id": "20261211T175021Z_rtmp_hls_var01",
  "source_run_ids": ["20261211T175021Z_rtmp_hls_var01_24fps", "20261211T175021Z_rtmp_hls_var01_30fps"],
  "path_slug": "rtmp_hls",
  "variation": { "var_id": "VAR-01", "dimension": "fps" },
  "config_snapshot": {
    "resolution": "1280x720",
    "video_codec": "h264",
    "audio_codec": "aac",
    "video_bitrate_kbps": 2500
  },
  "metric_ids": ["UX-01", "MQ-02", "MQ-04"],
  "filters": { "is_valid": true, "status": "ok" },
  "results": [
    {
      "group": { "fps": 30 },
      "metric_id": "UX-01",
      "median": 2787.1,
      "p95": 2910.0,
      "min": 2650.0,
      "max": 2950.0,
      "mean": 2790.2,
      "sample_count": 5
    }
  ],
  "sample_counts": { "valid": 20, "invalid": 0, "not_measured": 0, "not_applicable": 0 },
  "excluded_observation_counts": { "invalid": 0, "not_measured": 0 },
  "analysis_parameters": {
    "percentile_method": "exact_python",
    "pareto_constraints": { "UX-04_max": 0, "UX-08_min": 99.0 }
  },
  "source_watermark": { "$date": "2026-12-11T17:55:10Z" },
  "generated_at": { "$date": "2026-12-11T18:00:00Z" },
  "query_version": "1.0.0",
  "analysis_version": "1.0.0",
  "schema_version": "1.0.0"
}
```

### 3.5 `metric_definitions`, `pipeline_paths`, `variation_definitions`
- **`metric_definitions` (23 docs):** `{ metric_id, name, category, unit, description, optimization_direction, phase }` (no `DIAG-*` or `VAL-*`).
- **`pipeline_paths` (9 docs):** `rtmp_hls`, `rtmps_hls`, `srt_hls`, `rtsp_hls`, `rtsps_hls`, `whip_hls`, `whip_whep`, `path_e_hls`, `path_e_whep` (`{ path_slug, path_group, ingest_protocol, infrastructure, transcoding, playback_protocol, dual_delivery_parent }`).
- **`variation_definitions` (13 docs):** `VAR-01`–`VAR-13` (`{ var_id, dimension, sweep_values, baseline_constants }`).

---

## 4. Index Strategy (M0-Aware)

| Collection | Indexes | Purpose |
|---|---|---|
| `sweeps` | `{ sweep_id: 1 }` (unique), `{ status: 1, created_at: -1 }` | Campaign lookup & progress |
| `e2e_runs` | `{ run_id: 1 }` (unique), `{ sweep_id: 1, timestamp: -1 }`, `{ path_slug: 1, timestamp: -1 }`, `{ "provenance.git_commit": 1, timestamp: -1 }` | Idempotency, sweep listing, provenance |
| `metric_observations` | `{ run_id: 1, metric_id: 1 }` (unique), `{ metric_id: 1, is_valid: 1, path_slug: 1, timestamp: -1 }`, `{ metric_id: 1, is_valid: 1, "variation.var_id": 1, "variation.value": 1 }`, `{ metric_id: 1, is_valid: 1, git_commit: 1 }` | Zero-duplication retries & all 9 analytical queries without `$lookup` |
| `analysis_reports` | `{ report_id: 1 }` (unique), `{ report_type: 1, generated_at: -1 }`, `{ sweep_id: 1, report_type: 1 }` | Idempotent report upsert & retrieval |
| Reference collections | Unique `{ metric_id: 1 }`, `{ path_slug: 1 }`, `{ var_id: 1 }` | Fast dictionary lookup |

---

## 5. Analytical Query Patterns (1–9)
1. **FPS vs. `MQ-02`/`MQ-04`:** Filter `metric_observations` (`metric_id in ["MQ-02","MQ-04"], is_valid: true, status: "ok"`), group by `config_dims.fps`.
2. **Resolution vs. `UX-01`/`MQ-04`:** Group by `config_dims.resolution`.
3. **Bitrate vs. `MQ-03`/`UX-04`:** Group by `config_dims.video_bitrate_kbps`.
4. **Concurrent Viewers vs. `UX-16` & Host Resources:** Filter `metric_observations` (`UX-16`) + `$lookup` `e2e_runs` on `run_id` for `compute_capacity`.
5. **SRS Tuning vs. `UX-01`/`UX-04`/`UX-05`:** Group by `{ hls_fragment: "$srs_tuning.hls_fragment", hls_window: "$srs_tuning.hls_window" }`.
6. **Cross-Protocol Comparison:** Filter equivalent `config_dims` (`fps: 30, resolution: "1280x720"`), group by `{ path_slug, metric_id, quality }`.
7. **Git Regression Detection:** Filter `git_commit in [base, head]`, group by `{ metric_id, git_commit }`.
8. **Repeated-Trial Stats & Percentile Semantics:**
   - **Atlas M0 (`MongoDB 8.0.40`):** Native `$percentile` / `$median` use `method: "approximate"` (t-digest) and are subject to M0's 100 MB in-memory stage limit (no `allowDiskUse`). Never label `$percentile` results as exact.
   - **Recommended Approach:** For exact `p50` (median) and `p95` across bounded filtered result sets (`status == "ok"`), fetch the filtered values into Python and compute exact percentiles (`percentile_method: "exact_python"`), always storing `sample_count` alongside `p50`/`p95`/`min`/`max`.
9. **Multi-Objective Pareto Optimization:**
   - Apply hard acceptance constraints (`UX-04 == 0`, `UX-08 >= 99`) on primary metrics.
   - **Host CPU (`DIAG-HST-01`):** Treated strictly as a supporting infrastructure diagnostic (not a primary metric), joined from `e2e_runs.compute_capacity.host_cpu_pct_avg` via `run_id`.
   - Exclude candidates with missing or incomparable `host_cpu_pct_avg` or primary metric values (never treating missing values as `0`), then compute the non-dominated Pareto frontier across optimization directions (`min UX-01`, `min MQ-04`, `min host_cpu_pct_avg`) without arbitrary weighted scores.

---

## 6. Atlas M0 Strategy & Partial Persistence Contract
- **M0 Discipline:** Compact documents, no 250ms–1s telemetry or raw logs in Atlas, early `$match` stages, no `allowDiskUse` or multi-document transactions.
- **Operational Capacity Alerts:** `50%` monitor growth, `70%` capacity warning, `85%` plan cluster upgrade, `90%` critical action. Never delete historical data; upgrade Atlas tier seamlessly when needed.
- **Partial Persistence & Reconciliation (No Multi-Doc Transactions):**
  - `e2e_runs` (`run_id`) and `metric_observations` (`(run_id, metric_id)`) are persisted via **independent idempotent upserts**; every expected metric ID (`23/run`) must have an observation document, including `not_measured`, `not_applicable`, and `invalid` outcomes.
  - `persistence_status.state` (`pending` | `partial` | `complete` | `failed`) tracks `expected_metric_count`, `persisted_metric_count`, `missing_metric_ids`, `attempts`, and `last_error` separately from run `status` / `execution_validity`.
  - `failed` represents only the latest unsuccessful persistence attempt—it is **retryable, not a terminal state**, and successful reconciliation transitions `state` to `complete`.
  - A persisted `e2e_runs` doc does not imply all 23 `metric_observations` succeeded; retries reconcile only `missing_metric_ids` without creating duplicates.
  - Local `runs/<run-id>/metrics.json` remains the durable recovery source until `persistence_status.state == "complete"`, and persistence failures never fail an otherwise successful E2E run.
- **Workflow & Migration:** `run_experiment.ps1` → `result_builder.py` → local `metrics.json` → `reporting/mongo_sink.py` → `e2e_runs` + `metric_observations` → analytics service → `analysis_reports`. (`reporting/aggregate.py`, `reporting/compare.py`, and `orchestrator/matrix_sweep.py` will migrate to query MongoDB and write `analysis_reports`.)

## Additive Run Provenance & Stage Evidence Summary

- `e2e_runs.provenance.is_derived_media` is automatically set to `true` (with `derived_fixture_id`) whenever Stage 2 derived marker media (`stage_summaries.json` / `viewer_marker.json`) is executed.
- `e2e_runs` stores compact `stage_summaries` and `evidence_summary` alongside expanded `evidence_refs` for all stage artifacts (`raw/player/*.json`, `stage_summaries.json`, HLS segments).
- `orchestrator/cleanup.py` verifies `persistence_status.state == "complete"`, `obs_count == 23`, `evidence_summary`, and `stage_summaries` (when `stage_summaries.json` exists) in MongoDB Atlas before removing local temporary run artifacts.
- Historical rejected baseline `20261212T100638Z_comprehensive_rtmp_hls` remains unmodified in `e2e_metrics`.

---

## Additive Extension: Master Tracker, Benchmark Sets & Insights (`v1.1.0`)

### New Collections (8–10)
8. **`master_trackers`**: One document per benchmarking initiative (`master_tracker_id` unique), tracking `scope`, `baseline_set_id`, and `latest_set_id` without embedding sets or runs.
9. **`benchmark_sets`**: One immutable generation per configuration (`benchmark_set_id` unique, `{master_tracker_id, set_number}` unique), freezing `configuration_snapshot` (SHA-256 hashes), `applicability_matrix`, `coverage`, `analysis`, `lifecycle` (`draft` → `validated` → `running` → `execution_complete` → `analysis_running` → `completed` | `partial` | `failed` | `archived`), `parent_set_id`, and `baseline_set_id`.
10. **`insights`**: One document per `(benchmark_set_id, category_id, scope_key, analysis_version)` covering all `16` categories (`INS-01`–`INS-16`), storing `evaluation_status`, `findings[]`, `evidence` provenance IDs, `analysis`, and `lifecycle` (`active` | `superseded` | `archived`).

### Extended Reference Fields on Existing Collections
- `sweeps`: `master_tracker_id`, `benchmark_set_id`
- `e2e_runs`: `master_tracker_id`, `benchmark_set_id`
- `metric_observations`: `master_tracker_id`, `benchmark_set_id`
- `analysis_reports`: `master_tracker_id`, `benchmark_set_ids`, `source_insight_ids`, `comparison_scope`, `reference_set_id`, `target_set_id`

### New Indexes (M0-Conscious Minimal Set)
- `master_trackers`: `uniq_master_tracker_id`
- `benchmark_sets`: `uniq_benchmark_set_id`, `uniq_tracker_set_num` (`master_tracker_id, set_number`), `idx_tracker_status`, `idx_tracker_created`
- `sweeps`: `idx_set_path` (`benchmark_set_id, path_slug`)
- `e2e_runs`: `idx_set_path` (`benchmark_set_id, path_slug`), `idx_set_trial` (`{"benchmark_set_id": 1, "trial_id": 1}`) for logical-trial retry and resume lookups.
- `metric_observations`: `idx_set_path_metric` (`benchmark_set_id, path_slug, metric_id`)
- `insights`: `uniq_insight_scope_ver` (`benchmark_set_id, category_id, scope_key, analysis.analysis_version`), `idx_set_cat_scope` (`benchmark_set_id, category_id, scope.scope_type, scope.pipeline_path`), `idx_tracker_cat` (`master_tracker_id, category_id`)
- `analysis_reports`: `idx_tracker_type_gen` (`master_tracker_id, report_type, generated_at`)
- **Historical Compatibility & Live Atlas State (`e2e_metrics`):** Additive 10-collection schema preserves full compatibility with historical records (no automatic historical backfill). All 10 collections and indexes are migrated; `MT-001` (`active`) and `MT-001-SET-001` (`validated`, `expected_runs: 359`) are initialized with `0` test runs/observations.
