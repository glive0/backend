"""Phase 6 recovery, stability, stall, interruption, control, adaptability, and UX-16 metrics."""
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


def detect_viewer_recovery(
    telemetry: dict[str, Any],
    interrupt_t_ms: float,
    recovery_timeout_ms: float = 15000.0,
) -> dict[str, Any]:
    """Detect actual viewer playback recovery from rVFC/currentTime progression after interrupt_t_ms."""
    samples = telemetry.get("samples", [])
    if not samples:
        return {"recovered": False, "recovery_time_ms": None, "outcome": "no_evidence"}

    pre_samples = [s for s in samples if float(s.get("t_ms", 0)) <= interrupt_t_ms]
    post_samples = [s for s in samples if float(s.get("t_ms", 0)) > interrupt_t_ms]
    if not post_samples:
        return {"recovered": False, "recovery_time_ms": None, "outcome": "no_evidence"}

    baseline_frames = pre_samples[-1].get("rVFCFrameCount", 0) if pre_samples else 0
    baseline_ct = float(pre_samples[-1].get("currentTime", 0.0)) if pre_samples else 0.0

    # Look for a stall/freeze gap or direct post-restart frame advancement
    saw_freeze_or_wait = False
    prev_frames = baseline_frames
    prev_ct = baseline_ct
    for s in post_samples:
        t = float(s.get("t_ms", 0))
        frames = int(s.get("rVFCFrameCount", 0) or 0)
        ct = float(s.get("currentTime", 0.0) or 0.0)
        if frames == prev_frames and ct == prev_ct:
            saw_freeze_or_wait = True
        elif (frames > prev_frames or ct > prev_ct) and (saw_freeze_or_wait or t - interrupt_t_ms >= 1500.0):
            elapsed = round(t - interrupt_t_ms, 2)
            if elapsed <= recovery_timeout_ms:
                return {"recovered": True, "recovery_time_ms": elapsed, "outcome": "recovered"}
            return {"recovered": False, "recovery_time_ms": None, "outcome": "timeout"}
        prev_frames = frames
        prev_ct = ct

    return {"recovered": False, "recovery_time_ms": None, "outcome": "timeout"}


def compute_ux07_interruptions(interruption_events: list[dict[str, Any]]) -> dict[str, Any]:
    """Count genuine playback interruptions across applicable stages (errors + publisher drops)."""
    return {
        "UX-07": {
            "name": "Playback Interruption Frequency",
            "value": len(interruption_events),
            "unit": "count",
            "quality": "direct",
            "status": "ok",
            "events": interruption_events,
        }
    }


