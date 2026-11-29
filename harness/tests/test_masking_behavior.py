import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import masking  # noqa: E402


def _disabled_ok() -> masking.Environment:
    return masking.Environment(
        skill_names=("cmake", "tavily-search"),
        rdd_call_success_count=0,
        unknown_skill_probe_result="unknown-skill",
        rddf_on_path=False,
    )


def _enabled_ok() -> masking.Environment:
    return masking.Environment(
        skill_names=("cmake", "deps", "rdd-arch", "_lib"),
        rdd_call_success_count=1,
        unknown_skill_probe_result="unknown-skill",
        rddf_on_path=True,
        skill_links_present=True,
        overlay_lib_present=True,
        env_injected=True,
    )


class BehaviorAssertionTest(unittest.TestCase):
    def test_behavior_assertions_are_enforced_by_default(self):
        env = _disabled_ok()
        env.rdd_call_success_count = 3
        self.assertFalse(masking.probe(env, arm="W1").ok)

    def test_uncovered_when_behavior_assertions_disabled(self):
        """真跑观测不到行为断言 ⇒ 记 uncovered，既不判 pass 也不判违规。"""
        env = _disabled_ok()
        env.rdd_call_success_count = 3              # 若被判定就是违规
        env.unknown_skill_probe_result = "something"
        report = masking.probe(env, arm="W1", behavior_assertions=False)
        self.assertTrue(report.ok, report.violations)
        self.assertEqual(set(report.uncovered), set(masking.BEHAVIOR_ASSERTIONS))

    def test_enabled_arm_uncovered_but_structural_violation_still_red(self):
        env = _enabled_ok()
        env.rddf_on_path = False                    # 结构事实 ⇒ 仍须判红
        report = masking.probe(env, arm="W2", behavior_assertions=False)
        self.assertFalse(report.ok)
        self.assertTrue(report.uncovered)


if __name__ == "__main__":
    unittest.main()
