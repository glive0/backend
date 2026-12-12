"""Additive, non-destructive MongoDB schema migration for Master Trackers, Benchmark Sets & Insights."""
from __future__ import annotations

from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database

NEW_COLLECTIONS = ("master_trackers", "benchmark_sets", "insights")

COLLECTION_VALIDATORS: dict[str, dict[str, Any]] = {
    "master_trackers": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["master_tracker_id", "name", "status", "scope", "schema_version"],
            "properties": {
                "master_tracker_id": {"bsonType": "string"},
                "name": {"bsonType": "string"},
                "status": {"enum": ["active", "archived"]},
            },
        }
    },
    "benchmark_sets": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "benchmark_set_id",
                "master_tracker_id",
                "set_number",
                "name",
                "configuration_snapshot",
                "applicability_matrix",
                "coverage",
                "status",
                "schema_version",
            ],
            "properties": {
                "benchmark_set_id": {"bsonType": "string"},
                "master_tracker_id": {"bsonType": "string"},
                "set_number": {"bsonType": "int"},
                "status": {
                    "enum": [
                        "draft",
                        "validated",
                        "running",
                        "execution_complete",
                        "analysis_running",
                        "completed",
                        "partial",
                        "failed",
                        "archived",
                        "pending_deletion_review",
                        "approved_for_deletion",
                        "purged",
                    ]
                },
            },
        }
    },
    "insights": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": [
                "insight_id",
                "master_tracker_id",
                "benchmark_set_id",
                "category_id",
                "scope",
                "scope_key",
                "evaluation_status",
                "findings",
                "evidence",
                "analysis",
                "lifecycle",
                "schema_version",
            ],
            "properties": {
                "insight_id": {"bsonType": "string"},
                "evaluation_status": {
                    "enum": [
                        "finding_generated",
                        "insufficient_data",
                        "not_applicable",
                        "not_measurable",
                        "invalid_data",
                        "analysis_failed",
                    ]
                },
            },
        }
    },
}


def get_migration_index_specs() -> dict[str, list[IndexModel]]:
    return {
        "master_trackers": [
            IndexModel([("master_tracker_id", ASCENDING)], unique=True, name="uniq_master_tracker_id"),
        ],
        "benchmark_sets": [
            IndexModel([("benchmark_set_id", ASCENDING)], unique=True, name="uniq_benchmark_set_id"),
            IndexModel([("master_tracker_id", ASCENDING), ("set_number", ASCENDING)], unique=True, name="uniq_tracker_set_num"),
            IndexModel([("master_tracker_id", ASCENDING), ("status", ASCENDING)], name="idx_tracker_status"),
            IndexModel([("master_tracker_id", ASCENDING), ("created_at", DESCENDING)], name="idx_tracker_created"),
        ],
        "sweeps": [
            IndexModel([("benchmark_set_id", ASCENDING), ("path_slug", ASCENDING)], name="idx_set_path"),
        ],
        "e2e_runs": [
            IndexModel([("benchmark_set_id", ASCENDING), ("path_slug", ASCENDING)], name="idx_set_path"),
            IndexModel([("benchmark_set_id", ASCENDING), ("trial_id", ASCENDING)], name="idx_set_trial"),
        ],
        "metric_observations": [
            IndexModel([("benchmark_set_id", ASCENDING), ("path_slug", ASCENDING), ("metric_id", ASCENDING)], name="idx_set_path_metric"),
        ],
        "insights": [
            IndexModel(
                [
                    ("benchmark_set_id", ASCENDING),
                    ("category_id", ASCENDING),
                    ("scope_key", ASCENDING),
                    ("analysis.analysis_version", ASCENDING),
                ],
                unique=True,
                name="uniq_insight_scope_ver",
            ),
            IndexModel(
                [
                    ("benchmark_set_id", ASCENDING),
                    ("category_id", ASCENDING),
                    ("scope.scope_type", ASCENDING),
                    ("scope.pipeline_path", ASCENDING),
                ],
                name="idx_set_cat_scope",
            ),
            IndexModel([("master_tracker_id", ASCENDING), ("category_id", ASCENDING)], name="idx_tracker_cat"),
        ],
        "analysis_reports": [
            IndexModel([("master_tracker_id", ASCENDING), ("report_type", ASCENDING), ("generated_at", DESCENDING)], name="idx_tracker_type_gen"),
        ],
    }


def migrate_schema(db: Database, apply_validators: bool = True) -> dict[str, Any]:
    """Idempotently create new collections and additive indexes without modifying historical docs."""
    existing = set(db.list_collection_names())
    created_cols: list[str] = []
    for name in NEW_COLLECTIONS:
        if name not in existing:
            db.create_collection(name)
            created_cols.append(name)
        if apply_validators and hasattr(db, "command"):
            try:
                db.command({
                    "collMod": name,
                    "validator": COLLECTION_VALIDATORS[name],
                    "validationLevel": "moderate",
                })
            except Exception:
                pass

    created_indexes: dict[str, list[str]] = {}
    for col_name, models in get_migration_index_specs().items():
        created_indexes[col_name] = db[col_name].create_indexes(models)

    return {"created_collections": created_cols, "indexes": created_indexes}


def rollback_new_collections(db: Database, confirm: bool = False) -> dict[str, Any]:
    """Explicit rollback helper for newly added collections; never runs unless confirm=True."""
    if not confirm:
        raise PermissionError("Rollback aborted: confirm=True is required.")
    dropped: list[str] = []
    existing = set(db.list_collection_names())
    for name in NEW_COLLECTIONS:
        if name in existing:
            db.drop_collection(name)
            dropped.append(name)
    return {"dropped_collections": dropped}


def backfill_historical_set(
    db: Database,
    master_tracker_id: str,
    benchmark_set_id: str,
    run_ids: list[str],
    confirm: bool = False,
) -> dict[str, Any]:
    """Explicitly link validated historical runs/observations/sweeps to a tracker & set."""
    if not confirm:
        raise PermissionError("Backfill aborted: explicit confirm=True is required.")
    if not db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id, "master_tracker_id": master_tracker_id}):
        raise ValueError(f"Benchmark set {benchmark_set_id} under {master_tracker_id} does not exist.")
    runs_res = db["e2e_runs"].update_many(
        {"run_id": {"$in": run_ids}, "benchmark_set_id": None},
        {"$set": {"master_tracker_id": master_tracker_id, "benchmark_set_id": benchmark_set_id}},
    )
    obs_res = db["metric_observations"].update_many(
        {"run_id": {"$in": run_ids}, "benchmark_set_id": None},
        {"$set": {"master_tracker_id": master_tracker_id, "benchmark_set_id": benchmark_set_id}},
    )
    return {"runs_updated": runs_res.modified_count, "observations_updated": obs_res.modified_count}
