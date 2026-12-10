"""Configuration resolver, validator, secret masker, and approval gate."""
from __future__ import annotations

import argparse
import copy
import os
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ENV_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
SECRET_KEYS = {"password", "token", "secret", "api_key", "private_key", "auth_token"}
VALID_DEPLOYMENT_MODES = {"local", "remote", "cloud"}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


def resolve_env_vars(obj: Any, env: dict[str, str] | None = None) -> tuple[Any, list[str]]:
    env_map = env if env is not None else os.environ
    missing: list[str] = []

    def _walk(val: Any) -> Any:
        if isinstance(val, dict):
            return {k: _walk(v) for k, v in val.items()}
        if isinstance(val, list):
            return [_walk(i) for i in val]
        if isinstance(val, str):
            def _sub(match: re.Match[str]) -> str:
                var = match.group(1)
                if var not in env_map:
                    missing.append(var)
                    return match.group(0)
                return env_map[var]
            return ENV_VAR_RE.sub(_sub, val)
        return val

    return _walk(obj), sorted(set(missing))


def mask_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        masked = {}
        for k, v in obj.items():
            if k.lower() in SECRET_KEYS and v not in (None, ""):
                masked[k] = "******"
            else:
                masked[k] = mask_secrets(v)
        return masked
    if isinstance(obj, list):
        return [mask_secrets(i) for i in obj]
    return obj


def validate_config(cfg: dict[str, Any], paths_registry: dict[str, Any], repo_root: Path) -> list[str]:
    errors: list[str] = []
    for req in ("identity", "media", "publisher", "path", "infrastructure", "player", "viewers", "scenario"):
        if req not in cfg:
            errors.append(f"Missing required top-level section: {req}")
    if errors:
        return errors

    infra_mode = cfg.get("infrastructure", {}).get("deployment_mode")
    player_mode = cfg.get("player", {}).get("deployment_mode")
    if infra_mode not in VALID_DEPLOYMENT_MODES:
        errors.append(f"Invalid infrastructure.deployment_mode: {infra_mode}")
    if player_mode not in VALID_DEPLOYMENT_MODES:
        errors.append(f"Invalid player.deployment_mode: {player_mode}")

    source = cfg.get("media", {}).get("source", {})
    src_path = source.get("path")
    if not src_path or not (repo_root / src_path).exists():
        errors.append(f"Media source fixture not found: {src_path}")

    path_id = cfg.get("path", {}).get("id")
    path_def = paths_registry.get("paths", {}).get(path_id)
    if not path_def:
        errors.append(f"Unknown path.id: {path_id}")
        return errors

    ingest = cfg.get("publisher", {}).get("ingest_protocol")
    if ingest not in path_def.get("ingest", []):
        errors.append(f"Ingest protocol '{ingest}' not supported by path '{path_id}'")

    viewers = cfg.get("viewers", [])
    if not isinstance(viewers, list) or not viewers:
        errors.append("viewers must be a non-empty list")
    else:
        for v in viewers:
            if v.get("protocol") not in path_def.get("playback", []):
                errors.append(f"Playback protocol '{v.get('protocol')}' not supported by path '{path_id}'")

    return errors


def resolve_and_validate(
    experiment_path: Path,
    e2e_root: Path,
    repo_root: Path,
    env: dict[str, str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = yaml.safe_load(experiment_path.read_text(encoding="utf-8"))
    profile_name = raw.get("profile", "default")
    profile_path = e2e_root / "configs" / "profiles" / f"{profile_name}.yaml"
    profile_data = yaml.safe_load(profile_path.read_text(encoding="utf-8")) if profile_path.exists() else {}
    merged = deep_merge(profile_data, raw)

    resolved, missing_vars = resolve_env_vars(merged, env=env)
    if missing_vars:
        raise ValueError(f"Missing required environment variables: {', '.join(missing_vars)}")

    paths_registry = yaml.safe_load((e2e_root / "configs" / "paths.yaml").read_text(encoding="utf-8"))
    errors = validate_config(resolved, paths_registry, repo_root)
    if errors:
        raise ValueError("Configuration validation failed:\n- " + "\n- ".join(errors))

    return resolved, mask_secrets(resolved)


def main() -> int:
    parser = argparse.ArgumentParser(description="Resolve, validate, and approve E2E experiment config.")
    parser.add_argument("experiment", type=Path, help="Path to experiment YAML")
    parser.add_argument("--out", type=Path, help="Output path for masked config.resolved.yaml")
    parser.add_argument("--non-interactive-approve", action="store_true", help="Explicit approval flag for automated runs")
    args = parser.parse_args()

    e2e_root = Path(__file__).resolve().parent.parent
    repo_root = e2e_root.parent.parent

    try:
        _, masked = resolve_and_validate(args.experiment, e2e_root, repo_root)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    rendered = yaml.safe_dump(masked, sort_keys=False)
    print("=== RESOLVED CONFIGURATION (SECRETS MASKED) ===")
    print(rendered)

    if not args.non_interactive_approve:
        ans = input("Approve and execute this configuration? [y/N]: ").strip().lower()
        if ans not in {"y", "yes"}:
            print("Execution aborted: configuration not approved.", file=sys.stderr)
            return 2

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
