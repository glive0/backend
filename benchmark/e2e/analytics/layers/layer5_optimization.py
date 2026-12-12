"""Layer 5 — Multi-Objective Optimization (INS-16)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from insight_base import derive_confidence, obs_key, summarize_quality


def eval_ins_16_optimization(ctx: dict[str, Any]) -> dict[str, Any]:
    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    by_run: dict[str, dict[str, float]] = defaultdict(dict)
    for o in obs:
        by_run[o["run_id"]][o["metric_id"]] = float(o["numeric_value"])

    # Objectives: minimize UX-01 (startup ms), minimize UX-03 (G2G ms), maximize MQ-02 (FPS)
    candidates = [
        {"run_id": rid, "UX-01": m["UX-01"], "UX-03": m["UX-03"], "MQ-02": m["MQ-02"]}
        for rid, m in by_run.items()
        if "UX-01" in m and "UX-03" in m and "MQ-02" in m
    ]
    if len(candidates) < 2:
        return {"evaluation_status": "insufficient_data", "findings": []}

    pareto: list[dict[str, Any]] = []
    for c in candidates:
        dominated = any(
            (other["UX-01"] <= c["UX-01"] and other["UX-03"] <= c["UX-03"] and other["MQ-02"] >= c["MQ-02"])
            and (other["UX-01"] < c["UX-01"] or other["UX-03"] < c["UX-03"] or other["MQ-02"] > c["MQ-02"])
            for other in candidates
            if other["run_id"] != c["run_id"]
        )
        if not dominated:
            pareto.append(c)

    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Pareto frontier across startup, G2G latency & rendered FPS",
            "description": f"Identified {len(pareto)} non-dominated configurations out of {len(candidates)} evaluated runs.",
            "metric_ids": ["UX-01", "UX-03", "MQ-02"],
            "source_run_ids": [c["run_id"] for c in candidates],
            "source_sweep_ids": [],
            "source_observation_ids": [obs_key(o) for o in obs if o["metric_id"] in {"UX-01", "UX-03", "MQ-02"}],
            "derived_results": {
                "objectives": {"UX-01": "minimize", "UX-03": "minimize", "MQ-02": "maximize"},
                "candidate_count": len(candidates),
                "pareto_frontier": pareto,
            },
            "measurement_quality": qual,
            "confidence": derive_confidence(len(candidates), ratio, min_samples=2),
            "limitations": ["Pareto frontier reflects tested objectives only; no configuration is universally optimal"],
        }],
    }
