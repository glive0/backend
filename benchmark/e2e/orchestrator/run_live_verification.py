"""Runs live E2E verification suites across SRS + Base Player to promote Partial -> Live-verified."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent
PYTHON = str(E2E_ROOT / ".venv" / "Scripts" / "python.exe")
MEDIA_01 = REPO_ROOT / "benchmark" / "media" / "fixtures" / "canonical" / "Media-01" / "source.mkv"

sys.path.insert(0, str(E2E_ROOT / "collectors"))
sys.path.insert(0, str(E2E_ROOT / "media"))
sys.path.insert(0, str(E2E_ROOT / "metrics"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))
from marker_generator import generate_sync_marker_fixture  # noqa: E402
from media_collector import inspect_hls_stream  # noqa: E402
from recovery_metrics import compute_network_adaptability  # noqa: E402
from result_builder import build_run_report  # noqa: E402


def wait_srs_stream(name: str, timeout_s: int = 15) -> bool:
    for _ in range(timeout_s):
        try:
            data = json.loads(urllib.request.urlopen("http://127.0.0.1:1985/api/v1/streams/", timeout=3).read())
            if any(s.get("name") == name and s.get("publish", {}).get("active") for s in data.get("streams", [])):
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def run_marker_multiviewer_suite(run_dir: Path) -> dict:
    print("=== Suite 1: Marker (UX-03/UX-11), Controls (UX-13), Multi-Viewer (UX-16), Deep Media (MQ-03/07/08/09/12/13) ===")
    (run_dir / "raw" / "player").mkdir(parents=True, exist_ok=True)
    (run_dir / "raw" / "media").mkdir(parents=True, exist_ok=True)

    sync_fixture = E2E_ROOT / "media" / "derived" / "Media-01_sync_marker.mkv"
    if not sync_fixture.exists():
        generate_sync_marker_fixture(MEDIA_01, sync_fixture, duration_sec=30)

    pub = subprocess.Popen(
        [PYTHON, str(E2E_ROOT / "media" / "marker_generator.py"), str(sync_fixture), "rtmp://127.0.0.1:1935/live/e2e_marker", "28"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        if not wait_srs_stream("e2e_marker", 20):
            raise RuntimeError("e2e_marker did not become active on SRS")
        time.sleep(4)  # Wait for initial HLS segments

        hls_url = "http://127.0.0.1:8080/live/e2e_marker.m3u8"
        v1 = subprocess.Popen([
            PYTHON, str(E2E_ROOT / "player" / "browser_driver.py"),
            "--player-url", "http://127.0.0.1:5173/", "--protocol", "hls", "--stream-url", hls_url,
            "--duration", "10", "--test-controls", "--out", str(run_dir / "raw" / "player" / "viewer_1.json"),
        ])
        v2 = subprocess.Popen([
            PYTHON, str(E2E_ROOT / "player" / "browser_driver.py"),
            "--player-url", "http://127.0.0.1:5173/", "--protocol", "hls", "--stream-url", hls_url,
            "--duration", "10", "--out", str(run_dir / "raw" / "player" / "viewer_2.json"),
        ])
        v1.wait(timeout=45)
        v2.wait(timeout=45)
        probe = inspect_hls_stream(hls_url, run_dir / "raw" / "media")
        report = build_run_report(run_dir, media_probe=probe, scheduled_active_ms=10000.0)
        return report
    finally:
        pub.terminate()
        pub.wait(timeout=5)


def run_recovery_suite(run_dir: Path) -> dict:
    print("=== Suite 2: Controlled Publisher Disconnect & Restart (UX-07, UX-09, UX-10) ===")
    (run_dir / "raw" / "player").mkdir(parents=True, exist_ok=True)
    rtmp = "rtmp://127.0.0.1:1935/live/e2e_recovery"
    hls_url = "http://127.0.0.1:8080/live/e2e_recovery.m3u8"

    pub1 = subprocess.Popen(["ffmpeg", "-re", "-stream_loop", "-1", "-i", str(MEDIA_01), "-c", "copy", "-f", "flv", rtmp],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pub2 = None
    try:
        if not wait_srs_stream("e2e_recovery", 15):
            raise RuntimeError("e2e_recovery did not become active on SRS")
        time.sleep(3)
        viewer = subprocess.Popen([
            PYTHON, str(E2E_ROOT / "player" / "browser_driver.py"),
            "--player-url", "http://127.0.0.1:5173/", "--protocol", "hls", "--stream-url", hls_url,
            "--duration", "18", "--out", str(run_dir / "raw" / "player" / "viewer_1.json"),
        ])
        time.sleep(5)
        t_interrupt = time.perf_counter()
        pub1.terminate()
        pub1.wait(timeout=5)
        time.sleep(3)
        pub2 = subprocess.Popen(["ffmpeg", "-re", "-stream_loop", "-1", "-i", str(MEDIA_01), "-c", "copy", "-f", "flv", rtmp],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        recovered = wait_srs_stream("e2e_recovery", 10)
        rec_ms = round((time.perf_counter() - t_interrupt) * 1000.0, 2) if recovered else None
        viewer.wait(timeout=45)
        return build_run_report(run_dir, scheduled_active_ms=18000.0, recovery_times_ms=[rec_ms])
    finally:
        for p in (pub1, pub2):
            if p and p.poll() is None:
                p.terminate()
                p.wait(timeout=5)


def run_impairment_suite(run_dir: Path, baseline_doc: dict) -> dict:
    print("=== Suite 3: Option-A HTTP Impairment Proxy (UX-12 / VAL-11) ===")
    (run_dir / "raw" / "player").mkdir(parents=True, exist_ok=True)
    (run_dir / "raw" / "media").mkdir(parents=True, exist_ok=True)
    pub = subprocess.Popen(["ffmpeg", "-re", "-stream_loop", "-1", "-i", str(MEDIA_01), "-c", "copy", "-f", "flv", "rtmp://127.0.0.1:1935/live/e2e_impair"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    proxy = subprocess.Popen([PYTHON, str(E2E_ROOT / "adapters" / "http_impairment_proxy.py"), "18080", "600"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_srs_stream("e2e_impair", 15):
            raise RuntimeError("e2e_impair did not become active")
        time.sleep(3)
        proxied_url = "http://127.0.0.1:18080/live/e2e_impair.m3u8"
        v = subprocess.Popen([
            PYTHON, str(E2E_ROOT / "player" / "browser_driver.py"),
            "--player-url", "http://127.0.0.1:5173/", "--protocol", "hls", "--stream-url", proxied_url,
            "--duration", "10", "--out", str(run_dir / "raw" / "player" / "viewer_1.json"),
        ])
        v.wait(timeout=45)
        probe = inspect_hls_stream(proxied_url, run_dir / "raw" / "media")
        imp_doc = build_run_report(run_dir, media_probe=probe, scheduled_active_ms=10000.0)
        b_mq = baseline_doc["media_quality_metrics"]
        i_mq = imp_doc["media_quality_metrics"]
        ux12 = compute_network_adaptability(
            {"MQ-02": b_mq["MQ-02"]["value"], "MQ-03": b_mq["MQ-03"]["value"]},
            {"MQ-02": i_mq["MQ-02"]["value"], "MQ-03": i_mq["MQ-03"]["value"]},
        )
        imp_doc["ux_metrics"].update(ux12)
        (run_dir / "metrics.json").write_text(json.dumps(imp_doc, indent=2), encoding="utf-8")
        return imp_doc
    finally:
        proxy.terminate()
        proxy.wait(timeout=5)
        pub.terminate()
        pub.wait(timeout=5)


def main() -> int:
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    r1 = E2E_ROOT / "runs" / f"{ts}_live_suite1_marker_multiviewer"
    r2 = E2E_ROOT / "runs" / f"{ts}_live_suite2_recovery"
    r3 = E2E_ROOT / "runs" / f"{ts}_live_suite3_impairment"

    d1 = run_marker_multiviewer_suite(r1)
    d2 = run_recovery_suite(r2)
    d3 = run_impairment_suite(r3, d1)
    print("ALL 3 LIVE E2E SUITES COMPLETED:")
    print("Suite 1:", r1)
    print("Suite 2:", r2)
    print("Suite 3:", r3)
    return 0


if __name__ == "__main__":
    sys.exit(main())
