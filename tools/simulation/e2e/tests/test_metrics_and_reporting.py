import json
import sys
import tempfile
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "metrics"))
sys.path.insert(0, str(E2E_ROOT / "collectors"))

from media_quality_metrics import compute_phase1_mq_metrics  # noqa: E402
from ux_metrics import compute_phase1_ux_metrics  # noqa: E402


class TestMetricsAndReporting(unittest.TestCase):
    def test_direct_rvfc_metrics(self):
        telemetry = {
            "startup_time_ms": 420.5,
            "first_frame_method": "rVFC",
            "errors": [],
            "buffering_events": [{"start_ms": 1000, "end_ms": 1250, "duration_ms": 250.0}],
            "samples": [
                {"t_ms": 500, "videoWidth": 1280, "videoHeight": 720, "rVFCFrameCount": 15, "totalVideoFrames": 15, "droppedVideoFrames": 0},
                {"t_ms": 2500, "videoWidth": 1280, "videoHeight": 720, "rVFCFrameCount": 75, "totalVideoFrames": 75, "droppedVideoFrames": 1},
            ],
        }
        ux = compute_phase1_ux_metrics(telemetry)
        mq = compute_phase1_mq_metrics(telemetry)
        self.assertEqual(ux["UX-01"]["quality"], "direct")
        self.assertEqual(ux["UX-02"]["value"], 100.0)
        self.assertEqual(ux["UX-04"]["value"], 1)
        self.assertEqual(ux["UX-05"]["value"], 250.0)
        self.assertEqual(mq["MQ-01"]["value"], "1280x720")
        self.assertEqual(mq["MQ-02"]["value"], 30.0)
        self.assertAlmostEqual(mq["MQ-04"]["value"], 1.333, places=2)

    def test_unavailable_never_zero(self):
        telemetry = {"startup_time_ms": None, "first_frame_method": None, "errors": [], "buffering_events": [], "samples": []}
        ux = compute_phase1_ux_metrics(telemetry)
        mq = compute_phase1_mq_metrics(telemetry)
        self.assertIsNone(ux["UX-01"]["value"])
        self.assertEqual(ux["UX-01"]["status"], "not_measured")
        self.assertIsNone(mq["MQ-01"]["value"])
        self.assertEqual(mq["MQ-01"]["status"], "not_measured")


if __name__ == "__main__":
    unittest.main()
