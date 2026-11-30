"""`opencode run` 的 solver 适配器（**真跑**；本文件不自动执行）。

⚠ 五条来自实测的硬约束：

1. **必须 `--auto`**：非交互下 `ask` 权限会**真的挂死**（仓内 `test_helper.bash` 有同款注记）。
2. **`--session` 不可信**：它不保证沿用传入 id（实测会生成新的 `ses_<...>`）⇒ `session_id` 必须**回读**，
   来源优先级：NDJSON 首个含 `sessionID` 的事件 → DB 的 `session_v2`。
3. **成本只在 DB**：NDJSON 的 `step_finish.part.cost` 实测**恒 0**（三次），而 DB 的
   `session_v2.cost` 有值、但**异步更新**（先 0、后填充）⇒ 必须**轮询**读。
4. **DB 可隔离**：`OPENCODE_DB=<绝对路径>` 生效 ⇒ service 在该路径建出**自己的** DB，
   session 落该 DB ⇒ 真隔离（ADR-0009 决策 2）。⚠ 该 DB 的 `session_v2.cost` 恒 `0.0`，
   **注入 `credential` 行后成本才可读**（决策 3；实测 7.9302e-05，见
   `.rddf/reviews/p0-gate-db-injection-probe.md`）⇒ 「可读成本」与「真隔离」是两件事。
5. **env 白名单**：继承 `OPENCODE_SERVER_URL` 会让子进程连到**本会话的服务**（实测踩到）⇒
   一律用 `arm_runtime.solver_env` + `assert_no_session_poison`。
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from harness.eval import arm_runtime, budget

#: 仓内**有实测依据**的 flag（`--archived` 等无依据的一律不用）。
BASE_FLAGS = ("--format", "json", "--auto")


def build_argv(*, agent: str, model: str, session: str, prompt: str) -> list[str]:
    """组装 `opencode run` 的参数。⚠ `--session` 只作**隔离标签**，不作 id 来源。"""
    return [
        "opencode", "run", *BASE_FLAGS,
        "--agent", agent,
        "--model", model,
        "--session", session,
        prompt,
    ]


def build_env(*, arm: str, arm_home: Path, base_env: dict | None = None,
              db_path: Path | None = None) -> dict:
    """solver 的环境（白名单 + 凭据显式注入 + 无会话毒化变量）。

    ⚠ `db_path` ⇒ 显式写 `OPENCODE_DB`：成本从**该 DB** 读（trial DB 恒 0 ⇒ 需注入
    `credential` 行；真实 DB 有值但无隔离 —— ADR-0009 决策 2/3）。
    """
    env = arm_runtime.solver_env(arm=arm, home=arm_home, base_env=base_env,
                                 db_path=db_path)
    arm_runtime.assert_no_session_poison(env)
    return env


SESSION_PREFIX = "ses"


def require_session_label(session: str) -> str:
    """⚠ 实测：`--session` **必须是 `ses` 前缀**的 id，否则宿主直接报错退出
    （`Expected a string starting with "ses"`，rc=1，且不产生 session）。"""
    if not session.startswith(SESSION_PREFIX):
        raise ValueError(
            f'--session 必须以 "{SESSION_PREFIX}" 开头（实测：非 ses 前缀被宿主拒绝）: {session!r}'
        )
    return session


def read_session_id(events: list[dict]) -> str | None:
    """从 NDJSON 事件流取真实 session id（首个带 `sessionID` 的事件）。"""
    for event in events:
        sid = event.get("sessionID")
        if sid:
            return str(sid)
    return None


def parse_events(stdout: str) -> list[dict]:
    events = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


#: DB 列 → 返回 dict 的键（顺序固定）。
_TOKEN_COLUMNS = (
    ("input", "tokens_input"),
    ("output", "tokens_output"),
    ("reasoning", "tokens_reasoning"),
    ("cache_read", "tokens_cache_read"),
    ("cache_write", "tokens_cache_write"),
)

_TOKENS_SQL = ", ".join(column for _, column in _TOKEN_COLUMNS)


def read_cost_tokens_from_db(db_path: Path, session_id: str):
    """从 DB **同一行**读 `cost` 与五个 `tokens_*`，返回 `(cost, tokens)`。

    ⚠ `cost` 为 `None` ⇒ 读不到；`0.0` ⇒ 读到了但为零（两者不可归并）。
    ⚠ DB 不存在 / 无该 session ⇒ `(None, None)`（token 也未知，不得当 0）。
    """
    if not Path(db_path).is_file():
        return (None, None)
    try:
        conn = sqlite3.connect(str(db_path))
    except sqlite3.Error:
        return (None, None)
    try:
        for table in ("session_v2", "session"):
            try:
                row = conn.execute(
                    f"select cost, {_TOKENS_SQL} from {table} where id = ? limit 1",
                    (session_id,),
                ).fetchone()
            except sqlite3.Error:
                continue
            if row:
                cost = float(row[0]) if row[0] is not None else None
                tokens = {key: row[i + 1] for i, (key, _) in enumerate(_TOKEN_COLUMNS)}
                return (cost, tokens)
        return (None, None)
    finally:
        conn.close()


def read_cost_from_db(db_path: Path, session_id: str) -> float | None:
    """从 DB 读该 session 的累计 cost。⚠ 读不到 ⇒ `None`（**不猜 0**）。"""
    if not Path(db_path).is_file():
        return None
    try:
        conn = sqlite3.connect(str(db_path))
    except sqlite3.Error:
        return None
    try:
        for table in ("session_v2", "session"):
            try:
                row = conn.execute(
                    f"select cost from {table} where id = ? limit 1", (session_id,)
                ).fetchone()
            except sqlite3.Error:
                continue
            if row and row[0] is not None:
                return float(row[0])
        return None
    finally:
        conn.close()


def find_db_path(data_home: Path | None = None) -> Path:
    """定位 opencode 的 DB（用于**读**成本；⚠ 不是用来隔离的）。"""
    base = Path(data_home) if data_home else Path.home() / ".local" / "share" / "opencode"
    for name in ("opencode.db", "opencode-local.db"):
        candidate = base / name
        if candidate.is_file():
            return candidate
    return base / "opencode.db"


def run(
    *,
    arm: str,
    arm_home: Path,
    workspace: Path,
    model: str,
    session: str,
    prompt: str,
    db_path: Path | None = None,
    timeout: int = budget.DEFAULT_TIMEOUT_SECONDS,
    base_env: dict | None = None,
    agent: str | None = None,
) -> dict:
    """跑一次真 solver。返回 `{returncode, timeout, events, session_id, cost, tokens}`。

    ⚠ 成本为 `None` ⇒ 读不到（调用方**不得**当 0）；`tokens` 与 `cost` 同一次读取产生。
    """
    require_session_label(session)
    argv = build_argv(agent=agent or ("w0" if arm == "W0" else "build"),
                      model=model, session=session, prompt=prompt)
    env = build_env(arm=arm, arm_home=arm_home, base_env=base_env, db_path=db_path)
    timed_out = False
    try:
        proc = subprocess.run(argv, cwd=str(workspace), env=env, capture_output=True,
                              text=True, timeout=timeout)
        stdout, returncode = proc.stdout, proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        returncode = None

    events = parse_events(stdout)
    session_id = read_session_id(events)

    cost, tokens = None, None
    if session_id:
        db = db_path or find_db_path()
        cost, tokens = budget.poll_reading(
            lambda: read_cost_tokens_from_db(db, session_id)
        )
    return {
        "returncode": returncode,
        "timeout": timed_out,
        "events": events,
        "session_id": session_id,
        "cost": cost,
        "tokens": tokens,
    }
