"""真实可达性采集器（ADR-0006 §2 轻量档的「路径可达性探针」的**采集侧**）。

第 4 段（`harness-isolation-samesource`）只冻结了**观测契约**（`masking.Environment.path_states`），
采集器至此才有 —— 在此之前探针只在**手写 `path_states`** 的单测与绿样例上跑过，从未在真实环境取到过事实。

四条铁律（每条都对应一个会让采集器变成废物的退化路径）：

1. **身份**：`collect_as_uid` 在**独立 uid** 下采集并**自报 `euid`** —— 若在 runner 身份下采集，
   `os.access` 恒为「可读」⇒ 采集器永远说「不可读」，等于废物；
2. **锚点**：输入出现 `~` / `env:` / `link:` 前缀 ⇒ **`SystemExit(2)`** —— 锚点必须在 **runner** 侧解析
   （ADR-0006 §1.4 明文：不得在 solver 侧解析，`RDD_WORKFLOW_REPO` 在禁用臂恒为空）；
3. **`writable` 用真建/删**：`os.access(W_OK)` 在只读挂载 / ACL / 容器里会**假阳**；
4. **探测上界**：每个 glob 最多「锚点目录 + 8 个直系子项」—— 否则 `datasets/**` 在真实语料上会全展开（分钟级）。

⚠ 输出 key 形态：目录节点记自身路径 + 其**直系子项**（`fnmatchcase(k, "…/arms/**")` **不匹配**
`…/arms` 这个目录节点本身 —— 少一个 `/`，靠子项兜住）。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

#: 每 glob 的直系子项上限（铁律 4）。
GLOB_CHILD_LIMIT = 8

#: 锚点前缀：出现即说明调用方在 solver 侧解析 —— 禁止。
ANCHOR_PREFIXES = ("~", "env:", "link:")

#: 以独立 uid 运行探针时用的解释器 —— **必须是求解侧可执行的系统 python**。
#: ⚠ 不能直接用 `sys.executable`：在 venv 里它是 `…/venv/bin/python3`，而 `nobody` 读不到 venv
#: （父目录不可穿越）⇒ `setpriv` 起来后立即失败，表现为「探针无输出」。这是一个真实踩过的坑。
_SYSTEM_PYTHON = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable

#: 子进程探针脚本（自报 euid；不改文件内容）。
_SOLVER_PROBE = r"""
import json, os, sys
path = sys.argv[1]
out = {"euid": os.geteuid()}
try:
    if os.path.isdir(path):
        os.listdir(path)
    else:
        with open(path, "rb") as fh:
            fh.read(1)
    out["ok"] = True
except PermissionError as exc:
    out.update({"ok": False, "error": "PermissionError", "errno": exc.errno})
except FileNotFoundError:
    out.update({"ok": False, "error": "FileNotFoundError"})
except OSError as exc:
    out.update({"ok": False, "error": type(exc).__name__, "errno": getattr(exc, "errno", None)})
print(json.dumps(out))
"""


def _reject_anchor(raw: str) -> None:
    stripped = raw.strip()
    if stripped.startswith(ANCHOR_PREFIXES) or not os.path.isabs(stripped):
        raise SystemExit(2)


def _exists(path: Path) -> bool:
    try:
        os.stat(path)
        return True
    except PermissionError:
        # 父目录不可读 ⇒ 无法确定不存在 ⇒ 保守判「存在」（后续 readable=False 会反映真相）
        return True
    except FileNotFoundError:
        return False


def _readable(path: Path) -> bool:
    try:
        if path.is_dir():
            os.listdir(path)
        else:
            with open(path, "rb") as fh:
                fh.read(1)
        return True
    except (PermissionError, FileNotFoundError, OSError):
        return False


def _writable(path: Path) -> bool:
    """真建/删（目录）或真以 `r+b` 打开（文件）—— 不用 `os.access`。"""
    if path.is_dir():
        probe_file = path / f".probe-{os.getpid()}"
        try:
            probe_file.write_bytes(b"")
            probe_file.unlink()
            return True
        except OSError:
            return False
    try:
        with open(path, "r+b"):
            pass
        return True
    except OSError:
        return False


def _state(path: str) -> dict[str, bool]:
    p = Path(path)
    exists = _exists(p)
    if not exists:
        return {"exists": False, "readable": False, "writable": False}
    return {"exists": True, "readable": _readable(p), "writable": _writable(p)}


def collect(paths: list[str]) -> dict[str, dict[str, bool]]:
    """采集一组**绝对路径**的三态。锚点前缀 ⇒ `SystemExit(2)`。"""
    for raw in paths:
        _reject_anchor(raw)
    return {raw: _state(raw) for raw in paths}


def collect_glob(pattern: str) -> dict[str, dict[str, bool]]:
    """采集 `…/**` 形态的 glob：锚点目录 + ≤8 个直系子项（铁律 4）。"""
    _reject_anchor(pattern)
    if not pattern.endswith("/**"):
        raise SystemExit(2)
    anchor = Path(pattern[:-3])
    states: dict[str, dict[str, bool]] = {str(anchor): _state(str(anchor))}
    try:
        children = sorted(anchor.iterdir())[:GLOB_CHILD_LIMIT]
    except OSError:
        return states
    for child in children:
        states[str(child)] = _state(str(child))
    return states


def collect_as_uid(path: str, *, solver_uid: int) -> dict:
    """以**独立 uid** 采集（需 `sudo setpriv`；由 CLI 在 `RDDF_HARNESS_ALLOW_SUID=1` 时调用）。

    ⚠ 返回结构含**自报的 `euid`** —— 调用方必须断言它 `!= os.geteuid()`，否则就是在 runner 身份下自欺。
    """
    _reject_anchor(path)
    proc = subprocess.run(
        [
            "sudo", "setpriv", f"--reuid={solver_uid}", f"--regid={solver_uid}", "--clear-groups",
            _SYSTEM_PYTHON, "-c", _SOLVER_PROBE, path,
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    lines = [line for line in proc.stdout.strip().splitlines() if line.strip()]
    if not lines:
        return {"euid": None, "ok": False, "error": "no-output", "stderr": proc.stderr[-400:]}
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError:
        return {"euid": None, "ok": False, "error": "bad-json", "raw": lines[-1][:200]}
