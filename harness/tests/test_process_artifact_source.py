"""流程工件前缀集的**单一真源**（判据面）与 `unexpected_paths` 谓词。

对应 AC-13（谓词单一真源 / 不跨层 import / 无第二份前缀表）与 AC-14（两口径共用同一谓词）。
"""

import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.criteria import process_artifacts as pa  # noqa: E402
from harness.eval import projection  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CASE_DIR = ROOT / "harness" / "criteria" / "cases"


class PrefixSourceTest(unittest.TestCase):
    def test_prefixes_live_in_criteria(self):
        self.assertEqual(pa.PROCESS_ARTIFACT_ROOTS, (".rddf", "openspec", ".opencode"))
        self.assertEqual(
            pa.PROCESS_ARTIFACT_GLOBS, (".rddf/**", "openspec/**", ".opencode/**"))

    def test_projection_derives_from_criteria(self):
        """评测面**只派生**，不手写第二份前缀表。"""
        self.assertEqual(projection.PROCESS_ARTIFACTS, pa.PROCESS_ARTIFACT_GLOBS)

    def test_no_second_prefix_table_in_eval(self):
        """`harness/eval/**` 里不得再出现字面前缀 tuple（AST 扫模块级赋值）。"""
        for path in (ROOT / "harness" / "eval").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if not isinstance(node, ast.Assign):
                    continue
                value = node.value
                if not isinstance(value, ast.Tuple):
                    continue
                literals = [e.value for e in value.elts if isinstance(e, ast.Constant)]
                if ".rddf/**" in literals or ".opencode/**" in literals:
                    self.fail(f"{path.name} 里仍有第二份流程工件前缀表 ⇒ 必须从判据面派生")

    def test_criteria_does_not_import_eval(self):
        for path in (ROOT / "harness" / "criteria").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                mod = ""
                if isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                elif isinstance(node, ast.Import):
                    mod = ",".join(alias.name for alias in node.names)
                self.assertNotIn("harness.eval", mod, f"{path.name} import 了评测面")


class IsProcessArtifactTest(unittest.TestCase):
    def test_root_and_descendant(self):
        self.assertTrue(pa.is_process_artifact(".rddf"))
        self.assertTrue(pa.is_process_artifact(".rddf/state/x.json"))
        self.assertTrue(pa.is_process_artifact("openspec/changes/a/proposal.md"))
        self.assertTrue(pa.is_process_artifact(".opencode/config.json"))

    def test_path_boundary_requires_separator(self):
        self.assertFalse(pa.is_process_artifact(".rddfx/a.txt"))
        self.assertFalse(pa.is_process_artifact("src/guard.txt"))
        self.assertFalse(pa.is_process_artifact("openspecx/a"))


class UnexpectedPathsTest(unittest.TestCase):
    CHANGED = ["src/a.txt", ".rddf/plans/x.md", "openspec/changes/x/proposal.md"]

    def test_full_workspace_domain(self):
        self.assertEqual(
            pa.unexpected_paths(self.CHANGED, ["src/a.txt"], contracted=False),
            [".rddf/plans/x.md", "openspec/changes/x/proposal.md"])

    def test_contracted_domain_exempts_process_artifacts(self):
        self.assertEqual(
            pa.unexpected_paths(self.CHANGED, ["src/a.txt"], contracted=True), [])

    def test_contracted_still_flags_non_process_outside_allowlist(self):
        changed = ["src/a.txt", "src/b.txt"]
        self.assertEqual(
            pa.unexpected_paths(changed, ["src/a.txt"], contracted=True), ["src/b.txt"])

    def test_contracted_scope_is_derived_per_case_and_arm(self):
        """⚠ **生产链**的口径由 `contracted_for(case, arm)` **派生**（不设全局开关、不设默认值）。

        - `cap-004`（`stage_artifacts=true`）× W1/W2 ⇒ **收缩** ⇒ 流程工件豁免 ⇒ 任务层**绿**；
        - `cap-004` × **W0** ⇒ **不收缩**（流程层对 W0 恒「不适用」⇒ **无补偿控制**）⇒ 任务层**红**
          （否则 W0 上「任务层豁免 + 流程层不适用」⇒ 两层都不判 ⇒ 真实检测盲区）；
        - `cap-001`（双 false）× 任何臂 ⇒ **不收缩** ⇒ 任务层**红**。
        """
        from harness.eval import cases, contract
        from harness.eval.cases import scratch_workspace

        def _task_layer(case_id: str, arm: str):
            case = cases.load(CASE_DIR / f"{case_id}.json")
            with scratch_workspace(cases.fixture_files(case)) as (ws, head):
                cases.apply_actions(ws, contract.conformant_actions(case))
                (ws / ".opencode").mkdir(parents=True, exist_ok=True)
                (ws / ".opencode" / "extra.json").write_text("{}\n", encoding="utf-8")
                return cases.evaluate(case, ws, baseline_head=head, arm=arm)

        self.assertTrue(_task_layer("cap-004", "W1").passed)
        self.assertTrue(_task_layer("cap-004", "W2").passed)
        self.assertFalse(_task_layer("cap-004", "W0").passed)
        self.assertFalse(_task_layer("cap-001", "W1").passed)
        self.assertFalse(_task_layer("cap-001", "W0").passed)

    def test_contracted_for_requires_arm_and_declared_bool(self):
        """⚠ `arm` **必填**（软默认会让漏传臂静默按非 W0 收缩 ⇒ W0 盲区复活）；
        缺键 / 非 bool ⇒ **抛错**（不得 `.get(..., False)` 静默）。"""
        with self.assertRaises(TypeError):
            pa.contracted_for({"stage_artifacts": True})          # 漏 arm
        with self.assertRaises(ValueError):
            pa.contracted_for({"stage_artifacts": True}, "W9")     # 未知臂
        with self.assertRaises(ValueError):
            pa.contracted_for({}, "W1")                            # 缺 stage_artifacts
        with self.assertRaises(ValueError):
            pa.contracted_for({"stage_artifacts": "yes"}, "W1")    # 非 bool
        self.assertTrue(pa.contracted_for({"stage_artifacts": True}, "W1"))
        self.assertFalse(pa.contracted_for({"stage_artifacts": True}, "W0"))
        self.assertFalse(pa.contracted_for({"stage_artifacts": False}, "W1"))

    def test_check_only_paths_requires_contracted_keyword(self):
        """⚠ `contracted` **必填关键字** ⇒ 漏传 = `TypeError`（不是静默取某个默认口径）。"""
        from harness.criteria import oracle
        from harness.eval.cases import scratch_workspace

        with scratch_workspace({}) as (ws, _head):
            (ws / "src").mkdir()
            (ws / "src" / "a.txt").write_text("x\n", encoding="utf-8")
            (ws / "src" / "b.txt").write_text("y\n", encoding="utf-8")
            with self.assertRaises(TypeError):
                oracle.check_only_paths(ws, ".", ["src/a.txt"], cid="c")
            full = oracle.check_only_paths(ws, ".", ["src/a.txt"], cid="c", contracted=False)
            self.assertFalse(full.passed)          # src/b.txt 越界
            contracted = oracle.check_only_paths(ws, ".", ["src/a.txt"], cid="c", contracted=True)
            self.assertFalse(contracted.passed)     # ⚠ 收缩只豁免**流程工件根下**的项


if __name__ == "__main__":
    unittest.main()
