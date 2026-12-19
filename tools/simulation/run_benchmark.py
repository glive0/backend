"""Profile-driven benchmark runner for OpalLive (SRS & MediaMTX + Video.js)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time
from typing import Any
import urllib.request

SIM_ROOT = Path(__file__).resolve().parent
PUB_ROOT = SIM_ROOT / "publisher"
E2E_ROOT = SIM_ROOT / "e2e"
PYTHON = str(E2E_ROOT / ".venv" / "Scripts" / "python.exe")

for p in (
    PUB_ROOT,
    E2E_ROOT / "collectors",
    E2E_ROOT / "media",
    E2E_ROOT / "metrics",
    E2E_ROOT / "reporting",
    E2E_ROOT / "resolver",
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from config_loader import ResolvedPublisherConfig, load_and_validate_config, parse_bitrate_kbps, parse_set_overrides  # noqa: E402
from ffmpeg_builder import ENCODER_MAP, _resolve_output_target  # noqa: E402
from marker_generator import _render_marker_strip, generate_sync_marker_fixture  # noqa: E402
from media_collector import inspect_hls_stream  # noqa: E402
from media_resolver import resolve_media_source  # noqa: E402
from path_registry import _get_mediamtx_credentials, get_path_spec  # noqa: E402
from result_builder import build_run_report  # noqa: E402
from scoring import evaluate_run_score  # noqa: E402

PROTOCOL_LABELS = {
    "rtmp": ("RTMP", "SRS"),
    "rtmps": ("RTMPS", "SRS"),
    "srt": ("SRT", "SRS"),
    "rtsp": ("RTSP", "MediaMTX"),
    "rtsps": ("RTSPS", "MediaMTX"),
    "whip": ("WHIP (HLS)", "MediaMTX"),
    "whip_whep": ("WHIP (WHEP)", "MediaMTX"),
}


def build_marker_publish_command(
    resolved: ResolvedPublisherConfig,
    source_path: Path,
    duration_sec: int,
) -> list[str]:
    """Build profile-accurate FFmpeg command with live wall-clock marker overlay."""
    pub = resolved.raw["publisher"]
    vid = pub["video"]
    aud = pub["audio"]
    proto = pub["transport"]["protocol"]
    exe = resolved.raw["execution"]

    fps = int(vid["fps"])
    gop = fps * int(vid["gop_seconds"])
    b_frames = int(vid.get("b_frames", 0))
    pix_fmt = str(vid.get("pixel_format", "yuv420p"))
    v_codec = ENCODER_MAP[(vid["codec"], vid["encoder"])]
    v_kbps = parse_bitrate_kbps(vid["bitrate"])
    a_kbps = parse_bitrate_kbps(aud["bitrate"])
    a_codec = "libopus" if aud["codec"] == "opus" else "aac"

    w, h = resolved.width, resolved.height
    if bool(vid["scaling"]):
        filter_complex = (
            f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[base];[base][1:v]overlay=0:0[v]"
        )
    else:
        filter_complex = "[0:v][1:v]overlay=0:0[v]"

    cmd: list[str] = [
        "ffmpeg", "-y", "-re", "-stream_loop", "-1", "-i", str(source_path),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "400x32", "-r", str(fps), "-i", "pipe:0",
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "0:a",
        "-t", str(duration_sec),
        "-c:v", v_codec,
    ]
    if vid["encoder"] == "software":
        cmd.extend(["-preset", "veryfast"])
        if b_frames == 0:
            cmd.extend(["-tune", "zerolatency"])
    if vid["codec"] == "h264":
        cmd.extend(["-profile:v", str(vid["profile"])])
    cmd.extend(["-pix_fmt", pix_fmt, "-bf", str(b_frames), "-r", str(fps), "-g", str(gop), "-keyint_min", str(gop)])
    if bool(exe.get("strict_gop", True)) and v_codec == "libx264":
        cmd.extend(["-sc_threshold", "0"])

    if vid["rate_control"] == "cbr":
        cmd.extend(["-b:v", f"{v_kbps}k", "-minrate", f"{v_kbps}k", "-maxrate", f"{v_kbps}k", "-bufsize", f"{v_kbps * 2}k"])
    else:
        cmd.extend(["-b:v", f"{v_kbps}k", "-maxrate", f"{int(round(v_kbps * 1.5))}k", "-bufsize", f"{v_kbps * 2}k"])

    cmd.extend(["-c:a", a_codec, "-b:a", f"{a_kbps}k", "-ar", str(int(aud["sample_rate"])), "-ac", str(int(aud["channels"]))])
    if a_codec == "aac" and aud.get("profile"):
        cmd.extend(["-profile:a", str(aud["profile"])])

    if proto in {"rtmps", "rtsps"}:
        cmd.extend(["-tls_verify", "0"])
    if proto in {"rtsp", "rtsps"}:
        cmd.extend(["-rtsp_transport", "tcp"])

    fmt, url = _resolve_output_target(resolved)
    cmd.extend(["-f", fmt, url])
    return cmd


def _feed_marker(proc: subprocess.Popen, fps: int, duration_sec: int) -> None:
    assert proc.stdin is not None
    start = time.monotonic()
    frame_idx = 0
    try:
        while time.monotonic() - start < duration_sec and proc.poll() is None:
            epoch_ms = int(time.time() * 1000)
            proc.stdin.write(_render_marker_strip(epoch_ms, flash=(frame_idx % fps < max(1, fps // 4))))
            proc.stdin.flush()
            frame_idx += 1
            sleep_s = (start + frame_idx / float(fps)) - time.monotonic()
            if sleep_s > 0:
                time.sleep(sleep_s)
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass


def _wait_srs_stream(name: str, timeout_s: int = 20) -> bool:
    for _ in range(timeout_s):
        try:
            data = json.loads(urllib.request.urlopen("http://127.0.0.1:1985/api/v1/streams/", timeout=3).read())
            if any(s.get("name") == name and s.get("publish", {}).get("active") for s in data.get("streams", [])):
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def _wait_hls_ready(hls_url: str, timeout_s: int = 25) -> bool:
    for _ in range(timeout_s):
        try:
            with urllib.request.urlopen(hls_url, timeout=3) as r:
                body = r.read().decode("utf-8", errors="ignore")
                if r.status == 200 and "#EXTM3U" in body and ("#EXTINF:" in body or "#EXT-X-STREAM-INF" in body):
                    return True
        except Exception:
            pass
        time.sleep(1)
    return False


def _wait_mediamtx_whep_ready(stream_key: str, timeout_s: int = 15) -> bool:
    """Poll MediaMTX API until rtc/<stream_key> is ready (no blind sleep)."""
    import base64
    user, pwd = _get_mediamtx_credentials()
    token = base64.b64encode(f"{user}:{pwd}".encode("utf-8")).decode("ascii")
    api_url = f"http://127.0.0.1:9997/v3/paths/get/rtc/{stream_key}"
    for _ in range(timeout_s * 2):
        try:
            req = urllib.request.Request(api_url, headers={"Authorization": f"Basic {token}"})
            with urllib.request.urlopen(req, timeout=2) as r:
                data = json.loads(r.read().decode("utf-8", errors="ignore"))
                if data.get("ready"):
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def _wait_backend_ready(backend: str, stream_key: str, url: str, playback_protocol: str, timeout_s: int = 25) -> bool:
    if playback_protocol == "whep":
        return _wait_mediamtx_whep_ready(stream_key, timeout_s=min(timeout_s, 15))
    if backend == "srs" and not _wait_srs_stream(stream_key, timeout_s):
        return False
    return _wait_hls_ready(url, timeout_s)


def _percentile(sorted_vals: list[float], p: float) -> float | None:
    if not sorted_vals:
        return None
    idx = min(len(sorted_vals) - 1, max(0, int(round((p / 100.0) * (len(sorted_vals) - 1)))))
    return round(float(sorted_vals[idx]), 2)


def _probe_source_dims_fps(source_path: Path) -> tuple[str | None, float | None]:
    """Probe source fixture resolution and FPS via ffprobe."""
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate",
        "-of", "json", str(source_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return None, None
    try:
        streams = json.loads(res.stdout).get("streams", [])
        if not streams:
            return None, None
        s = streams[0]
        res_str = f"{s['width']}x{s['height']}" if "width" in s and "height" in s else None
        num, _, den = str(s.get("r_frame_rate", "0/1")).partition("/")
        fps_val = round(float(num) / float(den or 1), 2) if float(den or 1) > 0 else None
        return res_str, fps_val
    except Exception:
        return None, None


def _classify_fixture_fidelity(
    source_res: str | None,
    target_w: int,
    target_h: int,
    source_fps: float | None,
    target_fps: int,
) -> str:
    """Distinguish native source benchmarks from upscaled encoder/scaling benchmarks."""
    if source_res and "x" in source_res:
        sw, sh = map(int, source_res.split("x", 1))
        if max(sw, sh) < max(target_w, target_h):
            return "upscaled_encoder_benchmark"
    if source_fps is not None and target_fps >= 50 and source_fps < 50:
        return "duplicated_fps_encoder_benchmark"
    return "native_or_downscaled"


def format_markdown_row(protocol: str, summary: dict[str, Any]) -> str:
    """Format a single benchmark run into the confirmed standard Markdown table row."""
    path_name, server_name = PROTOCOL_LABELS[protocol]
    startup = f"{summary['1_startup_time_ms']:.1f} ms" if summary["1_startup_time_ms"] is not None else "—"
    success = f"{summary['2_playback_success_rate_pct']:.1f}%" if summary["2_playback_success_rate_pct"] is not None else "—"

    g2g_p50 = summary.get("3_glass_to_glass_p50_ms") or summary["3_glass_to_glass_latency_ms"]
    srv = summary.get("3a_residual_publish_delay_ms") or summary.get("3a_server_upstream_delay_ms")
    ply = summary.get("3b_player_delay_ms")
    if g2g_p50 is None:
        g2g_cell = "—"
    elif srv is not None and ply is not None:
        g2g_cell = f"{g2g_p50 / 1000.0:.1f} ({srv / 1000.0:.1f} + {ply / 1000.0:.1f})"
    else:
        g2g_cell = f"{g2g_p50 / 1000.0:.1f} (N/A)"

    rebuf_pct = f"{summary['4_rebuffering_ratio_pct']:.1f}%" if summary["4_rebuffering_ratio_pct"] is not None else "—"
    rebuf_cnt = str(summary["5_rebuffering_count"]) if summary["5_rebuffering_count"] is not None else "—"
    cont = f"{summary['6_playback_continuity_pct']:.1f}%" if summary["6_playback_continuity_pct"] is not None else "—"
    drop = f"{summary['7_dropped_frame_ratio_pct']:.1f}%" if summary["7_dropped_frame_ratio_pct"] is not None else "—"
    freeze = f"{summary['8_video_freeze_duration_ms']:.1f} ms" if summary["8_video_freeze_duration_ms"] is not None else "—"
    av_sync = f"{summary['9_av_sync_ms']:.1f} ms" if summary["9_av_sync_ms"] is not None else "—"
    rec = f"{summary['10_recovery_time_ms']:.1f} ms" if summary["10_recovery_time_ms"] is not None else "—"

    targets = summary.get("targets_met_label", "—")
    return (
        f"| **{path_name}** | {server_name} | {startup} | {success} | {g2g_cell} | "
        f"{rebuf_pct} | {rebuf_cnt} | {cont} | {drop} | {freeze} | {av_sync} | {rec} | "
        f"{targets} | **{summary['score']:.1f}** | **{summary['grade']}** |"
    )


def run_benchmark(
    profile_name: str,
    protocol: str,
    duration_s: int = 60,
    with_recovery: bool = False,
    outage_s: int | None = None,
    player_url: str = "http://127.0.0.1:5173/",
    extra_sets: list[str] | None = None,
    out_root: Path | None = None,
) -> dict[str, Any]:
    """Execute steady-state (and optional outage recovery) benchmark for one profile + path."""
    proto = "whip" if protocol == "whip_whep" else protocol
    path_slug = "whip_whep" if protocol == "whip_whep" else f"{proto}_hls"
    profile_path = PUB_ROOT / "configs" / "profiles" / f"{profile_name}.yaml"
    if not profile_path.exists():
        raise FileNotFoundError(f"Profile not found: {profile_path}")

    sets = [f"transport.protocol={proto}", f"execution.path_slug={path_slug}", *(extra_sets or [])]
    overrides = parse_set_overrides(sets)
    resolved = load_and_validate_config(scenario_path=profile_path, overrides=overrides)
    spec = get_path_spec(resolved.path_slug)

    stream_key = f"bench_{profile_name}_{protocol}"
    resolved.raw["execution"]["stream_key"] = stream_key
    playback_url = spec.stream_url(stream_key)

    media_path = resolve_media_source(resolved.raw, resolved.width, resolved.height)
    src_res, src_fps = _probe_source_dims_fps(media_path)
    target_fps = int(resolved.raw["publisher"]["video"]["fps"])
    fixture_fidelity = _classify_fixture_fidelity(src_res, resolved.width, resolved.height, src_fps, target_fps)

    sync_fixture = E2E_ROOT / "media" / "derived" / f"{media_path.stem}_sync_marker.mkv"
    if not sync_fixture.exists():
        generate_sync_marker_fixture(media_path, sync_fixture, duration_sec=max(30, duration_s + 14))

    run_dir = (out_root or (SIM_ROOT / "runs")) / f"{profile_name}_{protocol}"
    (run_dir / "raw" / "player").mkdir(parents=True, exist_ok=True)
    (run_dir / "raw" / "media").mkdir(parents=True, exist_ok=True)

    pub_dur = duration_s + 16
    cmd = build_marker_publish_command(resolved, sync_fixture, duration_sec=pub_dur)
    pub = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    feeder = threading.Thread(target=_feed_marker, args=(pub, int(resolved.raw["publisher"]["video"]["fps"]), pub_dur), daemon=True)
    feeder.start()
    try:
        if not _wait_backend_ready(spec.readiness_backend, stream_key, playback_url, spec.playback_protocol, 25):
            raise RuntimeError(f"Stream {playback_url} did not become ready on {spec.readiness_backend}")

        viewer_out = run_dir / "raw" / "player" / "viewer_1.json"
        v_proc = subprocess.run([
            PYTHON, str(E2E_ROOT / "player" / "browser_driver.py"),
            "--player-url", player_url,
            "--protocol", spec.playback_protocol,
            "--engine", spec.player_engine,
            "--stream-url", playback_url,
            "--duration", str(duration_s),
            "--out", str(viewer_out),
        ], check=False)
        if v_proc.returncode != 0:
            raise RuntimeError(f"browser_driver failed with {v_proc.returncode}")

        probe = inspect_hls_stream(playback_url, run_dir / "raw" / "media") if spec.playback_protocol == "hls" else None
    finally:
        pub.terminate()
        try:
            pub.wait(timeout=5)
        except Exception:
            pub.kill()

    rec_times: list[float] = []
    buffer_absorbed_outage = False
    outage_used: int | None = None
    if with_recovery:
        outage = outage_s if outage_s is not None else (18 if spec.playback_protocol == "hls" else 4)
        outage_used = outage
        rec_key = f"{stream_key}_rec"
        rec_url = spec.stream_url(rec_key)
        rec_dir = run_dir / "recovery"
        (rec_dir / "raw" / "player").mkdir(parents=True, exist_ok=True)
        rec_viewer_out = rec_dir / "raw" / "player" / "viewer_1.json"

        pub_cmd_base = [
            PYTHON, str(PUB_ROOT / "publish.py"),
            "--profile", profile_name,
            "--set", f"transport.protocol={proto}",
            "--set", f"execution.path_slug={path_slug}",
            "--set", f"execution.stream_key={rec_key}",
            "--set", "execution.duration_seconds=45",
        ]
        pub1 = subprocess.Popen(pub_cmd_base, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pub2 = None
        try:
            if not _wait_backend_ready(spec.readiness_backend, rec_key, rec_url, spec.playback_protocol, 25):
                raise RuntimeError("Recovery stream 1 did not become ready")
            v_rec = subprocess.Popen([
                PYTHON, str(E2E_ROOT / "player" / "browser_driver.py"),
                "--player-url", player_url,
                "--protocol", spec.playback_protocol,
                "--engine", spec.player_engine,
                "--stream-url", rec_url,
                "--duration", str(12 + outage + 12),
                "--out", str(rec_viewer_out),
            ])
            time.sleep(8)
            pub1.terminate()
            pub1.wait(timeout=5)
            time.sleep(outage)
            pub2 = subprocess.Popen(pub_cmd_base, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            _wait_backend_ready(spec.readiness_backend, rec_key, rec_url, spec.playback_protocol, 20)
            v_rec.wait(timeout=45)
        finally:
            for p in (pub1, pub2):
                if p is not None and p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(timeout=5)
                    except Exception:
                        p.kill()

        rec_tel = json.loads(rec_viewer_out.read_text(encoding="utf-8-sig")).get("telemetry", {})
        rec_times = [float(e["duration_ms"]) for e in rec_tel.get("buffering_events", []) if e.get("duration_ms") is not None]
        if not rec_times:
            stalls = rec_tel.get("stall_intervals", [])
            rec_times = [float(s[1]) - float(s[0]) for s in stalls if len(s) == 2]
        if not rec_times:
            buffer_absorbed_outage = True

    report = build_run_report(
        run_dir,
        media_probe=probe,
        scheduled_active_ms=float(duration_s * 1000),
        recovery_times_ms=rec_times,
    )
    ux = report["ux_metrics"]
    mq = report["media_quality_metrics"]
    raw_tel = json.loads((run_dir / "raw" / "player" / "viewer_1.json").read_text(encoding="utf-8-sig"))["telemetry"]

    buf_dur_ms = ux["UX-05"]["value"] or 0.0
    rebuffering_ratio = round((buf_dur_ms / float(duration_s * 1000)) * 100.0, 2)
    stall_intervals = raw_tel.get("stall_intervals", [])
    freeze_ms = round(sum(max(0.0, float(s[1]) - float(s[0])) for s in stall_intervals), 2)
    if freeze_ms == 0.0 and buf_dur_ms > 0.0:
        freeze_ms = buf_dur_ms

    hp = raw_tel.get("hls_paired_samples") or []
    srv_ms = round(statistics.median(x["est_upstream_delay_ms"] for x in hp), 2) if hp else None
    ply_ms = round(statistics.median(x["hls_latency_s"] * 1000.0 for x in hp), 2) if hp else None
    g2g_sorted = sorted(float(v) for v in (raw_tel.get("g2g_samples_ms") or []))
    g2g_p50_ms = _percentile(g2g_sorted, 50)
    g2g_p95_ms = _percentile(g2g_sorted, 95)
    g2g_for_scoring = g2g_p50_ms if g2g_p50_ms is not None else ux["UX-03"]["value"]

    rates = [x["playback_rate"] for x in hp if x.get("playback_rate") is not None]
    bufs = [x["forward_buffer_s"] for x in hp if x.get("forward_buffer_s") is not None]
    audio_codec_label = (
        "Opus -> AAC-LC" if protocol == "whip"
        else ("Opus" if protocol == "whip_whep" else "AAC-LC")
    )

    score_doc = evaluate_run_score(
        {
            "startup_time_ms": ux["UX-01"]["value"],
            "playback_success_rate_pct": ux["UX-02"]["value"],
            "glass_to_glass_latency_ms": g2g_for_scoring,
            "rebuffering_ratio_pct": rebuffering_ratio,
            "rebuffering_count": ux["UX-04"]["value"],
            "playback_continuity_pct": ux["UX-08"]["value"],
            "dropped_frame_ratio_pct": mq["MQ-04"]["value"],
            "video_freeze_duration_ms": freeze_ms,
            "av_sync_ms": ux["UX-11"]["value"],
            "recovery_time_ms": ux["UX-09"]["value"],
        },
        delivery_mode=spec.playback_protocol,
        observed_duration_s=float(duration_s),
    )

    summary = {
        "profile": profile_name,
        "protocol": protocol,
        "path_group": spec.path_group,
        "audio_codec_path": audio_codec_label,
        "playback_url": playback_url,
        "resolution": f"{resolved.width}x{resolved.height}",
        "fps": target_fps,
        "source_media": str(media_path),
        "source_resolution": src_res,
        "source_fps": src_fps,
        "fixture_fidelity": fixture_fidelity,
        "observed_duration_s": duration_s,
        "1_startup_time_ms": ux["UX-01"]["value"],
        "2_playback_success_rate_pct": ux["UX-02"]["value"],
        "3_glass_to_glass_latency_ms": ux["UX-03"]["value"],
        "3_glass_to_glass_p50_ms": g2g_p50_ms,
        "3_glass_to_glass_p95_ms": g2g_p95_ms,
        "3_g2g_sample_count": len(g2g_sorted),
        "3_hls_paired_sample_count": len(hp),
        "3a_residual_publish_delay_ms": srv_ms,
        "3a_server_upstream_delay_ms": srv_ms,
        "3b_player_delay_ms": ply_ms,
        "playback_rate_max": max(rates) if rates else None,
        "forward_buffer_median_s": round(statistics.median(bufs), 3) if bufs else None,
        "4_rebuffering_ratio_pct": rebuffering_ratio,
        "5_rebuffering_count": ux["UX-04"]["value"],
        "5_rebuffering_normalization": score_doc["normalized_metrics"].get("rebuffering_count"),
        "6_playback_continuity_pct": ux["UX-08"]["value"],
        "7_dropped_frame_ratio_pct": mq["MQ-04"]["value"],
        "8_video_freeze_duration_ms": freeze_ms,
        "9_av_sync_ms": ux["UX-11"]["value"],
        "10_recovery_time_ms": ux["UX-09"]["value"],
        "recovery_tested": with_recovery,
        "recovery_outage_s": outage_used,
        "recovery_triggered": bool(rec_times),
        "buffer_absorbed_outage": buffer_absorbed_outage,
        "targets_met": score_doc["targets_met"],
        "targets_total": score_doc["targets_total"],
        "targets_met_label": score_doc["targets_met_label"],
        "missed_targets": score_doc["missed_targets"],
        "score": score_doc["overall_score"],
        "grade": score_doc["grade"],
        "applicable_weight_pct": score_doc["applicable_weight_pct"],
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run profile-driven OpalLive benchmarks.")
    parser.add_argument("--profile", default="default_720p30")
    parser.add_argument("--protocol", default="rtmp", choices=list(PROTOCOL_LABELS))
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--with-recovery", action="store_true")
    parser.add_argument("--outage-seconds", type=int, default=None)
    parser.add_argument("--set", dest="sets", action="append", default=[])
    args = parser.parse_args()

    summary = run_benchmark(
        profile_name=args.profile,
        protocol=args.protocol,
        duration_s=args.duration,
        with_recovery=args.with_recovery,
        outage_s=args.outage_seconds,
        extra_sets=args.sets,
    )
    print(format_markdown_row(args.protocol, summary))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
