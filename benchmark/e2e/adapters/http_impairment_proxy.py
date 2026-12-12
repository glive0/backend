"""Lightweight Python HTTP throttling proxy for HLS network impairment (UX-12 / VAL-11 Option-A)."""
from __future__ import annotations

import argparse
import http.server
import json
import socketserver
import threading
import time
import urllib.parse
import urllib.request


class ThrottledHLSProxy(http.server.BaseHTTPRequestHandler):
    upstream_base = "http://127.0.0.1:8080"
    bandwidth_kbps = 800.0
    _lock = threading.Lock()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/_control/bandwidth":
            qs = urllib.parse.parse_qs(parsed.query)
            new_kbps = float(qs.get("kbps", [self.bandwidth_kbps])[0])
            with self._lock:
                ThrottledHLSProxy.bandwidth_kbps = max(0.0, new_kbps)
            body = json.dumps({"ok": True, "bandwidth_kbps": ThrottledHLSProxy.bandwidth_kbps}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
            return

        url = self.upstream_base + self.path
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                data = resp.read()
                self.send_response(resp.status)
                for k, v in resp.headers.items():
                    if k.lower() not in {"transfer-encoding", "connection"}:
                        self.send_header(k, v)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                chunk_size = 16384
                for i in range(0, len(data), chunk_size):
                    with self._lock:
                        kbps = ThrottledHLSProxy.bandwidth_kbps
                    delay_per_chunk = (chunk_size * 8.0) / (kbps * 1000.0) if kbps > 0 else 0.0
                    self.wfile.write(data[i:i + chunk_size])
                    self.wfile.flush()
                    if delay_per_chunk > 0 and parsed.path.endswith(".ts"):
                        time.sleep(delay_per_chunk)
        except Exception as exc:
            self.send_error(502, str(exc))

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="HTTP throttling proxy for HLS network impairment.")
    parser.add_argument("pos_port", nargs="?", type=int)
    parser.add_argument("pos_kbps", nargs="?", type=float)
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--upstream", default="http://127.0.0.1:8080")
    parser.add_argument("--kbps", type=float, default=800.0)
    args = parser.parse_args()

    port = args.pos_port if args.pos_port is not None else args.port
    kbps = args.pos_kbps if args.pos_kbps is not None else args.kbps
    ThrottledHLSProxy.upstream_base = args.upstream.rstrip("/")
    ThrottledHLSProxy.bandwidth_kbps = max(0.0, kbps)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("127.0.0.1", port), ThrottledHLSProxy) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    main()
