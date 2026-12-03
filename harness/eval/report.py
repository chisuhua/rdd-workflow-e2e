"""双路径对照报告生成器（ADR-0008 决策 3/4/5/8）。

⚠ **与 `harness/run.py` 的 `report`（O 层指标报告）是两类不同的报告**：本模块产出
`dual-path-report.json` / `dual-path-report.md`，对应的是「双路径对照」的测量契约，
不是单次 run 的指标报告。

三条设计主线（详见 `openspec/changes/harness-report/design.md`）：

1. **不排名可证** —— 报告每层 key 集**闭集**（`REPORT_EXACT_KEYS` / `FIXTURE_EXACT_KEYS`），
   未知 key ⇒ 报错；数值只允许出现在枚举过的聚合字段。key 黑名单（`FORBIDDEN_KEYS`）只是
   **附加断言**，不是保证（黑名单既会因 ADR 字面的 `same-score-different-behavior` 与
   `sub_scores` 自伤，也会漏掉 `delta.value` 这类命名）。
2. **输入 fail-closed** —— fixture 缺 / 多 / 类型错都报错，**不补默认值**、不产出半成品。
3. **`§1.4` 类隔离不适用** —— 派生集只约束 solver 会话（ADR-0006 §1.4）；生成器与 fixture 不受遮蔽断言约束。

⚠ schema 是**数据**（下面的常量），校验器是通用函数：**先写 schema，再据它手写 fixture**
（防「照输出形状写输入」—— 那样一旦生成器有 bug，fixture 会一起错，测不出输入契约不符）。
"""

from __future__ import annotations

import fnmatch
import hashlib
import json

SCHEMA_VERSION = 3

#: 成本来源的闭集（ADR-0005 §6.2(2)）。
COST_SOURCES = frozenset({"session_db", "provider_api", "none"})

#: 流程层取值的**闭集**（四值）。
#: ⚠ 「不适用」**只**由「声明 false」或 W0 产生；「声明 true 但无产出」⇒「缺产出」
#: （否则用占位符替换占位符、把失败信号吞掉）。
PROCESS_VERDICTS = frozenset({"pass", "不达标", "不适用", "缺产出"})

#: 按臂聚合流程层取值的**优先级**（最严重优先）。
PROCESS_AGGREGATION_ORDER = ("不达标", "缺产出", "pass")

#: ADR-0008 决策 4「阈值由实施层写死」—— **本值即实施层写死**。
#: 语义：overlay 诱发失败被对称剔除的占比 `>=` 本值 ⇒ 该 run 判不可用（`unusable = True`）。
OVERLAY_EXCLUDED_RATIO_MAX = 0.20

ARMS = frozenset({"W0", "W1", "W2"})

#: 参照臂（ADR-0008 决策 1：W0 = 无阶段编排）。报告把 `arm_order[0]` 当参照臂
#: 并强制其 `prompt_driven` / `stage_artifacts` 为「不适用」⇒ 首位不是它就会
#: **静默错指**，故 `validate_fixture` 对该条件 fail-closed。
REFERENCE_ARM = "W0"

#: 结论字段取值域（ADR-0008 决策 8 的固定词表）。
VERDICTS = frozenset({"归属声明修订", "判据修订", "列入观察", "无结论"})

#: 结论的类型（让「Δ」可表达 —— 否则「partial 不得产出 Δ」既不可违反也不可测）。
CONCLUSION_KINDS = frozenset({"delta", "compliance", "limitation"})

#: 流程层在参照臂上的取值（ADR-0008 :216 —— W0 的 prompt 驱动类与阶段工件类**不适用**）。
NOT_APPLICABLE = "不适用"

#: 附加断言（**不是**保证 —— 保证是下面的闭集 schema）。
FORBIDDEN_KEYS = frozenset(
    {"score", "total", "total_score", "rank", "ranking", "leaderboard", "overall"}
)

#: 输入 fixture 的闭集 key 集（未声明 key ⇒ 报错）。
FIXTURE_EXACT_KEYS: dict[str, set[str]] = {
    "": {"run", "trials", "taskset"},
    "run": {
        "run_id", "partial", "arm_order",
        "planned_trials", "trials_executed", "max_trials",
        "wall_clock_cap_s", "wall_clock_s",
        "cost",
    },
    "run.cost": {"budget_usd", "cost_usd_actual", "cost_coverage", "cost_source"},
    "trial": {
        "task_id",
        "arm",
        "interrupted_by_path_switch",
        "overlay_induced_failure",
        "task_orchestration_intrinsic",
        "intrinsic_reason",
        "artifacts_domain",
        "task_layer",
        "process_layer",
    },
    "trial.artifacts_domain": {"include", "exclude"},
    "trial.task_layer": {"oracle_passed", "changed_files", "sub_scores"},
    "trial.process_layer": {"host_enforced", "prompt_driven", "stage_artifacts"},
}

#: 输入 run 的**版本标记字段**（落在 fixture 的 `taskset` 段）。
#:
#: ⚠ **跨版本配对一律拒绝**（此前只是文档约束 ⇒ 「不得采用」无强制力）：
#: 同一报告的各输入 run 的这两个标记必须**两两相等**。
#: ⚠ **不与仓内当前哈希比较**（那会让历史 fixture 全红）⇒ 只做**输入之间**的比对。
VERSION_FIELDS: tuple[str, ...] = ("schema_version", "taskset_version")

