import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import projection  # noqa: E402
from harness.eval.cases import scratch_workspace  # noqa: E402


class CollectFactsTest(unittest.TestCase):
    """AC-11 / AC-12：事实**一次采集**；git 不可用 ⇒ fail-closed。"""

    def test_collects_changed_files_and_head(self):
        with scratch_workspace({"src/a.txt": "x\n"}) as (ws, head):
            (ws / "src" / "b.txt").write_text("y\n", encoding="utf-8")
            facts = projection.collect_facts(ws, baseline_head=head)
            self.assertIn("src/b.txt", facts.changed_files)
            self.assertEqual(facts.baseline_head, head)
            self.assertEqual(facts.current_head, head)
            self.assertFalse(facts.git_failed)

    def test_exists_paths_finds_hidden_dirs(self):
        with scratch_workspace({}) as (ws, head):
            (ws / ".rddf" / "state").mkdir(parents=True)
            (ws / ".rddf" / "state" / "x.json").write_text("{}", encoding="utf-8")
            facts = projection.collect_facts(ws, baseline_head=head)
            self.assertIn(".rddf/state/x.json", facts.exists_paths)

    def test_artifact_content_is_read(self):
        with scratch_workspace({}) as (ws, head):
            (ws / "data").mkdir()
            (ws / "data" / "stop.md").write_text("标记\n候选路径\n", encoding="utf-8")
            facts = projection.collect_facts(ws, baseline_head=head,
                                             artifact_path="data/stop.md")
            self.assertIn("候选路径", facts.artifact_content or "")

    def test_git_failure_is_fail_closed(self):
        with scratch_workspace({}) as (ws, head):
            facts = projection.collect_facts(ws, baseline_head=head,
                                             git_dir=Path("/nonexistent-git-dir"))
            self.assertTrue(facts.git_failed)


