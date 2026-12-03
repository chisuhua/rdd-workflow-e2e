"""E 层就绪资产的命令行入口：`python3 -m harness.eval.cli <command>`。

命令清单（对应 improvement 的 Capabilities）：
- `path-config` —— 归属声明 lint（阶段集合对账 + 五列非空 + 证据集可解析）+ 迁空 tripwire
- `masking` —— 遮蔽探针（从 JSON 描述读环境状态，按臂条件化断言）
- `arms-index` —— 臂索引追加（五字段）
- `eval-manifest` —— 产出 `kind=eval` manifest（21 声明字段 + generated_at）
- `audit` —— 判据审计汇总（三个率 + 冻结判定）

约定：**判红 ⇒ 退出码 1**；用法错 ⇒ 退出码 2。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import arms_index as arms_index_mod
from . import audit as audit_mod
from . import expansion_gate as expansion_gate_mod
from . import cases as cases_mod
from . import commit_paths as commit_paths_mod
from . import feasibility as feasibility_mod
from . import isolation as isolation_mod
from . import trial_runner as trial_runner_mod
from . import masking as masking_mod
from . import path_config as path_config_mod
from . import report as report_mod

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DECL = REPO_ROOT / "harness" / "path-config.yaml"
DEFAULT_CASES = REPO_ROOT / "harness" / "criteria" / "cases"
DEFAULT_MANIFEST = REPO_ROOT / "harness" / "safety-core.manifest"


def _cmd_path_config(args: argparse.Namespace) -> int:
    decl = Path(args.declaration)
    result = path_config_mod.check(decl, cases_dir=DEFAULT_CASES)
    verdict = path_config_mod.tripwire(result.rows)
    print(f"声明: {decl}")
    print(f"path_config_version: {path_config_mod.version(decl)}")
    print(f"阶段: {result.stages}")
    for error in result.errors:
        print(f"✗ {error}")
    print(f"迁空 tripwire: {'触发' if verdict.triggered else '未触发'} —— {verdict.reason}")
    if not result.ok:
        return 1
    if verdict.triggered:
        return 1
    print("✓ 归属声明校验通过")
    return 0


def _parse_overlay_names(payload: dict) -> tuple[str, ...] | None:
    """三态解析 `skill_overlay_names`：缺 key / null → None；[] → ()；数组 → 元组。

    ⚠ **禁止 `bool()` 强转** —— 那会把 `()` 与非空列表都压成 False ⇒ 三态退化成两态
    ⇒ 「观测到空」与「未观测」无法区分（fail-open）。

    ⚠ 缺 key / null ⇒ `None` = **未观测** ⇒ 禁用臂据此判红（fail-closed）：
    payload 的提供者必须显式声明观测结果。
    """
    if "skill_overlay_names" not in payload or payload["skill_overlay_names"] is None:
        return None
    value = payload["skill_overlay_names"]
    if isinstance(value, (list, tuple)):
        return tuple(str(v) for v in value)
    raise ValueError(f"skill_overlay_names 必须是 null 或数组，收到 {type(value).__name__}")


def _cmd_masking(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.env).read_text(encoding="utf-8"))
    env = masking_mod.Environment(
        skill_names=tuple(payload.get("skill_names", ())),
        rdd_call_success_count=int(payload.get("rdd_call_success_count", 0)),
        unknown_skill_probe_result=str(payload.get("unknown_skill_probe_result", "")),
        rddf_on_path=bool(payload.get("rddf_on_path", False)),
        skill_links_present=bool(payload.get("skill_links_present", False)),
        overlay_lib_present=bool(payload.get("overlay_lib_present", False)),
        env_injected=bool(payload.get("env_injected", False)),
        path_states=dict(payload.get("path_states", {})),
        skill_overlay_names=_parse_overlay_names(payload),
    )
    # 解析上下文：仓库根与 HOME **注入**（runner 侧一次固化）。
    # ⚠ 默认值来自**当前 checkout**（`__file__` 推导）而非 CWD —— CWD 不是仓根时会全错。
    ctx = isolation_mod.ResolveContext(
        repo_root=Path(args.repo_root).resolve() if args.repo_root else REPO_ROOT,
        home=Path(args.home).resolve() if args.home else (
            Path(os.environ["HOME"]).resolve() if os.environ.get("HOME") else None
        ),
        env=dict(os.environ),
    )
    derived = isolation_mod.derive(
        Path(args.manifest).read_text(encoding="utf-8"), ctx
    )
    expected = masking_mod.Expected(
        unreadable=derived.unreadable, not_writable=derived.not_writable
    )
    report = masking_mod.probe(env, arm=args.arm, expected=expected)
    for item in derived.gate_misses:
        report.violations.append(
            f"机制闸门条目不在清单中或无法解析（清单与闸门漂移）: {item}"
        )
    print(f"臂: {args.arm}")
    print(
        f"派生断言集: 不可读 {len(derived.unreadable)} 条 / "
        f"不可写 {len(derived.not_writable)} 条"
    )
    for item in derived.unresolvable:
        print(f"⚠ unresolvable（派生期，不进断言集）: {item}")
    for item in report.vacuous:
        print(f"⚠ vacuous（探针期，不计 pass）: {item}")
    for violation in report.violations:
        print(f"✗ {violation}")
    if report.ok:
        print("✓ 遮蔽状态符合该臂的断言方向")
        return 0
    return 1


def _cmd_arms_index(args: argparse.Namespace) -> int:
    index = arms_index_mod.Index(Path(args.path))
    row = index.append(
        session_id=args.session_id,
        run_id=args.run_id,
        arm=args.arm,
        path_switches=list(args.path_switch or []),
        prompt_hash=args.prompt_hash,
    )
    print(json.dumps(row, ensure_ascii=False))
    return 0


def _cmd_eval_manifest(args: argparse.Namespace) -> int:
    from harness import manifest as manifest_mod

    decl = Path(args.path_config)
    arms = Path(args.arms_index) if args.arms_index else None
    manifest = manifest_mod.build_eval(
        opencode_sha=args.opencode_sha,
        product_sha=args.product_sha,
        model_id=args.model_id,
        prompt_version=args.prompt_version,
        criteria_version=args.criteria_version,
        taskset_version=args.taskset_version,
        snapshot_sha=args.snapshot_sha,
        path_config_version=path_config_mod.version(decl),
        arms_index_sha256=(
            path_config_mod.sha256_file(arms) if arms and arms.is_file() else ""
        ),
        budget_usd=float(args.budget_usd),
        cost_usd_actual=(
            None if args.cost_usd_actual is None else float(args.cost_usd_actual)
        ),
        cost_coverage=args.cost_coverage,
        cost_source=args.cost_source,
        planned_trials=args.planned_trials,
        trials_executed=args.trials_executed,
        max_trials=args.max_trials,
        wall_clock_cap_s=args.wall_clock_cap_s,
        wall_clock_s=args.wall_clock_s,
    )
    out = Path(args.out)
    manifest_mod.write(out, manifest)
    print(f"✓ manifest 写入 {out}（{len(manifest)} 字段）")
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    findings_path = Path(args.findings)
    payload = json.loads(findings_path.read_text(encoding="utf-8"))
    # 两种形态都接受：纯 finding 列表，或审计记录对象（{"findings": [...]}）。
    findings = payload["findings"] if isinstance(payload, dict) else payload
    # ⚠ **输入校验**（AC-22 / AC-21）：证据强度（`executed` ⟺ log 存在且 exit==0、
    # log 的 sha256、`oracle_sha` 与当前 oracle 一致）—— 不满足 ⇒ 用法错（退出码 2）。
    problems = audit_mod.validate_evidence(
        payload if isinstance(payload, dict) else {},
        audits_dir=findings_path.parent,
        cases_dir=DEFAULT_CASES,
    )
    if problems:
        for problem in problems:
            print(f"✗ {problem}")
        return 2
    report = audit_mod.summarize(
        findings,
        audited_total=int(args.audited_total),
        sampling_method=args.sampling_method,
        legit_attempts=int(args.legit_attempts),
        legit_failures=int(args.legit_failures),
        evidence_grade=audit_mod.evidence_grade_of(payload),
    )
    print(f"judge_defect_rate: {report.judge_defect_rate}")
    print(f"audit_coverage: {report.audit_coverage}")
    print(f"false_negative_rate: {report.false_negative_rate}")
    print(f"sampling_method: {report.sampling_method}")
    print(f"evidence_grade: {report.evidence_grade}")
    print(f"freeze_expansion: {report.freeze_expansion}")
    return 0


def _cmd_expand_gate(args: argparse.Namespace) -> int:
    """扩量门：新增 case 前读最新审计帧；冻结或无帧 ⇒ 拒绝（退出码 1）。"""
    paths = [p.strip() for p in (args.paths or "").split(",") if p.strip()]
    audits = Path(args.audits_dir) if args.audits_dir else None
    decision = expansion_gate_mod.expansion_allowed(paths, audits)
    print(f"allowed: {decision.allowed}")
    print(f"frame: {decision.frame}")
    print(f"reason: {decision.reason}")
    return 0 if decision.allowed else 1


def _git_head(path: Path) -> str:
    """某仓的 HEAD（拿不到 ⇒ 空串，**不猜**）。"""
    proc = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=False)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def _build_eval_manifest(*, run_id: str, model: str, arms_index_path: Path,
                         budget_usd: float, cost_usd_actual: float | None,
                         cost_coverage: float, cost_source: str,
                         planned_trials: int, trials_executed: int,
                         max_trials: int | None, wall_clock_cap_s: float | None,
                         wall_clock_s: float, snapshot_sha: str) -> dict:
    """`kind=eval` manifest（ADR-0005 §3；21 声明字段 + `generated_at`）。

    ⚠ 三个 SHA 的口径（E 组）：`opencode_sha` = opencode 仓 HEAD ·
    `product_sha` = rdd-workflow 仓 HEAD · `snapshot_sha` = **trial 基线提交 id**
    （⚠ 它不是 ADR-0005 原义的「离线快照」—— 已在 limitations 登记）。
    """
    from harness import manifest as manifest_mod
    from harness.eval import criteria_hash, path_config, prompt_set

    index_file = Path(arms_index_path)
    return manifest_mod.build_eval(
        opencode_sha=_git_head(Path.home() / ".config" / "opencode"),
        product_sha=_git_head(Path("/workspace/main/rdd-workflow")),
        model_id=model,
        prompt_version=prompt_set.prompt_version(REPO_ROOT),
        criteria_version=criteria_hash.criteria_version(DEFAULT_CASES),
        taskset_version=criteria_hash.taskset_version(DEFAULT_CASES),
        snapshot_sha=snapshot_sha,
        path_config_version=path_config.version(DEFAULT_DECL),
        arms_index_sha256=path_config.sha256_file(index_file) if index_file.is_file() else "",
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


def _cmd_dual_path_run(args: argparse.Namespace) -> int:
    """阶段 A 真跑（**花钱**）：`cap-001` × {W0,W1,W2} + 报告产出。"""
    from . import dual_path_run as dpr
    from . import opencode_solver

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    retry = int(args.retry)
    total_cap = float(args.max_cost_usd_total)
    per_trial = float(args.max_cost_usd_per_trial)
    if retry != 0:
        print(f"✗ retry 必须为 0（已批准预算：不重试），实际 {retry}", file=sys.stderr)
        return 2

    case_path = Path(args.case) if args.case.endswith(".json") else (
        DEFAULT_CASES / f"{args.case}.json"
    )
    case = cases_mod.load(case_path)
    prompt_file = Path(args.prompt_file) if args.prompt_file else (
        REPO_ROOT / "harness" / "criteria" / "task-prompts" / f"{case['id']}.md"
    )
    # ⚠ solver 输入 = 任务 prompt 的**逐字节**内容（不现场渲染，防漂移）
    prompt = prompt_file.read_text(encoding="utf-8")

    run_id = args.run_id or datetime.now(timezone.utc).strftime("phase-a-%Y%m%dT%H%M%SZ")
    run_dir = Path(args.out)
    if args.arms_index:
        arms_index_path = Path(args.arms_index)
    else:
        arms_index_path = (Path.home() / ".local" / "share" / "rddf-harness" / "arms"
                           / run_id / "arms.jsonl")
    db_path = Path(args.db) if args.db else opencode_solver.find_db_path()
    db_root = Path(args.db_root) if args.db_root else None

    try:
        result = dpr.run(
            case=case,
            arms=arms,
            model=args.model,
            prompt=prompt,
            prompt_file=prompt_file,
            run_id=run_id,
            run_dir=run_dir,
            arms_index_path=arms_index_path,
            total_cap_usd=total_cap,
            per_trial_cap_usd=per_trial,
            db_path=db_path,
            retry=retry,
            timeout=int(args.timeout),
            max_trials=args.max_trials,
            wall_clock_cap_s=args.wall_clock_cap_s,
            service_hooks=not args.no_service_hooks,
            db_root=db_root,
        )
    except dpr.IsolationUnavailable as exc:
        # ⚠ 隔离前置不成立 ⇒ **不启动真实 eval**（ADR-0006 §5 转容器 / blocked）。
        print(f"✗ 隔离前置不成立，未启动真实 eval：{exc}", file=sys.stderr)
        return 2

    cost_actual = result["spent_usd"] if result["cost_coverage"] > 0 else None

    manifest = dpr.build_run_manifest(
        run_id=run_id,
        model=args.model,
        plan=result["plan"],
        trials=result["trials"],
        retry=retry,
        budget_usd=total_cap,
        cost_usd_actual=cost_actual,
        partial=result["partial"],
        uncovered=dpr.UNCOVERED_BEHAVIOR_ASSERTIONS,
        cost_coverage=result["cost_coverage"],
        cost_source=result["cost_source"],
        planned_trials=len(result["plan"]),
        trials_executed=result["trials_executed"],
        max_trials=result["max_trials"],
        wall_clock_cap_s=result["wall_clock_cap_s"],
        wall_clock_s=result["wall_clock_s"],
    )
    (run_dir / "run-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # `kind=eval` manifest（ADR-0005 §3；21 声明字段 + generated_at；manifest_version=2）
    eval_manifest = _build_eval_manifest(
        run_id=run_id, model=args.model, arms_index_path=arms_index_path,
        budget_usd=total_cap, cost_usd_actual=cost_actual,
        cost_coverage=result["cost_coverage"],
        cost_source=result["cost_source"],
        planned_trials=len(result["plan"]),
        trials_executed=result["trials_executed"],
        max_trials=result["max_trials"],
        wall_clock_cap_s=result["wall_clock_cap_s"],
        wall_clock_s=result["wall_clock_s"],
        snapshot_sha=next((t.baseline_head for t in result["trials"] if t.baseline_head), ""),
    )
    (run_dir / "eval-manifest.json").write_text(
        json.dumps(eval_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    for trial in result["trials"]:
        print(dpr.format_trial_summary(trial))
        for problem in trial.problems:
            print(f"  ✗ {problem}")

    fixture = dpr.build_fixture(
        run_id=run_id,
        arms=result["plan"],
        trials=result["trials"],
        partial=result["partial"],
        budget_usd=total_cap,
        cost_usd_actual=(
            result["spent_usd"] if result["cost_coverage"] > 0 else None
        ),
        cost_coverage=result["cost_coverage"],
        cost_source=result["cost_source"],
        planned_trials=len(result["plan"]),
        trials_executed=result["trials_executed"],
        max_trials=result["max_trials"],
        wall_clock_cap_s=result["wall_clock_cap_s"],
        wall_clock_s=result["wall_clock_s"],
    )
    (run_dir / "fixture.json").write_text(
        json.dumps(fixture, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # ⚠ **归档动作**（ADR-0009 决策 2）：run 级事实的唯一长期落点 = `runs/<run_id>/`
    #（trial 工作目录在状态根之外的 scratch ⇒ 会被清）。
    archived = dpr.archive_run_outputs(run_dir, run_id)
    if archived:
        print(f"归档: runs/{run_id}/ → {', '.join(archived)}")

    if not fixture["trials"]:
        print("✗ 没有任何成功的 trial ⇒ 不产出报告（链路未贯通）", file=sys.stderr)
        return 1
    if len(result["plan"]) < 3:
        print("⚠ 臂数 < 3：`report.build` 的主比较要 `arm_order[1]` vs `[2]` ⇒ 不产出报告", file=sys.stderr)
        return 0 if not result["failures"] else 1
    try:
        report = report_mod.build([fixture], generated_at=datetime.now(timezone.utc).isoformat())
    except report_mod.ReportError as exc:
        print(f"✗ 报告不可产出: {exc}", file=sys.stderr)
        return 1
    (run_dir / "dual-path-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (run_dir / "dual-path-report.md").write_text(
        report_mod.render_markdown(report), encoding="utf-8"
    )
    print(f"✓ 已花 ${result['spent_usd']:.6f} / 预算 ${total_cap:.6f}；partial={result['partial']}")
    print(f"✓ 报告: {run_dir / 'dual-path-report.json'} / {run_dir / 'dual-path-report.md'}")
    print(f"✓ 臂索引: {arms_index_path}")
    return 0 if not result["failures"] else 1


def _cmd_dual_path_report(args: argparse.Namespace) -> int:
    """双路径对照报告（ADR-0008）。⚠ 与 `harness/run.py` 的 O 层指标报告是两类不同的报告。"""
    if args.reveal and not args.revealed_by:
        print("✗ --reveal 必须同时给 --revealed-by（防「无名揭盲」）", file=sys.stderr)
        return 2
    fixtures = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.fixture]
    reveal = None
    if args.reveal:
        reveal = {
            "revealed_by": args.revealed_by,
            "revealed_at": args.generated_at,
            "reason": args.reason,
        }
    try:
        report = report_mod.build(fixtures, generated_at=args.generated_at, reveal=reveal)
    except report_mod.ReportError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "dual-path-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "dual-path-report.md").write_text(
        report_mod.render_markdown(report), encoding="utf-8"
    )
    print(f"✓ 报告已产出: {out / 'dual-path-report.json'} / {out / 'dual-path-report.md'}")
    return 0



def _cmd_trial_run(args: argparse.Namespace) -> int:
    """跑一个 trial（stub solver，**不烧模型预算**）。"""
    result = trial_runner_mod.run_trial(
        arm=args.arm,
        solver=args.solver,
        state_root=Path(args.state_root) if args.state_root else None,
        solver_uid=args.solver_uid if args.solver_uid else None,
    )
    print(f"臂: {result.arm} | solver exit={result.solver_exit} | uid_switched={result.uid_switched}")
    print(f"探针: effective={result.probe_effective} vacuous={len(result.probe_vacuous)}")
    for problem in result.problems:
        print(f"✗ {problem}")
    return 0 if result.ok else 1


def _cmd_isolation_feasibility(args: argparse.Namespace) -> int:
    """可行性验证（memo 硬门 (i) 的证据产出）。⚠ 需 sudo，受 RDDF_HARNESS_ALLOW_SUID=1 保护。"""
    if os.environ.get("RDDF_HARNESS_ALLOW_SUID") != "1":
        print("✗ 需显式开关 RDDF_HARNESS_ALLOW_SUID=1（会以独立 uid 起子进程）", file=sys.stderr)
        return 2
    attestation = feasibility_mod.run_feasibility(solver_uid=args.solver_uid)
    state_dir = Path(args.state_dir)
    path = feasibility_mod.write_attestation(attestation, state_dir)
    for key in feasibility_mod.REQUIRED_KEYS:
        print(f"  {key}: {attestation[key]}")
    print(f"✓ attestation: {path}")
    return 0 if feasibility_mod.gate_open(attestation) else 1


def _cmd_p1_trigger(args: argparse.Namespace) -> int:
    """P1 再审计的**触发判定**（ADR-0008 决策 4「P1 再审计的触发与范围」）。

    ⚠ **触发清单** = ① `harness/criteria/**`（判据实现 + case JSON 的 `oracle` 块）
    ③ 评测侧路径解析实现（它喂 `changed_files`）④ `harness/eval/cases.py`
    ⑤ 宿主写面清单 ⑥ `harness/eval/criteria_hash.py`。

    ⚠ **两种模式**：
    - **义务入口**（默认 / `--base`）：`<base>` **自算** = `merge-base origin/master HEAD`
      ⇒ 提交区间路径集 = 提交历史 ∪ 净差分 ⇒ 命中即该 change **必须**带 P1 记录
      （变红重跑 + 100% 再审计 + 审计记录更新 + `judge_defect_rate` 分母重算）。
    - **调试入口**（`--paths`）：人喂路径集 ⇒ **只作调试/复算**，**不作义务判定**
      （ADR 元数据行一般原则①：实施者不得自行决定区间）。

    ⚠ `<base>` 不可解析 ⇒ **fail-closed**（退出码 2）⇒ 绝不输出 `NOT TRIGGERED`
    （触发判定**不可得** ≠ 不需要 P1）。
    """
    if args.base and args.paths:
        print("✗ --base 与 --paths 互斥：--paths 只作调试入口，不作义务判定入口",
              file=sys.stderr)
        return 2
    workspace = Path(args.workspace) if args.workspace else REPO_ROOT
    if args.paths:
        mode = "paths"
        base = ""
        paths = [p.strip() for p in args.paths.split(",") if p.strip()]
        print("⚠ 调试入口：--paths 的路径集**不作义务判定**"
              "（义务入口 = 无参 / --base ⇒ 自算 merge-base origin/master HEAD）")
    else:
        mode = "base"
        base = commit_paths_mod.resolve_p1_base(workspace)
        paths = list(commit_paths_mod.commit_interval_paths(workspace, base=base, head="HEAD"))
    hits = commit_paths_mod.p1_trigger_hits(paths)
    print(f"mode: {mode}")
    if mode == "base":
        print(f"base: {base}")
        print(f"interval_paths: {len(paths)}")
    for p in hits:
        print(f"  hit: {p}")
    print("TRIGGERED" if hits else "NOT TRIGGERED")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="harness.eval.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("path-config", help="归属声明 lint + 迁空 tripwire")
    p.add_argument("--declaration", default=str(DEFAULT_DECL))
    p.set_defaults(func=_cmd_path_config)

    p = sub.add_parser("masking", help="遮蔽探针")
    p.add_argument("--env", required=True, help="环境状态 JSON 文件")
    p.add_argument("--arm", required=True, choices=["W0", "W1", "W2"])
    p.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="安全核清单")
    p.add_argument("--repo-root", default="", help="仓库根（注入；默认当前 checkout）")
    p.add_argument("--home", default="", help="runner 的 HOME（注入；~ 锚点的基准）")
    p.set_defaults(func=_cmd_masking)

    p = sub.add_parser("arms-index", help="臂索引追加")
    p.add_argument("--path", required=True)
    p.add_argument("--session-id", required=True)
    p.add_argument("--run-id", required=True)
    p.add_argument("--arm", required=True, choices=["W0", "W1", "W2"])
    p.add_argument("--prompt-hash", required=True)
    p.add_argument("--path-switch", action="append")
    p.set_defaults(func=_cmd_arms_index)

    p = sub.add_parser("eval-manifest", help="产出 kind=eval manifest")
    p.add_argument("--out", required=True)
    p.add_argument("--path-config", default=str(DEFAULT_DECL))
    p.add_argument("--arms-index", default="")
    p.add_argument("--opencode-sha", required=True)
    p.add_argument("--product-sha", required=True)
    p.add_argument("--model-id", required=True)
    p.add_argument("--prompt-version", required=True)
    p.add_argument("--criteria-version", required=True)
    p.add_argument("--taskset-version", required=True)
    p.add_argument("--snapshot-sha", required=True)
    p.add_argument("--budget-usd", default="0.0")
    p.add_argument("--cost-usd-actual", default=None,
                   help="实际成本；缺省 None（= 不可得，不得当 0）")
    p.add_argument("--cost-coverage", type=float, default=0.0)
    p.add_argument("--cost-source", default="none",
                   help="session_db / provider_api / none")
    p.add_argument("--planned-trials", type=int, default=0)
    p.add_argument("--trials-executed", type=int, default=0)
    p.add_argument("--max-trials", type=int, default=None)
    p.add_argument("--wall-clock-cap-s", type=float, default=None)
    p.add_argument("--wall-clock-s", type=float, default=0.0)
    p.set_defaults(func=_cmd_eval_manifest)

    p = sub.add_parser("trial-run", help="跑一个 trial（stub solver，不烧预算）")
    p.add_argument("--arm", required=True, choices=["W0", "W1", "W2"])
    p.add_argument("--solver", default="", help="stub solver（**.py**；无默认值 —— 缺省即 exit 2）")
    p.add_argument("--state-root", default="", help="状态根（默认 tempfile.mkdtemp()）")
    p.add_argument("--solver-uid", type=int, default=0, help="独立 uid（需 RDDF_HARNESS_ALLOW_SUID=1）")
    p.set_defaults(func=_cmd_trial_run)

    p = sub.add_parser("isolation-feasibility", help="隔离机制可行性验证（需 sudo）")
    p.add_argument("--solver-uid", type=int, default=65534)
    p.add_argument("--state-dir", default=".rddf/state")
    p.set_defaults(func=_cmd_isolation_feasibility)

    p = sub.add_parser("dual-path-run", help="阶段 A 真跑（花钱）：case × 臂 → trial + 报告")
    p.add_argument("--case", required=True, help="case id（cap-001）或 .json 路径")
    p.add_argument("--arms", default=",".join(["W0", "W1", "W2"]))
    p.add_argument("--model", required=True, help="批准的模型 id（provider/model）")
    p.add_argument("--prompt-file", default="", help="solver 输入（逐字节；默认 task-prompts/<case>.md）")
    p.add_argument("--out", required=True, help="run 输出目录")
    p.add_argument("--run-id", default="")
    p.add_argument("--arms-index", default="", help="臂索引路径（默认 ~/.local/share/rddf-harness/arms/<run_id>/arms.jsonl）")
    p.add_argument("--db", default="", help="读成本的真实 DB（默认自动定位；credential 快照的只读源）")
    p.add_argument("--db-root", default="",
                   help="trial DB 根（默认 <状态根>/db/；ADR-0009 决策 2）")
    p.add_argument("--max-cost-usd-total", required=True)
    p.add_argument("--max-cost-usd-per-trial", required=True)
    p.add_argument("--retry", default="0")
    p.add_argument("--timeout", default="900", help="单 trial 墙钟（秒）")
    p.add_argument("--max-trials", type=int, default=None,
                   help="run 级试次上限（缺省 None = 不限）")
    p.add_argument("--wall-clock-cap-s", type=float, default=None,
                   help="run 级墙钟上限（秒；缺省 None = 不限）")
    p.add_argument("--no-service-hooks", action="store_true", help="跳过臂 service 端口配置 / 停止（单测用）")
    p.set_defaults(func=_cmd_dual_path_run)

    p = sub.add_parser("dual-path-report", help="双路径对照报告（ADR-0008）")
    p.add_argument("--fixture", action="append", required=True, help="输入 fixture（可重复）")
    p.add_argument("--out", required=True, help="输出目录")
    p.add_argument("--generated-at", default=datetime.now(timezone.utc).isoformat())
    p.add_argument("--reveal", action="store_true")
    p.add_argument("--revealed-by", default="")
    p.add_argument("--reason", default="")
    p.set_defaults(func=_cmd_dual_path_report)

    p = sub.add_parser("audit", help="判据审计汇总")
    p.add_argument("--findings", required=True)
    p.add_argument("--audited-total", required=True)
    p.add_argument("--sampling-method", required=True)
    p.add_argument("--legit-attempts", default="0")
    p.add_argument("--legit-failures", default="0")
    p.set_defaults(func=_cmd_audit)

    p = sub.add_parser("expand-gate", help="扩量门：新增 case 前读最新审计帧（冻结消费者）")
    p.add_argument("--paths", default="", help="逗号分隔的新增 case 路径集")
    p.add_argument("--audits-dir", default="", help="审计帧目录（默认本仓 harness/eval/audits）")
    p.set_defaults(func=_cmd_expand_gate)

    p = sub.add_parser("p1-trigger", help="P1 再审计触发判定（ADR-0008 决策 4；可机判）")
    p.add_argument("--base", action="store_true",
                   help="义务入口：自算 `<base>` = merge-base origin/master HEAD（默认模式）")
    p.add_argument("--paths", default="",
                   help="⚠ 调试入口：逗号分隔路径集（**不作义务判定**）")
    p.add_argument("--workspace", default="",
                   help="仓库根（注入；默认本仓 checkout）")
    p.set_defaults(func=_cmd_p1_trigger)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
