"""Benchmark Set lifecycle, immutable configuration snapshots, applicability matrix & coverage."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from pymongo.database import Database

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent
sys.path.insert(0, str(E2E_ROOT / "resolver"))

from path_registry import PATH_SPECS, get_applicable_values, load_variations_registry  # noqa: E402

IMMUTABLE_LOCKED_STATUSES = {
    "running",
    "execution_complete",
    "analysis_running",
    "completed",
    "partial",
    "failed",
    "archived",
    "pending_deletion_review",
    "approved_for_deletion",
    "purged",
}


def _sha256_paths(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        if p.is_file():
            h.update(p.name.encode("utf-8"))
            h.update(p.read_bytes())
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and "__pycache__" not in child.parts and ".venv" not in child.parts:
                    h.update(str(child.relative_to(p)).encode("utf-8"))
                    h.update(child.read_bytes())
    return h.hexdigest()


def _git_commit(repo_root: Path) -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=repo_root, text=True).strip()
    except Exception:
        return None


def build_configuration_snapshot(
    e2e_root: Path | None = None,
    versions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Capture frozen configuration snapshot & SHA-256 checksums for reproducibility."""
    root = e2e_root or E2E_ROOT
    repo = root.parent.parent
    vers = versions or {}

    infra_hash = _sha256_paths([repo / "infra"])
    player_hash = _sha256_paths([repo / "benchmark" / "player" / "src", repo / "benchmark" / "player" / "package.json"])
    media_hash = _sha256_paths([repo / "benchmark" / "media" / "README.md"])
    paths_hash = _sha256_paths([root / "configs" / "paths.yaml"])
    vars_hash = _sha256_paths([root / "configs" / "variations.yaml"])
    metrics_hash = _sha256_paths([root / "METRICS.md"])

    snapshot: dict[str, Any] = {
        "infra": {"version": vers.get("infra", "INFRA-V1"), "snapshot_hash": infra_hash},
        "player": {"version": vers.get("player", "PLAYER-V1"), "snapshot_hash": player_hash},
        "media": {"version": vers.get("media", "MEDIA-V1"), "snapshot_hash": media_hash},
        "paths": {"version": vers.get("paths", "PATH-V1"), "snapshot_hash": paths_hash},
        "variations": {"version": vers.get("variations", "VAR-V1"), "snapshot_hash": vars_hash},
        "metrics": {"version": vers.get("metrics", "METRICS-V1"), "snapshot_hash": metrics_hash},
        "framework": {"version": vers.get("framework", "E2E-V1"), "commit": _git_commit(repo)},
    }
    canonical = json.dumps(snapshot, sort_keys=True).encode("utf-8")
    snapshot["overall_snapshot_hash"] = hashlib.sha256(canonical).hexdigest()
    return snapshot


