"""Builds metrics.json from preserved raw telemetry (MongoDB is the permanent report store)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "metrics"))
from media_quality_metrics import compute_phase1_mq_metrics, compute_phase5_mq_metrics  # noqa: E402
from recovery_metrics import compute_network_adaptability, compute_phase6_recovery_metrics  # noqa: E402
from ux_metrics import compute_phase1_ux_metrics, compute_phase5_timing_metrics  # noqa: E402


def build_run_report(
    run_dir: Path,
    media_probe: dict[str, Any] | None = None,
    scheduled_active_ms: float = 12000.0,
    recovery_times_ms: list[float | None] | None = None,
    impairment_comparison: tuple[dict[str, Any], dict[str, Any]] | None = None,
    extra_ux: dict[str, Any] | None = None,
) -> dict[str, Any]:
    viewer_file = run_dir / "raw" / "player" / "viewer_1.json"
    data = json.loads(viewer_file.read_text(encoding="utf-8-sig"))
    telemetry = data.get("telemetry", {})

    ux = compute_phase1_ux_metrics(telemetry)
    ux.update(compute_phase5_timing_metrics(telemetry))

    buf_intervals = [(float(e["start_ms"]), float(e["end_ms"])) for e in telemetry.get("buffering_events", [])]
    stall_intervals = [tuple(map(float, s)) for s in telemetry.get("stall_intervals", [])]
    err_intervals = [(float(e["t_ms"]), float(e["t_ms"]) + 500.0) for e in telemetry.get("errors", [])]
    ux.update(
        compute_phase6_recovery_metrics(
            scheduled_active_ms=scheduled_active_ms,
            buffering_intervals=buf_intervals,
            stall_intervals=stall_intervals,
            interruption_intervals=err_intervals,
            recovery_times_ms=recovery_times_ms or [],
            control_latencies_ms=telemetry.get("control_latencies_ms", []),
        )
    )
    if impairment_comparison is not None:
        ux.update(compute_network_adaptability(impairment_comparison[0], impairment_comparison[1]))
    if extra_ux:
        ux.update(extra_ux)

    mq = compute_phase1_mq_metrics(telemetry)
    mq.update(compute_phase5_mq_metrics(telemetry, media_probe=media_probe))
    af = (media_probe or {}).get("audio_format")
    mq["MQ-08"] = {
        "name": "Delivered Audio Format",
        "value": af,
        "unit": "codec",
        "quality": "direct" if af else "not_measured",
        "status": "ok" if af else "not_measured",
    }

    metrics_doc = {"run_dir": str(run_dir), "ux_metrics": ux, "media_quality_metrics": mq}
    (run_dir / "metrics.json").write_text(json.dumps(metrics_doc, indent=2), encoding="utf-8")
    return metrics_doc


def main() -> int:
    parser = argparse.ArgumentParser(description="Build metrics.json for a run.")
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    build_run_report(args.run_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
