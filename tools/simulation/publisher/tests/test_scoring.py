"""Unit tests for OpalLive YAML-driven scoring and grading."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

PUBLISHER_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PUBLISHER_ROOT))

from scoring import (  # noqa: E402
    compute_metric_score,
    evaluate_run_score,
    grade_from_score,
    load_expectation_config,
)


class TestScoring(unittest.TestCase):
    def test_weights_sum_to_100(self) -> None:
        matrix, grades, cap = load_expectation_config()
        self.assertEqual(sum(m.weight for m in matrix.values()), 100)
        self.assertEqual(grades[-1][0], 0.0)
        self.assertEqual(cap, 2.0)

    def test_yaml_validation_rejects_bad_weights_and_missing_floor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_w = Path(tmp) / "bad_weights.yaml"
            bad_w.write_text(
                """
critical_failure_cap: 2.0
grades:
  - min_score: 0.0
    label: "Poor"
metrics:
  startup_time_ms:
    weight: 50
    direction: "lower_is_better"
    applicability: ["hls"]
    expected_hls: 3000.0
""",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "must sum to 100"):
                load_expectation_config(bad_w)

            no_floor = Path(tmp) / "no_floor.yaml"
            no_floor.write_text(
                """
critical_failure_cap: 2.0
grades:
  - min_score: 5.0
    label: "Pass"
metrics:
  startup_time_ms:
    weight: 100
    direction: "lower_is_better"
    applicability: ["hls"]
    expected_hls: 3000.0
""",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "0.0 floor"):
                load_expectation_config(no_floor)

    def test_formula_examples(self) -> None:
        matrix, _, _ = load_expectation_config()
        self.assertEqual(compute_metric_score(3470.0, matrix["startup_time_ms"], "hls"), 8.65)
        self.assertEqual(compute_metric_score(7400.0, matrix["glass_to_glass_latency_ms"], "hls"), 6.76)
        self.assertEqual(compute_metric_score(2.4, matrix["dropped_frame_ratio_pct"], "hls"), 4.17)
        self.assertEqual(compute_metric_score(100.0, matrix["playback_success_rate_pct"], "hls"), 10.0)
        self.assertEqual(compute_metric_score(25.7, matrix["av_sync_ms"], "hls"), 10.0)
        self.assertEqual(compute_metric_score(-25.7, matrix["av_sync_ms"], "hls"), 10.0)

    def test_rebuffering_count_normalizes_by_observed_duration(self) -> None:
        matrix, _, _ = load_expectation_config()
        spec = matrix["rebuffering_count"]
        # 1 rebuffer in 600s meets target (1 per 10 min -> 10.0)
        self.assertEqual(compute_metric_score(1, spec, "hls", observed_duration_s=600.0), 10.0)
        # 1 rebuffer in 20s == 30 per 10 min -> 1/30 * 10 = 0.33
        self.assertEqual(compute_metric_score(1, spec, "hls", observed_duration_s=20.0), 0.33)
        # 0 rebuffers in any duration -> 10.0
        self.assertEqual(compute_metric_score(0, spec, "hls", observed_duration_s=20.0), 10.0)

    def test_whep_uses_subsecond_g2g_expectation(self) -> None:
        matrix, _, _ = load_expectation_config()
        self.assertEqual(compute_metric_score(376.03, matrix["glass_to_glass_latency_ms"], "whep"), 10.0)
        self.assertEqual(compute_metric_score(2000.0, matrix["glass_to_glass_latency_ms"], "whep"), 5.0)

    def test_na_recovery_normalizes_weights_for_rtmp_run(self) -> None:
        result = evaluate_run_score(
            {
                "startup_time_ms": 3880.9,
                "playback_success_rate_pct": 100.0,
                "glass_to_glass_latency_ms": 8671.98,
                "rebuffering_ratio_pct": 0.0,
                "rebuffering_count": 0,
                "playback_continuity_pct": 100.0,
                "dropped_frame_ratio_pct": 2.045,
                "video_freeze_duration_ms": 0.0,
                "av_sync_ms": -6.77,
                "recovery_time_ms": None,
            },
            delivery_mode="hls",
            observed_duration_s=18.0,
        )
        self.assertEqual(result["applicable_weight_pct"], 90)
        self.assertEqual(result["excluded_metrics"], ["recovery_time_ms"])
        self.assertFalse(result["critical_failure_capped"])
        self.assertEqual(result["overall_score"], 8.4)
        self.assertEqual(result["grade"], "Very Good")
        self.assertEqual(result["targets_met_label"], "6/9")
        self.assertEqual(
            result["missed_targets"],
            ["startup_time_ms", "glass_to_glass_latency_ms", "dropped_frame_ratio_pct"],
        )
        rebuf_norm = result["normalized_metrics"]["rebuffering_count"]
        self.assertEqual(rebuf_norm["raw_count"], 0.0)
        self.assertEqual(rebuf_norm["observed_duration_s"], 18.0)
        self.assertFalse(rebuf_norm["statistically_representative"])

    def test_zero_actual_values_safe_for_both_directions(self) -> None:
        matrix, _, _ = load_expectation_config()
        # lower_is_better: 0 -> 10.0 (no ZeroDivisionError)
        self.assertEqual(compute_metric_score(0.0, matrix["startup_time_ms"], "hls"), 10.0)
        self.assertEqual(compute_metric_score(0, matrix["video_freeze_duration_ms"], "hls"), 10.0)
        # higher_is_better: 0 -> 0.0
        self.assertEqual(compute_metric_score(0.0, matrix["playback_success_rate_pct"], "hls"), 0.0)

    def test_misordered_grades_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_g = Path(tmp) / "bad_grades.yaml"
            bad_g.write_text(
                """
