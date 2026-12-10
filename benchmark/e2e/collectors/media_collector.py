"""ffprobe-based media/bitstream collector for Phase 5 (MQ-03, MQ-08, MQ-09, MQ-12, MQ-13)."""
from __future__ import annotations

import json
import subprocess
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
