"""Unit and integration tests for Master Tracker, Benchmark Sets, 16-Category Insights, Cross-Set Analytics & Archival."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "analytics"))
sys.path.insert(0, str(E2E_ROOT / "orchestrator"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))

from archival import (  # noqa: E402
    approve_and_purge_set,
    archive_benchmark_set,
    inspect_deletion_dependencies,
    restore_benchmark_set,
)
from benchmark_set import (  # noqa: E402
    create_benchmark_set,
    refresh_set_coverage_and_status,
    transition_benchmark_set,
    update_set_configuration,
)
from cross_analytics import compare_benchmark_sets, generate_set_report  # noqa: E402
from insight_base import persist_insight_idempotently  # noqa: E402
from insights_engine import INSIGHT_REGISTRY, evaluate_category, evaluate_insights_for_path, evaluate_insights_for_set  # noqa: E402
import matrix_sweep  # noqa: E402
from master_tracker import (  # noqa: E402
    create_master_tracker,
    list_sets_for_tracker,
    resolve_executable_tracker_and_set,
    update_master_tracker,
)
from mongo_migration import backfill_historical_set, migrate_schema, rollback_new_collections  # noqa: E402
from mongo_sink import build_run_metadata_from_dir, persist_run  # noqa: E402


class _DeleteResult:
    def __init__(self, n: int) -> None:
        self.deleted_count = n


class _UpdateResult:
    def __init__(self, n: int) -> None:
        self.modified_count = n


def _matches(doc: dict[str, Any], flt: dict[str, Any]) -> bool:
    for k, v in flt.items():
        # Support dotted key lookup
        cur: Any = doc
        for part in k.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                cur = None
                break
        if isinstance(v, dict) and "$in" in v:
            if cur not in v["$in"]:
                return False
        elif isinstance(cur, list):
            if v not in cur:
                return False
        elif cur != v:
            return False
    return True


class _InMemCollection:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []
        self.indexes: list[str] = []

    def create_indexes(self, models: list[Any]) -> list[str]:
        names = [m.document["name"] for m in models]
        for n in names:
            if n not in self.indexes:
                self.indexes.append(n)
        return names

    def find_one(self, flt: dict[str, Any], proj: dict[str, Any] | None = None) -> dict[str, Any] | None:
        for d in self.docs:
            if _matches(d, flt):
                return dict(d)
        return None

    def find(self, flt: dict[str, Any], proj: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return [dict(d) for d in self.docs if _matches(d, flt)]

    def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(dict(doc))

    def replace_one(self, flt: dict[str, Any], doc: dict[str, Any], upsert: bool = False) -> None:
        for i, d in enumerate(self.docs):
            if _matches(d, flt):
                self.docs[i] = dict(doc)
                return
        if upsert:
            self.docs.append(dict(doc))

    def update_one(self, flt: dict[str, Any], upd: dict[str, Any]) -> _UpdateResult:
        cnt = 0
        for d in self.docs:
            if _matches(d, flt):
                for k, v in upd.get("$set", {}).items():
                    if "." in k:
                        p0, p1 = k.split(".", 1)
                        d.setdefault(p0, {})[p1] = v
                    else:
                        d[k] = v
                cnt += 1
                break
        return _UpdateResult(cnt)

    def update_many(self, flt: dict[str, Any], upd: dict[str, Any]) -> _UpdateResult:
        cnt = 0
        for d in self.docs:
            if _matches(d, flt):
                for k, v in upd.get("$set", {}).items():
                    if "." in k:
                        p0, p1 = k.split(".", 1)
                        d.setdefault(p0, {})[p1] = v
                    else:
                        d[k] = v
                cnt += 1
        return _UpdateResult(cnt)

    def delete_many(self, flt: dict[str, Any]) -> _DeleteResult:
        keep = [d for d in self.docs if not _matches(d, flt)]
        deleted = len(self.docs) - len(keep)
        self.docs = keep
        return _DeleteResult(deleted)

    def count_documents(self, flt: dict[str, Any]) -> int:
        return sum(1 for d in self.docs if _matches(d, flt))


class _InMemDB:
    def __init__(self) -> None:
        self._cols: dict[str, _InMemCollection] = {}

    def list_collection_names(self) -> list[str]:
        return list(self._cols.keys())

    def create_collection(self, name: str) -> _InMemCollection:
        self._cols.setdefault(name, _InMemCollection())
        return self._cols[name]

    def drop_collection(self, name: str) -> None:
        self._cols.pop(name, None)

    def __getitem__(self, name: str) -> _InMemCollection:
        return self._cols.setdefault(name, _InMemCollection())


def _seed_sample_run(db: _InMemDB, tracker_id: str, set_id: str, run_id: str, path_slug: str, ux01: float, mq02: float, resolution: str = "1280x720") -> None:
    db["e2e_runs"].insert_one({
        "run_id": run_id,
        "master_tracker_id": tracker_id,
        "benchmark_set_id": set_id,
        "sweep_id": f"swp_{set_id}_{path_slug}",
        "path_slug": path_slug,
        "variation": {"var_id": "VAR-01", "value": 30},
        "config": {"resolution": resolution, "fps": 30, "video_codec": "h264", "audio_codec": "aac", "viewers": 1},
        "deployment_topology": {"infra_deployment_mode": "local", "player_deployment_mode": "local"},
        "status": "completed",
        "persistence_status": {"state": "complete"},
        "execution_validity": {"player_session_valid": True},
    })
    for idx in range(1, 15):
        mid = f"UX-{idx:02d}" if idx < 14 else "UX-16"
        val: Any = ux01 if mid == "UX-01" else (100.0 if mid in {"UX-02", "UX-08", "UX-10"} else ({"viewers_launched": 2, "viewers_started": 2, "avg_fps": mq02} if mid == "UX-16" else ({"fps_delta": -1.5} if mid == "UX-12" else 10.0)))
        db["metric_observations"].insert_one({
            "run_id": run_id, "master_tracker_id": tracker_id, "benchmark_set_id": set_id,
            "sweep_id": f"swp_{set_id}_{path_slug}", "path_slug": path_slug, "metric_id": mid,
            "variation": {"var_id": "VAR-01", "value": 30},
            "value": val, "numeric_value": val if isinstance(val, (int, float)) else None,
            "quality": "approximate" if mid in {"UX-06", "UX-08", "UX-11"} else "direct",
            "status": "ok",
        })
    for mid in ("MQ-01", "MQ-02", "MQ-03", "MQ-04", "MQ-07", "MQ-08", "MQ-09", "MQ-12", "MQ-13"):
        val2: Any = resolution if mid == "MQ-01" else (mq02 if mid == "MQ-02" else ({"codec": "aac"} if mid == "MQ-08" else 100.0))
        db["metric_observations"].insert_one({
            "run_id": run_id, "master_tracker_id": tracker_id, "benchmark_set_id": set_id,
            "sweep_id": f"swp_{set_id}_{path_slug}", "path_slug": path_slug, "metric_id": mid,
            "variation": {"var_id": "VAR-01", "value": 30},
            "value": val2, "numeric_value": val2 if isinstance(val2, (int, float)) else None,
            "quality": "approximate" if mid == "MQ-03" else "direct",
            "status": "ok",
        })


class MasterTrackerAndInsightsTests(unittest.TestCase):
    def test_migration_and_guarded_rollback_and_backfill(self) -> None:
        db = _InMemDB()
        res = migrate_schema(db, apply_validators=False)
        self.assertEqual(set(res["created_collections"]), {"master_trackers", "benchmark_sets", "insights"})
        self.assertIn("uniq_insight_scope_ver", db["insights"].indexes)

        with self.assertRaises(PermissionError):
            rollback_new_collections(db, confirm=False)
        with self.assertRaises(PermissionError):
            backfill_historical_set(db, "MT-001", "MT-001-SET-001", ["r1"], confirm=False)

    def test_master_tracker_and_benchmark_set_lifecycle(self) -> None:
        db = _InMemDB()
        migrate_schema(db, apply_validators=False)

        mt = create_master_tracker(db, "MT-001", "Streaming Pipeline E2E Benchmark")
        self.assertEqual(mt["master_tracker_id"], "MT-001")
        with self.assertRaises(ValueError):
            create_master_tracker(db, "MT-001", "Duplicate")
        with self.assertRaises(ValueError):
            update_master_tracker(db, "MT-001", {"baseline_set_id": "MT-001-SET-999"})

        s1 = create_benchmark_set(db, "MT-001", 1, "Original Baseline", set_type="baseline", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])
        self.assertEqual(s1["benchmark_set_id"], "MT-001-SET-001")
        self.assertEqual(s1["coverage"]["expected_runs"], 4)
        self.assertEqual(s1["coverage"]["expected_paths"], 1)

        s2 = create_benchmark_set(db, "MT-001", 2, "Infra V2", set_type="improvement", parent_set_id="MT-001-SET-001", baseline_set_id="MT-001-SET-001", path_slugs=["whip_whep"], var_ids=["VAR-08"])
        self.assertFalse(s2["applicability_matrix"][0]["applicable"])
        self.assertEqual(s2["coverage"]["expected_runs"], 0)

        sets = list_sets_for_tracker(db, "MT-001")
        self.assertEqual([s["set_number"] for s in sets], [1, 2])

        transition_benchmark_set(db, "MT-001-SET-001", "running")
        with self.assertRaises(RuntimeError):
            update_set_configuration(db, "MT-001-SET-001", {})

    def test_all_16_insights_provenance_and_idempotency(self) -> None:
        self.assertEqual(len(INSIGHT_REGISTRY), 16)
        db = _InMemDB()
        migrate_schema(db, apply_validators=False)
        create_master_tracker(db, "MT-001", "Benchmark")
        create_benchmark_set(db, "MT-001", 1, "Baseline", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])
        db["sweeps"].insert_one({"sweep_id": "swp_MT-001-SET-001_rtmp_hls", "benchmark_set_id": "MT-001-SET-001", "path_slug": "rtmp_hls", "status": "completed"})

        for i in range(1, 5):
            _seed_sample_run(db, "MT-001", "MT-001-SET-001", f"run_{i}", "rtmp_hls", ux01=2400.0 - i * 50, mq02=28.0 + i * 0.2)

        insights = evaluate_insights_for_set(db, "MT-001", "MT-001-SET-001")
        by_cat = {d["category_id"]: d for d in insights if d["scope"]["scope_type"] == "benchmark_set"}
        self.assertEqual(len(by_cat), 16)
        self.assertEqual(by_cat["INS-01"]["evaluation_status"], "finding_generated")
        self.assertEqual(by_cat["INS-10"]["evaluation_status"], "insufficient_data")  # No CPU telemetry
        self.assertEqual(by_cat["INS-12"]["evaluation_status"], "not_applicable")  # No approved thresholds
        self.assertEqual(by_cat["INS-13"]["evaluation_status"], "not_applicable")  # Single path only
        self.assertEqual(len(by_cat["INS-01"]["evidence"]["source_run_ids"]), 4)

        # Idempotent re-evaluation keeps 1 active doc per scope+version
        evaluate_category(db, "MT-001", "MT-001-SET-001", "INS-01", {"scope_type": "benchmark_set"})
        self.assertEqual(db["insights"].count_documents({"benchmark_set_id": "MT-001-SET-001", "category_id": "INS-01", "scope_key": "benchmark_set", "lifecycle.status": "active"}), 1)

        # Supersession when version changes
        v2_doc = dict(by_cat["INS-01"])
        v2_doc["insight_id"] = v2_doc["insight_id"].replace("v1.0.0", "v2.0.0")
        v2_doc["analysis"] = dict(v2_doc["analysis"], analysis_version="2.0.0")
        v2_doc["lifecycle"] = {"status": "active", "supersedes_insight_id": None}
        persist_insight_idempotently(db, v2_doc)
        self.assertEqual(v2_doc["lifecycle"]["supersedes_insight_id"], by_cat["INS-01"]["insight_id"])

        # Refresh coverage -> set becomes completed
        generate_set_report(db, "MT-001", "MT-001-SET-001", "benchmark_set_summary")
        refreshed = refresh_set_coverage_and_status(db, "MT-001-SET-001")
        self.assertEqual(refreshed["status"], "completed")

    def test_cross_set_comparability_and_archival_governance(self) -> None:
        db = _InMemDB()
        migrate_schema(db, apply_validators=False)
        create_master_tracker(db, "MT-001", "Benchmark")
        create_benchmark_set(db, "MT-001", 1, "Set 1 Baseline", set_type="baseline", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])
        create_benchmark_set(db, "MT-001", 2, "Set 2 Optimized", set_type="improvement", parent_set_id="MT-001-SET-001", baseline_set_id="MT-001-SET-001", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])
        create_benchmark_set(db, "MT-001", 3, "Set 3 Incomparable", set_type="improvement", parent_set_id="MT-001-SET-001", baseline_set_id="MT-001-SET-001", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])

        _seed_sample_run(db, "MT-001", "MT-001-SET-001", "r_s1", "rtmp_hls", ux01=2500.0, mq02=28.0)
        _seed_sample_run(db, "MT-001", "MT-001-SET-002", "r_s2", "rtmp_hls", ux01=1800.0, mq02=29.8)
        _seed_sample_run(db, "MT-001", "MT-001-SET-003", "r_s3", "rtmp_hls", ux01=1800.0, mq02=29.8, resolution="1920x1080")

        cmp_ok = compare_benchmark_sets(db, "MT-001", "MT-001-SET-001", "MT-001-SET-002")
        self.assertEqual(cmp_ok["overall_classification"], "improved")
        self.assertEqual(cmp_ok["metric_comparisons"]["UX-01"]["classification"], "improved")

        cmp_bad = compare_benchmark_sets(db, "MT-001", "MT-001-SET-001", "MT-001-SET-003")
        self.assertEqual(cmp_bad["overall_classification"], "not_comparable")

        # Archival preserves data & blocks baseline deletion
        archive_benchmark_set(db, "MT-001-SET-001", reason="retire")
        self.assertEqual(db["e2e_runs"].count_documents({"benchmark_set_id": "MT-001-SET-001"}), 1)
        deps_base = inspect_deletion_dependencies(db, "MT-001-SET-001")
        self.assertFalse(deps_base["eligible_for_purge"])
        self.assertIn("designated_master_tracker_baseline", deps_base["blockers"])
        with self.assertRaises(RuntimeError):
            approve_and_purge_set(db, "MT-001-SET-001", approved_by="admin", confirm=True)

        restore_benchmark_set(db, "MT-001-SET-001")
        self.assertEqual(db["benchmark_sets"].find_one({"benchmark_set_id": "MT-001-SET-001"})["status"], "draft")

    def test_safe_resolution_exclusions_and_retry_reconciliation(self) -> None:
        db = _InMemDB()
        migrate_schema(db, apply_validators=False)
        create_master_tracker(db, "MT-001", "Benchmark")

        # 0 executable sets -> raises
        with self.assertRaises(RuntimeError):
            resolve_executable_tracker_and_set(db)

        # Full 9-path x 13-var matrix = 359 runs
        s1 = create_benchmark_set(db, "MT-001", 1, "Full Baseline")
        self.assertEqual(s1["coverage"]["expected_runs"], 359)
        self.assertEqual(s1["coverage"]["pending_runs"], 359)

        # Exclusions: path/var (-4) + value (-1) = 354
        s_ex = create_benchmark_set(
            db, "MT-001", 2, "With Exclusions",
            excluded_vars=[("rtmp_hls", "VAR-01")],
            excluded_values={("rtmp_hls", "VAR-02"): ["640x360"]},
        )
        self.assertEqual(s_ex["coverage"]["expected_runs"], 354)

        # 1 validated set -> auto-resolves; >1 -> raises
        transition_benchmark_set(db, "MT-001-SET-001", "validated")
        self.assertEqual(resolve_executable_tracker_and_set(db, verify_snapshot=True), ("MT-001", "MT-001-SET-001"))
        transition_benchmark_set(db, "MT-001-SET-002", "validated")
        with self.assertRaises(RuntimeError):
            resolve_executable_tracker_and_set(db)

        # Retry accounting invariant on a 4-trial set
        s3 = create_benchmark_set(db, "MT-001", 3, "Retry Test", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])
        transition_benchmark_set(db, "MT-001-SET-003", "running")
        # Trial 1: completed; Trial 2: attempt 1 failed, attempt 2 running -> counts in_progress_runs; Trial 3: failed; Trial 4: pending
        _seed_sample_run(db, "MT-001", "MT-001-SET-003", "r_t1", "rtmp_hls", 2100.0, 29.0)
        db["e2e_runs"].update_one({"run_id": "r_t1"}, {"$set": {"trial_id": "t1", "attempt_number": 1}})
        db["e2e_runs"].insert_one({"run_id": "r_t2_1", "trial_id": "t2", "attempt_number": 1, "benchmark_set_id": "MT-001-SET-003", "path_slug": "rtmp_hls", "status": "failed"})
        db["e2e_runs"].insert_one({"run_id": "r_t2_2", "trial_id": "t2", "attempt_number": 2, "retry_of_run_id": "r_t2_1", "benchmark_set_id": "MT-001-SET-003", "path_slug": "rtmp_hls", "status": "running"})
        db["e2e_runs"].insert_one({"run_id": "r_t3_1", "trial_id": "t3", "attempt_number": 1, "benchmark_set_id": "MT-001-SET-003", "path_slug": "rtmp_hls", "status": "failed"})

        ref = refresh_set_coverage_and_status(db, "MT-001-SET-003")
        c = ref["coverage"]
        self.assertEqual((c["expected_runs"], c["completed_runs"], c["in_progress_runs"], c["failed_runs"], c["pending_runs"]), (4, 1, 1, 1, 1))
        self.assertEqual(c["expected_runs"], c["pending_runs"] + c["in_progress_runs"] + c["completed_runs"] + c["failed_runs"])

    def test_incremental_path_and_six_scope_insights(self) -> None:
        db = _InMemDB()
        migrate_schema(db, apply_validators=False)
        create_master_tracker(db, "MT-001", "Benchmark")
        create_benchmark_set(db, "MT-001", 1, "Inc Set", path_slugs=["rtmp_hls", "whip_whep"], var_ids=["VAR-01"])
        _seed_sample_run(db, "MT-001", "MT-001-SET-001", "r1", "rtmp_hls", 2200.0, 29.0)
        _seed_sample_run(db, "MT-001", "MT-001-SET-001", "r2", "rtmp_hls", 2100.0, 29.5)
        db["e2e_runs"].update_one({"run_id": "r1"}, {"$set": {"provenance": {"resolved_config_sha256": "aaa"}}})
        db["e2e_runs"].update_one({"run_id": "r2"}, {"$set": {"provenance": {"resolved_config_sha256": "bbb"}}})

        ins_p1 = evaluate_insights_for_path(db, "MT-001", "MT-001-SET-001", "rtmp_hls")
        scopes = {d["scope"]["scope_type"] for d in ins_p1}
        self.assertTrue({"path", "variation", "configuration", "benchmark_set", "cross_path"}.issubset(scopes))
        cross_1 = [d for d in ins_p1 if d["category_id"] == "INS-13"][0]
        self.assertEqual(cross_1["evaluation_status"], "not_applicable")
        cfg_ins = [d for d in ins_p1 if d["scope"]["scope_type"] == "configuration" and d["category_id"] == "INS-06"][0]
        self.assertEqual(cfg_ins["evidence"]["compared_config_hashes"], ["aaa", "bbb"])

        # Add 2nd path -> cross_path becomes finding_generated
        _seed_sample_run(db, "MT-001", "MT-001-SET-001", "r3", "whip_whep", 900.0, 30.0)
        ins_p2 = evaluate_insights_for_path(db, "MT-001", "MT-001-SET-001", "whip_whep")
        cross_2 = [d for d in ins_p2 if d["category_id"] == "INS-13"][0]
        self.assertEqual(cross_2["evaluation_status"], "finding_generated")

    def test_ins14_cross_set_comparability_provenance_and_idempotency(self) -> None:
        db = _InMemDB()
        migrate_schema(db, apply_validators=False)
        create_master_tracker(db, "MT-001", "Benchmark")
        create_benchmark_set(db, "MT-001", 1, "Baseline", set_type="baseline", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])
        create_benchmark_set(db, "MT-001", 2, "Target Comparable", set_type="improvement", parent_set_id="MT-001-SET-001", baseline_set_id="MT-001-SET-001", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])
        create_benchmark_set(db, "MT-001", 3, "Target Incomparable", set_type="improvement", parent_set_id="MT-001-SET-001", baseline_set_id="MT-001-SET-001", path_slugs=["rtmp_hls"], var_ids=["VAR-01"])

        # Insufficient data when target has no runs
        ins_empty = evaluate_insights_for_path(db, "MT-001", "MT-001-SET-002", "rtmp_hls")
        ins14_empty = [d for d in ins_empty if d["category_id"] == "INS-14"][0]
        self.assertEqual(ins14_empty["evaluation_status"], "insufficient_data")

        # Seed comparable baseline & target runs
        _seed_sample_run(db, "MT-001", "MT-001-SET-001", "r_base", "rtmp_hls", 2500.0, 28.0)
        _seed_sample_run(db, "MT-001", "MT-001-SET-002", "r_tgt", "rtmp_hls", 1900.0, 29.8)
        db["e2e_runs"].update_one({"run_id": "r_base"}, {"$set": {"provenance": {"resolved_config_sha256": "h_base"}}})
        db["e2e_runs"].update_one({"run_id": "r_tgt"}, {"$set": {"provenance": {"resolved_config_sha256": "h_tgt"}}})

        ins_ok = evaluate_insights_for_path(db, "MT-001", "MT-001-SET-002", "rtmp_hls")
        ins14_ok = [d for d in ins_ok if d["category_id"] == "INS-14"][0]
        self.assertEqual(ins14_ok["evaluation_status"], "finding_generated")
        self.assertEqual(ins14_ok["scope"]["reference_set_id"], "MT-001-SET-001")
        self.assertEqual(ins14_ok["scope"]["target_set_id"], "MT-001-SET-002")
        self.assertEqual(ins14_ok["evidence"]["source_run_ids"], ["r_base", "r_tgt"])
        self.assertEqual(ins14_ok["evidence"]["compared_config_hashes"], ["h_base", "h_tgt"])
        self.assertIn("r_base:UX-01", ins14_ok["evidence"]["source_observation_ids"])
        self.assertIn("r_tgt:UX-01", ins14_ok["evidence"]["source_observation_ids"])

        # Idempotent re-evaluation keeps 1 active INS-14 doc
        evaluate_insights_for_path(db, "MT-001", "MT-001-SET-002", "rtmp_hls")
        self.assertEqual(db["insights"].count_documents({"benchmark_set_id": "MT-001-SET-002", "category_id": "INS-14", "lifecycle.status": "active"}), 1)

        # Negative case: incompatible resolution (1920x1080 vs 1280x720) -> not_applicable, never finding_generated
        _seed_sample_run(db, "MT-001", "MT-001-SET-003", "r_incomp", "rtmp_hls", 1900.0, 29.8, resolution="1920x1080")
        ins_bad = evaluate_insights_for_path(db, "MT-001", "MT-001-SET-003", "rtmp_hls")
        ins14_bad = [d for d in ins_bad if d["category_id"] == "INS-14"][0]
        self.assertEqual(ins14_bad["evaluation_status"], "not_applicable")
        self.assertEqual(ins14_bad["findings"], [])

    def test_execute_sweep_retry_recovery_resume_and_exhaustion(self) -> None:
        db = _InMemDB()
        migrate_schema(db, apply_validators=False)
        create_master_tracker(db, "MT-001", "Benchmark")
        # Use VAR-01 + VAR-03 on rtmp_hls -> 5 logical trials total so set stays 'running' after VAR-03 completes
        create_benchmark_set(db, "MT-001", 1, "Retry Set", path_slugs=["rtmp_hls"], var_ids=["VAR-01", "VAR-03"])
        transition_benchmark_set(db, "MT-001-SET-001", "validated")

        call_log: list[tuple[str, int, str | None]] = []

        def _fake_pipeline(**kwargs: Any) -> dict[str, Any]:
            rid = kwargs["run_dir"].name
            att = kwargs["attempt_number"]
            prev = kwargs["retry_of_run_id"]
            tid = kwargs["trial_id"]
            call_log.append((rid, att, prev))
            if att == 1:
                raise RuntimeError("Simulated transient attempt 1 failure")
            _seed_sample_run(db, "MT-001", "MT-001-SET-001", rid, "rtmp_hls", 2100.0, 29.5)
            db["e2e_runs"].update_one({"run_id": rid}, {"$set": {"trial_id": tid, "attempt_number": att, "retry_of_run_id": prev}})
            return {"state": "complete"}

        fake_client = MagicMock()
        with patch.object(matrix_sweep, "create_mongo_client", return_value=fake_client), \
             patch.object(matrix_sweep, "get_e2e_database", return_value=db), \
             patch.object(matrix_sweep, "run_comprehensive_pipeline", side_effect=_fake_pipeline):
            res1 = matrix_sweep.execute_sweep(
                "rtmp_hls", "VAR-03", master_tracker_id="MT-001", benchmark_set_id="MT-001-SET-001", max_retries=1
            )
            self.assertEqual(res1["completed_runs"], 1)
            self.assertEqual(res1["failed_runs"], 0)
            self.assertEqual(len(call_log), 2)
            att1_rid, att1_num, att1_prev = call_log[0]
            att2_rid, att2_num, att2_prev = call_log[1]
            self.assertNotEqual(att1_rid, att2_rid)
            self.assertEqual((att1_num, att1_prev), (1, None))
            self.assertEqual((att2_num, att2_prev), (2, att1_rid))

            # Both failed attempt 1 and succeeded attempt 2 retained permanently
            attempts = db["e2e_runs"].find({"benchmark_set_id": "MT-001-SET-001"}, {"_id": 0})
            self.assertEqual(len(attempts), 2)
            self.assertEqual({a["status"] for a in attempts}, {"failed", "completed"})

            # Coverage reconciliation invariant holds
            sdoc = db["benchmark_sets"].find_one({"benchmark_set_id": "MT-001-SET-001"})
            cov = sdoc["coverage"]
            self.assertEqual(cov["completed_runs"], 1)
            self.assertEqual(cov["expected_runs"], cov["pending_runs"] + cov["in_progress_runs"] + cov["completed_runs"] + cov["failed_runs"])

            # Resume skips already completed logical trial
            call_log.clear()
            res_resume = matrix_sweep.execute_sweep(
                "rtmp_hls", "VAR-03", master_tracker_id="MT-001", benchmark_set_id="MT-001-SET-001", max_retries=1
            )
            self.assertEqual(len(call_log), 0)
            self.assertEqual(res_resume["completed_runs"], 1)

        # Retry exhaustion test on a second set
        create_benchmark_set(db, "MT-001", 2, "Exhaust Set", path_slugs=["rtmp_hls"], var_ids=["VAR-03"])
        transition_benchmark_set(db, "MT-001-SET-002", "validated")
        with patch.object(matrix_sweep, "create_mongo_client", return_value=fake_client), \
             patch.object(matrix_sweep, "get_e2e_database", return_value=db), \
             patch.object(matrix_sweep, "run_comprehensive_pipeline", side_effect=RuntimeError("Persistent failure")):
            res_fail = matrix_sweep.execute_sweep(
                "rtmp_hls", "VAR-03", master_tracker_id="MT-001", benchmark_set_id="MT-001-SET-002", max_retries=1
            )
            self.assertEqual(res_fail["completed_runs"], 0)
            self.assertEqual(res_fail["failed_runs"], 1)
            self.assertEqual(res_fail["status"], "failed")
            self.assertEqual(db["e2e_runs"].count_documents({"benchmark_set_id": "MT-001-SET-002", "status": "failed"}), 2)


if __name__ == "__main__":
    unittest.main()
