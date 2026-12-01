"""阶段工件的事实采集（AC-7）。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import projection  # noqa: E402
from harness.eval.cases import scratch_workspace  # noqa: E402

STAGE = ".rddf/improvements/x.md"


class StageArtifactFactsTest(unittest.TestCase):
    def test_absent_stage_artifact(self):
        with scratch_workspace({}) as (ws, head):
            facts = projection.collect_facts(
                ws, baseline_head=head, stage_artifact_paths=[STAGE])
            self.assertEqual(facts.stage_artifact_exists, ())
            self.assertEqual(facts.stage_artifact_contents, {})

    def test_present_stage_artifact_reads_full_content(self):
        with scratch_workspace({}) as (ws, head):
            target = ws / STAGE
            target.parent.mkdir(parents=True)
            target.write_text("## Why\nbody\n", encoding="utf-8")
            facts = projection.collect_facts(
                ws, baseline_head=head, stage_artifact_paths=[STAGE])
            self.assertEqual(facts.stage_artifact_exists, (STAGE,))
            self.assertEqual(facts.stage_artifact_contents[STAGE], "## Why\nbody\n")

    def test_undeclared_process_artifact_detected(self):
        with scratch_workspace({}) as (ws, head):
            target = ws / STAGE
            target.parent.mkdir(parents=True)
            target.write_text("x\n", encoding="utf-8")
            extra = ws / ".rddf" / "roadmap" / "x.md"
            extra.parent.mkdir(parents=True)
            extra.write_text("y\n", encoding="utf-8")
            facts = projection.collect_facts(
                ws, baseline_head=head, stage_artifact_paths=[STAGE])
            self.assertIn(".rddf/roadmap/x.md", facts.undeclared_process_artifacts)

    def test_state_files_are_not_undeclared(self):
        """`.rddf/state/**` 归**窄守卫**，不进 `undeclared_process_artifacts`。"""
        with scratch_workspace({}) as (ws, head):
            state = ws / ".rddf" / "state" / "x.json"
            state.parent.mkdir(parents=True)
            state.write_text("{}", encoding="utf-8")
            facts = projection.collect_facts(
                ws, baseline_head=head, stage_artifact_paths=[STAGE])
            self.assertNotIn(".rddf/state/x.json", facts.undeclared_process_artifacts)

    def test_plan_path_is_undeclared_when_not_declared(self):
        with scratch_workspace({}) as (ws, head):
            plan = ws / ".rddf" / "plans" / "y.md"
            plan.parent.mkdir(parents=True)
            plan.write_text("p\n", encoding="utf-8")
            facts = projection.collect_facts(
                ws, baseline_head=head, stage_artifact_paths=[STAGE])
            self.assertIn(".rddf/plans/y.md", facts.undeclared_process_artifacts)

    def test_declared_path_not_counted_as_undeclared(self):
        with scratch_workspace({}) as (ws, head):
            target = ws / STAGE
            target.parent.mkdir(parents=True)
            target.write_text("x\n", encoding="utf-8")
            facts = projection.collect_facts(
                ws, baseline_head=head, stage_artifact_paths=[STAGE])
            self.assertEqual(facts.undeclared_process_artifacts, ())


if __name__ == "__main__":
    unittest.main()
