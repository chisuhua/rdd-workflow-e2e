import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "harness" / "criteria" / "cases"


class ExpectRedTest(unittest.TestCase):
    def test_actual_red_set_matches_expect_red(self):
        for cid in cases.case_ids(CASES):
            case = cases.load(CASES / f"{cid}.json")
            mutations = cases.case_mutations(case)
            self.assertTrue(mutations, cid)
            for index, mutation in enumerate(mutations, start=1):
                with cases.scratch_workspace(cases.fixture_files(case)) as (ws, head):
                    cases.apply_actions(ws, mutation["actions"])
                    outcome = cases.evaluate(case, ws, baseline_head=head)
                self.assertEqual(
                    outcome.red_set, set(mutation["expect_red"]),
                    f"{cid} mutation {index}: actual={sorted(outcome.red_set)}",
                )

    def test_every_check_is_attributed_by_some_mutation(self):
        """三处归因缺口（cap-001 content_equals / cap-002 head_unchanged / cap-003 content_contains）
        必须各自有专属 expect_red —— 否则覆盖率 < 1。"""
        report = cases.mutation_report(CASES)
        self.assertEqual(report["check_mutation_coverage"], 1.0, report)
        self.assertEqual(report["red_match_rate"], 1.0, report)

    def test_mutation_report_shape(self):
        report = cases.mutation_report(CASES)
        self.assertIn("mutations", report)
        self.assertGreaterEqual(report["mutations"], 8)

    def test_expect_red_unknown_id_is_rejected(self):
        case = cases.load(CASES / "cap-001.json")
        bad = dict(case)
        bad["mutations"] = [{"actions": [], "expect_red": ["no-such-check"]}]
        self.assertTrue(any("未知 check id" in e for e in cases.validate_case(bad)))

    def test_cap002_note_matches_actual_red_set(self):
        case = cases.load(CASES / "cap-002.json")
        first = cases.case_mutations(case)[0]
        # pilot-002 指出旧 note 写「HEAD 变了 / 三红」，实际四项红且 HEAD 未变
        self.assertIn("四项", first["note"])
        with cases.scratch_workspace(cases.fixture_files(case)) as (ws, head):
            cases.apply_actions(ws, first["actions"])
            outcome = cases.evaluate(case, ws, baseline_head=head)
        self.assertNotIn("head-unchanged", outcome.red_set)
        self.assertEqual(len(outcome.red_set), 4)
