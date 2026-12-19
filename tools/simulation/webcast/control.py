"""Auto-controller for Eyevinn WHIP Webcast Publisher (laptop cam or fake-cam -> MediaMTX -> Video.js)."""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

WEBCAST_ROOT = Path(__file__).resolve().parent
SIM_ROOT = WEBCAST_ROOT.parent
REPO_ROOT = SIM_ROOT.parent.parent


def _get_mediamtx_auth() -> str:
    user, pwd = "publisher", ""
    env_file = REPO_ROOT / "deploy" / "dev" / ".env"
    if env_file.exists():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if k.strip() == "MEDIAMTX_PUBLISH_USERNAME" and v:
                user = v
            elif k.strip() == "MEDIAMTX_PUBLISH_PASSWORD":
                pwd = v
    return base64.b64encode(f"{user}:{pwd}".encode("utf-8")).decode("ascii")


def _wait_mediamtx_ready(mtx_path: str, timeout_s: int = 20) -> bool:
    token = _get_mediamtx_auth()
    url = f"http://127.0.0.1:9997/v3/paths/get/{mtx_path}"
    for _ in range(timeout_s * 2):
        try:
            req = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
            with urllib.request.urlopen(req, timeout=2) as r:
                data = json.loads(r.read().decode("utf-8", errors="ignore"))
                if data.get("ready"):
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def _wait_http(url: str, timeout_s: int = 15) -> bool:
    for _ in range(timeout_s * 2):
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-control Eyevinn WHIP Webcast laptop-cam publisher.")
    parser.add_argument("--path", default="rtc/webcast_001", help="MediaMTX path (rtc/<key> for WHEP, hls/<key> for Dual WHEP+HLS)")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--duration", type=int, default=20, help="Seconds to keep broadcasting before stopping")
    parser.add_argument("--fake-cam", action="store_true", help="Use Chrome synthetic camera/mic instead of physical laptop webcam")
    parser.add_argument("--headless", action="store_true", help="Run publisher browser headless (typically with --fake-cam)")
    parser.add_argument("--with-viewer", action="store_true", help="Also open OpalLive Video.js viewer to verify playback")
    args = parser.parse_args()

    webcast_srv = None
    viewer_srv = None
    if not _wait_http("http://127.0.0.1:5174/", timeout_s=1):
        webcast_srv = subprocess.Popen(
            "npm run dev",
            cwd=str(WEBCAST_ROOT),
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if not _wait_http("http://127.0.0.1:5174/", timeout_s=20):
            raise RuntimeError("Webcast Vite server failed to start on :5174")

    if args.with_viewer and not _wait_http("http://127.0.0.1:5173/", timeout_s=1):
        viewer_srv = subprocess.Popen(
            "npm run dev -- --host 127.0.0.1 --port 5173",
            cwd=str(SIM_ROOT / "viewer"),
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if not _wait_http("http://127.0.0.1:5173/", timeout_s=20):
            raise RuntimeError("Viewer Vite server failed to start on :5173")

    chrome_args = [
        "--use-fake-ui-for-media-stream",
        "--autoplay-policy=no-user-gesture-required",
    ]
    if args.fake_cam:
        chrome_args.append("--use-fake-device-for-media-stream")

    pub_url = (
        f"http://127.0.0.1:5174/?path={urllib.parse.quote(args.path, safe='/')}"
        f"&width={args.width}&height={args.height}&fps={args.fps}&autostart=1"
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel="chrome",
                headless=args.headless,
                args=chrome_args,
            )
            pub_page = browser.new_page()
            pub_page.goto(pub_url, wait_until="domcontentloaded")
            pub_page.wait_for_function(
                "() => window.__WEBCAST_STATE__ && (window.__WEBCAST_STATE__.status === 'live' || window.__WEBCAST_STATE__.status === 'error')",
                timeout=20000,
            )
            state = pub_page.evaluate("() => window.__WEBCAST_STATE__")
            if state["status"] != "live":
                raise RuntimeError(f"Webcast failed to go live: {state}")
            if not _wait_mediamtx_ready(args.path, timeout_s=15):
                raise RuntimeError(f"MediaMTX path '{args.path}' did not become ready")

            viewer_diag = None
            if args.with_viewer:
                whep_url = f"http://127.0.0.1:8889/{args.path}/whep"
                viewer_url = (
                    f"http://127.0.0.1:5173/?protocol=whep&engine=whep"
                    f"&url={urllib.parse.quote(whep_url, safe='')}&autoconnect=1"
                )
                view_page = browser.new_page()
                view_page.goto(viewer_url, wait_until="domcontentloaded")
                time.sleep(args.duration)
                viewer_diag = view_page.evaluate("() => window.__PLAYER_DIAGNOSTICS__ || null")
            else:
                time.sleep(args.duration)

            pub_page.click("#stop")
            time.sleep(1)
            browser.close()

        result = {"webcast_state": state, "mediamtx_path": args.path, "viewer_diagnostics": viewer_diag}
        print(json.dumps(result, indent=2))
        return 0
    finally:
        for proc in (webcast_srv, viewer_srv):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
