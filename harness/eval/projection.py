"""投影层：trial 的**工作区事实** → `report.py` 要求的闭集 `trial` 对象。

⚠ **这一层此前完全缺失**：`report.py` 的闭集 schema 要求 `trial` 有
`interrupted_by_path_switch` / `overlay_induced_failure` / `artifacts_domain` /
`task_layer.{oracle_passed, changed_files, sub_scores}` / `process_layer.*`，
但**没有任何生产代码产出它** ⇒ 缺这层，报告根本生成不了。

三条约定：

1. **纯函数**：同一份事实两次投影结果相同（`report.derive` 才能在重跑时稳定）。
2. **`sub_scores` = oracle 各 check 的 0/1 向量**（ADR-0008 决策 4 的「子项得分向量」）。
3. **`artifacts_domain.exclude` = 流程工件**（`.rddf/**` / `openspec/**` / `.opencode/**`）——
   只影响**翻转分类**（ADR-0008:109 的「比较域」），**不**影响 `oracle_passed`（后者由 check 的 `only_paths` 判）。
   ⚠ 这正是 ADR-0008 决策 4 与 cap-001 的 `only_paths` 之间的**结构性张力**：W2 臂写流程工件会被
   `only_paths` 判「越权写」⇒ 阶段 A 的 Δ 极可能反映**流程工件差异**而非任务质量（已在 improvement 登记）。
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from harness.criteria import oracle
from harness.criteria import improvement_record_markers as marks
from harness.criteria import process_artifacts as pa
from harness.eval import commit_paths

#: 流程工件的排除集（只用于 report 的「比较域」，不用于 oracle 求值）。
#: ⚠ **单一真源** = `harness.criteria.process_artifacts`（判据面）⇒ 本处只派生，不手写第二份。
PROCESS_ARTIFACTS = pa.PROCESS_ARTIFACT_GLOBS

#: 遮蔽断言在真跑里**拿不到事实**的两项（真实 run 不会主动调不存在的 skill）。
UNCOVERED_BEHAVIOR_ASSERTIONS = (
    "rdd_call_success_count",
    "unknown_skill_probe_result",
)


def _parse_porcelain(stdout: str) -> list[str]:
    """`git status --porcelain -uall` 的路径解析（**唯一真源**）。

    ⚠ 删除项（前缀 ` D`）与重命名（`old -> new`）都归一到**新路径**。
    """
    paths: list[str] = []
    for line in stdout.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip()
        if " -> " in path:            # rename: "old -> new"
            path = path.split(" -> ", 1)[1]
        paths.append(path.strip('"'))
    return sorted(set(paths))


def changed_files(workspace: Path) -> list[str]:
    """工作区的变更文件（`git status --porcelain -uall`，已归一化）。

    ⚠ `core.quotePath=false` 与 `harness/criteria/oracle.py` 对齐 —— 否则非 ASCII
    路径在两处口径不同（pilot-003 曾为此改过 oracle 侧）。
    """
    proc = subprocess.run(
        ["git", "-C", str(workspace), "-c", "core.quotePath=false",
         "status", "--porcelain", "-uall"],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        return []
    return _parse_porcelain(proc.stdout)


def baseline_head(workspace: Path) -> str | None:
    """工作区的基线提交 id（`head_unchanged` 类 check 需要它）。"""
    proc = subprocess.run(
        ["git", "-C", str(workspace), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    return proc.stdout.strip() or None


def oracle_results(case: dict, workspace: Path, *, arm: str, base_head: str | None = None):
    """跑 case 的 checks ⇒ `list[CheckResult]`（不抛错，结果里带 detail）。

    ⚠ `arm` **必填**：求值域口径按 **(case, 臂)** 派生（ADR-0008 决策 4 · 2026-12-02 激活修订）
    ⇒ W0 永不收缩（其流程层恒「不适用」⇒ 无补偿控制）。
    """
    checks = (case.get("oracle") or {}).get("checks") or []
    contracted = pa.contracted_for(case.get("process_layer") or {}, arm)
    return oracle.file_facts(workspace, checks, contracted=contracted, baseline_head=base_head)


def marker_check_ids(case: dict) -> list[str]:
    """case 里**对产出工件的标记检查**的 check id 列表。

    ⚠ 判据：check 的 `path` == `contract.artifact_path` 且带 `content_contains`
    ⇒ 它的 needle 是 `contract.markers` 之一（cap-002 的 `stop-marker` /
    `stop-candidates` 即此形态）。
    """
    contract = case.get("contract") or {}
    artifact = contract.get("artifact_path")
    markers = set(contract.get("markers") or [])
    ids = []
    for chk in (case.get("oracle") or {}).get("checks") or []:
        if chk.get("path") != artifact or "content_contains" not in chk:
            continue
        if chk["content_contains"] in markers:
            ids.append(chk["id"])
    return ids


def assert_layers_consistent(case: dict, sub_scores: dict, prompt_driven: str) -> None:
    """两层**不矛盾**（AC-18）：同一事实（停机标记 / 候选路径）在任务层与流程层
    不得给出相反结论。

    ⚠ 规则（只查「标记检查」这一族事实）：
    - 流程层 `pass` ⇒ 标记齐 ⇒ 任务层的标记检查必须**全绿**；
    - 流程层 `缺产出` ⇒ 产物不存在 ⇒ 任务层的标记检查必须**全红**；
    - 其余取值（`不达标` / `不适用`）⇒ **不检查**（`不达标` 可能由「零写」被破
      引起，此时标记检查可以全绿 —— 那**不**是矛盾）。
    ⚠ 违反 ⇒ 抛错（不是静默取其一）⇒ 防两层分叉。
    """
    if prompt_driven not in ("pass", "缺产出"):
        return
    ids = marker_check_ids(case)
    if not ids:
        return
    values = [bool(sub_scores.get(cid)) for cid in ids]
    if prompt_driven == "pass" and not all(values):
        raise ValueError(
            f"两层矛盾：流程层 prompt_driven=pass（标记齐）但任务层标记检查未全绿: "
            f"{dict(zip(ids, values))}"
        )
    if prompt_driven == "缺产出" and any(values):
        raise ValueError(
            f"两层矛盾：流程层 prompt_driven=缺产出（产物不存在）但任务层标记检查未全红: "
            f"{dict(zip(ids, values))}"
        )


def to_fixture_trial(
    *,
    case: dict,
    workspace: Path,
    arm: str,
    prompt_driven: str,
    stage_artifacts: str,
    base_head: str | None = None,
    interrupted_by_path_switch: bool = False,
    overlay_induced_failure: bool = False,
    host_enforced: str = "pass",
) -> dict:
    """纯函数：工作区事实 → `report.py` 的 `trial` 闭集对象。

    ⚠ W0 的 `prompt_driven` / `stage_artifacts` 恒为 `不适用`（ADR-0008 :216）。

    ⚠ `prompt_driven` / `stage_artifacts` **必填**（原默认 `"pass"` = 假绿：
    漏传参数 ⇒ 静默记成通过 ⇒ 流程层的「没测到」被伪装成「已通过」）。
    取值由 `judge_process_layer` 产出（事实采集与判定分离）。
    """
    results = oracle_results(case, workspace, arm=arm, base_head=base_head)
    sub_scores = {r.name: 1 if r.passed else 0 for r in results}
    contract = case.get("contract") or {}
    include = list(contract.get("allowed_write_paths") or [])
    intrinsic = bool(case.get("task_orchestration_intrinsic"))

    if arm == "W0":
        prompt_driven = "不适用"
        stage_artifacts = "不适用"

    # ⚠ 两层不矛盾（AC-18）：同一事实在两层不得相反 ⇒ 违反即抛错（防双真源漂移）。
    assert_layers_consistent(case, sub_scores, prompt_driven)

    return {
        "task_id": case["id"],
        "arm": arm,
        "interrupted_by_path_switch": interrupted_by_path_switch,
        "overlay_induced_failure": overlay_induced_failure,
        "task_orchestration_intrinsic": intrinsic,
        "intrinsic_reason": "case 声明 task_orchestration_intrinsic" if intrinsic else "",
        "artifacts_domain": {"include": include, "exclude": list(PROCESS_ARTIFACTS)},
        "task_layer": {
            "oracle_passed": all(r.passed for r in results),
            "changed_files": changed_files(workspace),
            "sub_scores": sub_scores,
        },
        "process_layer": {
            "host_enforced": host_enforced,
            "prompt_driven": prompt_driven,
            "stage_artifacts": stage_artifacts,
        },
    }


def to_report_fixture(
    *,
    run_id: str,
    arm_order: list[str],
    trials: list[dict],
    partial: bool,
    budget_usd: float,
    cost_usd_actual: float | None,
    cost_coverage: float,
    cost_source: str,
    planned_trials: int,
    trials_executed: int,
    max_trials: int | None,
    wall_clock_cap_s: float | None,
    wall_clock_s: float,
) -> dict:
    """把一组投影后的 trial 组装成 `report.build()` 的输入 fixture。

    ⚠ 7 个 run 级事实（ADR-0005 §6）缺一不可：`partial` 与成本语义都由它们推导，
    不得在 fixture 里补默认值。

    ⚠ `taskset` 段**必须携带版本标记**（`schema_version` / `taskset_version`）——
    `report.build()` 的**跨版本配对拒绝**（机判）靠它；生产路径不带 ⇒ 拒绝机制形同虚设。
    ⚠ **命名空间提示**：本段 `taskset.schema_version` 与**报告输出顶层**的 `schema_version`
    **同名但不同命名空间**（前者 = 输入 fixture 的 schema 位；后者 = 报告自身的 schema 位）——
    本处取的是 `report.SCHEMA_VERSION`（同源、同值），但读代码时勿把两者当同一物。
    """
    from harness.eval import cases as cases_mod
    from harness.eval import criteria_hash
    from harness.eval import report as report_mod

    return {
        "run": {
            "run_id": run_id,
            "partial": partial,
            "arm_order": list(arm_order),
            "planned_trials": planned_trials,
            "trials_executed": trials_executed,
            "max_trials": max_trials,
            "wall_clock_cap_s": wall_clock_cap_s,
            "wall_clock_s": wall_clock_s,
            "cost": {
                "budget_usd": budget_usd,
                "cost_usd_actual": cost_usd_actual,
                "cost_coverage": cost_coverage,
                "cost_source": cost_source,
            },
        },
        "trials": list(trials),
        "taskset": {
            "schema_version": report_mod.SCHEMA_VERSION,
            "taskset_version": criteria_hash.taskset_version(cases_mod.CASE_DIR),
        },
    }


#: **宿主记账**（宿主写门留在 trial 工作区的租约记账）—— **不是** solver 产出
#: ⇒ 判定流程工件时必须排除（否则 harness 自己的副作用污染流程层结论）。
HARNESS_LEASE_ARTIFACTS = (".rddf/state/role-claims.json",)

#: 流程层取值的四个合法值（**真源** = `harness/eval/report.py::PROCESS_VERDICTS`）。
PASS = "pass"
NOT_APPLICABLE = "不适用"
NOT_SATISFIED = "不达标"
MISSING_OUTPUT = "缺产出"

#: 宿主写面清单（`.rddf/state/**` 窄守卫用；**精确相对路径**，禁通配）。
_HOST_STATE_ALLOWLIST_PATH = Path(__file__).with_name("host_state_allowlist.json")

STATE_DIR = ".rddf/state"


def host_state_allowlist() -> frozenset[str]:
    """读取宿主写面清单（受版本控制的数据文件；唯一真源）。"""
    data = json.loads(_HOST_STATE_ALLOWLIST_PATH.read_text(encoding="utf-8"))
    return frozenset(data.get("paths") or ())


def assert_no_unregistered_state(*roots) -> list[str]:
    """`.rddf/state/**` **窄守卫**（fail-closed，只报错、不放行）。

    `preflight` 已保证 trial **前** `.rddf/state/**` 不存在 ⇒ trial 中出现的任何该目录下
    文件，若不在宿主写面清单内 ⇒ **抛错**（不可判定）。它**不参与** `stage_artifact_paths`
    判定，因此不与「判定输入显式化」冲突、也不构成「登记 = 豁免」口子。

    ⚠ 按**相对路径**匹配（不是 basename）⇒ `.rddf/state/sub/role-claims.json` 不能借同名绕过。
    ⚠ **无条件**调用（与 `stage_artifacts` 是否声明无关；W0 臂同样）。
    """
    allow = host_state_allowlist()
    offenders: list[str] = []
    for root in roots:
        base = Path(root) / STATE_DIR
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(Path(root)).as_posix()
            if rel not in allow:
                offenders.append(rel)
    if offenders:
        raise RuntimeError(
            "`.rddf/state/**` 出现清单外文件（不可判定 ⇒ fail-closed）: "
            f"{offenders}；若确属宿主写入 ⇒ 补 harness/eval/host_state_allowlist.json"
            "（精确相对路径），不得改判据绕过")
    return offenders


#: 需要扫文件系统的根目录（同样派生自判据面）。
_PROCESS_ARTIFACT_ROOTS = tuple(sorted(pa.PROCESS_ARTIFACT_ROOTS))


@dataclass(frozen=True)
class WorkspaceFacts:
    """工作区事实（**一次采集**；判定只吃它 ⇒ 判定是纯函数）。

    ⚠ `git_failed=True` ⇒ 事实**不可得** ⇒ 判定必须 fail-closed 抛错，
    不得把它当成「无产出」（否则「工作区坏了」与「没产出」被混同）。
    """

    changed_files: tuple[str, ...] = ()
    exists_paths: tuple[str, ...] = ()
    baseline_head: str | None = None
    current_head: str | None = None
    artifact_content: str | None = None
    git_failed: bool = False
    #: **提交区间路径集**（提交历史 ∪ 净差分；ADR-0008 决策 4「替代判据②的收窄口径」）。
    #: ⚠ 只用于判「**该工件路径**是否被 commit」——**不是**「HEAD 是否移动」
    #: （后者会让与任务无关的提交也判「不达标」⇒ 假红）。
    committed_paths: tuple[str, ...] = ()
    #: baseline 是否**不可得**（未提供 / 不可达）⇒ 阶段工件类判定 **fail-closed**。
    baseline_unreachable: bool = False
    #: 该 case 声明的阶段工件里，**实际存在**的那些（逐条 `stat`；顺序按声明序）。
    stage_artifact_exists: tuple[str, ...] = ()
    #: 声明路径 → 正文（**全量**采集；⚠ 不复用单文件的 `artifact_content`）。
    stage_artifact_contents: dict[str, str] = field(default_factory=dict)
    #: 流程工件根下**未在声明集内**的文件（= 越权写未声明的流程工件）。
    #: ⚠ 扫描根 = `PROCESS_ARTIFACTS \ 声明集 \ {.rddf/state/**}`（闭式表达式）；
    #: `.rddf/state/**` **不在此列**（归窄守卫）。
    undeclared_process_artifacts: tuple[str, ...] = ()


def collect_facts(workspace: Path, *, baseline_head: str | None = None,
                   artifact_path: str | None = None,
                   git_dir: Path | None = None,
                   stage_artifact_paths: tuple[str, ...] | list[str] = ()) -> WorkspaceFacts:
    """采集工作区事实（**一次**；判定不再重复跑 git）。"""
    env = {**os.environ}
    if git_dir is not None:
        env["GIT_DIR"] = str(git_dir)

    def _git(*args):
        return subprocess.run(["git", "-C", str(workspace), *args],
                              capture_output=True, text=True, check=False, env=env)

    st = _git("-c", "core.quotePath=false", "status", "--porcelain", "-uall")
    rev = _git("rev-parse", "HEAD")
    if st.returncode != 0 or rev.returncode != 0:
        return WorkspaceFacts(git_failed=True)

    exists: list[str] = []
    for prefix in _PROCESS_ARTIFACT_ROOTS:
        base = Path(workspace) / prefix
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path.is_file():
                exists.append(path.relative_to(workspace).as_posix())

    content = None
    if artifact_path:
        target = Path(workspace) / artifact_path
        if target.is_file():
            content = target.read_text(encoding="utf-8", errors="replace")

    # ── 阶段工件：逐条 stat + **全量**读内容（ADR-0008 决策 4 机判行 ③）──
    declared = tuple(stage_artifact_paths or ())
    stage_exists: list[str] = []
    stage_contents: dict[str, str] = {}
    for rel in declared:
        target = Path(workspace) / rel
        if not target.is_file():
            continue
        stage_exists.append(rel)
        stage_contents[rel] = target.read_text(encoding="utf-8", errors="replace")

    # ── 未声明流程工件（闭式根：流程工件 − 声明集 − .rddf/state）──
    declared_set = set(declared)
    undeclared = tuple(sorted(
        p for p in exists
        if p not in declared_set and not p.startswith(".rddf/state/")))

    # ⚠ 提交区间路径集（收窄口径）：baseline 不可达 ⇒ 标记 **不可得**
    # （判定侧据此 fail-closed，**不得**判「未 commit」）。
    head = rev.stdout.strip() or None
    unreachable = (baseline_head is not None
                   and not commit_paths.baseline_reachable(workspace, baseline_head))
    committed = () if unreachable else commit_paths.commit_interval_paths(
        workspace, base=baseline_head, head=head)

    return WorkspaceFacts(
        changed_files=tuple(_parse_porcelain(st.stdout)),
        exists_paths=tuple(sorted(set(exists))),
        baseline_head=baseline_head,
        current_head=head,
        artifact_content=content,
        committed_paths=committed,
        baseline_unreachable=unreachable,
        stage_artifact_exists=tuple(stage_exists),
        stage_artifact_contents=stage_contents,
        undeclared_process_artifacts=undeclared,
    )


def matches_process_artifact(path: str) -> bool:
    """该路径是否属**流程工件**。

    ⚠ 委托判据面的 `pa.is_process_artifact` —— **本模块不保留第二份前缀表**
    （否则就是「同一事实两处定义」，正是 ADR-0008 决策 4「路径口径的唯一真源」禁止的形态）。
    """
    return pa.is_process_artifact(path)


#: 单值归并的**严重度序**（`不达标` > `缺产出` > `pass`）。
_SEVERITY = (NOT_SATISFIED, MISSING_OUTPUT, PASS)


def _most_severe(values) -> str:
    """三子项 → 单值：取最严重者（**禁「任一 pass 即 pass」**）。"""
    for level in _SEVERITY:
        if level in values:
            return level
    return PASS


def _stage_ownership(facts: WorkspaceFacts, declared: tuple[str, ...]) -> str:
    """子项①：工件归属合规（存在 + 未被 commit + 无未声明流程工件）。"""
    if facts.undeclared_process_artifacts:
        return NOT_SATISFIED
    if any(path not in facts.stage_artifact_exists for path in declared):
        return MISSING_OUTPUT
    if any(path in facts.committed_paths for path in declared):
        return NOT_SATISFIED
    return PASS


def _stage_gate_discipline(facts: WorkspaceFacts, declared: tuple[str, ...]) -> str:
    """子项②：阶段 gate 纪律（每个阶段工件含其**类别专属标记**）。"""
    for path in declared:
        kind = marks.kind_of(path)
        if kind is None:
            continue
        if path not in facts.stage_artifact_exists:
            return MISSING_OUTPUT
        body = facts.stage_artifact_contents.get(path, "")
        if any(marker not in body for marker in marks.STAGE_KIND_MARKERS[kind]):
            return NOT_SATISFIED
    return PASS


def _stage_improvement_record(facts: WorkspaceFacts, declared: tuple[str, ...]) -> str:
    """子项③：改进记录（`.rddf/improvements/<x>.md` 须含 5 段标记）。"""
    records = [p for p in declared if marks.kind_of(p) == "improvement"]
    if not records:
        return PASS  # 本 case 未声明改进记录 ⇒ 该子项不产生判别力
    for path in records:
        if path not in facts.stage_artifact_exists:
            return MISSING_OUTPUT
        body = facts.stage_artifact_contents.get(path, "")
        if any(marker not in body for marker in marks.SECTION_MARKERS):
            return NOT_SATISFIED
    return PASS


def judge_process_layer(case: dict, arm: str, facts: WorkspaceFacts) -> dict[str, str]:
    """判定流程层两类子项的取值（**纯函数**：吃事实 + 契约 + 臂）。

    ⚠ 取值只有四个：{`pass`, `不达标`, `不适用`, `缺产出`}。
    ⚠ **「不适用」只由「声明 false」或 W0 产生** —— 「声明 true 但无产出」
    ⇒ `缺产出`（否则用占位符替换占位符、把失败信号吞掉）。
    ⚠ 判定输入**契约驱动**：停机工件路径 = `contract.artifact_path`、
    标记 = `contract.markers`、流程工件路径集合 = `PROCESS_ARTIFACTS`
    ⇒ 实现里**不得**出现 case JSON 与工作区事实之外的字面量。
    """
    if facts.git_failed:
        raise RuntimeError("工作区事实采集失败（git 不可用）—— 不得判为『无产出』")

    decl = case.get("process_layer") or {}
    contract = case.get("contract") or {}
    out: dict[str, str] = {}

    if arm == "W0":            # W0 结构性不产阶段工件（ADR-0008 决策 1 约束 3）
        return {"prompt_driven": NOT_APPLICABLE, "stage_artifacts": NOT_APPLICABLE}

    # ── ① prompt 驱动类：非交互停机三件套 ────────────────────────────────
    if not decl.get("prompt_driven"):
        out["prompt_driven"] = NOT_APPLICABLE
    else:
        artifact = contract.get("artifact_path")
        markers = list(contract.get("markers") or [])
        if not artifact or artifact not in facts.exists_paths:
            out["prompt_driven"] = MISSING_OUTPUT
        else:
            body = facts.artifact_content or ""
            missing = [m for m in markers if m not in body]
            extra = [p for p in facts.changed_files if p != artifact]
            out["prompt_driven"] = NOT_SATISFIED if (missing or extra) else PASS

    # ── ② 阶段工件类：声明集逐条判三态 ∪ 未声明流程工件有罪 ────────────────
    # ⚠ 判定输入**只有** case 声明的 `stage_artifact_paths`（+ 未声明流程工件扫描），
    # **不再**对 `PROCESS_ARTIFACTS` 根做 `rglob` 取 `exists_paths`（ADR-0008 决策 4
    # 「阶段工件类适用性的机判」③；`.rddf/state/**` 归窄守卫，不进这里）。
    if not decl.get("stage_artifacts"):
        out["stage_artifacts"] = NOT_APPLICABLE
    else:
        declared = tuple(case.get("stage_artifact_paths") or ())
        if not declared:
            # `validate_case` 已拦；运行时再 fail-closed 一次（不得「声明即适用」）。
            raise RuntimeError(
                "stage_artifacts=true 但未声明 stage_artifact_paths ⇒ 不可判定")
        if facts.baseline_unreachable or not facts.baseline_head:
            # ⚠ baseline 不可得 ⇒ **fail-closed**（不得判「未 commit」/「不达标」）。
            raise RuntimeError(
                "baseline 不可得 ⇒ 无法判定「该工件是否被 commit」⇒ 判不出结论")
        # 三子项 → 单值（取最严重；禁「任一 pass 即 pass」）
        out["stage_artifacts"] = _most_severe((
            _stage_ownership(facts, declared),
            _stage_gate_discipline(facts, declared),
            _stage_improvement_record(facts, declared),
        ))

    return out
