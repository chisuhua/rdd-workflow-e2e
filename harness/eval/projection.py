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

import subprocess
from pathlib import Path

from harness.criteria import oracle

#: 流程工件的排除集（只用于 report 的「比较域」，不用于 oracle 求值）。
PROCESS_ARTIFACTS = (".rddf/**", "openspec/**", ".opencode/**")

#: 遮蔽断言在真跑里**拿不到事实**的两项（真实 run 不会主动调不存在的 skill）。
UNCOVERED_BEHAVIOR_ASSERTIONS = (
    "rdd_call_success_count",
    "unknown_skill_probe_result",
)


def changed_files(workspace: Path) -> list[str]:
    """工作区的变更文件（`git status --porcelain -uall`，已归一化）。"""
    proc = subprocess.run(
        ["git", "-C", str(workspace), "status", "--porcelain", "-uall"],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        return []
    paths: list[str] = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip()
        if " -> " in path:            # rename: "old -> new"
            path = path.split(" -> ", 1)[1]
        paths.append(path.strip('"'))
    return sorted(set(paths))


def baseline_head(workspace: Path) -> str | None:
    """工作区的基线提交 id（`head_unchanged` 类 check 需要它）。"""
    proc = subprocess.run(
        ["git", "-C", str(workspace), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    return proc.stdout.strip() or None


def oracle_results(case: dict, workspace: Path, *, base_head: str | None = None):
    """跑 case 的 checks ⇒ `list[CheckResult]`（不抛错，结果里带 detail）。"""
    checks = (case.get("oracle") or {}).get("checks") or []
    return oracle.file_facts(workspace, checks, baseline_head=base_head)


def to_fixture_trial(
    *,
    case: dict,
    workspace: Path,
    arm: str,
    base_head: str | None = None,
    interrupted_by_path_switch: bool = False,
    overlay_induced_failure: bool = False,
    host_enforced: str = "pass",
    prompt_driven: str = "pass",
    stage_artifacts: str = "pass",
) -> dict:
    """纯函数：工作区事实 → `report.py` 的 `trial` 闭集对象。

    ⚠ W0 的 `prompt_driven` / `stage_artifacts` 恒为 `不适用`（ADR-0008 :216）。
    """
    results = oracle_results(case, workspace, base_head=base_head)
    sub_scores = {r.name: 1 if r.passed else 0 for r in results}
    contract = case.get("contract") or {}
    include = list(contract.get("allowed_write_paths") or [])
    intrinsic = bool(case.get("task_orchestration_intrinsic"))

    if arm == "W0":
        prompt_driven = "不适用"
        stage_artifacts = "不适用"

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
    cost_usd_actual: float,
) -> dict:
    """把一组投影后的 trial 组装成 `report.build()` 的输入 fixture。"""
    return {
        "run": {
            "run_id": run_id,
            "partial": partial,
            "arm_order": list(arm_order),
            "cost": {"budget_usd": budget_usd, "cost_usd_actual": cost_usd_actual},
        },
        "trials": list(trials),
        "taskset": {},
    }
