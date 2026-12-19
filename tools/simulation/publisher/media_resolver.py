"""Resolve, download from web, or derive local portrait/landscape media fixtures."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any
from urllib.parse import urlparse
import urllib.request
import zipfile

SIM_ROOT = Path(__file__).resolve().parent.parent
MEDIA_ROOT = SIM_ROOT / "media"
MANIFEST_PATH = MEDIA_ROOT / "manifest.json"
DOWNLOADED_DIR = MEDIA_ROOT / "fixtures" / "downloaded"
PORTRAIT_DIR = MEDIA_ROOT / "fixtures" / "portrait"


def _load_manifest(manifest_path: Path = MANIFEST_PATH) -> list[dict[str, Any]]:
    if not manifest_path.exists():
        return []
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return data.get("assets", [])


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_media_from_url(
    url: str,
    dest_path: Path,
    expected_sha256: str | None = None,
    timeout_s: int = 120,
) -> Path:
    """Download a media file (or zip archive containing mp4/mkv) from the web."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.exists() and dest_path.stat().st_size > 0:
        return dest_path

    parsed = urlparse(url)
    is_zip = parsed.path.lower().endswith(".zip")
    tmp_path = dest_path.with_suffix(dest_path.suffix + (".zip.part" if is_zip else ".part"))

    req = urllib.request.Request(url, headers={"User-Agent": "OpalLive-SimPublisher/1.0"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp, tmp_path.open("wb") as out:
        shutil.copyfileobj(resp, out)

    if is_zip:
        with zipfile.ZipFile(tmp_path, "r") as zf:
            media_members = [m for m in zf.namelist() if m.lower().endswith((".mp4", ".mkv", ".mov", ".ts"))]
            if not media_members:
                tmp_path.unlink(missing_ok=True)
                raise RuntimeError(f"Zip archive from {url} contained no supported media files.")
            member = media_members[0]
            with zf.open(member) as src, dest_path.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        tmp_path.unlink(missing_ok=True)
    else:
        tmp_path.replace(dest_path)

    if expected_sha256:
        actual = _sha256_file(dest_path)
        if actual.lower() != expected_sha256.lower():
            raise RuntimeError(f"SHA-256 mismatch for {dest_path}: expected {expected_sha256}, got {actual}")

    return dest_path


def _parse_asset_dims(res_str: str | None) -> tuple[int, int] | None:
    if not res_str or "x" not in str(res_str).lower():
        return None
    parts = str(res_str).lower().split("x", 1)
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None


def _derive_portrait_fixture(source_path: Path, width: int, height: int) -> Path:
    """Create a cached portrait fixture (cropped/scaled to WxH) from an existing source."""
    out_path = PORTRAIT_DIR / f"{width}x{height}" / "source.mkv"
    if out_path.exists() and out_path.stat().st_size > 0:
        return out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"
    cmd = [
        "ffmpeg", "-y", "-i", str(source_path),
        "-t", "30",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "copy",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Failed to derive portrait fixture {out_path}: {res.stderr[-400:]}")
    return out_path


def resolve_media_source(
    config: dict[str, Any],
    width: int,
    height: int,
    manifest_path: Path = MANIFEST_PATH,
) -> Path:
    """Resolve local media, or download/derive multi-resolution portrait/landscape media."""
    exe = config.get("execution", {})
    pub = config.get("publisher", {})
    orientation = pub.get("video", {}).get("orientation", "landscape")
    scaling = bool(pub.get("video", {}).get("scaling", True))
    fps = int(pub.get("video", {}).get("fps", 30))
    audio_codec = pub.get("audio", {}).get("codec", "aac")
    download_if_missing = bool(exe.get("download_if_missing", True))

    # 1. Explicit local path
    explicit_path = str(exe.get("media_path") or "").strip()
    if explicit_path:
        p = Path(explicit_path)
        if not p.is_absolute():
            p = MEDIA_ROOT / p
        if not p.exists():
            raise FileNotFoundError(f"Configured execution.media_path not found: {p}")
        return p

    # 2. Explicit web URL
    explicit_url = str(exe.get("media_url") or "").strip()
    if explicit_url:
        filename = Path(urlparse(explicit_url).path).name or "custom_media.mp4"
        if filename.lower().endswith(".zip"):
            filename = filename[:-4]
        return download_media_from_url(explicit_url, DOWNLOADED_DIR / filename)

    assets = _load_manifest(manifest_path)

    # 3. Explicit manifest asset ID
    media_id = str(exe.get("media_id") or "").strip()
    if media_id:
        for asset in assets:
            if asset.get("id") == media_id:
                local = MEDIA_ROOT / asset["localPath"]
                if local.exists():
                    return local
                dl_url = str(asset.get("downloadUrl") or "")
                if download_if_missing and dl_url and dl_url != "not_applicable":
                    return download_media_from_url(dl_url, local, asset.get("sha256"))
                raise FileNotFoundError(f"Media asset '{media_id}' not found locally at {local} and cannot be downloaded.")
        raise ValueError(f"Unknown execution.media_id '{media_id}' in {manifest_path}")

    # 4. Portrait fixture cache check
    if orientation == "portrait":
        cached_portrait = PORTRAIT_DIR / f"{width}x{height}" / "source.mkv"
        if cached_portrait.exists() and cached_portrait.stat().st_size > 0:
            return cached_portrait

    # 5. Match manifest asset by fps & resolution (normalize landscape dim comparison for portrait target)
    target_long, target_short = max(width, height), min(width, height)
    best_local: Path | None = None
    best_downloadable: dict[str, Any] | None = None

    def _asset_fps(asset: dict[str, Any]) -> float:
        raw_fps = str(asset.get("frameRate") or "30").split("/")[0].split()[0]
        try:
            return float(raw_fps)
        except ValueError:
            return 30.0

    def _score_candidate(asset: dict[str, Any]) -> tuple[int, int, int]:
        dims = _parse_asset_dims(asset.get("resolution"))
        a_long, a_short = (max(dims), min(dims)) if dims else (0, 0)
        a_fps = _asset_fps(asset)
        fps_match = 1 if (fps >= 50 and a_fps >= 50) or (fps < 50 and a_fps < 50) else 0
        exact_res = 1 if (a_long == target_long and a_short == target_short) else 0
        # For high FPS (>=50), genuine >=50fps source outranks exact resolution with 30fps
        primary = (fps_match, exact_res) if fps >= 50 else (exact_res, fps_match)
        # Prefer >= target resolution without huge downscale mismatch, then highest pixel count
        pixels = a_long * a_short
        return (*primary, pixels)

    local_candidates = []
    download_candidates = []
    for asset in assets:
        if not asset.get("localPath"):
            continue
        dims = _parse_asset_dims(asset.get("resolution"))
        if not dims:
            continue
        local = MEDIA_ROOT / asset["localPath"]
        score = _score_candidate(asset)
        if local.exists():
            local_candidates.append((score, local, asset))
        else:
            dl_url = str(asset.get("downloadUrl") or "")
            if dl_url and dl_url != "not_applicable":
                download_candidates.append((score, asset))

    # Exact resolution+fps match locally takes priority; otherwise check downloadable exact/fps match before fallback
    local_candidates.sort(key=lambda item: item[0], reverse=True)
    download_candidates.sort(key=lambda item: item[0], reverse=True)

    if local_candidates and local_candidates[0][0][:2] == (1, 1):
        best_local = local_candidates[0][1]
    elif download_candidates and download_candidates[0][0][:2] == (1, 1):
        best_downloadable = download_candidates[0][1]
    elif fps >= 50 and download_candidates and download_candidates[0][0][0] == 1:
        # Prefer downloading genuine 60fps source (e.g. 1080p60) over duplicating 30fps frames
        best_downloadable = download_candidates[0][1]
    elif local_candidates:
        best_local = local_candidates[0][1]
    elif download_candidates:
        best_downloadable = download_candidates[0][1]

    chosen_source: Path | None = best_local
    if chosen_source is None and best_downloadable is not None and download_if_missing:
        target_local = MEDIA_ROOT / best_downloadable["localPath"]
        chosen_source = download_media_from_url(
            best_downloadable["downloadUrl"],
            target_local,
            best_downloadable.get("sha256"),
        )

    # 6. Fallback to canonical Media-02 (Opus) or Media-01 (AAC)
    if chosen_source is None:
        preferred_id = "Media-02" if audio_codec == "opus" else "Media-01"
        for cid in (preferred_id, "Media-01", "Media-02"):
            for asset in assets:
                if asset.get("id") == cid:
                    local = MEDIA_ROOT / asset["localPath"]
                    if local.exists():
                        chosen_source = local
                        break
            if chosen_source is not None:
                break

    if chosen_source is None:
        raise FileNotFoundError(
            "No local or downloadable media asset found in tools/simulation/media/manifest.json. "
            "Provide execution.media_path or execution.media_url."
        )

    # If portrait is requested and scaling is disabled, derive a true portrait source file
    if orientation == "portrait" and not scaling:
        return _derive_portrait_fixture(chosen_source, width, height)

    return chosen_source
