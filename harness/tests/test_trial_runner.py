import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import masking, trial_runner  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
STUB = REPO_ROOT / "harness" / "tests" / "fixtures" / "stub_solver.py"
REAL_STATE_ROOT = Path.home() / ".local" / "share" / "rddf-harness"


def _runs_snapshot() -> dict:
    runs = REAL_STATE_ROOT / "runs"
    if not runs.is_dir():
        return {}
    return {p.name: p.stat().st_mtime for p in runs.iterdir()}


def _green_expected(root: Path):
    arms = root / "arms"
    return masking.Expected(unreadable=(str(arms),), not_writable=(str(arms),)), {
        str(arms): {"exists": True, "readable": False, "writable": False},
        str(arms / "index.jsonl"): {"exists": True, "readable": False, "writable": False},
    }


class TrialRunnerTest(unittest.TestCase):
    def test_solver_flag_has_no_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [sys.executable, "-m", "harness.eval.cli", "trial-run", "--arm", "W1",
                 "--state-root", tmp],
                cwd=str(REPO_ROOT), capture_output=True, text=True,
            )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--solver", proc.stderr)

    def test_stub_must_be_py(self):
        with tempfile.TemporaryDirectory() as tmp:
            sh = Path(tmp) / "s.sh"
            sh.write_text("#!/bin/sh\n")
            with self.assertRaises(SystemExit) as ctx:
                trial_runner.run_trial(arm="W1", solver=str(sh), state_root=Path(tmp))
        self.assertEqual(ctx.exception.code, 2)

    def test_stub_solver_is_python_under_harness(self):
        self.assertTrue(STUB.is_file())
        self.assertEqual(STUB.suffix, ".py")

    def test_trial_writes_arms_index_and_probe_is_effective(self):
        """⚠ 本机无 arms/ ⇒ trial 必须先写一条，否则 (i) 的证据是空转。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected, states = _green_expected(root)
            result = trial_runner.run_trial(
                arm="W1", solver=str(STUB), state_root=root,
                path_states=states, expected=expected,
            )
            index = (root / "arms" / "index.jsonl").read_text(encoding="utf-8").strip()
        self.assertTrue(result.ok, result.problems)
        self.assertGreaterEqual(result.probe_effective, 1)
        self.assertEqual(result.probe_vacuous, [])
        self.assertEqual(json.loads(index)["arm"], "W1")

    def test_real_state_root_untouched(self):
        before = _runs_snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected, states = _green_expected(root)
            trial_runner.run_trial(arm="W1", solver=str(STUB), state_root=root,
                                   path_states=states, expected=expected)
        self.assertEqual(_runs_snapshot(), before)

    def test_trial_manifest_zero_budget_no_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected, states = _green_expected(root)
            result = trial_runner.run_trial(arm="W1", solver=str(STUB), state_root=root,
                                            path_states=states, expected=expected)
        self.assertEqual(result.manifest["budget_usd"], 0.0)
        self.assertEqual(result.manifest["cost_usd_actual"], 0.0)
        self.assertNotIn("model", result.manifest)

    def test_no_uid_switch_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected, states = _green_expected(root)
            result = trial_runner.run_trial(arm="W1", solver=str(STUB), state_root=root,
                                            path_states=states, expected=expected)
        self.assertFalse(result.uid_switched)

    def test_preflight_failure_aborts_trial(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "workspace" / ".rddf" / "state").mkdir(parents=True)
            expected, states = _green_expected(root)
            result = trial_runner.run_trial(arm="W1", solver=str(STUB), state_root=root,
                                            path_states=states, expected=expected)
        self.assertFalse(result.ok)
        self.assertTrue(any(".rddf/state" in p for p in result.problems), result.problems)


if __name__ == "__main__":
    unittest.main()
