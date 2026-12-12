# How to Run the E2E Viewer Experience Test Suite

> [!NOTE]
> **Status:** Central Execution Guide (Phase 0 Baseline).  
> Verified existing commands are shown below; framework execution commands are marked **`Pending implementation — to be populated in Phase N`**.

---

## 1. Purpose and Supported Pipeline Paths
Evaluates viewer-perceived UX and delivered Media Quality across Paths **A–E** (`RTMP/RTMPS/SRT → SRS → HLS`, `RTSP/RTSPS → MediaMTX → SRS → HLS`, `WHIP → MediaMTX → FFmpeg → SRS → HLS`, `WHIP → MediaMTX → WHEP`, and `WHIP Dual Delivery`).

## 2. Prerequisites and Required Tools
- **Verified Existing:** Python `3.15.0` (`pyyaml==6.0.4`, `playwright==1.65.3` in `benchmark/e2e/.venv`), FFmpeg `9.1`, Docker `29.9.1`, Node.js `v24.21.0`, Chrome (`C:\Program Files\Google\Chrome\Application\chrome.exe`).

## 3. Environment and Configuration Setup
- Infrastructure uses `D:\oplbackend\compose.yaml`, `infra/srs/config/srs.conf`, and `infra/mediamtx/config/mediamtx.yml`.
- Framework configuration profiles & schemas: *Pending implementation — to be populated in Phase 1.*

## 4. Infrastructure Startup and Readiness Checks
- **When `infrastructure.deployment_mode: local`:** Start SRS and MediaMTX via Docker Compose:
  ```powershell
  docker compose up -d srs mediamtx
  ```
- **When `infrastructure.deployment_mode: remote | cloud`:** Skip local Docker Compose; verify readiness against the configured `infrastructure` health/API URLs.
- SRS HTTP API readiness: `http://localhost:1985/api/v1/streams/` (or configured remote `api_url`).
- Automated readiness checks (`compose_manager.sh`): *Pending implementation — to be populated in Phase 1.*

## 5. Media Fixture Selection and Validation
- Validate canonical fixtures (`Media-01`, `Media-02`) before runs:
  ```powershell
  .\benchmark\media\scripts\validate-media.ps1
  ```
- **Pre-Generated E2E Variation Fixtures (`benchmark/media/fixtures/variations/`):** Ready-to-use 30s (and `5m` soak) variants for `VAR-01`–`VAR-06`, `VAR-09` (`30s`, `5m`), `VAR-11`, and `VAR-13` (generated via `benchmark/media/scripts/generate-variations.py`, git-ignored).
- **Derived Sync Marker Fixture (`UX-11` A/V Sync):** Canonical `Media-01`/`Media-02` must never be modified. For frequent `UX-11` / `VAL-02` runs, generate and reuse the separate git-ignored derived fixture `benchmark/e2e/media/derived/Media-01_sync_marker.mkv` (1 Hz 1 kHz audio beep + `Media-01` video):
  ```powershell
  D:\oplbackend\benchmark\e2e\.venv\Scripts\python.exe -c "from pathlib import Path; import sys; sys.path.insert(0, 'benchmark/e2e/media'); from marker_generator import generate_sync_marker_fixture; generate_sync_marker_fixture(Path('benchmark/media/fixtures/canonical/Media-01/source.mkv'), Path('benchmark/e2e/media/derived/Media-01_sync_marker.mkv'), 30)"
  ```
- **Live G2G Marker Overlay (`UX-03`):** `marker_generator.py` (`publish_marker_rtmp()`) overlays a live 48-bit wall-clock binary pixel strip + 1 Hz visual flash onto the derived fixture at publish time.

## 6. Experiment / Scenario Configuration
- Declarative YAML experiment manifests (`configs/experiments/*.yaml`): *Pending implementation — to be populated in Phase 1.*

## 7. Configuration Resolution and Validation
- `python resolver/validate_config.py <experiment.yaml>`: *Pending implementation — to be populated in Phase 1.*

## 8. Required User Approval Before Execution
Every run enforces: `Resolve → Validate → Present Resolved Configuration → User Approval → Execute`. Execution must not start until the user approves the resolved configuration.

