"""Tests for all-path registry, declarative variations.yaml, MongoDB-only sweeps, and extensibility."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent
sys.path.insert(0, str(E2E_ROOT / "orchestrator"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))
sys.path.insert(0, str(E2E_ROOT / "resolver"))

from matrix_sweep import build_sweep_plan, execute_sweep  # noqa: E402
from mongo_sink import build_run_metadata_from_dir, load_metric_catalogue  # noqa: E402
from path_registry import (  # noqa: E402
    PATH_SPECS,
    get_applicable_values,
    get_path_spec,
    load_variations_registry,
    resolve_variation_trial,
)
from validate_config import deep_merge, validate_config  # noqa: E402


class _FakeCol:
    def __init__(self, docs):
        self._docs = docs

    def find(self, query, proj=None):
        return list(self._docs)


class _FakeDB:
    def __init__(self, defs):
        self._defs = defs

    def __getitem__(self, name):
        return _FakeCol(self._defs if name == "metric_definitions" else [])


class AllPathsAndSweepsTests(unittest.TestCase):
    def test_all_nine_paths_registered(self) -> None:
        expected = {
            "rtmp_hls", "rtmps_hls", "srt_hls",
            "rtsp_hls", "rtsps_hls",
            "whip_hls", "whip_whep",
            "path_e_hls", "path_e_whep",
        }
        self.assertEqual(set(PATH_SPECS.keys()), expected)
        self.assertTrue(get_path_spec("rtmp_hls").supports_hls_proxy)
        self.assertFalse(get_path_spec("whip_whep").supports_hls_proxy)
        self.assertEqual(get_path_spec("path_e_whep").playback_protocol, "whep")
        self.assertIn("srt://", get_path_spec("srt_hls").ingest_url("s1"))
        self.assertRegex(get_path_spec("rtsp_hls").ingest_url("s1"), r"^rtsp://[^@]+@127\.0\.0\.1:8554/live/s1$")
        self.assertRegex(get_path_spec("rtsps_hls").ingest_url("s1"), r"^rtsps://[^@]+@127\.0\.0\.1:8322/live/s1$")
        self.assertRegex(get_path_spec("whip_hls").ingest_url("s1"), r"^http://[^@]+@127\.0\.0\.1:8889/live/s1/whip$")
        self.assertEqual(get_path_spec("whip_whep").stream_url("s1"), "http://127.0.0.1:8889/live/s1/whep")
        self.assertEqual(get_path_spec("path_e_whep").stream_url("s1"), "http://127.0.0.1:8889/live/s1/whep")

    def test_path_b_pull_and_path_c_bridge_helpers(self) -> None:
        from unittest.mock import MagicMock, patch
        import comprehensive_runner as cr

        fake_proc = MagicMock()
        fake_proc.poll.return_value = None
        with patch.object(cr.subprocess, "Popen", return_value=fake_proc) as popen_mock, \
             patch.object(cr.time, "sleep"):
            # Path B wires RtspPullController
            pub_b, bridge_b, pull_b = cr._start_ffmpeg_pub(get_path_spec("rtsp_hls"), Path("src.mkv"), "k1", 10)
            self.assertIsNone(bridge_b)
            self.assertIsNotNone(pull_b)
            self.assertTrue(pull_b.pull_active)
            cr._stop_proc((pub_b, bridge_b, pull_b))
            self.assertFalse(pull_b.pull_active)

            # Path C / Path E HLS wires Opus->AAC bridge with -c:v copy
            popen_mock.reset_mock()
            pub_c, bridge_c, pull_c = cr._start_ffmpeg_pub(get_path_spec("whip_hls"), Path("src.mkv"), "k2", 10)
            self.assertIsNotNone(bridge_c)
            self.assertIsNone(pull_c)
            self.assertEqual(popen_mock.call_count, 2)
            bridge_cmd = popen_mock.call_args_list[1][0][0]
            self.assertIn("rtsp://127.0.0.1:8554/live/k2", bridge_cmd)
            self.assertIn("rtmp://127.0.0.1:1935/live/k2", bridge_cmd)
            self.assertIn("-c:v", bridge_cmd)
            self.assertIn("aac", bridge_cmd)

    def test_declarative_variations_and_codec_filtering(self) -> None:
        reg = load_variations_registry()
        self.assertEqual(len(reg), 13)
        self.assertEqual(get_applicable_values("VAR-03", "rtmp_hls", reg), ["H.264+AAC"])
        self.assertIn("VP9+Opus", get_applicable_values("VAR-03", "whip_whep", reg))
        self.assertEqual(get_applicable_values("VAR-08", "whip_whep", reg), [])
        self.assertEqual(get_applicable_values("VAR-08", "rtmp_hls", reg), ["uncapped", 2500, 1200, 600])

    def test_build_sweep_plan_all_paths_all_vars(self) -> None:
        reg = load_variations_registry()
        plan = build_sweep_plan(list(PATH_SPECS.keys()), list(reg.keys()))
        # 9 paths x 13 vars minus 2 WHEP paths skipping VAR-08 = 115 sweep groups
        self.assertEqual(len(plan), 115)
        dry = execute_sweep("whip_whep", "VAR-01", dry_run=True)
        self.assertTrue(dry["dry_run"])
        self.assertEqual(dry["expected_runs"], 4)

    def test_dynamic_metric_catalogue_and_sweep_metadata(self) -> None:
        fake_db = _FakeDB([{"metric_id": "UX-01", "category": "UX", "name": "Startup", "unit": "ms"}, {"metric_id": "UX-99", "category": "UX", "name": "Future", "unit": "ms"}])
        ids, meta = load_metric_catalogue(fake_db)
        self.assertEqual(ids, ["UX-01", "UX-99"])
        self.assertIn("UX-99", meta)

        with tempfile.TemporaryDirectory() as tmp:
            rd = Path(tmp) / "20261212T120000Z_rtsp_hls_var-01_60"
            (rd / "raw" / "player").mkdir(parents=True)
            (rd / "metrics.json").write_text('{"ux_metrics": {"UX-02": {"value": 100.0}}}', encoding="utf-8")
            (rd / "stage_summaries.json").write_text(
                json.dumps({"path_slug": "rtsp_hls", "sweep_id": "swp_1", "variation": {"var_id": "VAR-01", "value": 60}}),
                encoding="utf-8",
            )
            run_doc = build_run_metadata_from_dir(rd)
            self.assertEqual(run_doc["path_slug"], "rtsp_hls")
            self.assertEqual(run_doc["sweep_id"], "swp_1")
            self.assertEqual(run_doc["variation"], {"var_id": "VAR-01", "value": 60})

    def test_all_nine_pregenerated_experiment_configs_valid(self) -> None:
        paths_reg = yaml.safe_load((E2E_ROOT / "configs" / "paths.yaml").read_text(encoding="utf-8"))
        default_prof = yaml.safe_load((E2E_ROOT / "configs" / "profiles" / "default.yaml").read_text(encoding="utf-8"))
        exp_files = sorted((E2E_ROOT / "configs" / "experiments").glob("comprehensive_*.yaml"))
        self.assertEqual(len(exp_files), 9)
        for ef in exp_files:
            exp_cfg = yaml.safe_load(ef.read_text(encoding="utf-8"))
            resolved = deep_merge(default_prof, exp_cfg)
            errs = validate_config(resolved, paths_reg, REPO_ROOT)
            self.assertEqual(errs, [], f"{ef.name} validation errors: {errs}")


if __name__ == "__main__":
    unittest.main()
