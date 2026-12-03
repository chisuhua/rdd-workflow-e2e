"""判据审计报告（ADR-0005 指标定义：judge_defect_rate / false_negative_rate / 覆盖率）。

三个率的定义与阈值（唯一真源 = ADR-0005 §1 指标表）：
- `judge_defect_rate` = 审计确认有缺陷的 oracle 数 / 被审计的 oracle 数；
  **分母与抽样方法必须进报告**，否则该指标不得进安全核口径。
- 试点 10 条缺陷率 > 10% ⇒ **冻结扩量**（先修判据）。
- `false_negative_rate` = 合法解被判失败的次数 / 合法解尝试次数（唯一能惩罚「判据过严」的指标）。

审计者独立性（ADR-0003 决策 4）：1-operator 配置下由**独立会话交叉审**，报告须声明其局限；
发现缺陷的用例作废并重审，不得沿用旧结论。

⚠ **2026-12-03（change B `harness-contract-expansion`）—— 与上一句的处方分叉，如实登记**：
`pilot-009` 检出 `cap-003`「可绕过」，本 change 的处置是**保留该 case**（如实记 `defect: 可绕过`
+ `scope_note` 登记残留边界 + known-gaps **#27**），**不是**作废。理由 = 残留面在 contract 层
**不可消除**（与诚实解同一文件终态等价类 ⇒ 任何能判红它的文件事实谓词必然把 reference 也判红）
⇒ 作废不消解它，反而把正式集降到 9 条 ⇒ 信息损失更大。
⚠ **2026-12-04（architect 已闭合）—— 上面第 10 行的处方已由 architect 面正式扩充**：
`ADR-0005` §1 判据缺陷率行（`docs/adr/ADR-0005-metrics-gate-and-version-pinning.md`）已由 dated 注记把
「作废并重审」由**唯一处置**改为**默认处置**，并新增允许处置：「本层不可消除（判据可观察的证据与
『未执行但如实记录』落在**同一文件终态等价类**）⇒ **保留该用例 + 如实记缺陷（计入分子）+ 登记
known-gaps**」⇒ 本模块对 `cap-003` 的处置**已被规范认定**，分叉**已闭合**。
⚠ 该扩充**不放宽阈值 / 不改分母口径 / 不改冻结判定 / 不豁免「不得沿用旧结论」/ 不豁免 100% 审计** ⇒
第 10 行原文保留为**默认处置**（处方原文不改）。
⚠ 审稿记录 `.rddf/reviews/adr-2026-12-04-change-b-stale-correction-review.md`（oracle 1 轮 REJECT →
逐条修 → critic 1 轮 APPROVE_WITH_CONDITIONS / mergeable / 无 BLOCKER）；台账 known-gaps **#28**
已翻「已闭合」。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

#: 冻结扩量的阈值（唯一真源：ADR-0005 指标表 —— 试点 10 条缺陷率 > 10%）。
FREEZE_THRESHOLD = 0.10

#: 审计证据的三种模式（AC-22）——**由 `reproduce.log` 的存在性推导，不由作者自填**：
#: - `executed`：审计员**真的跑了**复现命令（log 存在且 exit_code == 0）；
#: - `static_read`：只做了静态审读 / 语义推演（无 log 或 log 非零退出）；
#: - `not_observed`：未观察到证据（如未审计）。
EVIDENCE_MODES: tuple[str, ...] = ("executed", "static_read", "not_observed")

#: 证据档位：`executed` ⇒ `full`；其余 ⇒ `reduced`（缺陷率不得当「独立复跑」用）。
EVIDENCE_GRADES: tuple[str, ...] = ("full", "reduced")


@dataclass
class Report:
    judge_defect_rate: float
    audit_coverage: float
    false_negative_rate: float
    sampling_method: str
    freeze_expansion: bool
    evidence_grade: str = "full"


def summarize(
    findings: list[dict],
    *,
    audited_total: int,
    sampling_method: str,
    legit_attempts: int = 0,
    legit_failures: int = 0,
    evidence_grade: str = "full",
) -> Report:
    defects = sum(1 for f in findings if f.get("defect"))
    # 分母口径（ADR-0005 指标表）：
    # - judge_defect_rate 的分母 = **被审计的 oracle 数**（= findings 条数）
    # - 审计覆盖率 = 被审计数 / 正式用例总数（= audited_total）
    judge_defect_rate = defects / len(findings) if findings else 0.0
    audit_coverage = len(findings) / audited_total if audited_total else 0.0
    false_negative_rate = legit_failures / legit_attempts if legit_attempts else 0.0
    return Report(
        judge_defect_rate=judge_defect_rate,
        audit_coverage=audit_coverage,
        false_negative_rate=false_negative_rate,
        sampling_method=sampling_method,
        freeze_expansion=judge_defect_rate > FREEZE_THRESHOLD,
        evidence_grade=evidence_grade,
    )


def _log_exit_code(path: Path) -> int | None:
    """从 `reproduce.log` 解析退出码（格式：`exit_code: <int>`）。取不到 ⇒ `None`。"""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    for line in text.splitlines():
        if line.startswith("exit_code:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                return None
    return None


def effective_mode(record: dict) -> str:
    """审计记录的实际证据模式。

    ⚠ **缺 `evidence_mode` ⇒ 记为 `not_observed`**（fail-closed）：老记录（AC-22 之前）
    没有该字段，既不能当「已复跑」，也不因此判非法。
    """
    mode = (record or {}).get("evidence_mode") or "not_observed"
    return mode if mode in EVIDENCE_MODES else "not_observed"


def evidence_grade_of(record: dict) -> str:
    """证据档位（`executed` ⇒ `full`；其余 ⇒ `reduced`）。"""
    return "full" if effective_mode(record) == "executed" else "reduced"


def validate_evidence(record: dict, *, audits_dir: Path | None = None,
                      cases_dir: Path | None = None) -> list[str]:
    """审计记录的**输入校验**（AC-22 / AC-21）—— 返回问题串列表（空 = 通过）。

    校验内容：

    1. `evidence_mode` 合法（缺 ⇒ `not_observed`）；
    2. **双向**：`evidence_mode == executed` ⟺ `reproduce.log` 存在且 `exit_code == 0`
       —— 只声明不落地（冒充复跑）判红；落地了却声明「静态审读」也判红（自贬不豁免）；
    3. log 的 sha256 与记录一致（记录/日志被改 ⇒ 判红）；
    4. 每条 finding 必须带 `oracle_sha`；`cases_dir` 给定时，该 sha 必须等于
       **当前** `criteria_hash.oracle_sha(case_path)`（⇒ 改判据不重审 ⇒ 判红）。
    5. **会话独立性**：`audit_frame_version >= 2` 的帧必须带 `author_session_id` 与
       `auditor_session_id`，且两者**相异**（只判会话 id；**不**比对 `opencode_sha` /
       `model` / `timestamp` —— 1-operator 下会把合法审计判红）。旧帧**不追溯**。

    ⚠ 「清单外 case 文件不存在」的 finding（存量 CS 用例）**跳过**比对 —— 无从比对，
    不按「不符」处理（fail-closed 只对**可判定**项生效）。
    """
    problems: list[str] = []
    if not isinstance(record, dict):
        return ["审计记录必须是对象（含 findings 的审计记录形态）"]

    raw_mode = record.get("evidence_mode")
    if raw_mode is not None and raw_mode not in EVIDENCE_MODES:
        problems.append(f"evidence_mode 非法: {raw_mode!r}（须 ∈ {list(EVIDENCE_MODES)}）")
        return problems
    mode = effective_mode(record)

    log_name = record.get("reproduce_log")
    log_path: Path | None = None
    if log_name:
        base = Path(audits_dir) if audits_dir else Path(".")
        log_path = base / log_name
    exists = bool(log_path is not None and log_path.is_file())
    exit_code = _log_exit_code(log_path) if exists and log_path is not None else None
    log_ok = exists and exit_code == 0

    if mode == "executed":
        if not exists:
            problems.append("evidence_mode=executed 但 reproduce.log 不存在（不得冒充复跑）")
        elif exit_code != 0:
            problems.append(
                f"evidence_mode=executed 但 reproduce.log 的 exit_code={exit_code}（须 0）")
        else:
            actual = hashlib.sha256(log_path.read_bytes()).hexdigest()
            if record.get("reproduce_log_sha256") != actual:
                problems.append("reproduce.log 的 sha256 与记录不符（记录或日志被改过）")
    elif log_ok:
        problems.append(
            f"reproduce.log 存在且 exit_code=0 ⇒ evidence_mode 必须是 executed（现为 {mode}）")

    for finding in record.get("findings") or []:
        oracle_id = finding.get("oracle_id")
        sha = finding.get("oracle_sha")
        if not sha:
            # AC-22 之前的老记录没有 `oracle_sha` 字段 ⇒ 不追溯要求（但**有则必校**）。
            if "evidence_mode" in record:
                problems.append(f"finding {oracle_id} 缺 oracle_sha（AC-21）")
            continue
        if cases_dir is None:
            continue
        case_path = Path(cases_dir) / f"{oracle_id}.json"
        if not case_path.is_file():
            continue  # 存量 case 不在本目录 ⇒ 无从比对（跳过，不判红）
        from harness.eval import criteria_hash  # 局部导入：避免模块级互相依赖
        current = criteria_hash.oracle_sha(case_path)
        if sha != current:
            problems.append(
                f"{oracle_id}: 记录的 oracle_sha 与当前 oracle 不一致（改了判据未重审）")

    # ⚠ **会话独立性**（ADR-0003 决策 3 ⑧「`auditor ≠ author`」的机判化）：
    # 只判「**会话 id 相异**」。
    # ⚠ **不做** `opencode_sha` / `model` / `timestamp` 三字段比对 —— 1-operator 配置下
    #   两个独立会话用同一二进制、同一模型是常态 ⇒ 要求不同会把**合法审计判红**；
    #   `timestamp` 不同恒真（空话）。
    # ⚠ 旧帧（无 `audit_frame_version`）**不追溯要求**（与 AC-21 `oracle_sha` 同款处理：
    #   老记录缺字段不追溯，但**有则必校**）。
    if (record.get("audit_frame_version") or 0) >= 2:
        author_sid = record.get("author_session_id")
        auditor_sid = record.get("auditor_session_id")
        if not author_sid or not auditor_sid:
            problems.append("audit_frame_version>=2 但缺 author_session_id / auditor_session_id"
                            "（会话独立性证据缺失）")
        elif author_sid == auditor_sid:
            problems.append(f"author_session_id == auditor_session_id（{author_sid}）"
                            " ⇒ 审计会话与作者会话必须相异")

    return problems
