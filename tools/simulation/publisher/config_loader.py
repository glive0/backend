"""Load, merge, and validate the 20-parameter Publisher Simulation configuration."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

import yaml

PUBLISHER_ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = PUBLISHER_ROOT / "configs" / "default.yaml"

SUPPORTED_VIDEO_CODECS = {"h264", "h265", "hevc"}
SUPPORTED_AUDIO_CODECS = {"aac", "opus"}
SUPPORTED_PROFILES = {"baseline", "main", "high"}
SUPPORTED_RATE_CONTROLS = {"cbr", "vbr"}
SUPPORTED_ENCODERS = {"software", "nvenc", "qsv", "amf"}
SUPPORTED_ORIENTATIONS = {"landscape", "portrait"}
SUPPORTED_PROTOCOLS = {"rtmp", "rtmps", "srt", "rtsp", "rtsps", "whip"}
SUPPORTED_SAMPLE_RATES = {8000, 16000, 22050, 32000, 44100, 48000}

PROTOCOL_DEFAULT_PATH_SLUG = {
    "rtmp": "rtmp_hls",
    "rtmps": "rtmps_hls",
    "srt": "srt_hls",
    "rtsp": "rtsp_hls",
    "rtsps": "rtsps_hls",
    "whip": "whip_hls",
}

BITRATE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*([kKmM])?$")
RES_RE = re.compile(r"^(\d+)x(\d+)$")


@dataclass
class ResolvedPublisherConfig:
    """Validated and normalized 20-parameter publisher configuration."""

    raw: dict[str, Any]
    width: int
    height: int
    path_slug: str
    warnings: list[str] = field(default_factory=list)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge override dict into a copy of base dict."""
    result = deepcopy(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], val)
        else:
            result[key] = deepcopy(val)
    return result


def parse_set_overrides(pairs: list[str]) -> dict[str, Any]:
    """Parse dotted key=value overrides (e.g. publisher.video.fps=60) into a nested dict."""
    out: dict[str, Any] = {}
    for item in pairs:
        if "=" not in item:
            raise ValueError(f"Invalid --set override '{item}'; expected key=value")
        key_path, raw_val = item.split("=", 1)
        val: Any = yaml.safe_load(raw_val)
        parts = [p.strip() for p in key_path.split(".") if p.strip()]
        if not parts:
            raise ValueError(f"Invalid empty key in override '{item}'")
        # Allow shorthand like video.fps=60 or transport.protocol=srt without 'publisher.' prefix
        if parts[0] in {"video", "audio", "abr", "transport", "srt"}:
            parts = ["publisher", *parts]
        elif parts[0] in {"stream_key", "path_slug", "duration_seconds", "media_id", "media_path", "media_url", "strict_gop", "loop_media", "download_if_missing"}:
            parts = ["execution", *parts]
        cursor = out
        for part in parts[:-1]:
            cursor = cursor.setdefault(part, {})
        cursor[parts[-1]] = val
    return out


def parse_bitrate_kbps(value: str | int | float) -> int:
    """Convert bitrate string (e.g. '2500k', '2.5M', 2500) to kbps integer."""
    if isinstance(value, (int, float)):
        return int(value)
    match = BITRATE_RE.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid bitrate '{value}'. Expected format like '2500k' or '2.5M'.")
    num = float(match.group(1))
    unit = (match.group(2) or "k").lower()
    return int(round(num * 1000)) if unit == "m" else int(round(num))


def parse_resolution(resolution: str, orientation: str) -> tuple[int, int]:
    """Parse WxH resolution and normalize dimensions to match orientation."""
    match = RES_RE.match(str(resolution).strip().lower())
    if not match:
        raise ValueError(f"Invalid resolution '{resolution}'. Expected WxH (e.g. '1280x720').")
    w, h = int(match.group(1)), int(match.group(2))
    if w <= 0 or h <= 0 or w % 2 != 0 or h % 2 != 0:
        raise ValueError(f"Resolution '{resolution}' must have positive even dimensions.")
    if orientation == "portrait" and w > h:
        return h, w
    if orientation == "landscape" and h > w:
        return h, w
    return w, h


