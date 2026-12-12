"""Common analytical interface, provenance, confidence derivation & idempotent insight persistence."""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import statistics
from dataclasses import dataclass
from typing import Any, Callable

from pymongo.database import Database

VALID_SCOPE_TYPES = {"path", "variation", "configuration", "benchmark_set", "cross_path", "cross_set"}
VALID_EVAL_STATUSES = {
    "finding_generated",
    "insufficient_data",
    "not_applicable",
    "not_measurable",
    "invalid_data",
    "analysis_failed",
}


@dataclass(frozen=True)
class InsightCategorySpec:
    category_id: str
    category_name: str
    layer: str
    required_metrics: tuple[str, ...]
    min_samples: int
    algorithm: str
    analysis_version: str
    evaluator: Callable[[dict[str, Any]], dict[str, Any]]


def build_scope_key(scope: dict[str, Any]) -> str:
    stype = scope.get("scope_type", "benchmark_set")
    if stype not in VALID_SCOPE_TYPES:
        raise ValueError(f"Invalid scope_type: {stype}")
    parts = [stype]
    for k in sorted(k for k in scope.keys() if k != "scope_type"):
        parts.append(f"{k}={scope[k]}")
    return "|".join(parts)


def derive_confidence(sample_count: int, direct_ratio: float, min_samples: int = 3) -> str:
    if sample_count < min_samples:
        return "low"
    if sample_count >= max(min_samples * 3, 10) and direct_ratio >= 0.75:
        return "high"
    if sample_count >= min_samples and direct_ratio >= 0.5:
        return "medium"
    return "low"


def summarize_quality(obs_list: list[dict[str, Any]]) -> tuple[str, float]:
    if not obs_list:
        return "not_measured", 0.0
    quals = {o.get("quality", "not_measured") for o in obs_list}
    direct_cnt = sum(1 for o in obs_list if o.get("quality") == "direct")
    ratio = direct_cnt / len(obs_list)
    if quals == {"direct"}:
        return "direct", ratio
    if "direct" in quals or "approximate" in quals:
        return "approximate", ratio
    return "not_measured", 0.0


def safe_stats(vals: list[float]) -> dict[str, Any]:
    if not vals:
        return {"count": 0, "mean": None, "median": None, "min": None, "max": None, "stddev": None}
    s = sorted(vals)
    n = len(s)
    std = round(statistics.stdev(s), 4) if n >= 2 else 0.0
    return {
        "count": n,
        "mean": round(statistics.mean(s), 4),
        "median": round(statistics.median(s), 4),
        "min": round(s[0], 4),
        "max": round(s[-1], 4),
        "stddev": std,
    }


def compute_comparison_group_id(config_hashes: list[str]) -> str:
    """Deterministic comparison-group ID from sorted compared configuration hashes."""
    canonical = "|".join(sorted(set(config_hashes)))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def make_insight_doc(
    master_tracker_id: str,
    benchmark_set_id: str,
    spec: InsightCategorySpec,
    scope: dict[str, Any],
    evaluation_status: str,
    findings: list[dict[str, Any]],
    source_run_ids: list[str] | None = None,
    source_sweep_ids: list[str] | None = None,
    source_observation_ids: list[str] | None = None,
    source_insight_ids: list[str] | None = None,
    compared_config_hashes: list[str] | None = None,
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if evaluation_status not in VALID_EVAL_STATUSES:
        raise ValueError(f"Invalid evaluation_status: {evaluation_status}")
    skey = build_scope_key(scope)
    short_scope = skey.replace("|", "_").replace("=", "-")
    insight_id = f"{benchmark_set_id}-{spec.category_id}-{short_scope}-v{spec.analysis_version}"
    now = dt.datetime.now(dt.timezone.utc)
    return {
        "insight_id": insight_id,
        "master_tracker_id": master_tracker_id,
        "benchmark_set_id": benchmark_set_id,
        "category_id": spec.category_id,
        "category_name": spec.category_name,
        "category_version": spec.analysis_version,
        "scope": scope,
        "scope_key": skey,
        "evaluation_status": evaluation_status,
        "findings": findings,
        "evidence": {
            "source_run_ids": sorted(set(source_run_ids or [])),
            "source_sweep_ids": sorted(set(source_sweep_ids or [])),
            "source_observation_ids": sorted(set(source_observation_ids or [])),
            "source_insight_ids": sorted(set(source_insight_ids or [])),
            "compared_config_hashes": sorted(set(compared_config_hashes or [])),
        },
        "analysis": {
            "algorithm": spec.algorithm,
            "analysis_version": spec.analysis_version,
            "parameters": parameters or {},
            "generated_at": now,
        },
        "lifecycle": {
            "status": "active",
            "supersedes_insight_id": None,
        },
        "created_at": now,
        "schema_version": "1.0.0",
    }


def persist_insight_idempotently(db: Database, insight_doc: dict[str, Any]) -> dict[str, Any]:
    """Idempotent persistence per (set, category, scope_key, analysis_version); supersedes older versions."""
    col = db["insights"]
    existing_same = col.find_one({
        "benchmark_set_id": insight_doc["benchmark_set_id"],
        "category_id": insight_doc["category_id"],
        "scope_key": insight_doc["scope_key"],
        "analysis.analysis_version": insight_doc["analysis"]["analysis_version"],
    })
    if existing_same:
        col.replace_one({"insight_id": existing_same["insight_id"]}, insight_doc, upsert=True)
        return insight_doc

    prev_active = col.find_one({
        "benchmark_set_id": insight_doc["benchmark_set_id"],
        "category_id": insight_doc["category_id"],
        "scope_key": insight_doc["scope_key"],
        "lifecycle.status": "active",
    })
    if prev_active:
        col.update_one({"insight_id": prev_active["insight_id"]}, {"$set": {"lifecycle.status": "superseded"}})
        insight_doc["lifecycle"]["supersedes_insight_id"] = prev_active["insight_id"]

    col.insert_one(insight_doc)
    return insight_doc


def obs_key(obs: dict[str, Any]) -> str:
    return f"{obs.get('run_id')}:{obs.get('metric_id')}"


def pearson_r(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3 or len(ys) != n:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return None
    return round(num / (dx * dy), 4)
