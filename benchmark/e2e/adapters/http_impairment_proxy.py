"""Lightweight Python HTTP throttling proxy for HLS network impairment (UX-12 / VAL-11 Option-A)."""
from __future__ import annotations

import http.server
import socketserver
import sys
import time
import urllib.request


class ThrottledHLSProxy(http.server.BaseHTTPRequestHandler):
    upstream_base = "http://127.0.0.1:8080"
    bandwidth_kbps = 800.0

    def do_GET(self) -> None:
        url = self.upstream_base + self.path
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                data = resp.read()
                self.send_response(resp.status)
                for k, v in resp.headers.items():
                    if k.lower() not in {"transfer-encoding", "connection"}:
                        self.send_header(k, v)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                chunk_size = 16384
                delay_per_chunk = (chunk_size * 8.0) / (self.bandwidth_kbps * 1000.0) if self.bandwidth_kbps > 0 else 0.0
                for i in range(0, len(data), chunk_size):
                    self.wfile.write(data[i:i + chunk_size])
                    self.wfile.flush()
                    if delay_per_chunk > 0 and self.path.endswith(".ts"):
                        time.sleep(delay_per_chunk)
        except Exception as exc:
            self.send_error(502, str(exc))

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18080
    kbps = float(sys.argv[2]) if len(sys.argv) > 2 else 800.0
    ThrottledHLSProxy.bandwidth_kbps = kbps
    with socketserver.ThreadingTCPServer(("127.0.0.1", port), ThrottledHLSProxy) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    main()
