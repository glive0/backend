"""Translate validated 20-parameter Publisher Simulation config into an FFmpeg command."""
from __future__ import annotations

import os
from pathlib import Path
import sys

SIM_ROOT = Path(__file__).resolve().parent.parent
E2E_RESOLVER = SIM_ROOT / "e2e" / "resolver"
if str(E2E_RESOLVER) not in sys.path:
    sys.path.insert(0, str(E2E_RESOLVER))

from path_registry import get_path_spec  # noqa: E402

from config_loader import ResolvedPublisherConfig, parse_bitrate_kbps  # noqa: E402

ENCODER_MAP = {
    ("h264", "software"): "libx264",
    ("h264", "nvenc"): "h264_nvenc",
    ("h264", "qsv"): "h264_qsv",
    ("h264", "amf"): "h264_amf",
    ("h265", "software"): "libx265",
    ("h265", "nvenc"): "hevc_nvenc",
    ("h265", "qsv"): "hevc_qsv",
    ("h265", "amf"): "hevc_amf",
}

PROTOCOL_FFMPEG_FORMAT = {
    "rtmp": "flv",
    "rtmps": "flv",
    "srt": "mpegts",
    "rtsp": "rtsp",
    "rtsps": "rtsp",
    "whip": "whip",
}


def _resolve_output_target(resolved: ResolvedPublisherConfig) -> tuple[str, str]:
    """Return (ffmpeg_format, output_url) from transport config or path_registry."""
    pub = resolved.raw["publisher"]
    exe = resolved.raw["execution"]
    proto = pub["transport"]["protocol"]
    raw_url = str(pub["transport"].get("url") or "").strip()

    if raw_url == "${PUBLISH_URL}":
        raw_url = os.environ.get("PUBLISH_URL", "").strip()

    if raw_url:
        url = raw_url
        fmt = PROTOCOL_FFMPEG_FORMAT[proto]
    else:
        spec = get_path_spec(resolved.path_slug)
        url = spec.ingest_url(str(exe["stream_key"]))
        fmt = spec.ffmpeg_format

    if proto == "srt":
        srt_cfg = pub.get("transport", {}).get("srt") or pub.get("srt") or {}
        latency_us = int(srt_cfg.get("latency_ms", 120)) * 1000
        if "latency=" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}latency={latency_us}"

    return fmt, url


def build_ffmpeg_command(resolved: ResolvedPublisherConfig, media_path: Path) -> list[str]:
    """Build the complete FFmpeg command list from a ResolvedPublisherConfig."""
    pub = resolved.raw["publisher"]
    vid = pub["video"]
    aud = pub["audio"]
    tr = pub["transport"]
    exe = resolved.raw["execution"]

    cmd: list[str] = ["ffmpeg", "-y", "-re"]
    if bool(exe.get("loop_media", True)):
        cmd.extend(["-stream_loop", "-1"])
    cmd.extend(["-i", str(media_path)])

    duration_s = int(exe.get("duration_seconds", 30))
    if duration_s > 0:
        cmd.extend(["-t", str(duration_s)])

    # Video track
    if not bool(vid["enabled"]):
        cmd.append("-vn")
    else:
        v_codec = ENCODER_MAP[(vid["codec"], vid["encoder"])]
        fps = int(vid["fps"])
        gop_frames = fps * int(vid["gop_seconds"])
        v_kbps = parse_bitrate_kbps(vid["bitrate"])

        if bool(vid["scaling"]):
            w, h = resolved.width, resolved.height
            vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
            cmd.extend(["-vf", vf])

        cmd.extend(["-c:v", v_codec])
        b_frames = int(vid.get("b_frames", 0))
        if vid["encoder"] == "software":
            cmd.extend(["-preset", "veryfast"])
            if b_frames == 0:
                cmd.extend(["-tune", "zerolatency"])
        if vid["codec"] == "h264":
            cmd.extend(["-profile:v", vid["profile"]])

        pix_fmt = str(vid.get("pixel_format") or "yuv420p")
        cmd.extend(["-pix_fmt", pix_fmt, "-bf", str(b_frames), "-r", str(fps), "-g", str(gop_frames), "-keyint_min", str(gop_frames)])
        if bool(exe.get("strict_gop", True)) and v_codec == "libx264":
            cmd.extend(["-sc_threshold", "0"])

        if vid["rate_control"] == "cbr":
            cmd.extend([
                "-b:v", f"{v_kbps}k",
                "-minrate", f"{v_kbps}k",
                "-maxrate", f"{v_kbps}k",
                "-bufsize", f"{v_kbps * 2}k",
            ])
        else:
            cmd.extend([
                "-b:v", f"{v_kbps}k",
                "-maxrate", f"{int(round(v_kbps * 1.5))}k",
                "-bufsize", f"{v_kbps * 2}k",
            ])

    # Audio track
    if not bool(aud["enabled"]):
        cmd.append("-an")
    else:
        a_codec = "libopus" if aud["codec"] == "opus" else "aac"
        a_kbps = parse_bitrate_kbps(aud["bitrate"])
        cmd.extend([
            "-c:a", a_codec,
            "-b:a", f"{a_kbps}k",
            "-ar", str(int(aud["sample_rate"])),
            "-ac", str(int(aud["channels"])),
        ])
        if a_codec == "aac" and aud.get("profile"):
            cmd.extend(["-profile:a", str(aud["profile"])])

    # Transport flags & output
    proto = tr["protocol"]
    if proto in {"rtmps", "rtsps"}:
        cmd.extend(["-tls_verify", "0"])
    if proto in {"rtsp", "rtsps"}:
        cmd.extend(["-rtsp_transport", "tcp"])

    fmt, url = _resolve_output_target(resolved)
    cmd.extend(["-f", fmt, url])
    return cmd
