"""Playwright browser and Base Player controller (MED-20, MED-27 UX-13)."""
from __future__ import annotations

import argparse
import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "collectors"))
from player_collector import save_player_telemetry  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive Base Player via Playwright and collect telemetry.")
    parser.add_argument("--player-url", required=True, help="Local or remote Base Player URL")
    parser.add_argument("--protocol", required=True, choices=["hls", "whep"])
    parser.add_argument("--stream-url", required=True, help="HLS .m3u8 or WHEP endpoint URL")
    parser.add_argument("--engine", default="mse")
    parser.add_argument("--duration", type=int, default=12)
    parser.add_argument("--headless", action="store_true", default=True)
    parser.add_argument("--test-controls", action="store_true", help="Measure UX-13 pause/resume control latency")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--events", type=Path, required=False)
    args = parser.parse_args()

    sep = "&" if "?" in args.player_url else "?"
    target_url = (
        f"{args.player_url}{sep}protocol={args.protocol}"
        f"&url={urllib.parse.quote(args.stream_url, safe='')}"
        f"&engine={args.engine}&autoconnect=1"
    )
    collector_js = (E2E_ROOT / "player" / "collector.js").read_text(encoding="utf-8")

    control_latencies_ms: list[float] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=args.headless,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        page = browser.new_page()
        page.add_init_script(collector_js)
        page.goto(target_url, wait_until="domcontentloaded", timeout=20000)
        time.sleep(args.duration)

        if args.test_controls:
            for action in ("pause", "play"):
                t0 = time.perf_counter()
                page.evaluate(
                    f"""() => new Promise((resolve) => {{
                        const v = document.querySelector('video');
                        if (!v) return resolve(false);
                        const ev = '{action}';
                        const onEv = () => {{ v.removeEventListener(ev, onEv); resolve(true); }};
                        v.addEventListener(ev, onEv);
                        v.{action}();
                        setTimeout(() => resolve(false), 3000);
                    }})"""
                )
                control_latencies_ms.append(round((time.perf_counter() - t0) * 1000.0, 2))
                time.sleep(1.0)

        raw_report = page.evaluate("() => window.__E2E_COLLECTOR__ ? window.__E2E_COLLECTOR__.getReport() : null")
        browser.close()

    if raw_report is not None:
        raw_report["control_latencies_ms"] = control_latencies_ms

    save_player_telemetry(raw_report, args.out, args.protocol, target_url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
