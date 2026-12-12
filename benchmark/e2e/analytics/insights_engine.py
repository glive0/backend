"""16-Category Insights Engine Registry & Orchestrator (INS-01 to INS-16)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from pymongo.database import Database

ANALYTICS_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ANALYTICS_ROOT))
sys.path.insert(0, str(ANALYTICS_ROOT / "layers"))

from insight_base import InsightCategorySpec, compute_comparison_group_id, make_insight_doc, persist_insight_idempotently  # noqa: E402
from layer1_descriptive import (  # noqa: E402
    eval_ins_01_performance_summary,
    eval_ins_02_reliability,
    eval_ins_03_latency,
    eval_ins_04_media_quality,
)
from layer2_comparative import (  # noqa: E402
    eval_ins_05_variation_impact,
    eval_ins_06_configuration_comparison,
    eval_ins_13_cross_path,
    eval_ins_14_regression,
)
from layer3_behaviour import (  # noqa: E402
    eval_ins_07_correlation,
    eval_ins_08_scalability,
    eval_ins_09_network_behaviour,
    eval_ins_10_resource_utilization,
)
from layer4_validation import (  # noqa: E402
    eval_ins_11_consistency,
    eval_ins_12_threshold_acceptance,
    eval_ins_15_data_quality,
)
from layer5_optimization import eval_ins_16_optimization  # noqa: E402

INSIGHT_REGISTRY: dict[str, InsightCategorySpec] = {
    "INS-01": InsightCategorySpec("INS-01", "Performance Summary", "Layer 1", ("UX-01", "MQ-02"), 1, "descriptive_stats", "1.0.0", eval_ins_01_performance_summary),
    "INS-02": InsightCategorySpec("INS-02", "Reliability Analysis", "Layer 1", ("UX-02", "UX-08", "UX-10", "MQ-07", "MQ-09"), 1, "reliability_summary", "1.0.0", eval_ins_02_reliability),
    "INS-03": InsightCategorySpec("INS-03", "Latency Analysis", "Layer 1", ("UX-01", "UX-03", "UX-09", "UX-13"), 1, "latency_distribution", "1.0.0", eval_ins_03_latency),
    "INS-04": InsightCategorySpec("INS-04", "Media Quality Analysis", "Layer 1", ("UX-11", "MQ-01", "MQ-02", "MQ-03", "MQ-04", "MQ-08"), 1, "media_quality_summary", "1.0.0", eval_ins_04_media_quality),
    "INS-05": InsightCategorySpec("INS-05", "Variation Impact Analysis", "Layer 2", ("UX-01", "MQ-02"), 2, "ofat_variation_delta", "1.0.0", eval_ins_05_variation_impact),
    "INS-06": InsightCategorySpec("INS-06", "Configuration Comparison", "Layer 2", ("UX-01", "MQ-02"), 2, "criterion_ranking", "1.0.0", eval_ins_06_configuration_comparison),
    "INS-07": InsightCategorySpec("INS-07", "Correlation Analysis", "Layer 3", ("MQ-02", "MQ-04", "UX-01"), 3, "pearson_correlation", "1.0.0", eval_ins_07_correlation),
    "INS-08": InsightCategorySpec("INS-08", "Scalability Analysis", "Layer 3", ("UX-16", "MQ-02"), 2, "scalability_analysis", "1.0.0", eval_ins_08_scalability),
    "INS-09": InsightCategorySpec("INS-09", "Network Behaviour Analysis", "Layer 3", ("UX-12", "UX-04", "MQ-02"), 1, "network_impairment_analysis", "1.0.0", eval_ins_09_network_behaviour),
    "INS-10": InsightCategorySpec("INS-10", "Resource Utilization Analysis", "Layer 3", ("UX-16",), 3, "resource_utilization", "1.0.0", eval_ins_10_resource_utilization),
    "INS-11": InsightCategorySpec("INS-11", "Consistency Analysis", "Layer 4", ("UX-01", "MQ-02"), 2, "variability_cv_iqr", "1.0.0", eval_ins_11_consistency),
    "INS-12": InsightCategorySpec("INS-12", "Threshold & Acceptance Analysis", "Layer 4", ("UX-02",), 1, "threshold_acceptance", "1.0.0", eval_ins_12_threshold_acceptance),
    "INS-13": InsightCategorySpec("INS-13", "Cross-Path Comparison", "Layer 2", ("UX-01", "UX-03", "MQ-02"), 2, "cross_path_comparison", "1.0.0", eval_ins_13_cross_path),
    "INS-14": InsightCategorySpec("INS-14", "Regression Analysis", "Layer 2", ("UX-01", "MQ-02"), 2, "cross_set_regression", "1.0.0", eval_ins_14_regression),
    "INS-15": InsightCategorySpec("INS-15", "Data Quality & Measurement Analysis", "Layer 4", ("UX-01",), 1, "data_quality_audit", "1.0.0", eval_ins_15_data_quality),
    "INS-16": InsightCategorySpec("INS-16", "Multi-Objective Optimization", "Layer 5", ("UX-01", "UX-03", "MQ-02"), 2, "pareto_optimization", "1.0.0", eval_ins_16_optimization),
}


def evaluate_category(
    db: Database,
    master_tracker_id: str,
    benchmark_set_id: str,
    category_id: str,
    scope: dict[str, Any],
    approved_thresholds: dict[str, Any] | None = None,
    baseline_set_id: str | None = None,
) -> dict[str, Any]:
    """Evaluate one INS-* category for a given scope and persist idempotently."""
    spec = INSIGHT_REGISTRY[category_id]
    stype = scope.get("scope_type", "benchmark_set")
    run_filter: dict[str, Any] = {"benchmark_set_id": benchmark_set_id, "status": "completed"}
    if stype in {"path", "variation", "configuration"} and scope.get("pipeline_path"):
        run_filter["path_slug"] = scope["pipeline_path"]

    runs = list(db["e2e_runs"].find(run_filter, {"_id": 0}))
    if stype == "variation" and scope.get("var_id"):
        runs = [r for r in runs if (r.get("variation") or {}).get("var_id") == scope["var_id"]]

    run_ids = [r["run_id"] for r in runs]
    obs = list(db["metric_observations"].find({"run_id": {"$in": run_ids}}, {"_id": 0})) if run_ids else []
    sweeps = list(db["sweeps"].find({"benchmark_set_id": benchmark_set_id}, {"_id": 0}))
    if stype in {"path", "variation"} and scope.get("pipeline_path"):
        sweeps = [s for s in sweeps if s.get("path_slug") == scope["pipeline_path"]]
    if stype == "variation" and scope.get("var_id"):
        sweeps = [s for s in sweeps if (s.get("variation") or {}).get("var_id") == scope["var_id"]]

    compared_hashes = sorted({
        r.get("provenance", {}).get("resolved_config_sha256")
        for r in runs
        if r.get("provenance", {}).get("resolved_config_sha256")
    }) if stype == "configuration" else []

    baseline_runs: list[dict[str, Any]] = []
    baseline_obs: list[dict[str, Any]] = []
    if baseline_set_id:
        baseline_runs = list(db["e2e_runs"].find({"benchmark_set_id": baseline_set_id, "status": "completed"}, {"_id": 0}))
        base_run_ids = [r["run_id"] for r in baseline_runs]
        if base_run_ids:
            baseline_obs = list(db["metric_observations"].find({"run_id": {"$in": base_run_ids}}, {"_id": 0}))

    if stype == "cross_set":
        compared_hashes = sorted({
            r.get("provenance", {}).get("resolved_config_sha256")
            for r in runs + baseline_runs
            if r.get("provenance", {}).get("resolved_config_sha256")
        })

    ctx = {
        "runs": runs,
        "observations": obs,
        "sweeps": sweeps,
        "baseline_runs": baseline_runs,
        "baseline_observations": baseline_obs,
        "baseline_set_id": baseline_set_id,
        "benchmark_set_id": benchmark_set_id,
        "approved_thresholds": approved_thresholds,
    }
    res: dict[str, Any] = {}
    try:
        res = spec.evaluator(ctx)
        eval_status = res["evaluation_status"]
        findings = res.get("findings", [])
    except Exception as exc:
        eval_status = "analysis_failed"
        findings = [{"finding_id": "ERR-001", "title": "Analysis error", "description": str(exc)}]

    ev_run_ids = res.get("source_run_ids", run_ids)
    ev_obs_ids = res.get("source_observation_ids", [f"{o['run_id']}:{o['metric_id']}" for o in obs])
    doc = make_insight_doc(
        master_tracker_id=master_tracker_id,
        benchmark_set_id=benchmark_set_id,
        spec=spec,
        scope=scope,
        evaluation_status=eval_status,
        findings=findings,
        source_run_ids=ev_run_ids,
        source_sweep_ids=[s["sweep_id"] for s in sweeps],
        source_observation_ids=ev_obs_ids,
        compared_config_hashes=compared_hashes,
        parameters={
            "approved_thresholds": bool(approved_thresholds),
            "baseline_set_id": baseline_set_id,
            "reference_set_id": baseline_set_id,
            "target_set_id": benchmark_set_id,
        },
    )
    return persist_insight_idempotently(db, doc)


def evaluate_insights_for_path(
    db: Database,
    master_tracker_id: str,
    benchmark_set_id: str,
    path_slug: str,
    approved_thresholds: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Incrementally evaluate path, variation, configuration, set & eligible cross-path insights after a path completes."""
    sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")
    baseline_set_id = sdoc.get("baseline_set_id")
    if baseline_set_id == benchmark_set_id:
        baseline_set_id = None

    generated: list[dict[str, Any]] = []
    # 1. Path-scoped insights
    for cid in sorted(INSIGHT_REGISTRY.keys()):
        if cid in {"INS-13", "INS-14"}:
            continue
        generated.append(
            evaluate_category(
                db, master_tracker_id, benchmark_set_id, cid,
                scope={"scope_type": "path", "pipeline_path": path_slug},
                approved_thresholds=approved_thresholds,
                baseline_set_id=baseline_set_id,
            )
        )

    # 2. Variation-scoped insights for completed sweeps on this path
    path_runs = list(db["e2e_runs"].find({"benchmark_set_id": benchmark_set_id, "path_slug": path_slug, "status": "completed"}, {"_id": 0}))
    var_ids = sorted({(r.get("variation") or {}).get("var_id") for r in path_runs if (r.get("variation") or {}).get("var_id")})
    for vid in var_ids:
        for cid in ("INS-01", "INS-02", "INS-03", "INS-04", "INS-05", "INS-09", "INS-11"):
            generated.append(
                evaluate_category(
                    db, master_tracker_id, benchmark_set_id, cid,
                    scope={"scope_type": "variation", "pipeline_path": path_slug, "var_id": vid},
                    approved_thresholds=approved_thresholds,
                    baseline_set_id=baseline_set_id,
                )
            )

    # 3. Configuration comparison-group insights (path-qualified)
    cfg_hashes = sorted({
        r.get("provenance", {}).get("resolved_config_sha256") or r["run_id"]
        for r in path_runs
    })
    if len(cfg_hashes) >= 2:
        grp_id = compute_comparison_group_id(cfg_hashes)
        for cid in ("INS-01", "INS-02", "INS-03", "INS-04", "INS-06", "INS-11", "INS-12", "INS-16"):
            generated.append(
                evaluate_category(
                    db, master_tracker_id, benchmark_set_id, cid,
                    scope={"scope_type": "configuration", "pipeline_path": path_slug, "comparison_group": grp_id},
                    approved_thresholds=approved_thresholds,
                    baseline_set_id=baseline_set_id,
                )
            )

    # 4. Refresh benchmark_set & eligible cross_path scopes
    for cid in sorted(INSIGHT_REGISTRY.keys()):
        if cid == "INS-13":
            generated.append(
                evaluate_category(
                    db, master_tracker_id, benchmark_set_id, cid,
                    scope={"scope_type": "cross_path"},
                    approved_thresholds=approved_thresholds,
                    baseline_set_id=baseline_set_id,
                )
            )
        elif cid == "INS-14":
            if baseline_set_id:
                generated.append(
                    evaluate_category(
                        db, master_tracker_id, benchmark_set_id, cid,
                        scope={"scope_type": "cross_set", "reference_set_id": baseline_set_id, "target_set_id": benchmark_set_id},
                        approved_thresholds=approved_thresholds,
                        baseline_set_id=baseline_set_id,
                    )
                )
        else:
            generated.append(
                evaluate_category(
                    db, master_tracker_id, benchmark_set_id, cid,
                    scope={"scope_type": "benchmark_set"},
                    approved_thresholds=approved_thresholds,
                    baseline_set_id=baseline_set_id,
                )
            )
    return generated


