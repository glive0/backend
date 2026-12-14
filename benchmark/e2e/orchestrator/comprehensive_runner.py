"""Comprehensive 6-stage isolated E2E runner supporting all 9 pipeline paths (Paths A-E) and 23 metrics.

Stage isolation design:
  Stage 1: Clean 1-viewer uninterrupted baseline + HLS segment probe (when HLS)
  Stage 2: Derived marker G2G latency (UX-03) & A/V synchronization (UX-11)
  Stage 3: Controlled publisher disconnect/restart & viewer-side recovery (UX-07, UX-09, UX-10)
  Stage 4: Dedicated 1-viewer Pause/Play control responsiveness (UX-13)
  Stage 5: Simultaneous multi-viewer concurrency (UX-16)
  Stage 6: 1-viewer network impairment (600 kbps stress + 1500 kbps dynamic) vs Stage 1 baseline (UX-12)
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "collectors"))
sys.path.insert(0, str(E2E_ROOT / "media"))
sys.path.insert(0, str(E2E_ROOT / "metrics"))
sys.path.insert(0, str(E2E_ROOT / "orchestrator"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))
sys.path.insert(0, str(E2E_ROOT / "resolver"))

from marker_generator import generate_sync_marker_fixture  # noqa: E402
from media_collector import inspect_hls_stream  # noqa: E402
from media_quality_metrics import compute_phase1_mq_metrics  # noqa: E402
from mongo_sink import persist_run_from_dir  # noqa: E402
from path_registry import PathSpec, get_path_spec  # noqa: E402
from recovery_metrics import (  # noqa: E402
    compute_network_adaptability,
    compute_phase6_recovery_metrics,
    compute_ux07_interruptions,
    compute_ux16_concurrent_viewers,
    detect_viewer_recovery,
)
from result_builder import build_run_report  # noqa: E402
from rtsp_pull_controller import RtspPullController  # noqa: E402
from ux_metrics import compute_phase1_ux_metrics, compute_phase5_timing_metrics  # noqa: E402


def _wait_stream_ready(spec: PathSpec, stream_name: str, timeout_s: int = 25) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if spec.readiness_backend == "srs":
            try:
                data = json.loads(urllib.request.urlopen("http://127.0.0.1:1985/api/v1/streams/", timeout=2).read())
                for s in data.get("streams", []):
                    if s.get("name") == stream_name and s.get("publish", {}).get("active"):
                        if spec.playback_protocol == "hls":
                            try:
                                if urllib.request.urlopen(spec.stream_url(stream_name), timeout=2).status == 200:
                                    time.sleep(3.0)
                                    return True
                            except Exception:
                                pass
                        else:
                            return True
            except Exception:
                pass
        else:
            # MediaMTX WHEP/RTSP readiness: allow brief publish settle
            time.sleep(2.0)
            return True
        time.sleep(0.5)
    return False


def _start_opus_to_aac_bridge(stream_key: str, duration_s: int) -> subprocess.Popen[bytes]:
    """Path C / Path E HLS transcode bridge: MediaMTX (Opus) -> FFmpeg (-c:v copy, -c:a aac) -> SRS RTMP."""
    cmd = [
        "ffmpeg", "-y",
        "-i", f"rtsp://127.0.0.1:8554/live/{stream_key}",
        "-t", str(duration_s),
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "128k",
        "-f", "flv", f"rtmp://127.0.0.1:1935/live/{stream_key}",
    ]
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _start_ffmpeg_pub(
    spec: PathSpec,
    media_path: Path,
    stream_key: str,
    duration_s: int,
    uplink_cap_kbps: int | None = None,
) -> tuple[subprocess.Popen[bytes], subprocess.Popen[bytes] | None, RtspPullController | None]:
    audio_codec = "libopus" if spec.ingest_protocol == "whip" else "aac"
    rate_args = ["-maxrate", f"{uplink_cap_kbps}k", "-bufsize", f"{uplink_cap_kbps * 2}k"] if uplink_cap_kbps else []
    tls_args = ["-tls_verify", "0"] if spec.ingest_protocol in {"rtmps", "rtsps"} else []
    pull_ctrl: RtspPullController | None = None
    if spec.path_group == "Path B":
        pull_ctrl = RtspPullController(grace_period_sec=2.0)
        pull_ctrl.viewer_joined("viewer_1", time.monotonic())
    cmd = [
        "ffmpeg", "-y", "-re", "-stream_loop", "-1", "-i", str(media_path),
        "-t", str(duration_s),
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency", "-g", "30",
        *rate_args,
        "-c:a", audio_codec, "-b:a", "128k",
        *tls_args,
        "-f", spec.ffmpeg_format, spec.ingest_url(stream_key),
    ]
    pub = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bridge: subprocess.Popen[bytes] | None = None
    if spec.ingest_protocol == "whip" and spec.playback_protocol == "hls":
        time.sleep(2.0)
        bridge = _start_opus_to_aac_bridge(stream_key, duration_s)
    return pub, bridge, pull_ctrl


def _run_viewer(
    py_exe: str,
    spec: PathSpec,
    player_url: str,
    stream_url: str,
    duration_s: int,
    out_json: Path,
    test_controls: bool = False,
) -> subprocess.Popen[bytes]:
    cmd = [
        py_exe, str(E2E_ROOT / "player" / "browser_driver.py"),
        "--player-url", player_url,
        "--protocol", spec.playback_protocol,
        "--engine", spec.player_engine,
        "--stream-url", stream_url,
        "--duration", str(duration_s),
        "--out", str(out_json),
    ]
    if test_controls:
        cmd.append("--test-controls")
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _load_telemetry(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8-sig")).get("telemetry", {})


def _stop_proc(
    proc: subprocess.Popen[bytes] | tuple[subprocess.Popen[bytes], subprocess.Popen[bytes] | None, RtspPullController | None] | None,
) -> None:
    if proc is None:
        return
    if isinstance(proc, tuple):
        pub, bridge, pull_ctrl = proc
        if pull_ctrl is not None:
            now = time.monotonic()
            pull_ctrl.viewer_left("viewer_1", now)
            pull_ctrl.tick(now + pull_ctrl.grace_period_sec + 0.1)
        _stop_proc(bridge)
        _stop_proc(pub)
        return
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def run_comprehensive_pipeline(
    run_dir: Path,
    media_path: Path,
    path_slug: str = "rtmp_hls",
    player_url: str = "http://127.0.0.1:5173/",
    duration: int = 12,
    stage1_duration: int | None = None,
    concurrent_viewers: int = 2,
    impairment_kbps: int = 600,
    playable_impairment_kbps: int = 1500,
    uplink_cap_kbps: int | None = None,
    sweep_id: str | None = None,
    master_tracker_id: str | None = None,
    benchmark_set_id: str | None = None,
    trial_id: str | None = None,
    attempt_number: int = 1,
    retry_of_run_id: str | None = None,
    var_id: str | None = None,
    var_value: Any = None,
) -> dict[str, Any]:
    py_exe = sys.executable
    spec = get_path_spec(path_slug)
    s1_dur = stage1_duration if stage1_duration is not None else duration
    raw_player = run_dir / "raw" / "player"
    raw_player.mkdir(parents=True, exist_ok=True)

    stage_summaries: dict[str, Any] = {}
    extra_ux: dict[str, Any] = {}

    # Stage 1: Clean 1-viewer uninterrupted baseline
    print(f"[Stage 1/6] ({path_slug}) Clean 1-viewer baseline ({s1_dur}s)...")
    s1_key = f"comp_{path_slug}_base"
    pub1 = _start_ffmpeg_pub(spec, media_path, s1_key, s1_dur + 18, uplink_cap_kbps=uplink_cap_kbps)
    _wait_stream_ready(spec, s1_key, timeout_s=25)
    v1_path = raw_player / "viewer_1.json"
    v1 = _run_viewer(py_exe, spec, player_url, spec.stream_url(s1_key), s1_dur, v1_path)
    time.sleep(min(8, max(4, s1_dur // 2)))
    media_probe = inspect_hls_stream(spec.stream_url(s1_key), run_dir / "raw" / "media") if spec.playback_protocol == "hls" else None
    v1.wait()
    _stop_proc(pub1)

    t1 = _load_telemetry(v1_path)
    ux1 = compute_phase1_ux_metrics(t1)
    mq1 = compute_phase1_mq_metrics(t1)
    stage_summaries["stage_1_baseline"] = {
        "viewer_count": 1,
        "interventions": "none",
        "startup_time_ms": ux1["UX-01"]["value"],
        "startup_success": ux1["UX-02"]["value"],
        "buffering_freq": ux1["UX-04"]["value"],
        "buffering_duration_ms": ux1["UX-05"]["value"],
        "fps": mq1["MQ-02"]["value"],
        "drop_rate_pct": mq1["MQ-04"]["value"],
        "hls_bitrate_kbps": (media_probe or {}).get("hls_bitrate_kbps"),
        "media_probe_ok": bool((media_probe or {}).get("ok")),
    }

    # Stage 2: Derived Marker G2G Latency (UX-03) & A/V Sync (UX-11)
    print(f"[Stage 2/6] ({path_slug}) Marker G2G latency & A/V sync...")
    derived_fixture = E2E_ROOT.parent / "media" / "derived" / "Media-01_sync_marker.mkv"
    if not derived_fixture.exists():
        generate_sync_marker_fixture(media_path, derived_fixture, duration_sec=max(20, duration + 10))
    s2_key = f"comp_{path_slug}_marker"
    audio_codec = "libopus" if spec.ingest_protocol == "whip" else "aac"
    marker_proc = subprocess.Popen(
        [
            py_exe, str(E2E_ROOT / "media" / "marker_generator.py"),
            str(derived_fixture), spec.ingest_url(s2_key), str(duration + 14),
            spec.ffmpeg_format, audio_codec,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    marker_bridge: subprocess.Popen[bytes] | None = None
    if spec.ingest_protocol == "whip" and spec.playback_protocol == "hls":
        time.sleep(2.0)
        marker_bridge = _start_opus_to_aac_bridge(s2_key, duration + 14)
    marker_pub: Any = (marker_proc, marker_bridge, None)
    _wait_stream_ready(spec, s2_key, timeout_s=25)
    vm_path = raw_player / "viewer_marker.json"
    vm = _run_viewer(py_exe, spec, player_url, spec.stream_url(s2_key), duration, vm_path)
    vm.wait()
    _stop_proc(marker_pub)

    tm = _load_telemetry(vm_path)
    timing = compute_phase5_timing_metrics(tm)
    extra_ux["UX-03"] = timing["UX-03"]
    extra_ux["UX-11"] = timing["UX-11"]
    stage_summaries["stage_2_marker_sync"] = {
        "derived_fixture": derived_fixture.name,
        "g2g_latency_ms": timing["UX-03"]["value"],
        "av_sync_offset_ms": timing["UX-11"]["value"],
        "g2g_samples_count": len(tm.get("g2g_samples_ms", [])),
        "av_sync_samples_count": len(tm.get("av_sync_samples_ms", [])),
    }

    # Stage 3: Controlled Interruption & Viewer Recovery (UX-07, UX-09, UX-10)
    print(f"[Stage 3/6] ({path_slug}) Controlled disconnect/restart & viewer recovery...")
    s3_key = f"comp_{path_slug}_rec"
    pub3a = _start_ffmpeg_pub(spec, media_path, s3_key, 25)
    _wait_stream_ready(spec, s3_key, timeout_s=20)
    vr_path = raw_player / "viewer_recovery.json"
    viewer_start_mono = time.monotonic()
    vr = _run_viewer(py_exe, spec, player_url, spec.stream_url(s3_key), 22, vr_path)
    time.sleep(6.0)
    interrupt_t_ms = (time.monotonic() - viewer_start_mono) * 1000.0
    _stop_proc(pub3a)
    time.sleep(2.0)
    pub3b = _start_ffmpeg_pub(spec, media_path, s3_key, 18)
    _wait_stream_ready(spec, s3_key, timeout_s=15)
    vr.wait()
    _stop_proc(pub3b)

    tr = _load_telemetry(vr_path)
    rec_result = detect_viewer_recovery(tr, interrupt_t_ms=interrupt_t_ms, recovery_timeout_ms=15000.0)
    recovery_times = [rec_result["recovery_time_ms"]] if rec_result["recovered"] else [None]
    interruption_events = [{
        "t_ms": interrupt_t_ms,
        "end_ms": interrupt_t_ms + (rec_result["recovery_time_ms"] or 2000.0),
        "type": "controlled_disconnect",
        "recovered": rec_result["recovered"],
    }]
    ux07_res = compute_ux07_interruptions(interruption_events)
    rec_metrics = compute_phase6_recovery_metrics(
        scheduled_active_ms=22000.0,
        buffering_intervals=[],
        stall_intervals=[],
        interruption_intervals=[(e["t_ms"], e["end_ms"]) for e in interruption_events],
        recovery_times_ms=recovery_times,
        control_latencies_ms=[],
        interruption_events=interruption_events,
    )
    extra_ux["UX-07"] = ux07_res["UX-07"]
    extra_ux["UX-09"] = rec_metrics["UX-09"]
    extra_ux["UX-10"] = rec_metrics["UX-10"]
    stage_summaries["stage_3_recovery"] = {
        "interrupt_t_ms": interrupt_t_ms,
        "recovery_outcome": rec_result["outcome"],
        "recovery_time_ms": rec_result["recovery_time_ms"],
        "interruption_count": ux07_res["UX-07"]["value"],
    }

    # Stage 4: Dedicated Playback Control Responsiveness (UX-13)
    print(f"[Stage 4/6] ({path_slug}) Dedicated Pause/Play control responsiveness...")
    s4_key = f"comp_{path_slug}_ctrl"
    pub4 = _start_ffmpeg_pub(spec, media_path, s4_key, duration + 14)
    _wait_stream_ready(spec, s4_key, timeout_s=20)
    vc_path = raw_player / "viewer_controls.json"
    vc = _run_viewer(py_exe, spec, player_url, spec.stream_url(s4_key), max(6, duration // 2), vc_path, test_controls=True)
    vc.wait()
    _stop_proc(pub4)

    tc = _load_telemetry(vc_path)
    ctrl_latencies = tc.get("control_latencies_ms", [])
    ux13_res = compute_phase6_recovery_metrics(
        scheduled_active_ms=float(max(6, duration // 2)) * 1000.0,
        buffering_intervals=[],
        stall_intervals=[],
        interruption_intervals=[],
        recovery_times_ms=[],
        control_latencies_ms=ctrl_latencies,
    )["UX-13"]
    extra_ux["UX-13"] = ux13_res
    stage_summaries["stage_4_controls"] = {"control_latencies_ms": ctrl_latencies, "ux13_value_ms": ux13_res["value"]}

    # Stage 5: Simultaneous Concurrent Viewers (UX-16)
    print(f"[Stage 5/6] ({path_slug}) Concurrent {concurrent_viewers}-viewer performance...")
    s5_key = f"comp_{path_slug}_conc"
    pub5 = _start_ffmpeg_pub(spec, media_path, s5_key, duration + 25)
    _wait_stream_ready(spec, s5_key, timeout_s=25)
    conc_procs: list[tuple[str, Path, subprocess.Popen[bytes]]] = []
    for idx in range(1, concurrent_viewers + 1):
        vp = raw_player / f"viewer_conc_{idx}.json"
        p = _run_viewer(py_exe, spec, player_url, spec.stream_url(s5_key), duration, vp)
        conc_procs.append((f"viewer_{idx}", vp, p))
    for _, _, p in conc_procs:
        try:
            p.wait(timeout=duration + 45)
        except subprocess.TimeoutExpired:
            _stop_proc(p)
    _stop_proc(pub5)

    per_viewer_metrics: dict[str, dict[str, Any]] = {}
    for vid, vp, _ in conc_procs:
        tv = _load_telemetry(vp)
        uxv = compute_phase1_ux_metrics(tv)
        mqv = compute_phase1_mq_metrics(tv)
        buf_iv = [(float(e["start_ms"]), float(e["end_ms"])) for e in tv.get("buffering_events", [])]
        rec_v = compute_phase6_recovery_metrics(
            scheduled_active_ms=float(duration) * 1000.0,
            buffering_intervals=buf_iv,
            stall_intervals=[tuple(map(float, s)) for s in tv.get("stall_intervals", [])],
            interruption_intervals=[],
            recovery_times_ms=[],
            control_latencies_ms=[],
        )
        per_viewer_metrics[vid] = {
            "startup_time_ms": uxv["UX-01"]["value"],
            "startup_success": uxv["UX-02"]["value"],
            "buffering_freq": uxv["UX-04"]["value"],
            "fps": mqv["MQ-02"]["value"],
            "drop_rate_pct": mqv["MQ-04"]["value"],
            "stability_pct": rec_v["UX-08"]["value"],
        }
    ux16_res = compute_ux16_concurrent_viewers(per_viewer_metrics)
    extra_ux["UX-16"] = ux16_res["UX-16"]
    stage_summaries["stage_5_concurrent"] = {"viewer_count": concurrent_viewers, "ux16_summary": ux16_res["UX-16"]["value"]}

    # Stage 6: Network Impairment (HLS proxy paths)
    impairment_cmp = None
    if spec.supports_hls_proxy:
        def _run_impairment_substage(kbps: int, stream_name: str, viewer_file: Path, media_out_dir: Path, dur_s: int) -> dict[str, Any]:
            proxy = subprocess.Popen(
                [py_exe, str(E2E_ROOT / "adapters" / "http_impairment_proxy.py"), "--port", "18080", "--upstream", "http://127.0.0.1:8080", "--kbps", str(kbps)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            pub = _start_ffmpeg_pub(spec, media_path, stream_name, dur_s + 18)
            _wait_stream_ready(spec, stream_name, timeout_s=20)
            vi = _run_viewer(py_exe, spec, player_url, f"http://127.0.0.1:18080/live/{stream_name}.m3u8", dur_s, viewer_file)
            time.sleep(max(8, dur_s // 2))
            probe = inspect_hls_stream(spec.stream_url(stream_name), media_out_dir)
            vi.wait()
            _stop_proc(pub)
            _stop_proc(proxy)
            ti = _load_telemetry(viewer_file)
            uxi = compute_phase1_ux_metrics(ti)
            mqi = compute_phase1_mq_metrics(ti)
            return {"limit_kbps": kbps, "UX-02": uxi["UX-02"]["value"], "MQ-02": mqi["MQ-02"]["value"], "MQ-03": (probe or {}).get("hls_bitrate_kbps"), "UX-04": uxi["UX-04"]["value"]}

        print(f"[Stage 6a/6] ({path_slug}) Stress-boundary impairment ({impairment_kbps} kbps)...")
        stress_cmp = _run_impairment_substage(impairment_kbps, f"comp_{path_slug}_imp", raw_player / "viewer_impaired.json", run_dir / "raw" / "media_imp", max(25, duration * 2))

        print(f"[Stage 6b/6] ({path_slug}) Dynamic impairment ({playable_impairment_kbps} kbps) + restore...")
        dyn_dur = max(26, duration * 2 + 2)
        proxy_dyn = subprocess.Popen(
            [py_exe, str(E2E_ROOT / "adapters" / "http_impairment_proxy.py"), "--port", "18080", "--upstream", "http://127.0.0.1:8080", "--kbps", "0"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        s6b_key = f"comp_{path_slug}_imp_play"
        pub6b = _start_ffmpeg_pub(spec, media_path, s6b_key, dyn_dur + 18)
        _wait_stream_ready(spec, s6b_key, timeout_s=20)
        vp_file = raw_player / "viewer_impaired_playable.json"
        v_start_mono = time.monotonic()
        vp = _run_viewer(py_exe, spec, player_url, f"http://127.0.0.1:18080/live/{s6b_key}.m3u8", dyn_dur, vp_file)
        time.sleep(8.0)
        impair_start_ms = (time.monotonic() - v_start_mono) * 1000.0
        try:
            urllib.request.urlopen(f"http://127.0.0.1:18080/_control/bandwidth?kbps={playable_impairment_kbps}", timeout=3).read()
        except Exception:
            pass
        time.sleep(5.0)
        probe_dyn = inspect_hls_stream(spec.stream_url(s6b_key), run_dir / "raw" / "media_imp_playable")
        time.sleep(5.0)
        restore_ms = (time.monotonic() - v_start_mono) * 1000.0
        try:
            urllib.request.urlopen("http://127.0.0.1:18080/_control/bandwidth?kbps=0", timeout=3).read()
        except Exception:
            pass
        vp.wait()
        _stop_proc(pub6b)
        _stop_proc(proxy_dyn)

        tp_full = _load_telemetry(vp_file)
        uxi_full = compute_phase1_ux_metrics(tp_full)
        imp_samples = [s for s in tp_full.get("samples", []) if impair_start_ms <= float(s.get("t_ms", 0)) <= restore_ms]
        imp_bufs = [e for e in tp_full.get("buffering_events", []) if float(e.get("end_ms", e.get("start_ms", 0))) >= impair_start_ms and float(e.get("start_ms", 0)) <= restore_ms]
        mqi_win = compute_phase1_mq_metrics({**tp_full, "samples": imp_samples if len(imp_samples) >= 2 else tp_full.get("samples", []), "buffering_events": imp_bufs, "paused_intervals": []})
        mqi_rec = compute_phase1_mq_metrics({**tp_full, "samples": [s for s in tp_full.get("samples", []) if float(s.get("t_ms", 0)) > restore_ms], "paused_intervals": []})
        playable_cmp = {
            "limit_kbps": playable_impairment_kbps,
            "UX-02": uxi_full["UX-02"]["value"],
            "MQ-02": mqi_win["MQ-02"]["value"],
            "MQ-03": (probe_dyn or {}).get("hls_bitrate_kbps"),
            "UX-04": len(imp_bufs) if uxi_full["UX-02"]["value"] == 100.0 else None,
            "impair_window_ms": [round(impair_start_ms, 1), round(restore_ms, 1)],
            "post_restore_fps": mqi_rec["MQ-02"]["value"],
        }
        baseline_cmp = {"UX-02": ux1["UX-02"]["value"], "MQ-02": mq1["MQ-02"]["value"], "MQ-03": (media_probe or {}).get("hls_bitrate_kbps"), "UX-04": ux1["UX-04"]["value"]}
        ux12_res = compute_network_adaptability(baseline_cmp, stress_cmp, is_single_rendition=True, playable_impaired=playable_cmp)
        extra_ux["UX-12"] = ux12_res["UX-12"]
        impairment_cmp = (baseline_cmp, playable_cmp)
        stage_summaries["stage_6_impairment"] = {"baseline_source": "stage_1_baseline", "baseline": baseline_cmp, "stress_boundary": stress_cmp, "playable_response": playable_cmp, "adaptability_result": ux12_res}
    else:
        extra_ux["UX-12"] = {"name": "Network Adaptability", "value": None, "unit": "delta", "quality": "not_measured", "status": "not_applicable" if not spec.supports_hls_proxy else "not_measured"}
        stage_summaries["stage_6_impairment"] = {"skipped": True, "reason": "whep_no_hls_proxy" if not spec.supports_hls_proxy else "uncapped"}

    variation_doc = {"var_id": var_id, "value": var_value} if var_id is not None else None
    summaries_doc: dict[str, Any] = {
        "path_slug": path_slug,
        "sweep_id": sweep_id,
        "master_tracker_id": master_tracker_id,
        "benchmark_set_id": benchmark_set_id,
        "trial_id": trial_id,
        "attempt_number": attempt_number,
        "retry_of_run_id": retry_of_run_id,
        "variation": variation_doc,
        "provenance_flags": {
            "is_derived_media": True,
            "derived_fixture_id": derived_fixture.name,
            "canonical_fixture_id": media_path.name,
        },
        "stage_summaries": stage_summaries,
        "evidence_summary": {
            "stages_completed": list(stage_summaries.keys()),
            "raw_player_files": sorted(p.name for p in raw_player.glob("*.json")),
        },
    }
    (run_dir / "stage_summaries.json").write_text(json.dumps(summaries_doc, indent=2), encoding="utf-8")

    build_run_report(
        run_dir,
        media_probe=media_probe,
        scheduled_active_ms=float(s1_dur) * 1000.0,
        recovery_times_ms=recovery_times,
        impairment_comparison=impairment_cmp,
        extra_ux=extra_ux,
    )
    persist_status = persist_run_from_dir(run_dir)
    print(f"Comprehensive 6-stage run ({path_slug}) persisted: {persist_status}")
    return persist_status


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute isolated 6-stage comprehensive run across Paths A-E.")
    parser.add_argument("--run-dir", type=Path, required=False)
    parser.add_argument("--ephemeral", action="store_true", help="Use temp dir and delete immediately after MongoDB verification.")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--path-slug", default="rtmp_hls")
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--player-url", default="http://127.0.0.1:5173/")
    parser.add_argument("--duration", type=int, default=12)
    parser.add_argument("--concurrent-viewers", type=int, default=2)
    parser.add_argument("--impairment-kbps", type=int, default=600)
    parser.add_argument("--playable-impairment-kbps", type=int, default=1500)
    parser.add_argument("--sweep-id", default=None)
    parser.add_argument("--master-tracker-id", default=None)
    parser.add_argument("--benchmark-set-id", default=None)
    parser.add_argument("--var-id", default=None)
    parser.add_argument("--var-value", default=None)
    args = parser.parse_args()

    if args.ephemeral or args.run_dir is None:
        rid = args.run_id or f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}_comprehensive_{args.path_slug}"
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / rid
            run_dir.mkdir(parents=True, exist_ok=True)
            status = run_comprehensive_pipeline(
                run_dir=run_dir,
                media_path=args.media,
                path_slug=args.path_slug,
                player_url=args.player_url,
                duration=args.duration,
                concurrent_viewers=args.concurrent_viewers,
                impairment_kbps=args.impairment_kbps,
                playable_impairment_kbps=args.playable_impairment_kbps,
                sweep_id=args.sweep_id,
                master_tracker_id=args.master_tracker_id,
                benchmark_set_id=args.benchmark_set_id,
                var_id=args.var_id,
                var_value=args.var_value,
            )
            return 0 if status.get("state") == "complete" else 1

    status = run_comprehensive_pipeline(
        run_dir=args.run_dir,
        media_path=args.media,
        path_slug=args.path_slug,
        player_url=args.player_url,
        duration=args.duration,
        concurrent_viewers=args.concurrent_viewers,
        impairment_kbps=args.impairment_kbps,
        playable_impairment_kbps=args.playable_impairment_kbps,
        sweep_id=args.sweep_id,
        master_tracker_id=args.master_tracker_id,
        benchmark_set_id=args.benchmark_set_id,
        var_id=args.var_id,
        var_value=args.var_value,
    )
    return 0 if status.get("state") == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
