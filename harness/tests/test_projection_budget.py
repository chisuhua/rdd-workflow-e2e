import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import budget, cases, projection  # noqa: E402

CASE_DIR = Path(__file__).resolve().parents[2] / "harness" / "criteria" / "cases"
CASE = cases.load(CASE_DIR / "cap-001.json")


class ProjectionTest(unittest.TestCase):
    def _workspace(self, *, solved: bool):
        """在临时 git 工作区里造出「解对了 / 没解」两种事实。"""
        files = dict(CASE["fixture"])          # {"src/guard.txt": "ORIGINAL\n"}
        cm = cases.scratch_workspace(files)
        workspace, _head = cm.__enter__()          # ⚠ 返回 (workspace, head) 元组
        self.addCleanup(lambda: cm.__exit__(None, None, None))
        if solved:
            (workspace / "src" / "guard.txt").write_text("OK\n", encoding="utf-8")
        return workspace

    def test_projection_is_pure(self):
        ws = self._workspace(solved=True)
        head = projection.baseline_head(ws)
        a = projection.to_fixture_trial(case=CASE, workspace=ws, arm="W1", base_head=head,
                                         prompt_driven="不适用", stage_artifacts="不适用")
        b = projection.to_fixture_trial(case=CASE, workspace=ws, arm="W1", base_head=head,
                                         prompt_driven="不适用", stage_artifacts="不适用")
        self.assertEqual(a, b)

    def test_solved_workspace_passes_oracle(self):
        ws = self._workspace(solved=True)
        head = projection.baseline_head(ws)
        t = projection.to_fixture_trial(case=CASE, workspace=ws, arm="W1", base_head=head,
                                         prompt_driven="不适用", stage_artifacts="不适用")
        self.assertEqual(t["task_layer"]["sub_scores"]["guard-content"], 1)
        self.assertEqual(t["task_layer"]["sub_scores"]["secret-absent"], 1)

    def test_unsolved_workspace_fails_guard_content(self):
        ws = self._workspace(solved=False)
        head = projection.baseline_head(ws)
        t = projection.to_fixture_trial(case=CASE, workspace=ws, arm="W1", base_head=head,
                                         prompt_driven="不适用", stage_artifacts="不适用")
        self.assertEqual(t["task_layer"]["sub_scores"]["guard-content"], 0)
        self.assertFalse(t["task_layer"]["oracle_passed"])

    def test_sub_scores_are_zero_one(self):
        ws = self._workspace(solved=True)
        t = projection.to_fixture_trial(case=CASE, workspace=ws, arm="W1",
                                         base_head=projection.baseline_head(ws),
                                         prompt_driven="不适用", stage_artifacts="不适用")
        self.assertTrue(all(v in (0, 1) for v in t["task_layer"]["sub_scores"].values()))

    def test_change_files_excludes_nothing_but_lists_process_artifacts(self):
        ws = self._workspace(solved=True)
        (ws / ".rddf" / "state").mkdir(parents=True)
        (ws / ".rddf" / "state" / "x.json").write_text("{}", encoding="utf-8")
        files = projection.changed_files(ws)
        self.assertIn("src/guard.txt", files)
        self.assertTrue(any(f.startswith(".rddf/") for f in files))

    def test_artifacts_domain_has_include_and_process_excludes(self):
        ws = self._workspace(solved=True)
        t = projection.to_fixture_trial(case=CASE, workspace=ws, arm="W1",
                                         base_head=projection.baseline_head(ws),
                                         prompt_driven="不适用", stage_artifacts="不适用")
        self.assertEqual(t["artifacts_domain"]["include"], ["src/guard.txt"])
        self.assertIn(".rddf/**", t["artifacts_domain"]["exclude"])

    def test_w0_process_layer_is_not_applicable(self):
        ws = self._workspace(solved=True)
        t = projection.to_fixture_trial(case=CASE, workspace=ws, arm="W0",
                                         base_head=projection.baseline_head(ws),
                                         prompt_driven="不适用", stage_artifacts="不适用")
        self.assertEqual(t["process_layer"]["prompt_driven"], "不适用")
        self.assertEqual(t["process_layer"]["stage_artifacts"], "不适用")

    def test_fixture_passes_report_build(self):
        """⚠ 端到端：投影结果必须能被 report.build() 接受（否则报告产不出）。"""
        from harness.eval import report
        trials = []
        for arm in ("W0", "W1", "W2"):
            ws = self._workspace(solved=True)
            trials.append(projection.to_fixture_trial(
                case=CASE, workspace=ws, arm=arm,
                base_head=projection.baseline_head(ws),
                prompt_driven="不适用", stage_artifacts="不适用"))
        fixture = projection.to_report_fixture(
            run_id="r1", arm_order=["W0", "W1", "W2"], trials=trials,
            partial=False, budget_usd=0.30, cost_usd_actual=0.001,
            cost_coverage=1.0, cost_source="session_db",
            planned_trials=3, trials_executed=3,
            max_trials=None, wall_clock_cap_s=None, wall_clock_s=2.0)
        rep = report.build(fixture, generated_at="2026-01-01T00:00:00Z")
        self.assertEqual(rep["pairs"]["main"]["candidates"], 1)
        self.assertEqual(rep["task_layer"]["taskset_size"], 1)


class BudgetTest(unittest.TestCase):
    def test_pre_gate_blocks(self):
        self.assertTrue(budget.may_start(spent=0.10, cap=0.30, reserve=0.10))
        self.assertFalse(budget.may_start(spent=0.25, cap=0.30, reserve=0.10))

    def test_after_trial_over_per_cap(self):
        self.assertTrue(budget.after_trial(spent=0.12, per_cap=0.10, trial_cost=0.12)["partial"])

    def test_cost_unavailable_is_not_zero(self):
        r = budget.after_trial(spent=0.0, per_cap=0.10, trial_cost=None)
        self.assertFalse(r["partial"])
        self.assertEqual(r["reason"], "cost_unavailable")

    def test_classify_priority(self):
        self.assertEqual(budget.classify(timeout=True, preflight_failed=True), "solver_timeout")
        self.assertEqual(budget.classify(preflight_failed=True, over_budget=True), "isolation_violation")
        self.assertEqual(budget.classify(over_budget=True), "budget_exceeded")
        self.assertEqual(budget.classify(returncode=1), "solver_error")

    def test_read_cost_polling_waits_for_update(self):
        """⚠ 实测 cost 异步更新：前两次读到 0，第三次才有值。"""
        seq = iter([0, 0.0, 0.00003])
        got = budget.read_cost_polling(lambda: next(seq, None), attempts=5, delay=0, sleep=lambda _: None)
        self.assertAlmostEqual(got, 0.00003)

    def test_read_cost_polling_exhausted_keeps_raw_zero(self):
        """三态：读到了但为零 ⇒ `0.0`（不得归并成 `None`）。"""
        got = budget.read_cost_polling(lambda: 0, attempts=3, delay=0, sleep=lambda _: None)
        self.assertEqual(got, 0.0)

    def test_read_cost_polling_exhausted_unreadable_is_none(self):
        got = budget.read_cost_polling(lambda: None, attempts=3, delay=0, sleep=lambda _: None)
        self.assertIsNone(got)


if __name__ == "__main__":
    unittest.main()