critical_failure_cap: 2.0
grades:
  - min_score: 0.0
    label: "Poor"
  - min_score: 8.0
    label: "Very Good"
metrics:
  startup_time_ms:
    weight: 100
    direction: "lower_is_better"
    applicability: ["hls"]
    expected_hls: 3000.0
""",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "strictly descending"):
                load_expectation_config(bad_g)

    def test_critical_failure_caps_score_and_grade(self) -> None:
        result = evaluate_run_score({
            "startup_time_ms": None,
            "playback_success_rate_pct": 0.0,
            "glass_to_glass_latency_ms": None,
            "rebuffering_ratio_pct": 0.0,
            "rebuffering_count": 0,
            "playback_continuity_pct": 0.0,
            "dropped_frame_ratio_pct": 0.0,
            "video_freeze_duration_ms": 0.0,
            "av_sync_ms": None,
            "recovery_time_ms": None,
        })
        self.assertTrue(result["critical_failure_capped"])
        self.assertLessEqual(result["overall_score"], 2.0)
        self.assertEqual(result["grade"], "Poor")

    def test_grade_boundaries(self) -> None:
        _, grades, _ = load_expectation_config()
        self.assertEqual(grade_from_score(9.0, grades), "Excellent")
        self.assertEqual(grade_from_score(8.9, grades), "Very Good")
        self.assertEqual(grade_from_score(7.0, grades), "Good")
        self.assertEqual(grade_from_score(6.0, grades), "Average")
        self.assertEqual(grade_from_score(5.0, grades), "Below Average")
        self.assertEqual(grade_from_score(4.9, grades), "Poor")

    def test_custom_expectations_yaml_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            custom_yaml = Path(tmp) / "custom_expectations.yaml"
            custom_yaml.write_text(
                """
critical_failure_cap: 1.5
grades:
  - min_score: 9.0
    label: "Excellent"
  - min_score: 0.0
    label: "Poor"
metrics:
  startup_time_ms:
    weight: 50
    direction: "lower_is_better"
    applicability: ["hls"]
    expected_hls: 2000.0
  playback_success_rate_pct:
    weight: 50
    direction: "higher_is_better"
    applicability: ["hls", "whep"]
    expected_hls: 100.0
""",
                encoding="utf-8",
            )
            res = evaluate_run_score(
                {"startup_time_ms": 4000.0, "playback_success_rate_pct": 100.0},
                delivery_mode="hls",
                expectations_path=custom_yaml,
            )
            self.assertEqual(res["overall_score"], 7.5)
            self.assertEqual(res["grade"], "Poor")
            res_whep = evaluate_run_score(
                {"startup_time_ms": 4000.0, "playback_success_rate_pct": 100.0},
                delivery_mode="whep",
                expectations_path=custom_yaml,
            )
            self.assertEqual(res_whep["applicable_weight_pct"], 50)
            self.assertEqual(res_whep["overall_score"], 10.0)


if __name__ == "__main__":
    unittest.main()
