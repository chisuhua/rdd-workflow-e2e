"""成本可读性哨兵（ADR-0005 §6）—— trial 与 P0 根 session 的**唯一**判定实现。

`session_v2.cost` 有三种状态：`None`（读不到）、`0.0`（读到了但为零）、`>0`。
`0.0` 单独无法断定语义，必须结合五个 token 字段：

| cost | tokens | 结论 |
|---|---|---|
| `None` | 任意 | 不可读 |
| `>0` | 任意 | 已观测 |
| `0.0` | 五字段全已知且总和 `>0` | **不可读**（provider 未记账） |
| `0.0` | 五字段全已知且总和 `==0` | **真实 0**（未调用模型） |
| `0.0` | 任一字段 `None` | **不可读**（不能断言未调用模型） |

⚠ 缺失的 token **不得当 0**：只看到 `cache_read=0` 而其余为 `None` 时不能推断「未调用模型」。
"""

from __future__ import annotations

TOKEN_KEYS = ("input", "output", "reasoning", "cache_read", "cache_write")


def tokens_known(tokens) -> bool:
    """五个 token 字段**全部**非 None 才为真。"""
    if not isinstance(tokens, dict):
        return False
    return all(tokens.get(key) is not None for key in TOKEN_KEYS)


def total_tokens(tokens) -> int | None:
    """五字段之和；任一缺失 ⇒ `None`（**不猜 0**，也不允许 TypeError）。"""
    if not tokens_known(tokens):
        return None
    return sum(int(tokens[key]) for key in TOKEN_KEYS)


def observed(cost, tokens) -> bool:
    """该条成本读数是否**已观测**（ADR-0005 §6.2(1)）。"""
    if cost is None:
        return False
    if cost > 0:
        return True
    if cost == 0:
        total = total_tokens(tokens)
        return total is not None and total == 0
    return False


def coverage(readings) -> float:
    """`observed / executed`；`executed == 0 ⇒ 0.0`。"""
    values = list(readings)
    if not values:
        return 0.0
    return sum(1 for value in values if value) / len(values)
