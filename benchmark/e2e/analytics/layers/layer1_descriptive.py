"""Layer 1 — Descriptive Analytics (INS-01 to INS-04)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from insight_base import derive_confidence, obs_key, safe_stats, summarize_quality


def eval_ins_01_performance_summary(ctx: dict[str, Any]) -> dict[str, Any]:
    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    if not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    by_metric: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for o in obs:
        by_metric[o["metric_id"]].append(o)

    summary = {mid: safe_stats([float(o["numeric_value"]) for o in items]) for mid, items in sorted(by_metric.items())}
    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Primary metric descriptive summary",
            "description": f"Summarized {len(summary)} numeric metrics across {len(ctx['runs'])} runs.",
            "metric_ids": sorted(summary.keys()),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": sorted({o["sweep_id"] for o in obs if o.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": summary,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(ctx["runs"]), ratio, min_samples=1),
            "limitations": [],
        }],
    }


def eval_ins_02_reliability(ctx: dict[str, Any]) -> dict[str, Any]:
    rel_ids = {"UX-02", "UX-04", "UX-05", "UX-06", "UX-07", "UX-08", "UX-09", "UX-10", "MQ-07", "MQ-09"}
    obs = [o for o in ctx["observations"] if o["metric_id"] in rel_ids and o.get("status") == "ok"]
    if not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    by_metric: dict[str, list[float]] = defaultdict(list)
    for o in obs:
        if isinstance(o.get("numeric_value"), (int, float)):
            by_metric[o["metric_id"]].append(float(o["numeric_value"]))

    derived = {mid: safe_stats(vals) for mid, vals in sorted(by_metric.items())}
    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Pipeline reliability, buffering & recovery profile",
            "description": "Aggregated run-level startup success, recovery, buffering, stalls, and media integrity.",
            "metric_ids": sorted(by_metric.keys()),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": sorted({o["sweep_id"] for o in obs if o.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": derived,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(ctx["runs"]), ratio, min_samples=1),
            "limitations": ["UX-06 and UX-08 inherit approximate polling quality"],
        }],
    }


def eval_ins_03_latency(ctx: dict[str, Any]) -> dict[str, Any]:
    lat_ids = {"UX-01", "UX-03", "UX-09", "UX-13"}
    obs = [o for o in ctx["observations"] if o["metric_id"] in lat_ids and o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    if not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    by_metric: dict[str, list[float]] = defaultdict(list)
    for o in obs:
        by_metric[o["metric_id"]].append(float(o["numeric_value"]))
    derived = {mid: safe_stats(vals) for mid, vals in sorted(by_metric.items())}
    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Startup, G2G, recovery & control latency distribution",
            "description": "Computed mean, median, min, max, and stddev across latency metrics.",
            "metric_ids": sorted(by_metric.keys()),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": sorted({o["sweep_id"] for o in obs if o.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": derived,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(ctx["runs"]), ratio, min_samples=1),
            "limitations": [],
        }],
    }


def eval_ins_04_media_quality(ctx: dict[str, Any]) -> dict[str, Any]:
    mq_ids = {"UX-11", "MQ-01", "MQ-02", "MQ-03", "MQ-04", "MQ-07", "MQ-08", "MQ-09", "MQ-12", "MQ-13"}
    obs = [o for o in ctx["observations"] if o["metric_id"] in mq_ids and o.get("status") == "ok"]
    if not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    by_metric: dict[str, list[float]] = defaultdict(list)
    resolutions: set[str] = set()
    for o in obs:
        if o["metric_id"] == "MQ-01" and isinstance(o.get("value"), str):
            resolutions.add(o["value"])
        elif isinstance(o.get("numeric_value"), (int, float)):
            by_metric[o["metric_id"]].append(float(o["numeric_value"]))

    derived: dict[str, Any] = {mid: safe_stats(vals) for mid, vals in sorted(by_metric.items())}
    if resolutions:
        derived["MQ-01_resolutions"] = sorted(resolutions)
    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Delivered media quality & browser-rendered FPS summary",
            "description": "Preserves browser-rendered FPS (MQ-02) distinct from source/delivered stream properties.",
            "metric_ids": sorted({o["metric_id"] for o in obs}),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": sorted({o["sweep_id"] for o in obs if o.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": derived,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(ctx["runs"]), ratio, min_samples=1),
            "limitations": ["MQ-02 reflects browser_rendered_fps; MQ-03 on HLS is approximate segment probe"],
        }],
    }