def evaluate_insights_for_set(
    db: Database,
    master_tracker_id: str,
    benchmark_set_id: str,
    approved_thresholds: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Evaluate path-level and set-level insights across all 16 categories."""
    sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")
    baseline_set_id = sdoc.get("baseline_set_id")
    if baseline_set_id == benchmark_set_id:
        baseline_set_id = None

    runs = list(db["e2e_runs"].find({"benchmark_set_id": benchmark_set_id}, {"_id": 0, "path_slug": 1}))
    paths = sorted({r["path_slug"] for r in runs if r.get("path_slug")})
    generated: list[dict[str, Any]] = []

    for pslug in paths:
        for cid in sorted(INSIGHT_REGISTRY.keys()):
            if cid in {"INS-13", "INS-14"}:
                continue
            generated.append(
                evaluate_category(
                    db, master_tracker_id, benchmark_set_id, cid,
                    scope={"scope_type": "path", "pipeline_path": pslug},
                    approved_thresholds=approved_thresholds,
                    baseline_set_id=baseline_set_id,
                )
            )

    for cid in sorted(INSIGHT_REGISTRY.keys()):
        generated.append(
            evaluate_category(
                db, master_tracker_id, benchmark_set_id, cid,
                scope={"scope_type": "benchmark_set"},
                approved_thresholds=approved_thresholds,
                baseline_set_id=baseline_set_id,
            )
        )
    return generated
