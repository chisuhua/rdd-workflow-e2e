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
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .metrics import compute
from .trace import scrub

CLASSES = ("design_behavior", "environment", "product_defect", "agent_misuse", "unknown")
OWNERS = ("本仓", "rdd-workflow", "opencode", "—")
FIX_SURFACES = ("prompt", "tool_schema", "rule", "none")
MATCH_KEYS = ("source", "tool", "error_type", "message_contains", "command_contains", "signature")
RULE_KEYS = ("rule_id", "match", "class", "owner", "fix_surface", "requires_approval")
TOP_KEYS = ("rules_version", "stale_days", "unknown_review_threshold", "rules")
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


def collect_error_face(db_path: str | Path, rules: dict[str, Any], *, top_n: int = DEFAULT_TOP_N) -> dict[str, Any]:
    """错误面：复用 metrics.compute()，逐失败模式分类。"""
    metrics = compute(db_path)
    tools = metrics.get("tools") or {}
    sessions = metrics.get("sessions") or {}
    items: list[dict[str, Any]] = []
    total = 0
    unknown = 0
    for entry in metrics.get("failure_modes") or []:
        key = str(entry.get("key") or "")
        count = int(entry.get("count") or 0)
        tool, sep, message = key.partition(": ")
        if not sep:
            tool, message = key, ""
        match = _ERROR_TYPE.search(message)
        error_type = match.group(1) if match else ""
        hit = classify_error(rules, tool, error_type, message)
        total += count
        if hit.cls == "unknown":
            unknown += count
        items.append(
            {
                "source": "error",
                "tool": tool,
                "error_type": error_type,
                "message": message,
                "count": count,
                "rule_id": hit.rule_id,
                "class": hit.cls,
                "owner": hit.owner,
                "fix_surface": hit.fix_surface,
                "requires_approval": hit.requires_approval,
            }
        )
    items.sort(key=lambda x: (-x["count"], x["tool"], x["rule_id"]))
    return {
        "denominators": {
            "errors": int(tools.get("errors") or 0),
            "calls": int(tools.get("calls") or 0),
            "roots": int(sessions.get("roots") or 0),
            "sessions": int(sessions.get("total") or 0),
        },
        "window": metrics.get("window") or {},
        "items": items[:top_n],
        "unknown_ratio": (unknown / total) if total else 0.0,
        "unknown_count": unknown,
        "mode_total": total,
        "error_classes": metrics.get("error_classes") or {},
    }


