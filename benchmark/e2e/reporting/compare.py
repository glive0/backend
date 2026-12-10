"""Cross-run Markdown benchmark comparison generator (MED-29)."""
from __future__ import annotations

from typing import Any


def render_comparison_markdown(runs: dict[str, dict[str, Any]], metric_ids: list[str]) -> str:
    headers = ["Metric", *runs.keys()]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for mid in metric_ids:
        row = [mid]
        for run_data in runs.values():
            m = run_data.get(mid, {})
            val = m.get("value")
            row.append(f"{val} ({m.get('quality', 'n/a')})" if val is not None else str(m.get("status", "not_measured")))
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"
