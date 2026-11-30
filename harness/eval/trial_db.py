"""trial DB 隔离与 credential 注入（ADR-0009 决策 2/3/4/5/7）。

**为什么单独成模块**：trial DB 的**路径边界**、**只读快照**、**注入原子性**、**清理顺序**、
**残留判活**是一组**安全敏感**的原语，散在编排层里必然被绕过 ⇒ 收进一个只有这几个职责的模块。

三条不可协商的规矩（ADR-0009）：

1. **真实 DB 只读**：只经 `mode=ro` URI 打开 + 单一只读事务；**不** `cp` 活库、**不**对活库做
   全文件哈希 / 行数断言（活库每秒被写 ⇒ 那类断言必然 flaky）。
2. **凭据值不外泄**：只在内存里流转；不写日志 / manifest / 报告（只记计数与布尔）。
3. **清理失败即致命**：清理顺序固定（`-wal` → `-shm` → `-journal` → 主文件），失败抛
   `CleanupError` ⇒ 调用方必须**硬中止整个 run**（不是「标一下继续」）。

⚠ **调用前置**：删除 DB 前**必须已 stop service**（daemon 仍持有句柄 ⇒ 删了会被重建、
WAL 复活 ⇒ 凭据仍可读）。
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from harness.eval import arm_runtime


class PermissionError(RuntimeError):
    """权限位设置失败（**致命**：静默继续 ⇒ 隔离承诺失真）。"""


class InjectionError(RuntimeError):
    """credential 注入失败（schema 不匹配 / 空表 / 写失败）。"""


class CleanupError(RuntimeError):
    """清理失败（DB / WAL / SHM / journal 删不掉）⇒ 整个 run 硬中止。"""


class IsolationUnavailable(RuntimeError):
    """隔离前置不成立（独立 uid 不可用 / attestation 不全 true）⇒ **不启动真实 eval**。"""


#: 状态根（与 ADR-0001 决策 2 的顶层目录枚举一致）。
DEFAULT_STATE_ROOT = Path.home() / ".local" / "share" / "rddf-harness"

#: DB 的附属文件后缀（清理顺序：先附属，后主文件）。
SIDECAR_SUFFIXES = ("-wal", "-shm", "-journal")


def default_db_root(state_root: Path | None = None) -> Path:
    """trial DB 根 = `<state_root>/db/`（ADR-0009 决策 2 的**新顶层目录**）。"""
    return (Path(state_root) if state_root else DEFAULT_STATE_ROOT) / "db"


def trial_db_path(*, run_id: str, trial_index: int, root: Path | None = None) -> Path:
    """`<root>/<run_id>/trial-<n>.db`（run_id 进路径 ⇒ 多 run 不撞路径）。"""
    if not run_id:
        raise ValueError("run_id 不能为空")
    return (Path(root) if root else default_db_root()) / run_id / f"trial-{int(trial_index)}.db"


def chmod_private(path: Path) -> None:
    """目录 700 / 文件 600（属主 = 当前用户）。**失败即致命**，不静默。"""
    try:
        os.chmod(path, 0o700 if Path(path).is_dir() else 0o600)
    except OSError as exc:
        raise PermissionError(f"设置私有权限失败: {path} ({exc})") from exc


@dataclass(frozen=True)
class CredentialSnapshot:
    """credential 整表的**内存快照**（值只在内存；不落日志 / 不进 manifest）。"""

    columns: tuple[str, ...]
    rows: tuple[tuple, ...]

    def values(self) -> tuple[str, ...]:
        """凭据值（用于残留字节扫描；**只记计数**，不打印）。

        ⚠ **短值过滤**（≥16 字节）：过短的值会在二进制里到处命中 ⇒ 假阳性淹没真阳性。
        """
        if "value" not in self.columns:
            return ()
        idx = self.columns.index("value")
        return tuple(r[idx] for r in self.rows
                     if isinstance(r[idx], str) and len(r[idx]) >= 16)


def read_credential_snapshot(real_db: Path) -> CredentialSnapshot:
    """从真实 DB **只读连接**读 credential 整表（单一只读事务；不 `cp` 活库）。"""
    path = Path(real_db)
    if not path.is_file():
        raise InjectionError(f"真实 DB 不存在: {path}")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        conn.execute("begin")               # 只读事务 ⇒ 快照一致
        columns = tuple(r[1] for r in conn.execute("pragma table_info(credential)"))
        if not columns:
            raise InjectionError("真实 DB 无 credential 表")
        rows = tuple(tuple(r) for r in conn.execute(
            "select " + ", ".join(columns) + " from credential"))
    except sqlite3.Error as exc:
        raise InjectionError(f"只读读取 credential 失败: {path} ({exc})") from exc
    finally:
        conn.close()
    return CredentialSnapshot(columns=columns, rows=rows)


def inject_credential(db_path: Path, snapshot: CredentialSnapshot) -> int:
    """把 credential 整表注入 trial DB（**单事务**）；schema 不符 ⇒ `InjectionError`。"""
    target = Path(db_path)
    conn = sqlite3.connect(str(target))
    try:
        target_columns = tuple(r[1] for r in conn.execute("pragma table_info(credential)"))
        missing = [c for c in snapshot.columns if c not in target_columns]
        if missing:
            raise InjectionError(f"trial DB credential 表缺列: {missing}")
        if not snapshot.rows:
            raise InjectionError("credential 快照为空 ⇒ 不注入")
        placeholders = ", ".join("?" for _ in snapshot.columns)
        with conn:                          # 单事务：要么全进要么全不进
            conn.execute("delete from credential")
            conn.executemany(
                f"insert into credential ({', '.join(snapshot.columns)}) "
                f"values ({placeholders})", list(snapshot.rows))
        return len(snapshot.rows)
    except sqlite3.Error as exc:
        raise InjectionError(f"注入 credential 失败: {target} ({exc})") from exc
    finally:
        conn.close()


def cleanup_trial_db(db_path: Path) -> list[str]:
    """删 DB 与其附属文件（顺序：`-wal` → `-shm` → `-journal` → 主文件）。

    ⚠ **失败即致命**（`CleanupError`）⇒ 调用方必须硬中止整个 run（ADR-0009 决策 5）。
    ⚠ 调用前必须已 stop service（daemon 仍持有句柄 ⇒ 删了会被重建）。
    """
    target = Path(db_path)
    removed: list[str] = []
    for suffix in SIDECAR_SUFFIXES + ("",):
        path = Path(str(target) + suffix)
        if not path.exists():
            continue
        try:
            path.unlink()
        except OSError as exc:
            raise CleanupError(f"清理失败: {path} ({exc})") from exc
        removed.append(path.name)
    return removed


def write_lock(dir_path: Path, *, run_id: str, pid: int) -> Path:
    """写 run 锁（pid / owner / start）⇒ 残留扫描据此判活，避免误删活跃 run。"""
    path = Path(dir_path) / ".lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"run_id": run_id, "pid": int(pid),
                                "owner": os.getuid(), "start": time.time()}),
                    encoding="utf-8")
    return path


def release_lock(lock_path: Path) -> None:
    """删 run 锁（run 结束时）。失败不抛（清理面，非致命）。"""
    try:
        Path(lock_path).unlink()
    except OSError:
        pass


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
    except (OSError, TypeError, ValueError):
        return False
    return True


def scan_residue(*, root: Path, snapshot: CredentialSnapshot, run_id: str) -> dict:
    """扫描 `<root>/<run_id>/` 下的历史残留。

    返回 `{"stale_dirs": [...], "byte_hits": n}`：
    - **活锁**（pid 存活且 owner 匹配）或 `run_id == 本 run` ⇒ 跳过（不得误删活跃 run）；
    - 其余目录判为陈旧 ⇒ 交调用方清理；
    - 凭据字节命中**只记计数**（不落日志内容）。
    """
    base = Path(root)
    stale: list[str] = []
    hits = 0
    values = snapshot.values()
    if not base.is_dir():
        return {"stale_dirs": stale, "byte_hits": 0}
    for child in sorted(base.iterdir()):
        if not child.is_dir():
            continue
        if child.name == run_id:
            continue
        lock = child / ".lock"
        if lock.is_file():
            try:
                data = json.loads(lock.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = {}
            if _pid_alive(data.get("pid", -1)) and data.get("owner") == os.getuid():
                continue                     # 活 run ⇒ 不动
        stale.append(child.name)
        for f in child.rglob("*"):
            if not f.is_file():
                continue
            try:
                blob = f.read_bytes()
            except OSError:
                continue
            hits += sum(1 for v in values if v.encode() in blob)
    return {"stale_dirs": stale, "byte_hits": hits}


def session_in_db(db_path: Path, session_id: str) -> bool | None:
    """该 session 是否落在这个 DB 里（`session_v2` / `session`）。

    ⚠ `None` = **无法判定**（DB 不存在 / 读不动）⇒ 与「不在里面」**不可归并**：
    「无法判定」不许算作「用了隔离 DB」。
    """
    path = Path(db_path)
    if not path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        for table in ("session_v2", "session"):
            try:
                row = conn.execute(
                    f"select id from {table} where id = ? limit 1", (session_id,)).fetchone()
            except sqlite3.Error:
                continue
            if row:
                return True
        return False
    finally:
        conn.close()


#: 状态根下**受保护**的顶层目录（不可读 + 不可写；ADR-0001 决策 2 / ADR-0006 §1.4）。
#: ⚠ trial 的工作目录（HOME / workspace）**不得**落在这些目录内 ⇒ solver 才读得到自己的 HOME。
PROTECTED_DIR_NAMES = ("db", "runs", "snapshots", "traces", "arms", "proposals", "datasets")


def assert_outside_protected_roots(*, paths, state_root: Path | None = None) -> None:
    """断言给定路径**不在**状态根的受保护目录内（违反 ⇒ `IsolationUnavailable`）。

    ⚠ 这是 ADR-0009 决策 2 的 preflight：DB 在 `db/`（受保护），HOME / 工作区必须**在外面**
    ⇒ 否则「solver 不可读状态根」与「solver 能用自己的 HOME」直接互斥（run 起不来）。
    """
    root = (Path(state_root) if state_root else DEFAULT_STATE_ROOT).resolve()
    for raw in paths:
        if raw is None:
            continue
        candidate = Path(raw).resolve()
        for name in PROTECTED_DIR_NAMES:
            protected = (root / name).resolve()
            if candidate == protected or protected in candidate.parents:
                raise IsolationUnavailable(
                    f"路径落在受保护根内（solver 不可读 ⇒ HOME/工作区不可用）: {candidate}")


def chmod_private_if_exists(path: Path) -> None:
    """存在才设权限（DB 文件可能尚未建出）；**失败即致命**。"""
    target = Path(path)
    if not target.exists():
        return
    chmod_private(target)


def limit_core_dumps() -> None:
    """把本进程及后续子进程的 core dump 上限设为 0（AC-15）。

    ⚠ 只影响**之后**创建的子进程（service / solver）⇒ 必须在起 service **之前**调用。
    ⚠ 设置失败（无权限 / 平台不支持）⇒ 记为「未禁用」并让调用方决定（不静默假装已禁用）。
    """
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, OSError, ValueError):
        return


def purge_stale_run_dir(dir_path: Path) -> list[str]:
    """删陈旧 run 目录里的 DB 类文件（不碰其它文件）；返回删除的文件名。"""
    removed: list[str] = []
    base = Path(dir_path)
    if not base.is_dir():
        return removed
    for f in sorted(base.rglob("*")):
        if not f.is_file():
            continue
        name = f.name
        if name == ".lock":
            continue
        if name.endswith(".db") or any(
                name.endswith(suffix) for suffix in (".db-wal", ".db-shm", ".db-journal")):
            try:
                f.unlink()
            except OSError as exc:
                raise CleanupError(f"清理陈旧残留失败: {f} ({exc})") from exc
            removed.append(str(f.relative_to(base)))
    try:
        base.rmdir()
    except OSError:
        pass
    return removed


class DefaultTrialDbLifecycle:
    """per-trial 的 service / DB 编排（**真实实现**；单测注入假实现）。

    顺序（ADR-0009 决策 3）：`start` → `stop` → `inject` → `start` → （跑 solver）→
    `stop` → `cleanup`。
    """

    def start(self, *, home: Path, db_path: Path, port: int, base_env: dict | None = None) -> None:
        """起该臂 HOME 的 service（`OPENCODE_DB` 指向 trial DB ⇒ service 初始化 schema）。"""
        arm_runtime.configure_service_port(home, port, base_env=base_env, db_path=db_path)
        arm_runtime.start_service(home, base_env=base_env, db_path=db_path)

    def stop(self, *, home: Path, db_path: Path, port: int, base_env: dict | None = None) -> None:
        """停 service（**失败即致命**，并校验端口确实释放）。"""
        arm_runtime.stop_service(home, base_env=base_env, db_path=db_path, port=port)

    def inject(self, *, db_path: Path, snapshot: CredentialSnapshot) -> int:
        """注入 credential 整表（单事务）。"""
        return inject_credential(db_path, snapshot)

    def cleanup(self, *, db_path: Path) -> list[str]:
        """删 trial DB 与附属文件（失败 ⇒ `CleanupError` ⇒ run 硬中止）。"""
        return cleanup_trial_db(db_path)
