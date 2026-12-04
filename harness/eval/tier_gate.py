"""tier 门禁入口（change A）：让 ADR-0003 决策 1 的「运行时机」产生机械行为。

⚠ 本模块**只 import 调用** `cases.select_by_tier`——`harness/eval/cases.py` 是 P1 触发
前缀④（ADR-0008 决策 4 整文件前缀，连注释改动也触发），change A 期一律不改它。
消费者 = `harness/nightly.py`（`run_nightly_gate`，选 capability）。
⚠ **`run_pr_gate`（选 contract）目前无 CI / 生产消费者**：PR 侧按 `ADR-0003:35` 对**全集**
做静态准入，扩量门（`scripts/ci_expand_gate.sh`）走 `expansion_gate`、**不经本模块**
⇒ 该函数仍是「待接线」（known-gaps #25 的残留项）。

空选集语义（ADR-0003 决策 1，2026-12-03）：
- PR 门：contract 选集为空 ⇒ `executed==0` ⇒ **判红**（复用 `run_unit_tests.py` 四元组纪律）；
- 夜间门：capability 选集为空 ⇒ **不判红亦不得判绿** —— `armed=False`、`ok=False`、`red=False`。
"""
from __future__ import annotations

from pathlib import Path

from . import cases


def selected_cases(cases_dir: Path | str, tier: str) -> list[str]:
    """真实选择子（整链仅此一处转发 `select_by_tier`）。"""
    return cases.select_by_tier(Path(cases_dir), tier)


def run_acceptance(case: dict, case_path: Path) -> dict:
    """单 case 静态准入（无模型无网络）：reference/alt 过、mutation 红、no-op 红、定义不可达。"""
    outcome: dict[str, bool] = {}
    with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
        cases.apply_actions(workspace, case["reference_solution"]["actions"])
        outcome["reference"] = cases.evaluate(case, workspace, baseline_head=head).passed
    with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
        cases.apply_actions(workspace, case["alternative_solution"]["actions"])
        outcome["alternative"] = cases.evaluate(case, workspace, baseline_head=head).passed
    mutation_ok = True
    for mutation in cases.case_mutations(case):
        with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
            cases.apply_actions(workspace, mutation["actions"])
            res = cases.evaluate(case, workspace, baseline_head=head)
        expect = mutation.get("expect_red") or []
        if expect and res.passed:
            mutation_ok = False
        if not expect and not res.passed:
            mutation_ok = False
    outcome["mutations"] = mutation_ok
    with cases.scratch_workspace(cases.fixture_files(case)) as (workspace, head):
        outcome["no_op"] = not cases.evaluate(case, workspace, baseline_head=head).passed
    with cases.scratch_workspace() as (workspace, _head):
        try:
            cases.assert_unreachable(case_path, [workspace])
            outcome["unreachable"] = True
        except AssertionError:
            outcome["unreachable"] = False
    outcome["passed"] = all(
        outcome[k] for k in ("reference", "alternative", "mutations", "no_op", "unreachable"))
    return outcome


def _run_gate(cases_dir: Path, tier: str, *, empty_is_red: bool) -> dict:
    base = Path(cases_dir)
    executed_ids: list[str] = []
    failed_ids: list[str] = []
    for cid in selected_cases(base, tier):
        case = cases.load(base / f"{cid}.json")
        result = run_acceptance(case, base / f"{cid}.json")
        executed_ids.append(cid)
        if not result["passed"]:
            failed_ids.append(cid)
    quad = {"executed": len(executed_ids),
            "pass": len(executed_ids) - len(failed_ids),
            "fail": len(failed_ids), "skip": 0}
    return {
        "tier": tier,
        "executed_ids": executed_ids,
        **quad,
        "failed": bool(failed_ids),
        "failed_ids": failed_ids,
        "red": (quad["executed"] == 0 and empty_is_red) or quad["fail"] > 0,
        "ok": quad["executed"] > 0 and quad["fail"] == 0,
        "armed": quad["executed"] > 0,
    }


def run_pr_gate(cases_dir: Path | str) -> dict:
    """每 PR：contract 选集；空转判红。"""
    return _run_gate(Path(cases_dir), "contract", empty_is_red=True)


def run_nightly_gate(cases_dir: Path | str) -> dict:
    """夜间：capability 选集（静态趋势段）；空选集 = 未武装（不红不绿）。"""
    result = _run_gate(Path(cases_dir), "capability", empty_is_red=False)
    result["capability_set_size"] = result["executed"]
    result["judge_defect_rate_denominator"] = result["executed"]
    return result


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="harness.eval.tier_gate")
    parser.add_argument("--tier", choices=sorted(cases.TIERS), default="contract")
    parser.add_argument("--cases-dir", default=str(cases.CASE_DIR))
    args = parser.parse_args(argv)
    if args.tier == "contract":
        result = run_pr_gate(Path(args.cases_dir))
    elif args.tier == "capability":
        result = run_nightly_gate(Path(args.cases_dir))
    else:
        result = _run_gate(Path(args.cases_dir), args.tier, empty_is_red=True)
    print(f"tier: {result['tier']}")
    if "capability_set_size" in result:
        print(f"capability_set_size: {result['capability_set_size']}")
    print(f"executed: {result['executed']} pass: {result['pass']} "
          f"fail: {result['fail']} skip: {result['skip']}")
    print(f"armed: {result['armed']} ok: {result['ok']}")
    return 1 if result["red"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
