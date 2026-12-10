import sys
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "metrics"))

from media_quality_metrics import compute_phase5_mq_metrics  # noqa: E402


class TestPhase5MQ(unittest.TestCase):
    def test_mq03_whep_direct_vs_hls_approximate(self):
        whep = compute_phase5_mq_metrics({"webrtc_bitrate_kbps": 2450.0})
        self.assertEqual(whep["MQ-03"]["quality"], "direct")
        hls = compute_phase5_mq_metrics({}, {"hls_bitrate_kbps": 2410.0})
        self.assertEqual(hls["MQ-03"]["quality"], "approximate")

    def test_unavailable_mq_never_zero(self):
        res = compute_phase5_mq_metrics({}, {})
        for k in ("MQ-03", "MQ-07", "MQ-09", "MQ-12", "MQ-13"):
            self.assertIsNone(res[k]["value"])
            self.assertEqual(res[k]["status"], "not_measured")


if __name__ == "__main__":
    unittest.main()
