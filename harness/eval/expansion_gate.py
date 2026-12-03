"""扩量门 = `freeze_expansion` 的**消费者**（ADR-0003 决策 4 冻结线；design D-7）。

根因：`audit.py:63` 算出 `freeze_expansion` 后只有 `cli.py` print —— 无门禁消费
（「门槛写在文档里却没有消费者」的又一实例）。本模块把「读最新审计帧 ⇒ 判定」变成入口：
新增 case 的动作必须先过此门；**无帧 ⇒ fail-closed**（有扩量动作而判据未经审计 = 拒）。

挂载：`harness.eval.cli expand-gate` 子命令 + CI 条件步骤（test.yml）。
阈值唯一真源 = ADR-0005 §4（代码侧 `audit.FREEZE_THRESHOLD`）——本模块只读帧内布尔，
**不复制**阈值数字。
"""
from __future__ import annotations

import json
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


def expansion_allowed(new_case_paths: list[str],
                      audits_dir: Path | None = None) -> Decision:
    """扩量动作判定：冻结帧 ⇒ 拒；无帧 ⇒ fail-closed 拒；否则放行。"""
    if not list(new_case_paths):
        return Decision(True, "无扩量动作（新增 case 路径集为空）", None)
    latest = latest_frame(audits_dir)
    if latest is None:
        return Decision(False, "无审计帧 ⇒ fail-closed：存在扩量动作而判据未经审计", None)
    pilot, record = latest
    if record.get("freeze_expansion"):
        return Decision(
            False,
            f"最新帧 {pilot}：judge_defect_rate={record.get('judge_defect_rate')} 越阈 ⇒ 冻结扩量"
            "（阈值唯一真源 ADR-0005 §4）",
            pilot,
        )
    return Decision(True, f"最新帧 {pilot} 未冻结", pilot)
