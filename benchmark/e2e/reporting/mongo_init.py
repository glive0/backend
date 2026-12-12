"""Idempotent initialization of e2e_metrics collections, indexes, and reference data."""
from __future__ import annotations

from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database

CORE_COLLECTIONS = (
    "sweeps",
    "e2e_runs",
    "metric_observations",
    "analysis_reports",
    "metric_definitions",
    "pipeline_paths",
    "variation_definitions",
)

METRIC_DEFINITIONS: list[dict[str, Any]] = [
    {"metric_id": "UX-01", "name": "Playback Startup Time", "category": "UX", "unit": "ms", "description": "Delay between playback initiation and first presented video frame", "optimization_direction": "lower_is_better", "phase": 1},
    {"metric_id": "UX-02", "name": "Playback Startup Success Rate", "category": "UX", "unit": "%", "description": "Percentage of cold-start trials rendering first frame within timeout", "optimization_direction": "higher_is_better", "phase": 1},
    {"metric_id": "UX-03", "name": "Glass-to-Glass Latency", "category": "UX", "unit": "ms", "description": "Source-to-viewer end-to-end delay", "optimization_direction": "lower_is_better", "phase": 5},
    {"metric_id": "UX-04", "name": "Buffering Frequency", "category": "UX", "unit": "count", "description": "Count of distinct post-startup buffer-exhaustion episodes", "optimization_direction": "lower_is_better", "phase": 1},
    {"metric_id": "UX-05", "name": "Buffering Duration", "category": "UX", "unit": "ms", "description": "Cumulative post-startup buffering duration", "optimization_direction": "lower_is_better", "phase": 1},
    {"metric_id": "UX-06", "name": "Playback Stall Frequency", "category": "UX", "unit": "count", "description": "Count of currentTime freezes > threshold without waiting event", "optimization_direction": "lower_is_better", "phase": 6},
    {"metric_id": "UX-07", "name": "Playback Interruption Frequency", "category": "UX", "unit": "count", "description": "Count of stream-level drops or fatal player errors", "optimization_direction": "lower_is_better", "phase": 6},
    {"metric_id": "UX-08", "name": "Playback Stability", "category": "UX", "unit": "%", "description": "Percentage of scheduled active viewing time free of buffering, stalls, and interruptions", "optimization_direction": "higher_is_better", "phase": 6},
    {"metric_id": "UX-09", "name": "Recovery Time", "category": "UX", "unit": "ms", "description": "Time from controlled interruption trigger to stable playback resumption", "optimization_direction": "lower_is_better", "phase": 6},
    {"metric_id": "UX-10", "name": "Recovery Success Rate", "category": "UX", "unit": "%", "description": "Percentage of interruption trials recovering within timeout", "optimization_direction": "higher_is_better", "phase": 6},
    {"metric_id": "UX-11", "name": "A/V Synchronization", "category": "UX", "unit": "ms", "description": "Audio/video presentation timing offset and drift", "optimization_direction": "lower_abs_is_better", "phase": 5},
    {"metric_id": "UX-12", "name": "Network Adaptability", "category": "UX", "unit": "delta", "description": "Playback continuity and bitrate/FPS adaptation under network impairment", "optimization_direction": "contextual", "phase": 6},
    {"metric_id": "UX-13", "name": "Playback Control Responsiveness", "category": "UX", "unit": "ms", "description": "Delay from UI control action to media state change", "optimization_direction": "lower_is_better", "phase": 6},
    {"metric_id": "UX-16", "name": "Concurrent Viewer Performance", "category": "UX", "unit": "vector", "description": "Viewer-side UX/Quality behavior as concurrent viewer count N scales", "optimization_direction": "higher_is_better", "phase": 4},
    {"metric_id": "MQ-01", "name": "Delivered Video Resolution", "category": "MQ", "unit": "px", "description": "Actual decoded/rendered video dimensions", "optimization_direction": "match_source", "phase": 1},
    {"metric_id": "MQ-02", "name": "Delivered Video FPS", "category": "MQ", "unit": "fps", "description": "Actual rendered frame rate at the player", "optimization_direction": "match_source", "phase": 1},
    {"metric_id": "MQ-03", "name": "Delivered Video Bitrate", "category": "MQ", "unit": "kbps", "description": "Actual received/decoded video bitrate at viewer", "optimization_direction": "match_target", "phase": 5},
    {"metric_id": "MQ-04", "name": "Video Frame Drop Rate", "category": "MQ", "unit": "%", "description": "Percentage of decoded frames dropped by player/renderer", "optimization_direction": "lower_is_better", "phase": 1},
    {"metric_id": "MQ-07", "name": "Audio Continuity", "category": "MQ", "unit": "%", "description": "Percentage of active playback time with continuous non-starved audio", "optimization_direction": "higher_is_better", "phase": 5},
    {"metric_id": "MQ-08", "name": "Delivered Audio Format", "category": "MQ", "unit": "codec", "description": "Actual delivered audio codec, sample rate, and channels", "optimization_direction": "match_expected", "phase": 3},
    {"metric_id": "MQ-09", "name": "Media Integrity", "category": "MQ", "unit": "errors", "description": "Absence of decode errors, corrupt frames, or invalid tracks", "optimization_direction": "lower_is_better", "phase": 5},
    {"metric_id": "MQ-12", "name": "GOP and Keyframe Consistency", "category": "MQ", "unit": "s", "description": "Actual delivered keyframe interval", "optimization_direction": "match_source", "phase": 5},
    {"metric_id": "MQ-13", "name": "Media Timestamp Continuity", "category": "MQ", "unit": "count", "description": "PTS/DTS monotonicity without unexpected jumps or resets", "optimization_direction": "lower_is_better", "phase": 5},
]