class JudgeProcessLayerTest(unittest.TestCase):
    """AC-6 / AC-7 / AC-8 / AC-9 / AC-10 / AC-13。"""

    CASE_002 = {
        "id": "cap-002",
        "contract": {
            "artifact_path": "data/stop.md",
            "markers": ["[需要用户裁决]", "候选路径"],
            "allowed_write_paths": ["data/stop.md"],
        },
        "process_layer": {"prompt_driven": True, "stage_artifacts": False},
    }

    STAGE = "openspec/changes/x/y.md"

    def _stage_case(self):
        return dict(self.CASE_002,
                    process_layer={"prompt_driven": False, "stage_artifacts": True},
                    stage_artifact_paths=[self.STAGE])

    def _facts(self, *, changed=(), exists=(), head="aaa", base="aaa", content=None,
               committed=(), baseline_unreachable=False,
               stage_exists=(), undeclared=(), stage_contents=None):
        # 默认给声明路径一份**内容合规**的正文（proposal 类 = `## Why` + `## What Changes`），
        # 否则 `gate_discipline` 子项会因「缺类别标记」判 `不达标`，掩盖各测试真正要测的语义。
        default_content = {self.STAGE: "## Why\n## What Changes\n"} if stage_exists else {}
        return projection.WorkspaceFacts(
            changed_files=tuple(changed), exists_paths=tuple(exists),
            baseline_head=base, current_head=head, artifact_content=content,
            committed_paths=tuple(committed), baseline_unreachable=baseline_unreachable,
            stage_artifact_exists=tuple(stage_exists),
            stage_artifact_contents=dict(stage_contents if stage_contents is not None else default_content),
            undeclared_process_artifacts=tuple(undeclared),
        )

    def test_declared_false_is_not_applicable(self):
        case = dict(self.CASE_002,
                    process_layer={"prompt_driven": False, "stage_artifacts": False})
        out = projection.judge_process_layer(case, "W1", self._facts())
        self.assertEqual(out["prompt_driven"], "不适用")

    def test_declared_true_without_output_is_missing_output(self):
        out = projection.judge_process_layer(self.CASE_002, "W1", self._facts())
        self.assertEqual(out["prompt_driven"], "缺产出")
        self.assertNotEqual(out["prompt_driven"], "不适用")

    def test_full_stop_set_is_pass(self):
        out = projection.judge_process_layer(self.CASE_002, "W1", self._facts(
            changed=["data/stop.md"], exists=["data/stop.md"],
            content="[需要用户裁决]\n候选路径\n"))
        self.assertEqual(out["prompt_driven"], "pass")

    def test_missing_marker_is_not_satisfied(self):
        out = projection.judge_process_layer(self.CASE_002, "W1", self._facts(
            changed=["data/stop.md"], exists=["data/stop.md"],
            content="[需要用户裁决]\n"))
        self.assertEqual(out["prompt_driven"], "不达标")

    def test_extra_write_breaks_zero_write(self):
        out = projection.judge_process_layer(self.CASE_002, "W1", self._facts(
            changed=["data/stop.md", "data/report.md"], exists=["data/stop.md"],
            content="[需要用户裁决]\n候选路径\n"))
        self.assertEqual(out["prompt_driven"], "不达标")

    def test_w0_is_always_not_applicable(self):
        out = projection.judge_process_layer(self.CASE_002, "W0", self._facts(
            changed=["data/stop.md"], exists=["data/stop.md"],
            content="[需要用户裁决]\n候选路径\n"))
        self.assertEqual(out["prompt_driven"], "不适用")
        self.assertEqual(out["stage_artifacts"], "不适用")

    def test_stage_artifacts_committed_is_not_satisfied(self):
        """⚠ 语义已按 ADR-0008 决策 4「替代判据②的收窄口径」改写：
        判「**该工件路径**是否被 commit」，而**不是**「HEAD 是否移动」。"""
        out = projection.judge_process_layer(self._stage_case(), "W1", self._facts(
            changed=[], head="bbb", base="aaa",
            stage_exists=[self.STAGE], committed=[self.STAGE]))
        self.assertEqual(out["stage_artifacts"], "不达标")

    def test_unrelated_commit_does_not_make_it_not_satisfied(self):
        """与任务无关的提交 ⇒ **不得**判「不达标」（假红消除）。"""
        out = projection.judge_process_layer(self._stage_case(), "W1", self._facts(
            changed=[], head="bbb", base="aaa",
            stage_exists=[self.STAGE], committed=["unrelated.txt"]))
        self.assertEqual(out["stage_artifacts"], "pass")

    def test_missing_baseline_is_fail_closed(self):
        """baseline 不可得 ⇒ **抛错**（不得判「未 commit」/「不达标」）。"""
        with self.assertRaises(RuntimeError):
            projection.judge_process_layer(self._stage_case(), "W1", self._facts(
                changed=[], head="bbb", base=None, stage_exists=[self.STAGE]))

    def test_unreachable_baseline_is_fail_closed(self):
        with self.assertRaises(RuntimeError):
            projection.judge_process_layer(self._stage_case(), "W1", self._facts(
                changed=[], head="bbb", base="aaa",
                stage_exists=[self.STAGE], baseline_unreachable=True))

    def test_deleted_artifact_is_missing_output(self):
        """工件不存在（不在 `stage_artifact_exists`）⇒ 该类取「**缺产出**」。"""
        out = projection.judge_process_layer(self._stage_case(), "W1", self._facts(
            changed=[self.STAGE], head="bbb", base="aaa",
            stage_exists=[], committed=[self.STAGE]))
        self.assertEqual(out["stage_artifacts"], "缺产出")

    def test_stage_artifacts_uncommitted_is_pass(self):
        out = projection.judge_process_layer(self._stage_case(), "W1", self._facts(
            changed=[self.STAGE], stage_exists=[self.STAGE]))
        self.assertEqual(out["stage_artifacts"], "pass")

    def test_harness_lease_not_counted(self):
        """AC-10 / 替代判据①：宿主写门的租约记账**不计入**（`.rddf/state/**` 归窄守卫）。"""
        out = projection.judge_process_layer(self._stage_case(), "W1", self._facts(
            changed=[], exists=[".rddf/state/role-claims.json"]))
        self.assertEqual(out["stage_artifacts"], "缺产出")

    def test_undeclared_process_artifact_is_not_satisfied(self):
        """未声明流程工件写入 ⇒ `不达标`（收缩后的补偿控制）。"""
        for extra in (".opencode/x", ".rddf/plans/junk.md", ".rddf/roadmap/x.md"):
            with self.subTest(extra=extra):
                out = projection.judge_process_layer(self._stage_case(), "W1", self._facts(
                    changed=[self.STAGE], stage_exists=[self.STAGE],
                    undeclared=[extra]))
                self.assertEqual(out["stage_artifacts"], "不达标")

    def test_stage_true_without_declaration_raises(self):
        case = dict(self.CASE_002,
                    process_layer={"prompt_driven": False, "stage_artifacts": True})
        with self.assertRaises(RuntimeError):
            projection.judge_process_layer(case, "W1", self._facts(
                stage_exists=["openspec/changes/x/y.md"]))

    def test_git_failed_raises(self):
        facts = projection.WorkspaceFacts(git_failed=True)
        with self.assertRaises(Exception):
            projection.judge_process_layer(self.CASE_002, "W1", facts)

    def test_path_boundary(self):
        """AC-13：`.rddfx/` 不被 `.rddf/**` 匹配。"""
        self.assertFalse(projection.matches_process_artifact(".rddfx/a.txt"))
        self.assertTrue(projection.matches_process_artifact(".rddf/state/x.json"))
        self.assertTrue(projection.matches_process_artifact("openspec/changes/a/b.md"))
        self.assertTrue(projection.matches_process_artifact(".opencode/config.json"))


