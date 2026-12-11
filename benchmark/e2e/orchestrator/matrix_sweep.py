"""OFAT Path-constant sweep runner writing outputs/<path_slug>/VAR-XX_*.{md,csv}."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent
PYTHON = str(E2E_ROOT / ".venv" / "Scripts" / "python.exe")
VAR_ROOT = REPO_ROOT / "benchmark" / "media" / "fixtures" / "variations"

sys.path.insert(0, str(E2E_ROOT / "collectors"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))
from media_collector import inspect_hls_stream  # noqa: E402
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


def run_single_rtmp_hls(stream_name: str, media_file: Path, duration_s: int, run_dir: Path) -> dict[str, Any]:
    (run_dir / "raw" / "player").mkdir(parents=True, exist_ok=True)
    (run_dir / "raw" / "media").mkdir(parents=True, exist_ok=True)

    rtmp_url = f"rtmp://127.0.0.1:1935/live/{stream_name}"
    hls_url = f"http://127.0.0.1:8080/live/{stream_name}.m3u8"
    pub = subprocess.Popen(
        ["ffmpeg", "-re", "-stream_loop", "-1", "-i", str(media_file), "-c", "copy", "-f", "flv", rtmp_url],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        if not wait_srs_stream(stream_name, 15):
            raise RuntimeError(f"Stream {stream_name} did not become active on SRS")
        time.sleep(3)
        viewer = subprocess.Popen([
            PYTHON, str(E2E_ROOT / "player" / "browser_driver.py"),
            "--player-url", "http://127.0.0.1:5173/", "--protocol", "hls", "--stream-url", hls_url,
            "--duration", str(duration_s), "--out", str(run_dir / "raw" / "player" / "viewer_1.json"),
        ])
        viewer.wait(timeout=duration_s + 30)
        probe = inspect_hls_stream(hls_url, run_dir / "raw" / "media")
        return build_run_report(run_dir, media_probe=probe, scheduled_active_ms=duration_s * 1000.0)
    finally:
        pub.terminate()
        pub.wait(timeout=5)


def run_var01_rtmp_hls(duration_s: int = 12) -> tuple[Path, Path]:
    out_dir = E2E_ROOT / "outputs" / "rtmp_hls"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())

    rows: list[dict[str, Any]] = []
    for fps in (24, 30, 50, 60):
        media = VAR_ROOT / "var01_fps" / f"720p_{fps}fps.mkv"
        run_dir = E2E_ROOT / "runs" / f"{ts}_rtmp_hls_var01_{fps}fps"
        print(f"Running VAR-01 FPS={fps} -> {run_dir.name} ...")
        doc = run_single_rtmp_hls(f"e2e_var01_{fps}fps", media, duration_s, run_dir)
        ux = doc["ux_metrics"]
        mq = doc["media_quality_metrics"]
        rows.append({
            "FPS": fps,
            "Resolution": "1280x720",
            "Codec": "H.264+AAC",
            "UX-01_ms": ux["UX-01"]["value"],
            "UX-02_%": ux["UX-02"]["value"],
            "UX-04_cnt": ux["UX-04"]["value"],
            "UX-05_ms": ux["UX-05"]["value"],
            "UX-08_%": ux["UX-08"]["value"],
            "MQ-01": mq["MQ-01"]["value"],
            "MQ-02_fps": mq["MQ-02"]["value"],
            "MQ-03_kbps": mq["MQ-03"]["value"],
            "MQ-04_%": mq["MQ-04"]["value"],
            "MQ-07_%": mq["MQ-07"]["value"],
            "MQ-09_err": mq["MQ-09"]["value"],
            "MQ-12_gop_s": mq["MQ-12"]["value"],
            "MQ-13_pts": mq["MQ-13"]["value"],
            "Run_ID": run_dir.name,
        })

    csv_path = out_dir / "VAR-01_fps.csv"
    md_path = out_dir / "VAR-01_fps.md"
    headers = list(rows[0].keys())
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

    md_lines = [
        "# Sweep Report: `rtmp_hls` — `VAR-01` (FPS)",
        "",
        "- **Pipeline:** `Path A (RTMP → SRS → HLS → Base Player)`",
        "- **Constant:** `Resolution = 1280x720`, `Codec = H.264+AAC-LC`, `Bitrate = 2500 kbps`",
        "- **Varying:** `FPS` (`24`, `30`, `50`, `60`)",
        "",
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(["---"] * len(headers)) + "|",
    ]
    for r in rows:
        md_lines.append("| " + " | ".join(str(r[h]) for h in headers) + " |")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return md_path, csv_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Path-constant OFAT sweep.")
    parser.add_argument("--path", default="rtmp_hls", choices=["rtmp_hls"])
    parser.add_argument("--var", default="VAR-01", choices=["VAR-01"])
    parser.add_argument("--duration", type=int, default=12)
    args = parser.parse_args()
    md_path, csv_path = run_var01_rtmp_hls(duration_s=args.duration)
    print("Wrote:", md_path)
    print("Wrote:", csv_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
