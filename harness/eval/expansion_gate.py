"""扩量门 = `freeze_expansion` 的**消费者**（ADR-0003 决策 4 冻结线；design D-7）。

根因：`audit.py:63` 算出 `freeze_expansion` 后只有 `cli.py` print —— 无门禁消费
（「门槛写在文档里却没有消费者」的又一实例）。本模块把「读最新审计帧 ⇒ 判定」变成入口：
新增 case 的动作必须先过此门；**无帧 ⇒ fail-closed**（有扩量动作而判据未经审计 = 拒）。

挂载：`harness.eval.cli expand-gate` 子命令 + CI 条件步骤（test.yml）。
阈值唯一真源 = ADR-0005 §4（代码侧 `audit.FREEZE_THRESHOLD`）——本模块只读帧内布尔，
**不复制**阈值数字。

⚠ **帧自洽性**（B 批次新增）：本模块**由帧内 `findings` 重算**缺陷率与冻结结论，
与帧内自报值比对 ⇒ 手写布尔 / 空帧**解不开**冻结（此前是 fail-open）。
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AUDITS_DIR = REPO_ROOT / "harness" / "eval" / "audits"

_PILOT_RE = re.compile(r"^pilot-(\d+)\.json$")


@dataclass
class Decision:
    allowed: bool
    reason: str
    frame: str | None


def latest_frame(audits_dir: Path | None = None) -> tuple[str, dict] | None:
    """编号最大的 `pilot-*.json`（数值序，不是字典序 ⇒ pilot-010 > pilot-009）。"""
    base = Path(audits_dir) if audits_dir else DEFAULT_AUDITS_DIR

    def num(name: str) -> int:
        m = _PILOT_RE.match(name)
        return int(m.group(1)) if m else -1

    frames = sorted((p for p in base.glob("pilot-*.json")), key=lambda p: num(p.name))
    if not frames:
        return None
    return frames[-1].stem, json.loads(frames[-1].read_text(encoding="utf-8"))


def frame_self_consistent(record: dict) -> tuple[bool, str]:
    """帧**自洽性**：由帧内 `findings` **重算**缺陷率与冻结结论，与帧内自报值比对。

    ⚠ 根因：此前本模块**只读帧内自报布尔** ⇒ 手写 `rate=0.2 + freeze=false`
    或**空 findings 帧**即可解冻（fail-open）。
    ⚠ 阈值**不复制**到本模块（唯一真源 = `audit.FREEZE_THRESHOLD`）。
    ⚠ **空 findings 帧不得作为解冻证据**（无审计 ⇒ 不得放行扩量）。
    ⚠ **部分审计帧同样不得解冻**（ADR-0003 决策 4「新增用例在首次进入 A/B 前 **100% 审计**」）
    ⇒ 只审了「没缺陷的那一半」的帧**不得**授权扩量。
    """
    from harness.eval import audit

    findings = record.get("findings") or []
    if not findings:
        return False, "帧内无 findings ⇒ 无审计证据 ⇒ 不得作为解冻依据"
    coverage = record.get("audit_coverage")
    if coverage is None:
        return False, "帧内缺 audit_coverage ⇒ 审计覆盖率不可判定 ⇒ 不得作为解冻依据"
    try:
        coverage_value = float(coverage)
    except (TypeError, ValueError):
        return False, f"帧自报 audit_coverage={coverage!r} 不可解析 ⇒ 不得作为解冻依据"
    if not math.isfinite(coverage_value):
        # ⚠ `NaN` / `inf`：`abs(nan - 1.0) > 1e-9` 为 False ⇒ 不加此判会被**放行**。
        return False, f"帧自报 audit_coverage={coverage!r} 非有限值 ⇒ 不得作为解冻依据"
    if abs(coverage_value - 1.0) > 1e-9:
        return False, (f"帧 audit_coverage={coverage_value} ≠ 1 ⇒ 非 100% 审计"
                       "（ADR-0003 决策 4）⇒ 不得作为解冻依据")
    defects = sum(1 for f in findings if f.get("defect"))
    rate = defects / len(findings)
    declared = record.get("judge_defect_rate")
    if declared is not None:
        try:
            declared_value = float(declared)
        except (TypeError, ValueError):
            return False, f"帧自报 judge_defect_rate={declared!r} 不可解析 ⇒ 帧不自洽"
        if not math.isfinite(declared_value):
            return False, f"帧自报 judge_defect_rate={declared!r} 非有限值 ⇒ 帧不自洽"
        if abs(declared_value - rate) > 1e-9:
            return False, (f"帧自报 judge_defect_rate={declared_value} 与 findings 重算 {rate} "
                           "不符 ⇒ 帧不自洽")
    recomputed = rate > audit.FREEZE_THRESHOLD
    if bool(record.get("freeze_expansion")) != recomputed:
        return False, (f"帧自报 freeze_expansion={record.get('freeze_expansion')} 与 findings "
                       f"重算 {recomputed} 不符 ⇒ 帧不自洽")
    return True, "帧自洽"


def expansion_allowed(new_case_paths: list[str],
                      audits_dir: Path | None = None) -> Decision:
    """扩量动作判定：冻结帧 ⇒ 拒；无帧 ⇒ fail-closed 拒；帧不自洽 ⇒ 拒；否则放行。"""
    if not list(new_case_paths):
        return Decision(True, "无扩量动作（新增 case 路径集为空）", None)
    latest = latest_frame(audits_dir)
    if latest is None:
        return Decision(False, "无审计帧 ⇒ fail-closed：存在扩量动作而判据未经审计", None)
    pilot, record = latest
    consistent, detail = frame_self_consistent(record)
    if not consistent:
        return Decision(False, f"最新帧 {pilot}：{detail}（fail-closed：不得放行扩量）", pilot)
    if record.get("freeze_expansion"):
        return Decision(
            False,
            f"最新帧 {pilot}：judge_defect_rate={record.get('judge_defect_rate')} 越阈 ⇒ 冻结扩量"
            "（阈值唯一真源 ADR-0005 §4）",
            pilot,
        )
    return Decision(True, f"最新帧 {pilot} 未冻结", pilot)
