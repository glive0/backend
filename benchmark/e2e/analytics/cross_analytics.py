"""Cross-Path, Cross-Set Comparison & 7-Type Analysis Reports Engine."""
from __future__ import annotations

import datetime as dt
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from pymongo.database import Database

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "reporting"))
from mongo_sink import save_analysis_report  # noqa: E402

REPORT_TYPES = (
    "path_insight_summary",
    "benchmark_set_summary",
    "cross_path_comparison",
    "cross_set_comparison",
    "regression_report",
    "optimization_report",
    "data_quality_report",
)

LOWER_IS_BETTER = {"UX-01", "UX-03", "UX-04", "UX-05", "UX-06", "UX-07", "UX-09", "UX-13", "MQ-04", "MQ-09", "MQ-13"}
HIGHER_IS_BETTER = {"UX-02", "UX-08", "UX-10", "MQ-02", "MQ-07"}


def check_run_comparability(ref_run: dict[str, Any], tgt_run: dict[str, Any]) -> tuple[bool, list[str]]:
    """Validate whether two runs share equivalent test conditions for cross-set comparison."""
    diffs: list[str] = []
    if ref_run.get("path_slug") != tgt_run.get("path_slug"):
        diffs.append(f"path_slug differs: {ref_run.get('path_slug')} vs {tgt_run.get('path_slug')}")
    if ref_run.get("variation") != tgt_run.get("variation"):
        diffs.append(f"variation differs: {ref_run.get('variation')} vs {tgt_run.get('variation')}")
    rc, tc = ref_run.get("config", {}), tgt_run.get("config", {})
    for field in ("resolution", "fps", "video_codec", "audio_codec", "viewers"):
        if rc.get(field) != tc.get(field):
            diffs.append(f"config.{field} differs: {rc.get(field)} vs {tc.get(field)}")
    if ref_run.get("deployment_topology") != tgt_run.get("deployment_topology"):
        diffs.append("deployment_topology differs")
    return len(diffs) == 0, diffs


def classify_metric_delta(
    metric_id: str,
    ref_vals: list[float],
    tgt_vals: list[float],
    rel_tolerance: float = 0.05,
) -> dict[str, Any]:
    """Classify delta using tolerance & uncertainty rather than raw difference alone."""
    if not ref_vals or not tgt_vals:
        return {"classification": "insufficient_data", "delta": None, "pct_delta": None}
    rm = statistics.mean(ref_vals)
    tm = statistics.mean(tgt_vals)
    diff = round(tm - rm, 4)
    pct = round((diff / abs(rm)) * 100.0, 2) if rm != 0 else 0.0
    tol = max(abs(rm) * rel_tolerance, 1e-6)

    if abs(diff) <= tol:
        cls = "unchanged"
    elif metric_id in LOWER_IS_BETTER:
        cls = "improved" if diff < 0 else "regressed"
    elif metric_id in HIGHER_IS_BETTER:
        cls = "improved" if diff > 0 else "regressed"
    else:
        cls = "inconclusive"

    return {
        "classification": cls,
        "baseline_mean": round(rm, 4),
        "target_mean": round(tm, 4),
        "delta": diff,
        "pct_delta": pct,
        "n_ref": len(ref_vals),
        "n_tgt": len(tgt_vals),
    }