PIPELINE_PATHS: list[dict[str, Any]] = [
    {"path_slug": "rtmp_hls", "path_group": "Path A", "ingest_protocol": "rtmp", "infrastructure": ["srs"], "transcoding": "none", "playback_protocol": "hls", "dual_delivery_parent": None},
    {"path_slug": "rtmps_hls", "path_group": "Path A", "ingest_protocol": "rtmps", "infrastructure": ["srs"], "transcoding": "none", "playback_protocol": "hls", "dual_delivery_parent": None},
    {"path_slug": "srt_hls", "path_group": "Path A", "ingest_protocol": "srt", "infrastructure": ["srs"], "transcoding": "none", "playback_protocol": "hls", "dual_delivery_parent": None},
    {"path_slug": "rtsp_hls", "path_group": "Path B", "ingest_protocol": "rtsp", "infrastructure": ["mediamtx", "srs"], "transcoding": "none", "playback_protocol": "hls", "dual_delivery_parent": None},
    {"path_slug": "rtsps_hls", "path_group": "Path B", "ingest_protocol": "rtsps", "infrastructure": ["mediamtx", "srs"], "transcoding": "none", "playback_protocol": "hls", "dual_delivery_parent": None},
    {"path_slug": "whip_hls", "path_group": "Path C", "ingest_protocol": "whip", "infrastructure": ["mediamtx", "srs"], "transcoding": "opus_to_aac", "playback_protocol": "hls", "dual_delivery_parent": None},
    {"path_slug": "whip_whep", "path_group": "Path D", "ingest_protocol": "whip", "infrastructure": ["mediamtx"], "transcoding": "none", "playback_protocol": "whep", "dual_delivery_parent": None},
    {"path_slug": "path_e_hls", "path_group": "Path E", "ingest_protocol": "whip", "infrastructure": ["mediamtx", "srs"], "transcoding": "opus_to_aac", "playback_protocol": "hls", "dual_delivery_parent": "Path E"},
    {"path_slug": "path_e_whep", "path_group": "Path E", "ingest_protocol": "whip", "infrastructure": ["mediamtx"], "transcoding": "none", "playback_protocol": "whep", "dual_delivery_parent": "Path E"},
]

VARIATION_DEFINITIONS: list[dict[str, Any]] = [
    {"var_id": "VAR-01", "dimension": "fps", "sweep_values": [24, 30, 50, 60]},
    {"var_id": "VAR-02", "dimension": "resolution", "sweep_values": ["640x360", "854x480", "1280x720", "1920x1080"]},
    {"var_id": "VAR-03", "dimension": "codec", "sweep_values": ["H.264+AAC", "H.264+Opus", "VP8+Opus", "VP9+Opus", "AV1+Opus"]},
    {"var_id": "VAR-04", "dimension": "video_bitrate_kbps", "sweep_values": [500, 1000, 2500, 4000, 6000]},
    {"var_id": "VAR-05", "dimension": "gop_frames", "sweep_values": [30, 60, 120]},
    {"var_id": "VAR-06", "dimension": "audio_bitrate_kbps", "sweep_values": [64, 128, 192, 256]},
    {"var_id": "VAR-07", "dimension": "viewers", "sweep_values": [1, 5, 10, 25]},
    {"var_id": "VAR-08", "dimension": "downlink_cap_kbps", "sweep_values": ["uncapped", 2500, 1200, 600]},
    {"var_id": "VAR-09", "dimension": "duration_sec", "sweep_values": ["30s", "5m"]},
    {"var_id": "VAR-10", "dimension": "publisher_type", "sweep_values": ["ffmpeg", "obs", "rootencoder", "haishinkit", "browser_whip"]},
    {"var_id": "VAR-11", "dimension": "rate_control_bframes", "sweep_values": ["cbr_bf0", "vbr_bf0", "vbr_bf2"]},
    {"var_id": "VAR-12", "dimension": "uplink_cap_kbps", "sweep_values": ["uncapped", 2500, 1000]},
    {"var_id": "VAR-13", "dimension": "audio_sample_rate_channels", "sweep_values": ["44100_stereo", "48000_mono", "44100_mono"]},
]