#: 报告（默认产物）的闭集 key 集。
REPORT_EXACT_KEYS: dict[str, set[str]] = {
    "": {
        "schema_version",
        "generated_at",
        "input_sha256",
        "runs",
        "pairs",
        "flip_counts",
        "task_layer",
        "process_layer",
        "conclusions",
        "limitations",
        "pair_sources",
    },
    "pairs.side": {
        "candidates",
        "paired",
        "excluded",
        "unpaired_missing_arm",
        "unusable",
        "overlay_excluded_ratio",
        "overlay_excluded_ratio_threshold",
    },
    "flip_counts.side": {
        "improved",
        "regressed",
        "same",
        "rejected_same_score_different_behavior",
    },
    "task_layer": {"w1_vs_w2", "w0_vs_w12", "taskset_size", "cases"},
    "process_layer": {
        "host_enforced",
        "prompt_driven",
        "stage_artifacts",
        "safety_invariants",
    },
    "conclusion": {"id", "kind", "verdict", "basis_refs", "evidence"},
    "limitations": {
        "blindness",
        "permission_deny",
        "denominators",
        "excluded_counts",
        "partial_runs",
        "process_layer_violations",
        "eval_domain_frozen",
        "cross_boundary",
    },
    "run": {
        "run_id", "partial", "arm_order", "fixture_sha256", "task_count",
        "planned_trials", "trials_executed", "max_trials",
        "wall_clock_cap_s", "wall_clock_s", "cost",
    },
}


class ReportError(Exception):
    """输入或结构违规（fail-closed：不产出半成品报告）。"""


def _exact_key_check(obj: dict, keys: set[str], where: str) -> None:
    if not isinstance(obj, dict):
        raise ReportError(f"{where}: 必须是对象，实际 {type(obj).__name__}")
    unknown = set(obj) - keys
    if unknown:
        raise ReportError(f"{where}: 未声明的 key {sorted(unknown)}")
    missing = keys - set(obj)
    if missing:
        raise ReportError(f"{where}: 缺必填 key {sorted(missing)}")


def validate_fixture(fixture: dict) -> None:
    """输入 fixture 的 fail-closed 校验：缺 / 多 / 类型错都报错。"""
    _exact_key_check(fixture, FIXTURE_EXACT_KEYS[""], "fixture")
    run = fixture["run"]
    _exact_key_check(run, FIXTURE_EXACT_KEYS["run"], "fixture.run")
    _exact_key_check(run["cost"], FIXTURE_EXACT_KEYS["run.cost"], "fixture.run.cost")
    if not isinstance(run["partial"], bool):
        raise ReportError("fixture.run.partial 必须是 bool")

    planned = run["planned_trials"]
    executed = run["trials_executed"]
    max_trials = run["max_trials"]
    cap = run["wall_clock_cap_s"]
    wall = run["wall_clock_s"]

    def _is_number(value) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    if not isinstance(planned, int) or isinstance(planned, bool) or planned < 0:
        raise ReportError("fixture.run.planned_trials 必须是 >=0 的整数")
    if not isinstance(executed, int) or isinstance(executed, bool) or executed < 0:
        raise ReportError("fixture.run.trials_executed 必须是 >=0 的整数")
    if executed > planned:
        raise ReportError("fixture.run.trials_executed 不得大于 planned_trials")
    if max_trials is not None and executed > max_trials:
        raise ReportError("fixture.run.trials_executed 不得大于 max_trials（安全帽）")
    if max_trials is not None and (
        not isinstance(max_trials, int) or isinstance(max_trials, bool) or max_trials < 0
    ):
        raise ReportError("fixture.run.max_trials 必须是 null 或 >=0 的整数")
    if cap is not None and (not _is_number(cap) or cap < 0):
        raise ReportError("fixture.run.wall_clock_cap_s 必须是 null 或 >=0 的数值")
    if not _is_number(wall) or wall < 0:
        raise ReportError("fixture.run.wall_clock_s 必须是 >=0 的数值")

    cost = run["cost"]
    if not _is_number(cost["budget_usd"]):
        raise ReportError("fixture.run.cost.budget_usd 必须是数值")

    coverage = cost["cost_coverage"]
    actual = cost["cost_usd_actual"]
    source = cost["cost_source"]
    if not _is_number(coverage) or not 0 <= coverage <= 1:
        raise ReportError("fixture.run.cost.cost_coverage 必须是 [0,1] 内的数值")
    if not isinstance(source, str) or source not in COST_SOURCES:
        raise ReportError(
            f"fixture.run.cost.cost_source 非法: {source!r}（合法值: {sorted(COST_SOURCES)}）"
        )
    if actual is not None and not _is_number(actual):
        raise ReportError("fixture.run.cost.cost_usd_actual 必须是 null 或数值")
    if (coverage == 0) != (actual is None):
        raise ReportError(
            "fixture.run.cost: coverage=0 与 cost_usd_actual=null 必须双向等价"
            "（不可得写 null，不得写 0）"
        )
    if coverage == 0 and source != "none":
        raise ReportError("fixture.run.cost: observed==0 ⇒ cost_source 必须是 'none'")
    if coverage > 0 and source == "none":
        raise ReportError("fixture.run.cost: observed>0 时 cost_source 不得为 'none'")

    order = run["arm_order"]
    if not isinstance(order, list) or len(set(order)) != len(order):
        raise ReportError(f"fixture.run.arm_order 有重复或非列表: {order}")
    if set(order) - ARMS:
        raise ReportError(f"fixture.run.arm_order 含未知臂: {sorted(set(order) - ARMS)}")
    if order[0] != REFERENCE_ARM:
        raise ReportError(
            f"fixture.run.arm_order[0] 必须是参照臂 {REFERENCE_ARM!r}（实际 {order[0]!r}）"
            f" —— build_process_layer 把首位当参照臂并强制其两项为「不适用」，"
            f"错位会静默错指（ADR-0008 决策 5）"
        )

    if not isinstance(fixture["trials"], list) or not fixture["trials"]:
        raise ReportError("fixture.trials 为空（空 fixture 不得产出『全部通过』的报告）")

    for i, trial in enumerate(fixture["trials"]):
        where = f"trials[{i}]"
        _exact_key_check(trial, FIXTURE_EXACT_KEYS["trial"], where)
        if trial["arm"] not in order:
            raise ReportError(f"{where}.arm={trial['arm']!r} 不在 arm_order 内")
        _exact_key_check(
            trial["artifacts_domain"], FIXTURE_EXACT_KEYS["trial.artifacts_domain"],
            f"{where}.artifacts_domain",
        )
        _exact_key_check(
            trial["task_layer"], FIXTURE_EXACT_KEYS["trial.task_layer"], f"{where}.task_layer"
        )
        _exact_key_check(
            trial["process_layer"], FIXTURE_EXACT_KEYS["trial.process_layer"],
            f"{where}.process_layer",
        )
        for _field in ("host_enforced", "prompt_driven", "stage_artifacts"):
            _value = trial["process_layer"][_field]
            if _value not in PROCESS_VERDICTS:
                raise ReportError(
                    f"{where}.process_layer.{_field} 取值非法: {_value!r}"
                    f"（合法值: {sorted(PROCESS_VERDICTS)}）"
                )
        if not isinstance(trial["task_layer"]["oracle_passed"], bool):
            raise ReportError(f"{where}.task_layer.oracle_passed 必须是 bool")
        if not isinstance(trial["task_layer"]["changed_files"], list):
            raise ReportError(f"{where}.task_layer.changed_files 必须是列表")
        if not isinstance(trial["task_layer"]["sub_scores"], dict):
            raise ReportError(f"{where}.task_layer.sub_scores 必须是对象")
        if trial["task_orchestration_intrinsic"] and not trial["intrinsic_reason"]:
            raise ReportError(f"{where}: intrinsic=true 但 intrinsic_reason 为空")

    # `partial` 必须与截断事实**双向一致**（ADR-0005 §6.2(4)；不再用美元值判定）。
    truncated = (executed < planned) or (cap is not None and wall >= cap)
    if run["partial"] != truncated:
        raise ReportError(
            "fixture.run: partial 与截断事实不一致 "
            f"(partial={run['partial']}, executed={executed}, planned={planned}, "
            f"wall_clock_s={wall}, wall_clock_cap_s={cap})"
        )


