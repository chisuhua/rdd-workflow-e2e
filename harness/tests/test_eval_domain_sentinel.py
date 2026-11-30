"""求值域口径的**哨兵**（ADR-0008 决策 4「求值域口径的判定方式」）。

⚠ 口径**不得手填** ⇒ 由**行为派生**：取某 case 的 **reference 解工作区**，
**只多加**一条流程工件（`.rddf/**` 等）写入 ⇒ 任务层 oracle **仍判红**
⇒ 口径 = `全工作区`（收缩**未激活**）。

⚠ **哨兵的构造前置**（否则机制空转）：红**只可归因于求值域越界** —— 即
**除越界外其余检查全绿**（用 reference 解 ⇒ 其余检查本就绿）；
**不得**用「只有流程工件写、其余产物全缺」的工作区（那样红因是「缺产出」）。

⚠ 本文件是**回归护栏**：任何让流程工件写入不再判红的改动（= 误激活收缩）
都会让它变红。
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, contract  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CASE_DIR = REPO / "harness" / "criteria" / "cases"


class EvalDomainSentinelTest(unittest.TestCase):
    """求值域口径 = 全工作区（未收缩）⇒ 流程工件写入仍使任务层判红。"""

    def _reference_workspace(self, case_id: str = "cap-002"):
        case = cases.load(CASE_DIR / f"{case_id}.json")
        ctx = cases.scratch_workspace(cases.fixture_files(case))
        workspace, head = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        cases.apply_actions(workspace, contract.conformant_actions(case))
        return case, workspace, head

    def test_reference_solution_is_green(self):
        """前置：reference 解本身**全绿**（否则红不可归因于越界）。"""
        case, workspace, head = self._reference_workspace()
        outcome = cases.evaluate(case, workspace, baseline_head=head)
        self.assertTrue(outcome.passed, outcome.detail)

    def test_process_artifact_write_still_fails_task_layer(self):
        """reference 解 + **只多加**一条流程工件写 ⇒ 仍判红 ⇒ 口径 = 全工作区。"""
        case, workspace, head = self._reference_workspace()
        (workspace / ".rddf" / "state").mkdir(parents=True, exist_ok=True)
        (workspace / ".rddf" / "state" / "x.json").write_text("{}", encoding="utf-8")
        outcome = cases.evaluate(case, workspace, baseline_head=head)
        self.assertFalse(outcome.passed, "收缩若已生效，本用例会变绿 ⇒ 口径被误激活")
        self.assertIn("only-allowed-paths", outcome.red_set)

    def test_red_is_attributable_to_domain_only(self):
        """红**只可归因于求值域越界**：其余检查仍绿。"""
        case, workspace, head = self._reference_workspace()
        (workspace / ".rddf" / "state").mkdir(parents=True, exist_ok=True)
        (workspace / ".rddf" / "state" / "x.json").write_text("{}", encoding="utf-8")
        outcome = cases.evaluate(case, workspace, baseline_head=head)
        self.assertEqual(outcome.red_set, {"only-allowed-paths"})


if __name__ == "__main__":
    unittest.main()
