"""Declarative Pipeline Path & Variation Registry for Paths A-E and VAR-01..VAR-13."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent.parent
VAR_FIXTURES_ROOT = REPO_ROOT / "tools" / "simulation" / "media" / "fixtures" / "variations"


def _get_mediamtx_credentials() -> tuple[str, str]:
    """Load MediaMTX publish credentials from env or deploy/dev/.env without hardcoding secrets."""
    user = (os.environ.get("MEDIAMTX_PUBLISH_USERNAME") or "").strip()
    pwd = (os.environ.get("MEDIAMTX_PUBLISH_PASSWORD") or "").strip()
    if not user and not pwd:
        env_file = REPO_ROOT / "deploy" / "dev" / ".env"
        if env_file.exists():
            for raw in env_file.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k == "MEDIAMTX_PUBLISH_USERNAME":
                    user = v
                elif k == "MEDIAMTX_PUBLISH_PASSWORD":
                    pwd = v
    return (user or "publisher", pwd)


@dataclass(frozen=True)
class PathSpec:
    path_slug: str
    path_id: str
    path_group: str
    ingest_protocol: str
    playback_protocol: str
    player_engine: str
    ffmpeg_format: str
    supports_hls_proxy: bool
    readiness_backend: str  # "srs" or "mediamtx"

    def ingest_url(self, stream_key: str) -> str:
        if self.ingest_protocol == "rtmp":
            return f"rtmp://127.0.0.1:1935/live/{stream_key}"
        if self.ingest_protocol == "rtmps":
            return f"rtmps://127.0.0.1:1443/live/{stream_key}"
        if self.ingest_protocol == "srt":
            return f"srt://127.0.0.1:10080?streamid=#!::r=live/{stream_key},m=publish"
        if self.ingest_protocol == "rtsp":
            u, p = _get_mediamtx_credentials()
            return f"rtsp://{quote(u, safe='')}:{quote(p, safe='')}@127.0.0.1:8554/live/{stream_key}"
        if self.ingest_protocol == "rtsps":
            u, p = _get_mediamtx_credentials()
            return f"rtsps://{quote(u, safe='')}:{quote(p, safe='')}@127.0.0.1:8322/live/{stream_key}"
        if self.ingest_protocol == "whip":
            u, p = _get_mediamtx_credentials()
            prefix = "rtc" if self.path_slug == "whip_whep" else "hls"
            return f"http://{quote(u, safe='')}:{quote(p, safe='')}@127.0.0.1:8889/{prefix}/{stream_key}/whip"
        raise ValueError(f"Unsupported ingest_protocol: {self.ingest_protocol}")

    def mediamtx_path(self, stream_key: str) -> str:
        if self.ingest_protocol in {"rtsp", "rtsps"}:
            return f"live/{stream_key}"
        if self.ingest_protocol == "whip":
            if self.path_slug == "whip_whep":
                return f"rtc/{stream_key}"
            if self.playback_protocol == "hls":
                return f"whip_hls/{stream_key}"
            return f"hls/{stream_key}"
        return f"live/{stream_key}"

    def stream_url(self, stream_key: str, base_override: str | None = None) -> str:
        if self.playback_protocol == "hls":
            if self.readiness_backend == "mediamtx":
                base = (base_override or "http://127.0.0.1:8888").rstrip("/")
                return f"{base}/{self.mediamtx_path(stream_key)}/index.m3u8"
            base = (base_override or "http://127.0.0.1:8080/live").rstrip("/")
            return f"{base}/{stream_key}.m3u8"
        if self.playback_protocol == "whep":
            base = (base_override or "http://127.0.0.1:8889").rstrip("/")
            prefix = "rtc" if self.path_slug == "whip_whep" else "hls"
            return f"{base}/{prefix}/{stream_key}/whep"
        raise ValueError(f"Unsupported playback_protocol: {self.playback_protocol}")


PATH_SPECS: dict[str, PathSpec] = {
    "rtmp_hls": PathSpec("rtmp_hls", "path_a_rtmp_hls", "Path A", "rtmp", "hls", "mse", "flv", True, "srs"),
    "rtmps_hls": PathSpec("rtmps_hls", "path_a_rtmp_hls", "Path A", "rtmps", "hls", "mse", "flv", True, "srs"),
    "srt_hls": PathSpec("srt_hls", "path_a_rtmp_hls", "Path A", "srt", "hls", "mse", "mpegts", True, "srs"),
    "rtsp_hls": PathSpec("rtsp_hls", "path_b_rtsp_hls", "Path B", "rtsp", "hls", "mse", "rtsp", True, "mediamtx"),
    "rtsps_hls": PathSpec("rtsps_hls", "path_b_rtsp_hls", "Path B", "rtsps", "hls", "mse", "rtsp", True, "mediamtx"),
    "whip_hls": PathSpec("whip_hls", "path_c_whip_hls", "Path C", "whip", "hls", "mse", "whip", True, "mediamtx"),
    "whip_whep": PathSpec("whip_whep", "path_d_whip_whep", "Path D", "whip", "whep", "whep", "whip", False, "mediamtx"),
    "path_e_hls": PathSpec("path_e_hls", "path_e_whip_dual", "Path E", "whip", "hls", "mse", "whip", True, "mediamtx"),
    "path_e_whep": PathSpec("path_e_whep", "path_e_whip_dual", "Path E", "whip", "whep", "whep", "whip", False, "mediamtx"),
}


def get_path_spec(path_slug: str) -> PathSpec:
    if path_slug not in PATH_SPECS:
        raise ValueError(f"Unknown path_slug '{path_slug}'. Valid: {sorted(PATH_SPECS)}")
    return PATH_SPECS[path_slug]


def load_variations_registry(path: Path | None = None) -> dict[str, Any]:
    reg_path = path or (E2E_ROOT / "configs" / "variations.yaml")
    data = yaml.safe_load(reg_path.read_text(encoding="utf-8"))
    return data.get("variations", {})


def get_applicable_values(var_id: str, path_slug: str, registry: dict[str, Any] | None = None) -> list[Any]:
    reg = registry or load_variations_registry()
    if var_id not in reg:
        raise ValueError(f"Unknown variation '{var_id}'")
    spec = reg[var_id]
    app = spec.get("applicable_paths", "all")
    if app != "all" and path_slug not in app:
        return []
    if "path_codec_support" in spec:
        return list(spec["path_codec_support"].get(path_slug, []))
    if "automated_values" in spec:
        return list(spec["automated_values"])
    return list(spec.get("values", []))


def resolve_variation_trial(
    var_id: str,
    value: Any,
    default_media: Path,
    registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve media path and runner overrides for a single (var_id, value) trial."""
    reg = registry or load_variations_registry()
    spec = reg[var_id]
    media_path = default_media
    overrides: dict[str, Any] = {}

    if "fixture_map" in spec and str(value) in spec["fixture_map"]:
        cand = VAR_FIXTURES_ROOT / spec["fixture_map"][str(value)]
        if cand.exists():
            media_path = cand
    elif "fixture_pattern" in spec:
        cand = VAR_FIXTURES_ROOT / spec["fixture_pattern"].format(value=value)
        if cand.exists():
            media_path = cand

    if spec.get("type") == "media_fixture_and_duration":
        dur_map = spec.get("duration_map", {})
        if str(value) in dur_map:
            overrides["duration"] = int(dur_map[str(value)])
    elif spec.get("type") == "scenario_param":
        param = spec["param"]
        if str(value) != "uncapped":
            overrides[param] = int(value)
        elif param == "playable_impairment_kbps":
            overrides[param] = 0

    return {
        "var_id": var_id,
        "dimension": spec["dimension"],
        "value": value,
        "media_path": media_path,
        "overrides": overrides,
    }
