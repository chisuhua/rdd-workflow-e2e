import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import audit, cli, expansion_gate  # noqa: E402


def _frame(dirpath: Path, pilot: str, findings: list[dict]) -> Path:
    report = audit.summarize(findings, audited_total=len(findings), sampling_method="全量")
    record = {"pilot": pilot, "findings": findings,
              "judge_defect_rate": report.judge_defect_rate,
              "audit_coverage": report.audit_coverage,
              "freeze_expansion": report.freeze_expansion}
    path = dirpath / f"{pilot}.json"
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path


def _findings(n: int, defects: int) -> list[dict]:
    return [{"case": f"c{i}", "check": "x", "defect": i < defects} for i in range(n)]


class ExpansionGateTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="expansion-"))

    def test_freeze_true_denies(self):
        """边界算术 2/10 = 20% > 10% ⇒ 冻结 ⇒ 拒（帧名进理由）。"""
        _frame(self.dir, "pilot-009", _findings(10, 2))
        decision = expansion_gate.expansion_allowed(
            ["harness/criteria/cases/cap-005.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("pilot-009", decision.reason)
        self.assertEqual(decision.frame, "pilot-009")

    def test_boundary_one_defect_not_over_threshold(self):
        """边界算术 1/10 = 10% **不越阈**（`>` 非 `>=`；阈值真源 audit.FREEZE_THRESHOLD）。"""
        _frame(self.dir, "pilot-009", _findings(10, 1))
        self.assertTrue(expansion_gate.expansion_allowed(["x.json"], self.dir).allowed)

    def test_no_frame_fail_closed(self):
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("fail-closed", decision.reason)

    def test_no_new_cases_not_applicable(self):
        self.assertTrue(expansion_gate.expansion_allowed([], self.dir).allowed)

    def test_latest_numeric_frame_wins(self):
        """数值序取最新帧：pilot-010（未冻结）覆盖 pilot-009（冻结）。"""
        _frame(self.dir, "pilot-009", _findings(10, 2))
        _frame(self.dir, "pilot-010", _findings(10, 0))
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.frame, "pilot-010")

    def test_real_repo_frame_decides_from_frame(self):
        """真实仓现状：判定必须**等于最新帧的 freeze_expansion**（关系式，不钉帧号——
        B 段新帧落地日此断言随帧自动成立，不会撞无关红）。"""
        latest = expansion_gate.latest_frame()
        self.assertIsNotNone(latest, "真实仓应有审计帧")
        pilot, record = latest
        decision = expansion_gate.expansion_allowed(["harness/criteria/cases/cap-005.json"])
        self.assertEqual(decision.allowed, not bool(record.get("freeze_expansion")))
        self.assertEqual(decision.frame, pilot)


class FrameSelfConsistencyTest(unittest.TestCase):
    """帧**自洽性**：冻结布尔必须能由 `findings` 重算出来（否则是手写的 ⇒ fail-open）。"""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="expansion-self-"))

    def _raw(self, pilot: str, record: dict) -> Path:
        path = self.dir / f"{pilot}.json"
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return path

    def test_hand_written_rate_is_refused(self):
        """帧自报 `judge_defect_rate=0.2` 但 findings 里 0 缺陷 ⇒ 拒绝（不自洽）。"""
        self._raw("pilot-009", {"findings": _findings(10, 0),
                                "judge_defect_rate": 0.2, "audit_coverage": 1.0,
                                "freeze_expansion": False})
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("不自洽", decision.reason)

    def test_inconsistent_freeze_boolean_is_refused(self):
        """`freeze_expansion=false` 但重算越阈 ⇒ 拒绝。"""
        self._raw("pilot-009", {"findings": _findings(10, 2),
                                "judge_defect_rate": 0.2, "audit_coverage": 1.0,
                                "freeze_expansion": False})
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("不自洽", decision.reason)

    def test_empty_findings_frame_cannot_unfreeze(self):
        """**空 findings 帧不得作为解冻证据**（无审计 ⇒ 不得放行扩量）。"""
        self._raw("pilot-009", {"findings": [], "judge_defect_rate": 0.0,
                                "audit_coverage": 1.0, "freeze_expansion": False})
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("无审计证据", decision.reason)

    def test_partial_audit_frame_cannot_unfreeze(self):
        """**部分审计帧不得解冻**（ADR-0003 决策 4：进入 A/B 前须 **100% 审计**）。

        ⚠ 只审了「没缺陷的那一半」（coverage 0.5）的帧**不得**授权扩量。
        """
        self._raw("pilot-009", {"findings": _findings(5, 0),
                                "judge_defect_rate": 0.0, "audit_coverage": 0.5,
                                "freeze_expansion": False})
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("非 100% 审计", decision.reason)

    def test_missing_audit_coverage_cannot_unfreeze(self):
        """缺 `audit_coverage` ⇒ 覆盖率**不可判定** ⇒ fail-closed（不得放行）。"""
        self._raw("pilot-009", {"findings": _findings(10, 0),
                                "judge_defect_rate": 0.0, "freeze_expansion": False})
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("覆盖率不可判定", decision.reason)

    def test_nan_coverage_cannot_unfreeze(self):
        """`NaN` 覆盖率**不得**放行（`abs(nan - 1.0) > 1e-9` 为 False ⇒ 须显式判有限）。"""
        (self.dir / "pilot-009.json").write_text(
            '{"pilot": "pilot-009", "findings": [{"oracle_id": "cap-001", "defect": null}],'
            ' "judge_defect_rate": 0.0, "audit_coverage": NaN, "freeze_expansion": false}',
            encoding="utf-8")
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("非有限值", decision.reason)

    def test_nan_defect_rate_cannot_unfreeze(self):
        """`NaN` 缺陷率**不得**放行（同款：有限性须显式判）。"""
        (self.dir / "pilot-009.json").write_text(
            '{"pilot": "pilot-009", "findings": [{"oracle_id": "cap-001", "defect": null}],'
            ' "judge_defect_rate": NaN, "audit_coverage": 1.0, "freeze_expansion": false}',
            encoding="utf-8")
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("非有限值", decision.reason)

    def test_consistent_frame_allows_expansion(self):
        """自洽帧 ⇒ 放行（不回归 change A 的放行路径）。"""
        _frame(self.dir, "pilot-009", _findings(10, 0))
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertTrue(decision.allowed, decision.reason)

    def test_boundary_arithmetic_frame_ten(self):
        """边界算术（frame=10）：1 条缺陷 = 10% **不越阈**、2 条 = 20% **越阈**。
        ⚠ 阈值真源 = `audit.FREEZE_THRESHOLD`（不复制数字）。"""
        self.assertEqual(audit.FREEZE_THRESHOLD, 0.10)
        _frame(self.dir, "pilot-009", _findings(10, 1))
        self.assertTrue(expansion_gate.expansion_allowed(["x.json"], self.dir).allowed)
        _frame(self.dir, "pilot-010", _findings(10, 2))
        decision = expansion_gate.expansion_allowed(["x.json"], self.dir)
        self.assertFalse(decision.allowed)
        self.assertIn("pilot-010", decision.reason)


class CliWiringTest(unittest.TestCase):
    def test_cli_subcommand_parses_and_dispatches(self):
        parser = cli.build_parser()
        args = parser.parse_args(["expand-gate", "--paths", "a.json,b.json",
                                  "--audits-dir", str(self.tmp)])
        self.assertEqual(args.func, cli._cmd_expand_gate)
        self.assertEqual(args.paths, "a.json,b.json")

    def test_cli_main_denies_without_frame(self):
        import tempfile as tf
        empty = Path(tf.mkdtemp(prefix="cli-exp-"))
        rc = cli.main(["expand-gate", "--paths", "x.json", "--audits-dir", str(empty)])
        self.assertEqual(rc, 1)

    def setUp(self):
        import tempfile as tf
        self.tmp = Path(tf.mkdtemp(prefix="cli-exp-"))


if __name__ == "__main__":
    unittest.main()
