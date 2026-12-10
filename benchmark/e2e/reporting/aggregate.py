"""Statistical aggregation across repeated E2E runs (MED-29)."""
from __future__ import annotations

import math
from typing import Any


def _percentile(sorted_vals: list[float], p: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = (len(sorted_vals) - 1) * p
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)


def aggregate_metric_values(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate numeric metric entries; never convert not_measured/invalid to zero."""
    valid_vals = sorted(
        float(e["value"])
        for e in entries
        if e.get("status") == "ok" and isinstance(e.get("value"), (int, float))
    )
    if not valid_vals:
        return {"count": 0, "median": None, "p95": None, "min": None, "max": None, "status": "not_measured"}
    return {
        "count": len(valid_vals),
        "median": round(_percentile(valid_vals, 0.50), 2),
        "p95": round(_percentile(valid_vals, 0.95), 2),
        "min": round(valid_vals[0], 2),
        "max": round(valid_vals[-1], 2),
        "status": "ok",
    }