def load_and_validate_config(
    scenario_path: Path | None = None,
    overrides: dict[str, Any] | None = None,
    default_path: Path = DEFAULT_CONFIG_PATH,
) -> ResolvedPublisherConfig:
    """Load default.yaml, merge scenario and overrides, and validate against RootEncoder/HaishinKit rules."""
    base = yaml.safe_load(default_path.read_text(encoding="utf-8")) or {}
    scenario_data: dict[str, Any] = {}
    if scenario_path is not None:
        scenario_data = yaml.safe_load(scenario_path.read_text(encoding="utf-8")) or {}

    merged = deep_merge(base, scenario_data)
    if overrides:
        merged = deep_merge(merged, overrides)

    pub = merged["publisher"]
    vid = pub["video"]
    aud = pub["audio"]
    tr = pub["transport"]
    # Support both canonical transport.srt and legacy top-level srt override
    srt = tr.setdefault("srt", {"latency_ms": 120})
    if isinstance(pub.get("srt"), dict):
        srt = deep_merge(srt, pub["srt"])
        tr["srt"] = srt
    exe = merged["execution"]
    warnings: list[str] = []

    vid["codec"] = str(vid["codec"]).lower().strip()
    if vid["codec"] == "hevc":
        vid["codec"] = "h265"
    if vid["codec"] not in SUPPORTED_VIDEO_CODECS:
        raise ValueError(f"Unsupported video.codec '{vid['codec']}'. Supported: {sorted(SUPPORTED_VIDEO_CODECS)}")

    aud["codec"] = str(aud["codec"]).lower().strip()
    if aud["codec"] not in SUPPORTED_AUDIO_CODECS:
        raise ValueError(f"Unsupported audio.codec '{aud['codec']}'. Supported: {sorted(SUPPORTED_AUDIO_CODECS)}")

    vid["profile"] = str(vid["profile"]).lower().strip()
    if vid["profile"] not in SUPPORTED_PROFILES:
        raise ValueError(f"Unsupported video.profile '{vid['profile']}'. Supported: {sorted(SUPPORTED_PROFILES)}")

    vid["rate_control"] = str(vid["rate_control"]).lower().strip()
    if vid["rate_control"] not in SUPPORTED_RATE_CONTROLS:
        raise ValueError(f"Unsupported video.rate_control '{vid['rate_control']}'. Supported: {sorted(SUPPORTED_RATE_CONTROLS)}")

    vid["encoder"] = str(vid["encoder"]).lower().strip()
    if vid["encoder"] not in SUPPORTED_ENCODERS:
        raise ValueError(f"Unsupported video.encoder '{vid['encoder']}'. Supported: {sorted(SUPPORTED_ENCODERS)}")

    vid["orientation"] = str(vid["orientation"]).lower().strip()
    if vid["orientation"] not in SUPPORTED_ORIENTATIONS:
        raise ValueError(f"Unsupported video.orientation '{vid['orientation']}'. Supported: {sorted(SUPPORTED_ORIENTATIONS)}")

    tr["protocol"] = str(tr["protocol"]).lower().strip()
    if tr["protocol"] not in SUPPORTED_PROTOCOLS:
        raise ValueError(f"Unsupported transport.protocol '{tr['protocol']}'. Supported: {sorted(SUPPORTED_PROTOCOLS)}")

    if int(aud["sample_rate"]) not in SUPPORTED_SAMPLE_RATES:
        raise ValueError(f"Unsupported audio.sample_rate '{aud['sample_rate']}'. Supported: {sorted(SUPPORTED_SAMPLE_RATES)}")

    if int(aud["channels"]) not in {1, 2}:
        raise ValueError(f"Unsupported audio.channels '{aud['channels']}'. Supported: 1 or 2.")

    if int(vid["fps"]) <= 0 or int(vid["gop_seconds"]) <= 0:
        raise ValueError("video.fps and video.gop_seconds must be positive integers.")

    vid["b_frames"] = int(vid.get("b_frames", 0))
    if vid["b_frames"] < 0:
        raise ValueError("video.b_frames must be >= 0.")

    vid["pixel_format"] = str(vid.get("pixel_format") or "yuv420p").strip()
    aud["profile"] = str(aud.get("profile") or "aac_low").strip()

    if int(srt["latency_ms"]) < 0:
        raise ValueError("transport.srt.latency_ms must be >= 0.")

    if not bool(vid["enabled"]) and not bool(aud["enabled"]):
        raise ValueError("At least one of video.enabled or audio.enabled must be true.")

    # Validate bitrates
    parse_bitrate_kbps(vid["bitrate"])
    parse_bitrate_kbps(aud["bitrate"])

    # Normalize resolution with orientation
    width, height = parse_resolution(vid["resolution"], vid["orientation"])
    vid["resolution"] = f"{width}x{height}"

    # Track whether audio.codec was explicitly set in scenario or overrides
    aud_explicit = (
        isinstance(scenario_data.get("publisher", {}).get("audio", {}).get("codec"), str)
        or isinstance((overrides or {}).get("publisher", {}).get("audio", {}).get("codec"), str)
    )

    # RootEncoder / HaishinKit + OpalLive protocol compatibility checks
    proto = tr["protocol"]
    if proto == "whip":
        if aud["codec"] != "opus":
            if not aud_explicit:
                aud["codec"] = "opus"
                warnings.append("Auto-selected audio.codec='opus' for WHIP (WebRTC/MediaMTX requirement).")
            else:
                raise ValueError("WHIP requires audio.codec='opus' for WebRTC / MediaMTX WHEP+HLS compatibility.")
        if int(aud["sample_rate"]) != 48000:
            warnings.append("WHIP Opus prefers 48000 Hz sample_rate; keeping configured rate.")
    elif proto in {"rtmp", "rtmps"}:
        if aud["codec"] == "opus":
            raise ValueError(f"{proto.upper()} (FLV/SRS) requires audio.codec='aac', not 'opus'.")
        if vid["codec"] == "h265":
            warnings.append(f"{proto.upper()} with H.265 requires Enhanced RTMP support on SRS; H.264 is recommended.")

    if pub.get("abr", {}).get("enabled"):
        warnings.append("abr.enabled=true in config, but runtime ABR is excluded from simulation scope; using fixed video.bitrate.")

    path_slug = str(exe.get("path_slug") or "").strip()
    if not path_slug:
        path_slug = PROTOCOL_DEFAULT_PATH_SLUG[proto]
        exe["path_slug"] = path_slug

    return ResolvedPublisherConfig(
        raw=merged,
        width=width,
        height=height,
        path_slug=path_slug,
        warnings=warnings,
    )
