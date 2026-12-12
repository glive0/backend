"""Idempotent MongoDB persistence boundary with partial-persistence reconciliation."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml
from pymongo.database import Database

from mongo_init import METRIC_DEFINITIONS

EXPECTED_METRIC_IDS = [m["metric_id"] for m in METRIC_DEFINITIONS]
EXPECTED_METRIC_META = {m["metric_id"]: m for m in METRIC_DEFINITIONS}
ALLOWED_QUALITIES = {"direct", "approximate", "not_measured"}
ALLOWED_STATUSES = {"ok", "not_applicable", "not_measured", "invalid"}


def load_metric_catalogue(db: Database | None = None) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Load authoritative metric catalogue from MongoDB metric_definitions with static fallback."""
    if db is not None:
        try:
            docs = list(db["metric_definitions"].find({}, {"_id": 0}))
            if docs:
                ids = [d["metric_id"] for d in docs if "metric_id" in d]
                meta = {d["metric_id"]: d for d in docs if "metric_id" in d}
                return ids, meta
        except Exception:
            pass
    return list(EXPECTED_METRIC_IDS), dict(EXPECTED_METRIC_META)


def serialize_metric_observations(
    run_id: str,
    metrics_doc: dict[str, Any],
    run_meta: dict[str, Any],
    metric_ids: list[str] | None = None,
    metric_meta: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Serialize all expected metric_observations documents, preserving null/status semantics."""
    ids = metric_ids or EXPECTED_METRIC_IDS
    meta_map = metric_meta or EXPECTED_METRIC_META
    combined = {}
    combined.update(metrics_doc.get("ux_metrics", {}))
    combined.update(metrics_doc.get("media_quality_metrics", {}))

    ts = run_meta.get("timestamp") or dt.datetime.now(dt.timezone.utc)
    obs_list: list[dict[str, Any]] = []
    for mid in ids:
        meta = meta_map[mid]
        entry = combined.get(mid)
        if entry is None:
            val, quality, status = None, "not_measured", "not_measured"
        else:
            val = entry.get("value")
            quality = entry.get("quality", "not_measured")
            status = entry.get("status", "not_measured")
        if quality not in ALLOWED_QUALITIES:
            raise ValueError(f"Invalid quality '{quality}' for {mid}")
        if status not in ALLOWED_STATUSES:
            raise ValueError(f"Invalid status '{status}' for {mid}")

        numeric_val = float(val) if (status == "ok" and isinstance(val, (int, float)) and not isinstance(val, bool)) else None
        obs_list.append({
            "run_id": run_id,
            "metric_id": mid,
            "category": meta["category"],
            "name": meta["name"],
            "value": val if status == "ok" else None,
            "numeric_value": numeric_val,
            "unit": meta["unit"],
            "quality": quality,
            "status": status,
            "sweep_id": run_meta.get("sweep_id"),
            "master_tracker_id": run_meta.get("master_tracker_id"),
            "benchmark_set_id": run_meta.get("benchmark_set_id"),
            "path_slug": run_meta.get("path_slug"),
            "timestamp": ts,
            "git_commit": run_meta.get("provenance", {}).get("git_commit"),
            "variation": run_meta.get("variation"),
            "config_dims": run_meta.get("config", {}),
            "srs_tuning": run_meta.get("server_config_snapshot", {}).get("srs", {}),
            "is_valid": bool(run_meta.get("execution_validity", {}).get("player_session_valid", True)),
            "schema_version": "1.0.0",
        })
    return obs_list


def persist_run(
    db: Database | None,
    run_dir: Path,
    run_meta: dict[str, Any],
) -> dict[str, Any]:
    """Persist e2e_runs + all expected metric_observations idempotently; never raise on DB failure."""
    run_id = run_meta["run_id"]
    metrics_file = run_dir / "metrics.json"
    metrics_doc = json.loads(metrics_file.read_text(encoding="utf-8"))
    metric_ids, metric_meta = load_metric_catalogue(db)
    observations = serialize_metric_observations(run_id, metrics_doc, run_meta, metric_ids, metric_meta)

    prev_attempts = int(run_meta.get("persistence_status", {}).get("attempts", 0))
    status_record: dict[str, Any] = {
        "state": "pending",
        "expected_metric_count": len(metric_ids),
        "persisted_metric_count": 0,
        "missing_metric_ids": list(metric_ids),
        "attempts": prev_attempts + 1,
        "last_error": None,
    }

    if db is None:
        status_record["state"] = "failed"
        status_record["last_error"] = "MongoDB database handle is unavailable"
        return status_record

    try:
        run_doc = {k: v for k, v in run_meta.items() if k not in {"ux_metrics", "media_quality_metrics"}}
        run_doc["persistence_status"] = status_record
        db["e2e_runs"].replace_one({"run_id": run_id}, run_doc, upsert=True)

        persisted_ids: list[str] = []
        missing_ids: list[str] = []
        last_err: str | None = None
        for obs in observations:
            try:
                db["metric_observations"].replace_one(
                    {"run_id": run_id, "metric_id": obs["metric_id"]}, obs, upsert=True
                )
                persisted_ids.append(obs["metric_id"])
            except Exception as exc:
                missing_ids.append(obs["metric_id"])
                last_err = str(exc)

        status_record["persisted_metric_count"] = len(persisted_ids)
        status_record["missing_metric_ids"] = missing_ids
        status_record["last_error"] = last_err
        if not missing_ids:
            status_record["state"] = "complete"
        elif persisted_ids:
            status_record["state"] = "partial"
        else:
            status_record["state"] = "failed"

        db["e2e_runs"].update_one({"run_id": run_id}, {"$set": {"persistence_status": status_record}})
    except Exception as exc:
        status_record["state"] = "failed"
        status_record["last_error"] = str(exc)

    return status_record


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_info(repo_root: Path) -> tuple[str | None, str | None]:
    try:
        sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=repo_root, text=True).strip()
        branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=repo_root, text=True).strip()
        return sha or None, branch or None
    except Exception:
        return None, None


def build_run_metadata_from_dir(run_dir: Path, e2e_root: Path | None = None) -> dict[str, Any]:
    """Build authoritative e2e_runs metadata document from run_dir artifacts."""
    root = e2e_root or Path(__file__).resolve().parent.parent
    repo_root = root.parent.parent

    cfg_path = run_dir / "config.resolved.yaml"
    env_path = run_dir / "environment.json"
    metrics_path = run_dir / "metrics.json"
    stage_path = run_dir / "stage_summaries.json"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8-sig")) if cfg_path.exists() else {}
    env = json.loads(env_path.read_text(encoding="utf-8-sig")) if env_path.exists() else {}
    metrics_doc = json.loads(metrics_path.read_text(encoding="utf-8-sig")) if metrics_path.exists() else {}
    stage_doc = json.loads(stage_path.read_text(encoding="utf-8-sig")) if stage_path.exists() else {}

    now_utc = dt.datetime.now(dt.timezone.utc)
    git_sha, git_branch = _git_info(repo_root)
    src = cfg.get("media", {}).get("source", {})
    pub = cfg.get("publisher", {})
    enc = pub.get("encoding", {})
    viewers = cfg.get("viewers", [])
    viewer_count = sum(int(v.get("count", 1)) for v in viewers) if viewers else None
    path_id = cfg.get("path", {}).get("id", "")
    ingest = pub.get("ingest_protocol", "")
    playback = viewers[0].get("protocol", "") if viewers else ""
    path_slug = stage_doc.get("path_slug") or (f"{ingest}_{playback}" if ingest and playback else path_id)

    candidate_refs: list[tuple[str, str]] = [
        ("config.resolved.yaml", "resolved_config"),
        ("environment.json", "environment"),
        ("events.ndjson", "events_log"),
        ("metrics.json", "metrics_json"),
        ("stage_summaries.json", "stage_summaries"),
        ("summary.md", "summary_md"),
        ("raw/media/latest_segment.ts", "hls_segment_baseline"),
        ("raw/media_imp/latest_segment.ts", "hls_segment_impaired"),
        ("raw/media_imp_playable/latest_segment.ts", "hls_segment_impaired_playable"),
    ]
    raw_player_dir = run_dir / "raw" / "player"
    if raw_player_dir.exists():
        for pf in sorted(raw_player_dir.glob("*.json")):
            candidate_refs.append((f"raw/player/{pf.name}", "player_raw"))

    evidence_refs: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for fname, atype in candidate_refs:
        if fname in seen_files:
            continue
        fpath = run_dir / fname
        if fpath.exists():
            seen_files.add(fname)
            evidence_refs.append({
                "run_dir_rel": f"runs/{run_dir.name}",
                "filename": fname,
                "artifact_type": atype,
                "sha256": _sha256_file(fpath),
                "size_bytes": fpath.stat().st_size,
            })

    prov_flags = stage_doc.get("provenance_flags", {})
    is_derived = bool(
        prov_flags.get("is_derived_media")
        or (raw_player_dir / "viewer_marker.json").exists()
    )
    provenance: dict[str, Any] = {
        "git_commit": git_sha,
        "git_branch": git_branch,
        "resolved_config_sha256": _sha256_file(cfg_path) if cfg_path.exists() else None,
        "framework_version": "0.1.0",
        "collector_version": "0.1.0",
        "media_fixture_id": src.get("fixture_id"),
        "is_derived_media": is_derived,
    }
    if prov_flags.get("derived_fixture_id"):
        provenance["derived_fixture_id"] = prov_flags["derived_fixture_id"]

    evidence_summary = stage_doc.get("evidence_summary") or {
        "artifact_count": len(evidence_refs),
        "raw_player_files": sorted(p.name for p in raw_player_dir.glob("*.json")) if raw_player_dir.exists() else [],
    }
    if "artifact_count" not in evidence_summary:
        evidence_summary["artifact_count"] = len(evidence_refs)

    ux02_ok = metrics_doc.get("ux_metrics", {}).get("UX-02", {}).get("value") == 100.0
    sweep_id = stage_doc.get("sweep_id") or cfg.get("scenario", {}).get("sweep_id")
    master_tracker_id = stage_doc.get("master_tracker_id") or cfg.get("scenario", {}).get("master_tracker_id")
    benchmark_set_id = stage_doc.get("benchmark_set_id") or cfg.get("scenario", {}).get("benchmark_set_id")
    if not master_tracker_id or not benchmark_set_id:
        try:
            from master_tracker import resolve_active_tracker_and_set
            from mongo_client import create_mongo_client, get_e2e_database
            _c = create_mongo_client()
            try:
                _mt, _bs = resolve_active_tracker_and_set(get_e2e_database(_c), master_tracker_id, benchmark_set_id)
                master_tracker_id = master_tracker_id or _mt
                benchmark_set_id = benchmark_set_id or _bs
            finally:
                _c.close()
        except Exception:
            pass
    variation = stage_doc.get("variation") or cfg.get("variation")
    run_doc: dict[str, Any] = {
        "run_id": run_dir.name,
        "trial_id": stage_doc.get("trial_id") or run_dir.name,
        "attempt_number": int(stage_doc.get("attempt_number", 1)),
        "retry_of_run_id": stage_doc.get("retry_of_run_id"),
        "sweep_id": sweep_id,
        "master_tracker_id": master_tracker_id,
        "benchmark_set_id": benchmark_set_id,
        "timestamp": now_utc,
        "status": stage_doc.get("run_status", "completed"),
        "path_slug": path_slug,
        "variation": variation,
        "config": {
            "publisher_type": pub.get("type"),
            "resolution": src.get("resolution"),
            "fps": src.get("fps"),
            "video_codec": src.get("video_codec"),
            "audio_codec": src.get("audio_codec"),
            "video_bitrate_kbps": enc.get("video_bitrate_kbps"),
            "audio_bitrate_kbps": enc.get("audio_bitrate_kbps"),
            "gop_frames": enc.get("gop_frames"),
            "viewers": viewer_count,
            "duration_sec": cfg.get("scenario", {}).get("duration_sec"),
        },
        "environment": {
            "python_version": env.get("python_version"),
            "ffmpeg_version": env.get("ffmpeg_version"),
            "docker_version": env.get("docker_version"),
        },
        "compute_capacity": {"cpu_cores": os.cpu_count()},
        "server_config_snapshot": {"srs": {"hls_fragment": 2, "hls_window": 10}},
        "deployment_topology": {
            "infra_deployment_mode": cfg.get("infrastructure", {}).get("deployment_mode"),
            "player_deployment_mode": cfg.get("player", {}).get("deployment_mode"),
        },
        "provenance": provenance,
        "execution_validity": {
            "ingest_verified": True,
            "publisher_healthy": True,
            "player_session_valid": bool(ux02_ok),
            "invalidating_errors": [],
        },
        "evidence_refs": evidence_refs,
        "evidence_summary": evidence_summary,
        "schema_version": "1.0.0",
        "created_at": now_utc,
    }
    if stage_doc.get("stage_summaries"):
        run_doc["stage_summaries"] = stage_doc["stage_summaries"]
    return run_doc


def persist_run_from_dir(run_dir: Path, db_name: str = "e2e_metrics") -> dict[str, Any]:
    from mongo_client import create_mongo_client, get_e2e_database

    run_meta = build_run_metadata_from_dir(run_dir)
    client = None
    try:
        client = create_mongo_client()
        db = get_e2e_database(client, db_name=db_name)
        status = persist_run(db, run_dir, run_meta)
    except Exception as exc:
        status = {
            "state": "failed",
            "expected_metric_count": len(EXPECTED_METRIC_IDS),
            "persisted_metric_count": 0,
            "missing_metric_ids": list(EXPECTED_METRIC_IDS),
            "attempts": 1,
            "last_error": str(exc),
        }
    finally:
        if client is not None:
            client.close()
    (run_dir / "persistence_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def upsert_sweep(db: Database | None, sweep_doc: dict[str, Any]) -> bool:
    """Create or update a sweep document in MongoDB Atlas."""
    if db is None:
        return False
    db["sweeps"].replace_one({"sweep_id": sweep_doc["sweep_id"]}, sweep_doc, upsert=True)
    return True


def save_analysis_report(db: Database | None, report_doc: dict[str, Any]) -> bool:
    """Persist an analysis_reports document in MongoDB Atlas (MongoDB-only report store)."""
    if db is None:
        return False
    db["analysis_reports"].replace_one({"report_id": report_doc["report_id"]}, report_doc, upsert=True)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Persist a completed E2E run directory to MongoDB Atlas.")
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    status = persist_run_from_dir(args.run_dir)
    print(json.dumps(status, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
