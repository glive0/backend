"""Phase 6 recovery, stability, stall, interruption, and control metrics (MED-27)."""
from __future__ import annotations

from typing import Any


def merge_intervals(intervals: list[tuple[float, float]]) -> float:
    """Compute total duration of union of [start, end] intervals without double-counting."""
    valid = sorted((s, e) for s, e in intervals if e > s)
    if not valid:
        return 0.0
    merged: list[list[float]] = [[valid[0][0], valid[0][1]]]
    for s, e in valid[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return sum(e - s for s, e in merged)


def compute_phase6_recovery_metrics(
    scheduled_active_ms: float,
    buffering_intervals: list[tuple[float, float]],
    stall_intervals: list[tuple[float, float]],
    interruption_intervals: list[tuple[float, float]],
    recovery_times_ms: list[float | None],
    control_latencies_ms: list[float],
) -> dict[str, Any]:
    impaired_ms = merge_intervals([*buffering_intervals, *stall_intervals, *interruption_intervals])
    stability = round((1.0 - min(1.0, impaired_ms / scheduled_active_ms)) * 100.0, 2) if scheduled_active_ms > 0 else None
    stability_quality = "approximate" if stall_intervals else "direct"

    valid_rec = [r for r in recovery_times_ms if r is not None]
    rec_rate = round((len(valid_rec) / len(recovery_times_ms)) * 100.0, 2) if recovery_times_ms else None
    rec_avg = round(sum(valid_rec) / len(valid_rec), 2) if valid_rec else None
    ctrl_avg = round(sum(control_latencies_ms) / len(control_latencies_ms), 2) if control_latencies_ms else None

    return {
        "UX-06": {"name": "Playback Stall Frequency", "value": len(stall_intervals), "unit": "count", "quality": "approximate", "status": "ok"},
        "UX-07": {"name": "Playback Interruption Frequency", "value": len(interruption_intervals), "unit": "count", "quality": "direct", "status": "ok"},
        "UX-08": {"name": "Playback Stability", "value": stability, "unit": "%", "quality": stability_quality if stability is not None else "not_measured", "status": "ok" if stability is not None else "not_measured"},
        "UX-09": {"name": "Recovery Time", "value": rec_avg, "unit": "ms", "quality": "direct" if rec_avg is not None else "not_measured", "status": "ok" if rec_avg is not None else "not_measured"},
        "UX-10": {"name": "Recovery Success Rate", "value": rec_rate, "unit": "%", "quality": "direct" if rec_rate is not None else "not_measured", "status": "ok" if rec_rate is not None else "not_measured"},
        "UX-13": {"name": "Playback Control Responsiveness", "value": ctrl_avg, "unit": "ms", "quality": "direct" if ctrl_avg is not None else "not_measured", "status": "ok" if ctrl_avg is not None else "not_measured"},
    }


def compute_network_adaptability(baseline: dict[str, Any], impaired: dict[str, Any]) -> dict[str, Any]:
    """Compute UX-12 (Network Adaptability) for partial (continuity/FPS) or full (with MQ-03) VAL-11."""
    fps_delta = None
    if baseline.get("MQ-02") is not None and impaired.get("MQ-02") is not None:
        fps_delta = round(impaired["MQ-02"] - baseline["MQ-02"], 2)

    bitrate_delta = None
    if baseline.get("MQ-03") is not None and impaired.get("MQ-03") is not None:
        bitrate_delta = round(impaired["MQ-03"] - baseline["MQ-03"], 2)

    scope = "full_val11" if bitrate_delta is not None else "partial_val11_continuity_fps"
    return {
        "UX-12": {
            "name": "Network Adaptability",
            "value": {"fps_delta": fps_delta, "bitrate_delta_kbps": bitrate_delta, "scope": scope},
            "unit": "delta",
            "quality": "direct" if fps_delta is not None else "not_measured",
            "status": "ok" if fps_delta is not None else "not_measured",
        }
    }
