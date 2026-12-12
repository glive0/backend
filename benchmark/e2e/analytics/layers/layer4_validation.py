"""Layer 4 — Statistical Validation & Data Quality (INS-11, INS-12, INS-15)."""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from typing import Any

from insight_base import derive_confidence, obs_key, summarize_quality


def eval_ins_11_consistency(ctx: dict[str, Any]) -> dict[str, Any]:
    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    by_metric: dict[str, list[float]] = defaultdict(list)
    for o in obs:
        by_metric[o["metric_id"]].append(float(o["numeric_value"]))

    metrics_cv: dict[str, Any] = {}
    for mid, vals in sorted(by_metric.items()):
        if len(vals) < 2:
            continue
        mean_v = statistics.mean(vals)
        std_v = statistics.stdev(vals)
        cv = round((std_v / abs(mean_v)) * 100.0, 2) if mean_v != 0 else None
        s = sorted(vals)
        q1, q3 = s[len(s) // 4], s[(3 * len(s)) // 4]
        metrics_cv[mid] = {"n": len(vals), "stddev": round(std_v, 4), "cv_pct": cv, "iqr": round(q3 - q1, 4)}

    if not metrics_cv:
        return {"evaluation_status": "insufficient_data", "findings": []}

    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Run-to-run variability & repeatability",
            "description": "Computed stddev, coefficient of variation (CV%), and IQR across repeated runs.",
            "metric_ids": sorted(metrics_cv.keys()),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": [],
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": metrics_cv,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(ctx["runs"]), ratio, min_samples=2),
            "limitations": [],
        }],
    }


def eval_ins_12_threshold_acceptance(ctx: dict[str, Any]) -> dict[str, Any]:
    thresholds = ctx.get("approved_thresholds")
    if not thresholds:
        # Never invent acceptance thresholds if none are approved.
        return {"evaluation_status": "not_applicable", "findings": []}

    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    if not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    violations: list[dict[str, Any]] = []
    checked = 0
    passed = 0
    for o in obs:
        mid = o["metric_id"]
        if mid not in thresholds:
            continue
        checked += 1
        rule = thresholds[mid]
        val = float(o["numeric_value"])
        ok = True
        if "max" in rule and val > float(rule["max"]):
            ok = False
        if "min" in rule and val < float(rule["min"]):
            ok = False
        if ok:
            passed += 1
        else:
            violations.append({"run_id": o["run_id"], "metric_id": mid, "value": val, "rule": rule})

    if checked == 0:
        return {"evaluation_status": "insufficient_data", "findings": []}

    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Approved threshold acceptance summary",
            "description": f"{passed}/{checked} checked observations met approved acceptance thresholds.",
            "metric_ids": sorted(thresholds.keys()),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": [],
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": {
                "checked": checked,
                "passed": passed,
                "failed": checked - passed,
                "acceptance_pct": round((passed / checked) * 100.0, 2),
                "violations": violations,
            },
            "measurement_quality": qual,
            "confidence": derive_confidence(checked, ratio, min_samples=1),
            "limitations": [],
        }],
    }


def eval_ins_15_data_quality(ctx: dict[str, Any]) -> dict[str, Any]:
    runs = ctx.get("runs", [])
    obs = ctx.get("observations", [])
    if not runs and not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    status_dist = dict(Counter(o.get("status", "unknown") for o in obs))
    quality_dist = dict(Counter(o.get("quality", "unknown") for o in obs))
    invalid_runs = [r["run_id"] for r in runs if not r.get("execution_validity", {}).get("player_session_valid", True)]
    expected_obs = len(runs) * 23
    coverage_pct = round((len(obs) / expected_obs) * 100.0, 2) if expected_obs > 0 else 0.0

    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Data quality, coverage & measurement-method audit",
            "description": f"Observed {len(obs)}/{expected_obs} expected metric documents ({coverage_pct}% coverage).",
            "metric_ids": sorted({o["metric_id"] for o in obs}),
            "source_run_ids": [r["run_id"] for r in runs],
            "source_sweep_ids": sorted({r["sweep_id"] for r in runs if r.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": {
                "run_count": len(runs),
                "observation_count": len(obs),
                "expected_observation_count": expected_obs,
                "coverage_pct": coverage_pct,
                "status_distribution": status_dist,
                "quality_distribution": quality_dist,
                "invalid_run_ids": invalid_runs,
            },
            "measurement_quality": qual,
            "confidence": derive_confidence(len(obs), ratio, min_samples=1),
            "limitations": [],
        }],
    }
