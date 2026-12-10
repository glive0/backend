import sys
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "reporting"))

from aggregate import aggregate_metric_values  # noqa: E402
from compare import render_comparison_markdown  # noqa: E402


class TestPhase7Reporting(unittest.TestCase):
    def test_aggregate_excludes_not_measured(self):
        agg = aggregate_metric_values([
            {"status": "ok", "value": 400.0},
            {"status": "not_measured", "value": None},
            {"status": "ok", "value": 600.0},
            {"status": "ok", "value": 500.0},
        ])
        self.assertEqual(agg["count"], 3)
        self.assertEqual(agg["median"], 500.0)
        self.assertEqual(agg["min"], 400.0)
        self.assertEqual(agg["max"], 600.0)

    def test_all_not_measured_stays_not_measured(self):
        agg = aggregate_metric_values([{"status": "not_measured", "value": None}])
        self.assertEqual(agg["status"], "not_measured")
        self.assertIsNone(agg["median"])

    def test_compare_markdown(self):
        md = render_comparison_markdown(
            {"rtmp_hls": {"UX-01": {"value": 2642.5, "quality": "direct", "status": "ok"}}},
            ["UX-01"],
        )
        self.assertIn("2642.5 (direct)", md)


if __name__ == "__main__":
    unittest.main()
