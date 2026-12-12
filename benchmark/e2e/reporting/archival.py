"""Archival, dependency-aware deletion preview & approved purge governance."""
from __future__ import annotations

import datetime as dt
from typing import Any

from pymongo.database import Database


def archive_benchmark_set(db: Database, benchmark_set_id: str, reason: str = "") -> dict[str, Any]:
    """Archive a Benchmark Set without deleting any runs, observations, or insights."""
    sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")
    now = dt.datetime.now(dt.timezone.utc)
    db["benchmark_sets"].update_one(
        {"benchmark_set_id": benchmark_set_id},
        {"$set": {"status": "archived", "archived_at": now, "archive_reason": reason, "pre_archive_status": sdoc["status"]}},
    )
    db["insights"].update_many(
        {"benchmark_set_id": benchmark_set_id, "lifecycle.status": "active"},
        {"$set": {"lifecycle.status": "archived"}},
    )
    return db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})  # type: ignore[return-value]


def restore_benchmark_set(db: Database, benchmark_set_id: str) -> dict[str, Any]:
    """Restore an archived Benchmark Set back to its pre-archive status."""
    sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")
    if sdoc.get("status") != "archived":
        raise RuntimeError(f"Cannot restore set '{benchmark_set_id}' from status '{sdoc.get('status')}'.")
    prev = sdoc.get("pre_archive_status") or "completed"
    db["benchmark_sets"].update_one({"benchmark_set_id": benchmark_set_id}, {"$set": {"status": prev}})
    db["insights"].update_many(
        {"benchmark_set_id": benchmark_set_id, "lifecycle.status": "archived"},
        {"$set": {"lifecycle.status": "active"}},
    )
    return db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})  # type: ignore[return-value]


def inspect_deletion_dependencies(db: Database, benchmark_set_id: str) -> dict[str, Any]:
    """Check all retention/reproducibility dependencies before permitting purge."""
    sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")

    tracker_id = sdoc["master_tracker_id"]
    tracker = db["master_trackers"].find_one({"master_tracker_id": tracker_id}, {"_id": 0}) or {}
    blockers: list[str] = []

    if tracker.get("baseline_set_id") == benchmark_set_id:
        blockers.append("designated_master_tracker_baseline")

    child_sets = [
        d["benchmark_set_id"]
        for d in db["benchmark_sets"].find({"master_tracker_id": tracker_id}, {"_id": 0})
        if d.get("benchmark_set_id") != benchmark_set_id
        and (d.get("parent_set_id") == benchmark_set_id or d.get("baseline_set_id") == benchmark_set_id)
    ]
    if child_sets:
        blockers.append(f"referenced_by_sets:{','.join(child_sets)}")

    ref_reports = [
        r["report_id"]
        for r in db["analysis_reports"].find({}, {"_id": 0})
        if benchmark_set_id in (r.get("benchmark_set_ids") or [])
        or r.get("reference_set_id") == benchmark_set_id
        or r.get("target_set_id") == benchmark_set_id
    ]
    if ref_reports:
        blockers.append(f"referenced_by_reports:{len(ref_reports)}")

    return {
        "benchmark_set_id": benchmark_set_id,
        "eligible_for_purge": len(blockers) == 0,
        "blockers": blockers,
        "counts": {
            "sweeps": db["sweeps"].count_documents({"benchmark_set_id": benchmark_set_id}),
            "e2e_runs": db["e2e_runs"].count_documents({"benchmark_set_id": benchmark_set_id}),
            "metric_observations": db["metric_observations"].count_documents({"benchmark_set_id": benchmark_set_id}),
            "insights": db["insights"].count_documents({"benchmark_set_id": benchmark_set_id}),
        },
    }


def preview_deletion(db: Database, benchmark_set_id: str) -> dict[str, Any]:
    """Dependency-aware deletion preview; transitions eligible sets to pending_deletion_review only if requested."""
    return inspect_deletion_dependencies(db, benchmark_set_id)


def approve_and_purge_set(
    db: Database,
    benchmark_set_id: str,
    approved_by: str,
    confirm: bool = False,
) -> dict[str, Any]:
    """Purge a set only with explicit confirm=True and zero dependency blockers, writing an audit trail."""
    if not confirm:
        raise PermissionError("Purge aborted: explicit confirm=True approval is required.")
    deps = inspect_deletion_dependencies(db, benchmark_set_id)
    if not deps["eligible_for_purge"]:
        raise RuntimeError(f"Deletion blocked by dependencies: {deps['blockers']}")

    sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})
    assert sdoc is not None
    now = dt.datetime.now(dt.timezone.utc)

    del_obs = db["metric_observations"].delete_many({"benchmark_set_id": benchmark_set_id}).deleted_count
    del_runs = db["e2e_runs"].delete_many({"benchmark_set_id": benchmark_set_id}).deleted_count
    del_sweeps = db["sweeps"].delete_many({"benchmark_set_id": benchmark_set_id}).deleted_count
    del_ins = db["insights"].delete_many({"benchmark_set_id": benchmark_set_id}).deleted_count

    db["benchmark_sets"].update_one(
        {"benchmark_set_id": benchmark_set_id},
        {"$set": {"status": "purged", "purged_at": now, "purged_by": approved_by}},
    )
    audit_doc = {
        "report_id": f"audit_purge_{benchmark_set_id}_{int(now.timestamp())}",
        "report_type": "deletion_audit",
        "master_tracker_id": sdoc["master_tracker_id"],
        "benchmark_set_ids": [benchmark_set_id],
        "approved_by": approved_by,
        "deleted_counts": {"observations": del_obs, "runs": del_runs, "sweeps": del_sweeps, "insights": del_ins},
        "generated_at": now,
        "schema_version": "1.0.0",
    }
    db["analysis_reports"].replace_one({"report_id": audit_doc["report_id"]}, audit_doc, upsert=True)
    return audit_doc
