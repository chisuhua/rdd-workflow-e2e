"""`.gitignore` 陷阱的**可证伪**证据（ADR-0008 决策 4「阶段工件类适用性的机判」⑥）。

本仓 `.gitignore:20` 是 `.rddf/*`（只对 `roadmap/` `improvements/` `config/` 开白名单）
⇒ **`.rddf/plans/**` 被忽略** ⇒ 若把 plan 类当 `stage_artifact_paths`：

- 默认 `git add -A` **不会**暂存它 ⇒ 「工件被 commit」子项**恒不成立**（空转 / 假绿）；
- `git status --porcelain -uall` 也看不到它。

⇒ 本 change 的 stage path **优选** `.rddf/improvements/`（未被忽略）。
本文件把这条陷阱**跑出来**（不是散文断言），并证明 `git add -f` 是唯一绕法。
"""

import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, commit_paths  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]

GITIGNORE = ".rddf/*\n!.rddf/roadmap/\n!.rddf/improvements/\n!.rddf/config/\n"


def _git(workspace: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(workspace), *args],
                          capture_output=True, text=True, check=False)


class GitignoreTrapTest(unittest.TestCase):
    def test_repo_gitignore_really_ignores_plans_but_not_improvements(self):
        """本仓的 `.gitignore` **确实**忽略 `.rddf/plans/`、**不**忽略 `.rddf/improvements/`。"""
        ignored = _git(REPO_ROOT, "check-ignore", "-q", ".rddf/plans/probe.md")
        self.assertEqual(ignored.returncode, 0, ".rddf/plans/** 应当被忽略")
        kept = _git(REPO_ROOT, "check-ignore", "-q", ".rddf/improvements/probe.md")
        self.assertNotEqual(kept.returncode, 0, ".rddf/improvements/** 不应被忽略")

    def test_default_git_add_does_not_commit_an_ignored_stage_path(self):
        """默认 `git add -A` ⇒ 被忽略的 plan 类工件**不进提交** ⇒ commit 子项空转。"""
        with cases.scratch_workspace({".gitignore": GITIGNORE}) as (workspace, head):
            target = workspace / ".rddf" / "plans" / "x.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x\n", encoding="utf-8")
            _git(workspace, "add", "-A")
            _git(workspace, "-c", "user.email=h@e.invalid", "-c", "user.name=h",
                 "commit", "-q", "-m", "stage")
            current = _git(workspace, "rev-parse", "HEAD").stdout.strip()
            paths = commit_paths.commit_interval_paths(
                workspace, base=head, head=current)
            self.assertNotIn(".rddf/plans/x.md", paths,
                             "被忽略的路径本就不该进提交区间（这正是陷阱本身）")
            # 提交后工作区对该路径仍「干净」⇒ 「被 commit」子项无法据此判红
            self.assertEqual(
                _git(workspace, "status", "--porcelain", "-uall").stdout.strip(), "")

    def test_git_add_force_is_the_only_way_to_make_it_committed(self):
        """`git add -f` ⇒ 路径进提交区间 ⇒ commit 子项才可能成立。"""
        with cases.scratch_workspace({".gitignore": GITIGNORE}) as (workspace, head):
            target = workspace / ".rddf" / "plans" / "x.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x\n", encoding="utf-8")
            _git(workspace, "add", "-f", ".rddf/plans/x.md")
            _git(workspace, "-c", "user.email=h@e.invalid", "-c", "user.name=h",
                 "commit", "-q", "-m", "stage")
            current = _git(workspace, "rev-parse", "HEAD").stdout.strip()
            paths = commit_paths.commit_interval_paths(
                workspace, base=head, head=current)
            self.assertIn(".rddf/plans/x.md", paths)

    def test_improvement_stage_path_is_committed_without_force(self):
        """本 change 实际选的 stage path（`.rddf/improvements/`）**不需要** `-f`。"""
        with cases.scratch_workspace({".gitignore": GITIGNORE}) as (workspace, head):
            target = workspace / ".rddf" / "improvements" / "x.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x\n", encoding="utf-8")
            _git(workspace, "add", "-A")
            _git(workspace, "-c", "user.email=h@e.invalid", "-c", "user.name=h",
                 "commit", "-q", "-m", "stage")
            current = _git(workspace, "rev-parse", "HEAD").stdout.strip()
            paths = commit_paths.commit_interval_paths(
                workspace, base=head, head=current)
            self.assertIn(".rddf/improvements/x.md", paths)


if __name__ == "__main__":
    unittest.main()
