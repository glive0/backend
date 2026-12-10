import sys
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "adapters"))
sys.path.insert(0, str(E2E_ROOT / "orchestrator"))

from ingest_builder import build_ingest_command  # noqa: E402
from rtsp_pull_controller import RtspPullController  # noqa: E402


class TestAdaptersAndPull(unittest.TestCase):
    def _base_cfg(self, proto: str) -> dict:
        return {
            "media": {"source": {"path": "benchmark/media/fixtures/canonical/Media-01/source.mkv"}},
            "publisher": {"ingest_protocol": proto, "stream_key": "test_s"},
            "infrastructure": {
                "srs": {"rtmp_url": "rtmp://127.0.0.1:1935/live"},
                "mediamtx": {"whip_base_url": "http://127.0.0.1:8889"},
            },
        }

    def test_all_ingest_protocols(self):
        for proto in ("rtmp", "rtmps", "srt", "rtsp", "rtsps", "whip"):
            cmd = build_ingest_command(self._base_cfg(proto))
            self.assertEqual(cmd[0], "ffmpeg")

    def test_rtsp_on_demand_pull_lifecycle(self):
        ctrl = RtspPullController(grace_period_sec=5.0)
        self.assertFalse(ctrl.pull_active)
        self.assertEqual(ctrl.viewer_joined("v1", 0.0), "start_pull_and_forward")
        self.assertTrue(ctrl.pull_active)
        self.assertEqual(ctrl.viewer_joined("v2", 1.0), "noop_already_pulling")
        self.assertEqual(ctrl.viewer_left("v1", 2.0), "noop_viewers_remaining")
        self.assertEqual(ctrl.viewer_left("v2", 3.0), "start_grace_period")
        self.assertEqual(ctrl.viewer_joined("v3", 5.0), "noop_already_pulling")
        self.assertIsNone(ctrl.grace_deadline)
        self.assertEqual(ctrl.viewer_left("v3", 6.0), "start_grace_period")
        self.assertEqual(ctrl.tick(10.9), "noop")
        self.assertEqual(ctrl.tick(11.0), "stop_pull_and_forward")
        self.assertFalse(ctrl.pull_active)


if __name__ == "__main__":
    unittest.main()
