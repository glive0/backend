"""UX metric calculators for Phase 1 (UX-01, UX-02, UX-04, UX-05)."""
from __future__ import annotations

from typing import Any


def compute_phase1_ux_metrics(telemetry: dict[str, Any]) -> dict[str, Any]:
    startup_ms = telemetry.get("startup_time_ms")
    method = telemetry.get("first_frame_method")
    errors = telemetry.get("errors", [])
    buf_events = telemetry.get("buffering_events", [])

    startup_ok = startup_ms is not None and len(errors) == 0
    buf_duration_ms = sum(e.get("duration_ms", 0.0) for e in buf_events)

    return {
        "UX-01": {
            "name": "Playback Startup Time",
            "value": round(startup_ms, 2) if startup_ms is not None else None,
            "unit": "ms",
            "quality": "direct" if method == "rVFC" else ("approximate" if method else "not_measured"),
            "status": "ok" if startup_ms is not None else "not_measured",
        },
        "UX-02": {
            "name": "Playback Startup Success Rate",
            "value": 100.0 if startup_ok else 0.0,
            "unit": "%",
            "quality": "direct",
            "status": "ok",
        },
        "UX-04": {
            "name": "Buffering Frequency",
            "value": len(buf_events) if startup_ok else None,
            "unit": "count",
            "quality": "direct" if startup_ok else "not_measured",
            "status": "ok" if startup_ok else "not_measured",
        },
        "UX-05": {
            "name": "Buffering Duration",
            "value": round(buf_duration_ms, 2) if startup_ok else None,
            "unit": "ms",
            "quality": "direct" if startup_ok else "not_measured",
            "status": "ok" if startup_ok else "not_measured",
        },
    }
