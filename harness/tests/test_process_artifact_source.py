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

    def test_contract_check_only_paths_defaults_to_full_domain(self):
        """⚠ 生产侧默认 `contracted=False` ⇒ 收缩**未激活**，哨兵仍红。"""
        from harness.criteria import oracle
        from harness.eval.cases import scratch_workspace

        with scratch_workspace({}) as (ws, _head):
            (ws / "src").mkdir()
            (ws / "src" / "a.txt").write_text("x\n", encoding="utf-8")
            (ws / ".rddf" / "state").mkdir(parents=True)
            (ws / ".rddf" / "state" / "x.json").write_text("{}", encoding="utf-8")
            full = oracle.check_only_paths(ws, ".", ["src/a.txt"], cid="c")
            self.assertFalse(full.passed)
            contracted = oracle.check_only_paths(
                ws, ".", ["src/a.txt"], cid="c", contracted=True)
            self.assertTrue(contracted.passed)


if __name__ == "__main__":
    unittest.main()
