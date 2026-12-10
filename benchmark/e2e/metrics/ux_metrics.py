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


def compute_phase5_timing_metrics(telemetry: dict[str, Any]) -> dict[str, Any]:
    """Compute UX-03 (G2G Latency) and UX-11 (A/V Sync) from marker/WebRTC telemetry."""
    g2g_samples = [s for s in telemetry.get("g2g_samples_ms", []) if s is not None]
    av_samples = [s for s in telemetry.get("av_sync_samples_ms", []) if s is not None]

    g2g_val = round(sum(g2g_samples) / len(g2g_samples), 2) if g2g_samples else None
    av_val = round(sum(av_samples) / len(av_samples), 2) if av_samples else None

    return {
        "UX-03": {
            "name": "Glass-to-Glass Latency",
            "value": g2g_val,
            "unit": "ms",
            "quality": telemetry.get("g2g_quality", "direct") if g2g_val is not None else "not_measured",
            "status": "ok" if g2g_val is not None else "not_measured",
        },
        "UX-11": {
            "name": "A/V Synchronization",
            "value": av_val,
            "unit": "ms",
            "quality": telemetry.get("av_sync_quality", "direct") if av_val is not None else "not_measured",
            "status": "ok" if av_val is not None else "not_measured",
        },
    }
