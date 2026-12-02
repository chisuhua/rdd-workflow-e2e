import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import masking, preflight  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def _green_env():
    return masking.Environment(
        skill_names=(), rdd_call_success_count=0,
        unknown_skill_probe_result="unknown-skill", rddf_on_path=False,
        # ⚠ 禁用臂：观测到「无可调用叠加层 skill」⇒ 显式填空集（不是 None）。
        skill_overlay_names=(),
    )


def _green_expected(tmp: Path):
    target = tmp / "arms"
    target.mkdir(exist_ok=True)
    (target / "x.jsonl").write_text("{}\n", encoding="utf-8")
    return masking.Expected(unreadable=(str(target),), not_writable=(str(target),)), {
        str(target): {"exists": True, "readable": False, "writable": False}
    }


class PreflightTest(unittest.TestCase):
    def test_state_dir_in_workspace_is_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            (ws / ".rddf" / "state").mkdir(parents=True)
            ok, problems = preflight.run(ws, Path(tmp) / "home", arm="W1",
                                         env=_green_env(), expected=masking.Expected())
        self.assertFalse(ok)
        self.assertTrue(any(".rddf/state" in p for p in problems), problems)

    def test_state_dir_in_solver_home_is_red(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            (home / ".rddf" / "state").mkdir(parents=True)
            ok, problems = preflight.run(Path(tmp) / "ws", home, arm="W1",
                                         env=_green_env(), expected=masking.Expected())
        self.assertFalse(ok)
        self.assertTrue(any("solver HOME" in p for p in problems), problems)

    def test_repo_root_is_not_red(self):
        """⚠ 断言根是 trial 工作区 + solver HOME，不是本仓根（本仓 .rddf/state 存在）。"""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            expected, _ = _green_expected(base)
            env = masking.Environment(
                skill_names=(), rdd_call_success_count=0,
                unknown_skill_probe_result="unknown-skill", rddf_on_path=False,
                path_states={str(base / "arms"): {"exists": True, "readable": False, "writable": False}},
                # ⚠ 禁用臂：观测到「无可调用叠加层 skill」⇒ 显式填空集（不是 None）。
                skill_overlay_names=(),
            )
            ok, problems = preflight.run(base / "ws", base / "home", arm="W1",
                                         env=env, expected=expected)
        self.assertTrue(ok, problems)

    def test_empty_expected_is_red(self):
        """派生集为空 ⇒ masking.probe 判红（preflight 不得放过）。"""
        with tempfile.TemporaryDirectory() as tmp:
            ok, problems = preflight.run(Path(tmp) / "ws", Path(tmp) / "home", arm="W1",
                                         env=_green_env(), expected=masking.Expected())
        self.assertFalse(ok)
        self.assertTrue(any("空" in p for p in problems), problems)

    def test_vacuous_is_not_passed(self):
        """⚠ vacuous 不计 pass，但也不得静默放过。"""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ok, problems = preflight.run(
                base / "ws", base / "home", arm="W1", env=_green_env(),
                expected=masking.Expected(unreadable=(str(base / "nope"),)),
            )
        self.assertFalse(ok)
        self.assertTrue(any("vacuous" in p for p in problems), problems)

    def test_violation_text_matches_masking_verbatim(self):
        """violation 文案与 masking.probe 完全一致（同一个断言源）。"""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "arms"
            target.mkdir()
            expected = masking.Expected(unreadable=(str(target),))
            states = {str(target): {"exists": True, "readable": True, "writable": True}}
            env = masking.Environment(
                skill_names=(), rdd_call_success_count=0,
                unknown_skill_probe_result="unknown-skill", rddf_on_path=False,
                path_states=states,
            )
            ok, problems = preflight.run(base / "ws", base / "home", arm="W1",
                                         env=env, expected=expected)
            direct = masking.probe(env, arm="W1", expected=expected).violations
        self.assertFalse(ok)
        for text in direct:
            self.assertIn(text, problems)


if __name__ == "__main__":
    unittest.main()
