"""Media Quality metric calculators for Phase 1 (MQ-01, MQ-02, MQ-04)."""
from __future__ import annotations

from typing import Any


def compute_phase1_mq_metrics(telemetry: dict[str, Any]) -> dict[str, Any]:
    samples = [s for s in telemetry.get("samples", []) if s.get("videoWidth", 0) > 0]
    if not samples:
        return {
            "MQ-01": {"name": "Delivered Video Resolution", "value": None, "unit": "px", "quality": "not_measured", "status": "not_measured"},
            "MQ-02": {"name": "Delivered Video FPS", "value": None, "unit": "fps", "quality": "not_measured", "status": "not_measured"},
            "MQ-04": {"name": "Video Frame Drop Rate", "value": None, "unit": "%", "quality": "not_measured", "status": "not_measured"},
        }

    last = samples[-1]
    first = samples[0]
    res = f"{last['videoWidth']}x{last['videoHeight']}"

    dt_s = max(0.001, (last["t_ms"] - first["t_ms"]) / 1000.0)
    df_rvfc = last.get("rVFCFrameCount", 0) - first.get("rVFCFrameCount", 0)
    fps = round(df_rvfc / dt_s, 2) if len(samples) >= 2 and dt_s > 0.5 else None

    total_frames = last.get("totalVideoFrames")
    dropped_frames = last.get("droppedVideoFrames")
    drop_rate = round((dropped_frames / total_frames) * 100.0, 3) if total_frames and total_frames > 0 else None

    return {
        "MQ-01": {"name": "Delivered Video Resolution", "value": res, "unit": "px", "quality": "direct", "status": "ok"},
        "MQ-02": {
            "name": "Delivered Video FPS",
            "value": fps,
            "unit": "fps",
            "quality": "direct" if fps is not None else "not_measured",
            "status": "ok" if fps is not None else "not_measured",
        },
        "MQ-04": {
            "name": "Video Frame Drop Rate",
            "value": drop_rate,
            "unit": "%",
            "quality": "direct" if drop_rate is not None else "not_measured",
            "status": "ok" if drop_rate is not None else "not_measured",
        },
    }
