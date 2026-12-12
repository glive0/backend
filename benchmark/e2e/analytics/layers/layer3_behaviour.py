"""Layer 3 — Relationship & Behaviour Analytics (INS-07 to INS-10)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from insight_base import derive_confidence, obs_key, pearson_r, summarize_quality


def eval_ins_07_correlation(ctx: dict[str, Any]) -> dict[str, Any]:
    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    by_run: dict[str, dict[str, float]] = defaultdict(dict)
    for o in obs:
        by_run[o["run_id"]][o["metric_id"]] = float(o["numeric_value"])

    pairs = [("MQ-02", "MQ-04"), ("MQ-03", "UX-01"), ("UX-01", "UX-03")]
    correlations: dict[str, Any] = {}
    for m1, m2 in pairs:
        xs, ys = [], []
        for mdict in by_run.values():
            if m1 in mdict and m2 in mdict:
                xs.append(mdict[m1])
                ys.append(mdict[m2])
        r = pearson_r(xs, ys)
        if r is not None:
            correlations[f"{m1}_vs_{m2}"] = {"pearson_r": r, "n": len(xs), "note": "correlation_not_causation"}

    if not correlations:
        return {"evaluation_status": "insufficient_data", "findings": []}

    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Inter-metric statistical correlations",
            "description": "Computed Pearson r across paired observations (correlation does not imply causation).",
            "metric_ids": sorted({m for pair in pairs for m in pair}),
            "source_run_ids": sorted(by_run.keys()),
            "source_sweep_ids": [],
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": correlations,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(by_run), ratio, min_samples=3),
            "limitations": ["Correlation does not establish causation"],
        }],
    }


def eval_ins_08_scalability(ctx: dict[str, Any]) -> dict[str, Any]:
    ux16_obs = [o for o in ctx["observations"] if o["metric_id"] == "UX-16" and o.get("status") == "ok" and isinstance(o.get("value"), dict)]
    if not ux16_obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    curve = []
    for o in ux16_obs:
        v = o["value"]
        curve.append({
            "run_id": o["run_id"],
            "viewers_launched": v.get("viewers_launched"),
            "viewers_started": v.get("viewers_started"),
            "avg_fps": v.get("avg_fps"),
            "worst_viewer_id": v.get("worst_viewer_id"),
        })
    curve.sort(key=lambda x: int(x.get("viewers_launched") or 0))
    qual, ratio = summarize_quality(ux16_obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Concurrent viewer scaling & client saturation curve",
            "description": "Tracks viewer startup and rendered FPS vs viewer count, distinguishing client browser saturation from server capacity.",
            "metric_ids": ["UX-16", "MQ-02"],
            "source_run_ids": [o["run_id"] for o in ux16_obs],
            "source_sweep_ids": sorted({o["sweep_id"] for o in ux16_obs if o.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in ux16_obs],
            "derived_results": {"concurrency_curve": curve},
            "measurement_quality": qual,
            "confidence": derive_confidence(len(ux16_obs), ratio, min_samples=2),
            "limitations": ["Single-host headless Chrome saturation reflects client capacity unless server CPU telemetry is also captured"],
        }],
    }


def eval_ins_09_network_behaviour(ctx: dict[str, Any]) -> dict[str, Any]:
    ux12_obs = [o for o in ctx["observations"] if o["metric_id"] == "UX-12" and o.get("status") == "ok" and isinstance(o.get("value"), dict)]
    if not ux12_obs:
        na_obs = [o for o in ctx["observations"] if o["metric_id"] == "UX-12" and o.get("status") == "not_applicable"]
        return {"evaluation_status": "not_applicable" if na_obs else "insufficient_data", "findings": []}

    responses = [{"run_id": o["run_id"], "ux12": o["value"]} for o in ux12_obs]
    qual, ratio = summarize_quality(ux12_obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Network impairment response (single-rendition vs ABR)",
            "description": "Evaluates FPS degradation and buffering under downlink/uplink impairment without misclassifying single-rendition HLS as ABR.",
            "metric_ids": ["UX-12", "UX-04", "MQ-02", "MQ-03"],
            "source_run_ids": [o["run_id"] for o in ux12_obs],
            "source_sweep_ids": sorted({o["sweep_id"] for o in ux12_obs if o.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in ux12_obs],
            "derived_results": {"impairment_responses": responses},
            "measurement_quality": qual,
            "confidence": derive_confidence(len(ux12_obs), ratio, min_samples=1),
            "limitations": [],
        }],
    }


def eval_ins_10_resource_utilization(ctx: dict[str, Any]) -> dict[str, Any]:
    runs = ctx.get("runs", [])
    # Never infer CPU/memory utilization from FPS; require actual resource telemetry.
    res_samples = [
        r["resource_telemetry"]
        for r in runs
        if isinstance(r.get("resource_telemetry"), dict) and r["resource_telemetry"].get("cpu_pct") is not None
    ]
    if not res_samples:
        return {"evaluation_status": "insufficient_data", "findings": []}

    cpus = [float(s["cpu_pct"]) for s in res_samples]
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Host/container CPU & memory utilization",
            "description": "Summarizes measured CPU/memory utilization alongside viewer workload.",
            "metric_ids": ["UX-16"],
            "source_run_ids": [r["run_id"] for r in runs if r.get("resource_telemetry")],
            "source_sweep_ids": [],
            "source_observation_ids": [],
            "derived_results": {"cpu_pct_avg": round(sum(cpus) / len(cpus), 2), "sample_count": len(cpus)},
            "measurement_quality": "direct",
            "confidence": derive_confidence(len(cpus), 1.0, min_samples=3),
            "limitations": [],
        }],
    }
