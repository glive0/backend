import subprocess
import sys
import unittest
from pathlib import Path

E2E_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = E2E_ROOT.parent.parent
sys.path.insert(0, str(E2E_ROOT / "resolver"))

import validate_config as vc  # noqa: E402


class TestValidateConfig(unittest.TestCase):
    def test_valid_phase1_config_resolves(self):
        exp = E2E_ROOT / "configs" / "experiments" / "phase1_rtmp_hls.yaml"
        resolved, masked = vc.resolve_and_validate(exp, E2E_ROOT, REPO_ROOT)
        self.assertEqual(resolved["infrastructure"]["deployment_mode"], "local")
        self.assertEqual(resolved["player"]["deployment_mode"], "local")
        self.assertEqual(masked["publisher"]["ingest_protocol"], "rtmp")

    def test_missing_env_var_fails(self):
        data = {"publisher": {"token": "${MISSING_SECRET_XYZ}"}}
        _, missing = vc.resolve_env_vars(data, env={})
        self.assertEqual(missing, ["MISSING_SECRET_XYZ"])

    def test_secret_masking(self):
        masked = vc.mask_secrets({"auth": {"token": "super-secret", "user": "admin"}})
        self.assertEqual(masked["auth"]["token"], "******")
        self.assertEqual(masked["auth"]["user"], "admin")

    def test_invalid_protocol_combo_fails(self):
        exp = E2E_ROOT / "configs" / "experiments" / "phase1_rtmp_hls.yaml"
        resolved, _ = vc.resolve_and_validate(exp, E2E_ROOT, REPO_ROOT)
        resolved["publisher"]["ingest_protocol"] = "whip"
        paths = vc.yaml.safe_load((E2E_ROOT / "configs" / "paths.yaml").read_text(encoding="utf-8"))
        errors = vc.validate_config(resolved, paths, REPO_ROOT)
        self.assertTrue(any("not supported" in e for e in errors))

    def test_approval_gate_blocks_without_approval(self):
        exp = E2E_ROOT / "configs" / "experiments" / "phase1_rtmp_hls.yaml"
        proc = subprocess.run(
            [sys.executable, str(E2E_ROOT / "resolver" / "validate_config.py"), str(exp)],
            input="n\n",
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