def compute_phase6_recovery_metrics(
    scheduled_active_ms: float,
    buffering_intervals: list[tuple[float, float]],
    stall_intervals: list[tuple[float, float]],
    interruption_intervals: list[tuple[float, float]],
    recovery_times_ms: list[float | None],
    control_latencies_ms: list[float],
    interruption_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    impaired_ms = merge_intervals([*buffering_intervals, *stall_intervals, *interruption_intervals])
    stability = round((1.0 - min(1.0, impaired_ms / scheduled_active_ms)) * 100.0, 2) if scheduled_active_ms > 0 else None
    # UX-06 uses approximate 250ms currentTime polling, so UX-08 inherits approximate quality.
    stability_quality = "approximate"

    valid_rec = [r for r in recovery_times_ms if r is not None]
    rec_rate = round((len(valid_rec) / len(recovery_times_ms)) * 100.0, 2) if recovery_times_ms else None
    rec_avg = round(sum(valid_rec) / len(valid_rec), 2) if valid_rec else None
    ctrl_avg = round(sum(control_latencies_ms) / len(control_latencies_ms), 2) if control_latencies_ms else None
    int_count = len(interruption_events) if interruption_events is not None else len(interruption_intervals)

    return {
        "UX-06": {"name": "Playback Stall Frequency", "value": len(stall_intervals), "unit": "count", "quality": "approximate", "status": "ok"},
        "UX-07": {"name": "Playback Interruption Frequency", "value": int_count, "unit": "count", "quality": "direct", "status": "ok"},
        "UX-08": {"name": "Playback Stability", "value": stability, "unit": "%", "quality": stability_quality if stability is not None else "not_measured", "status": "ok" if stability is not None else "not_measured"},
        "UX-09": {"name": "Recovery Time", "value": rec_avg, "unit": "ms", "quality": "direct" if rec_avg is not None else "not_measured", "status": "ok" if rec_avg is not None else "not_measured"},
        "UX-10": {"name": "Recovery Success Rate", "value": rec_rate, "unit": "%", "quality": "direct" if rec_rate is not None else "not_measured", "status": "ok" if rec_rate is not None else "not_measured"},
        "UX-13": {"name": "Playback Control Responsiveness", "value": ctrl_avg, "unit": "ms", "quality": "direct" if ctrl_avg is not None else "not_measured", "status": "ok" if ctrl_avg is not None else "not_measured"},
    }


def _compute_impairment_delta(baseline: dict[str, Any], impaired: dict[str, Any]) -> dict[str, Any]:
    fps_delta = None
    if baseline.get("MQ-02") is not None and impaired.get("MQ-02") is not None:
        fps_delta = round(impaired["MQ-02"] - baseline["MQ-02"], 2)

    bitrate_delta = None
    if baseline.get("MQ-03") is not None and impaired.get("MQ-03") is not None:
        bitrate_delta = round(impaired["MQ-03"] - baseline["MQ-03"], 2)

    buf_freq_delta = None
    if baseline.get("UX-04") is not None and impaired.get("UX-04") is not None:
        buf_freq_delta = int(impaired["UX-04"]) - int(baseline["UX-04"])

    startup_ok = impaired.get("UX-02")
    startup_failed = startup_ok == 0.0
    startup_outcome = (
        "startup_failed_under_impairment"
        if startup_failed
        else ("started" if startup_ok == 100.0 else "unknown")
    )
    return {
        "limit_kbps": impaired.get("limit_kbps"),
        "startup_success": startup_ok,
        "startup_outcome": startup_outcome,
        "fps_delta": fps_delta,
        "bitrate_delta_kbps": bitrate_delta,
        "buffering_freq_delta": buf_freq_delta,
    }


def compute_network_adaptability(
    baseline: dict[str, Any],
    impaired: dict[str, Any],
    is_single_rendition: bool | None = None,
    playable_impaired: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute UX-12 comparing equivalent 1-viewer baseline vs. impaired playback response."""
    stress = _compute_impairment_delta(baseline, impaired)

    if is_single_rendition is True:
        scope = "single_rendition_impairment_response"
    else:
        scope = "full_val11" if stress["bitrate_delta_kbps"] is not None else "partial_val11_continuity_fps"

    if playable_impaired is not None:
        playable = _compute_impairment_delta(baseline, playable_impaired)
        primary = playable if playable["fps_delta"] is not None else stress
        measured = (
            playable["fps_delta"] is not None
            or stress["fps_delta"] is not None
            or stress["startup_outcome"] == "startup_failed_under_impairment"
        )
        val: dict[str, Any] = {
            "fps_delta": primary["fps_delta"],
            "bitrate_delta_kbps": primary["bitrate_delta_kbps"],
            "buffering_freq_delta": primary["buffering_freq_delta"],
            "startup_outcome": stress["startup_outcome"],
            "stress_boundary": stress,
            "playable_response": playable,
            "scope": scope,
        }
    else:
        measured = (
            stress["fps_delta"] is not None
            or stress["startup_outcome"] == "startup_failed_under_impairment"
        )
        val = {
            "fps_delta": stress["fps_delta"],
            "bitrate_delta_kbps": stress["bitrate_delta_kbps"],
            "buffering_freq_delta": stress["buffering_freq_delta"],
            "scope": scope,
        }
        if stress["startup_outcome"] == "startup_failed_under_impairment":
            val["startup_outcome"] = stress["startup_outcome"]
            val["impaired_startup_success"] = 0.0

    return {
        "UX-12": {
            "name": "Network Adaptability",
            "value": val,
            "unit": "delta",
            "quality": "direct" if measured else "not_measured",
            "status": "ok" if measured else "not_measured",
        }
    }


def compute_ux16_concurrent_viewers(per_viewer_metrics: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Aggregate UX-16 from independent per-viewer UX/MQ observations."""
    launched = len(per_viewer_metrics)
    if launched == 0:
        return {"UX-16": {"name": "Concurrent Viewer Performance", "value": None, "unit": "vector", "quality": "not_measured", "status": "not_measured"}}

    started = sum(1 for v in per_viewer_metrics.values() if v.get("startup_success"))
    valid = [vid for vid, v in per_viewer_metrics.items() if v.get("startup_success") and v.get("fps") is not None]
    fps_vals = [per_viewer_metrics[vid]["fps"] for vid in valid]
    worst_vid = min(valid, key=lambda vid: per_viewer_metrics[vid]["fps"]) if valid else None

    return {
        "UX-16": {
            "name": "Concurrent Viewer Performance",
            "value": {
                "viewers_launched": launched,
                "viewers_started": started,
                "valid_viewers": len(valid),
                "avg_fps": round(sum(fps_vals) / len(fps_vals), 2) if fps_vals else None,
                "worst_viewer_id": worst_vid,
                "per_viewer": per_viewer_metrics,
            },
            "unit": "vector",
            "quality": "direct" if valid else "not_measured",
            "status": "ok" if len(valid) == launched else ("invalid" if started == 0 else "ok"),
        }
    }
