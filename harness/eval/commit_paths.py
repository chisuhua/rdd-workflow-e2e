"""提交区间路径集与 P1 触发判定（ADR-0008 决策 4）。

⚠ **口径**：提交区间路径集 = `git log --name-only`（**提交历史**）∪
`git diff --name-only`（**净差分**）的**并集** —— 保守方向：被 commit 后又 revert 回
基线内容 ⇒ 仍在历史路径集里 ⇒ 判定「不达标」而不是假绿。
⚠ **禁用「只用净差分」**（`A..B` 是端点差分 ⇒ 看不到 revert）。

⚠ **P1 触发清单**（ADR-0008 决策 4「P1 再审计的触发与范围」2026-12-01 再修订）：
① `harness/criteria/**`（判据实现 + case JSON 的 `oracle` 块）；
③ **评测侧路径解析实现**（它喂 `changed_files`，而「同分但行为不同」消费该字段）；
④ `harness/eval/cases.py`（`validate_case` / case 加载语义 ⇒ 改变「哪些 case 合法」）；
⑤ `.rddf/state/**` 窄守卫的**宿主写面清单**（增删条目直接改变「哪些算宿主记账」）；
⑥ `harness/eval/criteria_hash.py`（改 `CRITERIA_KEYS` / `TASKSET_KEYS` = 改「哪些判据被版本化」）。
⇒ 触发**可机判**（不靠「人记得列任务」）；known-gaps #22 的**通用**机读触发点仍开放。

⚠ **`<base>` 的唯一口径**（同节 ⑤）：**只**用 `merge-base origin/master HEAD` ——
**不接受**「change 记录里的快照」：实施者可挑一个**晚于**判据改动的 SHA ⇒ 区间为空
⇒ 完全不触发 ⇒ 恰好违反元数据行一般原则①。⇒ `resolve_p1_base` **不接受** base 入参。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

#: P1 触发清单（路径前缀）。
P1_TRIGGER_PREFIXES = (
    "harness/criteria/",                    # ① 判据实现 + case JSON 的 oracle 块
    "harness/eval/projection.py",           # ③ 评测侧路径解析实现
    "harness/eval/cases.py",                # ④ case 校验 / 加载语义
    "harness/eval/host_state_allowlist.json",  # ⑤ 宿主写面清单
    "harness/eval/criteria_hash.py",        # ⑥ 哪些判据被版本化
)

#: `<base>` 的**唯一**口径（ADR-0008 决策 4；**不暴露** CLI 覆盖开关 —— 覆盖即开口子）。
P1_BASE_REMOTE = "origin"
P1_BASE_BRANCH = "master"


class BaseResolutionError(ValueError):
    """`<base>` 不可解析 ⇒ **fail-closed**。

    ⚠ 不得按「未触发」处理：触发判定**不可得** ≠ 不需要 P1。
    """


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


def resolve_p1_base(workspace: Path) -> str:
    """`<base>` = `merge-base origin/master HEAD` —— **唯一**口径（ADR-0008 决策 4）。

    ⚠ **不接受** base / ref 入参：调用方（含 CLI）**无处**塞「人挑的快照」⇒
    实施者无法把区间缩到一个**晚于**判据改动的点 ⇒ 无法绕过 P1。
    ⚠ 远端 / 分支名是模块常量、**不暴露**覆盖开关（覆盖即开口子）。
    ⚠ 不可解析（无 `origin/master` / merge-base 失败）⇒ 抛 `BaseResolutionError`
    ⇒ 调用方 **fail-closed**（不得落到「未触发」）。
    """
    out = _git(workspace, "merge-base", f"{P1_BASE_REMOTE}/{P1_BASE_BRANCH}", "HEAD")
    if out.returncode != 0:
        detail = (out.stderr or out.stdout).strip() or f"rc={out.returncode}"
        raise BaseResolutionError(
            f"`<base>` 不可解析：merge-base {P1_BASE_REMOTE}/{P1_BASE_BRANCH} HEAD 失败"
            f"（{detail}）⇒ fail-closed：触发判定不可得，不得按「未触发」处理")
    base = out.stdout.strip()
    if not base:
        raise BaseResolutionError(
            "`<base>` 不可解析：merge-base 无输出 ⇒ fail-closed：不得按「未触发」处理")
    return base


def p1_interval_paths(workspace: Path, *, head: str | None = None) -> tuple[str, ...]:
    """P1 触发的**义务入口**用：自算 `<base>` ⇒ 提交区间路径集（提交历史 ∪ 净差分）。

    ⚠ `<base>` 不可解析 ⇒ 抛 `BaseResolutionError`（**fail-closed**）。
    """
    base = resolve_p1_base(workspace)
    return commit_interval_paths(workspace, base=base, head=head or "HEAD")
