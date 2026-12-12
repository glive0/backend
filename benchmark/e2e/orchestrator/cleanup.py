"""Safe, idempotent cleanup utility for verified-persisted E2E run directories."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

E2E_ROOT = Path(__file__).resolve().parent.parent
RUNS_ROOT = E2E_ROOT / "runs"

sys.path.insert(0, str(E2E_ROOT / "reporting"))


def is_run_verified_in_mongo(run_dir: Path, db: Any = None) -> tuple[bool, str]:
    """Verify persistence_status.json and MongoDB Atlas confirm 23/23 complete persistence."""
    ps_file = run_dir / "persistence_status.json"
    if not ps_file.exists():
        return False, "missing_persistence_status_json"
    ps = json.loads(ps_file.read_text(encoding="utf-8-sig"))
    if ps.get("state") != "complete" or ps.get("persisted_metric_count") != 23 or ps.get("missing_metric_ids"):
        return False, f"incomplete_local_persistence_state:{ps.get('state')}"

    if db is None:
        return True, "verified_local_status"

    run_doc = db["e2e_runs"].find_one({"run_id": run_dir.name})
    if not run_doc or run_doc.get("persistence_status", {}).get("state") != "complete":
        return False, "run_not_complete_in_mongo"
    if not run_doc.get("evidence_summary"):
        return False, "missing_evidence_summary_in_mongo"
    if (run_dir / "stage_summaries.json").exists() and not run_doc.get("stage_summaries"):
        return False, "missing_stage_summaries_in_mongo"
    obs_count = db["metric_observations"].count_documents({"run_id": run_dir.name})
    if obs_count != 23:
        return False, f"mongo_observation_count_mismatch:{obs_count}"
    return True, "verified_in_mongo"


def cleanup_run_dir(run_dir: Path, db: Any = None, dry_run: bool = False) -> dict[str, Any]:
    """Safely remove temporary run artifacts only after verified MongoDB persistence."""
    resolved = run_dir.resolve()
    if RUNS_ROOT.resolve() not in resolved.parents:
        return {"run_dir": str(run_dir), "action": "rejected_outside_runs_root"}
    if not resolved.exists():
        return {"run_dir": str(run_dir), "action": "already_clean"}

    ok, reason = is_run_verified_in_mongo(resolved, db=db)
    if not ok:
        return {"run_dir": str(run_dir), "action": "preserved", "reason": reason}

    if dry_run:
        return {"run_dir": str(run_dir), "action": "would_delete", "reason": reason}

    shutil.rmtree(resolved)
    return {"run_dir": str(run_dir), "action": "deleted", "reason": reason}


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean up temporary E2E run artifacts after MongoDB verification.")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-mongo-check", action="store_true")
    args = parser.parse_args()

    db = None
    client = None
    if not args.skip_mongo_check:
        from mongo_client import create_mongo_client, get_e2e_database
        client = create_mongo_client()
        db = get_e2e_database(client)

    try:
        res = cleanup_run_dir(args.run_dir, db=db, dry_run=args.dry_run)
        print(json.dumps(res, indent=2))
        return 0
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
