"""FFmpeg-driven 20-parameter Publisher Simulator for OpalLive (SRS + MediaMTX)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

PUBLISHER_ROOT = Path(__file__).resolve().parent
SIM_ROOT = PUBLISHER_ROOT.parent
if str(PUBLISHER_ROOT) not in sys.path:
    sys.path.insert(0, str(PUBLISHER_ROOT))
if str(SIM_ROOT / "e2e" / "resolver") not in sys.path:
    sys.path.insert(0, str(SIM_ROOT / "e2e" / "resolver"))

from config_loader import DEFAULT_CONFIG_PATH, load_and_validate_config, parse_set_overrides  # noqa: E402
from ffmpeg_builder import build_ffmpeg_command  # noqa: E402
from media_resolver import resolve_media_source  # noqa: E402
from path_registry import get_path_spec  # noqa: E402

DEFAULT_MEDIA = SIM_ROOT / "media" / "fixtures" / "canonical" / "Media-01" / "source.mkv"


def build_publish_command(
    path_slug: str,
    stream_key: str,
    media_path: Path = DEFAULT_MEDIA,
    duration_s: int = 30,
    gop_frames: int = 30,
    strict_gop: bool = False,
) -> list[str]:
    """Legacy helper preserved for simple path-slug invocations."""
    spec = get_path_spec(path_slug)
    overrides = {
        "publisher": {
            "transport": {"protocol": spec.ingest_protocol},
            "video": {"fps": 30, "gop_seconds": max(1, round(gop_frames / 30))},
        },
        "execution": {
            "path_slug": path_slug,
            "stream_key": stream_key,
            "duration_seconds": duration_s,
            "strict_gop": strict_gop,
        },
    }
    resolved = load_and_validate_config(overrides=overrides)
    return build_ffmpeg_command(resolved, media_path)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="20-parameter FFmpeg Publisher Simulator for OpalLive (RootEncoder/HaishinKit aligned)."
    )
    parser.add_argument("--profile", default=None, help="Named profile under configs/profiles/ (e.g. default_720p30, low_360p30, high_1080p30, ultra_hd_4k30).")
    parser.add_argument("--scenario", type=Path, default=None, help="Path to scenario YAML overriding default.yaml.")
    parser.add_argument("--defaults", type=Path, default=DEFAULT_CONFIG_PATH, help="Path to default.yaml.")
    parser.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        help="Dotted override (e.g. --set video.resolution=720x1280 --set video.orientation=portrait --set transport.protocol=whip).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print resolved config and FFmpeg command without executing.")
    parser.add_argument("--json", action="store_true", help="Emit resolved config + command as JSON during --dry-run.")
    args = parser.parse_args()

    scenario_path = args.scenario
    if scenario_path is None and args.profile:
        name = args.profile if args.profile.endswith(".yaml") else f"{args.profile}.yaml"
        scenario_path = PUBLISHER_ROOT / "configs" / "profiles" / name
        if not scenario_path.exists():
            raise FileNotFoundError(f"Unknown profile '{args.profile}': expected {scenario_path}")

    override_dict = parse_set_overrides(args.overrides) if args.overrides else None
    resolved = load_and_validate_config(
        scenario_path=scenario_path,
        overrides=override_dict,
        default_path=args.defaults,
    )
    media_path = resolve_media_source(resolved.raw, resolved.width, resolved.height)
    cmd = build_ffmpeg_command(resolved, media_path)

    for warn in resolved.warnings:
        print(f"[WARN] {warn}", file=sys.stderr)

    if args.dry_run:
        if args.json:
            print(json.dumps({
                "path_slug": resolved.path_slug,
                "resolution": f"{resolved.width}x{resolved.height}",
                "media_path": str(media_path),
                "warnings": resolved.warnings,
                "config": resolved.raw,
                "command": cmd,
            }, indent=2))
        else:
            print(f"Path:   {resolved.path_slug}")
            print(f"Media:  {media_path}")
            print(f"Target: {resolved.width}x{resolved.height} ({resolved.raw['publisher']['video']['orientation']})")
            print("Cmd:    " + " ".join(cmd))
        return 0

    return subprocess.run(cmd, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
