"""提交区间路径集 / baseline 可达性 / P1 触发判定（ADR-0008 决策 4）。"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import commit_paths  # noqa: E402


def _git(ws: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(ws), *args],
                          capture_output=True, text=True, check=True)
    return proc.stdout


class CommitIntervalTests(unittest.TestCase):
    def _repo(self, tmp: Path) -> str:
        _git(tmp, "init", "-q")
        _git(tmp, "config", "user.email", "t@t")
        _git(tmp, "config", "user.name", "t")
        (tmp / "a.txt").write_text("a\n", encoding="utf-8")
        _git(tmp, "add", "-A")
        _git(tmp, "commit", "-qm", "init")
        return _git(tmp, "rev-parse", "HEAD").strip()

    def test_union_covers_history_and_net_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            base = self._repo(ws)
            (ws / "b.txt").write_text("b\n", encoding="utf-8")
            _git(ws, "add", "-A")
            _git(ws, "commit", "-qm", "add b")
            head = _git(ws, "rev-parse", "HEAD").strip()
            paths = commit_paths.commit_interval_paths(ws, base=base, head=head)
            self.assertIn("b.txt", paths)

    def test_reverted_artifact_still_counted(self):
        """被 commit 后又 revert 回基线内容 ⇒ **仍**在路径集里（不假绿）。"""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            base = self._repo(ws)
            (ws / "c.txt").write_text("c\n", encoding="utf-8")
            _git(ws, "add", "-A")
            _git(ws, "commit", "-qm", "add c")
            _git(ws, "revert", "--no-edit", "HEAD")
            head = _git(ws, "rev-parse", "HEAD").strip()
            paths = commit_paths.commit_interval_paths(ws, base=base, head=head)
            self.assertIn("c.txt", paths)

    def test_unrelated_commit_does_not_hit_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            base = self._repo(ws)
            (ws / "unrelated.txt").write_text("u\n", encoding="utf-8")
            _git(ws, "add", "-A")
            _git(ws, "commit", "-qm", "unrelated")
            head = _git(ws, "rev-parse", "HEAD").strip()
            paths = commit_paths.commit_interval_paths(ws, base=base, head=head)
            self.assertIn("unrelated.txt", paths)
            self.assertNotIn("openspec/changes/x/y.md", paths)

    def test_rename_yields_new_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            base = self._repo(ws)
            _git(ws, "mv", "a.txt", "renamed.txt")
            _git(ws, "commit", "-qm", "rename")
            head = _git(ws, "rev-parse", "HEAD").strip()
            paths = commit_paths.commit_interval_paths(ws, base=base, head=head)
            self.assertIn("renamed.txt", paths)

    def test_unreachable_baseline_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._repo(ws)
            self.assertFalse(commit_paths.baseline_reachable(ws, "0" * 40))
            self.assertFalse(commit_paths.baseline_reachable(ws, None))

    def test_missing_base_yields_empty_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            self._repo(ws)
            self.assertEqual(
                commit_paths.commit_interval_paths(ws, base=None, head="abc"), ())


class P1TriggerTests(unittest.TestCase):
    def test_p1_trigger_matches_criteria_and_eval_path_parsing(self):
        hits = commit_paths.p1_trigger_hits([
            "harness/criteria/oracle.py",
            "harness/eval/projection.py",
            "harness/eval/cli.py",
        ])
        self.assertIn("harness/criteria/oracle.py", hits)
        self.assertIn("harness/eval/projection.py", hits)
        self.assertNotIn("harness/eval/cli.py", hits)

    def test_case_json_is_covered_by_criteria_prefix(self):
        hits = commit_paths.p1_trigger_hits(["harness/criteria/cases/cap-001.json"])
        self.assertEqual(hits, ["harness/criteria/cases/cap-001.json"])


class P1TriggerCliTest(unittest.TestCase):
    """P1 触发判定必须**可机判**（CLI 入口；不靠「人记得列任务」）。"""

    def test_cli_reports_trigger(self):
        proc = subprocess.run(
            [sys.executable, "-m", "harness.eval.cli", "p1-trigger",
             "--paths", "harness/criteria/oracle.py,harness/eval/projection.py"],
            cwd=str(Path(__file__).resolve().parents[2]),
            capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("harness/criteria/oracle.py", proc.stdout)
        self.assertIn("TRIGGERED", proc.stdout)

    def test_cli_reports_not_triggered(self):
        proc = subprocess.run(
            [sys.executable, "-m", "harness.eval.cli", "p1-trigger",
             "--paths", "harness/eval/cli.py,docs/known-gaps-and-ownership.md"],
            cwd=str(Path(__file__).resolve().parents[2]),
            capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("NOT TRIGGERED", proc.stdout)


if __name__ == "__main__":
    unittest.main()
