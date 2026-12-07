"""缺陷回收与分诊（双采集面）。

- 错误面：复用 `harness.metrics.compute()` 的 `failure_modes`（`state.error`）。
- exit 面：只读同一 SQLite 的 shell 调用，取 `metadata.exit != 0` 且命令命中
  rdd-workflow 的；`state.error` 为空的产品脚本失败只在这里可见。
- 分类是纯函数 + JSON 规则表（`defect_triage_rules.json`），一级锚是
  `state.error.type` / 输出签名，message 只做二级。
- 采集非空自检 fail-closed：空 DB / 无 parts ⇒ blocked，不报「0 缺陷」。

口径（ADR-0005 / known-gaps #30）：
- 快照口径可复算（`--snapshot-window` 标 `reproducible: true`）；
- live 只读口径不可复算（默认 `false`），只能作排序输入；
- 两个采集面的分母分别记录，不混写。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .metrics import _normalize_error, compute  # 复用同一归一化口径，避免两侧漂移
from .trace import scrub

CLASSES = ("design_behavior", "environment", "product_defect", "agent_misuse", "unknown")
OWNERS = ("本仓", "rdd-workflow", "opencode", "—")
FIX_SURFACES = ("prompt", "tool_schema", "rule", "none")
MATCH_KEYS = ("source", "tool", "error_type", "message_contains", "command_contains", "signature")
RULE_KEYS = ("rule_id", "match", "class", "owner", "fix_surface", "requires_approval")
TOP_KEYS = (
    "rules_version",
    "stale_days",
    "unknown_review_threshold",
    "recent_window_days",
    "rules",
)
DEFAULT_RECENT_WINDOW_DAYS = 14
DEFAULT_RULES_PATH = Path(__file__).with_name("defect_triage_rules.json")
DEFAULT_TOP_N = 20
DEFAULT_LOW_TOP = 10

# 只认「实际调用 rdd-workflow 代码」。排除 .rddf 状态目录与项目名 rdd-workflow-e2e
# （实测：宽匹配会把项目路径全命中，产生上千条误报）。
_RDD_COMMAND = re.compile(
    r"(?:(?<!\.)\brddf\s|(?<!\.)\brddf$|/\.agents/skills/"
    r"|(?:^|[\s;&|(])(?:\./)?skills/(?:rdd-|_lib/)"
    r"|session_export\.py|(?:^|[\s;&|(/])archive\.sh|run_verification\.sh"
    r"|rdd-(?:arch|planner|builder|verifier|quick|session|workflow)(?!-e2e))",
    re.I,
)
# 代理自身写崩的临时脚本（不是产品缺陷）。只看 Traceback 首帧。
_AGENT_SCRATCH = re.compile(r'File\s+"(<stdin>|<string>|/tmp/opencode/)', re.I)
_ERROR_TYPE = re.compile(r'"type"\s*:\s*"([^"]+)"')
_EXIT_PREFILTER = (
    "rddf ",
    'rddf"',
    "skills/rdd-",
    "skills/_lib/",
    "session_export",
    "archive.sh",
    "run_verification",
)
_SIGNATURES = (
    ("traceback", re.compile(r"Traceback \(most recent call last\)")),
    ("module_error", re.compile(r"ModuleNotFoundError|ImportError|Cannot find module")),
    ("usage_error", re.compile(r"unrecognized arguments|invalid choice|No such option|unknown option|usage:")),
    ("command_not_found", re.compile(r"command not found|not found: ")),
    ("assertion", re.compile(r"AssertionError|assert.*failed|Expected|Received")),
    ("permission", re.compile(r"Permission denied|EACCES|errno 13")),
)


class RulesError(ValueError):
    """规则表不合法（闭集越界 / 未知键 / 版本缺失）。"""


@dataclass(frozen=True)
class RuleHit:
    rule_id: str
    cls: str
    owner: str
    fix_surface: str
    requires_approval: bool


def load_rules(path: str | Path | None = None) -> dict[str, Any]:
    """加载并校验规则表（fail-closed：未知键 / 闭集越界即拒绝）。"""
    rules_path = Path(path) if path else DEFAULT_RULES_PATH
    try:
        data = json.loads(rules_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RulesError(f"规则表不存在: {rules_path}") from exc
    except json.JSONDecodeError as exc:
        raise RulesError(f"规则表不是合法 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RulesError("规则表顶层必须是对象")
    unknown = set(data) - set(TOP_KEYS)
    if unknown:
        raise RulesError(f"规则表含未知顶层键: {sorted(unknown)}")

    version = data.get("rules_version")
    if not isinstance(version, str) or not version.strip():
        raise RulesError("rules_version 必须是非空字符串")
    stale_days = data.get("stale_days", 7)
    if not isinstance(stale_days, int) or stale_days < 0:
        raise RulesError("stale_days 必须是非负整数")
    threshold = data.get("unknown_review_threshold", 0.2)
    if not isinstance(threshold, (int, float)) or not (0 <= threshold <= 1):
        raise RulesError("unknown_review_threshold 必须在 [0, 1]")
    recent_days = data.get("recent_window_days", DEFAULT_RECENT_WINDOW_DAYS)
    if not isinstance(recent_days, int) or isinstance(recent_days, bool) or recent_days < 0:
        raise RulesError("recent_window_days 必须是非负整数")

    rules = data.get("rules")
    if not isinstance(rules, list) or not rules:
        raise RulesError("rules 必须是非空数组")
    seen: set[str] = set()
    for rule in rules:
        if not isinstance(rule, dict):
            raise RulesError(f"规则必须是对象: {rule!r}")
        extra = set(rule) - set(RULE_KEYS)
        if extra:
            raise RulesError(f"规则含未知键 {sorted(extra)}: {rule.get('rule_id')!r}")
        rid = rule.get("rule_id")
        if not isinstance(rid, str) or not rid.strip():
            raise RulesError("rule_id 必须是非空字符串")
        if rid in seen:
            raise RulesError(f"rule_id 重复: {rid}")
        seen.add(rid)
        if rule.get("class") not in CLASSES:
            raise RulesError(f"class 越界: {rule.get('class')!r} (rule {rid})")
        if rule.get("owner") not in OWNERS:
            raise RulesError(f"owner 越界: {rule.get('owner')!r} (rule {rid})")
        if rule.get("fix_surface") not in FIX_SURFACES:
            raise RulesError(f"fix_surface 越界: {rule.get('fix_surface')!r} (rule {rid})")
        if not isinstance(rule.get("requires_approval", False), bool):
            raise RulesError(f"requires_approval 必须是布尔 (rule {rid})")
        match = rule.get("match")
        if not isinstance(match, dict):
            raise RulesError(f"match 必须是对象 (rule {rid})")
        unknown_match = set(match) - set(MATCH_KEYS)
        if unknown_match:
            raise RulesError(f"match 含未知键 {sorted(unknown_match)} (rule {rid})")
        if match.get("source", "any") not in ("error", "exit", "any"):
            raise RulesError(f"match.source 越界 (rule {rid})")
        for key in ("tool", "error_type", "signature"):
            if key in match and not isinstance(match[key], str):
                raise RulesError(f"match.{key} 必须是字符串 (rule {rid})")
        for key in ("message_contains", "command_contains"):
            if key in match:
                if not isinstance(match[key], list) or not all(isinstance(x, str) for x in match[key]):
                    raise RulesError(f"match.{key} 必须是字符串数组 (rule {rid})")

    normalized = {
        "rules_version": version,
        "stale_days": stale_days,
        "unknown_review_threshold": float(threshold),
        "recent_window_days": recent_days,
        "rules": rules,
    }
    return normalized


def _norm(text: Any) -> str:
    return " ".join(str(text).lower().split())


def _hit(rule: dict[str, Any]) -> RuleHit:
    return RuleHit(
        rule_id=rule["rule_id"],
        cls=rule["class"],
        owner=rule["owner"],
        fix_surface=rule["fix_surface"],
        requires_approval=bool(rule.get("requires_approval", False)),
    )


def _unknown(source: str) -> RuleHit:
    return RuleHit(f"fallback.unknown.{source}", "unknown", "—", "none", False)


def _match_rule(
    rule: dict[str, Any],
    *,
    source: str,
    tool: str,
    error_type: str,
    message: str,
    command: str,
    signature: str,
) -> bool:
    match = rule.get("match") or {}
    if match.get("source", "any") not in ("any", source):
        return False
    if "tool" in match and _norm(match["tool"]) != _norm(tool):
        return False
    if "error_type" in match and match["error_type"] != error_type:
        return False
    if "signature" in match and match["signature"] != signature:
        return False
    if "message_contains" in match:
        hay = _norm(message)
        if not any(_norm(x) in hay for x in match["message_contains"]):
            return False
    if "command_contains" in match:
        hay = _norm(command)
        if not any(_norm(x) in hay for x in match["command_contains"]):
            return False
    return True


def classify_error(rules: dict[str, Any], tool: str, error_type: str, message: str) -> RuleHit:
    """错误面分类：一级锚 = error_type，message 只做二级。"""
    for rule in rules["rules"]:
        if _match_rule(
            rule,
            source="error",
            tool=tool,
            error_type=error_type,
            message=message,
            command="",
            signature="",
        ):
            return _hit(rule)
    return _unknown("error")


# 治理面 v2.102 起的可行动诊断带**机读分类前缀**（`commit-gate[<class>]: …`）
_ACTIONABLE_PREFIX = re.compile(r"commit-gate\[([a-z][a-z0-9:_-]*)\]")
# 旧的「必须单独成段」文案（DF-007 的目标形态）：无前缀 ⇒ agent 拿不到出路 ⇒ 只能重试
_LEGACY_COMPOUND = "单独成段"

# DF-009（治理面 `lib/commit-gate.ts::checkCommitForm` 的短选项簇扫描逐字符盲扫）：
#   误拒文案形如「提交形态 `-i`（含簇写法 `-mfix: one`）」—— **点名的闭口字母在带值短选项之后**
#   ⇒ 按 git 语义（从左到右、遇带值选项即止）该字母是**值**、不是标志 ⇒ **必是误拒**。
#   真闭口形态（如 `-a` / `-am`）里闭口字母在**带值选项之前**或**簇内无带值选项** ⇒ 不匹配本式。
_DF009_CLOSED_LETTER = re.compile(r"提交形态 `-[a-z]`（含簇写法 `-[a-zA-Z]")
#: `git commit` 的**带值短选项**（DF-009 判定用；必带值 `m/F/c/C/t` + 可选值只认紧贴 `u/S`）
_DF009_VALUE_SHORT = set("mFctSu")


def _is_df009_misreject(message: str) -> bool:
    """该拒绝消息**是否** DF-009 误拒形态（误拒方向 = fail-closed 过头，不是洞）。

    判据（纯文案，可机判）：闭口字母出现在**带值短选项之后** ⇒ 按 git 语义它不可能是标志。
    """
    text = str(message or "")
    m = _DF009_CLOSED_LETTER.search(text)
    if not m:
        return False
    # 取「含簇写法 `-X…」」里的首字母 ⇒ 若它是带值短选项 ⇒ 闭口字母必在被吞的值里
    cluster = re.search(r"含簇写法 `(-[^`]*)`", text)
    if not cluster:
        return False
    letters = cluster.group(1)[1:]  # 去掉开头的 `-`
    if not letters:
        return False
    return letters[0] in _DF009_VALUE_SHORT


def message_variant(message: str) -> str:
    """拒绝消息的**形态变体**（附加维度；**不改**规则分类与计数口径）。

    - `actionable:<class>`：治理面 v2.102 起的可行动诊断（带机读前缀）
    - `legacy-compound`：含「单独成段」但**无**机读前缀 ⇒ **DF-007 的目标形态**（旧文案、无出路）
    - `misreject:df009-closed-form`：闭口字母出现在**带值短选项之后** ⇒ **DF-009 的误拒形态**
      （治理面 v2.104 已修；此处保留标注 ⇒ 若再出现即为**复发**）
    - `other-commit-gate`：含 `commit-gate` 但既无前缀也无「单独成段」
      （解释器闭口 / 命令替换 / 不可解析 / fail-closed 等其它闭口文案）
    - `""`：与 commit-gate 无关（不参与该维度）

    ⚠ **为什么不另立规则**：把旧/新形态拆成两条规则会让旧形态的计数「因为规则被拆」而归零
    ⇒ 拿掉温度计说退烧（跨仓闭环 SOP §1）。变体是**同一条规则下的附加标注** ⇒ 计数口径连续。

    ⚠ **DF-009 的变体从 `other-commit-gate` 里分出** ⇒ `other-commit-gate` 的计数会**变小**
    （DF-009 的误拒样本不再计入该桶）⇒ **这不放宽任何判据**：`other-commit-gate` 本就
    **显式不纳入** DF-007 的两条判据（分类枚举有意未穷尽 ⇒ 不会归零）；DF-009 的判据是
    **独立的一条**（见 `df009_verdict`）⇒ 反而**多**了一条可机判的复发防线。
    """
    text = str(message or "")
    found = _ACTIONABLE_PREFIX.search(text)
    if found:
        return f"actionable:{found.group(1)}"
    if _LEGACY_COMPOUND in text:
        return "legacy-compound"
    if _is_df009_misreject(text):
        return "misreject:df009-closed-form"
    if "commit-gate" in text:
        return "other-commit-gate"
    return ""


#: DF-007 的**行为判据**上限（复合形态拒绝在窗口内的次数）
COMMIT_FORM_BEHAVIOR_LIMIT = 5


def commit_form_verdict(by_rule: dict[str, Any] | None, *, limit: int = COMMIT_FORM_BEHAVIOR_LIMIT) -> dict[str, Any]:
    """DF-007 closure 的**两条判据**（纯函数；判据来源 = 缺陷记录的 `closure` 行）。

    ⚠ **两条判据不可合并**：
      ① **机制部署**（`legacy-compound == 0`）：旧文案不再产生 ⇒ 消息层已全面接管。
         它**只证明机制上线**，**不证明** agent 学会了合规形态（且旧样本出窗后**自动**满足 ⇒ 弱判据）。
      ② **agent 行为**（`legacy-compound + actionable:* <= limit`）：复合形态的拒绝几乎归零。
         这才是真主判据（修复前同口径 135 次 ≈ 19 次/天）。

    `other-commit-gate` **不纳入**（别的形态：取不到 shell 命令 / `git -C` 换仓 / 解释器闭口 / 命令替换；
    分类枚举**有意未穷尽** ⇒ 该计数不会归零 ⇒ 纳入会把判据做废）。
    """
    entry = (by_rule or {}).get("misuse.commit-form") or {}
    variants = entry.get("variants") or {}
    legacy = int(variants.get("legacy-compound", 0))
    actionable = sum(int(v) for k, v in variants.items() if str(k).startswith("actionable:"))
    other = int(variants.get("other-commit-gate", 0))
    return {
        "mechanism": {
            "name": "机制部署（旧文案不再产生）",
            "value": legacy,
            "ok": legacy == 0,
            "note": "弱判据：旧样本出窗后自动满足，只证明消息层已上线",
        },
        "behavior": {
            "name": "agent 行为（复合形态拒绝几乎归零）",
            "value": legacy + actionable,
            "limit": limit,
            "ok": (legacy + actionable) <= limit,
            "note": "真主判据：需提示层对齐后才可能达标",
        },
        "excluded": {
            "other-commit-gate": other,
            "note": "不纳入判据（别的形态，分类枚举有意未穷尽 ⇒ 不会归零）",
        },
        "ok": legacy == 0 and (legacy + actionable) <= limit,
    }


#: DF-009 的**变体名**（误拒形态；治理面 v2.104 已修 ⇒ 再出现即**复发**）
DF009_VARIANT = "misreject:df009-closed-form"


def df009_verdict(by_rule: dict[str, Any] | None) -> dict[str, Any]:
    """DF-009 closure 的**判据**（纯函数；判据来源 = 缺陷记录的 `closure` 行）。

    **判据 = 窗口内 DF-009 误拒形态的拒绝次数 == 0**（治理面 v2.104 修了短选项簇的逐字符盲扫
    ⇒ 带值短选项的**附件值**不再被当成闭口标志 ⇒ 这类误拒**不再产生**）。

    ⚠ **与 DF-007 的两条判据完全独立**：
      - 不动 DF-007 的 `commit_form_verdict`（`legacy-compound` / `actionable:*` 两条判据与其
        `other-commit-gate` 排除口径**逐字不变**）⇒ **不放宽任何既有判据**。
      - DF-009 的样本从 `other-commit-gate` 桶**分出**（该桶本就不纳入 DF-007 判据）
        ⇒ DF-007 的两条判据**数值不受影响**。
    """
    entry = (by_rule or {}).get("misuse.commit-form") or {}
    variants = entry.get("variants") or {}
    value = int(variants.get(DF009_VARIANT, 0))
    return {
        "name": "DF-009 误拒形态不再产生（带值短选项的附件值不再被当成闭口标志）",
        "value": value,
        "ok": value == 0,
        "note": "治理面 v2.104 已修；窗口内计数 == 0 ⇒ 该误拒形态未复发",
    }




def classify_output(text: str) -> str:
    for name, pattern in _SIGNATURES:
        if pattern.search(text or ""):
            return name
    return "nonzero_no_signature"


def is_agent_scratch(output: str) -> bool:
    """输出里的 Traceback 首帧是 inline / scratch 脚本 ⇒ 代理侧，不是产品缺陷。"""
    return bool(_AGENT_SCRATCH.search(output or ""))


def is_rdd_workflow_command(command: str) -> bool:
    """命令是否真的调用了 rdd-workflow 代码（排除 .rddf / 项目名）。"""
    return bool(_RDD_COMMAND.search(command or ""))


def classify_exit(
    rules: dict[str, Any], tool: str, exit_code: int, command: str, output: str
) -> RuleHit:
    signature = classify_output(output)
    for rule in rules["rules"]:
        if _match_rule(
            rule,
            source="exit",
            tool=tool,
            error_type="",
            message=output,
            command=command,
            signature=signature,
        ):
            return _hit(rule)
    return _unknown("exit")


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def _tool_output_text(content: Any) -> str:
    """工具输出文本。

    ⚠ 真库形态：`state.content` 是**分段数组** `[{"type":"text","text":...}]`，
    不是字符串。若直接 `json.dumps` 兜底，引号会被转义成 `\"<stdin>\"` ⇒
    代理 scratch 脚本的正则匹配不到 ⇒ inline 脚本被误判成产品缺陷
    （实测 live：误报 27 条，修后为 0）。
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = [
            str(part.get("text") or "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        ]
        if chunks:
            return "\n".join(chunks)
        return json.dumps(content, ensure_ascii=False)
    return json.dumps(content, ensure_ascii=False) if content else ""


def _day(ts_ms: Any) -> str:
    """会话创建日（UTC 自然日）。工具 part 本身无时间戳 ⇒ 用会话创建日。"""
    if not isinstance(ts_ms, int) or isinstance(ts_ms, bool) or ts_ms <= 0:
        return ""
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).date().isoformat()


def _window_start(since_days: int, now: datetime | None) -> str:
    """窗口起点（ISO 日期）；`since_days <= 0` ⇒ 空串（等价全窗口）。"""
    if not since_days:
        return ""
    anchor = now or datetime.now(timezone.utc)
    return (anchor - timedelta(days=since_days)).date().isoformat()


def _part_command(state: dict[str, Any]) -> str:
    """工具调用的命令文本：`shell` 用 command；Code Mode 的 `execute` 用 code。"""
    payload = state.get("input") or {}
    if isinstance(payload, dict):
        for key in ("command", "code", "cmd"):
            value = payload.get(key)
            if isinstance(value, str) and value:
                return value
    return ""


def collect_parts(db_path: str | Path) -> dict[str, Any]:
    """一次原始扫描：同时产出 error 面逐条与 exit 面逐条（各带会话创建日）。

    ⚠ **两个载体都要读**（known-gaps #30 的直接后果）：
      - 载体 A = `session_message.data` 内嵌的 parts（老 schema）；
      - 载体 B = `session_part` 表（**新 schema；近期活动全在这里**）。
      只读 A 会让「近期窗口」测到一个**过时总体** ⇒ 实测 2026-11-24 之后的低错在 A 里
      归零、在 B 里持续发生（commit-gate 每天 8~59 次）⇒ 必须 A+B 合并并按
      `(session_id, part.id)` 去重（两载体 part id 同为 `call_*`）。

    扫描次数不增加：原先 compute() 1 次 + exit 面预筛 1 次；现为 compute() 1 次 + 本扫描 1 次。
    """
    out: dict[str, Any] = {
        "errors": [],
        "exits": [],
        "tool_calls_by_day": Counter(),
        "sessions_by_day": Counter(),
        "coverage": {
            "session_message": 0,
            "session_part": 0,
            "duplicated": 0,
            "part_table_present": False,
            "complete": False,
        },
    }
    path = Path(db_path).expanduser()
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return out
    conn.row_factory = sqlite3.Row
    seen: set[tuple[str, str]] = set()
    try:
        if not _table_columns(conn, "session_message"):
            return out
        times: dict[str, Any] = {}
        try:
            for row in conn.execute("SELECT id, time_created FROM session_v2"):
                times[str(row["id"])] = row["time_created"]
        except sqlite3.Error:
            times = {}
        has_part_table = bool(_table_columns(conn, "session_part"))
        out["coverage"]["part_table_present"] = has_part_table
        out["coverage"]["complete"] = has_part_table

        def handle(sid: str, day: str, part: dict[str, Any], carrier: str) -> None:
            state = part.get("state") or {}
            tool = part.get("name") or "(unknown)"
            part_id = str(part.get("id") or "")
            key = (sid, part_id) if part_id else (sid, "")
            if part_id:
                if key in seen:
                    out["coverage"]["duplicated"] += 1
                    return
                seen.add(key)
            out["coverage"][carrier] += 1
            out["tool_calls_by_day"][day] += 1
            if day:
                out["sessions_by_day"][day] += 1
            err = state.get("error")
            if err:
                message = _normalize_error(err)
                match = _ERROR_TYPE.search(message)
                out["errors"].append(
                    {
                        "tool": tool,
                        "error_type": match.group(1) if match else "",
                        "message": message,
                        "day": day,
                        "session_id": sid,
                    }
                )
            if tool not in ("shell", "execute"):
                return
            command = _part_command(state)
            if not is_rdd_workflow_command(command):
                return
            output = _tool_output_text(state.get("content"))
            if is_agent_scratch(output):
                return
            metadata = state.get("metadata") or {}
            code = metadata.get("exit")
            nonzero = isinstance(code, int) and code != 0
            out["exits"].append(
                {
                    "exit": code if isinstance(code, int) else None,
                    "command": command,
                    "signature": classify_output(output) if nonzero else "",
                    "output": output if nonzero else "",
                    "day": day,
                    "session_id": sid,
                }
            )

        for row in conn.execute("SELECT session_id, data FROM session_message"):
            raw = row["data"]
            if not raw:
                continue
            try:
                payload = json.loads(raw)
            except Exception:
                continue
            content = payload.get("content")
            if not isinstance(content, list):
                continue
            sid = str(row["session_id"])
            day = _day(times.get(sid))
            for part in content:
                if isinstance(part, dict) and part.get("type") == "tool":
                    handle(sid, day, part, "session_message")

        if has_part_table:
            for row in conn.execute("SELECT session_id, data FROM session_part"):
                raw = row["data"]
                if not raw:
                    continue
                try:
                    part = json.loads(raw)
                except Exception:
                    continue
                if not isinstance(part, dict) or part.get("type") != "tool":
                    continue
                sid = str(row["session_id"])
                handle(sid, _day(times.get(sid)), part, "session_part")
    except sqlite3.Error:
        return out
    finally:
        conn.close()
    return out


def collect_error_face(
    db_path: str | Path,
    rules: dict[str, Any],
    *,
    top_n: int = DEFAULT_TOP_N,
    since_days: int = 0,
    now: datetime | None = None,
    parts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """错误面：逐失败模式分类 + 最近窗口计数（`last_seen` / `count_in_window`）。"""
    metrics = compute(db_path)
    tools = metrics.get("tools") or {}
    sessions = metrics.get("sessions") or {}
    parts = parts if parts is not None else collect_parts(db_path)
    since = _window_start(since_days, now)

    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for record in parts["errors"]:
        key = (record["tool"], record["message"])
        bucket = groups.setdefault(
            key,
            {
                "tool": record["tool"],
                "message": record["message"],
                "error_type": record["error_type"],
                "count": 0,
                "count_in_window": 0,
                "days": Counter(),
            },
        )
        bucket["count"] += 1
        bucket["days"][record["day"]] += 1
        in_window = (not since) or bool(record["day"] and record["day"] >= since)
        if in_window:
            bucket["count_in_window"] += 1

    items: list[dict[str, Any]] = []
    for bucket in groups.values():
        hit = classify_error(rules, bucket["tool"], bucket["error_type"], bucket["message"])
        days = bucket["days"]
        items.append(
            {
                "source": "error",
                "tool": bucket["tool"],
                "error_type": bucket["error_type"],
                "message": bucket["message"],
                "message_variant": message_variant(bucket["message"]),
                "count": bucket["count"],
                "count_total": bucket["count"],
                "count_in_window": bucket["count_in_window"],
                "last_seen": max(days) if days else "",
                "rule_id": hit.rule_id,
                "class": hit.cls,
                "owner": hit.owner,
                "fix_surface": hit.fix_surface,
                "requires_approval": hit.requires_approval,
            }
        )
    items.sort(key=lambda x: (-x["count_in_window"], -x["count"], x["tool"], x["rule_id"]))

    # ⚠ **按规则聚合**（附加维度）：在 `items[:top_n]` **截断之前**算 ⇒ 聚合是**全量**口径
    #   （若从截断后的 items 反推，展示条数一变聚合就变 ⇒ 口径漂移）。
    by_rule: dict[str, dict[str, Any]] = {}
    for item in items:
        agg = by_rule.setdefault(
            item["rule_id"],
            {
                "class": item["class"],
                "owner": item["owner"],
                "count_total": 0,
                "count_in_window": 0,
                "variants": Counter(),
                "variants_total": Counter(),
            },
        )
        agg["count_total"] += item["count_total"]
        agg["count_in_window"] += item["count_in_window"]
        variant = item["message_variant"]
        if variant:
            agg["variants"][variant] += item["count_in_window"]
            agg["variants_total"][variant] += item["count_total"]
    by_rule_out = {
        rule_id: {
            "class": agg["class"],
            "owner": agg["owner"],
            "count_total": agg["count_total"],
            "count_in_window": agg["count_in_window"],
            "variants": dict(agg["variants"]),
            "variants_total": dict(agg["variants_total"]),
        }
        for rule_id, agg in by_rule.items()
    }

    total = sum(item["count"] for item in items)
    unknown = sum(item["count"] for item in items if item["class"] == "unknown")
    unknown_window = sum(item["count_in_window"] for item in items if item["class"] == "unknown")
    errors_in_window = sum(item["count_in_window"] for item in items)
    calls_in_window = sum(
        count
        for day, count in parts["tool_calls_by_day"].items()
        if (not since) or (day and day >= since)
    )
    roots_in_window = sum(
        count
        for day, count in parts["sessions_by_day"].items()
        if (not since) or (day and day >= since)
    )
    return {
        "denominators": {
            "errors": int(tools.get("errors") or 0),
            "calls": int(tools.get("calls") or 0),
            "roots": int(sessions.get("roots") or 0),
            "sessions": int(sessions.get("total") or 0),
            "errors_in_window": errors_in_window,
            "calls_in_window": calls_in_window,
            "roots_in_window": roots_in_window,
        },
        "window": metrics.get("window") or {},
        "since": since,
        "since_days": since_days,
        "items": items[:top_n],
        "by_rule": by_rule_out,
        "unknown_ratio": (unknown / total) if total else 0.0,
        "unknown_count": unknown,
        "unknown_ratio_in_window": (unknown_window / errors_in_window) if errors_in_window else 0.0,
        "mode_total": total,
        "error_classes": metrics.get("error_classes") or {},
        "coverage": parts.get("coverage") or {},
    }


def collect_exit_face(
    db_path: str | Path,
    rules: dict[str, Any],
    *,
    top_n: int = DEFAULT_TOP_N,
    since_days: int = 0,
    now: datetime | None = None,
    parts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """exit 面：`metadata.exit != 0` + rdd-workflow 命令；排除代理 scratch 脚本。"""
    parts = parts if parts is not None else collect_parts(db_path)
    since = _window_start(since_days, now)

    groups: dict[tuple[str, str, str, str, str, bool], dict[str, Any]] = {}
    calls = 0
    calls_window = 0
    nonzero = 0
    nonzero_window = 0
    unknown = 0
    sessions: set[str] = set()
    sessions_window: set[str] = set()
    signatures: dict[str, int] = {}

    for record in parts["exits"]:
        calls += 1
        sessions.add(record["session_id"])
        in_window = (not since) or bool(record["day"] and record["day"] >= since)
        if in_window:
            calls_window += 1
            sessions_window.add(record["session_id"])
        code = record["exit"]
        if not isinstance(code, int) or code == 0:
            continue
        nonzero += 1
        if in_window:
            nonzero_window += 1
        signature = record["signature"]
        signatures[signature] = signatures.get(signature, 0) + 1
        hit = classify_exit(rules, "shell", code, record["command"], record.get("output", ""))
        if hit.cls == "unknown":
            unknown += 1
        key = (hit.rule_id, hit.cls, hit.owner, hit.fix_surface, signature, hit.requires_approval)
        bucket = groups.setdefault(
            key,
            {
                "source": "exit",
                "tool": "shell",
                "exit": code,
                "signature": signature,
                "command": record["command"],
                "count": 0,
                "count_in_window": 0,
                "days": Counter(),
                "rule_id": hit.rule_id,
                "class": hit.cls,
                "owner": hit.owner,
                "fix_surface": hit.fix_surface,
                "requires_approval": hit.requires_approval,
            },
        )
        bucket["count"] += 1
        bucket["days"][record["day"]] += 1
        if in_window:
            bucket["count_in_window"] += 1

    items = []
    for bucket in groups.values():
        days = bucket["days"]
        bucket["last_seen"] = max(days) if days else ""
        items.append(bucket)
    items.sort(key=lambda x: (-x["count_in_window"], -x["count"], x["rule_id"]))
    return {
        "calls": calls,
        "calls_in_window": calls_window,
        "nonzero": nonzero,
        "nonzero_in_window": nonzero_window,
        "sessions": len(sessions),
        "sessions_in_window": len(sessions_window),
        "since": since,
        "since_days": since_days,
        "by_signature": signatures,
        "items": items[:top_n],
        "unknown_ratio": (unknown / nonzero) if nonzero else 0.0,
        "unknown_count": unknown,
    }


def collect_faces(
    db_path: str | Path,
    rules: dict[str, Any],
    *,
    top_n: int = DEFAULT_TOP_N,
    since_days: int = 0,
    now: datetime | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """一次扫描产出两面（避免两次全表扫描）。"""
    parts = collect_parts(db_path)
    error_face = collect_error_face(db_path, rules, top_n=top_n, since_days=since_days, now=now, parts=parts)
    exit_face = collect_exit_face(db_path, rules, top_n=top_n, since_days=since_days, now=now, parts=parts)
    return error_face, exit_face


def redact(text: Any) -> str:
    """输出层统一脱敏：JWT/Basic/.netrc + 绝对路径 + 常见 token 形态。"""
    value = scrub(str(text))
    value = re.sub(r"/home/[^\s\"']+", "<home>", value)
    value = re.sub(r"/tmp/[^\s\"']+", "<tmp>", value)
    value = re.sub(r"/workspace/[^\s\"']+", "<workspace>", value)
    value = re.sub(r"\b(?:sk|gho|ghp|xoxb)-[A-Za-z0-9_-]{8,}", "[REDACTED:token]", value)
    return value


def rules_sha256(path: str | Path) -> str:
    """规则表内容哈希：规则变了但没升版本时，报告仍可区分。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(text)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _is_stale(window_end: str | None, now: datetime, stale_days: int) -> bool:
    end = _parse_dt(window_end)
    if end is None:
        return False
    return (now - end) > timedelta(days=stale_days)


def assess_input(error_face: dict[str, Any], exit_face: dict[str, Any]) -> dict[str, Any]:
    """采集非空自检：空 DB / 无 parts ⇒ blocked（不得报 0 缺陷）。"""
    calls = error_face["denominators"]["calls"] + exit_face["calls"]
    if calls == 0:
        return {
            "status": "blocked",
            "reason": "no tool calls / no session_message parts (known-gaps #30 式静默恒零风险)",
        }
    return {"status": "ok", "reason": ""}


def low_error_total(error_face: dict[str, Any], exit_face: dict[str, Any]) -> int:
    """窗口内低错**总数**（对全部 agent_misuse 条目求和，不受 top_n 截断影响）。"""
    total = sum(
        item.get("count_in_window", 0)
        for item in error_face["items"]
        if item["class"] == "agent_misuse"
    )
    total += sum(
        item.get("count_in_window", 0)
        for item in exit_face["items"]
        if item["class"] == "agent_misuse"
    )
    return total


def build_low_error_list(
    error_face: dict[str, Any], exit_face: dict[str, Any], *, top_n: int = DEFAULT_LOW_TOP
) -> list[dict[str, Any]]:
    """低错优先清单：按**近期窗口**计数降序（全窗口计数并列作参考）。"""
    items: list[dict[str, Any]] = []
    denoms = error_face["denominators"]
    for item in error_face["items"]:
        if item["class"] != "agent_misuse":
            continue
        items.append(
            {
                "source": "error",
                "error_type": item["error_type"] or item["tool"],
                "sample": redact(item["message"]),
                "count": item["count"],
                "count_total": item["count"],
                "count_in_window": item.get("count_in_window", item["count"]),
                "last_seen": item.get("last_seen", ""),
                "denominators": denoms,
                "repro": "python3 -m harness.defect_triage --db <db> --json",
                "repro_kind": "command",
                "mode": f"{item['tool']}: {redact(item['message'])}",
                "rule_id": item["rule_id"],
                "message_variant": item.get("message_variant", ""),
                "owner": item["owner"],
                "fix_surface": item["fix_surface"],
                "requires_approval": item["requires_approval"],
            }
        )
    exit_denoms = {
        "errors": error_face["denominators"]["errors"],
        "calls": error_face["denominators"]["calls"],
        "roots": error_face["denominators"]["roots"],
        "rdd_calls": exit_face["calls"],
        "rdd_nonzero": exit_face["nonzero"],
        "rdd_sessions": exit_face["sessions"],
    }
    for item in exit_face["items"]:
        if item["class"] != "agent_misuse":
            continue
        items.append(
            {
                "source": "exit",
                "error_type": item["signature"],
                "sample": redact(item["command"]),
                "count": item["count"],
                "count_total": item["count"],
                "count_in_window": item.get("count_in_window", item["count"]),
                "last_seen": item.get("last_seen", ""),
                "denominators": exit_denoms,
                "repro": redact(item["command"]),
                "repro_kind": "command",
                "rule_id": item["rule_id"],
                "owner": item["owner"],
                "fix_surface": item["fix_surface"],
                "requires_approval": item["requires_approval"],
            }
        )
    items.sort(key=lambda x: (-x["count_in_window"], -x["count_total"], x["rule_id"]))
    return items[:top_n]


def build_report(
    rules: dict[str, Any],
    error_face: dict[str, Any],
    exit_face: dict[str, Any],
    *,
    reproducible: bool,
    stale: bool,
    window: dict[str, Any],
    now: datetime,
    rules_sha: str = "",
) -> dict[str, Any]:
    status = assess_input(error_face, exit_face)
    total = error_face.get("mode_total", 0) + exit_face["nonzero"]
    unknown = error_face.get("unknown_count", 0) + exit_face.get("unknown_count", 0)
    unknown_ratio = (unknown / total) if total else 0.0
    low = build_low_error_list(error_face, exit_face)
    low_total_window = low_error_total(error_face, exit_face)
    since = error_face.get("since") or exit_face.get("since") or ""
    since_days = error_face.get("since_days", 0)
    return {
        "status": status["status"],
        "reason": status["reason"],
        "rules_version": rules["rules_version"],
        "rules_sha256": rules_sha,
        "generated_at": now.isoformat(),
        "reproducible": reproducible,
        "stale": stale,
        "window": window,
        "denominators": {
            **error_face["denominators"],
            "rdd_calls": exit_face["calls"],
            "rdd_nonzero": exit_face["nonzero"],
            "rdd_sessions": exit_face["sessions"],
        },
        "error_classes": error_face["error_classes"],
        "error_face": error_face["items"],
        "by_rule": error_face.get("by_rule", {}),
        "commit_form_verdict": commit_form_verdict(error_face.get("by_rule", {})),
        "df009_verdict": df009_verdict(error_face.get("by_rule", {})),
        "exit_face": exit_face["items"],
        "exit_signatures": exit_face["by_signature"],
        "low_errors": low,
        "unknown_ratio": unknown_ratio,
        "needs_review": unknown_ratio > rules["unknown_review_threshold"],
        "recent_window": {
            "days": since_days,
            "since": since,
            "low_error_total": low_total_window,
            "verdict": "present" if low_total_window else "none",
            "errors_in_window": error_face["denominators"].get("errors_in_window", 0),
            "calls_in_window": error_face["denominators"].get("calls_in_window", 0),
            "roots_in_window": error_face["denominators"].get("roots_in_window", 0),
        },
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# 缺陷分诊报告",
        "",
        f"- 状态：`{report['status']}`{('（' + report['reason'] + '）') if report['reason'] else ''}",
        f"- 规则版本：`{report['rules_version']}`",
        f"- 口径：`{'snapshot（可复算）' if report['reproducible'] else 'live（不可复算，仅排序）'}`"
        f"{'，stale' if report['stale'] else ''}",
        f"- 窗口：{report['window'].get('start')} → {report['window'].get('end')}",
        f"- 分母：errors={report['denominators']['errors']} / calls={report['denominators']['calls']} / "
        f"roots={report['denominators']['roots']} / rdd_calls={report['denominators']['rdd_calls']} / "
        f"rdd_nonzero={report['denominators']['rdd_nonzero']}",
        f"- unknown 占比：{report['unknown_ratio']:.3f}"
        f"{'（需复核）' if report['needs_review'] else ''}",
        f"- **近期窗口（{report['recent_window']['days']} 天，起 {report['recent_window']['since'] or '全窗口'}）**："
        f"低错 {report['recent_window']['low_error_total']} 次 ⇒ "
        + ("**无近期低错**" if report["recent_window"]["verdict"] == "none" else "**仍有近期低错**"),
        "",
        "## 错误面（state.error）",
        "",
        "| 工具 | error_type | 次数 | 分类 | 规则 | 归属 | 修复面 |",
        "|---|---|---:|---|---|---|---|",
    ]
    for item in report["error_face"]:
        lines.append(
            f"| {item['tool']} | {item['error_type']} | {item['count']} | {item['class']} | "
            f"{item['rule_id']} | {item['owner']} | {item['fix_surface']} |"
        )
    lines += ["", "## exit 面（metadata.exit != 0）", "", "| 签名 | 次数 | 分类 | 规则 | 归属 |", "|---|---:|---|---|---|"]
    for item in report["exit_face"]:
        lines.append(
            f"| {item['signature']} | {item['count']} | {item['class']} | {item['rule_id']} | {item['owner']} |"
        )
    lines += [
        "",
        "## 低错优先清单（agent_misuse；按近期窗口计数降序）",
        "",
        "| # | 类型 | 窗口内 | 累计 | 最后发生 | 归属 | 修复面 | 样例 |",
        "|---:|---|---:|---:|---|---|---|---|",
    ]
    for index, item in enumerate(report["low_errors"], start=1):
        note = "（历史存量）" if item.get("count_in_window", 0) == 0 and item.get("count_total", 0) else ""
        lines.append(
            f"| {index} | {item['error_type']} | {item.get('count_in_window', 0)} | "
            f"{item.get('count_total', item['count'])}{note} | {item.get('last_seen', '-')} | "
            f"{item['owner']} | {item['fix_surface']} | `{item['sample'][:100]}` |"
        )
    # 附加维度：拒绝消息的形态变体（**不拆规则** ⇒ 计数口径连续）
    by_rule = report.get("by_rule") or {}
    variant_rows = [
        (rule_id, agg)
        for rule_id, agg in by_rule.items()
        if agg.get("variants") or agg.get("variants_total")
    ]
    if variant_rows:
        lines += [
            "",
            "## 拒绝消息变体（附加维度；规则与计数口径不变）",
            "",
            "| 规则 | 窗口内 | 累计 | 变体（窗口内） | 变体（累计） |",
            "|---|---:|---:|---|---|",
        ]
        for rule_id, agg in variant_rows:
            variants = ", ".join(f"{k}={v}" for k, v in sorted(agg["variants"].items())) or "—"
            variants_total = ", ".join(f"{k}={v}" for k, v in sorted(agg["variants_total"].items())) or "—"
            lines.append(
                f"| {rule_id} | {agg.get('count_in_window', 0)} | {agg.get('count_total', 0)} | "
                f"{variants} | {variants_total} |"
            )
        verdict = report.get("commit_form_verdict") or {}
        if verdict:
            mech = verdict.get("mechanism") or {}
            beh = verdict.get("behavior") or {}
            lines += [
                "",
                "## DF-007 closure 判据（两条，不可合并）",
                "",
                f"- **机制部署**（弱）：{mech.get('name')} = **{mech.get('value')}** ⇒ "
                f"{'**PASS**' if mech.get('ok') else '**FAIL**'}（{mech.get('note', '')}）",
                f"- **agent 行为**（真主判据）：{beh.get('name')} = **{beh.get('value')}**"
                f"（上限 {beh.get('limit')}）⇒ {'**PASS**' if beh.get('ok') else '**FAIL**'}"
                f"（{beh.get('note', '')}）",
                f"- 不纳入：`other-commit-gate` = {(verdict.get('excluded') or {}).get('other-commit-gate', 0)}"
                f"（{(verdict.get('excluded') or {}).get('note', '')}）",
            ]
        df009 = report.get("df009_verdict") or {}
        if df009:
            lines += [
                "",
                "## DF-009 closure 判据（独立一条）",
                "",
                f"- {df009.get('name')} = **{df009.get('value')}** ⇒ "
                f"{'**PASS**' if df009.get('ok') else '**FAIL**'}（{df009.get('note', '')}）",
            ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness.defect_triage", description="缺陷回收与分诊（双采集面）")
    parser.add_argument("--db", required=True, help="opencode SQLite 路径（只读）")
    parser.add_argument("--rules", default=str(DEFAULT_RULES_PATH), help="规则表路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP_N, help="每面展示条数")
    parser.add_argument(
        "--since-days",
        type=int,
        default=None,
        help="近期窗口天数（相对 --now；0 = 全窗口；缺省取规则表 recent_window_days）",
    )
    parser.add_argument("--low-top", type=int, default=DEFAULT_LOW_TOP, help="低错清单条数")
    parser.add_argument(
        "--snapshot-window",
        nargs=2,
        metavar=("START", "END"),
        help="快照窗口（提供即标 reproducible=true；缺省 live 只读）",
    )
    parser.add_argument("--now", help="注入当前时刻（测试用，ISO 8601）")
    parser.add_argument(
        "--record-file",
        help="append-only JSONL 运行记录（规则变更时保留前后记录，不重写历史）",
    )
    args = parser.parse_args(argv)

    now = _parse_dt(args.now) or datetime.now(timezone.utc)
    try:
        rules = load_rules(args.rules)
        since_days = args.since_days if args.since_days is not None else rules["recent_window_days"]
        error_face, exit_face = collect_faces(
            args.db, rules, top_n=args.top, since_days=since_days, now=now
        )
    except (RulesError, sqlite3.Error, RuntimeError) as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return 2

    if args.snapshot_window:
        window = {"start": args.snapshot_window[0], "end": args.snapshot_window[1]}
        reproducible = True
    else:
        window = error_face.get("window") or {}
        reproducible = False
    stale = _is_stale(window.get("end"), now, rules["stale_days"])
    report = build_report(
        rules,
        error_face,
        exit_face,
        reproducible=reproducible,
        stale=stale,
        window=window,
        now=now,
        rules_sha=rules_sha256(args.rules),
    )
    report["low_errors"] = build_low_error_list(error_face, exit_face, top_n=args.low_top)
    report["recent_window"]["low_error_total"] = low_error_total(error_face, exit_face)
    report["recent_window"]["verdict"] = "present" if report["recent_window"]["low_error_total"] else "none"
    if report["status"] != "ok":
        print(f"blocked: {report['reason']}", file=sys.stderr)
        return 2
    if args.record_file:
        record = {
            "ts": report["generated_at"],
            "rules_version": report["rules_version"],
            "rules_sha256": report["rules_sha256"],
            "status": report["status"],
            "unknown_ratio": report["unknown_ratio"],
            "denominators": report["denominators"],
            "low_error_count": len(report["low_errors"]),
        }
        with open(args.record_file, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