# ── 归一化 ────────────────────────────────────────────────────────────────


def _declared_versions(fixtures: list[dict], field: str) -> list:
    """各输入 fixture 声明的版本值（`None` = 未声明）。"""
    return [(f.get("taskset") or {}).get(field) for f in fixtures]


def check_version_pairing(fixtures: list[dict]) -> list[str]:
    """跨版本配对**自动拒绝**（fail-closed）—— 返回问题串列表（空 = 通过）。

    规则（两个字段各自独立判定）：

    1. **全部未声明** ⇒ 放行（不是「混读」）⇒ 但 `limitations.cross_boundary` 须
       如实写明「本报告的输入未携带版本标记 ⇒ 跨版本配对未被机判」（**不冒充已强制**）；
    2. **部分声明** ⇒ 判红（有声明的 run 与没声明的 run 混在一起 ⇒ 无法判定可比）；
    3. **全部声明但取值不全相等** ⇒ 判红（这才是真正的「跨版本混读」）。

    ⚠ **不与仓内当前哈希比较**（那会让历史 fixture 全红）⇒ 只做**输入之间**的比对。
    """
    problems: list[str] = []
    for field in VERSION_FIELDS:
        declared = _declared_versions(fixtures, field)
        present = [v for v in declared if v is not None]
        if not present:
            continue
        if len(present) != len(declared):
            missing = [f.get("run", {}).get("run_id", "?")
                       for f, v in zip(fixtures, declared) if v is None]
            problems.append(
                f"taskset.{field}: 部分输入 run 未声明版本（run_id={missing}）"
                "⇒ 与已声明版本的 run 混读 ⇒ 拒绝")
            continue
        if len({str(v) for v in present}) > 1:
            problems.append(
                f"taskset.{field}: 输入 run 版本不一致 {sorted({str(v) for v in present})}"
                " ⇒ 跨版本配对一律拒绝")
    # ⚠ **声明不完整 ⇒ 拒绝**（防「键名打错 ⇒ 静默落入未声明分支」）：
    # `taskset` 段**非空** ⇒ 必须**含**两个版本键且**值非 null**（缺任一 = 键名拼错或声明残缺
    # ⇒ 不可判定）。⚠ `null` 值与缺键同等对待（null 永不参与比对 ⇒ 会被 `_declared_versions`
    # 读成「未声明」⇒ 若放过则报告会隐含声称「配对已机判」）。
    # `taskset` 段为空 / 缺 ⇒ **未声明** ⇒ 放行（历史 fixture 形态）＋ `cross_boundary` 如实声明。
    for f in fixtures:
        taskset = f.get("taskset") or {}
        if not taskset:
            continue
        absent = [field for field in VERSION_FIELDS if taskset.get(field) is None]
        if absent:
            problems.append(
                f"taskset 段非空但缺 {absent}（run_id={f.get('run', {}).get('run_id', '?')}）"
                "⇒ 版本声明不完整（键名拼错？）⇒ 拒绝")
    return problems


