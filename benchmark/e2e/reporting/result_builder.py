"""Builds metrics.json and summary.md from preserved raw telemetry (MED-20)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "metrics"))
from media_quality_metrics import compute_phase1_mq_metrics  # noqa: E402
from ux_metrics import compute_phase1_ux_metrics  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Build metrics.json and summary.md for a run.")
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()

    viewer_file = args.run_dir / "raw" / "player" / "viewer_1.json"
    data = json.loads(viewer_file.read_text(encoding="utf-8"))
    telemetry = data.get("telemetry", {})

    ux = compute_phase1_ux_metrics(telemetry)
    mq = compute_phase1_mq_metrics(telemetry)
    metrics_doc = {"run_dir": str(args.run_dir), "ux_metrics": ux, "media_quality_metrics": mq}

    (args.run_dir / "metrics.json").write_text(json.dumps(metrics_doc, indent=2), encoding="utf-8")

    lines = ["# Run Summary", "", "## UX Metrics", "| ID | Metric | Value | Unit | Quality | Status |", "|---|---|---|---|---|---|"]
    for k, v in ux.items():
        lines.append(f"| {k} | {v['name']} | {v['value']} | {v['unit']} | {v['quality']} | {v['status']} |")
    lines += ["", "## Media Quality Metrics", "| ID | Metric | Value | Unit | Quality | Status |", "|---|---|---|---|---|---|"]
    for k, v in mq.items():
        lines.append(f"| {k} | {v['name']} | {v['value']} | {v['unit']} | {v['quality']} | {v['status']} |")

    (args.run_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
