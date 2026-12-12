import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "reporting"))

import mongo_client as mc  # noqa: E402
import mongo_init as mi  # noqa: E402
import mongo_sink as ms  # noqa: E402


class _FakeCollection:
    def __init__(self, name: str, fail_on_metric: str | None = None) -> None:
        self.name = name
        self.docs: list[dict[str, Any]] = []
        self.indexes: list[str] = []
        self.fail_on_metric = fail_on_metric

    def create_indexes(self, models: list[Any]) -> list[str]:
        names = [m.document["name"] for m in models]
        for n in names:
            if n not in self.indexes:
                self.indexes.append(n)
        return names

    def find_one(self, flt: dict[str, Any], proj: dict[str, Any] | None = None) -> dict[str, Any] | None:
        for d in self.docs:
            if all(d.get(k) == v for k, v in flt.items()):
                return dict(d)
        return None

    def insert_one(self, doc: dict[str, Any]) -> None:
        self.docs.append(dict(doc))

    def replace_one(self, flt: dict[str, Any], doc: dict[str, Any], upsert: bool = False) -> None:
        if self.fail_on_metric and doc.get("metric_id") == self.fail_on_metric:
            raise RuntimeError("Simulated partial write failure")
        for idx, d in enumerate(self.docs):
            if all(d.get(k) == v for k, v in flt.items()):
                self.docs[idx] = dict(doc)
                return
        if upsert:
            self.docs.append(dict(doc))

    def update_one(self, flt: dict[str, Any], upd: dict[str, Any]) -> None:
        for d in self.docs:
            if all(d.get(k) == v for k, v in flt.items()):
                d.update(upd.get("$set", {}))
                return

    def count_documents(self, flt: dict[str, Any]) -> int:
        return sum(1 for d in self.docs if all(d.get(k) == v for k, v in flt.items()))


class _FakeDB:
    def __init__(self) -> None:
        self.cols: dict[str, _FakeCollection] = {}

    def list_collection_names(self) -> list[str]:
        return list(self.cols.keys())

    def create_collection(self, name: str) -> None:
        self.cols.setdefault(name, _FakeCollection(name))

    def __getitem__(self, name: str) -> _FakeCollection:
        return self.cols.setdefault(name, _FakeCollection(name))


class TestMongoFoundation(unittest.TestCase):
    def test_missing_and_invalid_mongo_uri(self):
        with self.assertRaises(ValueError):
            mc.get_mongo_uri({})
        with self.assertRaises(ValueError):
            mc.get_mongo_uri({"MONGO_URI": "http://not-mongo"})

    def test_secret_masking(self):
        masked = mc.mask_uri("mongodb+srv://alice:s3cr3t@cluster0.example.mongodb.net/e2e_metrics")
        self.assertNotIn("alice", masked)
        self.assertNotIn("s3cr3t", masked)
        self.assertIn("******@", masked)

    def test_ping_via_mock_client(self):
        class _DummyAdmin:
            def command(self, name: str) -> dict[str, Any]:
                return {"ok": 1.0}
        class _DummyClient:
            admin = _DummyAdmin()
        self.assertTrue(mc.ping_mongo(_DummyClient()))

    def test_schema_indexes_and_seed_idempotency(self):
        db = _FakeDB()
        created = mi.ensure_collections_and_indexes(db)
        self.assertEqual(set(created.keys()), set(mi.CORE_COLLECTIONS))
        first = mi.seed_reference_collections(db)
        second = mi.seed_reference_collections(db)
        self.assertEqual(first["metric_definitions"]["total"], 23)
        self.assertEqual(first["pipeline_paths"]["total"], 9)
        self.assertEqual(first["variation_definitions"]["total"], 13)
        self.assertEqual(second["metric_definitions"]["inserted"], 0)
        self.assertEqual(second["metric_definitions"]["matched"], 23)

    def test_seed_conflict_detected(self):
        db = _FakeDB()
        mi.ensure_collections_and_indexes(db)
        mi.seed_reference_collections(db)
        db["metric_definitions"].docs[0]["unit"] = "seconds"
        with self.assertRaises(ValueError):
            mi.seed_reference_collections(db)

    def test_serialization_statuses_and_partial_retry_reconciliation(self):
        db = _FakeDB()
        mi.ensure_collections_and_indexes(db)
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "metrics.json").write_text(json.dumps({
                "ux_metrics": {
                    "UX-01": {"value": 1200.0, "quality": "direct", "status": "ok"},
                    "UX-03": {"value": None, "quality": "not_measured", "status": "not_measured"},
                    "UX-09": {"value": None, "quality": "not_measured", "status": "not_applicable"},
                },
                "media_quality_metrics": {
                    "MQ-08": {"value": {"codec": "aac", "sampleRateHz": 48000, "channels": 2}, "quality": "direct", "status": "ok"},
                    "MQ-09": {"value": None, "quality": "not_measured", "status": "invalid"},
                },
            }), encoding="utf-8")
            meta = {"run_id": "run_001", "path_slug": "rtmp_hls", "config": {"fps": 30}}

            # Simulate interrupted persistence on MQ-08
            db["metric_observations"].fail_on_metric = "MQ-08"
            st1 = ms.persist_run(db, run_dir, meta)
            self.assertEqual(st1["state"], "partial")
            self.assertEqual(st1["persisted_metric_count"], 22)
            self.assertEqual(st1["missing_metric_ids"], ["MQ-08"])

            # Retry reconciliation succeeds without duplicates
            db["metric_observations"].fail_on_metric = None
            meta["persistence_status"] = st1
            st2 = ms.persist_run(db, run_dir, meta)
            self.assertEqual(st2["state"], "complete")
            self.assertEqual(st2["persisted_metric_count"], 23)
            self.assertEqual(st2["attempts"], 2)
            self.assertEqual(db["metric_observations"].count_documents({"run_id": "run_001"}), 23)

            # Unavailable metrics must remain null, never 0
            ux03 = db["metric_observations"].find_one({"run_id": "run_001", "metric_id": "UX-03"})
            self.assertIsNone(ux03["value"])
            self.assertIsNone(ux03["numeric_value"])

    def test_unavailable_db_does_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "metrics.json").write_text(json.dumps({"ux_metrics": {}, "media_quality_metrics": {}}), encoding="utf-8")
            st = ms.persist_run(None, run_dir, {"run_id": "run_offline"})
            self.assertEqual(st["state"], "failed")
            self.assertEqual(st["attempts"], 1)

    def test_build_run_metadata_from_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / "config.resolved.yaml").write_text(
                "media:\n  source:\n    fixture_id: Media-01\n    resolution: 1280x720\n    fps: 30\n"
                "publisher:\n  type: ffmpeg_local\n  ingest_protocol: rtmp\n"
                "viewers:\n  - protocol: hls\n    count: 1\n"
                "infrastructure:\n  deployment_mode: local\n"
                "player:\n  deployment_mode: local\n"
                "scenario:\n  duration_sec: 15\n",
                encoding="utf-8",
            )
            (run_dir / "environment.json").write_text(json.dumps({"python_version": "3.15.0"}), encoding="utf-8")
            (run_dir / "metrics.json").write_text(json.dumps({"ux_metrics": {"UX-02": {"value": 100.0}}}), encoding="utf-8")
            meta = ms.build_run_metadata_from_dir(run_dir, e2e_root=E2E_ROOT)
            self.assertEqual(meta["path_slug"], "rtmp_hls")
            self.assertTrue(meta["execution_validity"]["player_session_valid"])
            self.assertEqual(len(meta["evidence_refs"]), 3)


if __name__ == "__main__":
    unittest.main()