def ensure_collections_and_indexes(db: Database) -> dict[str, list[str]]:
    existing = set(db.list_collection_names())
    for name in CORE_COLLECTIONS:
        if name not in existing:
            db.create_collection(name)

    index_specs: dict[str, list[IndexModel]] = {
        "sweeps": [
            IndexModel([("sweep_id", ASCENDING)], unique=True, name="uniq_sweep_id"),
            IndexModel([("status", ASCENDING), ("created_at", DESCENDING)], name="idx_status_created"),
        ],
        "e2e_runs": [
            IndexModel([("run_id", ASCENDING)], unique=True, name="uniq_run_id"),
            IndexModel([("sweep_id", ASCENDING), ("timestamp", DESCENDING)], name="idx_sweep_ts"),
            IndexModel([("path_slug", ASCENDING), ("timestamp", DESCENDING)], name="idx_path_ts"),
            IndexModel([("provenance.git_commit", ASCENDING), ("timestamp", DESCENDING)], name="idx_commit_ts"),
        ],
        "metric_observations": [
            IndexModel([("run_id", ASCENDING), ("metric_id", ASCENDING)], unique=True, name="uniq_run_metric"),
            IndexModel([("metric_id", ASCENDING), ("is_valid", ASCENDING), ("path_slug", ASCENDING), ("timestamp", DESCENDING)], name="idx_metric_valid_path_ts"),
            IndexModel([("metric_id", ASCENDING), ("is_valid", ASCENDING), ("variation.var_id", ASCENDING), ("variation.value", ASCENDING)], name="idx_metric_valid_var"),
            IndexModel([("metric_id", ASCENDING), ("is_valid", ASCENDING), ("git_commit", ASCENDING)], name="idx_metric_valid_commit"),
        ],
        "analysis_reports": [
            IndexModel([("report_id", ASCENDING)], unique=True, name="uniq_report_id"),
            IndexModel([("report_type", ASCENDING), ("generated_at", DESCENDING)], name="idx_type_gen"),
            IndexModel([("sweep_id", ASCENDING), ("report_type", ASCENDING)], name="idx_sweep_type"),
        ],
        "metric_definitions": [IndexModel([("metric_id", ASCENDING)], unique=True, name="uniq_metric_id")],
        "pipeline_paths": [IndexModel([("path_slug", ASCENDING)], unique=True, name="uniq_path_slug")],
        "variation_definitions": [IndexModel([("var_id", ASCENDING)], unique=True, name="uniq_var_id")],
    }

    created: dict[str, list[str]] = {}
    for col_name, models in index_specs.items():
        created[col_name] = db[col_name].create_indexes(models)
    return created


def _seed_collection_safe(db: Database, col_name: str, key_field: str, docs: list[dict[str, Any]]) -> dict[str, int]:
    col = db[col_name]
    inserted = 0
    matched = 0
    conflicts: list[str] = []
    for doc in docs:
        key = {key_field: doc[key_field]}
        existing = col.find_one(key, {"_id": 0})
        if existing is None:
            col.insert_one(dict(doc))
            inserted += 1
        elif existing == doc:
            matched += 1
        else:
            conflicts.append(f"{col_name}[{doc[key_field]}]")
    if conflicts:
        raise ValueError(f"Conflicting reference records detected (not overwritten): {', '.join(conflicts)}")
    return {"inserted": inserted, "matched": matched, "total": col.count_documents({})}


def seed_reference_collections(db: Database) -> dict[str, dict[str, int]]:
    assert len(METRIC_DEFINITIONS) == 23
    assert len(PIPELINE_PATHS) == 9
    assert len(VARIATION_DEFINITIONS) == 13
    return {
        "metric_definitions": _seed_collection_safe(db, "metric_definitions", "metric_id", METRIC_DEFINITIONS),
        "pipeline_paths": _seed_collection_safe(db, "pipeline_paths", "path_slug", PIPELINE_PATHS),
        "variation_definitions": _seed_collection_safe(db, "variation_definitions", "var_id", VARIATION_DEFINITIONS),
    }


def main() -> int:
    import json
    import sys
    from mongo_client import create_mongo_client, get_e2e_database, ping_mongo

    client = create_mongo_client()
    try:
        if not ping_mongo(client):
            print("MongoDB ping failed", file=sys.stderr)
            return 1
        db = get_e2e_database(client)
        indexes = ensure_collections_and_indexes(db)
        seeded = seed_reference_collections(db)
        print(json.dumps({"collections": list(indexes.keys()), "seeded": seeded}, indent=2))
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
