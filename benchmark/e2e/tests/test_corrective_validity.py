"""Regression tests for corrective measurement validity fixes (Path A RTMP -> HLS)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(E2E_ROOT / "metrics"))
sys.path.insert(0, str(E2E_ROOT / "reporting"))
sys.path.insert(0, str(E2E_ROOT / "orchestrator"))

from cleanup import is_run_verified_in_mongo  # noqa: E402
from media_quality_metrics import compute_phase1_mq_metrics  # noqa: E402
from mongo_sink import build_run_metadata_from_dir  # noqa: E402
from recovery_metrics import (  # noqa: E402
    compute_network_adaptability,
    compute_phase6_recovery_metrics,
    compute_ux07_interruptions,
    compute_ux16_concurrent_viewers,
    detect_viewer_recovery,
)


class _FakeCollection:
    def __init__(self, docs=None, count=0):
        self._docs = docs or []
        self._count = count

    def find_one(self, query):
        for d in self._docs:
            if d.get("run_id") == query.get("run_id"):
                return d
        return None

    def count_documents(self, query):
        return self._count


class _FakeDB:
    def __init__(self, run_doc=None, obs_count=23):
        self._cols = {
            "e2e_runs": _FakeCollection([run_doc] if run_doc else []),
            "metric_observations": _FakeCollection(count=obs_count),
        }

    def __getitem__(self, name):
        return self._cols[name]


class CorrectiveValidityTests(unittest.TestCase):
    def test_mq02_excludes_paused_samples_and_intervals(self) -> None:
        telemetry = {
            "samples": [
                {"t_ms": 1000, "videoWidth": 1280, "videoHeight": 720, "rVFCFrameCount": 30, "droppedVideoFrames": 0, "totalVideoFrames": 30, "paused": False},
                {"t_ms": 5000, "videoWidth": 1280, "videoHeight": 720, "rVFCFrameCount": 150, "droppedVideoFrames": 0, "totalVideoFrames": 150, "paused": False},
                {"t_ms": 7000, "videoWidth": 1280, "videoHeight": 720, "rVFCFrameCount": 150, "droppedVideoFrames": 0, "totalVideoFrames": 150, "paused": True},
                {"t_ms": 9000, "videoWidth": 1280, "videoHeight": 720, "rVFCFrameCount": 210, "droppedVideoFrames": 1, "totalVideoFrames": 210, "paused": False},
            ],
            "paused_intervals": [(5000, 7000)],
        }
        res = compute_phase1_mq_metrics(telemetry)
        self.assertEqual(res["MQ-02"]["measurement_type"], "browser_rendered_fps")
        # Active duration = (9000 - 1000) - 2000 = 6000ms = 6s; delta frames = 210 - 30 = 180 -> 30.0 FPS
        self.assertAlmostEqual(res["MQ-02"]["value"], 30.0, places=1)
        self.assertAlmostEqual(res["MQ-04"]["value"], 0.476, places=2)

    def test_ux07_counts_controlled_interruptions(self) -> None:
        empty_res = compute_ux07_interruptions([])
        self.assertEqual(empty_res["UX-07"]["value"], 0)
        self.assertEqual(empty_res["UX-07"]["quality"], "direct")

        events = [{"t_ms": 10000.0, "end_ms": 12500.0, "type": "controlled_disconnect", "recovered": True}]
        res = compute_ux07_interruptions(events)
        self.assertEqual(res["UX-07"]["value"], 1)
        self.assertEqual(res["UX-07"]["quality"], "direct")

    def test_ux09_ux10_detect_viewer_recovery_and_timeout(self) -> None:
        telemetry = {
            "samples": [
                {"t_ms": 10000.0, "rVFCFrameCount": 180, "currentTime": 6.0, "paused": False},
                {"t_ms": 11000.0, "rVFCFrameCount": 180, "currentTime": 6.0, "paused": False},
                {"t_ms": 12200.0, "rVFCFrameCount": 180, "currentTime": 6.0, "paused": False},
                {"t_ms": 12800.0, "rVFCFrameCount": 185, "currentTime": 6.2, "paused": False},
            ]
        }
        rec = detect_viewer_recovery(telemetry, interrupt_t_ms=10500.0, recovery_timeout_ms=15000.0)
        self.assertTrue(rec["recovered"])
        self.assertEqual(rec["outcome"], "recovered")
        self.assertAlmostEqual(rec["recovery_time_ms"], 2300.0, places=1)

        frozen = {
            "samples": [
                {"t_ms": 10000.0, "rVFCFrameCount": 180, "currentTime": 6.0, "paused": False},
                {"t_ms": 20000.0, "rVFCFrameCount": 180, "currentTime": 6.0, "paused": False},
            ]
        }
        timeout_rec = detect_viewer_recovery(frozen, interrupt_t_ms=10500.0, recovery_timeout_ms=15000.0)
        self.assertFalse(timeout_rec["recovered"])
        self.assertEqual(timeout_rec["outcome"], "timeout")

        phase6 = compute_phase6_recovery_metrics(
            scheduled_active_ms=22000.0,
            buffering_intervals=[],
            stall_intervals=[],
            interruption_intervals=[(10500.0, 12800.0)],
            recovery_times_ms=[rec["recovery_time_ms"]],
            control_latencies_ms=[],
            interruption_events=[{"t_ms": 10500.0, "type": "controlled_disconnect"}],
        )
        self.assertEqual(phase6["UX-07"]["value"], 1)
        self.assertAlmostEqual(phase6["UX-09"]["value"], 2300.0, places=1)
        self.assertEqual(phase6["UX-10"]["value"], 100.0)
        self.assertEqual(phase6["UX-08"]["quality"], "approximate")

    def test_ux12_single_rendition_impairment_response(self) -> None:
        baseline = {"UX-02": 100.0, "MQ-02": 29.8, "MQ-03": 1500.0, "UX-04": 0}
        impaired = {"UX-02": 100.0, "MQ-02": 18.2, "MQ-03": 580.0, "UX-04": 3}
        res = compute_network_adaptability(baseline, impaired, is_single_rendition=True)
        ux12 = res["UX-12"]
        self.assertEqual(ux12["status"], "ok")
        self.assertEqual(ux12["value"]["scope"], "single_rendition_impairment_response")
        self.assertAlmostEqual(ux12["value"]["fps_delta"], -11.6, places=1)
        self.assertAlmostEqual(ux12["value"]["bitrate_delta_kbps"], -920.0, places=1)
        self.assertEqual(ux12["value"]["buffering_freq_delta"], 3)

    def test_ux12_stress_startup_failure_and_playable_dual_scenario(self) -> None:
        baseline = {"UX-02": 100.0, "MQ-02": 28.21, "MQ-03": 3810.75, "UX-04": 0}
        stress = {"limit_kbps": 600, "UX-02": 0.0, "MQ-02": None, "MQ-03": 4055.61, "UX-04": None}
        res_stress = compute_network_adaptability(baseline, stress, is_single_rendition=True)
        self.assertEqual(res_stress["UX-12"]["status"], "ok")
        self.assertEqual(res_stress["UX-12"]["quality"], "direct")
        self.assertEqual(res_stress["UX-12"]["value"]["startup_outcome"], "startup_failed_under_impairment")
        self.assertEqual(res_stress["UX-12"]["value"]["impaired_startup_success"], 0.0)

        playable = {"limit_kbps": 1500, "UX-02": 100.0, "MQ-02": 21.5, "MQ-03": 3790.0, "UX-04": 2}
        res_dual = compute_network_adaptability(
            baseline, stress, is_single_rendition=True, playable_impaired=playable
        )
        ux12 = res_dual["UX-12"]
        self.assertEqual(ux12["status"], "ok")
        self.assertEqual(ux12["quality"], "direct")
        self.assertEqual(ux12["value"]["startup_outcome"], "startup_failed_under_impairment")
        self.assertEqual(ux12["value"]["stress_boundary"]["limit_kbps"], 600)
        self.assertEqual(ux12["value"]["stress_boundary"]["startup_outcome"], "startup_failed_under_impairment")
        self.assertEqual(ux12["value"]["playable_response"]["limit_kbps"], 1500)
        self.assertEqual(ux12["value"]["playable_response"]["startup_outcome"], "started")
        self.assertAlmostEqual(ux12["value"]["fps_delta"], -6.71, places=2)
        self.assertEqual(ux12["value"]["buffering_freq_delta"], 2)

    def test_ux16_concurrent_viewer_aggregation(self) -> None:
        per_viewer = {
            "viewer_1": {"startup_time_ms": 1100.0, "startup_success": 100.0, "fps": 29.5, "drop_rate_pct": 0.1, "buffering_freq": 0, "stability_pct": 100.0},
            "viewer_2": {"startup_time_ms": 1500.0, "startup_success": 100.0, "fps": 24.0, "drop_rate_pct": 1.5, "buffering_freq": 2, "stability_pct": 92.0},
        }
        res = compute_ux16_concurrent_viewers(per_viewer)
        ux16 = res["UX-16"]
        self.assertEqual(ux16["value"]["viewers_launched"], 2)
        self.assertEqual(ux16["value"]["viewers_started"], 2)
        self.assertEqual(ux16["value"]["worst_viewer_id"], "viewer_2")
        self.assertAlmostEqual(ux16["value"]["avg_fps"], 26.75, places=2)

    def test_provenance_and_cleanup_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "20261212T120000Z_comprehensive_rtmp_hls"
            (run_dir / "raw" / "player").mkdir(parents=True)
            (run_dir / "config.resolved.yaml").write_text("path:\n  id: path_a_rtmp_hls\n", encoding="utf-8")
            (run_dir / "environment.json").write_text("{}", encoding="utf-8")
            (run_dir / "metrics.json").write_text('{"ux_metrics": {"UX-02": {"value": 100.0}}}', encoding="utf-8")
            (run_dir / "raw" / "player" / "viewer_1.json").write_text("{}", encoding="utf-8")
            (run_dir / "raw" / "player" / "viewer_marker.json").write_text("{}", encoding="utf-8")
            (run_dir / "stage_summaries.json").write_text(
                json.dumps({
                    "provenance_flags": {"is_derived_media": True, "derived_fixture_id": "Media-01_sync_marker.mkv"},
                    "stage_summaries": {"stage_1_baseline": {"fps": 29.9}},
                    "evidence_summary": {"stages_completed": ["stage_1_baseline"]},
                }),
                encoding="utf-8",
            )
            (run_dir / "persistence_status.json").write_text(
                json.dumps({"state": "complete", "persisted_metric_count": 23, "missing_metric_ids": []}),
                encoding="utf-8",
            )

            meta = build_run_metadata_from_dir(run_dir)
            self.assertTrue(meta["provenance"]["is_derived_media"])
            self.assertEqual(meta["provenance"]["derived_fixture_id"], "Media-01_sync_marker.mkv")
            self.assertIn("stage_summaries", meta)
            self.assertIn("evidence_summary", meta)
            self.assertGreaterEqual(len(meta["evidence_refs"]), 5)

            # Cleanup rejects when evidence_summary or stage_summaries missing in MongoDB
            incomplete_db = _FakeDB({"run_id": run_dir.name, "persistence_status": {"state": "complete"}}, obs_count=23)
            ok, reason = is_run_verified_in_mongo(run_dir, db=incomplete_db)
            self.assertFalse(ok)
            self.assertEqual(reason, "missing_evidence_summary_in_mongo")

            complete_db = _FakeDB(
                {
                    "run_id": run_dir.name,
                    "persistence_status": {"state": "complete"},
                    "evidence_summary": {"artifact_count": 6},
                    "stage_summaries": {"stage_1_baseline": {"fps": 29.9}},
                },
                obs_count=23,
            )
            ok2, reason2 = is_run_verified_in_mongo(run_dir, db=complete_db)
            self.assertTrue(ok2)
            self.assertEqual(reason2, "verified_in_mongo")


if __name__ == "__main__":
    unittest.main()
