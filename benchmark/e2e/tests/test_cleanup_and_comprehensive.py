import json
import sys
import tempfile
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent
sys.path.insert(0, str(E2E_ROOT / "orchestrator"))
sys.path.insert(0, str(E2E_ROOT / "resolver"))
sys.path.insert(0, str(E2E_ROOT / "metrics"))

import cleanup  # noqa: E402
import recovery_metrics as rm  # noqa: E402
import validate_config as vc  # noqa: E402


class TestCleanupAndComprehensive(unittest.TestCase):
    def test_comprehensive_config_resolves_all_23_metrics(self):
        exp = E2E_ROOT / "configs" / "experiments" / "comprehensive_rtmp_hls.yaml"
        resolved, _ = vc.resolve_and_validate(exp, E2E_ROOT, REPO_ROOT)
        self.assertEqual(resolved["scenario"]["mode"], "comprehensive")
        self.assertEqual(len(resolved["measurement"]["metrics"]), 23)

    def test_ux08_always_inherits_approximate(self):
        res = rm.compute_phase6_recovery_metrics(10000.0, [], [], [], [], [])
        self.assertEqual(res["UX-08"]["quality"], "approximate")

    def test_cleanup_preserves_incomplete_and_deletes_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Point RUNS_ROOT temporarily to tmp for safe isolated testing
            orig_root = cleanup.RUNS_ROOT
            cleanup.RUNS_ROOT = Path(tmp)
            try:
                inc = Path(tmp) / "run_incomplete"
                inc.mkdir()
                (inc / "persistence_status.json").write_text(json.dumps({"state": "partial", "persisted_metric_count": 20, "missing_metric_ids": ["UX-01"]}), encoding="utf-8")
                r1 = cleanup.cleanup_run_dir(inc, db=None)
                self.assertEqual(r1["action"], "preserved")
                self.assertTrue(inc.exists())

                comp = Path(tmp) / "run_complete"
                comp.mkdir()
                (comp / "persistence_status.json").write_text(json.dumps({"state": "complete", "persisted_metric_count": 23, "missing_metric_ids": []}), encoding="utf-8")
                r2 = cleanup.cleanup_run_dir(comp, db=None)
                self.assertEqual(r2["action"], "deleted")
                self.assertFalse(comp.exists())

                # Idempotent second call
                r3 = cleanup.cleanup_run_dir(comp, db=None)
                self.assertEqual(r3["action"], "already_clean")
            finally:
                cleanup.RUNS_ROOT = orig_root

    def test_cleanup_rejects_outside_runs_root(self):
        res = cleanup.cleanup_run_dir(E2E_ROOT / "configs", db=None)
        self.assertEqual(res["action"], "rejected_outside_runs_root")


if __name__ == "__main__":
    unittest.main()