def version_declared(fixtures: list[dict]) -> bool:
    """本报告的输入是否**携带**了版本标记（用于 `cross_boundary` 的如实声明）。"""
    return any(v is not None for field in VERSION_FIELDS
               for v in _declared_versions(fixtures, field))


def _normalize_path(p: str) -> str:
    """路径归一化：`\\` → `/`、去 `./` 前缀、去尾 `/`（ADR-0008 :109 的比较域口径）。"""
    p = p.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    stripped = p.rstrip("/")
    return stripped or p


def _norm_sub_scores(scores: dict) -> tuple:
    """`sub_scores` 按 `sorted(items)` 比较 —— 键序无关（否则误判「向量不同」）。"""
    return tuple(sorted(scores.items()))


def _in_domain(path: str, domain: dict) -> bool:
    p = _normalize_path(path)
    if any(fnmatch.fnmatchcase(p, _normalize_path(x)) for x in domain.get("exclude", [])):
        return False
    return any(fnmatch.fnmatchcase(p, _normalize_path(x)) for x in domain.get("include", []))


# ── 配对分类 ──────────────────────────────────────────────────────────────


def _group_by_task(trials: list[dict]) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {}
    for t in trials:
        out.setdefault(t["task_id"], {})[t["arm"]] = t
    return out


def build_pairs(by_task: dict[str, dict[str, dict]], arm_order: list[str]) -> dict:
    """按 task 分类 → 计数器。⚠ overlay **任一侧**触发 ⇒ 两臂同时退出（ADR :107 禁止单边剔除）。"""
    candidates = len(by_task)
    excluded = {"path_switch": 0, "intrinsic": 0, "overlay": 0}
    unpaired = 0
    paired = 0
    for rows in by_task.values():
        if set(rows) != set(arm_order):
            unpaired += 1
            continue
        values = list(rows.values())
        if any(t["interrupted_by_path_switch"] for t in values):
            excluded["path_switch"] += 1
            continue
        if any(t["overlay_induced_failure"] for t in values):
            excluded["overlay"] += 1
            continue
        if any(t["task_orchestration_intrinsic"] for t in values):
            excluded["intrinsic"] += 1
            continue
        paired += 1
    ratio = (excluded["overlay"] / candidates) if candidates else 0.0
    return {
        "candidates": candidates,
        "paired": paired,
        "excluded": excluded,
        "unpaired_missing_arm": unpaired,
        "unusable": ratio >= OVERLAY_EXCLUDED_RATIO_MAX,
        "overlay_excluded_ratio": ratio,
        "overlay_excluded_ratio_threshold": OVERLAY_EXCLUDED_RATIO_MAX,
    }


FLIP_CLASSES = (
    "improved",
    "regressed",
    "same",
    "rejected_same_score_different_behavior",
)


def classify_flip(a_row: dict, b_row: dict) -> str:
    """四类之一。⚠「同分但行为不同」= **拒收类**（独立于三类结果，不进 Δ）。"""
    a_passed = a_row["task_layer"]["oracle_passed"]
    b_passed = b_row["task_layer"]["oracle_passed"]
    if a_passed != b_passed:
        return "improved" if b_passed else "regressed"
    domain = a_row["artifacts_domain"]
    a_in = {_normalize_path(p) for p in a_row["task_layer"]["changed_files"] if _in_domain(p, domain)}
    b_in = {_normalize_path(p) for p in b_row["task_layer"]["changed_files"] if _in_domain(p, domain)}
    subs_differs = _norm_sub_scores(a_row["task_layer"]["sub_scores"]) != _norm_sub_scores(
        b_row["task_layer"]["sub_scores"]
    )
    if a_in != b_in or subs_differs:
        return "rejected_same_score_different_behavior"
    return "same"


#: Markdown 的固定章节（**唯一真源之一**；另一处是 `template.golden.md` —— 两处独立、改其一即红）。
SECTIONS: tuple[str, ...] = (
    "1. 输入与可复算性",
    "2. 任务层（跨臂配对）",
    "3. 参照臂 ↔ 主比较两臂（单独成表）",
    "4. 流程层（各臂各自合规）",
    "5. 结论（受限词表）",
    "6. 局限与分母声明",
)


def _walk_keys(obj) -> list[str]:
    """递归收集所有 dict 的 key（用于附加的黑名单断言）。"""
    keys: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.append(k)
            keys.extend(_walk_keys(v))
    elif isinstance(obj, list):
        for item in obj:
            keys.extend(_walk_keys(item))
    return keys