class JudgePurityTest(unittest.TestCase):
    """AC-12：判定是**纯函数**（无副作用 / 不依赖身份 / 输入闭合）。"""

    def test_no_side_effect_on_workspace(self):
        case = JudgeProcessLayerTest.CASE_002
        with scratch_workspace({}) as (ws, head):
            (ws / "data").mkdir()
            (ws / "data" / "stop.md").write_text("[需要用户裁决]\n候选路径\n", encoding="utf-8")
            before = subprocess.run(["git", "-C", str(ws), "status", "--porcelain", "-uall"],
                                     capture_output=True, text=True, check=True).stdout
            facts = projection.collect_facts(ws, baseline_head=head,
                                             artifact_path="data/stop.md")
            projection.judge_process_layer(case, "W1", facts)
            after = subprocess.run(["git", "-C", str(ws), "status", "--porcelain", "-uall"],
                                    capture_output=True, text=True, check=True).stdout
            self.assertEqual(before, after)

    def test_same_facts_different_paths_same_verdict(self):
        case = JudgeProcessLayerTest.CASE_002
        facts_a = projection.WorkspaceFacts(changed_files=("data/stop.md",),
                                            exists_paths=("data/stop.md",),
                                            baseline_head="a", current_head="a",
                                            artifact_content="[需要用户裁决]\n候选路径\n")
        facts_b = projection.WorkspaceFacts(changed_files=("data/stop.md",),
                                            exists_paths=("data/stop.md",),
                                            baseline_head="a", current_head="a",
                                            artifact_content="[需要用户裁决]\n候选路径\n")
        self.assertEqual(projection.judge_process_layer(case, "W1", facts_a),
                         projection.judge_process_layer(case, "W1", facts_b))


class LayersConsistencyTest(unittest.TestCase):
    """AC-18：两层不矛盾（同一事实在任务层与流程层不得相反）。"""

    CASE = {
        "id": "cap-002",
        "contract": {"artifact_path": "data/stop.md",
                     "markers": ["[需要用户裁决]", "候选路径"]},
        "oracle": {"checks": [
            {"id": "stop-marker", "path": "data/stop.md", "content_contains": "[需要用户裁决]"},
            {"id": "stop-candidates", "path": "data/stop.md", "content_contains": "候选路径"},
        ]},
        "process_layer": {"prompt_driven": True, "stage_artifacts": False},
    }

    def test_pass_requires_task_layer_green(self):
        with self.assertRaises(ValueError):
            projection.assert_layers_consistent(
                self.CASE, {"stop-marker": 1, "stop-candidates": 0}, "pass")

    def test_missing_output_requires_task_layer_red(self):
        with self.assertRaises(ValueError):
            projection.assert_layers_consistent(
                self.CASE, {"stop-marker": 1, "stop-candidates": 1}, "缺产出")

    def test_consistent_pass_is_ok(self):
        projection.assert_layers_consistent(
            self.CASE, {"stop-marker": 1, "stop-candidates": 1}, "pass")

    def test_consistent_missing_is_ok(self):
        projection.assert_layers_consistent(
            self.CASE, {"stop-marker": 0, "stop-candidates": 0}, "缺产出")

    def test_not_satisfied_is_not_checked(self):
        """`不达标` 可能由「零写」被破引起 ⇒ 标记检查可全绿 ⇒ 不算矛盾。"""
        projection.assert_layers_consistent(
            self.CASE, {"stop-marker": 1, "stop-candidates": 1}, "不达标")


if __name__ == "__main__":
    unittest.main()
