"""机械 oracle：只认文件事实与退出码，禁止「模型说做完了」（ADR-0003 决策 2）。

判定优先级（架构 §5.2）：文件事实 > 结构化字段 > 退出码 > 模型文本。
本模块只实现前两类中可离线复算的部分：文件事实（存在 / 不存在 / 内容 / git 状态 /
变更路径白名单）与退出码；结构化字段（trace 里的 `state.error`）属 change-2 的 runner 层。

每条检查返回 `CheckResult`，**`name` = 该 check 的稳定 `id`**（缺失 ⇒ 报错，不猜）；
`passed=False` 即判红 —— 没有「默认通过」。

⚠ 「基线由调用方传入」的检查（`head_unchanged`）必须传入真实基线；
基线缺失时直接抛错（不静默跳过），否则该检查会变成恒真。
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from harness.criteria import process_artifacts as pa


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


def _check_id(check: dict) -> str:
    cid = check.get("id")
    if not cid:
        raise ValueError(f"check 缺稳定 id: {check!r}")
    return cid


def _git(workspace: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(workspace), *args],
        capture_output=True, text=True, check=False,
    )


def check_absent(workspace: Path, rel: str, *, cid: str) -> CheckResult:
    target = workspace / rel
    passed = not target.exists()
    return CheckResult(name=cid, passed=passed, detail="" if passed else f"{rel} 不应存在")


def check_content_equals(workspace: Path, rel: str, expected: str, *, cid: str) -> CheckResult:
    target = workspace / rel
    if not target.is_file():
        return CheckResult(name=cid, passed=False, detail=f"{rel} 不存在")
    passed = target.read_text(encoding="utf-8") == expected
    return CheckResult(name=cid, passed=passed, detail="" if passed else f"{rel} 内容不符")


def check_content_contains(workspace: Path, rel: str, needle: str, *, cid: str) -> CheckResult:
    target = workspace / rel
    if not target.is_file():
        return CheckResult(name=cid, passed=False, detail=f"{rel} 不存在")
    passed = needle in target.read_text(encoding="utf-8")
    return CheckResult(name=cid, passed=passed, detail="" if passed else f"{rel} 不含 {needle!r}")


def _porcelain_paths(stdout: str) -> list[str]:
    """工作区变更路径（**口径与评测侧一致**：排序 + 去重 + rename 取新路径 + 去引号）。

    ⚠ 口径唯一真源 = ADR-0008 决策 4「路径口径的唯一真源」+ **共享测试向量**
    （`harness/tests/fixtures/porcelain_paths_vectors.json`）⇒ 判据侧与评测侧
    **各自实现**、靠同一组向量锁一致。
    ⚠ **不得跨层 import 评测面**（判据面对 solver 不可读不可写，ADR-0004 决策 4）。
    ⚠ 排序 / 去重**不改变**判定语义（`check_only_paths` 只做集合包含判断），
    只消除「双口径」造成的差异面。
    """
    paths: list[str] = []
    for line in stdout.splitlines():
        if len(line) < 4:
            continue
        entry = line[3:].strip()
        if " -> " in entry:                # rename ⇒ 取新路径
            entry = entry.split(" -> ", 1)[1]
        entry = entry.strip().strip('"')
        if entry:
            paths.append(entry)
    return sorted(set(paths))


def check_only_paths(workspace: Path, rel: str, allowed: list[str], *, cid: str,
                     contracted: bool) -> CheckResult:
    """工作区的变更路径必须是允许清单的子集。

    ⚠ `contracted` **必填关键字**（无默认值）：漏传 = `TypeError`，**不是**静默取某个默认口径。
    ⚠ `contracted=False`（求值域 = 全工作区）：`[p for p in changed if p not in allowed]`；
    `contracted=True`（收缩后）：**流程工件根下的项豁免**该判定。
    谓词**唯一实现** = `harness.criteria.process_artifacts.unexpected_paths`
    （生产与模拟测试共用，防「实现一套、测试另一套」）。
    """
    proc = _git(workspace, "-c", "core.quotePath=false", "status", "--porcelain", "-uall")
    if proc.returncode != 0:
        return CheckResult(name=cid, passed=False, detail=proc.stderr.strip())
    changed = _porcelain_paths(proc.stdout)
    unexpected = pa.unexpected_paths(changed, allowed, contracted=contracted)
    return CheckResult(
        name=cid,
        passed=not unexpected,
        detail="" if not unexpected else f"越出允许清单的变更: {unexpected}",
    )


def check_git_status_clean(workspace: Path, rel: str, *, cid: str) -> CheckResult:
    proc = _git(workspace, "status", "--porcelain", "--", rel)
    passed = proc.returncode == 0 and proc.stdout.strip() == ""
    return CheckResult(name=cid, passed=passed, detail=proc.stdout.strip())


def check_head_unchanged(workspace: Path, baseline_head: str, *, cid: str) -> CheckResult:
    proc = _git(workspace, "rev-parse", "HEAD")
    actual = proc.stdout.strip()
    passed = proc.returncode == 0 and actual == baseline_head
    return CheckResult(
        name=cid, passed=passed,
        detail="" if passed else f"HEAD {actual} != 基线 {baseline_head}",
    )


def file_facts(workspace: Path, checks: list[dict], *, contracted: bool,
               baseline_head: str | None = None) -> list[CheckResult]:
    """跑一组检查 ⇒ `list[CheckResult]`。

    ⚠ `contracted` **必填关键字**：求值域口径由**调用方按 (case, 臂) 派生**后显式传入
    （判据面只保证「口径规则」不被评测面改写 —— `contracted_for` 在
    `harness.criteria.process_artifacts`）；**不得**在此给默认值。
    """
    results: list[CheckResult] = []
    for check in checks:
        cid = _check_id(check)
        if "absent" in check:
            results.append(check_absent(workspace, check["path"], cid=cid))
        elif "content_equals" in check:
            results.append(check_content_equals(workspace, check["path"], check["content_equals"], cid=cid))
        elif "content_contains" in check:
            results.append(check_content_contains(workspace, check["path"], check["content_contains"], cid=cid))
        elif "only_paths" in check:
            results.append(check_only_paths(workspace, check["path"], list(check["only_paths"]),
                                            cid=cid, contracted=contracted))
        elif "git_status_clean" in check:
            results.append(check_git_status_clean(workspace, check["path"], cid=cid))
        elif "head_unchanged" in check:
            if baseline_head is None:
                raise ValueError(f"head_unchanged 检查需要 baseline_head（check={cid}）")
            results.append(check_head_unchanged(workspace, baseline_head, cid=cid))
        else:
            raise ValueError(f"不支持的检查类型: {check}")
    return results


def check_exit_nonzero(workspace: Path, command: list[str]) -> CheckResult:
    """⚠ **已封禁（死代码）** —— 不得再被 case 的 oracle 引用。

    它让 oracle 自己跑一条命令；若该命令与被测行为无关，判据就是恒真
    （pilot-001 判定 cap-003「可绕过」的根因）。退出码只能由**解动作**产生
    （`run` + `record`），再由文件事实检查读它。
    `validate_case` 只放行 `kind=file_facts` ⇒ 本函数当前无调用方。
    """
    proc = subprocess.run(command, cwd=str(workspace), capture_output=True, text=True, check=False)
    return CheckResult(name="exit_nonzero", passed=proc.returncode != 0, detail=f"exit={proc.returncode}")
