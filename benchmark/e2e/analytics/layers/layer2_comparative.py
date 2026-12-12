"""Layer 2 — Comparative Analytics (INS-05, INS-06, INS-13, INS-14)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from insight_base import derive_confidence, obs_key, summarize_quality


def eval_ins_05_variation_impact(ctx: dict[str, Any]) -> dict[str, Any]:
    sweeps = ctx.get("sweeps", [])
    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float)) and o.get("variation")]
    if not sweeps or not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    by_var: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for o in obs:
        by_var[o["variation"]["var_id"]].append(o)

    impacts: dict[str, Any] = {}
    for vid, items in sorted(by_var.items()):
        by_metric_vals: dict[str, list[tuple[Any, float]]] = defaultdict(list)
        for o in items:
            by_metric_vals[o["metric_id"]].append((o["variation"].get("value"), float(o["numeric_value"])))
        var_deltas: dict[str, Any] = {}
        for mid, pairs in by_metric_vals.items():
            if len(pairs) < 2:
                continue
            vals = [p[1] for p in pairs]
            base = vals[0]
            delta = round(max(vals) - min(vals), 4)
            pct = round((delta / abs(base)) * 100.0, 2) if base != 0 else None
            var_deltas[mid] = {"min": min(vals), "max": max(vals), "abs_span": delta, "pct_span": pct}
        if var_deltas:
            impacts[vid] = var_deltas

    if not impacts:
        return {"evaluation_status": "insufficient_data", "findings": []}

    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "OFAT variation sensitivity & metric deltas",
            "description": f"Measured variation impact across {len(impacts)} OFAT dimensions.",
            "metric_ids": sorted({o["metric_id"] for o in obs}),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": sorted({s["sweep_id"] for s in sweeps}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": impacts,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(obs), ratio, min_samples=4),
            "limitations": [],
        }],
    }


def eval_ins_06_configuration_comparison(ctx: dict[str, Any]) -> dict[str, Any]:
    runs = ctx.get("runs", [])
    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    if len(runs) < 2 or not obs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    by_run: dict[str, dict[str, float]] = defaultdict(dict)
    for o in obs:
        by_run[o["run_id"]][o["metric_id"]] = float(o["numeric_value"])

    fps_runs = [(rid, m["MQ-02"]) for rid, m in by_run.items() if "MQ-02" in m]
    lat_runs = [(rid, m["UX-01"]) for rid, m in by_run.items() if "UX-01" in m]
    rankings: dict[str, Any] = {}
    if fps_runs:
        best_fps = max(fps_runs, key=lambda x: x[1])
        worst_fps = min(fps_runs, key=lambda x: x[1])
        rankings["MQ-02_highest_fps"] = {"best": best_fps[0], "best_val": best_fps[1], "worst": worst_fps[0], "worst_val": worst_fps[1]}
    if lat_runs:
        best_lat = min(lat_runs, key=lambda x: x[1])
        worst_lat = max(lat_runs, key=lambda x: x[1])
        rankings["UX-01_lowest_startup"] = {"best": best_lat[0], "best_val": best_lat[1], "worst": worst_lat[0], "worst_val": worst_lat[1]}

    if not rankings:
        return {"evaluation_status": "insufficient_data", "findings": []}

    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Criterion-specific configuration rankings",
            "description": "Ranked configurations per criterion without claiming single-metric universal superiority.",
            "metric_ids": sorted({o["metric_id"] for o in obs if o["metric_id"] in {"MQ-02", "UX-01"}}),
            "source_run_ids": sorted(by_run.keys()),
            "source_sweep_ids": sorted({r["sweep_id"] for r in runs if r.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": rankings,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(runs), ratio, min_samples=2),
            "limitations": ["Rankings are criterion-specific (no universal superiority implied)"],
        }],
    }


def eval_ins_13_cross_path(ctx: dict[str, Any]) -> dict[str, Any]:
    runs = ctx.get("runs", [])
    paths = sorted({r.get("path_slug") for r in runs if r.get("path_slug")})
    if len(paths) < 2:
        return {"evaluation_status": "not_applicable" if len(paths) == 1 else "insufficient_data", "findings": []}

    obs = [o for o in ctx["observations"] if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float))]
    by_path: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for o in obs:
        if o.get("path_slug"):
            by_path[o["path_slug"]][o["metric_id"]].append(float(o["numeric_value"]))

    comparison = {
        pslug: {mid: round(sum(vals) / len(vals), 3) for mid, vals in sorted(mdict.items())}
        for pslug, mdict in sorted(by_path.items())
    }
    qual, ratio = summarize_quality(obs)
    return {
        "evaluation_status": "finding_generated",
        "findings": [{
            "finding_id": "F-001",
            "title": "Cross-path protocol comparison",
            "description": f"Compared {len(paths)} pipeline paths across latency, reliability, and media quality.",
            "metric_ids": sorted({o["metric_id"] for o in obs}),
            "source_run_ids": sorted({o["run_id"] for o in obs}),
            "source_sweep_ids": sorted({o["sweep_id"] for o in obs if o.get("sweep_id")}),
            "source_observation_ids": [obs_key(o) for o in obs],
            "derived_results": comparison,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(runs), ratio, min_samples=2),
            "limitations": ["Cross-path equivalence should be validated on matching media & viewer workloads"],
        }],
    }


def eval_ins_14_regression(ctx: dict[str, Any]) -> dict[str, Any]:
    from cross_analytics import check_run_comparability

    ref_runs = ctx.get("baseline_runs", [])
    tgt_runs = ctx.get("runs", [])
    ref_obs = ctx.get("baseline_observations", [])
    tgt_obs = ctx.get("observations", [])
    if not ref_obs or not tgt_obs or not ref_runs or not tgt_runs:
        return {"evaluation_status": "insufficient_data", "findings": []}

    ref_by_key = {(r.get("path_slug"), str(r.get("variation"))): r for r in ref_runs}
    tgt_by_key = {(r.get("path_slug"), str(r.get("variation"))): r for r in tgt_runs}
    common_keys = sorted(set(ref_by_key) & set(tgt_by_key))

    comparable_ref_ids: set[str] = set()
    comparable_tgt_ids: set[str] = set()
    incomparable_reasons: list[str] = []
    for k in common_keys:
        ok, diffs = check_run_comparability(ref_by_key[k], tgt_by_key[k])
        if ok:
            comparable_ref_ids.add(ref_by_key[k]["run_id"])
            comparable_tgt_ids.add(tgt_by_key[k]["run_id"])
        else:
            incomparable_reasons.extend(diffs)

    if not comparable_ref_ids or not comparable_tgt_ids:
        return {"evaluation_status": "not_applicable", "findings": []}

    elig_ref_obs = [o for o in ref_obs if o.get("run_id") in comparable_ref_ids]
    elig_tgt_obs = [o for o in tgt_obs if o.get("run_id") in comparable_tgt_ids]

    ref_by_m: dict[str, list[float]] = defaultdict(list)
    tgt_by_m: dict[str, list[float]] = defaultdict(list)
    for o in elig_ref_obs:
        if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float)):
            ref_by_m[o["metric_id"]].append(float(o["numeric_value"]))
    for o in elig_tgt_obs:
        if o.get("status") == "ok" and isinstance(o.get("numeric_value"), (int, float)):
            tgt_by_m[o["metric_id"]].append(float(o["numeric_value"]))

    deltas: dict[str, Any] = {}
    for mid in sorted(set(ref_by_m) & set(tgt_by_m)):
        rm = sum(ref_by_m[mid]) / len(ref_by_m[mid])
        tm = sum(tgt_by_m[mid]) / len(tgt_by_m[mid])
        diff = round(tm - rm, 4)
        pct = round((diff / abs(rm)) * 100.0, 2) if rm != 0 else None
        deltas[mid] = {"baseline_mean": round(rm, 4), "target_mean": round(tm, 4), "delta": diff, "pct_delta": pct}

    if not deltas:
        return {"evaluation_status": "insufficient_data", "findings": []}

    qual, ratio = summarize_quality(elig_tgt_obs)
    all_src_runs = sorted(comparable_ref_ids | comparable_tgt_ids)
    all_src_obs = [obs_key(o) for o in elig_ref_obs + elig_tgt_obs]
    return {
        "evaluation_status": "finding_generated",
        "source_run_ids": all_src_runs,
        "source_observation_ids": all_src_obs,
        "findings": [{
            "finding_id": "F-001",
            "title": "Cross-set regression & improvement deltas",
            "description": f"Compared {len(deltas)} metrics against baseline set {ctx.get('baseline_set_id')}.",
            "metric_ids": sorted(deltas.keys()),
            "reference_set_id": ctx.get("baseline_set_id"),
            "target_set_id": ctx.get("benchmark_set_id"),
            "source_run_ids": all_src_runs,
            "source_sweep_ids": [],
            "source_observation_ids": all_src_obs,
            "derived_results": deltas,
            "measurement_quality": qual,
            "confidence": derive_confidence(len(elig_tgt_obs), ratio, min_samples=2),
            "limitations": incomparable_reasons,
        }],
    }
