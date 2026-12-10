"""Generates separate derived FFmpeg marker fixtures without modifying canonical Media-01/Media-02 (MED-25)."""
from __future__ import annotations

from pathlib import Path


def build_marker_fixture_command(source_path: Path, output_path: Path, duration_sec: int = 30) -> list[str]:
    """Build FFmpeg command to burn wall-clock/frame timecode into a separate derived fixture."""
    vf = "drawtext=text='%{pts\\:hms}':x=20:y=20:fontsize=36:fontcolor=white:box=1:boxcolor=black@0.7"
    return [
        "ffmpeg", "-y", "-i", str(source_path),
        "-t", str(duration_sec),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-g", "60",
        "-c:a", "copy",
        str(output_path),
    ]
