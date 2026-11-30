"""预算熔断（**三件套**，不是单一美元上限）与 trial 失败分类。

⚠ 为什么不是单一美元上限：**成本在 trial 结束后才可读**（且实测是**异步**更新的 ——
session 行先写 `cost=0`，随后才被填充）⇒ 美元上限只能是**事后检测器**，不是刹车。

| 件 | 作用 |
|---|---|
| **前置闸门** | 启动下一 trial 前查「累计已花 + 下一 trial 的预留」≥ 总上限 ⇒ 不启动 + `partial` |
| **墙钟** | trial 的 subprocess timeout（600–900s）。实测一次真实委托 >600s 不自愈 |
| **后置判定** | trial 结束后：超 per-trial 上限 ⇒ 该 trial `budget_exceeded`（**不单独构成 run 级 `partial`**；run 级 `partial` 只看试次/墙钟截断，ADR-0005 §6.2(4)） |

⚠ 单 trial 的**真实止损靠墙钟与 `--auto`**，不是靠美元上限。
"""

from __future__ import annotations

#: 失败分类（四类；`solver_timeout` 是新增的）。
FAILURE_KINDS = frozenset({
    "solver_error",       # 非零退出 / 无法解析
    "solver_timeout",     # 墙钟超时
    "budget_exceeded",    # 超预算
    "isolation_violation",  # 隔离断言失败（preflight / 探针）
})

#: trial 的墙钟上限（秒）。600–900s 区间；取 900 给 model-fallback 的冷却留余量。
DEFAULT_TIMEOUT_SECONDS = 900


def may_start(*, spent: float, cap: float, reserve: float = 0.0) -> bool:
    """前置闸门：累计已花 + 下一 trial 的预留 ≥ 总上限 ⇒ 不启动。"""
    return (spent + reserve) < cap


def after_trial(*, spent: float, per_cap: float, trial_cost: float | None) -> dict:
    """后置判定。返回 `{partial, reason}`。

    ⚠ 这里的 `partial=True` 是 **trial 级预算越限信号**（调用方把该 trial 标
    `budget_exceeded`），**不是 run 级 `partial`** —— 后者由 `dual_path_run` 按
    「试次/墙钟截断」公式计算（ADR-0005 §6.2(4)）。
    ⚠ `trial_cost is None` ⇒ 成本**不可读**（不得当 0）：标 `cost_unavailable`，
    但**不**据此判越限（否则读不到成本就全废）。
    """
    if trial_cost is None:
        return {"partial": False, "reason": "cost_unavailable"}
    if trial_cost > per_cap:
        return {"partial": True, "reason": f"per-trial 超限: {trial_cost:.6f} > {per_cap:.6f}"}
    if spent > per_cap * 3:   # 累计异常的兜底（防单 trial 静默重试）
        return {"partial": True, "reason": f"累计异常: {spent:.6f}"}
    return {"partial": False, "reason": ""}


def classify(*, returncode: int | None = None, timeout: bool = False,
             preflight_failed: bool = False, over_budget: bool = False) -> str:
    """失败分类（优先级从硬到软）。"""
    if timeout:
        return "solver_timeout"
    if preflight_failed:
        return "isolation_violation"
    if over_budget:
        return "budget_exceeded"
    return "solver_error"


def poll_reading(read_once, *, attempts: int = 10, delay: float = 3.0,
                 sleep=None, ready=None):
    """轮询读取 `(value, payload)`，直到 `ready(value)` 为真或次数用尽。

    ⚠ **用尽时返回最后一次读到的原始对**（不把 `0.0` 归并成 `None`）——
    `0.0` 是「读到了但为零」，`None` 是「读不到」，两者必须可区分（ADR-0005 §6）。
    """
    import time as _time

    wait = sleep or _time.sleep
    is_ready = ready or bool
    last = (None, None)
    for _ in range(attempts):
        last = read_once()
        if is_ready(last[0]):
            return last
        wait(delay)
    return last


def read_cost_polling(read_once, *, attempts: int = 10, delay: float = 3.0,
                      sleep=None) -> float | None:
    """轮询读成本（⚠ 实测 cost 异步更新：session 行先 0、后填充）。

    `read_once()` 返回当前累计 cost（`None` / `0` 都可能是「还没更新」）。
    ⇒ 轮询直到拿到 **> 0** 的值；次数用尽 ⇒ 返回**最后一次原始值**
    （`0.0` = 读到了但仍为零，`None` = 读不到）。
    """
    value, _ = poll_reading(lambda: (read_once(), None), attempts=attempts,
                            delay=delay, sleep=sleep)
    return None if value is None else float(value)
