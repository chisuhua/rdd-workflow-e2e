"""每 trial 前的断言（memo 硬门 (ii)）。

两件事，**一件都不自己发明谓词**：

1. **`.rddf/state/**` 不存在** —— ADR-0003 决策 3 / ADR-0008 决策 6 的「每 trial 干净环境」。
   ⚠ **断言根 = trial 工作区 + solver HOME**，**不是本仓根** —— 本仓 `.rddf/state/` 本来就存在
   （`role.json` / `sessions.json` / `pair.json` …）⇒ 选错根就恒红。
2. **四类遮蔽对象按臂条件化 + 五项行为断言** —— 全部走 `harness/eval/masking.py::probe`
   （它已实现按臂条件化与行为断言，且已进安全核、被人审过）⇒ 本模块**只产事实、不写第二份谓词**。

⚠ **`vacuous` 也不得放行**：路径不存在 ⇒ 断言空转（ADR-0006 §1.4「不得计为通过」）⇒
preflight 把 `vacuous` 一并记为 problem，否则「什么都没测到」会被当成「全绿」。
"""

from __future__ import annotations

from pathlib import Path

from harness.eval import masking


def run(
    trial_workspace: Path,
    solver_home: Path,
    *,
    arm: str,
    env: masking.Environment,
    expected: masking.Expected | None = None,
    behavior_assertions: bool = True,
) -> tuple[bool, list[str]]:
    """返回 `(ok, problems)`。`ok=False` 时调用方**必须中止该 trial**。

    ⚠ `expected=None` ⇒ 只做 `.rddf/state` 与遮蔽对象断言（不做路径断言）。
    ⚠ `behavior_assertions=False` ⇒ 两项行为断言**不计 pass 也不计违规**（真跑观测不到，
    见 `masking.probe`）；调用方须自行把它们记进 limitations。
    """
    problems: list[str] = []

    for label, root in (("trial 工作区", trial_workspace), ("solver HOME", solver_home)):
        state = Path(root) / ".rddf" / "state"
        if state.exists():
            problems.append(f"{label} 下存在 .rddf/state（每 trial 前必须不存在）: {state}")

    report = masking.probe(env, arm=arm, expected=expected,
                           behavior_assertions=behavior_assertions)
    problems.extend(report.violations)
    # ⚠ vacuous 不计 pass —— 但也**不得**静默放过（否则「什么都没测到」= 绿）
    problems.extend(f"vacuous（空转，不计 pass）: {item}" for item in report.vacuous)

    return (not problems), problems
