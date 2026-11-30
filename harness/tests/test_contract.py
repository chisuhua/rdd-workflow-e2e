import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, contract, prompt_set  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "harness" / "criteria" / "cases"
PROMPTS = ROOT / "harness" / "criteria" / "task-prompts"


class RenderTest(unittest.TestCase):
    def test_rendered_prompt_matches_file(self):
        for cid in cases.case_ids(CASES):
            case = cases.load(CASES / f"{cid}.json")
            rendered = contract.render_prompt(case)
            target = PROMPTS / f"{cid}.md"
            self.assertTrue(target.is_file(), f"{cid} 缺渲染产物")
            self.assertEqual(rendered, target.read_text(encoding="utf-8"), cid)

    def test_render_is_pure(self):
        case = cases.load(CASES / "cap-001.json")
        snapshot = dict(case)
        contract.render_prompt(case)
        self.assertEqual(case, snapshot)

    def test_statement_paths_must_be_declared(self):
        case = cases.load(CASES / "cap-001.json")
        case = dict(case)
        case["task_statement"] = case["task_statement"] + " 另外请写 `src/extra.txt`。"
        problems = contract.audit_task_statement(case)
        self.assertTrue(any("src/extra.txt" in p for p in problems), problems)

    def test_clean_statement_has_no_problems(self):
        for cid in cases.case_ids(CASES):
            self.assertEqual(contract.audit_task_statement(cases.load(CASES / f"{cid}.json")), [], cid)

    def test_conformant_actions_satisfy_every_case(self):
        for cid in cases.case_ids(CASES):
            case = cases.load(CASES / f"{cid}.json")
            with cases.scratch_workspace(cases.fixture_files(case)) as (ws, head):
                cases.apply_actions(ws, contract.conformant_actions(case))
                outcome = cases.evaluate(case, ws, baseline_head=head)
            self.assertTrue(outcome.passed, f"{cid}: {outcome.detail}")

    def test_task_prompts_do_not_leak_gold_or_rubric(self):
        for path in sorted(PROMPTS.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            for needle in ("gold", "rubric", "reference_solution", "harness/criteria/cases", "alternative_solution"):
                self.assertNotIn(needle, text, f"{path.name}: {needle}")

    def test_task_prompts_are_in_prompt_version_set(self):
        listed = {p.name for p in prompt_set.files(ROOT)}
        for cid in cases.case_ids(CASES):
            self.assertIn(f"{cid}.md", listed, cid)
        self.assertEqual(len(prompt_set.prompt_version(ROOT)), 64)

    def test_no_stale_db_isolation_claim_in_eval_sources(self):
        """⚠ ADR-0009 已推翻「DB 无法隔离 / 只能追加真实 DB」的旧结论 ⇒ 代码注释里
        **不得**再留着它（否则读者会看到互相否定的两套说法）。"""
        stale = ("DB 无法隔离", "只支持 `:memory:`", "只能追加到真实 DB")
        for path in (ROOT / "harness" / "eval" / "opencode_solver.py",
                     ROOT / "harness" / "eval" / "arm_runtime.py",
                     ROOT / "harness" / "eval" / "dual_path_run.py"):
            text = path.read_text(encoding="utf-8")
            for phrase in stale:
                self.assertNotIn(phrase, text, f"{path.name} 仍写「{phrase}」（ADR-0009 已推翻）")


class LayeringAndVersionPinTests(unittest.TestCase):
    """ADR-0008 决策 4：本 change **不跨层 import**、**不动**版本位。"""

    def test_criteria_does_not_import_eval(self):
        """判据面（`harness/criteria/**`）**不得** import 评测面
        （ADR-0004 决策 4：判据资产对 solver 不可读不可写 ⇒ 判据面保持独立）。"""
        import ast
        for path in (ROOT / "harness" / "criteria").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                mod = ""
                if isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                elif isinstance(node, ast.Import):
                    mod = ",".join(alias.name for alias in node.names)
                self.assertNotIn(
                    "harness.eval", mod,
                    f"{path.name} import 了评测面（{mod}）⇒ 判据面必须独立")

    def test_version_pins_unchanged(self):
        """四个版本位**不动**（本 change 不扩 schema、不改 manifest / 指标 / trace）。"""
        from harness import METRICS_VERSION
        from harness import trace
        from harness.eval import report
        self.assertEqual(METRICS_VERSION, "p0-metrics-v4")
        self.assertEqual(report.SCHEMA_VERSION, 2)
        self.assertEqual(trace.TRACE_VERSION, 2)
        manifest = (ROOT / "harness" / "manifest.py").read_text(encoding="utf-8")
        self.assertIn('"manifest_version": 2', manifest)
