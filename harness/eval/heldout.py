"""held-out 根与审计记录白名单（ADR-0003 决策 5/6；design D-1）。

放置 = 状态根 `datasets/held-out/`：
- 不入 git ⇒ RSI 提案回路（读仓）对内容不可见；
- 不新增第八个顶层目录（ADR-0001 决策 2 穷举七目录，`datasets/` 已是成员）；
- 不落 `harness/criteria/**`（P1 前缀①）。
审计记录（入 git 的 `harness/eval/audits/pilot-*.json`）对 held-out 的引用走字段白名单。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

#: 内容性键：held-out 审计记录里出现即泄露题面/判据（白名单的补集侧实现——
#: 记录里其余键自由，出现这些键即违规；正向白名单会拦 B 期新增的合法元数据）。
CONTENT_KEYS = frozenset({
    "task_statement", "oracle", "fixture", "prompt", "mutations",
    "reference_solution", "alternative_solution",
})

_SHA_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def state_root() -> Path:
    """运行数据区（与 `harness/run.py` / `trial_db.py` 同一锚点；测试可注入）。"""
    return Path(os.environ.get(
        "HARNESS_STATE_ROOT", str(Path.home() / ".local" / "share" / "rddf-harness"))).expanduser()


def held_out_root() -> Path:
    return state_root() / "datasets" / "held-out"


#: 不导出模块级路径快照（env 注入后快照会失真）——一律经 `held_out_root()` 取现值。


def audit_record_violations(record: dict) -> list[str]:
    """审计记录对 held-out 的泄露检查（**按键与文本**，不 grep 源码；ADR-0003:87）。

    返回违规清单（空 = 干净）。两类违规：
    1. 内容键泄露（`task_statement` / `oracle` / …出现在任何层级）；
    2. held-out 根路径文本泄露（绝对路径入 git = 暴露存在性与位置）。
    `held_out: true` 的记录必须以 `case_ref = "sha256:<hex>"` 引用 case，否则违规。
    """
    root_text = str(held_out_root())
    violations: list[str] = []
    stack: list = [record]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if key in CONTENT_KEYS:
                    violations.append(f"内容键泄露: {key}")
                stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, str) and root_text in node:
            violations.append(f"根路径文本泄露: {node[:40]}")
    if record.get("held_out") is True:
        ref = record.get("case_ref", "")
        if not (isinstance(ref, str) and _SHA_RE.match(ref)):
            violations.append(f"held_out 记录须以 case_ref=sha256:<hex> 引用，现为: {ref!r}")
    # 路径文本泄露也要扫 dict 的键（如 "path": "<root>/cap-x.json" 的**值**已被上面覆盖）
    return sorted(set(violations))