def _tool_output_text(content: Any) -> str:
    """工具输出文本。

    ⚠ 真库形态：`state.content` 是**分段数组** `[{"type":"text","text":...}]`，
    不是字符串。若直接 `json.dumps` 兜底，引号会被转义成 `\"<stdin>\"` ⇒
    代理 scratch 脚本的正则匹配不到 ⇒ inline 脚本被误判成产品缺陷（实测 31 条里混入多条）。
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                chunks.append(str(part.get("text") or ""))
        if chunks:
            return "\n".join(chunks)
        return json.dumps(content, ensure_ascii=False)
    return json.dumps(content, ensure_ascii=False) if content else ""


def collect_exit_face(db_path: str | Path, rules: dict[str, Any], *, top_n: int = DEFAULT_TOP_N) -> dict[str, Any]:
    """exit 面：`metadata.exit != 0` + rdd-workflow 命令；排除代理 scratch 脚本。"""
    empty = {
        "calls": 0,
        "nonzero": 0,
        "sessions": 0,
        "by_signature": {},
        "items": [],
        "unknown_ratio": 0.0,
    }
    path = Path(db_path).expanduser()
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return empty
    conn.row_factory = sqlite3.Row
    try:
        if not _table_columns(conn, "session_message"):
            return empty
        where = " OR ".join(f"data LIKE '%{p}%'" for p in _EXIT_PREFILTER)
        rows = conn.execute(f"SELECT session_id, data FROM session_message WHERE {where}").fetchall()
    except sqlite3.Error:
        return empty
    finally:
        conn.close()

    calls = 0
    nonzero = 0
    unknown = 0
    sessions: set[str] = set()
    signatures: dict[str, int] = {}
    aggregated: dict[tuple[str, str, str, str, str, bool], dict[str, Any]] = {}
    for row in rows:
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
        for part in content:
            if not isinstance(part, dict) or part.get("type") != "tool" or part.get("name") != "shell":
                continue
            state = part.get("state") or {}
            command = str((state.get("input") or {}).get("command") or "")
            if not is_rdd_workflow_command(command):
                continue
            output = _tool_output_text(state.get("content"))
            # 代理 inline / scratch 脚本不算「产品调用」，也不进任何分母。
            if is_agent_scratch(output):
                continue
            calls += 1
            sessions.add(str(row["session_id"]))
            metadata = state.get("metadata") or {}
            code = metadata.get("exit")
            if not isinstance(code, int) or code == 0:
                continue
            nonzero += 1
            signature = classify_output(output)
            signatures[signature] = signatures.get(signature, 0) + 1
            hit = classify_exit(rules, "shell", code, command, output)
            if hit.cls == "unknown":
                unknown += 1
            key = (hit.rule_id, hit.cls, hit.owner, hit.fix_surface, signature, hit.requires_approval)
            bucket = aggregated.setdefault(
                key,
                {
                    "source": "exit",
                    "tool": "shell",
                    "exit": code,
                    "signature": signature,
                    "command": command,
                    "count": 0,
                    "rule_id": hit.rule_id,
                    "class": hit.cls,
                    "owner": hit.owner,
                    "fix_surface": hit.fix_surface,
                    "requires_approval": hit.requires_approval,
                },
            )
            bucket["count"] += 1
    items = sorted(aggregated.values(), key=lambda x: (-x["count"], x["rule_id"]))
    return {
        "calls": calls,
        "nonzero": nonzero,
        "sessions": len(sessions),
        "by_signature": signatures,
        "items": items[:top_n],
        "unknown_ratio": (unknown / nonzero) if nonzero else 0.0,
        "unknown_count": unknown,
    }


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


def build_low_error_list(
    error_face: dict[str, Any], exit_face: dict[str, Any], *, top_n: int = DEFAULT_LOW_TOP
) -> list[dict[str, Any]]:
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
                "denominators": denoms,
                "repro": "python3 -m harness.defect_triage --db <db> --json",
                "repro_kind": "command",
                "mode": f"{item['tool']}: {redact(item['message'])}",
                "rule_id": item["rule_id"],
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
                "denominators": exit_denoms,
                "repro": redact(item["command"]),
                "repro_kind": "command",
                "rule_id": item["rule_id"],
                "owner": item["owner"],
                "fix_surface": item["fix_surface"],
                "requires_approval": item["requires_approval"],
            }
        )
    items.sort(key=lambda x: (-x["count"], x["rule_id"]))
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
        "exit_face": exit_face["items"],
        "exit_signatures": exit_face["by_signature"],
        "low_errors": low,
        "unknown_ratio": unknown_ratio,
        "needs_review": unknown_ratio > rules["unknown_review_threshold"],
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
    lines += ["", "## 低错优先清单（agent_misuse）", "", "| # | 类型 | 次数 | 归属 | 修复面 | 样例 |", "|---:|---|---:|---|---|---|"]
    for index, item in enumerate(report["low_errors"], start=1):
        lines.append(
            f"| {index} | {item['error_type']} | {item['count']} | {item['owner']} | "
            f"{item['fix_surface']} | `{item['sample'][:120]}` |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness.defect_triage", description="缺陷回收与分诊（双采集面）")
    parser.add_argument("--db", required=True, help="opencode SQLite 路径（只读）")
    parser.add_argument("--rules", default=str(DEFAULT_RULES_PATH), help="规则表路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP_N, help="每面展示条数")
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

    try:
        rules = load_rules(args.rules)
        error_face = collect_error_face(args.db, rules, top_n=args.top)
        exit_face = collect_exit_face(args.db, rules, top_n=args.top)
    except (RulesError, sqlite3.Error, RuntimeError) as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return 2

    now = _parse_dt(args.now) or datetime.now(timezone.utc)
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
