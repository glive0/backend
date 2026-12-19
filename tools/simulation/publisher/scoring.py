"""YAML-driven expectation and weightage scoring for OpalLive simulation runs."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PUBLISHER_ROOT = Path(__file__).resolve().parent
DEFAULT_EXPECTATIONS_PATH = PUBLISHER_ROOT / "configs" / "expectations.yaml"


@dataclass(frozen=True)
class MetricExpectation:
    """Expectation definition for a single viewer-experience metric."""

    weight: int
    direction: str  # "lower_is_better" | "higher_is_better"
    applicability: tuple[str, ...]  # ("hls", "whep")
    expected_hls: float
    expected_whep: float | None = None
    use_abs: bool = False
    rate_window_s: float | None = None

    def target_for(self, delivery_mode: str) -> float | None:
        if delivery_mode not in self.applicability:
            return None
        if delivery_mode == "whep" and self.expected_whep is not None:
            return self.expected_whep
        return self.expected_hls


def load_expectation_config(
    expectations_path: Path = DEFAULT_EXPECTATIONS_PATH,
) -> tuple[dict[str, MetricExpectation], list[tuple[float, str]], float]:
    """Load and validate expectation matrix, grade bands, and critical-failure cap from YAML."""
    data = yaml.safe_load(expectations_path.read_text(encoding="utf-8")) or {}
    raw_metrics = data.get("metrics") or {}
    if not raw_metrics:
        raise ValueError(f"No metrics defined in {expectations_path}")

    matrix: dict[str, MetricExpectation] = {}
    total_weight = 0
    for key, cfg in raw_metrics.items():
        weight = int(cfg["weight"])
        if weight <= 0:
            raise ValueError(f"Metric '{key}' weight must be > 0, got {weight}")
        total_weight += weight

        direction = str(cfg["direction"]).strip()
        if direction not in {"lower_is_better", "higher_is_better"}:
            raise ValueError(f"Invalid direction '{direction}' for metric '{key}'")

        applicability = tuple(str(m).lower().strip() for m in (cfg.get("applicability") or []))
        if not applicability or any(m not in {"hls", "whep"} for m in applicability):
            raise ValueError(f"Invalid applicability '{applicability}' for metric '{key}'")

        expected_hls = float(cfg["expected_hls"])
        if expected_hls <= 0:
            raise ValueError(f"Metric '{key}' expected_hls must be > 0, got {expected_hls}")

        expected_whep = float(cfg["expected_whep"]) if cfg.get("expected_whep") is not None else None
        if expected_whep is not None and expected_whep <= 0:
            raise ValueError(f"Metric '{key}' expected_whep must be > 0, got {expected_whep}")

        rate_window_s = float(cfg["rate_window_s"]) if cfg.get("rate_window_s") is not None else None
        if rate_window_s is not None and rate_window_s <= 0:
            raise ValueError(f"Metric '{key}' rate_window_s must be > 0, got {rate_window_s}")

        matrix[key] = MetricExpectation(
            weight=weight,
            direction=direction,
            applicability=applicability,
            expected_hls=expected_hls,
            expected_whep=expected_whep,
            use_abs=bool(cfg.get("use_abs", False)),
            rate_window_s=rate_window_s,
        )

    if total_weight != 100:
        raise ValueError(f"Metric weights in {expectations_path} must sum to 100, got {total_weight}")

    raw_grades = data.get("grades") or []
    if not raw_grades:
        raise ValueError(f"No grade thresholds defined in {expectations_path}")
    grades = [(float(g["min_score"]), str(g["label"])) for g in raw_grades]
    for i in range(len(grades) - 1):
        if grades[i][0] <= grades[i + 1][0]:
            raise ValueError(f"Grade thresholds in {expectations_path} must be strictly descending")
    if grades[-1][0] != 0.0:
        raise ValueError(f"Grade thresholds in {expectations_path} must end at 0.0 floor, got {grades[-1][0]}")

    if "critical_failure_cap" not in data or data["critical_failure_cap"] is None:
        raise ValueError(f"No critical_failure_cap defined in {expectations_path}")
    cap = float(data["critical_failure_cap"])
    if not (0.0 <= cap <= 10.0):
        raise ValueError(f"critical_failure_cap must be in [0.0, 10.0], got {cap}")

    return matrix, grades, cap


def compute_metric_score(
    actual: float | int | None,
    spec: MetricExpectation,
    delivery_mode: str = "hls",
    observed_duration_s: float | None = None,
) -> float | None:
    """Compute continuous 0-10 score from expected target, direction, and optional rate normalization."""
    if actual is None:
        return None
    expected = spec.target_for(delivery_mode)
    if expected is None:
        return None

    val = abs(float(actual)) if spec.use_abs else float(actual)
    if spec.rate_window_s is not None and observed_duration_s is not None and observed_duration_s > 0:
        val = val * (spec.rate_window_s / float(observed_duration_s))

    if spec.direction == "lower_is_better":
        if val <= 0.0:
            return 10.0
        return round(min(10.0, (expected / val) * 10.0), 2)
    if spec.direction == "higher_is_better":
        if val <= 0.0:
            return 0.0
        return round(min(10.0, (val / expected) * 10.0), 2)
    raise ValueError(f"Unsupported direction: {spec.direction}")


def score_individual_metrics(
    metrics: dict[str, float | int | None],
    delivery_mode: str = "hls",
    observed_duration_s: float | None = None,
    expectations_path: Path = DEFAULT_EXPECTATIONS_PATH,
    matrix: dict[str, MetricExpectation] | None = None,
) -> dict[str, float | None]:
    """Compute 0-10 scores for all metrics in the expectation matrix."""
    mode = delivery_mode.lower().strip()
    active_matrix = matrix if matrix is not None else load_expectation_config(expectations_path)[0]
    return {
        key: compute_metric_score(
            metrics.get(key),
            spec,
            delivery_mode=mode,
            observed_duration_s=observed_duration_s,
        )
        for key, spec in active_matrix.items()
    }


def grade_from_score(score: float, grades: list[tuple[float, str]]) -> str:
    """Map numeric 0-10 overall score to qualitative grade."""
    for min_score, label in grades:
        if score >= min_score:
            return label
    return grades[-1][1]


def evaluate_run_score(
    metrics: dict[str, float | int | None],
    delivery_mode: str = "hls",
    observed_duration_s: float | None = None,
    expectations_path: Path = DEFAULT_EXPECTATIONS_PATH,
) -> dict[str, Any]:
    """Calculate normalized weighted score (0-10), grade, and critical-failure caps."""
    matrix, grades, cap = load_expectation_config(expectations_path)

    mode = delivery_mode.lower().strip()
    metric_scores = score_individual_metrics(
        metrics,
        delivery_mode=mode,
        observed_duration_s=observed_duration_s,
        matrix=matrix,
    )

    applicable_weight = 0
    weighted_sum = 0.0
    excluded_metrics: list[str] = []
    normalized_metrics: dict[str, dict[str, Any]] = {}
    targets_met = 0
    targets_total = 0
    missed_targets: list[str] = []

    for key, spec in matrix.items():
        s = metric_scores.get(key)
        if s is None:
            excluded_metrics.append(key)
            continue
        applicable_weight += spec.weight
        weighted_sum += s * spec.weight
        targets_total += 1
        if s >= 10.0:
            targets_met += 1
        else:
            missed_targets.append(key)
        if spec.rate_window_s is not None and observed_duration_s is not None and observed_duration_s > 0:
            raw_val = float(metrics[key])
            normalized_metrics[key] = {
                "raw_count": raw_val,
                "observed_duration_s": float(observed_duration_s),
                "rate_window_s": spec.rate_window_s,
                "normalized_rate": round(raw_val * (spec.rate_window_s / float(observed_duration_s)), 2),
                "statistically_representative": float(observed_duration_s) >= 60.0,
            }

    raw_score = (weighted_sum / applicable_weight) if applicable_weight > 0 else 0.0

    # Critical-failure conditions: playback_success_rate_pct == 0 (or None) or playback_continuity_pct == 0
    success = metrics.get("playback_success_rate_pct")
    continuity = metrics.get("playback_continuity_pct")
    critical_failure = (
        success is None
        or float(success) <= 0.0
        or (continuity is not None and float(continuity) <= 0.0)
    )
    overall_score = min(raw_score, cap) if critical_failure else raw_score
    overall_rounded = round(overall_score, 1)

    return {
        "delivery_mode": mode,
        "overall_score": overall_rounded,
        "grade": grade_from_score(overall_rounded, grades=grades),
        "targets_met": targets_met,
        "targets_total": targets_total,
        "targets_met_label": f"{targets_met}/{targets_total}",
        "missed_targets": missed_targets,
        "critical_failure_capped": critical_failure,
        "applicable_weight_pct": applicable_weight,
        "excluded_metrics": excluded_metrics,
        "normalized_metrics": normalized_metrics,
        "metric_scores": metric_scores,
    }
