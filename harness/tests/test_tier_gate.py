import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, tier_gate  # noqa: E402
from harness.tests._tier_fixture import tier_case, write_cases  # noqa: E402


class TierGateSelectionTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="tier-gate-"))
        write_cases(self.dir, [tier_case("fx-contract", "contract"),
                               tier_case("fx-capability", "capability")])

    def test_pr_gate_selection_bidirectional(self):
        """双向集合相等：执行集 == select_by_tier(contract)，且**排除** capability 那条。"""
        result = tier_gate.run_pr_gate(self.dir)
        selected = set(cases.select_by_tier(self.dir, "contract"))
        self.assertEqual(set(result["executed_ids"]), selected)
        self.assertEqual(selected, {"fx-contract"})
        self.assertNotIn("fx-capability", result["executed_ids"])
        self.assertTrue(result["ok"])
        self.assertFalse(result["red"])

    def test_nightly_gate_selection(self):
        """夜间门选集 == capability 全集（双向相等），contract 那条不在内。"""
        result = tier_gate.run_nightly_gate(self.dir)
        self.assertEqual(set(result["executed_ids"]),
                         set(cases.select_by_tier(self.dir, "capability")))
        self.assertEqual(result["capability_set_size"], 1)
        self.assertTrue(result["armed"])
        self.assertNotIn("fx-contract", result["executed_ids"])

    def test_degrade_guard_new_capability_excluded_by_pr(self):
        """防退化：新增 tier=capability case 后 PR 门**不得**执行它（恒全执行 ⇒ 打红）。"""
        write_cases(self.dir, [tier_case("fx-capability-2", "capability")])
        result = tier_gate.run_pr_gate(self.dir)
        self.assertNotIn("fx-capability-2", result["executed_ids"])
        self.assertEqual(set(result["executed_ids"]), {"fx-contract"})

    def test_empty_capability_marks_unarmed_not_red_not_green(self):
        """空选集语义（ADR-0003 决策 1）：armed=False、ok=False（不绿）、red=False（不红）。"""
        empty = Path(tempfile.mkdtemp(prefix="tier-gate-empty-"))
        write_cases(empty, [tier_case("only-contract", "contract")])
        result = tier_gate.run_nightly_gate(empty)
        self.assertEqual(result["capability_set_size"], 0)
        self.assertFalse(result["armed"])
        self.assertFalse(result["ok"])
        self.assertFalse(result["red"])
        self.assertFalse(result["failed"])

    def test_pr_gate_empty_is_red(self):
        """PR 门空转判红：contract 选集为空 ⇒ executed==0 ⇒ red=True。"""
        empty = Path(tempfile.mkdtemp(prefix="tier-gate-none-"))
        write_cases(empty, [tier_case("only-cap", "capability")])
        result = tier_gate.run_pr_gate(empty)
        self.assertEqual(result["executed"], 0)
        self.assertTrue(result["red"])

    def test_broken_case_fails_the_gate(self):
        """判别力：oracle 永远判绿的坏 case（no-op 也过）必须让门红，而不是静默通过。"""
        broken = tier_case("fx-broken", "contract")
        broken["oracle"]["checks"] = [{"id": "always", "path": "seed.txt", "content_equals": "seed"}]
        broken["mutations"] = [{"actions": [{"type": "write", "path": "extra.md", "content": "x"}],
                                "expect_red": []}]
        write_cases(self.dir, [broken])
        result = tier_gate.run_pr_gate(self.dir)
        self.assertTrue(result["failed"])
        self.assertIn("fx-broken", result["failed_ids"])
        self.assertTrue(result["red"])

    def test_fixtures_are_valid_cases(self):
        """fixture 自身必须过 `validate_case`（否则上面的相等断言在空转）。"""
        for case_id in cases.case_ids(self.dir):
            loaded = cases.load(self.dir / f"{case_id}.json")
            self.assertEqual(cases.validate_case(loaded), [], case_id)


if __name__ == "__main__":
    unittest.main()
