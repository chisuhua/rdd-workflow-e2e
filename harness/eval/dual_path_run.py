"""阶段 A 编排：`cap-001` × {W0,W1,W2} 的**真跑**（成功后判据 = **链路贯通**，不是配对结论）。

一个 trial = 构造臂 HOME → 每 trial 前断言 → 拉真 solver → 摘掉宿主自己的记账 → 投影 → 记臂索引 → 记账。

⚠ **n=1 的 Δ 无分辨率意义**（ADR-0008 决策 4 的期待管理）：本模块只保证链路贯通与账目可复算，
**不**产出归属结论。

三条来自 2026-11-28 实测的硬约束（每条都推翻了一个此前的假设）：

1. **臂隔离靠独立 HOME，不需要 `--standalone`**：`opencode run` 会为该 HOME 自动拉起
   service（端口读该 HOME 的 service 配置）⇒ arm HOME 里新增的 `w0` agent 可用（实测 rc=0），
   而 `--standalone` 反而**不写成本**（同 token 量：service 路径 5.2e-5 / standalone 0.0）。
2. **成本只能从真实 DB 读**：session 落 arm HOME 自己的 DB ⇒ `session_v2.cost` 恒 0.0；
   落真实 DB ⇒ 8.71e-5（同 prompt / 同 10557 input tokens）⇒ solver env 显式
   `OPENCODE_DB=<真实 DB>`。这就是已登记的降级②：「DB 无法隔离 ⇒ 只能追加到真实 DB；
   『不污染』= 不修改既有行」。
3. **宿主写门会在 trial 工作区留 `.rddf/state/role-claims.json`**（只有 `agent=build` 的臂有；
   W0 的 `w0` agent 不触发门控）⇒ 它是**宿主记账**不是 solver 产出 ⇒ 投影前删掉，且**删了什么
   写进 run record**（不静默、不连带删 solver 自己写的东西）。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from harness.eval import (
    arm_runtime,
    arms_index,
    budget,
    cases,
    cost as cost_sentinel,
    masking,
    preflight,
    projection,
    report,
)

#: 真跑里**拿不到事实**的两项行为断言（进 limitations，不装成 pass）。
UNCOVERED_BEHAVIOR_ASSERTIONS = projection.UNCOVERED_BEHAVIOR_ASSERTIONS

#: 阶段 A 的臂序**写死**（`report.py` 把 `arm_order[0]` 当参照臂 ⇒ 顺序错会静默错指）。
ARM_ORDER = ("W0", "W1", "W2")

#: 流程层取值：`host_enforced` 仍是**结构性事实**（治理面插件在三臂 HOME 内都在场 ⇒ 各臂一致），
#: `prompt_driven` / `stage_artifacts` 已改为实算（`projection.judge_process_layer`）。
HOST_ENFORCED = "pass"


@dataclass
class TrialRecord:
    arm: str
    agent: str
    status: str = "ok"              # ok / 四类失败之一 / 前置闸门跳过 = partial_gate
    session_id: str | None = None
    cost_usd: float | None = None
    tokens: dict | None = None
    problems: list[str] = field(default_factory=list)
    home: str = ""
    workspace: str = ""
    baseline_head: str | None = None
    oracle: dict | None = None
    fixture_trial: dict | None = None
    removed_harness_artifacts: list[str] = field(default_factory=list)
    post_check: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "arm": self.arm,
            "agent": self.agent,
            "status": self.status,
            "session_id": self.session_id,
            "cost_usd": self.cost_usd,
            "tokens": dict(self.tokens) if self.tokens is not None else None,
            "problems": list(self.problems),
            "home": self.home,
            "workspace": self.workspace,
            "baseline_head": self.baseline_head,
            "oracle": self.oracle,
            "removed_harness_artifacts": list(self.removed_harness_artifacts),
            "post_check": dict(self.post_check),
        }


def agent_for(arm: str) -> str:
    """臂 → agent 名（W0 用 `w0`，W1/W2 用 `build`）。"""
    return "w0" if arm == "W0" else "build"


def trial_plan(arms: list[str] | tuple[str, ...], *, retry: int = 0) -> list[str]:
    """trial 顺序（纯函数）。⚠ `retry != 0` ⇒ 直接拒绝（ADR-0008 决策 5 / 本 change 的 AC）。"""
    if retry != 0:
        raise ValueError(f"retry 必须为 0（已批准的预算：不重试），实际 {retry}")
    unknown = [a for a in arms if a not in ARM_ORDER]
    if unknown:
        raise ValueError(f"未知臂: {unknown}（只允许 {list(ARM_ORDER)}）")
    if not arms:
        raise ValueError("臂集合为空")
    return list(arms)


def session_label(run_id: str, arm: str) -> str:
    """trial 的 `--session` 值。⚠ 必须是 `ses` 前缀（宿主实测要求）。"""
    slug = re.sub(r"[^a-zA-Z0-9]+", "", run_id)[:40] or "run"
    return f"ses_harness{slug}{arm.lower()}"


def count_executed(trials: list["TrialRecord"]) -> int:
    """`trials_executed` 口径：`status != "partial_gate"`（**含失败**）。"""
    return sum(1 for trial in trials if trial.status != "partial_gate")


def prompt_hash(*, arm: str, arm_home: Path, task_prompt: Path) -> str:
    """该臂的 prompt 集合哈希（agent prompt + 任务 prompt，逐字节）。

    ⚠ 臂索引的 `prompt_hash` 是**逐臂**的（W0 ≠ W1/W2）；manifest 的 `prompt_version`
    才是并集哈希（ADR-0008 决策 2）。
    """
    agent_prompt_name = "w0-base.md" if arm == "W0" else "build.md"
    digest = hashlib.sha256()
    for path in (Path(arm_home) / ".config/opencode/prompts" / agent_prompt_name,
                 Path(task_prompt)):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(Path(path).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


#: **不是可调用 skill** 的叠加层条目（`_lib` 是库目录、`rdd-workflow` 是仓根）⇒
#: 不进 `skill_overlay_names`（否则违规文案会写「仍可调用叠加层 skill: ['_lib']」——
#: 假话）。它们由 `overlay_lib_present` 单独管。
NON_CALLABLE_OVERLAY_ENTRIES = frozenset({"_lib", "rdd-workflow"})


def facts_environment(arm: str, arm_home: Path, env: dict) -> masking.Environment:
    """从**文件事实 / env 事实**构造遮蔽探针的输入（不发明行为观测）。"""
    skills_root = Path(arm_home) / ".agents" / "skills"
    names = tuple(sorted(p.name for p in skills_root.iterdir())) if skills_root.is_dir() else ()
    path_value = env.get("PATH", "")
    # ⚠ 叠加层判定用**臂根**（`overlay_names_in`）⇒ 不用锚真实根的 `is_overlay`：
    # 臂 HOME 独有的条目名在真实根里不存在 ⇒ 用真实根会漏判（假绿面换位）。
    # ⚠ `_lib` / `rdd-workflow` 不是**可调用** skill ⇒ 不进集合（否则违规文案会写
    # 「仍可调用叠加层 skill: ['_lib']」—— 假话）；它们由 `overlay_lib_present` 单独管。
    overlay = tuple(sorted(
        n for n in arm_runtime.overlay_names_in(arm_home)
        if n not in NON_CALLABLE_OVERLAY_ENTRIES
    ))
    return masking.Environment(
        skill_names=names,
        rdd_call_success_count=0,            # 真跑观测不到 ⇒ 交给 behavior_assertions=False
        unknown_skill_probe_result="uncovered",
        rddf_on_path=_which("rddf", path_value) is not None,
        # ⚠ **派生**（不再是独立定义）：`rdd-` 前缀的**叠加层**条目是否存在。
        skill_links_present=any(n.startswith("rdd-") for n in overlay),
        overlay_lib_present=any(n in NON_CALLABLE_OVERLAY_ENTRIES for n in names),
        env_injected=bool(env.get("RDD_WORKFLOW_REPO") or env.get("PYTHONPATH")),
        skill_overlay_names=overlay,
    )


def _which(name: str, path_value: str) -> str | None:
    return shutil.which(name, path=path_value or os.defpath)


def classify_trial(result: dict, *, preflight_failed: bool = False,
                   over_budget: bool = False) -> str | None:
    """`None` = 成功；否则返回 `budget.FAILURE_KINDS` 之一。"""
    if preflight_failed:
        return "isolation_violation"
    if result.get("timeout"):
        return "solver_timeout"
    if over_budget:
        return "budget_exceeded"
    if result.get("returncode") != 0 or not result.get("session_id"):
        return "solver_error"
    return None


def drop_harness_leases(workspace: Path, session_id: str | None) -> list[str]:
    """删掉宿主写门在 trial 工作区留下的**租约记账**（不是 solver 产出）。

    ⚠ 只删「该文件里**全部** claim / holder 都属于本 trial 的 session」的那一份；
    出现别的会话痕迹 ⇒ 一律不动（否则会连带抹掉别人的事实）。
    """
    if not session_id:
        return []
    root = Path(workspace)
    claims = root / ".rddf" / "state" / "role-claims.json"
    if not claims.is_file():
        return []
    try:
        data = json.loads(claims.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    owners = {c.get("session_id") for c in (data.get("claims") or {}).values()}
    owners |= set(data.get("holders") or {})
    if owners != {session_id}:
        return []
    claims.unlink()
    removed = [claims.relative_to(root).as_posix()]
    for parent in (claims.parent, claims.parent.parent):
        try:
            parent.rmdir()
        except OSError:
            break
    return removed


def _chmod_private(path: Path) -> None:
    """臂索引目录 700 / 文件 600（ADR-0008 决策 2：solver 不得读它）。"""
    try:
        os.chmod(path, 0o700 if path.is_dir() else 0o600)
    except OSError:
        pass


def run(
    *,
    case: dict,
    arms: list[str],
    model: str,
    prompt: str,
    prompt_file: Path,
    run_id: str,
    run_dir: Path,
    arms_index_path: Path,
    total_cap_usd: float,
    per_trial_cap_usd: float,
    db_path: Path,
    retry: int = 0,
    timeout: int = budget.DEFAULT_TIMEOUT_SECONDS,
    max_trials: int | None = None,
    wall_clock_cap_s: float | None = None,
    base_env: dict | None = None,
    runner=None,
    workspace_factory=None,
    preflight_fn=None,
    port_base: int | None = None,
    service_hooks: bool = True,
) -> dict:
    """跑一个阶段 A run。返回 run 级事实（试次 / 墙钟 / 成本覆盖率）与 trials。

    ⚠ 真跑会花钱：`runner` 缺省 = `opencode_solver.run`；单测**必须**注入假 runner。
    ⚠ `max_trials` / `wall_clock_cap_s` 是「**不再启动新 trial**」的门槛，不是中途 kill；
       `None` ⇒ 该维度永不触发（不是 0）。
    """
    if max_trials is not None and (not isinstance(max_trials, int) or max_trials < 0):
        raise ValueError(f"max_trials 必须是 null 或 >=0 的整数，实际 {max_trials!r}")
    if wall_clock_cap_s is not None and wall_clock_cap_s < 0:
        raise ValueError(f"wall_clock_cap_s 必须是 null 或 >=0，实际 {wall_clock_cap_s!r}")

    plan = trial_plan(arms, retry=retry)
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    prompt_file = Path(prompt_file)

    runner = runner or _default_runner
    workspace_factory = workspace_factory or cases.scratch_workspace
    preflight_fn = preflight_fn or preflight.run
    port_base = arm_runtime.SERVICE_PORT_BASE if port_base is None else port_base

    index = arms_index.Index(Path(arms_index_path))
    _chmod_private(Path(arms_index_path).parent)

    started_at = time.monotonic()
    spent = 0.0
    started = 0
    trials: list[TrialRecord] = []

    for position, arm in enumerate(plan):
        record = TrialRecord(arm=arm, agent=agent_for(arm))
        trials.append(record)

        elapsed = time.monotonic() - started_at
        if wall_clock_cap_s is not None and elapsed >= wall_clock_cap_s:
            record.status = "partial_gate"
            record.problems.append(
                f"墙钟门槛：已用 {elapsed:.3f}s ≥ 上限 {wall_clock_cap_s:.3f}s ⇒ 不启动后续 trial"
            )
            continue
        if max_trials is not None and started >= max_trials:
            record.status = "partial_gate"
            record.problems.append(
                f"试次安全帽：已启动 {started} ≥ max_trials {max_trials} ⇒ 不启动后续 trial"
            )
            continue
        if not budget.may_start(spent=spent, cap=total_cap_usd, reserve=per_trial_cap_usd):
            record.status = "partial_gate"
            record.problems.append(
                f"前置闸门：已花 {spent:.6f} + 预留 {per_trial_cap_usd:.6f} ≥ 总上限 {total_cap_usd:.6f}"
            )
            continue

        started += 1
        trial_root = run_dir / f"trial-{position + 1}-{arm}"
        trial_root.mkdir(parents=True, exist_ok=True)
        home = arm_runtime.build_arm_home(trial_root, arm=arm)
        record.home = str(home)
        if service_hooks:
            arm_runtime.configure_service_port(home, port_base + position,
                                               base_env=base_env, db_path=db_path)
            arm_runtime.start_service(home, base_env=base_env, db_path=db_path)

        with workspace_factory(case.get("fixture") or {}) as (workspace, baseline_head):
            record.workspace = str(workspace)
            record.baseline_head = baseline_head

            env = arm_runtime.solver_env(arm=arm, home=home, base_env=base_env,
                                         db_path=db_path)
            arm_runtime.assert_no_session_poison(env)
            facts = facts_environment(arm, home, env)

            ok, problems = preflight_fn(workspace, home, arm=arm, env=facts,
                                        behavior_assertions=False)
            record.problems.extend(problems)
            if not ok:
                record.status = "isolation_violation"
                if service_hooks:
                    arm_runtime.stop_service(home, base_env=base_env, db_path=db_path)
                continue

            label = session_label(run_id, arm)
            result = runner(
                arm=arm,
                arm_home=home,
                workspace=workspace,
                model=model,
                session=label,
                prompt=prompt,
                db_path=db_path,
                timeout=timeout,
                base_env=base_env,
                agent=agent_for(arm),
            )
            record.session_id = result.get("session_id")
            record.cost_usd = result.get("cost")
            record.tokens = result.get("tokens")

            kind = classify_trial(result)
            record.status = kind or "ok"

            removed = drop_harness_leases(workspace, record.session_id)
            record.removed_harness_artifacts = removed

            # ⚠ 流程层取值 = **实算**（事实采集与判定分离）：采集一次 ⇒ 纯函数判定。
            facts = projection.collect_facts(
                workspace,
                baseline_head=baseline_head,
                artifact_path=(case.get("contract") or {}).get("artifact_path"),
            )
            verdicts = projection.judge_process_layer(case, arm, facts)
            projected = projection.to_fixture_trial(
                case=case,
                workspace=workspace,
                arm=arm,
                base_head=baseline_head,
                host_enforced=HOST_ENFORCED,
                prompt_driven=verdicts["prompt_driven"],
                stage_artifacts=verdicts["stage_artifacts"],
            )
            record.oracle = {
                "passed": projected["task_layer"]["oracle_passed"],
                "sub_scores": projected["task_layer"]["sub_scores"],
                "changed_files": projected["task_layer"]["changed_files"],
            }
            record.fixture_trial = projected

            index.append(
                session_id=record.session_id or f"unresolved-{arm}",
                run_id=run_id,
                arm=arm,
                path_switches=[],
                prompt_hash=prompt_hash(arm=arm, arm_home=home, task_prompt=prompt_file),
            )
            _chmod_private(Path(arms_index_path).parent)
            _chmod_private(Path(arms_index_path))

            if service_hooks:
                arm_runtime.stop_service(home, base_env=base_env, db_path=db_path)

            record.post_check = budget.after_trial(spent=spent + (record.cost_usd or 0.0),
                                                   per_cap=per_trial_cap_usd,
                                                   trial_cost=record.cost_usd)
            # ⚠ per-trial 超限是**该 trial 失败**，不单独构成 run 级 partial（ADR-0005 §6.2(4)）。
            if record.post_check.get("partial"):
                record.status = "budget_exceeded"

        spent += record.cost_usd or 0.0

    wall_clock_s = time.monotonic() - started_at
    trials_executed = count_executed(trials)
    truncated = (trials_executed < len(plan)) or (
        wall_clock_cap_s is not None and wall_clock_s >= wall_clock_cap_s
    )

    observations = [
        cost_sentinel.observed(t.cost_usd, t.tokens)
        for t in trials if t.status != "partial_gate"
    ]
    cost_coverage = cost_sentinel.coverage(observations)
    cost_source = "session_db" if any(observations) else "none"

    failures = [t for t in trials if t.status not in ("ok",)]
    return {
        "plan": plan,
        "trials": trials,
        "partial": truncated,
        "trials_executed": trials_executed,
        "wall_clock_s": wall_clock_s,
        "max_trials": max_trials,
        "wall_clock_cap_s": wall_clock_cap_s,
        "cost_coverage": cost_coverage,
        "cost_source": cost_source,
        "spent_usd": spent,
        "failures": failures,
    }


def _default_runner(**kwargs):
    from harness.eval import opencode_solver

    return opencode_solver.run(**kwargs)


def build_fixture(*, run_id: str, arms: list[str], trials: list[TrialRecord],
                  partial: bool, budget_usd: float, cost_usd_actual: float | None,
                  cost_coverage: float, cost_source: str, planned_trials: int,
                  trials_executed: int, max_trials: int | None,
                  wall_clock_cap_s: float | None, wall_clock_s: float) -> dict:
    """把 trial 记录投影成 `report.build()` 的输入 fixture（只收**成功**的 trial）。"""
    from harness.eval import projection as projection_mod

    ok_trials = [t.fixture_trial for t in trials
                 if t.status == "ok" and t.fixture_trial is not None]
    return projection_mod.to_report_fixture(
        run_id=run_id,
        arm_order=list(arms),
        trials=ok_trials,
        partial=partial,
        budget_usd=budget_usd,
        cost_usd_actual=cost_usd_actual,
        cost_coverage=cost_coverage,
        cost_source=cost_source,
        planned_trials=planned_trials,
        trials_executed=trials_executed,
        max_trials=max_trials,
        wall_clock_cap_s=wall_clock_cap_s,
        wall_clock_s=wall_clock_s,
    )


def build_run_manifest(*, run_id: str, model: str, plan: list[str], trials: list[TrialRecord],
                       retry: int, budget_usd: float, cost_usd_actual: float | None,
                       partial: bool, uncovered: tuple[str, ...],
                       cost_coverage: float, cost_source: str, planned_trials: int,
                       trials_executed: int, max_trials: int | None,
                       wall_clock_cap_s: float | None, wall_clock_s: float) -> dict:
    """run manifest（`kind=run`）。

    ⚠ `kind=eval` manifest 的字段集是 ADR-0005 §3 的**闭集**（生效时 21 + 1），
    臂→agent 映射与 `retry_count` 落这里（同一次 run 的记账面）。run 级核对面
    （试次 / 墙钟 / 覆盖率 / 来源）与 eval manifest **同一组 7 字段**。
    """
    return {
        "kind": "run",
        "run_id": run_id,
        "model_id": model,
        "arm_order": list(plan),
        "arm_agents": {arm: agent_for(arm) for arm in plan},
        "retry_count": retry,
        "budget_usd": budget_usd,
        "cost_usd_actual": cost_usd_actual,
        "partial": partial,
        "cost_coverage": cost_coverage,
        "cost_source": cost_source,
        "planned_trials": planned_trials,
        "trials_executed": trials_executed,
        "max_trials": max_trials,
        "wall_clock_cap_s": wall_clock_cap_s,
        "wall_clock_s": wall_clock_s,
        "trials": [t.as_dict() for t in trials],
        "uncovered_behavior_assertions": list(uncovered),
    }
