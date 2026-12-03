"""P2 恢复第二条件的有效引用 checker（ADR-0004「分期」行；design D-5）。

判定 = **纯函数** + 本机执行（非 CI —— Actions 上没有本机 `runs/`）。
引用行格式钉死：`夜间引用: runs/<UTC-stamp> metrics_sha=<hex>`。

有效引用 = (a) 锚可解析：`<reports_root>/runs/<stamp>/run-manifest.json` 存在 ∧ 其
`metrics_sha` 与引用一致（锚由**报告侧产物**生成，不是引用者声明）；
(b) 引用进入 git 的 ISO 周（UTC）由 `git log -S` 判定（**committer date**——
`%ct` 时间戳转 `isocalendar`，⚠ 本机 git 不支持 `%cw`；不得用作者自填日期），
且引用周**不早于**被引报告的生成周。

满足 = 申请时点前 4 个 ISO 周中 ≥3 个不同活动周各有 ≥1 条有效引用，
**且**被引报告覆盖 ≥3 个不同报告周（后半句专防「一份报告被引三周凑满」，
顺带机判夜间循环活着）。

⚠ 诚实限定：本机制挡住「写一句即满足」的**声明式自证**；**不挡** `GIT_COMMITTER_DATE`
蓄意伪造历史——后者由人审与 reflog/产物时间戳交叉承担，**不得**声称能防它。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

REF_RE = re.compile(r"^夜间引用:\s*runs/(\d{8}T\d{6}Z)\s+metrics_sha=([0-9a-f]{64})$")


@dataclass
class Ref:
    stamp: str
    metrics_sha: str
    entered_week: str  # ISO 周 `YYYY-Www`（UTC），来自 committer date

    @property
    def report_week(self) -> str:
        d = datetime.strptime(self.stamp, "%Y%m%dT%H%M%SZ").date()
        y, w, _ = d.isocalendar()
        return f"{y}-W{w:02d}"


@dataclass
class Result:
    satisfied: bool | None
    state: str
    active_weeks: list[str] = field(default_factory=list)
    report_weeks: list[str] = field(default_factory=list)
    refs: list[Ref] = field(default_factory=list)
    reasons: dict = field(default_factory=dict)
    valid_count: int = 0

    def invalid_reason(self, ref: Ref) -> str:
        return self.reasons.get((ref.stamp, ref.entered_week), "有效")


def _iso(dt: datetime) -> str:
    y, w, _ = dt.isocalendar()
    return f"{y}-W{w:02d}"


def parse_ref(line: str, entered_week: str) -> Ref | None:
    m = REF_RE.match(line.strip())
    if not m:
        return None
    return Ref(stamp=m.group(1), metrics_sha=m.group(2), entered_week=entered_week)


def check(refs: list[Ref], *, reports_root: Path, now: str,
          entry_exists: bool = True, first_report_exists: bool = True) -> Result:
    """纯函数判定。`now` = ISO8601 字符串；周比较用 `YYYY-Www` 零填充字典序（跨年安全）。"""
    if not entry_exists or not first_report_exists:
        # 冻结态只对应 ADR-0004 的**计时起点**条件（入口缺失 ∨ 首报告缺失）；
        # 起点已到时 refs 为空 ⇒ 走正常判定得 `satisfied=False`（条件未满足），**不是**冻结。
        return Result(
            satisfied=None,
            state="计时起点前（夜间入口或首个报告产物缺失）⇒ 按『本 ADR 决定保持冻结』读")
    now_dt = datetime.fromisoformat(now)
    valid: list[Ref] = []
    reasons: dict = {}
    for ref in refs:
        manifest = Path(reports_root) / "runs" / ref.stamp / "run-manifest.json"
        if not manifest.is_file():
            reasons[(ref.stamp, ref.entered_week)] = "锚不存在：runs/<UTC-stamp>/run-manifest.json"
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            reasons[(ref.stamp, ref.entered_week)] = "锚不可解析（JSON 损坏）"
            continue
        if data.get("metrics_sha") != ref.metrics_sha:
            reasons[(ref.stamp, ref.entered_week)] = (
                f"metrics_sha 不符（引用 {ref.metrics_sha[:8]}… ≠ 锚 "
                f"{str(data.get('metrics_sha'))[:8]}…）")
            continue
        if ref.entered_week < ref.report_week:
            reasons[(ref.stamp, ref.entered_week)] = "引用周早于报告周"
            continue
        valid.append(ref)
    window_start = _iso(now_dt - timedelta(weeks=3))
    window_end = _iso(now_dt)
    active = sorted({r.entered_week for r in valid
                     if window_start <= r.entered_week <= window_end})
    reports = sorted({r.report_week for r in valid})
    satisfied = len(active) >= 3 and len(reports) >= 3
    return Result(satisfied=satisfied,
                  state=(f"有效引用 {len(valid)}/{len(refs)} 条；"
                         f"活动周 {active}（窗口 {window_start}..{window_end}）；"
                         f"报告周 {reports}"),
                  active_weeks=active, report_weeks=reports,
                  refs=valid, reasons=reasons, valid_count=len(valid))


def collect_entered_weeks(repo: Path, line: str) -> list[str]:
    """引用行进入 git 的 ISO 周 —— **committer date**（`%ct` 时间戳 ⇒ UTC isocalendar）。

    ⚠ 显式 committer 源：author date 可与 committer 跨周分叉（`GIT_AUTHOR_DATE` vs
    `GIT_COMMITTER_DATE`）；本函数只认 committer。git 版本差异 ⇒ 不用 `%cw` token。
    """
    proc = subprocess.run(["git", "log", "-S", line, "--format=%ct"],
                          cwd=str(repo), capture_output=True, text=True, check=False)
    weeks: set[str] = set()
    for raw in proc.stdout.splitlines():
        raw = raw.strip()
        if raw.isdigit():
            weeks.add(_iso(datetime.fromtimestamp(int(raw), tz=timezone.utc)))
    return sorted(weeks)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="harness.eval.p2_refs")
    p.add_argument("--repo", default=".", help="引用行所在 git 仓")
    p.add_argument("--reports-root", default="",
                   help="运行数据区（默认 HARNESS_STATE_ROOT 或 ~/.local/share/rddf-harness）")
    p.add_argument("--file", required=True,
                   help="引用行载体文件（improvement note / ADR context；不读裸 stdin——CI 下会挂）")
    p.add_argument("--now", default="", help="判定时点 ISO8601（默认现在 UTC）")
    args = p.parse_args(argv)
    from . import heldout
    reports = Path(args.reports_root) if args.reports_root else heldout.state_root()
    text = Path(args.file).read_text(encoding="utf-8")
    refs: list[Ref] = []
    for line in text.splitlines():
        if REF_RE.match(line.strip()):
            weeks = collect_entered_weeks(Path(args.repo), line.strip())
            ref = parse_ref(line, weeks[-1] if weeks else "")
            if ref and ref.entered_week:
                refs.append(ref)
    now = args.now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    entry = (Path(args.repo) / "scripts" / "nightly.sh").is_file()
    runs = reports / "runs"
    first_report = any(runs.glob("*/run-manifest.json")) if runs.is_dir() else False
    result = check(refs, reports_root=reports, now=now,
                   entry_exists=entry, first_report_exists=first_report)
    print(result.state)
    print(f"satisfied: {result.satisfied}")
    if result.satisfied is None:
        return 2
    return 0 if result.satisfied else 1


if __name__ == "__main__":
    raise SystemExit(main())