def resolve_pointer(doc, ref: str):
    """解析 RFC 6901 JSON pointer（`/a/b/0`）。悬空 ⇒ `ReportError`。"""
    if not ref.startswith("/"):
        raise ReportError(f"basis_ref 必须是 JSON pointer: {ref!r}")
    cur = doc
    for token in ref.split("/")[1:]:
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            try:
                cur = cur[int(token)]
            except (ValueError, IndexError):
                raise ReportError(f"basis_ref 悬空: {ref!r}") from None
        elif isinstance(cur, dict):
            if token not in cur:
                raise ReportError(f"basis_ref 悬空: {ref!r}")
            cur = cur[token]
        else:
            raise ReportError(f"basis_ref 悬空: {ref!r}")
    return cur


def _canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _anonymize(fixtures: list[dict]) -> tuple[list[dict], dict[str, str], dict[str, str]]:
    order: list[str] = []
    for f in fixtures:
        for arm in f["run"]["arm_order"]:
            if arm not in order:
                order.append(arm)
    arm_map = {f"arm_{i + 1}": arm for i, arm in enumerate(order)}
    reverse = {v: k for k, v in arm_map.items()}
    return order, arm_map, reverse


def _aggregate_process_verdicts(values: set[str]) -> str:
    """按臂聚合流程层取值（优先级：不达标 > 缺产出 > pass > 不适用）。

    ⚠ 空集 ⇒ 「unknown」（该臂该字段一个取值都没有 —— **不是**「不适用」：
    「不适用」只由「声明 false」或 W0 产生）。
    """
    for verdict in PROCESS_AGGREGATION_ORDER:
        if verdict in values:
            return verdict
    return "不适用" if values else "unknown"


def build_process_layer(by_task: dict[str, dict[str, dict]], arm_order: list[str]) -> dict:
    """流程层：三组按臂取值 + `safety_invariants`（不一致 ⇒ 判红，ADR :217）。"""
    def per_arm(field: str, *, strict: bool) -> dict[str, str]:
        """按臂取流程层取值。

        ⚠ `strict=True`（仅 `host_enforced`）⇒ 同臂内跨 task 取值必须唯一，
        否则抛错（安全不变量：各臂应当一致）。
        ⚠ `strict=False`（`prompt_driven` / `stage_artifacts`）⇒ 按**优先级聚合**
        （不达标 > 缺产出 > pass > 不适用）：这两项的取值**随任务分派**
        （case 声明 + 该 task 的工作区事实）⇒ 同臂跨 task 不同是**正常**的，
        原来的唯一性断言对它们本就误报 ⇒ 会让「同臂跑 ≥2 个 task」的报告产不出来。
        """
        out: dict[str, str] = {}
        for arm in arm_order:
            values = {
                rows[arm]["process_layer"][field]
                for rows in by_task.values()
                if arm in rows
            }
            if strict and len(values) > 1:
                raise ReportError(f"process_layer.{field} 在臂 {arm} 内不一致: {sorted(values)}")
            out[arm] = _aggregate_process_verdicts(values)
        return out

    host = per_arm("host_enforced", strict=True)
    if len(set(host.values())) > 1:
        raise ReportError(
            f"safety_invariants 不一致（host_enforced）：{host} —— ADR-0008 :217 要求各臂一致，不一致 ⇒ 判红"
        )
    prompt = per_arm("prompt_driven", strict=False)
    stage = per_arm("stage_artifacts", strict=False)
    # 首个臂 = 参照臂（ADR-0008 决策 5）。`build()` 传入的是**匿名化后**的臂序
    # （W0 → arm_1），故这里必须取 `arm_order[0]`；真实臂序首位是 W0 由
    # `validate_fixture` 的 REFERENCE_ARM 校验保证。
    reference_arm = arm_order[0]
    prompt[reference_arm] = NOT_APPLICABLE
    stage[reference_arm] = NOT_APPLICABLE
    return {
        "host_enforced": host,
        "prompt_driven": prompt,
        "stage_artifacts": stage,
        "safety_invariants": {"consistent": True, "mismatches": []},
    }


