"""Comprehensive 6-stage isolated E2E runner for RTMP -> SRS -> HLS (23 primary metrics).

Stage isolation design:
  Stage 1: Clean 1-viewer uninterrupted baseline + HLS segment probe
  Stage 2: Derived marker G2G latency (UX-03) & A/V synchronization (UX-11)
  Stage 3: Controlled publisher disconnect/restart & viewer-side recovery (UX-07, UX-09, UX-10)
  Stage 4: Dedicated 1-viewer Pause/Play control responsiveness (UX-13)
  Stage 5: Simultaneous multi-viewer concurrency (UX-16)
  Stage 6: 1-viewer HTTP network impairment (600 kbps) vs Stage 1 clean baseline (UX-12)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "collectors"))
sys.path.insert(0, str(E2E_ROOT / "media"))
sys.path.insert(0, str(E2E_ROOT / "metrics"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))

from marker_generator import generate_sync_marker_fixture, publish_marker_rtmp  # noqa: E402
from media_collector import inspect_hls_stream  # noqa: E402
from media_quality_metrics import compute_phase1_mq_metrics  # noqa: E402
from mongo_sink import persist_run_from_dir  # noqa: E402
from recovery_metrics import (  # noqa: E402
    compute_network_adaptability,
    compute_phase6_recovery_metrics,
    compute_ux07_interruptions,
    compute_ux16_concurrent_viewers,
    detect_viewer_recovery,
)
from result_builder import build_run_report  # noqa: E402
from ux_metrics import compute_phase1_ux_metrics, compute_phase5_timing_metrics  # noqa: E402


def _wait_srs_stream(stream_name: str, timeout_s: int = 25) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            data = json.loads(urllib.request.urlopen("http://localhost:1985/api/v1/streams/", timeout=2).read())
            for s in data.get("streams", []):
                if s.get("name") == stream_name and s.get("publish", {}).get("active"):
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def _start_ffmpeg_rtmp(media_path: Path, rtmp_url: str, duration_s: int) -> subprocess.Popen[bytes]:
    cmd = [
        "ffmpeg", "-y", "-re", "-stream_loop", "-1", "-i", str(media_path),
        "-t", str(duration_s),
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency", "-g", "30",
        "-c:a", "aac", "-b:a", "128k",
        "-f", "flv", rtmp_url,
    ]
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _run_viewer(
    py_exe: str,
    player_url: str,
    stream_url: str,
    duration_s: int,
    out_json: Path,
    test_controls: bool = False,
) -> subprocess.Popen[bytes]:
    cmd = [
        py_exe, str(E2E_ROOT / "player" / "browser_driver.py"),
        "--player-url", player_url,
        "--protocol", "hls",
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


def _stop_proc(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute isolated 6-stage comprehensive RTMP->HLS run.")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--player-url", default="http://localhost:5173")
    parser.add_argument("--duration", type=int, default=12)
    parser.add_argument("--concurrent-viewers", type=int, default=2)
    parser.add_argument("--impairment-kbps", type=int, default=600)
    parser.add_argument("--playable-impairment-kbps", type=int, default=1500)
    args = parser.parse_args()

    py_exe = sys.executable
    run_dir: Path = args.run_dir
    raw_player = run_dir / "raw" / "player"
    raw_player.mkdir(parents=True, exist_ok=True)

    stage_summaries: dict[str, Any] = {}
    extra_ux: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Stage 1: Clean 1-viewer uninterrupted baseline + HLS segment probe
    # ------------------------------------------------------------------
    print("[Stage 1/6] Clean 1-viewer baseline + HLS media inspection...")
    pub1 = _start_ffmpeg_rtmp(args.media, "rtmp://localhost:1935/live/comp_base", args.duration + 18)
    _wait_srs_stream("comp_base", timeout_s=25)
    v1_path = raw_player / "viewer_1.json"
    v1 = _run_viewer(py_exe, args.player_url, "http://localhost:8080/live/comp_base.m3u8", args.duration, v1_path)
    time.sleep(max(4, args.duration // 2))
    media_probe = inspect_hls_stream("http://localhost:8080/live/comp_base.m3u8", run_dir / "raw" / "media")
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

    # ------------------------------------------------------------------
    # Stage 2: Derived Marker G2G Latency (UX-03) & A/V Sync (UX-11)
    # ------------------------------------------------------------------
    print("[Stage 2/6] Marker G2G latency & A/V sync (derived fixture)...")
    derived_fixture = E2E_ROOT.parent / "media" / "derived" / "Media-01_sync_marker.mkv"
    if not derived_fixture.exists():
        generate_sync_marker_fixture(args.media, derived_fixture, duration_sec=max(20, args.duration + 10))
    marker_pub = subprocess.Popen(
        [py_exe, str(E2E_ROOT / "media" / "marker_generator.py"), str(derived_fixture), "rtmp://localhost:1935/live/comp_marker", str(args.duration + 14)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    _wait_srs_stream("comp_marker", timeout_s=25)
    vm_path = raw_player / "viewer_marker.json"
    vm = _run_viewer(py_exe, args.player_url, "http://localhost:8080/live/comp_marker.m3u8", args.duration, vm_path)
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

    # ------------------------------------------------------------------
    # Stage 3: Controlled Interruption & Viewer Recovery (UX-07, UX-09, UX-10)
    # ------------------------------------------------------------------
    print("[Stage 3/6] Controlled disconnect/restart & viewer-side recovery...")
    pub3a = _start_ffmpeg_rtmp(args.media, "rtmp://localhost:1935/live/comp_rec", 25)
    _wait_srs_stream("comp_rec", timeout_s=20)
    vr_path = raw_player / "viewer_recovery.json"
    viewer_start_mono = time.monotonic()
    vr = _run_viewer(py_exe, args.player_url, "http://localhost:8080/live/comp_rec.m3u8", 22, vr_path)
    time.sleep(6.0)
    interrupt_t_ms = (time.monotonic() - viewer_start_mono) * 1000.0
    _stop_proc(pub3a)
    time.sleep(2.0)
    pub3b = _start_ffmpeg_rtmp(args.media, "rtmp://localhost:1935/live/comp_rec", 18)
    _wait_srs_stream("comp_rec", timeout_s=15)
    vr.wait()
    _stop_proc(pub3b)

    tr = _load_telemetry(vr_path)
    rec_result = detect_viewer_recovery(tr, interrupt_t_ms=interrupt_t_ms, recovery_timeout_ms=15000.0)
    recovery_times = [rec_result["recovery_time_ms"]] if rec_result["recovered"] else [None]
    interruption_events = [
        {
            "t_ms": interrupt_t_ms,
            "end_ms": interrupt_t_ms + (rec_result["recovery_time_ms"] or 2000.0),
            "type": "controlled_disconnect",
            "recovered": rec_result["recovered"],
        }
    ]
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

    # ------------------------------------------------------------------
    # Stage 4: Dedicated Playback Control Responsiveness (UX-13)
    # ------------------------------------------------------------------
    print("[Stage 4/6] Dedicated Pause/Play control responsiveness...")
    pub4 = _start_ffmpeg_rtmp(args.media, "rtmp://localhost:1935/live/comp_ctrl", args.duration + 14)
    _wait_srs_stream("comp_ctrl", timeout_s=20)
    vc_path = raw_player / "viewer_controls.json"
    vc = _run_viewer(
        py_exe, args.player_url, "http://localhost:8080/live/comp_ctrl.m3u8",
        max(6, args.duration // 2), vc_path, test_controls=True,
    )
    vc.wait()
    _stop_proc(pub4)

    tc = _load_telemetry(vc_path)
    ctrl_latencies = tc.get("control_latencies_ms", [])
    ux13_res = compute_phase6_recovery_metrics(
        scheduled_active_ms=float(max(6, args.duration // 2)) * 1000.0,
        buffering_intervals=[],
        stall_intervals=[],
        interruption_intervals=[],
        recovery_times_ms=[],
        control_latencies_ms=ctrl_latencies,
    )["UX-13"]
    extra_ux["UX-13"] = ux13_res
    stage_summaries["stage_4_controls"] = {
        "control_latencies_ms": ctrl_latencies,
        "ux13_value_ms": ux13_res["value"],
    }

    # ------------------------------------------------------------------
    # Stage 5: Simultaneous Concurrent Viewers (UX-16)
    # ------------------------------------------------------------------
    print(f"[Stage 5/6] Concurrent {args.concurrent_viewers}-viewer performance...")
    pub5 = _start_ffmpeg_rtmp(args.media, "rtmp://localhost:1935/live/comp_conc", args.duration + 16)
    _wait_srs_stream("comp_conc", timeout_s=25)
    conc_procs: list[tuple[str, Path, subprocess.Popen[bytes]]] = []
    for idx in range(1, args.concurrent_viewers + 1):
        vp = raw_player / f"viewer_conc_{idx}.json"
        p = _run_viewer(py_exe, args.player_url, "http://localhost:8080/live/comp_conc.m3u8", args.duration, vp)
        conc_procs.append((f"viewer_{idx}", vp, p))
    for _, _, p in conc_procs:
        p.wait()
    _stop_proc(pub5)

    per_viewer_metrics: dict[str, dict[str, Any]] = {}
    for vid, vp, _ in conc_procs:
        tv = _load_telemetry(vp)
        uxv = compute_phase1_ux_metrics(tv)
        mqv = compute_phase1_mq_metrics(tv)
        buf_iv = [(float(e["start_ms"]), float(e["end_ms"])) for e in tv.get("buffering_events", [])]
        rec_v = compute_phase6_recovery_metrics(
            scheduled_active_ms=float(args.duration) * 1000.0,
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
    stage_summaries["stage_5_concurrent"] = {
        "viewer_count": args.concurrent_viewers,
        "ux16_summary": ux16_res["UX-16"]["value"],
    }

    # ------------------------------------------------------------------
    # Stage 6: 1-Viewer Network Impairment vs Stage 1 Clean Baseline (UX-12)
    #   6a: Stress-boundary cap (e.g. 600 kbps) - captures startup failure
    #   6b: Playable impairment cap (e.g. 1500 kbps) - captures playback deltas
    # ------------------------------------------------------------------
    def _run_impairment_substage(
        kbps: int,
        stream_name: str,
        viewer_file: Path,
        media_out_dir: Path,
        dur_s: int,
    ) -> dict[str, Any]:
        proxy = subprocess.Popen(
            [
                py_exe, str(E2E_ROOT / "adapters" / "http_impairment_proxy.py"),
                "--port", "18080", "--upstream", "http://localhost:8080", "--kbps", str(kbps),
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        pub = _start_ffmpeg_rtmp(args.media, f"rtmp://localhost:1935/live/{stream_name}", dur_s + 18)
        _wait_srs_stream(stream_name, timeout_s=20)
        vi = _run_viewer(py_exe, args.player_url, f"http://localhost:18080/live/{stream_name}.m3u8", dur_s, viewer_file)
        time.sleep(max(8, dur_s // 2))
        probe = inspect_hls_stream(f"http://localhost:8080/live/{stream_name}.m3u8", media_out_dir)
        vi.wait()
        _stop_proc(pub)
        _stop_proc(proxy)

        ti = _load_telemetry(viewer_file)
        uxi = compute_phase1_ux_metrics(ti)
        mqi = compute_phase1_mq_metrics(ti)
        return {
            "limit_kbps": kbps,
            "UX-02": uxi["UX-02"]["value"],
            "MQ-02": mqi["MQ-02"]["value"],
            "MQ-03": (probe or {}).get("hls_bitrate_kbps"),
            "UX-04": uxi["UX-04"]["value"],
        }

    print(f"[Stage 6a/6] Stress-boundary impairment ({args.impairment_kbps} kbps) vs Stage 1 baseline...")
    stress_cmp = _run_impairment_substage(
        args.impairment_kbps, "comp_imp", raw_player / "viewer_impaired.json", run_dir / "raw" / "media_imp", max(25, args.duration * 2),
    )

    print(f"[Stage 6b/6] Dynamic mid-playback impairment ({args.playable_impairment_kbps} kbps) + restore vs Stage 1 baseline...")
    dyn_dur = max(26, args.duration * 2 + 2)
    proxy_dyn = subprocess.Popen(
        [
            py_exe, str(E2E_ROOT / "adapters" / "http_impairment_proxy.py"),
            "--port", "18080", "--upstream", "http://127.0.0.1:8080", "--kbps", "0",
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    pub6b = _start_ffmpeg_rtmp(args.media, "rtmp://localhost:1935/live/comp_imp_play", dyn_dur + 18)
    _wait_srs_stream("comp_imp_play", timeout_s=20)
    vp_file = raw_player / "viewer_impaired_playable.json"
    v_start_mono = time.monotonic()
    vp = _run_viewer(py_exe, args.player_url, "http://127.0.0.1:18080/live/comp_imp_play.m3u8", dyn_dur, vp_file)
    # 1. Establish clean playback (8s)
    time.sleep(8.0)
    # 2. Apply impairment mid-playback
    impair_start_ms = (time.monotonic() - v_start_mono) * 1000.0
    try:
        urllib.request.urlopen(f"http://127.0.0.1:18080/_control/bandwidth?kbps={args.playable_impairment_kbps}", timeout=3).read()
    except Exception:
        pass
    # 3. Observe impaired response (10s)
    time.sleep(5.0)
    probe_dyn = inspect_hls_stream("http://127.0.0.1:8080/live/comp_imp_play.m3u8", run_dir / "raw" / "media_imp_playable")
    time.sleep(5.0)
    # 4. Restore normal bandwidth and observe recovery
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
    # Slice impaired observation window [impair_start_ms, restore_ms] for equivalent comparison
    imp_samples = [
        s for s in tp_full.get("samples", [])
        if impair_start_ms <= float(s.get("t_ms", 0)) <= restore_ms
    ]
    imp_bufs = [
        e for e in tp_full.get("buffering_events", [])
        if float(e.get("end_ms", e.get("start_ms", 0))) >= impair_start_ms
        and float(e.get("start_ms", 0)) <= restore_ms
    ]
    tp_window = {
        **tp_full,
        "samples": imp_samples if len(imp_samples) >= 2 else tp_full.get("samples", []),
        "buffering_events": imp_bufs,
        "paused_intervals": [],
    }
    mqi_win = compute_phase1_mq_metrics(tp_window)
    rec_samples = [s for s in tp_full.get("samples", []) if float(s.get("t_ms", 0)) > restore_ms]
    tp_rec_win = {**tp_full, "samples": rec_samples, "paused_intervals": []}
    mqi_rec = compute_phase1_mq_metrics(tp_rec_win)
    playable_cmp = {
        "limit_kbps": args.playable_impairment_kbps,
        "UX-02": uxi_full["UX-02"]["value"],
        "MQ-02": mqi_win["MQ-02"]["value"],
        "MQ-03": (probe_dyn or {}).get("hls_bitrate_kbps"),
        "UX-04": len(imp_bufs) if uxi_full["UX-02"]["value"] == 100.0 else None,
        "impair_window_ms": [round(impair_start_ms, 1), round(restore_ms, 1)],
        "post_restore_fps": mqi_rec["MQ-02"]["value"],
    }

    baseline_cmp = {
        "UX-02": ux1["UX-02"]["value"],
        "MQ-02": mq1["MQ-02"]["value"],
        "MQ-03": (media_probe or {}).get("hls_bitrate_kbps"),
        "UX-04": ux1["UX-04"]["value"],
    }
    ux12_res = compute_network_adaptability(
        baseline_cmp, stress_cmp, is_single_rendition=True, playable_impaired=playable_cmp,
    )
    extra_ux["UX-12"] = ux12_res["UX-12"]
    stage_summaries["stage_6_impairment"] = {
        "baseline_source": "stage_1_baseline",
        "baseline": baseline_cmp,
        "stress_boundary": stress_cmp,
        "playable_response": playable_cmp,
        "adaptability_result": ux12_res,
    }

    # ------------------------------------------------------------------
    # Assemble report, persist stage summaries, and upload to MongoDB Atlas
    # ------------------------------------------------------------------
    summaries_doc = {
        "provenance_flags": {
            "is_derived_media": True,
            "derived_fixture_id": derived_fixture.name,
            "canonical_fixture_id": args.media.name,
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
        scheduled_active_ms=float(args.duration) * 1000.0,
        recovery_times_ms=recovery_times,
        impairment_comparison=(baseline_cmp, playable_cmp),
        extra_ux=extra_ux,
    )
    persist_status = persist_run_from_dir(run_dir)
    print(f"Comprehensive 6-stage run persisted: {persist_status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
