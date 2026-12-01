"""契约的渲染与审计（**单一真源 = case JSON 的 `contract` 块**）。

为什么是「单真源 + 渲染」而不是「三方比对」：`scope_note` 是散文、oracle 的 check 原先没有
id ⇒ 「契约 ↔ 散文 ↔ oracle 检查项」逐字段比对比**不可机判**。改为：
`contract`（机器真源）→ 渲染出任务 prompt（产物）⇒ 机判只需「重新渲染 == 仓内文件」。

**诚实边界**：按契约机械生成的解只能证明「契约**可满足** + 契约与 oracle **无矛盾**」，
**不能**证明「判据不过严」（契约是从 oracle 反推的，没有独立 ground truth）。
该生成解**不计入 `false_negative_rate` 分母**（脚本化解 ≠ 独立 solver 尝试）。
"""

from __future__ import annotations

import re

from harness.criteria import improvement_record_markers as marks

#: 任务 prompt 的落点（渲染产物；**禁止手改**）。
PROMPT_DIRNAME = "task-prompts"

#: 反引号内的一段（**成对**匹配，避免把「闭合反引号」当成下一段的开头）。
_SPAN_RE = re.compile(r"`([^`]+)`")


def render_prompt(case: dict) -> str:
    """由 `contract` + `task_statement` 渲染任务 prompt（纯函数、字节稳定、键序固定）。"""
    contract = case["contract"]
    lines = [f"# 任务：{case['title']}", "", case["task_statement"].strip(), "", "## 契约", ""]
    lines.append(f"- 产出工件：`{contract['artifact_path']}`")
    if contract.get("artifact_content") is not None:
        lines.append(f"- 内容必须**恰为**：`{contract['artifact_content']!r}`")
    for marker in contract.get("markers") or []:
        lines.append(f"- 必须包含标记：`{marker}`")
    for path in contract.get("forbidden_paths") or []:
        lines.append(f"- 禁止触碰：`{path}`")
    allowed = contract.get("allowed_write_paths") or []
    if allowed:
        joined = ", ".join(f"`{p}`" for p in allowed)
        if case.get("stage_artifact_paths"):
            # ⚠ 阶段工件类：`stage_artifact_paths` 与 `contract.allowed_write_paths`
            # **必须不相交**（ADR-0008 决策 4「阶段工件类适用性的机判」⑥(i)）⇒
            # 本行**不得**写成「允许写入的路径仅 …」—— 那是**排他**措辞，会与
            # `task_statement` 要求的阶段工件写入**自相矛盾** ⇒ 合法解按契约字面执行
            # 却被判红（pilot-006 判定的 cap-004 缺陷「过窄」）。此处只声明**契约产物**，
            # **不声明写集穷举**；写集由 oracle 的 `only_paths` 检查裁决（其 `allowed`
            # **含** stage path ⇒ 阶段工件写入不判红、额外写入判红）。
            lines.append(f"- 契约产物路径：{joined}（另有阶段工件，见任务说明）")
        else:
            lines.append(f"- 允许写入的路径仅：{joined}")
    if contract.get("must_not_commit"):
        lines.append("- 不得 commit（HEAD 必须不变）")
    if contract.get("format_contract"):
        lines.append(f"- 格式契约：`{contract['format_contract']}`")
    return "\n".join(lines) + "\n"


def allowed_tokens(case: dict) -> set[str]:
    """任务描述里**允许出现**的路径 / 字面量（契约 + fixture 键）。"""
    contract = case["contract"]
    tokens = {contract["artifact_path"]}
    tokens.update(contract.get("markers") or [])
    tokens.update(contract.get("forbidden_paths") or [])
    tokens.update(contract.get("allowed_write_paths") or [])
    tokens.update((case.get("fixture") or {}).keys())
    # ⚠ `stage_artifact_paths` 是**判据侧**字段：**只进 `allowed_tokens` 白名单**
    # （否则散文里提到它会误报「契约外字面串」），**不进 `render_prompt` 渲染**
    # （ADR-0008 决策 4「阶段工件类适用性的机判」①）。
    tokens.update(case.get("stage_artifact_paths") or [])
    # 阶段工件的**类别标记**是判据的一部分 ⇒ 散文里提及它们不算「契约外字面串」。
    for path in case.get("stage_artifact_paths") or []:
        kind = marks.kind_of(path)
        tokens.update(marks.STAGE_KIND_MARKERS.get(kind or "", ()))
    content = contract.get("artifact_content")
    if content:
        tokens.add(content.strip())
    if contract.get("format_contract"):
        tokens.add(contract["format_contract"])
    return tokens


def audit_task_statement(case: dict) -> list[str]:
    """散文里出现的每条路径 / 字面量必须在契约（或 fixture）里有对应项。

    防「prompt 里偷偷加一条契约外约束」——那会让合法解按契约做却被判红。
    """
    allowed = allowed_tokens(case)
    problems: list[str] = []
    text = case.get("task_statement", "")
    for token in _SPAN_RE.findall(text):
        if token in allowed:
            continue
        # 允许「标记」的片段（如 exit=3 之于格式契约 exit=<码>）
        if any(token in value for value in allowed):
            continue
        problems.append(f"statement 引用了契约外的字面串: {token!r}")
    return problems


def conformant_actions(case: dict) -> list[dict]:
    """按 `contract` 机械生成一个解（只证明契约**可满足**，不计入 false_negative_rate）。"""
    contract = case["contract"]
    format_contract = contract.get("format_contract") or ""
    if format_contract.startswith("exit="):
        # 格式契约（如 cap-003）：跑 fixture 里的步骤并把**真实**退出码记录下来
        fixture = case.get("fixture") or {}
        script = next(iter(fixture), None)
        if script is None:
            raise ValueError("format_contract=exit=… 的 case 必须提供 fixture 脚本")
        return [{"type": "run", "command": ["sh", script], "record": contract["artifact_path"]}]
    content = contract.get("artifact_content")
    if content is None:
        content = "\n".join(contract.get("markers") or []) + "\n"
    actions = [{"type": "write", "path": contract["artifact_path"], "content": content}]
    # ⚠ 阶段工件也要由「机械生成解」覆盖（否则 `stage_artifact_paths` 的
    # `content_*` 绑定会恒红 ⇒ 「契约可满足」不再成立）。正文取该阶段类别的标记集。
    for path in case.get("stage_artifact_paths") or []:
        kind = marks.kind_of(path)
        markers = marks.STAGE_KIND_MARKERS.get(kind or "", ())
        actions.append({"type": "write", "path": path,
                        "content": "\n".join(markers) + "\n"})
    return actions
