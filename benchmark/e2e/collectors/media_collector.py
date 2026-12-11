"""ffprobe-based media/bitstream collector for Phase 3 & 5 (MQ-03, MQ-08, MQ-12, MQ-13)."""
from __future__ import annotations

import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def probe_media_segment(segment_path: Path) -> dict[str, Any]:
    """Inspect a captured HLS segment or media file using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=bit_rate,duration:stream=codec_type,codec_name,sample_rate,channels",
        "-of", "json",
        str(segment_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip()}
    return {"ok": True, "probe": json.loads(proc.stdout)}


def inspect_hls_stream(m3u8_url: str, out_dir: Path) -> dict[str, Any]:
    """Fetch latest HLS segment from m3u8_url and inspect MQ-03, MQ-08, MQ-12, MQ-13."""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        playlist = urllib.request.urlopen(m3u8_url, timeout=5).read().decode("utf-8")
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    seg_lines = [ln.strip() for ln in playlist.splitlines() if ln.strip() and not ln.startswith("#")]
    if not seg_lines:
        return {"ok": False, "error": "no_segments_in_playlist"}

    if ".m3u8" in seg_lines[-1]:
        m3u8_url = urllib.parse.urljoin(m3u8_url, seg_lines[-1])
        playlist = urllib.request.urlopen(m3u8_url, timeout=5).read().decode("utf-8")
        seg_lines = [ln.strip() for ln in playlist.splitlines() if ln.strip() and not ln.startswith("#")]
        if not seg_lines:
            return {"ok": False, "error": "no_segments_in_variant_playlist"}

    seg_url = urllib.parse.urljoin(m3u8_url, seg_lines[-1])
    seg_path = out_dir / "latest_segment.ts"
    try:
        seg_path.write_bytes(urllib.request.urlopen(seg_url, timeout=5).read())
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    base = probe_media_segment(seg_path)
    if not base.get("ok"):
        return base

    probe = base["probe"]
    fmt = probe.get("format", {})
    bitrate_bps = float(fmt.get("bit_rate", 0) or 0)
    audio_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})

    # Inspect video packets/frames for GOP keyframes (MQ-12) and PTS continuity (MQ-13)
    pkt_cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "packet=pts_time,flags",
        "-of", "json", str(seg_path),
    ]
    pkt_proc = subprocess.run(pkt_cmd, capture_output=True, text=True, check=False)
    key_times: list[float] = []
    pts_resets = 0
    if pkt_proc.returncode == 0:
        packets = json.loads(pkt_proc.stdout).get("packets", [])
        prev_pts: float | None = None
        for p in packets:
            pts_str = p.get("pts_time")
            if pts_str is not None:
                pts = float(pts_str)
                if prev_pts is not None and pts < prev_pts:
                    pts_resets += 1
                prev_pts = pts
                if "K" in str(p.get("flags", "")):
                    key_times.append(pts)

    gop_sec = None
    if len(key_times) >= 2:
        diffs = [key_times[i + 1] - key_times[i] for i in range(len(key_times) - 1) if key_times[i + 1] > key_times[i]]
        if diffs:
            gop_sec = round(sum(diffs) / len(diffs), 2)
    elif len(key_times) == 1 and fmt.get("duration"):
        gop_sec = round(float(fmt["duration"]), 2)

    return {
        "ok": True,
        "segment_path": str(seg_path),
        "hls_bitrate_kbps": round(bitrate_bps / 1000.0, 2) if bitrate_bps > 0 else None,
        "audio_format": {
            "codec": audio_stream.get("codec_name"),
            "sampleRateHz": int(audio_stream["sample_rate"]) if audio_stream.get("sample_rate") else None,
            "channels": audio_stream.get("channels"),
        } if audio_stream else None,
        "gop_interval_sec": gop_sec,
        "pts_discontinuities": pts_resets,
    }