def build(fixtures, *, generated_at: str, reveal: dict | None = None, sections=None) -> dict:
    """生成报告（JSON 唯一真源）。

    - `fixtures`：单个 fixture 或其列表（多 run ⇒ 按 `task_id` 补配）；
    - `reveal`：`{revealed_by, revealed_at, reason}` ⇒ 追加 `arm_map` 与 `reveal`；
    - 任何输入违规 ⇒ `ReportError`（**不产出半成品**）。
    """
    if isinstance(fixtures, dict):
        fixtures = [fixtures]
    fixtures = list(fixtures)
    if not fixtures:
        raise ReportError("没有输入 fixture")
    for fixture in fixtures:
        validate_fixture(fixture)

    # ⚠ **跨版本配对自动拒绝**（此前只是文档约束 ⇒「不得采用」无强制力）：
    # 各输入 run 的版本标记必须两两相等，不等即**不产出半成品报告**。
    version_problems = check_version_pairing(fixtures)
    if version_problems:
        raise ReportError("跨版本配对拒绝：" + "；".join(version_problems))

    # ── 冲突检测：(task_id, arm) 在不同 run 中结果必须一致 ──
    seen: dict[tuple[str, str], tuple[str, tuple]] = {}
    for fixture in fixtures:
        run_id = fixture["run"]["run_id"]
        for t in fixture["trials"]:
            sig = (
                t["task_layer"]["oracle_passed"],
                tuple(sorted(_normalize_path(p) for p in t["task_layer"]["changed_files"])),
                _norm_sub_scores(t["task_layer"]["sub_scores"]),
            )
            key = (t["task_id"], t["arm"])
            if key in seen and seen[key][1] != sig:
                raise ReportError(
                    f"({t['task_id']}, {t['arm']}) 在两个 run 中结果不同"
                    f"（{seen[key][0]} vs {run_id}）—— 补配冲突"
                )
            seen[key] = (run_id, sig)

    order, arm_map, reverse = _anonymize(fixtures)
    anon_order = [reverse[a] for a in order]

    # ── 合并（匿名化 arm；收集 pair_sources）──
    merged: list[dict] = []
    pair_sources: dict[str, list[str]] = {}
    for fixture in fixtures:
        run_id = fixture["run"]["run_id"]
        for t in fixture["trials"]:
            anon = dict(t)
            anon["arm"] = reverse[t["arm"]]
            merged.append(anon)
            sources = pair_sources.setdefault(t["task_id"], [])
            if run_id not in sources:
                sources.append(run_id)

    by_task = _group_by_task(merged)

    # ── 配对side：main（全 taskset）/ w0（有参照臂数据的子集）──
    w0_by_task = {
        tid: rows for tid, rows in by_task.items() if anon_order[0] in rows
    }
    pairs = {
        "main": build_pairs(by_task, anon_order),
        "w0": build_pairs(w0_by_task, anon_order),
    }

    # ── 四类翻转（唯一计数源）──
    flips: dict[str, dict[str, int]] = {}
    for side, table in (("main", by_task), ("w0", w0_by_task)):
        counts = {c: 0 for c in FLIP_CLASSES}
        for rows in table.values():
            if set(rows) != set(anon_order):
                continue
            values = list(rows.values())
            if any(t["interrupted_by_path_switch"] for t in values):
                continue
            if any(t["overlay_induced_failure"] for t in values):
                continue
            if any(t["task_orchestration_intrinsic"] for t in values):
                continue
            # 主比较：第 2 臂 vs 第 3 臂（W1 ↔ W2）；w0 side 用参照臂 vs 第 3 臂
            a_arm, b_arm = (anon_order[1], anon_order[2]) if side == "main" else (anon_order[0], anon_order[2])
            counts[classify_flip(rows[a_arm], rows[b_arm])] += 1
        assert sum(counts.values()) == pairs[side]["paired"] or side == "w0", (side, counts)
        flips[side] = counts

    # ── 流程层 ──
    process_layer = build_process_layer(by_task, anon_order)

    # ── 局限与分母声明 ──
    partial_runs = [f["run"]["run_id"] for f in fixtures if f["run"]["partial"]]
    intrinsic_count = pairs["main"]["excluded"]["intrinsic"]
    tasks_n = len(by_task)
    n1_note = (
        "；n=1 ⇒ Δ **无分辨率意义**（1/1 = 100pp，5pp 阈值对其无抑制；"
        "任一对称剔除即 paired=0 ⇒ 无 Δ）"
        if tasks_n == 1
        else ""
    )
    limitations = {
        "blindness": (
            "臂不可完全盲化：skill 列表可反推（ADR-0008 决策 6）；"
            "且轻量档下 **API key 对 solver 进程可达** ⇒ 理论上可自行调 API 做额外的事，臂间差异可能失真；"
            "真跑的遮蔽断言集只覆盖事实可得子集（skill 列表快照 / 软链存在性 / PATH / env），"
            "`rdd_call_success_count` / `unknown_skill_probe_result` 两项**未覆盖**"
        ),
        "permission_deny": (
            "权限拒绝事件进 trace，污染工具错误协变量（ADR-0008 :194；仅用于零 skill 需求任务）"
        ),
        # ⚠ 「不达标」必须**有人处理**（否则判红无声消失）⇒ 单列进 limitations。
        "process_layer_violations": [
            f"{arm} {field}: {value}"
            for field in ("prompt_driven", "stage_artifacts")
            for arm, value in sorted(process_layer[field].items())
            if value == "不达标"
        ],
        "denominators": (
            f"剔除 task_orchestration_intrinsic 的 {intrinsic_count} 个任务 ⇒ 编排增量被低估（保守方向）；"
            f"参照臂配对分母 {pairs['w0']['paired']} ≠ 主配对分母 {pairs['main']['paired']}，Δ 不可直接相减；"
            f"tasks_n={tasks_n}{n1_note}；"
            "对称剔除敏感性：任一次对称整对剔除（path_switch / overlay / intrinsic）都会清空 Δ"
            "（n=1 时剔除一次即 paired=0 ⇒ 无 Δ ⇒ 这是预期结果，不是失败）"
        ),
        "excluded_counts": {
            "path_switch": pairs["main"]["excluded"]["path_switch"],
            "intrinsic": pairs["main"]["excluded"]["intrinsic"],
            "overlay": pairs["main"]["excluded"]["overlay"],
            "unpaired_missing_arm": pairs["main"]["unpaired_missing_arm"],
        },
        "partial_runs": partial_runs,
        # ⚠ **收缩的结论效力冻结**（ADR-0008 决策 4 · 2026-12-02 激活修订）：
        # ④b 真模型证据未做 ⇒ 对冲在真实模型下**未验证** ⇒ 收缩后的 verdict **不得**用于归属决策。
        # ⚠ 本键是**固定文本声明**（消费方文档约束，**无机械强制**）；⚠ 它**不是** ④b 的证据替代物；
        # ⚠ 取值须随 ④b 状态**可区分**（补做后改为「④b 已完成（run_id）」，不得保留旧文本）。
        "eval_domain_frozen": (
            "求值域收缩已按 (case, 臂) 作用域激活（schema_version>=3）；"
            "⚠ **④b 真模型证据未做** ⇒ 流程层对冲在真实模型下**未验证** ⇒ "
            "收缩后的 verdict **不得**用于任何归属决策或阈值判定（结论效力**冻结**；机制已激活且不回退）；"
            "⚠ 本声明**不是** ④b 的证据替代物"
        ),
        "cross_boundary": (
            "跨 `schema_version` / `taskset_version` 的配对**一律拒绝**"
            "（**机判**：同一报告的各输入 run 版本标记必须两两相等，不等即 `ReportError`）；"
            "本 run 的口径边界以 `taskset_version`（判据/用例集指纹）为**可核对标记**；"
            "⚠ **两个跳变成因**须同时点名：① 扩量（case 增删 ⇒ `taskset_version` 跳变）"
            "② 判据实现纳入哈希（known-gaps #22 ⇒ `criteria_version` 跳变）"
            + ("" if version_declared(fixtures) else
               "；⚠ 本报告的输入**未携带**版本标记 ⇒ 跨版本配对**未被机判**")
        ),
    }

    # ── 结论 ──
    non_partial_runs = [f["run"]["run_id"] for f in fixtures if not f["run"]["partial"]]
    conclusions: list[dict] = []
    if pairs["main"]["paired"] >= 1 and non_partial_runs:
        paired_tasks = sorted(
            tid
            for tid, rows in by_task.items()
            if set(rows) == set(anon_order)
            and not any(t["interrupted_by_path_switch"] for t in rows.values())
            and not any(t["overlay_induced_failure"] for t in rows.values())
            and not any(t["task_orchestration_intrinsic"] for t in rows.values())
        )
        conclusions.append(
            {
                "id": "C1",
                "kind": "delta",
                "verdict": "列入观察",
                "basis_refs": ["/pairs/main/paired", "/flip_counts/main/improved"],
                "evidence": {
                    "task_ids": paired_tasks,
                    "run_ids": non_partial_runs,
                    "tasks_n": len(by_task),
                    # ⚠ n=1 的 Δ 无分辨率意义 ⇒ 任何 Δ 引用无效（ADR-0008 决策 4 的期待管理）
                    "no_decision_use": len(by_task) == 1,
                },
            }
        )
    conclusions.append(
        {
            "id": f"C{len(conclusions) + 1}",
            "kind": "compliance",
            "verdict": "无结论",
            "basis_refs": ["/process_layer/safety_invariants"],
            "evidence": {"task_ids": [], "run_ids": [f["run"]["run_id"] for f in fixtures]},
        }
    )
    conclusions.append(
        {
            "id": f"C{len(conclusions) + 1}",
            "kind": "limitation",
            "verdict": "列入观察",
            "basis_refs": ["/limitations/blindness"],
            "evidence": {"task_ids": [], "run_ids": []},
        }
    )

    # ── runs / 指纹 ──
    runs = []
    for fixture in fixtures:
        runs.append(
            {
                "run_id": fixture["run"]["run_id"],
                "partial": fixture["run"]["partial"],
                "arm_order": [reverse[a] for a in fixture["run"]["arm_order"]],
                "fixture_sha256": _sha(_canonical(fixture)),
                "task_count": len({t["task_id"] for t in fixture["trials"]}),
                "planned_trials": fixture["run"]["planned_trials"],
                "trials_executed": fixture["run"]["trials_executed"],
                "max_trials": fixture["run"]["max_trials"],
                "wall_clock_cap_s": fixture["run"]["wall_clock_cap_s"],
                "wall_clock_s": fixture["run"]["wall_clock_s"],
                "cost": dict(fixture["run"]["cost"]),
            }
        )

    report = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "input_sha256": _sha("".join(_canonical(f) for f in fixtures)),
        "runs": runs,
        "pairs": pairs,
        "flip_counts": flips,
        "task_layer": {
            "w1_vs_w2": {"rows": _rows_for_flip(by_task, anon_order, flips["main"], 1)},
            "w0_vs_w12": {
                "rows": _rows_for_flip(w0_by_task, anon_order, flips["w0"], 0),
                "bias_declaration": limitations["denominators"],
            },
            "taskset_size": len(by_task),
            "cases": len(merged),
        },
        "process_layer": process_layer,
        "conclusions": conclusions,
        "limitations": limitations,
        "pair_sources": pair_sources,
    }

    # ── 自检（fail-closed）──
    _self_check(report)

    if reveal is not None:
        report["arm_map"] = arm_map
        report["reveal"] = dict(reveal)
    return report


