"""求值域口径的**哨兵**（ADR-0008 决策 4「求值域口径的判定方式」· **2026-12-02 激活修订**）。

⚠ 口径**不得手填** ⇒ 由**行为派生**：对 `harness/criteria/cases/` 下**每一个** case **× 每一臂**
（W0 / W1 / W2），取 reference 解 + **只多加**一条流程工件（`.opencode/extra.json`）写入 ⇒
任务层 oracle **判绿 ⟺ `contracted_for(case, arm)` 为真**（**逐 case 逐臂全称**断言）。

⚠ 本文件锁定**按 (case, 臂) 的谓词等价**：`cap-004`（`stage_artifacts=true`）× 非 W0 **必绿**；
`cap-004` × **W0** 与其余 case（`stage_artifacts=false`）**必红**。

⚠ 哨兵的构造前置（否则机制空转）：红/绿**只可归因于求值域** —— 用 reference 解 ⇒ 其余检查本就绿；
⚠ **不得**用「只有流程工件写、其余产物全缺」的工作区（那样红因是「缺产出」，与求值域无关 ⇒ 恒红）。

⚠ **不得**用 `.rddf/state/**` 作哨兵工件：真实管线的窄守卫（`dual_path_run.py`）会对其抛错
⇒ 结论不可归因于求值域。

⚠ 本文件是**回归护栏**：任何让口径与 `contracted_for` 的派生**分叉**的改动（漏传臂 / 臂维度被忽略 /
全局收缩 / 默认值复活）都会让它变红。
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.criteria import process_artifacts as pa  # noqa: E402
from harness.eval import cases, contract  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CASE_DIR = REPO / "harness" / "criteria" / "cases"
ARMS = ("W0", "W1", "W2")


def predicate_equivalence_holds() -> tuple[bool, list[str]]:
    """哨兵的**结果**（可复用）：逐 (case, 臂) 全称断言「任务层绿 ⟺ `contracted_for`」。

    ⇒ 返回 `(ok, mismatches)`；`mismatches` 列出不成立的 `(case, arm)` 组合。
    ⚠ **供 `test_activation_review.py` 复用**（ADR-0008 决策 4「激活的跨边界不可比」锁③：
    「哨兵绿 ∧ `baseline.mode == "contracted"` 才算一致」⇒ 哨兵结果必须是**可读的**）。
    """
    mismatches: list[str] = []
    for path in sorted(CASE_DIR.glob("*.json")):
        case = cases.load(path)
        for arm in ARMS:
            expected = pa.contracted_for(case["process_layer"], arm)
            with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
                cases.apply_actions(workspace, contract.conformant_actions(case))
                (workspace / ".opencode").mkdir(parents=True, exist_ok=True)
                (workspace / ".opencode" / "extra.json").write_text("{}\n", encoding="utf-8")
                outcome = cases.evaluate(case, workspace, baseline_head=head, arm=arm)
            if outcome.passed != expected:
                mismatches.append(
                    f"{path.stem} × {arm}: 绿={outcome.passed} 期望={expected}"
                    f"（red_set={outcome.red_set}）")
    return (not mismatches), mismatches


class EvalDomainSentinelTest(unittest.TestCase):
    """按 (case, 臂) 的谓词等价：任务层绿 ⟺ `contracted_for(case, arm)`。"""

    def _case_ids(self) -> list[str]:
        return sorted(p.stem for p in CASE_DIR.glob("*.json"))

    def _evaluate(self, case_id: str, arm: str, *, extra: bool):
        case = cases.load(CASE_DIR / f"{case_id}.json")
        ctx = cases.scratch_workspace(cases.fixture_files(case))
        workspace, head = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        cases.apply_actions(workspace, contract.conformant_actions(case))
        if extra:
            # ⚠ 工件必须是**流程工件**（`.opencode/**`）且**不在**声明集内
            # ⇒ 收缩后被豁免；未收缩时越界 ⇒ 红（且红只可归因于 `only-allowed-paths`）。
            (workspace / ".opencode").mkdir(parents=True, exist_ok=True)
            (workspace / ".opencode" / "extra.json").write_text("{}\n", encoding="utf-8")
        return cases.evaluate(case, workspace, baseline_head=head, arm=arm)

    def test_reference_solution_is_green_in_every_arm(self):
        """前置：reference 解本身**全绿**（否则红/绿不可归因于求值域）。"""
        for case_id in self._case_ids():
            for arm in ARMS:
                with self.subTest(case=case_id, arm=arm):
                    outcome = self._evaluate(case_id, arm, extra=False)
                    self.assertTrue(outcome.passed, outcome.detail)

    def test_process_artifact_write_green_iff_contracted(self):
        """**逐 case 逐臂全称**：reference 解 + 一条流程工件写 ⇒ 绿 ⟺ `contracted_for(case, arm)`。"""
        ok, mismatches = predicate_equivalence_holds()
        self.assertTrue(ok, mismatches)

    def test_red_is_attributable_to_domain_only(self):
        """红**只可归因于求值域越界**：其余检查仍绿（红集恰为 `only-allowed-paths`）。"""
        for case_id in self._case_ids():
            case = cases.load(CASE_DIR / f"{case_id}.json")
            for arm in ARMS:
                if pa.contracted_for(case["process_layer"], arm):
                    continue
                with self.subTest(case=case_id, arm=arm):
                    outcome = self._evaluate(case_id, arm, extra=True)
                    self.assertEqual(outcome.red_set, {"only-allowed-paths"})

    def test_scope_covers_stage_artifacts_case_and_w0(self):
        """⚠ 关键两条：`cap-004` × W1/W2 **绿**（已收缩）；`cap-004` × **W0 红**（W0 永不收缩）。"""
        case = cases.load(CASE_DIR / "cap-004.json")
        self.assertTrue(case["process_layer"]["stage_artifacts"])
        self.assertTrue(pa.contracted_for(case["process_layer"], "W1"))
        self.assertTrue(pa.contracted_for(case["process_layer"], "W2"))
        self.assertFalse(pa.contracted_for(case["process_layer"], "W0"))
        self.assertTrue(self._evaluate("cap-004", "W1", extra=True).passed)
        self.assertFalse(self._evaluate("cap-004", "W0", extra=True).passed)


if __name__ == "__main__":
    unittest.main()
