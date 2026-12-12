"""Media Quality metric calculators for Phase 1 (MQ-01, MQ-02, MQ-04)."""
from __future__ import annotations

from typing import Any


def compute_phase1_mq_metrics(telemetry: dict[str, Any]) -> dict[str, Any]:
    # Exclude paused samples so browser-rendered FPS reflects uninterrupted playback
    samples = [s for s in telemetry.get("samples", []) if s.get("videoWidth", 0) > 0 and not s.get("paused", False)]
    if not samples:
        return {
            "MQ-01": {"name": "Delivered Video Resolution", "value": None, "unit": "px", "quality": "not_measured", "status": "not_measured"},
            "MQ-02": {"name": "Delivered Video FPS", "value": None, "unit": "fps", "quality": "not_measured", "status": "not_measured"},
            "MQ-04": {"name": "Video Frame Drop Rate", "value": None, "unit": "%", "quality": "not_measured", "status": "not_measured"},
        }

    last = samples[-1]
    first = samples[0]
    res = f"{last['videoWidth']}x{last['videoHeight']}"

    paused_ms = sum(max(0.0, float(e) - float(s)) for s, e in telemetry.get("paused_intervals", []))
    raw_dt_ms = max(0.0, float(last["t_ms"]) - float(first["t_ms"]))
    dt_s = max(0.001, (raw_dt_ms - paused_ms) / 1000.0)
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
            "measurement_type": "browser_rendered_fps",
        },
        "MQ-04": {
            "name": "Video Frame Drop Rate",
            "value": drop_rate,
            "unit": "%",
            "quality": "direct" if drop_rate is not None else "not_measured",
            "status": "ok" if drop_rate is not None else "not_measured",
        },
    }


def compute_phase5_mq_metrics(telemetry: dict[str, Any], media_probe: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute MED-26 assigned metrics: MQ-03, MQ-07, MQ-09, MQ-12, MQ-13."""
    probe = media_probe or {}
    bitrate_kbps = telemetry.get("webrtc_bitrate_kbps")
    bitrate_quality = "direct" if bitrate_kbps is not None else None
    if bitrate_kbps is None and probe.get("hls_bitrate_kbps") is not None:
        bitrate_kbps = probe["hls_bitrate_kbps"]
        bitrate_quality = "approximate"

    audio_cont = telemetry.get("audio_continuity_pct")
    decode_errs = telemetry.get("decode_error_count")
    gop_sec = probe.get("gop_interval_sec")
    pts_resets = probe.get("pts_discontinuities")

    return {
        "MQ-03": {
            "name": "Delivered Video Bitrate",
            "value": round(bitrate_kbps, 2) if bitrate_kbps is not None else None,
            "unit": "kbps",
            "quality": bitrate_quality or "not_measured",
            "status": "ok" if bitrate_kbps is not None else "not_measured",
        },
        "MQ-07": {
            "name": "Audio Continuity",
            "value": round(audio_cont, 2) if audio_cont is not None else None,
            "unit": "%",
            "quality": "direct" if audio_cont is not None else "not_measured",
            "status": "ok" if audio_cont is not None else "not_measured",
        },
        "MQ-09": {
            "name": "Media Integrity",
            "value": decode_errs,
            "unit": "errors",
            "quality": "direct" if decode_errs is not None else "not_measured",
            "status": "ok" if decode_errs is not None else "not_measured",
        },
        "MQ-12": {
            "name": "GOP and Keyframe Consistency",
            "value": round(gop_sec, 2) if gop_sec is not None else None,
            "unit": "s",
            "quality": "direct" if gop_sec is not None else "not_measured",
            "status": "ok" if gop_sec is not None else "not_measured",
        },
        "MQ-13": {
            "name": "Media Timestamp Continuity",
            "value": pts_resets,
            "unit": "count",
            "quality": "direct" if pts_resets is not None else "not_measured",
            "status": "ok" if pts_resets is not None else "not_measured",
        },
    }
