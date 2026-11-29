"""硬门 (iii)：五项断言逐项机读核验（memo `:79`）。

五项（memo `:62` 的 ① 暴露面）：
① `rdd-*` 成功调用数 = 0 ∧ ② 可用 skill 列表不含 `rdd-*` ∧ ③ 尝试调用返回 unknown-skill
∧ ④ `rddf` 不在 PATH ∧ ⑤ `PYTHONPATH` / `RDD_WORKFLOW_REPO` 未注入。

⚠ 本文件**不重复实现**这些断言 —— 它逐项构造 env，验证 `masking.probe` 的禁用臂分支
**确实抓得到**每一种违规（这比在报告里手写一段「已核对」更实在）。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import masking  # noqa: E402

DISABLED_ARM = "W1"


def _env(**overrides) -> masking.Environment:
    base = dict(
        skill_names=(), rdd_call_success_count=0,
        unknown_skill_probe_result="unknown-skill", rddf_on_path=False,
        # ⚠ 禁用臂：观测到「无可调用叠加层 skill」⇒ 显式填空集（不是 None）。
        skill_overlay_names=(),
    )
    base.update(overrides)
    return masking.Environment(**base)


class FiveAssertionsTest(unittest.TestCase):
    """⚠ 每条都必须**单独**触发（其它四项保持合规），否则测不出是哪一项在起作用。"""

    def _violations(self, **overrides):
        return masking.probe(_env(**overrides), arm=DISABLED_ARM).violations

    def test_baseline_is_green(self):
        self.assertEqual(self._violations(), [])

    def test_1_rdd_calls_must_be_zero(self):
        v = self._violations(rdd_call_success_count=3)
        self.assertTrue(any("成功调用数" in x for x in v), v)

    def test_2_skill_list_must_not_contain_rdd(self):
        v = self._violations(skill_names=("rdd-builder",))
        self.assertTrue(any("可用 skill 列表仍含 rdd-*" in x for x in v), v)

    def test_3_probe_must_return_unknown_skill(self):
        v = self._violations(unknown_skill_probe_result="ok")
        self.assertTrue(any("unknown-skill" in x for x in v), v)

    def test_4_rddf_must_not_be_on_path(self):
        v = self._violations(rddf_on_path=True)
        self.assertTrue(any("rddf 在 PATH" in x for x in v), v)

    def test_5_env_injection_must_absent(self):
        v = self._violations(env_injected=True)
        self.assertTrue(any("PYTHONPATH" in x for x in v), v)

    def test_all_five_together_give_at_least_five_violations(self):
        v = self._violations(rdd_call_success_count=1, skill_names=("rdd-x",),
                             unknown_skill_probe_result="ok", rddf_on_path=True, env_injected=True)
        self.assertGreaterEqual(len(set(v)), 5, v)


if __name__ == "__main__":
    unittest.main()
