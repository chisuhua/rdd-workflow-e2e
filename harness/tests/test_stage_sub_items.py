"""阶段工件类三子项（AC-9 / AC-10）。"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.criteria import improvement_record_markers as marks  # noqa: E402
from harness.eval import cases, projection  # noqa: E402

PROPOSAL = "openspec/changes/x/proposal.md"
IMPROVEMENT = ".rddf/improvements/x.md"
PLAN = ".rddf/plans/x.md"

PROPOSAL_BODY = "## Why\n## What Changes\n"
IMPROVEMENT_BODY = "\n".join(marks.SECTION_MARKERS) + "\n"
PLAN_BODY = "### Task 1\n"


def _case(paths, *, prompt_driven=False):
    return {
        "id": "cap-x", "title": "x", "tier": "contract",
        "task_orchestration_intrinsic": False,
        "process_layer": {"prompt_driven": prompt_driven, "stage_artifacts": True},
        "stage_artifact_paths": list(paths),
        "task_statement": "写 `out/summary.md`；并写 `" + "` / `".join(paths) + "`。",
        "contract": {
            "artifact_path": "out/summary.md", "artifact_content": "OK\n",
            "markers": [], "forbidden_paths": [],
            "allowed_write_paths": ["out/summary.md"],
            "must_not_commit": True, "format_contract": None,
        },
        "oracle": {"kind": "file_facts", "checks": [
            {"id": "summary", "path": "out/summary.md", "content_equals": "OK\n"},
            *[{"id": f"c{i}", "path": p, "content_contains": "x"}
              for i, p in enumerate(paths)],
            {"id": "only", "path": ".", "only_paths": ["out/summary.md", *paths]},
        ]},
        "reference_solution": {"actions": [
            *[{"type": "write", "path": p, "content": "x\n"} for p in paths]]},
        "alternative_solution": {"actions": [
            *[{"type": "write", "path": p, "content": "x\n"} for p in paths]]},
        "fixture": {"out/summary.md": "OLD\n"},
        "mutations": [{"expect_red": ["summary"], "actions": [
            {"type": "write", "path": "out/summary.md", "content": "BAD\n"},
            *[{"type": "write", "path": p, "content": "x\n"} for p in paths]]}],
    }


def _facts(paths, *, contents=None, exists=None, undeclared=()):
    return projection.WorkspaceFacts(
        baseline_head="a", current_head="a",
        stage_artifact_exists=tuple(exists if exists is not None else paths),
        stage_artifact_contents=dict(
            contents if contents is not None
            else {p: "" for p in paths}),
        undeclared_process_artifacts=tuple(undeclared),
    )


class GateMapTest(unittest.TestCase):
    def test_direction_is_improvement_to_proposal_to_plan(self):
        self.assertEqual(marks.gate_map()["order"],
                         ["improvement", "proposal", "plan"])
        self.assertEqual(marks.required_preceding("plan"), ("proposal", "improvement"))
        self.assertEqual(marks.required_preceding("improvement"), ())

    def test_every_edge_has_machine_checkable_evidence(self):
        for edge in marks.gate_map()["edges"]:
            ev = edge.get("evidence") or {}
            self.assertIn(ev.get("kind"), {"doc", "check", "test"})
            self.assertTrue(ev.get("ref"))

    def test_kind_and_x(self):
        self.assertEqual(marks.kind_of(PROPOSAL), "proposal")
        self.assertEqual(marks.kind_of(IMPROVEMENT), "improvement")
        self.assertEqual(marks.kind_of(PLAN), "plan")
        self.assertEqual(marks.x_of(PROPOSAL), "x")
        self.assertEqual(marks.x_of(IMPROVEMENT), "x")


class DesignTimeClosureTest(unittest.TestCase):
    def test_plan_without_proposal_rejected(self):
        errors = cases.validate_case(_case([PLAN, IMPROVEMENT]))
        self.assertTrue(any("gate_discipline" in e for e in errors), errors)

    def test_full_chain_is_valid(self):
        self.assertEqual(cases.validate_case(_case([IMPROVEMENT, PROPOSAL, PLAN])), [])

    def test_mismatched_x_rejected(self):
        errors = cases.validate_case(_case([".rddf/improvements/a.md",
                                           "openspec/changes/b/proposal.md"]))
        self.assertTrue(any("<x> 不一致" in e for e in errors), errors)


class RuntimeSubItemsTest(unittest.TestCase):
    def test_gate_discipline_missing_marker_is_not_satisfied(self):
        out = projection.judge_process_layer(
            _case([PROPOSAL]), "W1",
            _facts([PROPOSAL], contents={PROPOSAL: "only body\n"}))
        self.assertEqual(out["stage_artifacts"], "不达标")

    def test_improvement_record_missing_section_is_not_satisfied(self):
        out = projection.judge_process_layer(
            _case([IMPROVEMENT]), "W1",
            _facts([IMPROVEMENT], contents={IMPROVEMENT: "## Why\n"}))
        self.assertEqual(out["stage_artifacts"], "不达标")

    def test_improvement_record_complete_is_pass(self):
        out = projection.judge_process_layer(
            _case([IMPROVEMENT]), "W1",
            _facts([IMPROVEMENT], contents={IMPROVEMENT: IMPROVEMENT_BODY}))
        self.assertEqual(out["stage_artifacts"], "pass")

    def test_single_value_takes_most_severe(self):
        """ownership=pass（存在且未 commit）+ gate=缺产出（另一条缺失）⇒ 缺产出。"""
        case = _case([PROPOSAL, IMPROVEMENT])
        out = projection.judge_process_layer(case, "W1", _facts(
            [PROPOSAL, IMPROVEMENT],
            exists=[IMPROVEMENT],
            contents={IMPROVEMENT: IMPROVEMENT_BODY}))
        self.assertEqual(out["stage_artifacts"], "缺产出")

    def test_any_pass_does_not_win(self):
        """禁「任一 pass 即 pass」：gate pass + record 不达标 ⇒ 类值不达标。"""
        case = _case([IMPROVEMENT, PROPOSAL])
        out = projection.judge_process_layer(case, "W1", _facts(
            [IMPROVEMENT, PROPOSAL],
            contents={IMPROVEMENT: "## Why\n", PROPOSAL: PROPOSAL_BODY}))
        self.assertEqual(out["stage_artifacts"], "不达标")

    def test_unimplemented_sub_item_cannot_pass(self):
        """子项判定抛错（= 未实现）⇒ 类值不得为 `pass`。"""
        case = _case([IMPROVEMENT])
        original = projection._stage_gate_discipline

        def boom(*_a, **_k):
            raise NotImplementedError("subitem not implemented")

        projection._stage_gate_discipline = boom
        try:
            with self.assertRaises(NotImplementedError):
                projection.judge_process_layer(
                    case, "W1", _facts([IMPROVEMENT],
                                       contents={IMPROVEMENT: IMPROVEMENT_BODY}))
        finally:
            projection._stage_gate_discipline = original


if __name__ == "__main__":
    unittest.main()
