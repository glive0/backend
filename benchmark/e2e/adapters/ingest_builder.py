"""Protocol-agnostic FFmpeg ingest command builder for Paths A-E (MED-21, MED-22, MED-23, MED-24)."""
from __future__ import annotations

from typing import Any


def build_ingest_command(cfg: dict[str, Any]) -> list[str]:
    pub = cfg["publisher"]
    proto = pub["ingest_protocol"]
    media_path = cfg["media"]["source"]["path"]
    stream_key = pub.get("stream_key", "e2e_stream")
    srs = cfg["infrastructure"]["srs"]
    mtx = cfg["infrastructure"]["mediamtx"]

    base = ["ffmpeg", "-re", "-stream_loop", "-1", "-i", media_path, "-c", "copy"]

    if proto == "rtmp":
        return [*base, "-f", "flv", f"{srs['rtmp_url']}/{stream_key}"]
    if proto == "rtmps":
        return [*base, "-f", "flv", f"rtmps://127.0.0.1:1443/live/{stream_key}"]
    if proto == "srt":
        return [*base, "-f", "mpegts", f"srt://127.0.0.1:10080?streamid=#!::r=live/{stream_key},m=publish"]
    if proto in {"rtsp", "rtsps"}:
        scheme = "rtsps" if proto == "rtsps" else "rtsp"
        port = 8322 if proto == "rtsps" else 8554
        return [*base, "-f", "rtsp", f"{scheme}://publisher:@127.0.0.1:{port}/live/{stream_key}"]
    if proto == "whip":
        return [*base, "-f", "whip", f"{mtx['whip_base_url']}/live/{stream_key}/whip"]

    raise ValueError(f"Unsupported ingest_protocol: {proto}")