## 9. Exact Execution Commands
- **Comprehensive 23-metric run (`comprehensive_rtmp_hls.yaml`):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File D:\oplbackend\benchmark\e2e\orchestrator\run_experiment.ps1 -ExperimentPath D:\oplbackend\benchmark\e2e\configs\experiments\comprehensive_rtmp_hls.yaml
  ```
- **Cleanup after verified MongoDB persistence:**
  ```powershell
  D:\oplbackend\benchmark\e2e\.venv\Scripts\python.exe D:\oplbackend\benchmark\e2e\orchestrator\cleanup.py --run-dir D:\oplbackend\benchmark\e2e\runs\<run-id>
  ```

## 10. Browser / Player Startup and Connection
- **When `player.deployment_mode: local`:** Start the existing Base Player dev server:
  ```powershell
  cd D:\oplbackend\benchmark\player
  npm run dev
  ```
- **When `player.deployment_mode: remote | cloud`:** Do not start local Vite; `browser_driver.py` navigates directly to the configured `player.url`.
- Automated Playwright launch (`player/browser_driver.py` + `player/collector.js`): *Pending implementation — to be populated in Phase 1.*

## 11. Metrics and Diagnostic Collection
- `player_collector.py`, `media_collector.py`, `pipeline_collector.sh`: *Pending implementation — to be populated in Phases 1 & 5.*

## 12. Result and Evidence Locations
- **Authoritative Permanent Store:** MongoDB Atlas (`e2e_metrics` → `e2e_runs` + 23 `metric_observations` per run, including compact `stage_summaries` and `evidence_summary`).
- **Temporary Local Operational Artifacts:** `benchmark/e2e/runs/<run-id>/` (`config.resolved.yaml`, `environment.json`, `events.ndjson`, `stage_summaries.json`, `raw/`, `metrics.json`, `persistence_status.json`). Permanent per-run `summary.md` reports are not maintained; temporary artifacts are cleaned via `orchestrator/cleanup.py` only after MongoDB persistence (`23/23` observations + `evidence_summary` + `stage_summaries`) is verified complete.
- **Historical Runs:** `20261212T093338Z_phase1_rtmp_hls` (Phase 1 baseline) and `20261212T100638Z_comprehensive_rtmp_hls` (historical rejected baseline prior to 6-stage isolation) are preserved unmodified in MongoDB Atlas.

## 13. Report Generation and Interpretation
- `reporting/result_builder.py` (Phase 1), `reporting/aggregate.py` & `reporting/compare.py` (Phase 7): *Pending implementation.*

## 14. Infrastructure Shutdown and Cleanup
- **When `player.deployment_mode: local`:** Stop the local Base Player (`Ctrl+C`) only if started by the current execution.
- **When `infrastructure.deployment_mode: local`:** Stop only Docker Compose services started and owned by the current execution (using a dedicated Compose project name or explicit service ownership so pre-existing/unrelated containers are never stopped).
- **When `remote | cloud`:** Release remote/cloud sessions only through their configured lifecycle mechanisms; never run local cleanup commands against remote/cloud resources.
- Automated cleanup (`orchestrator/cleanup.sh`): *Pending implementation — to be populated in Phase 1.*

## 15. Troubleshooting
- **Browser launch issues:** Verify `benchmark/e2e/.venv\Scripts\python.exe` and Chrome availability (`ENVIRONMENT.md`).
- **MediaMTX API disabled (`api: false`):** Use container logs and SRS downstream API (`:1985`).

## 16. Common Failure Scenarios
- **Ingest never live:** Classified as infrastructure/ingest failure, not player startup failure (`UX-02`).
- **Opus on WHIP → HLS without transcoding:** Rejected at Resolve/Validate gate.

## 17. Resuming an Interrupted Execution
1. Inspect `benchmark/e2e/runs/<run-id>/events.ndjson` to identify the last completed stage.
2. Run cleanup to ensure zero orphan FFmpeg/Chrome/WHEP sessions (`VAL-09`).
3. Re-run from the `Resolve → Validate → Approve` gate; do not reuse partial raw directories.

## 16. Master Tracker, Benchmark Sets & Insights Workflow
- **Link sweeps to a Benchmark Set:** Pass `--master-tracker-id MT-001 --benchmark-set-id MT-001-SET-001` to `orchestrator/matrix_sweep.py` (or `comprehensive_runner.py`).
- **Evaluate 16-Category Insights:** Call `analytics/insights_engine.py` (`evaluate_insights_for_set(db, tracker_id, set_id)`).
- **Compare Generations:** Call `analytics/cross_analytics.py` (`compare_benchmark_sets(db, tracker_id, ref_set_id, tgt_set_id)`).
- **Archive / Deletion Preview:** Use `reporting/archival.py` (`archive_benchmark_set`, `preview_deletion`, `approve_and_purge_set`); automatic deletion is never performed.
