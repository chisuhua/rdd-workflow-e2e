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
    """运行数据区（默认路径与 `harness/run.py` / `trial_db.py` 一致；⚠ 那两处不读本
    环境变量——它们用各自的字面默认值，本模块与 nightly/window 链路支持测试注入）。"""
    return Path(os.environ.get(
        "HARNESS_STATE_ROOT", str(Path.home() / ".local" / "share" / "rddf-harness"))).expanduser()


def held_out_root() -> Path:
    return state_root() / "datasets" / "held-out"


#: 相对形态（D-1：审计记录不得出现 `datasets/held-out/**` 的路径明细——相对写法同为泄露）。
RELATIVE_FORMS = ("datasets/held-out", "datasets/held_out")


def audit_record_violations(record: dict) -> list[str]:
    """审计记录对 held-out 的泄露检查（**按键与文本**，不 grep 源码；ADR-0003:87）。

    违规类型：
    1. 内容键泄露（`task_statement` / `oracle` / …出现在任何层级）；
    2. 根路径文本泄露——绝对路径**与相对形态 `datasets/held-out`** 都扫（值与键）；
    3. 任何带 `held_out: true` 的记录（含嵌套）必须以 `case_ref = "sha256:<hex>"` 引用 case。
    """
    root_text = str(held_out_root())
    violations: list[str] = []
    stack: list = [record]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if node.get("held_out") is True:
                ref = node.get("case_ref", "")
                if not (isinstance(ref, str) and _SHA_RE.match(ref)):
                    violations.append(f"held_out 记录须以 case_ref=sha256:<hex> 引用，现为: {ref!r}")
            for key, value in node.items():
                if key in CONTENT_KEYS:
                    violations.append(f"内容键泄露: {key}")
                if isinstance(key, str) and (root_text in key or any(f in key for f in RELATIVE_FORMS)):
                    violations.append(f"根路径文本泄露(键): {key[:40]}")
                stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, str) and (root_text in node or any(f in node for f in RELATIVE_FORMS)):
            violations.append(f"根路径文本泄露: {node[:40]}")
    return sorted(set(violations))
