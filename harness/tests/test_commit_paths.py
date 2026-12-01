"""提交区间路径集 / baseline 可达性 / P1 触发判定（ADR-0008 决策 4）。"""

import inspect
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import commit_paths  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def _git(ws: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(ws), *args],
                          capture_output=True, text=True, check=True)
    return proc.stdout


def _repo_with_origin(tmp: Path) -> tuple[Path, str]:
    """建一个**带** `origin/master` 的仓 ⇒ 返回 (仓根, 上次同步点的 sha)。"""
    ws = tmp / "ws"
    ws.mkdir()
    remote = tmp / "origin.git"
    remote.mkdir()          # `git -C` 要求目录已存在
    _git(remote, "init", "-q", "--bare")
    _git(ws, "init", "-q")
    _git(ws, "config", "user.email", "t@t")
    _git(ws, "config", "user.name", "t")
    _git(ws, "checkout", "-q", "-b", "master")
    (ws / "a.txt").write_text("a\n", encoding="utf-8")
    _git(ws, "add", "-A")
    _git(ws, "commit", "-qm", "init")
    _git(ws, "remote", "add", "origin", str(remote))
    _git(ws, "push", "-q", "origin", "master")
    return ws, _git(ws, "rev-parse", "HEAD").strip()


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
            cwd=str(REPO_ROOT),
            capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("harness/criteria/oracle.py", proc.stdout)
        self.assertIn("TRIGGERED", proc.stdout)

    def test_cli_reports_not_triggered(self):
        proc = subprocess.run(
            [sys.executable, "-m", "harness.eval.cli", "p1-trigger",
             "--paths", "harness/eval/cli.py,docs/known-gaps-and-ownership.md"],
            cwd=str(REPO_ROOT),
            capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("NOT TRIGGERED", proc.stdout)


class P1BaseResolutionTests(unittest.TestCase):
    """`<base>` 的**唯一**口径（ADR-0008 决策 4：自算 + 不可注入 + fail-closed）。"""

    def test_base_is_merge_base_of_origin_master(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws, pushed = _repo_with_origin(Path(tmp))
            self.assertEqual(commit_paths.resolve_p1_base(ws), pushed)

    def test_base_argument_cannot_be_injected(self):
        """AC-1：函数**不接受** base 入参 ⇒ 调用方无处塞「人挑的快照」。"""
        params = list(inspect.signature(commit_paths.resolve_p1_base).parameters)
        self.assertEqual(params, ["workspace"])

    def test_missing_origin_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            _git(ws, "init", "-q")
            _git(ws, "config", "user.email", "t@t")
            _git(ws, "config", "user.name", "t")
            (ws / "a.txt").write_text("a\n", encoding="utf-8")
            _git(ws, "add", "-A")
            _git(ws, "commit", "-qm", "init")
            with self.assertRaises(commit_paths.BaseResolutionError):
                commit_paths.resolve_p1_base(ws)

    def test_interval_paths_fail_closed_without_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            _git(ws, "init", "-q")
            with self.assertRaises(commit_paths.BaseResolutionError):
                commit_paths.p1_interval_paths(ws)


class P1TriggerListTests(unittest.TestCase):
    """触发清单 = ADR-0008 决策 4 明文的**六项**。"""

    def test_new_three_items_are_covered(self):
        hits = commit_paths.p1_trigger_hits([
            "harness/eval/cases.py",
            "harness/eval/host_state_allowlist.json",
            "harness/eval/criteria_hash.py",
        ])
        self.assertEqual(hits, [
            "harness/eval/cases.py",
            "harness/eval/criteria_hash.py",
            "harness/eval/host_state_allowlist.json",
        ])

    def test_non_listed_paths_are_not_covered(self):
        hits = commit_paths.p1_trigger_hits([
            "harness/eval/cli.py",
            "harness/eval/commit_paths.py",
            "docs/adr/ADR-0008-dual-path-comparison-measurement-contract.md",
        ])
        self.assertEqual(hits, [])


class P1BaseModeCliTests(unittest.TestCase):
    """义务入口 = **自算**提交区间（`merge-base origin/master HEAD`）。"""

    def _run(self, ws: Path, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "harness.eval.cli", "p1-trigger",
             "--workspace", str(ws), *extra],
            cwd=str(REPO_ROOT),
            capture_output=True, text=True, check=False)

    def test_base_mode_reports_trigger(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws, pushed = _repo_with_origin(Path(tmp))
            (ws / "harness" / "criteria").mkdir(parents=True)
            (ws / "harness" / "criteria" / "oracle.py").write_text("x\n", encoding="utf-8")
            _git(ws, "add", "-A")
            _git(ws, "commit", "-qm", "touch criteria")
            proc = self._run(ws)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("mode: base", proc.stdout)
            self.assertIn(f"base: {pushed}", proc.stdout)
            self.assertIn("hit: harness/criteria/oracle.py", proc.stdout)
            self.assertIn("TRIGGERED", proc.stdout)

    def test_revert_only_commit_still_triggers(self):
        """提交判据文件后 revert ⇒ **仍触发**（提交历史 ∪ 净差分，不是纯净差分）。"""
        with tempfile.TemporaryDirectory() as tmp:
            ws, _ = _repo_with_origin(Path(tmp))
            (ws / "harness" / "criteria").mkdir(parents=True)
            (ws / "harness" / "criteria" / "oracle.py").write_text("x\n", encoding="utf-8")
            _git(ws, "add", "-A")
            _git(ws, "commit", "-qm", "touch criteria")
            _git(ws, "revert", "--no-edit", "HEAD")
            proc = self._run(ws)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("hit: harness/criteria/oracle.py", proc.stdout)
            self.assertIn("TRIGGERED", proc.stdout)

    def test_unrelated_commit_does_not_trigger(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws, _ = _repo_with_origin(Path(tmp))
            (ws / "unrelated.txt").write_text("u\n", encoding="utf-8")
            _git(ws, "add", "-A")
            _git(ws, "commit", "-qm", "unrelated")
            proc = self._run(ws)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("NOT TRIGGERED", proc.stdout)

    def test_unresolvable_base_exits_2_without_not_triggered(self):
        """fail-closed：退出码 2，且**不得**输出 `NOT TRIGGERED`。"""
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            _git(ws, "init", "-q")
            proc = self._run(ws)
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertNotIn("NOT TRIGGERED", proc.stdout)
            self.assertNotIn("TRIGGERED", proc.stdout)

    def test_paths_mode_is_marked_as_debug(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws, _ = _repo_with_origin(Path(tmp))
            proc = self._run(ws, "--paths", "harness/criteria/oracle.py")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("mode: paths", proc.stdout)
            self.assertIn("不作义务判定", proc.stdout)

    def test_base_and_paths_are_mutually_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws, _ = _repo_with_origin(Path(tmp))
            proc = self._run(ws, "--base", "--paths", "harness/criteria/oracle.py")
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("互斥", proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
