"""窗口状态文件（ADR-0005 §4 ②；design D-4）：让「较上一窗口 Top 3 退化」成为可复算产物。

此前不可勾的根因：`metrics.py:316` 的 `window` 只是**数据窗口**（由 session 时间戳导出），
全仓 Top 3 零实现。本模块定义 schema（仓内）+ 纯函数比较；产物落
`<state_root>/runs/window-state.json`——**不新增第八个顶层目录**（ADR-0001 决策 2 穷举），
落点歧义已登记 known-gaps #26 待 architect 裁。

退化规则（写死可复算）：当前窗口 Top 3 的每个 key，`count > prev.count`（缺 key ⇒ 0）
⇒ 该 key 退化；无前窗 ⇒ `degraded=None`（**不可判 ≠ 无退化**）。
Top 序与 `metrics.py:310` 的 `top()` 一致：`(-count, key)`。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

SCHEMA_VERSION = 1
MAX_WINDOWS = 8
TOP_N = 3


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def update(path: Path, *, window_id: str, run_dir: str, metrics_sha: str,
           metrics: dict, now: str) -> dict:
    """写入一个窗口条目（原子替换；滚动丢最旧 `MAX_WINDOWS` 之外）。"""
    p = Path(path)
    state = load(p) if p.exists() else {"schema_version": SCHEMA_VERSION, "windows": {}}
    counts = {e["key"]: e["count"] for e in metrics.get("failure_modes", [])}
    state["windows"][window_id] = {
        "window_id": window_id,
        "run_dir": run_dir,
        "metrics_sha": metrics_sha,
        "at": now,
        "failure_counts": counts,
    }
    while len(state["windows"]) > MAX_WINDOWS:
        del state["windows"][min(state["windows"])]
    tmp = p.with_name(p.name + ".tmp")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    os.replace(tmp, p)
    return state


def compare_window(state: dict, window_id: str) -> dict:
    windows = state["windows"]
    ordered = sorted(windows)
    idx = ordered.index(window_id)
    current = windows[window_id]["failure_counts"]
    if idx == 0:
        return {"degraded": None, "items": []}
    prev = windows[ordered[idx - 1]]["failure_counts"]
    top3 = sorted(current.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_N]
    items = [{"key": k, "count": c, "prev_count": prev.get(k, 0)}
             for k, c in top3 if c > prev.get(k, 0)]
    return {"degraded": bool(items), "items": items}


def recompute(path: Path) -> dict:
    """纯投影：从 state 文件重算全部窗口的退化结论（同输入必同输出）。"""
    state = load(Path(path))
    return {wid: compare_window(state, wid) for wid in sorted(state["windows"])}
