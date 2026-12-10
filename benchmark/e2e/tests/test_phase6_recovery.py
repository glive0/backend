import sys
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "metrics"))

from recovery_metrics import compute_network_adaptability, compute_phase6_recovery_metrics, merge_intervals  # noqa: E402


class TestPhase6Recovery(unittest.TestCase):
    def test_interval_union_no_double_count(self):
        # [0, 1000] and [500, 1500] -> union is 1500ms, not 2000ms
        self.assertEqual(merge_intervals([(0, 1000), (500, 1500)]), 1500.0)

    def test_ux08_inherits_approximate_from_ux06(self):
        res = compute_phase6_recovery_metrics(
            scheduled_active_ms=10000.0,
            buffering_intervals=[(1000, 2000)],
            stall_intervals=[(1500, 2500)],
            interruption_intervals=[],
            recovery_times_ms=[800.0, None],
            control_latencies_ms=[120.0, 180.0],
        )
        self.assertEqual(res["UX-08"]["value"], 85.0)
        self.assertEqual(res["UX-08"]["quality"], "approximate")
        self.assertEqual(res["UX-09"]["value"], 800.0)
        self.assertEqual(res["UX-10"]["value"], 50.0)
        self.assertEqual(res["UX-13"]["value"], 150.0)

    def test_ux12_partial_and_full_val11(self):
        partial = compute_network_adaptability({"MQ-02": 30.0}, {"MQ-02": 24.0})
        self.assertEqual(partial["UX-12"]["value"]["scope"], "partial_val11_continuity_fps")
        self.assertEqual(partial["UX-12"]["value"]["fps_delta"], -6.0)
        full = compute_network_adaptability({"MQ-02": 30.0, "MQ-03": 2500.0}, {"MQ-02": 28.0, "MQ-03": 1200.0})
        self.assertEqual(full["UX-12"]["value"]["scope"], "full_val11")
        self.assertEqual(full["UX-12"]["value"]["bitrate_delta_kbps"], -1300.0)


if __name__ == "__main__":
    unittest.main()