def build_applicability_matrix(
    path_slugs: list[str] | None = None,
    var_ids: list[str] | None = None,
    repetitions: int = 1,
    excluded_vars: list[tuple[str, str]] | None = None,
    excluded_values: dict[tuple[str, str], list[Any]] | None = None,
    e2e_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Build explicit path-to-variation applicability matrix with optional approved exclusions."""
    root = e2e_root or E2E_ROOT
    reg = load_variations_registry(root / "configs" / "variations.yaml")
    target_paths = path_slugs or list(PATH_SPECS.keys())
    target_vars = var_ids or list(reg.keys())
    ex_vars = set(excluded_vars or [])
    ex_vals = excluded_values or {}

    matrix: list[dict[str, Any]] = []
    for pslug in target_paths:
        spec = PATH_SPECS[pslug]
        for vid in target_vars:
            vals = get_applicable_values(vid, pslug, registry=reg)
            is_var_excluded = (pslug, vid) in ex_vars
            val_ex = set(ex_vals.get((pslug, vid), []))
            effective_vals = [] if is_var_excluded else [v for v in vals if v not in val_ex]
            applicable = len(vals) > 0 and not is_var_excluded and len(effective_vals) > 0
            reason = None
            if is_var_excluded:
                reason = f"Explicitly excluded (path/variation): ({pslug}, {vid})"
            elif len(vals) == 0:
                if vid == "VAR-08" and not spec.supports_hls_proxy:
                    reason = "HLS bandwidth proxy not applicable to WHEP WebRTC delivery"
                else:
                    reason = f"Variation {vid} not applicable to {pslug}"
            elif len(effective_vals) == 0:
                reason = f"All values excluded for ({pslug}, {vid})"
            matrix.append({
                "path_slug": pslug,
                "var_id": vid,
                "applicable": applicable,
                "excluded_var": is_var_excluded,
                "excluded_values": sorted(val_ex, key=str) if val_ex else [],
                "reason": reason,
                "planned_values": effective_vals,
                "repetitions": repetitions if applicable else 0,
                "expected_runs": len(effective_vals) * repetitions if applicable else 0,
                "completed_runs": 0,
                "failed_runs": 0,
            })
    return matrix


def compute_expected_coverage(applicability_matrix: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute expected paths, sweeps, and runs dynamically from the frozen matrix."""
    applicable_entries = [e for e in applicability_matrix if e.get("applicable")]
    expected_paths = len({e["path_slug"] for e in applicable_entries})
    expected_sweeps = len(applicable_entries)
    expected_runs = sum(int(e.get("expected_runs", 0)) for e in applicable_entries)
    return {
        "expected_paths": expected_paths,
        "completed_paths": 0,
        "pending_paths": expected_paths,
        "partial_paths": 0,
        "failed_paths": 0,
        "expected_sweeps": expected_sweeps,
        "completed_sweeps": 0,
        "expected_runs": expected_runs,
        "pending_runs": expected_runs,
        "in_progress_runs": 0,
        "completed_runs": 0,
        "failed_runs": 0,
        "missing_metric_observations": 0,
        "valid_measured_observations": 0,
        "not_measured_observations": 0,
        "not_applicable_observations": 0,
        "invalid_observations": 0,
        "invalid_runs": 0,
    }


def create_benchmark_set(
    db: Database,
    master_tracker_id: str,
    set_number: int,
    name: str,
    set_type: str = "baseline",
    parent_set_id: str | None = None,
    baseline_set_id: str | None = None,
    change: dict[str, Any] | None = None,
    versions: dict[str, str] | None = None,
    path_slugs: list[str] | None = None,
    var_ids: list[str] | None = None,
    repetitions: int = 1,
    excluded_vars: list[tuple[str, str]] | None = None,
    excluded_values: dict[tuple[str, str], list[Any]] | None = None,
    e2e_root: Path | None = None,
) -> dict[str, Any]:
    """Create an immutable-snapshot Benchmark Set under an existing Master Tracker."""
    tracker = db["master_trackers"].find_one({"master_tracker_id": master_tracker_id})
    if not tracker:
        raise ValueError(f"Master Tracker '{master_tracker_id}' does not exist.")

    set_id = f"{master_tracker_id}-SET-{set_number:03d}"
    if db["benchmark_sets"].find_one({"benchmark_set_id": set_id}):
        raise ValueError(f"Benchmark Set '{set_id}' already exists.")
    if parent_set_id and not db["benchmark_sets"].find_one({"benchmark_set_id": parent_set_id, "master_tracker_id": master_tracker_id}):
        raise ValueError(f"Invalid parent_set_id '{parent_set_id}' for tracker '{master_tracker_id}'.")
    if baseline_set_id and not db["benchmark_sets"].find_one({"benchmark_set_id": baseline_set_id, "master_tracker_id": master_tracker_id}):
        raise ValueError(f"Invalid baseline_set_id '{baseline_set_id}' for tracker '{master_tracker_id}'.")

    snapshot = build_configuration_snapshot(e2e_root=e2e_root, versions=versions)
    matrix = build_applicability_matrix(
        path_slugs=path_slugs,
        var_ids=var_ids,
        repetitions=repetitions,
        excluded_vars=excluded_vars,
        excluded_values=excluded_values,
        e2e_root=e2e_root,
    )
    coverage = compute_expected_coverage(matrix)
    now = dt.datetime.now(dt.timezone.utc)

    doc: dict[str, Any] = {
        "benchmark_set_id": set_id,
        "master_tracker_id": master_tracker_id,
        "set_number": int(set_number),
        "name": name,
        "type": set_type,
        "parent_set_id": parent_set_id,
        "baseline_set_id": baseline_set_id or (set_id if set_type == "baseline" else tracker.get("baseline_set_id")),
        "change": change or {"summary": name, "change_categories": [], "jira_refs": [], "commit_refs": []},
        "configuration_snapshot": snapshot,
        "applicability_matrix": matrix,
        "execution_scope": {
            "all_registered_paths_required": path_slugs is None,
            "all_applicable_variations_required": var_ids is None,
            "all_primary_metrics_required": True,
        },
        "coverage": coverage,
        "analysis": {"status": "not_started", "insights_generated": 0, "reports_generated": 0},
        "status": "draft",
        "created_at": now,
        "completed_at": None,
        "schema_version": "1.0.0",
    }
    db["benchmark_sets"].insert_one(doc)

    tracker_updates: dict[str, Any] = {"latest_set_id": set_id, "updated_at": now}
    if set_type == "baseline" and tracker.get("baseline_set_id") is None:
        tracker_updates["baseline_set_id"] = set_id
    db["master_trackers"].update_one({"master_tracker_id": master_tracker_id}, {"$set": tracker_updates})
    return doc


def get_benchmark_set(db: Database, benchmark_set_id: str) -> dict[str, Any] | None:
    return db["benchmark_sets"].find_one({"benchmark_set_id": benchmark_set_id}, {"_id": 0})


def update_set_configuration(db: Database, benchmark_set_id: str, new_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Allow config updates only in draft; block silent mutation once validated/running."""
    sdoc = get_benchmark_set(db, benchmark_set_id)
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")
    if sdoc["status"] != "draft":
        raise RuntimeError(
            f"Configuration of Benchmark Set '{benchmark_set_id}' is immutable in status '{sdoc['status']}'. Create a new Benchmark Set."
        )
    db["benchmark_sets"].update_one({"benchmark_set_id": benchmark_set_id}, {"$set": {"configuration_snapshot": new_snapshot}})
    return get_benchmark_set(db, benchmark_set_id)  # type: ignore[return-value]


def transition_benchmark_set(db: Database, benchmark_set_id: str, target_status: str) -> dict[str, Any]:
    sdoc = get_benchmark_set(db, benchmark_set_id)
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")
    updates: dict[str, Any] = {"status": target_status}
    if target_status == "completed":
        updates["completed_at"] = dt.datetime.now(dt.timezone.utc)
    db["benchmark_sets"].update_one({"benchmark_set_id": benchmark_set_id}, {"$set": updates})
    return get_benchmark_set(db, benchmark_set_id)  # type: ignore[return-value]


def refresh_set_coverage_and_status(db: Database, benchmark_set_id: str) -> dict[str, Any]:
    """Recompute logical-trial coverage, path_status, measurement completeness & completion gate."""
    sdoc = get_benchmark_set(db, benchmark_set_id)
    if not sdoc:
        raise ValueError(f"Benchmark Set '{benchmark_set_id}' not found.")

    runs = list(db["e2e_runs"].find(
        {"benchmark_set_id": benchmark_set_id},
        {"_id": 0, "run_id": 1, "trial_id": 1, "attempt_number": 1, "status": 1, "path_slug": 1, "persistence_status.state": 1, "execution_validity.player_session_valid": 1},
    ))
    sweeps = list(db["sweeps"].find({"benchmark_set_id": benchmark_set_id}, {"_id": 0, "path_slug": 1, "status": 1}))
    obs = list(db["metric_observations"].find({"benchmark_set_id": benchmark_set_id}, {"_id": 0, "status": 1}))
    insights = list(db["insights"].find({"benchmark_set_id": benchmark_set_id, "lifecycle.status": "active"}, {"_id": 0, "scope.pipeline_path": 1}))
    reports_count = db["analysis_reports"].count_documents({"benchmark_set_ids": benchmark_set_id})

    # Group runs by logical trial_id (fallback to run_id for legacy/unlinked trials)
    by_trial: dict[str, list[dict[str, Any]]] = {}
    for r in runs:
        tid = r.get("trial_id") or r["run_id"]
        by_trial.setdefault(tid, []).append(r)

    completed_trials = 0
    in_progress_trials = 0
    failed_trials = 0
    for tid, attempts in by_trial.items():
        attempts_sorted = sorted(attempts, key=lambda a: int(a.get("attempt_number", 1)))
        if any(a.get("status") == "completed" and a.get("persistence_status", {}).get("state") == "complete" for a in attempts_sorted):
            completed_trials += 1
        elif any(a.get("status") == "running" for a in attempts_sorted):
            in_progress_trials += 1
        else:
            failed_trials += 1

    cov = dict(sdoc["coverage"])
    expected_runs = int(cov.get("expected_runs", 0))
    pending_trials = max(0, expected_runs - completed_trials - in_progress_trials - failed_trials)

    invalid_runs = sum(1 for r in runs if not r.get("execution_validity", {}).get("player_session_valid", True))
    expected_obs = sum(1 for r in runs if r.get("status") == "completed") * 23
    missing_obs = max(0, expected_obs - len(obs))
    valid_measured = sum(1 for o in obs if o.get("status") == "ok")
    not_measured = sum(1 for o in obs if o.get("status") == "not_measured")
    not_applicable = sum(1 for o in obs if o.get("status") == "not_applicable")
    invalid_obs = sum(1 for o in obs if o.get("status") == "invalid")

    # Per-path independent status
    matrix = sdoc.get("applicability_matrix", [])
    path_status: dict[str, dict[str, Any]] = {}
    for entry in matrix:
        if not entry.get("applicable"):
            continue
        ps = entry["path_slug"]
        p_entry = path_status.setdefault(ps, {
            "expected_variations": 0, "completed_variations": 0,
            "expected_runs": 0, "completed_runs": 0, "in_progress_runs": 0, "failed_runs": 0,
            "execution_status": "pending", "insight_status": "not_started",
        })
        p_entry["expected_variations"] += 1
        p_entry["expected_runs"] += int(entry.get("expected_runs", 0))

    for ps, p_entry in path_status.items():
        p_runs = [r for r in runs if r.get("path_slug") == ps]
        p_trials: dict[str, list[dict[str, Any]]] = {}
        for r in p_runs:
            p_trials.setdefault(r.get("trial_id") or r["run_id"], []).append(r)
        p_comp = sum(1 for atts in p_trials.values() if any(a.get("status") == "completed" and a.get("persistence_status", {}).get("state") == "complete" for a in atts))
        p_prog = sum(1 for atts in p_trials.values() if not any(a.get("status") == "completed" for a in atts) and any(a.get("status") == "running" for a in atts))
        p_fail = len(p_trials) - p_comp - p_prog
        p_sweeps_done = sum(1 for s in sweeps if s.get("path_slug") == ps and s.get("status") == "completed")
        p_entry["completed_variations"] = p_sweeps_done
        p_entry["completed_runs"] = p_comp
        p_entry["in_progress_runs"] = p_prog
        p_entry["failed_runs"] = p_fail
        if p_comp >= p_entry["expected_runs"] and p_fail == 0 and p_entry["expected_runs"] > 0:
            p_entry["execution_status"] = "completed"
        elif p_comp > 0 and p_fail > 0:
            p_entry["execution_status"] = "partial"
        elif p_comp > 0 or p_prog > 0:
            p_entry["execution_status"] = "running"
        elif p_fail > 0:
            p_entry["execution_status"] = "failed"
        p_ins = [i for i in insights if i.get("scope", {}).get("pipeline_path") == ps]
        p_entry["insight_status"] = "completed" if p_ins else "not_started"

    completed_paths = sum(1 for p in path_status.values() if p["execution_status"] == "completed")
    partial_paths = sum(1 for p in path_status.values() if p["execution_status"] == "partial")
    failed_paths = sum(1 for p in path_status.values() if p["execution_status"] == "failed")
    pending_paths = max(0, len(path_status) - completed_paths - partial_paths - failed_paths)
    completed_sweeps = sum(1 for s in sweeps if s.get("status") == "completed")

    cov.update({
        "completed_paths": completed_paths,
        "pending_paths": pending_paths,
        "partial_paths": partial_paths,
        "failed_paths": failed_paths,
        "completed_sweeps": completed_sweeps,
        "pending_runs": pending_trials,
        "in_progress_runs": in_progress_trials,
        "completed_runs": completed_trials,
        "failed_runs": failed_trials,
        "missing_metric_observations": missing_obs,
        "valid_measured_observations": valid_measured,
        "not_measured_observations": not_measured,
        "not_applicable_observations": not_applicable,
        "invalid_observations": invalid_obs,
        "invalid_runs": invalid_runs,
    })

    exec_done = (
        completed_paths >= cov["expected_paths"]
        and completed_sweeps >= cov["expected_sweeps"]
        and completed_trials >= expected_runs
        and failed_trials == 0
        and in_progress_trials == 0
        and missing_obs == 0
        and invalid_runs == 0
        and invalid_obs == 0
    )
    analysis_done = len(insights) > 0 and reports_count > 0

    if exec_done and analysis_done:
        new_status = "completed"
        analysis_status = "completed"
    elif exec_done:
        new_status = "execution_complete"
        analysis_status = "in_progress" if insights else "not_started"
    elif (completed_trials > 0 and failed_trials > 0) or invalid_runs > 0 or invalid_obs > 0:
        new_status = "partial"
        analysis_status = "partial" if insights else "not_started"
    elif completed_trials > 0 or in_progress_trials > 0:
        new_status = "running"
        analysis_status = "partial" if insights else "not_started"
    elif failed_trials > 0:
        new_status = "failed"
        analysis_status = "not_started"
    else:
        new_status = sdoc["status"]
        analysis_status = sdoc["analysis"]["status"]

    updates: dict[str, Any] = {
        "path_status": path_status,
        "coverage": cov,
        "analysis": {"status": analysis_status, "insights_generated": len(insights), "reports_generated": reports_count},
        "status": new_status,
    }
    if new_status == "completed" and sdoc.get("completed_at") is None:
        updates["completed_at"] = dt.datetime.now(dt.timezone.utc)

    db["benchmark_sets"].update_one({"benchmark_set_id": benchmark_set_id}, {"$set": updates})
    return get_benchmark_set(db, benchmark_set_id)  # type: ignore[return-value]
