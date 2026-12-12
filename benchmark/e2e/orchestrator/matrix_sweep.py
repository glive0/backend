"""MongoDB-only OFAT Sweep Orchestrator across all 9 pipeline paths and VAR-01..VAR-13.

All run metadata, 23 metric_observations per trial, sweeps, and analysis_reports
are persisted exclusively to MongoDB Atlas (no permanent local runs/ or outputs/).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent
DEFAULT_MEDIA = REPO_ROOT / "benchmark" / "media" / "fixtures" / "canonical" / "Media-01" / "source.mkv"

sys.path.insert(0, str(E2E_ROOT / "analytics"))
sys.path.insert(0, str(E2E_ROOT / "orchestrator"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))
sys.path.insert(0, str(E2E_ROOT / "resolver"))

from comprehensive_runner import run_comprehensive_pipeline  # noqa: E402
from benchmark_set import refresh_set_coverage_and_status  # noqa: E402
from cross_analytics import generate_set_report  # noqa: E402
from insights_engine import evaluate_insights_for_path  # noqa: E402
from master_tracker import resolve_executable_tracker_and_set  # noqa: E402
from mongo_client import create_mongo_client, get_e2e_database  # noqa: E402
from mongo_sink import save_analysis_report, upsert_sweep  # noqa: E402
from path_registry import (  # noqa: E402
    PATH_SPECS,
    get_applicable_values,
    load_variations_registry,
    resolve_variation_trial,
)


def build_sweep_plan(
    path_slugs: list[str],
    var_ids: list[str],
    default_media: Path = DEFAULT_MEDIA,
) -> list[dict[str, Any]]:
    """Build deterministic OFAT trial list from declarative paths & variations.yaml."""
    reg = load_variations_registry()
    plan: list[dict[str, Any]] = []
    for pslug in path_slugs:
        for vid in var_ids:
            vals = get_applicable_values(vid, pslug, registry=reg)
            if not vals:
                continue
            trials = [resolve_variation_trial(vid, v, default_media, registry=reg) for v in vals]
            plan.append({
                "path_slug": pslug,
                "var_id": vid,
                "dimension": reg[vid]["dimension"],
                "planned_values": vals,
                "trials": trials,
            })
    return plan


def execute_sweep(
    path_slug: str,
    var_id: str,
    duration: int = 12,
    default_media: Path = DEFAULT_MEDIA,
    dry_run: bool = False,
    master_tracker_id: str | None = None,
    benchmark_set_id: str | None = None,
    max_retries: int = 1,
) -> dict[str, Any]:
    plan_items = build_sweep_plan([path_slug], [var_id], default_media=default_media)
    if not plan_items:
        return {"path_slug": path_slug, "var_id": var_id, "status": "not_applicable", "trials": 0}

    item = plan_items[0]
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    sweep_id = f"{ts}_{path_slug}_{var_id.lower()}"
    now_utc = dt.datetime.now(dt.timezone.utc)

    sweep_doc: dict[str, Any] = {
        "sweep_id": sweep_id,
        "master_tracker_id": master_tracker_id,
        "benchmark_set_id": benchmark_set_id,
        "name": f"{path_slug} {var_id} ({item['dimension']})",
        "status": "planned" if dry_run else "running",
        "path_slug": path_slug,
        "variation": {"var_id": var_id, "dimension": item["dimension"]},
        "planned_values": item["planned_values"],
        "planned_repetitions": 1,
        "expected_runs": len(item["trials"]),
        "completed_runs": 0,
        "failed_runs": 0,
        "started_at": now_utc,
        "completed_at": None,
        "created_at": now_utc,
        "schema_version": "1.0.0",
    }

    if dry_run:
        return {
            "sweep_id": sweep_id,
            "path_slug": path_slug,
            "var_id": var_id,
            "planned_values": item["planned_values"],
            "expected_runs": len(item["trials"]),
            "dry_run": True,
        }

    client = create_mongo_client()
    db = get_e2e_database(client)
    master_tracker_id, benchmark_set_id = resolve_executable_tracker_and_set(
        db, master_tracker_id, benchmark_set_id, verify_snapshot=True, e2e_root=E2E_ROOT
    )
    sweep_doc["master_tracker_id"] = master_tracker_id
    sweep_doc["benchmark_set_id"] = benchmark_set_id
    source_run_ids: list[str] = []
    max_attempts = 1 + max(0, max_retries)
    try:
        upsert_sweep(db, sweep_doc)
        for trial in item["trials"]:
            val_slug = str(trial["value"]).replace("+", "_").replace(" ", "")
            trial_id = f"{benchmark_set_id}|{path_slug}|{var_id}|{trial['value']}|rep1"
            existing_done = db["e2e_runs"].find_one(
                {"benchmark_set_id": benchmark_set_id, "trial_id": trial_id, "status": "completed"},
                {"_id": 0, "run_id": 1},
            )
            if existing_done:
                sweep_doc["completed_runs"] += 1
                source_run_ids.append(existing_done["run_id"])
                continue

            ov = trial["overrides"]
            prev_run_id: str | None = None
            trial_succeeded = False
            for attempt in range(1, max_attempts + 1):
                run_id = f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}_{path_slug}_{var_id.lower()}_{val_slug}_try{attempt}"
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        run_dir = Path(tmp) / run_id
                        run_dir.mkdir(parents=True, exist_ok=True)
                        p_status = run_comprehensive_pipeline(
                            run_dir=run_dir,
                            media_path=trial["media_path"],
                            path_slug=path_slug,
                            duration=duration,
                            stage1_duration=int(ov["duration"]) if "duration" in ov else None,
                            concurrent_viewers=int(ov.get("concurrent_viewers", 2)),
                            playable_impairment_kbps=int(ov.get("playable_impairment_kbps", 1500)),
                            uplink_cap_kbps=int(ov["uplink_cap_kbps"]) if "uplink_cap_kbps" in ov else None,
                            sweep_id=sweep_id,
                            master_tracker_id=master_tracker_id,
                            benchmark_set_id=benchmark_set_id,
                            trial_id=trial_id,
                            attempt_number=attempt,
                            retry_of_run_id=prev_run_id,
                            var_id=var_id,
                            var_value=trial["value"],
                        )
                    if p_status.get("state") == "complete":
                        sweep_doc["completed_runs"] += 1
                        source_run_ids.append(run_id)
                        trial_succeeded = True
                        break
                    prev_run_id = run_id
                except Exception:
                    db["e2e_runs"].replace_one(
                        {"run_id": run_id},
                        {
                            "run_id": run_id,
                            "trial_id": trial_id,
                            "attempt_number": attempt,
                            "retry_of_run_id": prev_run_id,
                            "sweep_id": sweep_id,
                            "master_tracker_id": master_tracker_id,
                            "benchmark_set_id": benchmark_set_id,
                            "path_slug": path_slug,
                            "variation": {"var_id": var_id, "value": trial["value"]},
                            "status": "failed",
                            "timestamp": dt.datetime.now(dt.timezone.utc),
                        },
                        upsert=True,
                    )
                    prev_run_id = run_id
            if not trial_succeeded:
                sweep_doc["failed_runs"] += 1
            upsert_sweep(db, sweep_doc)

        sweep_doc["completed_at"] = dt.datetime.now(dt.timezone.utc)
        if sweep_doc["failed_runs"] == 0:
            sweep_doc["status"] = "completed"
        elif sweep_doc["completed_runs"] > 0:
            sweep_doc["status"] = "partial"
        else:
            sweep_doc["status"] = "failed"
        upsert_sweep(db, sweep_doc)

        save_analysis_report(
            db,
            {
                "report_id": f"rpt_{sweep_id}",
                "report_type": "ofat_sweep_summary",
                "master_tracker_id": master_tracker_id,
                "benchmark_set_ids": [benchmark_set_id] if benchmark_set_id else [],
                "sweep_id": sweep_id,
                "source_run_ids": source_run_ids,
                "path_slug": path_slug,
                "variation": sweep_doc["variation"],
                "config_snapshot": {"planned_values": item["planned_values"], "duration_sec": duration},
                "generated_at": dt.datetime.now(dt.timezone.utc),
                "schema_version": "1.0.0",
            },
        )
        if benchmark_set_id:
            refresh_set_coverage_and_status(db, benchmark_set_id)
        return sweep_doc
    finally:
        client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="MongoDB-only OFAT sweep orchestrator across all paths & variations.")
    parser.add_argument("--path", default="rtmp_hls", help="Path slug or 'all'")
    parser.add_argument("--var", default="VAR-01", help="Variation ID (e.g. VAR-01) or 'all'")
    parser.add_argument("--duration", type=int, default=12)
    parser.add_argument("--master-tracker-id", default=None)
    parser.add_argument("--benchmark-set-id", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    reg = load_variations_registry()
    paths = list(PATH_SPECS.keys()) if args.path == "all" else [args.path]
    var_ids = list(reg.keys()) if args.var == "all" else [args.var]

    results = [
        execute_sweep(
            p,
            v,
            duration=args.duration,
            dry_run=args.dry_run,
            master_tracker_id=args.master_tracker_id,
            benchmark_set_id=args.benchmark_set_id,
        )
        for p in paths
        for v in var_ids
    ]
    if not args.dry_run and results:
        client = create_mongo_client()
        try:
            db = get_e2e_database(client)
            mt_id, bs_id = resolve_executable_tracker_and_set(db, args.master_tracker_id, args.benchmark_set_id)
            for pslug in paths:
                evaluate_insights_for_path(db, mt_id, bs_id, pslug)
                generate_set_report(db, mt_id, bs_id, report_type="path_insight_summary", pipeline_path=pslug)
            done_paths = {r.get("path_slug") for r in db["e2e_runs"].find({"benchmark_set_id": bs_id, "status": "completed"}, {"_id": 0, "path_slug": 1}) if r.get("path_slug")}
            if len(done_paths) >= 2:
                generate_set_report(db, mt_id, bs_id, report_type="cross_path_comparison")
            generate_set_report(db, mt_id, bs_id, report_type="benchmark_set_summary")
            refresh_set_coverage_and_status(db, bs_id)
        finally:
            client.close()
    print(json.dumps(results, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
