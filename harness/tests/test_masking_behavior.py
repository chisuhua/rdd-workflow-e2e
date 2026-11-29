import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import masking  # noqa: E402


def _disabled_ok() -> masking.Environment:
    return masking.Environment(
        skill_names=("cmake", "tavily-search"),
        # ⚠ 禁用臂：观测到「无可调用叠加层 skill」⇒ 显式填空集（不是 None）。
        skill_overlay_names=(),
        rdd_call_success_count=0,
        unknown_skill_probe_result="unknown-skill",
        rddf_on_path=False,
    )


def _enabled_ok() -> masking.Environment:
    return masking.Environment(
        skill_names=("cmake", "deps", "rdd-arch", "_lib"),
        # ⚠ 启用臂：观测到的叠加层条目（`_lib` 不是可调用 skill ⇒ 不计）。
        skill_overlay_names=("deps", "rdd-arch"),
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


class OverlayNameAssertionTest(unittest.TestCase):
    """三态断言（AC-1 / AC-2 / AC-3 / AC-5 / AC-6）。"""

    def _env(self, **overrides):
        base = dict(
            skill_names=("cmake",),
            rdd_call_success_count=0,
            unknown_skill_probe_result="unknown-skill",
            rddf_on_path=False,
        )
        base.update(overrides)
        return masking.Environment(**base)

    def _enabled_env(self, **overrides):
        """启用臂 env：`skill_names` 必须含 `rdd-` 前缀条目 —— 既有 `_rdd_skills`
        断言（启用臂「查不到任何 rdd-* skill ⇒ 红」）仍独立生效。"""
        base = dict(skill_names=("cmake", "rdd-builder"))
        base.update(overrides)
        return self._env(**base)

    def test_disabled_arm_with_overlay_is_violation(self):
        env = self._env(skill_overlay_names=("add-improve", "deps"))
        report = masking.probe(env, arm="W1", behavior_assertions=False)
        self.assertFalse(report.ok)
        self.assertTrue(any("add-improve" in v for v in report.violations))

    def test_disabled_arm_clean_passes(self):
        env = self._env(skill_overlay_names=())
        self.assertTrue(masking.probe(env, arm="W1", behavior_assertions=False).ok)

    def test_enabled_arm_with_overlay_passes(self):
        env = self._enabled_env(rddf_on_path=True, skill_links_present=True,
                                overlay_lib_present=True, env_injected=True,
                                skill_overlay_names=("add-improve",))
        self.assertTrue(masking.probe(env, arm="W2", behavior_assertions=False).ok)

    def test_enabled_arm_empty_overlay_is_violation(self):
        env = self._enabled_env(rddf_on_path=True, skill_links_present=True,
                                overlay_lib_present=True, env_injected=True,
                                skill_overlay_names=())
        self.assertFalse(masking.probe(env, arm="W2", behavior_assertions=False).ok)

    def test_disabled_arm_missing_observation_is_fail_closed(self):
        """漏填 ⇒ 违规（禁用臂漏填只可能是缺陷）（AC-5）。"""
        env = self._env()
        report = masking.probe(env, arm="W1", behavior_assertions=False)
        self.assertFalse(report.ok)
        self.assertTrue(any("未观测" in v for v in report.violations))

    def test_enabled_arm_missing_observation_is_vacuous(self):
        """漏填 ⇒ vacuous（空转，不计 pass），不是违规（AC-6）。"""
        env = self._enabled_env(rddf_on_path=True, skill_links_present=True,
                                overlay_lib_present=True, env_injected=True)
        report = masking.probe(env, arm="W2", behavior_assertions=False)
        self.assertTrue(report.ok, report.violations)
        self.assertTrue(any("未观测" in v for v in report.vacuous))


class SingleSourceTest(unittest.TestCase):
    """AC-11（AST 判据，非 grep）：`masking.py` 是纯数据层，不得有文件系统调用。

    ⚠ 用 AST 遍历而非字符串 grep —— 写成 `Path(...).resolve()` / `os.readlink` /
    `entry.stat()` 都能绕过 grep，却仍然是文件系统访问。
    """

    def test_masking_has_no_filesystem_calls(self):
        src = Path(__file__).resolve().parents[2] / "harness" / "eval" / "masking.py"
        tree = ast.parse(src.read_text(encoding="utf-8"))
        bad = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in {"open", "Path"}:
                bad.append(f"{fn.id}() @line {node.lineno}")
            elif (isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name)
                  and fn.value.id == "os"):
                bad.append(f"os.{fn.attr} @line {node.lineno}")
        self.assertEqual(bad, [], f"masking.py 不得有文件系统调用: {bad}")

    def test_overlay_parsing_lives_only_in_arm_runtime(self):
        """软链解析的唯一真源 = `arm_runtime`（`is_overlay_in`）。"""
        src = Path(__file__).resolve().parents[2] / "harness" / "eval" / "masking.py"
        text = src.read_text(encoding="utf-8")
        self.assertNotIn("realpath", text)
        self.assertNotIn("is_symlink", text)


if __name__ == "__main__":
    unittest.main()
