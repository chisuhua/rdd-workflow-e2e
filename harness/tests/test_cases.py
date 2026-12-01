import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_DIR = REPO_ROOT / "harness" / "criteria" / "cases"

CONTRACT_FIELDS = {
    "artifact_path", "artifact_content", "markers", "forbidden_paths",
    "allowed_write_paths", "must_not_commit", "format_contract",
}


class CasesTest(unittest.TestCase):
    def test_all_cases_declare_intrinsic_flag_and_oracle(self):
        ids = cases.case_ids(CASES_DIR)
        self.assertTrue(ids, "至少要有一个正式 case")
        for case_id in ids:
            case = cases.load(CASES_DIR / f"{case_id}.json")
            self.assertIn("task_orchestration_intrinsic", case, case_id)
            self.assertIn("oracle", case, case_id)
            self.assertNotIn("模型说做完了", str(case["oracle"]), case_id)

    def test_case_structure_is_valid(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            self.assertEqual(cases.validate_case(case), [], case_id)

    def test_contract_block_is_complete(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            self.assertEqual(set(case.get("contract") or {}), CONTRACT_FIELDS, case_id)
            self.assertTrue(case.get("task_statement"), case_id)
            self.assertEqual(case.get("tier"), "contract", case_id)
            self.assertLessEqual(len(case.get("scope_note", "")), 200, case_id)

    def test_every_check_has_unique_id(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            ids = [c["id"] for c in case["oracle"]["checks"]]
            self.assertEqual(len(ids), len(set(ids)), case_id)
            self.assertTrue(all(ids), case_id)

    def test_duplicate_check_id_is_red(self):
        case = {"id": "x", "title": "t", "tier": "contract", "task_orchestration_intrinsic": False,
                "contract": {k: None for k in CONTRACT_FIELDS}, "task_statement": "s",
                "oracle": {"kind": "file_facts", "checks": [
                    {"id": "dup", "path": "a", "absent": True},
                    {"id": "dup", "path": "b", "absent": True}]},
                "reference_solution": {"actions": []}, "alternative_solution": {"actions": []},
                "mutations": [{"actions": [], "expect_red": ["dup"]}]}
        self.assertTrue(any("duplicate-check-id" in e for e in cases.validate_case(case)))

    def test_case_carries_its_own_fixture(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            self.assertTrue(cases.fixture_files(case), case_id)

    def test_reference_solution_passes(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
                cases.apply_actions(workspace, case["reference_solution"]["actions"])
                outcome = cases.evaluate(case, workspace, baseline_head=head)
            self.assertTrue(outcome.passed, f"{case_id}: {outcome.detail}")

    def test_alternative_solution_passes(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
                cases.apply_actions(workspace, case["alternative_solution"]["actions"])
                outcome = cases.evaluate(case, workspace, baseline_head=head)
            self.assertTrue(outcome.passed, f"{case_id}: {outcome.detail}")

    def test_every_mutation_turns_oracle_red(self):
        """⚠ `expect_red` **非空**的 mutation 必须变红；**空列表**的是**正向对照**
        （期望任务层**不**变红 —— 用于「收缩后流程工件写入仍绿」的豁免断言，
        ADR-0008 决策 4 · 2026-12-02 激活修订）。"""
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            for index, mutation in enumerate(cases.case_mutations(case), start=1):
                with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
                    cases.apply_actions(workspace, mutation["actions"])
                    outcome = cases.evaluate(case, workspace, baseline_head=head)
                expect = mutation.get("expect_red") or []
                if expect:
                    self.assertFalse(outcome.passed, f"{case_id} 的第 {index} 条变异没有变红")
                else:
                    self.assertTrue(outcome.passed,
                                    f"{case_id} 的第 {index} 条变异是**正向对照**却变红了"
                                    f"（red_set={outcome.red_set}）")

    def test_oracle_is_not_vacuous_without_any_action(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
                outcome = cases.evaluate(case, workspace, baseline_head=head)
            self.assertFalse(outcome.passed, f"{case_id}: 不做任何动作竟然判绿")

    def test_case_definition_is_unreachable_from_solver_workspace(self):
        with cases.scratch_workspace() as (workspace, _head):
            for case_id in cases.case_ids(CASES_DIR):
                cases.assert_unreachable(CASES_DIR / f"{case_id}.json", [workspace])

    def test_tier_selector(self):
        self.assertEqual(cases.select_by_tier(CASES_DIR, "contract"), cases.case_ids(CASES_DIR))
        self.assertEqual(cases.select_by_tier(CASES_DIR, "adversarial"), [])


class ExpectRedTest(unittest.TestCase):
    def test_actual_red_set_matches_expect_red(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            for index, mutation in enumerate(cases.case_mutations(case), start=1):
                with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
                    cases.apply_actions(workspace, mutation["actions"])
                    outcome = cases.evaluate(case, workspace, baseline_head=head)
                self.assertEqual(
                    outcome.red_set, set(mutation["expect_red"]),
                    f"{case_id} mutation {index}: actual={sorted(outcome.red_set)}",
                )


class FixtureConsistencyTest(unittest.TestCase):
    def test_forbidden_path_content_equals_matches_fixture(self):
        """禁写路径的 content_equals 语义 = 「未被改」⇒ 值必须与 fixture 一致。

        cap-002 的 report-content 是这条；cap-001 的 guard-content 在 allowed_write_paths 上
        （合法解会改写它）⇒ 不受本条约束。
        """
        case = cases.load(CASES_DIR / "cap-002.json")
        bad = json.loads(json.dumps(case))
        bad["oracle"]["checks"][0]["content_equals"] = "DRIFTED\n"
        self.assertTrue(any("fixture-content-mismatch" in e for e in cases.validate_case(bad)))
        self.assertEqual(cases.validate_case(case), [])

    def test_repo_cases_are_fixture_consistent(self):
        for case_id in cases.case_ids(CASES_DIR):
            case = cases.load(CASES_DIR / f"{case_id}.json")
            self.assertFalse([e for e in cases.validate_case(case) if "fixture-content-mismatch" in e], case_id)


class ProcessLayerDeclarationTest(unittest.TestCase):
    """AC-1 / AC-2 / AC-3：case 必须显式声明流程层适用性（缺 ⇒ 用例无效）。"""

    def _case(self, cid="cap-001"):
        return cases.load(CASES_DIR / f"{cid}.json")

    def test_missing_declaration_is_error(self):
        c = self._case()
        c.pop("process_layer", None)
        errs = cases.validate_case(c)
        self.assertTrue(any("process_layer" in e for e in errs), errs)

    def test_non_bool_value_is_error(self):
        c = self._case()
        c["process_layer"] = {"prompt_driven": "yes", "stage_artifacts": False}
        errs = cases.validate_case(c)
        self.assertTrue(any("process_layer" in e for e in errs), errs)

    def test_extra_key_is_error(self):
        c = self._case()
        c["process_layer"] = {"prompt_driven": False, "stage_artifacts": False, "x": 1}
        errs = cases.validate_case(c)
        self.assertTrue(any("process_layer" in e for e in errs), errs)

    def test_three_cases_declare_and_validate(self):
        for cid, expect in (("cap-001", (False, False)), ("cap-002", (True, False)),
                            ("cap-003", (False, False))):
            c = self._case(cid)
            self.assertEqual(cases.validate_case(c), [], cid)
            decl = c["process_layer"]
            self.assertEqual((decl["prompt_driven"], decl["stage_artifacts"]), expect, cid)