def compare_benchmark_sets(
    db: Database,
    master_tracker_id: str,
    reference_set_id: str,
    target_set_id: str,
    report_type: str = "cross_set_comparison",
) -> dict[str, Any]:
    """Generate and persist a comparability-validated cross-set or regression report."""
    if report_type not in REPORT_TYPES:
        raise ValueError(f"Unsupported report_type: {report_type}")

    ref_set = db["benchmark_sets"].find_one({"benchmark_set_id": reference_set_id}, {"_id": 0})
    tgt_set = db["benchmark_sets"].find_one({"benchmark_set_id": target_set_id}, {"_id": 0})
    if not ref_set or not tgt_set:
        raise ValueError("Both reference_set_id and target_set_id must exist.")

    ref_runs = list(db["e2e_runs"].find({"benchmark_set_id": reference_set_id}, {"_id": 0}))
    tgt_runs = list(db["e2e_runs"].find({"benchmark_set_id": target_set_id}, {"_id": 0}))
    ref_insights = list(db["insights"].find({"benchmark_set_id": reference_set_id, "lifecycle.status": "active"}, {"_id": 0}))
    tgt_insights = list(db["insights"].find({"benchmark_set_id": target_set_id, "lifecycle.status": "active"}, {"_id": 0}))

    if not ref_runs or not tgt_runs:
        overall_cls = "insufficient_data"
        comparisons: dict[str, Any] = {}
        incomparable_reasons = ["One or both sets have zero runs"]
    else:
        # Pair runs by (path_slug, variation)
        ref_by_key = {(r.get("path_slug"), str(r.get("variation"))): r for r in ref_runs}
        tgt_by_key = {(r.get("path_slug"), str(r.get("variation"))): r for r in tgt_runs}
        common_keys = sorted(set(ref_by_key) & set(tgt_by_key))
        comparable_pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
        incomparable_reasons = []
        for k in common_keys:
            ok, diffs = check_run_comparability(ref_by_key[k], tgt_by_key[k])
            if ok:
                comparable_pairs.append((ref_by_key[k], tgt_by_key[k]))
            else:
                incomparable_reasons.extend(diffs)

        if not comparable_pairs:
            overall_cls = "not_comparable"
            comparisons = {}
            if not incomparable_reasons:
                incomparable_reasons = ["No matching (path_slug, variation) pairs between sets"]
        else:
            ref_ids = [p[0]["run_id"] for p in comparable_pairs]
            tgt_ids = [p[1]["run_id"] for p in comparable_pairs]
            ref_obs = list(db["metric_observations"].find({"run_id": {"$in": ref_ids}, "status": "ok"}, {"_id": 0}))
            tgt_obs = list(db["metric_observations"].find({"run_id": {"$in": tgt_ids}, "status": "ok"}, {"_id": 0}))

            rmap: dict[str, list[float]] = defaultdict(list)
            tmap: dict[str, list[float]] = defaultdict(list)
            for o in ref_obs:
                if isinstance(o.get("numeric_value"), (int, float)):
                    rmap[o["metric_id"]].append(float(o["numeric_value"]))
            for o in tgt_obs:
                if isinstance(o.get("numeric_value"), (int, float)):
                    tmap[o["metric_id"]].append(float(o["numeric_value"]))

            comparisons = {
                mid: classify_metric_delta(mid, rmap[mid], tmap[mid])
                for mid in sorted(set(rmap) & set(tmap))
            }
            classes = {v["classification"] for v in comparisons.values()}
            if "regressed" in classes:
                overall_cls = "regressed"
            elif "improved" in classes:
                overall_cls = "improved"
            elif classes == {"unchanged"}:
                overall_cls = "unchanged"
            else:
                overall_cls = "inconclusive"

    now = dt.datetime.now(dt.timezone.utc)
    report_doc: dict[str, Any] = {
        "report_id": f"rpt_{report_type}_{reference_set_id}_vs_{target_set_id}",
        "report_type": report_type,
        "master_tracker_id": master_tracker_id,
        "benchmark_set_ids": [reference_set_id, target_set_id],
        "reference_set_id": reference_set_id,
        "target_set_id": target_set_id,
        "comparison_scope": {"type": "cross_set", "incomparable_reasons": incomparable_reasons},
        "overall_classification": overall_cls,
        "metric_comparisons": comparisons,
        "source_run_ids": sorted({r["run_id"] for r in ref_runs + tgt_runs}),
        "source_insight_ids": sorted({i["insight_id"] for i in ref_insights + tgt_insights}),
        "config_snapshot": {
            "reference": ref_set.get("configuration_snapshot"),
            "target": tgt_set.get("configuration_snapshot"),
        },
        "filters": {},
        "analysis_parameters": {"rel_tolerance": 0.05},
        "query_version": "1.0.0",
        "analysis_version": "1.0.0",
        "generated_at": now,
        "schema_version": "1.0.0",
    }
    save_analysis_report(db, report_doc)
    return report_doc


def generate_set_report(
    db: Database,
    master_tracker_id: str,
    benchmark_set_id: str,
    report_type: str = "benchmark_set_summary",
    pipeline_path: str | None = None,
) -> dict[str, Any]:
    """Generate and persist path_insight_summary, benchmark_set_summary, cross_path_comparison, optimization_report, or data_quality_report."""
    if report_type not in REPORT_TYPES:
        raise ValueError(f"Unsupported report_type: {report_type}")
    sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")

    run_filter: dict[str, Any] = {"benchmark_set_id": benchmark_set_id}
    ins_filter: dict[str, Any] = {"benchmark_set_id": benchmark_set_id, "lifecycle.status": "active"}
    if pipeline_path:
        run_filter["path_slug"] = pipeline_path
        ins_filter["scope.pipeline_path"] = pipeline_path

    runs = list(db["e2e_runs"].find(run_filter, {"_id": 0}))
    insights = list(db["insights"].find(ins_filter, {"_id": 0}))
    now = dt.datetime.now(dt.timezone.utc)

    suffix = f"_{pipeline_path}" if pipeline_path else ""
    report_doc: dict[str, Any] = {
        "report_id": f"rpt_{report_type}_{benchmark_set_id}{suffix}",
        "report_type": report_type,
        "master_tracker_id": master_tracker_id,
        "benchmark_set_ids": [benchmark_set_id],
        "reference_set_id": sdoc.get("baseline_set_id"),
        "target_set_id": benchmark_set_id,
        "comparison_scope": {"type": "path" if pipeline_path else "benchmark_set", "pipeline_path": pipeline_path},
        "source_run_ids": sorted(r["run_id"] for r in runs),
        "source_insight_ids": sorted(i["insight_id"] for i in insights),
        "insight_summary": [
            {"insight_id": i["insight_id"], "category_id": i["category_id"], "evaluation_status": i["evaluation_status"]}
            for i in insights
        ],
        "config_snapshot": sdoc.get("configuration_snapshot"),
        "filters": {"pipeline_path": pipeline_path} if pipeline_path else {},
        "analysis_parameters": {},
        "query_version": "1.0.0",
        "analysis_version": "1.0.0",
        "generated_at": now,
        "schema_version": "1.0.0",
    }
    save_analysis_report(db, report_doc)
    return report_doc