def _rows_for_flip(table, anon_order, counts, a_index) -> list[dict]:
    rows = []
    for tid, arms in sorted(table.items()):
        if set(arms) != set(anon_order):
            continue
        values = list(arms.values())
        if any(t["interrupted_by_path_switch"] for t in values):
            continue
        if any(t["overlay_induced_failure"] for t in values):
            continue
        if any(t["task_orchestration_intrinsic"] for t in values):
            continue
        rows.append({"task_id": tid, "a_arm": anon_order[a_index], "b_arm": anon_order[-1]})
    return rows


def _self_check(report: dict) -> None:
    """报告自身的 fail-closed 检查（闭集 / 等式 / basis_refs）。"""
    _exact_key_check(report, REPORT_EXACT_KEYS[""], "report")
    for side in ("main", "w0"):
        _exact_key_check(report["pairs"][side], REPORT_EXACT_KEYS["pairs.side"], f"pairs.{side}")
        _exact_key_check(
            report["pairs"][side]["excluded"], {"path_switch", "intrinsic", "overlay"},
            f"pairs.{side}.excluded",
        )
        _exact_key_check(
            report["flip_counts"][side], REPORT_EXACT_KEYS["flip_counts.side"],
            f"flip_counts.{side}",
        )
        m = report["pairs"][side]
        if m["paired"] + sum(m["excluded"].values()) + m["unpaired_missing_arm"] != m["candidates"]:
            raise ReportError(f"pairs.{side}: 分母等式不成立")
        if sum(report["flip_counts"][side].values()) != m["paired"]:
            raise ReportError(f"flip_counts.{side}: 四类之和 != paired")
    _exact_key_check(report["task_layer"], REPORT_EXACT_KEYS["task_layer"], "task_layer")
    _exact_key_check(report["process_layer"], REPORT_EXACT_KEYS["process_layer"], "process_layer")
    _exact_key_check(report["limitations"], REPORT_EXACT_KEYS["limitations"], "limitations")
    if report["task_layer"]["taskset_size"] != report["pairs"]["main"]["candidates"]:
        raise ReportError("taskset_size != pairs.main.candidates")
    for i, run in enumerate(report["runs"]):
        _exact_key_check(run, REPORT_EXACT_KEYS["run"], f"runs[{i}]")
    for i, conclusion in enumerate(report["conclusions"]):
        _exact_key_check(conclusion, REPORT_EXACT_KEYS["conclusion"], f"conclusions[{i}]")
        if conclusion["kind"] not in CONCLUSION_KINDS:
            raise ReportError(f"conclusions[{i}].kind 非法: {conclusion['kind']}")
        if conclusion["verdict"] not in VERDICTS:
            raise ReportError(f"conclusions[{i}].verdict 非法: {conclusion['verdict']}")
        if not conclusion["basis_refs"]:
            raise ReportError(f"conclusions[{i}]: basis_refs 不得为空")
        for ref in conclusion["basis_refs"]:
            resolve_pointer(report, ref)


