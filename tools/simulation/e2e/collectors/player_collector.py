"""Persists and normalizes collector.js observations without duplicating browser control (MED-20)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def save_player_telemetry(raw_report: dict[str, Any] | None, out_path: Path, protocol: str, target_url: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "protocol": protocol,
        "target_url": target_url,
        "telemetry": raw_report or {
            "startup_time_ms": None,
            "first_frame_method": None,
            "buffering_events": [],
            "errors": [{"message": "collector_missing"}],
            "samples": [],
        },
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
