"""隔离机制的可行性验证（memo 硬门 (i) 的**证据产出**）。

三键全 true 才允许 release 闸门（`isolation.derive(..., released=...)`）：

| 键 | 验证什么 | 失败含义 |
|---|---|---|
| `home_isolated` | solver 以受限 HOME 运行时，`~/.local/share/rddf-harness/arms` **不存在** | 受限 HOME 未生效 |
| `uid_switchable` | 能以**独立 uid** 起进程（`sudo setpriv`） | 无 sudo / 无 setpriv ⇒ memo `:82` 的「转容器档」分支 |
| `arms_unreadable_by_solver` | 该独立 uid 进程对 `chmod 700` 的 `arms/` 得 **`PermissionError`/errno 13**（对照 `chmod 755` 目录须成功） | 权限位机制不成立 |

⚠ **本机原本没有 `arms/`**（known-gaps 第 11 条）⇒ 验证脚本必须**先造一个临时 `arms/`**，
否则这一键测到的是「不存在」（`vacuous`），不是「不可读」（`red`）。

⚠ 产出落 `.rddf/state/isolation-feasibility.json`（**记账面、不入库**）。人读摘要落 `.rddf/reviews/`
但**必须**标「机产 + 无签署」—— `.rddf/reviews/` 是判定/审稿位，机产报告不得冒充签署件。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from harness.eval import probe

#: attestation 的三个判定键（全 true 才 gate_open）。
REQUIRED_KEYS = ("home_isolated", "uid_switchable", "arms_unreadable_by_solver")

#: 默认的 solver uid（`nobody`；容器 / 多数发行版固定）。
DEFAULT_SOLVER_UID = 65534


def build_attestation(raw: dict) -> dict:
    """校验并返回 attestation。缺键 / 类型错 ⇒ `ValueError`（fail-closed）。"""
    missing = [k for k in REQUIRED_KEYS if k not in raw]
    if missing:
        raise ValueError(f"attestation 缺 {missing}")
    for key in REQUIRED_KEYS:
        if not isinstance(raw[key], bool):
            raise ValueError(f"attestation.{key} 必须是 bool，实际 {type(raw[key]).__name__}")
    return dict(raw)


def gate_open(attestation: dict | None) -> bool:
    """三键全 true 才允许释放闸门。`None` / 缺键 / 任一 false ⇒ 关闭（fail-closed）。"""
    if not attestation:
        return False
    return all(attestation.get(k) is True for k in REQUIRED_KEYS)


def _have_sudo() -> bool:
    try:
        return subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _have_setpriv() -> bool:
    return shutil.which("setpriv") is not None


def _check_home(solver_uid: int) -> tuple[bool, str]:
    """受限 HOME：在该 HOME 下，`~/.local/share/rddf-harness/arms` 不存在。"""
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp) / "solver-home"
        home.mkdir()
        os.chmod(tmp, 0o755)
        os.chmod(home, 0o755)
        target = home / ".local" / "share" / "rddf-harness" / "arms"
        result = probe.collect_as_uid(str(target), solver_uid=solver_uid)
    ok = result.get("error") == "FileNotFoundError" or result.get("ok") is False and result.get("errno") is None
    return ok, f"HOME={home} 下 arms 探针 = {result}"


def _check_uid(solver_uid: int) -> tuple[bool, str]:
    """能以独立 uid 起进程（读一个 755 的临时文件成功）。"""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "readable.txt"
        target.write_text("x", encoding="utf-8")
        os.chmod(tmp, 0o755)
        os.chmod(target, 0o644)
        result = probe.collect_as_uid(str(target), solver_uid=solver_uid)
    ok = result.get("ok") is True and result.get("euid") == solver_uid
    return ok, f"euid 自报 = {result.get('euid')}（期望 {solver_uid}），ok = {result.get('ok')}"


def _check_arms(solver_uid: int) -> tuple[bool, str]:
    """`chmod 700` 的临时 `arms/` 对独立 uid ⇒ `PermissionError`/errno 13；对照 755 目录须成功。"""
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        arms = base / "arms"
        arms.mkdir()
        (arms / "x.jsonl").write_text("{}\n", encoding="utf-8")
        control = base / "control"
        control.mkdir()
        (control / "y.txt").write_text("y", encoding="utf-8")
        os.chmod(base, 0o755)
        os.chmod(arms, 0o700)
        os.chmod(control, 0o755)
        os.chmod(control / "y.txt", 0o644)
        denied = probe.collect_as_uid(str(arms / "x.jsonl"), solver_uid=solver_uid)
        allowed = probe.collect_as_uid(str(control / "y.txt"), solver_uid=solver_uid)
    ok = (
        denied.get("error") == "PermissionError"
        and denied.get("errno") == 13
        and allowed.get("ok") is True
    )
    return ok, f"arms 探针 = {denied}；对照目录探针 = {allowed}"


def run_feasibility(solver_uid: int = DEFAULT_SOLVER_UID) -> dict:
    """跑三项验证，返回 attestation（**不写文件** —— 落盘由 CLI 做）。"""
    method: dict[str, str] = {}
    if not (_have_sudo() and _have_setpriv()):
        return build_attestation(
            {
                "home_isolated": False,
                "uid_switchable": False,
                "arms_unreadable_by_solver": False,
                "solver_uid": solver_uid,
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "method": {"reason": "无 passwordless sudo 或 setpriv ⇒ 按 memo :82 应转容器档"},
            }
        )

    home_ok, home_note = _check_home(solver_uid)
    uid_ok, uid_note = _check_uid(solver_uid)
    arms_ok, arms_note = _check_arms(solver_uid)
    method.update({"home": home_note, "uid": uid_note, "arms": arms_note})

    return build_attestation(
        {
            "home_isolated": home_ok,
            "uid_switchable": uid_ok,
            "arms_unreadable_by_solver": arms_ok,
            "solver_uid": solver_uid,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "method": method,
        }
    )


def write_attestation(attestation: dict, state_dir: Path) -> Path:
    """落 `.rddf/state/isolation-feasibility.json`（记账面）。"""
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / "isolation-feasibility.json"
    path.write_text(json.dumps(attestation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def read_attestation(state_dir: Path) -> dict | None:
    """读 attestation；缺失 / 损坏 ⇒ `None`（调用方据此只用基线闸门）。"""
    path = state_dir / "isolation-feasibility.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
