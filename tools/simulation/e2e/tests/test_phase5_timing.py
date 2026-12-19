import sys
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "media"))
sys.path.insert(0, str(E2E_ROOT / "metrics"))

from marker_generator import build_marker_fixture_command  # noqa: E402
from ux_metrics import compute_phase5_timing_metrics  # noqa: E402


class TestPhase5Timing(unittest.TestCase):
    def test_marker_command_preserves_canonical(self):
        src = Path("tools/simulation/media/fixtures/canonical/Media-01/source.mkv")
        out = Path("tools/simulation/e2e/media/derived/Media-01_marker.mkv")
        cmd = build_marker_fixture_command(src, out, duration_sec=10)
        self.assertEqual(cmd[0], "ffmpeg")
        self.assertNotEqual(src, out)

    def test_g2g_and_av_sync_metrics(self):
        res = compute_phase5_timing_metrics({"g2g_samples_ms": [410.0, 430.0], "av_sync_samples_ms": [12.0, 16.0]})
        self.assertEqual(res["UX-03"]["value"], 420.0)
        self.assertEqual(res["UX-03"]["quality"], "direct")
        self.assertEqual(res["UX-11"]["value"], 14.0)

    def test_unavailable_timing_is_not_measured(self):
        res = compute_phase5_timing_metrics({})
        self.assertIsNone(res["UX-03"]["value"])
        self.assertEqual(res["UX-03"]["status"], "not_measured")
        self.assertIsNone(res["UX-11"]["value"])
        self.assertEqual(res["UX-11"]["status"], "not_measured")

    def test_additive_hls_telemetry_does_not_alter_primary_metrics(self):
        base = {"g2g_samples_ms": [410.0, 430.0], "av_sync_samples_ms": [12.0, 16.0]}
        with_hls = {
            **base,
            "hls_paired_samples": [{"t_ms": 100.0, "g2g_ms": 410.0, "hls_latency_s": 0.2, "est_upstream_delay_ms": 210.0}],
            "hls_playlist_telemetry": {"current_segment_count": 5, "cumulative_fragment_count": 8},
        }
        self.assertEqual(compute_phase5_timing_metrics(base), compute_phase5_timing_metrics(with_hls))


if __name__ == "__main__":
    unittest.main()
