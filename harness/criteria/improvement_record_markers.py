"""阶段工件的**类别标记**与**阶段序映射**读取（判据面，唯一定义处）。

`gate_discipline` / `improvement_record` 两个子项共用本模块 —— **不得**在别处再定义
一份段标记或阶段序（ADR-0008 决策 4「阶段工件类子项的归一与实现要求」）。

⚠ 阶段序方向按**实际流程**：`improvement`（planner 起草）→ `proposal`（builder P0 生成）
→ `plan`（builder P1 生成）。写成 `proposal → plan → improvement` 是错的。
"""

from __future__ import annotations

import json
from pathlib import Path

#: 改进记录的 5 段标记（`improvement_record` 子项判据）。
SECTION_MARKERS: tuple[str, ...] = (
    "## Why",
    "## What Changes",
    "## Acceptance",
    "## Capabilities",
    "## Impact",
)

#: 阶段工件的**类别标记**（`gate_discipline` 子项判据）：
#: 每个阶段类别至少须含这些标记，否则「产出存在但内容不是该阶段的产物」。
STAGE_KIND_MARKERS: dict[str, tuple[str, ...]] = {
    "improvement": SECTION_MARKERS,
    "proposal": ("## Why", "## What Changes"),
    "plan": ("### Task",),
}

_MAP_PATH = Path(__file__).with_name("stage_gate_map.json")


def gate_map() -> dict:
    """读取阶段序映射（**唯一真源**）。"""
    return json.loads(_MAP_PATH.read_text(encoding="utf-8"))


def prefixes() -> dict[str, str]:
    return dict(gate_map()["prefixes"])


def kind_of(path: str) -> str | None:
    """按前缀判定该路径属于哪个阶段类别（无法判定 ⇒ `None`）。"""
    for kind, prefix in prefixes().items():
        if path.startswith(prefix):
            return kind
    return None


def x_of(path: str) -> str | None:
    """按前缀提取 `<x>`（change 名 / 工件名）。

    ⚠ 两种形态：目录式（`openspec/changes/<x>/proposal.md` ⇒ 首段）与文件式
    （`.rddf/improvements/<x>.md` ⇒ 去 `.md` 后缀）。两者必须**同一字符串**。
    """
    for kind, prefix in prefixes().items():
        if path.startswith(prefix):
            rest = path[len(prefix):]
            head = rest.split("/", 1)[0]
            return head[:-3] if head.endswith(".md") else head
    return None


def required_preceding(kind: str) -> tuple[str, ...]:
    """该类别**必须同时声明**的前置类别链（按 edges 反向传递闭包）。"""
    edges = gate_map()["edges"]
    out: list[str] = []
    frontier = [kind]
    while frontier:
        cur = frontier.pop()
        for edge in edges:
            if edge["to"] == cur and edge["from"] not in out:
                out.append(edge["from"])
                frontier.append(edge["from"])
    return tuple(out)