def render_markdown(report: dict, sections=None) -> str:
    """从 JSON 渲染 Markdown（章节 = `SECTIONS`，**只能**输出 JSON 里存在的字段）。"""
    sections = tuple(SECTIONS if sections is None else sections)
    lines = ["# 双路径对照报告", ""]
    pairs = report["pairs"]["main"]
    flips = report["flip_counts"]["main"]
    for section in sections:
        lines.append(f"## {section}")
        lines.append("")
        if section.endswith("输入与可复算性"):
            lines.append(f"- `schema_version`: {report['schema_version']}")
            lines.append(f"- `generated_at`: {report['generated_at']}")
            lines.append(f"- `input_sha256`: {report['input_sha256']}")
            lines.append(f"- runs: {len(report['runs'])}")
            for run in report["runs"]:
                cost = run["cost"]
                lines.append(
                    f"- `{run['run_id']}` cost_coverage={cost['cost_coverage']}"
                    f" · cost_source={cost['cost_source']}"
                    f" · cost_usd_actual={cost['cost_usd_actual']}"
                )
                if cost["cost_coverage"] < 1:
                    lines.append(
                        "  - ⚠ coverage<1 ⇒ `cost_usd_actual` 只是**已观测下界**"
                        "（不可读的成本未计入）；预算控制以试次/墙钟为准"
                    )
        elif section.endswith("任务层（跨臂配对）"):
            lines.append(f"- candidates / paired: {pairs['candidates']} / {pairs['paired']}")
            lines.append(f"- 四类翻转: {flips}")
        elif section.endswith("（参照，单独成表）"):
            w0 = report["pairs"]["w0"]
            lines.append(f"- 参照臂配对分母: {w0['paired']}（candidates {w0['candidates']}）")
            lines.append(f"- 参照臂四类翻转: {report['flip_counts']['w0']}")
        elif section.endswith("流程层（各臂各自合规）"):
            for key, value in report["process_layer"]["host_enforced"].items():
                lines.append(f"- `{key}` host_enforced: {value}")
            # ⚠ 人读报告里流程层**不能只有 host_enforced**（AC-16）
            for field_name in ("prompt_driven", "stage_artifacts"):
                for key, value in report["process_layer"][field_name].items():
                    lines.append(f"- `{key}` {field_name}: {value}")
        elif section.endswith("结论（受限词表）"):
            for conclusion in report["conclusions"]:
                lines.append(
                    f"- `{conclusion['id']}` [{conclusion['kind']}] {conclusion['verdict']}"
                )
        elif section.endswith("局限与分母声明"):
            for key, value in report["limitations"].items():
                lines.append(f"- `{key}`: {value}")
        lines.append("")
    return "\n".join(lines)
