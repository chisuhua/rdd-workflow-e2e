"""提交区间路径集与 P1 触发判定（ADR-0008 决策 4）。

⚠ **口径**：提交区间路径集 = `git log --name-only`（**提交历史**）∪
`git diff --name-only`（**净差分**）的**并集** —— 保守方向：被 commit 后又 revert 回
基线内容 ⇒ 仍在历史路径集里 ⇒ 判定「不达标」而不是假绿。
⚠ **禁用「只用净差分」**（`A..B` 是端点差分 ⇒ 看不到 revert）。

⚠ **P1 触发清单**（ADR-0008 决策 4「P1 再审计的触发与范围」）：
① `harness/criteria/**`（判据实现 + case JSON 的 `oracle` 块）；
③ **评测侧路径解析实现**（它喂 `changed_files`，而「同分但行为不同」消费该字段）。
⇒ 触发**可机判**（不靠「人记得列任务」）；known-gaps #22 的**通用**机读触发点仍开放。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

#: P1 触发清单（路径前缀）。
P1_TRIGGER_PREFIXES = ("harness/criteria/", "harness/eval/projection.py")


def _git(workspace: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(workspace), *args],
                          capture_output=True, text=True, check=False)


def baseline_reachable(workspace: Path, base: str | None) -> bool:
    """baseline commit 是否**存在且可达**（`None` ⇒ 不可得 ⇒ `False`）。"""
    if not base:
        return False
    return _git(workspace, "cat-file", "-e", f"{base}^{{commit}}").returncode == 0


def _lines(text: str) -> tuple[str, ...]:
    return tuple(p for p in (line.strip() for line in text.splitlines()) if p)


def _paths_from_log(workspace: Path, base: str, head: str) -> tuple[str, ...]:
    out = _git(workspace, "log", "--name-only", "--format=", f"{base}..{head}")
    if out.returncode != 0:
        return ()
    return _lines(out.stdout)


def _paths_from_diff(workspace: Path, base: str, head: str) -> tuple[str, ...]:
    out = _git(workspace, "diff", "--name-only", f"{base}..{head}")
    if out.returncode != 0:
        return ()
    return _lines(out.stdout)


def commit_interval_paths(workspace: Path, *, base: str | None,
                          head: str | None) -> tuple[str, ...]:
    """提交区间路径集 = 提交历史 ∪ 净差分（**保守并集**）。

    ⚠ baseline / head 不可得 ⇒ 返回空元组并由调用方 **fail-closed**
    （**不得**据此判「未 commit」）。
    ⚠ rename 输出**新路径**、删除输出**旧路径**（`--name-only` 的 git 语义）。
    """
    if not base or not head:
        return ()
    paths = set(_paths_from_log(workspace, base, head))
    paths.update(_paths_from_diff(workspace, base, head))
    return tuple(sorted(paths))


def p1_trigger_hits(paths) -> list[str]:
    """给定变更路径集 ⇒ 命中 P1 触发清单的路径（**可机判**）。"""
    return sorted({p for p in paths if p.startswith(P1_TRIGGER_PREFIXES)})
