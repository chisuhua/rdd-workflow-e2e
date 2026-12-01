"""阶段 A 编排：`cap-001` × {W0,W1,W2} 的**真跑**（成功后判据 = **链路贯通**，不是配对结论）。

一个 trial = 构造臂 HOME → 每 trial 前断言 → 拉真 solver → 摘掉宿主自己的记账 → 投影 → 记臂索引 → 记账。

⚠ **n=1 的 Δ 无分辨率意义**（ADR-0008 决策 4 的期待管理）：本模块只保证链路贯通与账目可复算，
**不**产出归属结论。

三条来自 2026-11-28 实测的硬约束（每条都推翻了一个此前的假设）：

1. **臂隔离靠独立 HOME，不需要 `--standalone`**：`opencode run` 会为该 HOME 自动拉起
   service（端口读该 HOME 的 service 配置）⇒ arm HOME 里新增的 `w0` agent 可用（实测 rc=0），
   而 `--standalone` 反而**不写成本**（同 token 量：service 路径 5.2e-5 / standalone 0.0）。
2. **每 trial 一个 DB**：trial DB 落在状态根 `db/<run_id>/trial-<n>.db`（ADR-0009 决策 2）⇒
   真实 DB **只读**（只作 `credential` 快照的源）；trial DB 的 `session_v2.cost` 恒 `0.0`，
   **注入 `credential` 行后成本才可读**（决策 3）。⚠ 权限位不是隔离证据：同 uid 下 `0600`
   挡不住 solver ⇒ 必须**独立 uid + 探针**（决策 1）。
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
    feasibility,
    masking,
    preflight,
    probe,
    projection,
    report,
    trial_db,
)

#: 隔离前置不成立 ⇒ **不启动真实 eval**（ADR-0006 §5 转容器 / blocked；ADR-0009 决策 1）。
IsolationUnavailable = trial_db.IsolationUnavailable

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
    #: 本 trial 是否**真的用了隔离 DB**（凭据注入成功 **且** session 落进 trial DB）。
    #: ⚠ 权限位不是隔离证据（ADR-0009 决策 1）——同 uid 下 `0600` 挡不住 solver。
    db_isolated: bool = False
    #: 注入的 `credential` 行数（**只记计数**，绝不记内容）。
    credential_rows_copied: int = 0
    #: 清理是否完成（DB / WAL / SHM / journal 全删）。
    db_cleanup_ok: bool = True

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
            "db_isolated": self.db_isolated,
            "credential_rows_copied": self.credential_rows_copied,
            "db_cleanup_ok": self.db_cleanup_ok,
        }


def archive_run_outputs(run_dir: Path, run_id: str, *, state_root: Path | None = None,
                        names=("run-manifest.json", "eval-manifest.json", "fixture.json")) -> list[str]:
    """把 run 产物归档到 `<state_root>/runs/<run_id>/`（ADR-0009 决策 2：`runs/` 只放归档）。

    ⚠ trial 工作目录（HOME / workspace）在**状态根之外**的 scratch ⇒ 归档是 run 级事实
    **唯一**的长期落点（scratch 会被清）。
    """
    target = (Path(state_root) if state_root else trial_db.DEFAULT_STATE_ROOT) / "runs" / run_id
    target.mkdir(parents=True, exist_ok=True)
    archived: list[str] = []
    for name in names:
        src = Path(run_dir) / name
        if not src.is_file():
            continue
        shutil.copy2(src, target / name)
        archived.append(name)
    return archived


def agent_for(arm: str) -> str:
    """臂 → agent 名（W0 用 `w0`，W1/W2 用 `build`）。"""
    return "w0" if arm == "W0" else "build"


def format_trial_summary(trial: "TrialRecord") -> str:
    """trial 摘要一行（**运维 / 审计消费者**，AC-19）。

    ⚠ 只含**布尔与计数**（`db_isolated` / `credential_rows_copied` / `db_cleanup_ok`）——
    **绝不**输出凭据内容。
    """
    return (f"{trial.arm}: {trial.status} session={trial.session_id} "
            f"cost={trial.cost_usd} "
            f"oracle={trial.oracle and trial.oracle.get('passed')} "
            f"db_isolated={trial.db_isolated} "
            f"credential_rows_copied={trial.credential_rows_copied} "
            f"db_cleanup_ok={trial.db_cleanup_ok}")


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
    db_root: Path | None = None,
    credential_snapshot=None,
    isolation_ready: bool = True,
    lifecycle=None,
    attestation_dir: str | Path = ".rddf/state",
    uid_probe=None,
    solver_uid: int | None = None,
    state_root: Path | None = None,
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

    if not isolation_ready:
        # ⚠ ADR-0009 决策 1 + ADR-0006 §5：无独立 uid ⇒ **不启动真实 eval**，
        # 不得降级跑出「coverage<1 的有效 run」（状态根对 solver 不可达才成立）。
        raise IsolationUnavailable(
            "独立 uid 隔离不成立 ⇒ 按 ADR-0006 §5 转容器 / blocked，不启动真实 eval")

    plan = trial_plan(arms, retry=retry)
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    prompt_file = Path(prompt_file)

    runner = runner or _default_runner
    workspace_factory = workspace_factory or cases.scratch_workspace
    preflight_fn = preflight_fn or preflight.run
    port_base = arm_runtime.SERVICE_PORT_BASE if port_base is None else port_base
    lifecycle = lifecycle or trial_db.DefaultTrialDbLifecycle()
    uid_probe = uid_probe or probe.collect_as_uid

    lock_path: Path | None = None
    if service_hooks:
        # ⚠ preflight：trial 工作目录**不得**落在状态根的受保护目录内（否则 solver
        #   读不到自己的 HOME ⇒ run 起不来；ADR-0009 决策 2）。
        trial_db.assert_outside_protected_roots(paths=[run_dir], state_root=state_root)
        # ⚠ core dump 禁用（service 与 solver 都继承本进程的限制；AC-15）。
        trial_db.limit_core_dumps()

    # ⚠ **attestation 每 run 复验**（`read_attestation` 无 TTL ⇒ 陈旧 attestation 不得放行）。
    if service_hooks:
        attestation = feasibility.read_attestation(Path(attestation_dir))
        if not feasibility.gate_open(attestation):
            raise IsolationUnavailable(
                "attestation 不全 true（home_isolated / uid_switchable / "
                "arms_unreadable_by_solver）⇒ 按 ADR-0006 §5 转容器 / blocked")
        uid = solver_uid if solver_uid is not None else int(
            (attestation or {}).get("solver_uid") or feasibility.DEFAULT_SOLVER_UID)
    else:
        uid = solver_uid if solver_uid is not None else feasibility.DEFAULT_SOLVER_UID

    # credential 快照：**run 级一次**（只读源；不每 trial 读活库）。
    snapshot = credential_snapshot
    snapshot_error = ""
    if snapshot is None and service_hooks:
        try:
            snapshot = trial_db.read_credential_snapshot(Path(db_path))
        except trial_db.InjectionError as exc:
            snapshot = None
            snapshot_error = str(exc)

    index = arms_index.Index(Path(arms_index_path))
    _chmod_private(Path(arms_index_path).parent)

    if service_hooks:
        # ⚠ **启动期残留扫描**（AC-14/16）：必须**先于本次凭据产生**（否则自命中）。
        scan_root = (Path(db_root) if db_root else trial_db.default_db_root(state_root))
        scan = trial_db.scan_residue(
            root=scan_root,
            snapshot=snapshot or trial_db.CredentialSnapshot(columns=(), rows=()),
            run_id=run_id)
        if scan["byte_hits"]:
            raise IsolationUnavailable(
                f"残留扫描命中凭据字节（计数 {scan['byte_hits']}）⇒ 先清理残留再跑")
        for stale in scan["stale_dirs"]:
            trial_db.purge_stale_run_dir(scan_root / stale)
        lock_path = trial_db.write_lock(scan_root / run_id, run_id=run_id, pid=os.getpid())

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
        port = port_base + position
        # ⚠ trial DB 根 = 状态根新顶层 `db/<run_id>/`（ADR-0009 决策 2）⇒ 与 solver
        # 可读的 HOME / 工作区**不同根**（否则 solver 连自己的 HOME 都打不开）。
        trial_db_file = trial_db.trial_db_path(run_id=run_id, trial_index=position + 1,
                                               root=db_root)
        if service_hooks:
            # 起 service（初始化 trial DB schema）→ 停 → 注入 credential → 再起
            # （ADR-0009 决策 3；stop 必须真停 ⇒ 注入窗口内无人持句柄）。
            lifecycle.start(home=home, db_path=trial_db_file, port=port, base_env=base_env)
            # ⚠ 权限位：DB 目录 0700 / 文件 0600（属主 = runner）⇒ solver uid 连**父目录**
            #   都穿不过去。⚠ 权限位是**必要非充分**条件（真正证据是下面的独立 uid 探针）。
            trial_db.chmod_private_if_exists(trial_db_file.parent)
            trial_db.chmod_private_if_exists(trial_db_file)
            # ⚠ **独立 uid 探针**（AC-11）：solver uid 必须**打不开** trial DB。
            #    探针自报 euid；euid == runner ⇒ 就是在 runner 身份下自欺（假隔离）。
            probe_result = uid_probe(str(trial_db_file), solver_uid=uid)
            if (probe_result.get("euid") in (None, os.geteuid())
                    or probe_result.get("ok") is True):
                record.problems.append(
                    f"独立 uid 探针：solver uid 仍可读 trial DB（{probe_result}）⇒ 隔离不成立")
                record.status = "isolation_violation"
                lifecycle.stop(home=home, db_path=trial_db_file, port=port,
                               base_env=base_env)
                lifecycle.cleanup(db_path=trial_db_file)
                continue
            lifecycle.stop(home=home, db_path=trial_db_file, port=port, base_env=base_env)
            if snapshot is not None:
                try:
                    record.credential_rows_copied = lifecycle.inject(
                        db_path=trial_db_file, snapshot=snapshot)
                except trial_db.InjectionError as exc:
                    record.problems.append(f"credential 注入失败（fail-closed）: {exc}")
            elif snapshot_error:
                record.problems.append(
                    f"credential 快照不可得（fail-closed）: {snapshot_error}")
            lifecycle.start(home=home, db_path=trial_db_file, port=port, base_env=base_env)

        with workspace_factory(case.get("fixture") or {}) as (workspace, baseline_head):
            record.workspace = str(workspace)
            record.baseline_head = baseline_head

            env = arm_runtime.solver_env(arm=arm, home=home, base_env=base_env,
                                         db_path=trial_db_file if service_hooks else db_path)
            arm_runtime.assert_no_session_poison(env)
            facts = facts_environment(arm, home, env)

            ok, problems = preflight_fn(workspace, home, arm=arm, env=facts,
                                        behavior_assertions=False)
            record.problems.extend(problems)
            if not ok:
                record.status = "isolation_violation"
                if service_hooks:
                    lifecycle.stop(home=home, db_path=trial_db_file, port=port,
                                   base_env=base_env)
                    lifecycle.cleanup(db_path=trial_db_file)
                continue

            label = session_label(run_id, arm)
            result = runner(
                arm=arm,
                arm_home=home,
                workspace=workspace,
                model=model,
                session=label,
                prompt=prompt,
                db_path=trial_db_file if service_hooks else db_path,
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

            # ⚠ `.rddf/state/**` **窄守卫**（无条件 —— 与 `stage_artifacts` 是否声明、与臂
            # 都无关）：清单外文件 ⇒ 抛错（ADR-0008 决策 4「替代判据① 的满足方式」）。
            projection.assert_no_unregistered_state(workspace, home)

            # ⚠ 流程层取值 = **实算**（事实采集与判定分离）：采集一次 ⇒ 纯函数判定。
            facts = projection.collect_facts(
                workspace,
                baseline_head=baseline_head,
                artifact_path=(case.get("contract") or {}).get("artifact_path"),
                # ⚠ 阶段工件的事实输入**必须**在这里给出，否则判定会把它当「未声明流程工件」。
                stage_artifact_paths=tuple(case.get("stage_artifact_paths") or ()),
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
                # ⚠ **join 断言**：session 必须落在 trial DB 里 —— 这是「本 trial 真的
                # 用了隔离 DB」的唯一证据（路径对了不算数）。
                joined = trial_db.session_in_db(trial_db_file, record.session_id or "")
                if joined is not True:
                    record.problems.append(
                        "join 断言失败：session 未落 trial DB ⇒ 隔离 DB 未被真正使用")
                else:
                    record.db_isolated = record.credential_rows_copied > 0
                # ⚠ 清理顺序固定：**stop service（真停）→ 删 DB/WAL/SHM/journal**。
                #    清理失败 ⇒ `CleanupError` 向上抛 ⇒ 整个 run 硬中止（AC-13）。
                lifecycle.stop(home=home, db_path=trial_db_file, port=port,
                               base_env=base_env)
                lifecycle.cleanup(db_path=trial_db_file)
                record.db_cleanup_ok = True

            record.post_check = budget.after_trial(spent=spent + (record.cost_usd or 0.0),
                                                   per_cap=per_trial_cap_usd,
                                                   trial_cost=record.cost_usd)
            # ⚠ per-trial 超限是**该 trial 失败**，不单独构成 run 级 partial（ADR-0005 §6.2(4)）。
            if record.post_check.get("partial"):
                record.status = "budget_exceeded"

        spent += record.cost_usd or 0.0

    wall_clock_s = time.monotonic() - started_at
    trials_executed = count_executed(trials)
    if lock_path is not None:
        # ⚠ 锁随 run 结束删除（异常退出时**故意保留**：pid 已死 ⇒ 下次扫描判陈旧并清理）。
        trial_db.release_lock(lock_path)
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
