"""Master Tracker management APIs (master_trackers collection)."""
from __future__ import annotations

import datetime as dt
from typing import Any

from pymongo.database import Database

PERMITTED_TRACKER_UPDATE_FIELDS = {"name", "description", "status", "baseline_set_id", "latest_set_id"}


def create_master_tracker(
    db: Database,
    master_tracker_id: str,
    name: str,
    description: str = "",
    scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a unique Master Tracker initiative document."""
    if db["master_trackers"].find_one({"master_tracker_id": master_tracker_id}):
        raise ValueError(f"Master Tracker '{master_tracker_id}' already exists.")
    now = dt.datetime.now(dt.timezone.utc)
    doc: dict[str, Any] = {
        "master_tracker_id": master_tracker_id,
        "name": name,
        "description": description,
        "status": "active",
        "scope": scope
        or {
            "path_catalogue_version": "1.0.0",
            "variation_catalogue_version": "1.0.0",
            "metric_catalogue_version": "1.0.0",
            "registered_path_variant_count": 9,
            "variation_count": 13,
            "primary_metric_count": 23,
            "insight_category_count": 16,
        },
        "baseline_set_id": None,
        "latest_set_id": None,
        "created_at": now,
        "updated_at": now,
        "schema_version": "1.0.0",
    }
    db["master_trackers"].insert_one(doc)
    return doc


def get_master_tracker(db: Database, master_tracker_id: str) -> dict[str, Any] | None:
    return db["master_trackers"].find_one({"master_tracker_id": master_tracker_id}, {"_id": 0})


def update_master_tracker(
    db: Database,
    master_tracker_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    """Update only permitted Master Tracker metadata fields."""
    tracker = get_master_tracker(db, master_tracker_id)
    if tracker is None:
        raise ValueError(f"Master Tracker '{master_tracker_id}' not found.")
    bad_keys = set(updates.keys()) - PERMITTED_TRACKER_UPDATE_FIELDS
    if bad_keys:
        raise ValueError(f"Permitted fields only; cannot update: {sorted(bad_keys)}")

    for ptr_field in ("baseline_set_id", "latest_set_id"):
        if ptr_field in updates and updates[ptr_field] is not None:
            sdoc = db["benchmark_sets"].find_one(
                {"benchmark_set_id": updates[ptr_field], "master_tracker_id": master_tracker_id}
            )
            if not sdoc:
                raise ValueError(f"Invalid {ptr_field} '{updates[ptr_field]}' for tracker '{master_tracker_id}'.")

    clean = {k: v for k, v in updates.items()}
    clean["updated_at"] = dt.datetime.now(dt.timezone.utc)
    db["master_trackers"].update_one({"master_tracker_id": master_tracker_id}, {"$set": clean})
    return get_master_tracker(db, master_tracker_id)  # type: ignore[return-value]


def list_sets_for_tracker(db: Database, master_tracker_id: str) -> list[dict[str, Any]]:
    """Retrieve all Benchmark Sets belonging to a Master Tracker ordered by set_number."""
    docs = list(db["benchmark_sets"].find({"master_tracker_id": master_tracker_id}, {"_id": 0}))
    return sorted(docs, key=lambda d: int(d.get("set_number", 0)))


def resolve_active_tracker_and_set(
    db: Database,
    master_tracker_id: str | None = None,
    benchmark_set_id: str | None = None,
) -> tuple[str | None, str | None]:
    """Lookup helper for explicit or single active Master Tracker & Benchmark Set."""
    mt_id = master_tracker_id
    if not mt_id:
        t = db["master_trackers"].find_one({"status": "active"}, {"_id": 0})
        if t:
            mt_id = t["master_tracker_id"]
            if not benchmark_set_id:
                benchmark_set_id = t.get("latest_set_id")
    elif not benchmark_set_id:
        t = get_master_tracker(db, mt_id)
        if t:
            benchmark_set_id = t.get("latest_set_id")
    return mt_id, benchmark_set_id


def resolve_executable_tracker_and_set(
    db: Database,
    master_tracker_id: str | None = None,
    benchmark_set_id: str | None = None,
    verify_snapshot: bool = False,
    e2e_root: Any = None,
) -> tuple[str, str]:
    """Safe execution resolver: auto-resolves ONLY when exactly 1 executable set exists."""
    executable_statuses = {"validated", "running", "partial"}
    if master_tracker_id and benchmark_set_id:
        sdoc = db["benchmark_sets"].find_one(
            {"master_tracker_id": master_tracker_id, "benchmark_set_id": benchmark_set_id},
            {"_id": 0},
        )
        if not sdoc:
            raise ValueError(f"Benchmark Set '{benchmark_set_id}' under '{master_tracker_id}' not found.")
    elif not master_tracker_id and not benchmark_set_id:
        eligible = [
            s for s in db["benchmark_sets"].find({}, {"_id": 0})
            if s.get("status") in executable_statuses
        ]
        if len(eligible) == 0:
            raise RuntimeError("No executable Benchmark Set found (status must be validated, running, or partial).")
        if len(eligible) > 1:
            ids = [s["benchmark_set_id"] for s in eligible]
            raise RuntimeError(f"Multiple executable Benchmark Sets found ({ids}); specify --master-tracker-id and --benchmark-set-id explicitly.")
        sdoc = eligible[0]
    else:
        raise ValueError("Specify both master_tracker_id and benchmark_set_id, or omit both for single-set auto-resolution.")

    if sdoc.get("status") not in executable_statuses:
        raise RuntimeError(f"Benchmark Set '{sdoc['benchmark_set_id']}' is in non-executable status '{sdoc.get('status')}'.")

    if verify_snapshot:
        from benchmark_set import build_configuration_snapshot
        live_hash = build_configuration_snapshot(e2e_root=e2e_root).get("overall_snapshot_hash")
        frozen_hash = sdoc.get("configuration_snapshot", {}).get("overall_snapshot_hash")
        if frozen_hash and live_hash != frozen_hash:
            raise RuntimeError(
                f"Configuration snapshot drift detected for '{sdoc['benchmark_set_id']}': create a new Benchmark Set."
            )

    return sdoc["master_tracker_id"], sdoc["benchmark_set_id"]
