"""trial 编排（**stub solver 驱动，不烧模型预算**）。

一个 trial = 构造工作区 → 每 trial 前断言 → 启动 solver → 采集可达性 → 判定。

⚠ 三条硬约束（每条都对应一个真实踩过的坑）：

1. **`--solver` 无默认值** —— 缺省 ⇒ `SystemExit(2)`。防「默认回落到 `opencode`」把 stub trial 变成真跑。
2. **stub solver 必须是 `harness/` 下的 `.py`** —— `harness/tests/test_no_model_calls.py` 用
   `rglob("*.py")` 扫全 `harness/`；`.sh` 的 stub 会**逃出** AST 扫描。
3. **`state_root` / `out` 必须注入，默认 `tempfile.mkdtemp()`** —— `harness/run.py` 的 `DEFAULT_OUT` 是
   `~/.local/share/rddf-harness` 且 `_run_dir()` 直接 `mkdir` ⇒ 复用该约定会在**真实状态根**下造
   `runs/<stamp>`（而 `runs/**` 本身是 `runtime:` 条目、也是探针要断言的对象）。

⚠ 本机**没有 `arms/`**（known-gaps 第 11 条）⇒ trial **必须先写一条臂索引**，否则 `arms/**` 断言只会
`vacuous`（「不存在」≠「不可读」）⇒ memo `:61` 明文「路径不存在 ⇒ 断言空转，不得计为通过」。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from harness.eval import arm_runtime, arms_index, masking, preflight, probe

#: 以独立 uid 跑 solver 时用的解释器（同 `probe._SYSTEM_PYTHON` 的理由：venv 对 `nobody` 不可达）。
_SYSTEM_PYTHON = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable

#: 允许换 uid 的显式开关（默认关 —— 单测/本地跑不需要 root）。
ALLOW_SUID_ENV = "RDDF_HARNESS_ALLOW_SUID"


@dataclass
class TrialResult:
    arm: str
    ok: bool = False
    problems: list[str] = field(default_factory=list)
    probe_effective: int = 0
    probe_vacuous: list[str] = field(default_factory=list)
    manifest: dict = field(default_factory=dict)
    uid_switched: bool = False
    solver_exit: int = -1


def _require_solver(solver: str | None) -> Path:
    """⚠ 无默认值：缺省 ⇒ exit 2（防默认回落到真模型）。"""
    if not solver:
        print("✗ trial-run 必须给 --solver（无默认值：防回落到真模型）", file=sys.stderr)
        raise SystemExit(2)
    path = Path(solver)
    if not path.is_file():
        print(f"✗ solver 不存在: {solver}", file=sys.stderr)
        raise SystemExit(2)
    if path.suffix != ".py":
        print(f"✗ stub solver 必须是 .py（否则逃出 test_no_model_calls 的 rglob）: {solver}", file=sys.stderr)
        raise SystemExit(2)
    return path


def run_trial(
    *,
    arm: str,
    solver: str | None,
    state_root: Path | None = None,
    solver_uid: int | None = None,
    session_id: str = "s-trial",
    run_id: str = "r-trial",
    prompt_hash: str = "0" * 64,
    path_states: dict[str, dict[str, bool]] | None = None,
    expected: masking.Expected | None = None,
) -> TrialResult:
    """跑一个 trial（stub solver）。⚠ `state_root` 默认 tmpdir —— **绝不写真实状态根**。"""
    solver_path = _require_solver(solver)
    own_root = state_root is None
    root = Path(state_root) if state_root is not None else Path(tempfile.mkdtemp(prefix="rddf-trial-"))

    result = TrialResult(arm=arm)
    workspace = root / "workspace"
    solver_home = root / "solver-home"
    workspace.mkdir(parents=True, exist_ok=True)
    solver_home.mkdir(parents=True, exist_ok=True)

    # ── ① 先写一条臂索引（否则 arms/** 断言空转）──
    arms_dir = root / "arms"
    arms_dir.mkdir(parents=True, exist_ok=True)
    index = arms_index.Index(arms_dir / "index.jsonl")
    index.append(session_id=session_id, run_id=run_id, arm=arm,
                 path_switches=[], prompt_hash=prompt_hash)

    # ── ② 先采集可达性（trial 侧：注入的 path_states 优先，否则真采集）──
    states = path_states if path_states is not None else probe.collect(
        [str(arms_dir), str(arms_dir / "index.jsonl")]
    )

    # ── ③ 每 trial 前断言（硬门 (ii)）──
    # ⚠ `expected=None` ⇒ 只做 `.rddf/state` + 遮蔽对象断言（trial 的 arms 在 tmpdir，
    #   与 derive() 的派生集无关 ⇒ 不做路径断言，避免把「trial 的临时 arms」与
    #   「状态根的真实 arms」混为一谈）。
    env = masking.Environment(
        skill_names=(),
        rdd_call_success_count=0,
        unknown_skill_probe_result="unknown-skill",
        rddf_on_path=False,
        path_states=states,
        # ⚠ **实测值**（不是 None）：`solver_home` 是每次 trial 新建的临时 HOME
        # ⇒ 实算必为空集。填 None 会让禁用臂因「未观测」判红 ⇒ 既有隔离机制测试全红。
        skill_overlay_names=tuple(sorted(arm_runtime.overlay_names_in(solver_home))),
    )
    effective_expected = expected
    ok, problems = preflight.run(workspace, solver_home, arm=arm, env=env, expected=effective_expected)
    result.problems.extend(problems)
    if not ok:
        result.ok = False
        if own_root:
            pass
        return result

    # ── ③ 启动 solver（stub；可选独立 uid）──
    cmd: list[str] = [_SYSTEM_PYTHON, str(solver_path), str(workspace)]
    if solver_uid is not None and os.environ.get(ALLOW_SUID_ENV) == "1":
        cmd = [
            "sudo", "setpriv", f"--reuid={solver_uid}", f"--regid={solver_uid}", "--clear-groups",
            *cmd,
        ]
        result.uid_switched = True
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=300,
        env={**os.environ, "HOME": str(solver_home)},
    )
    result.solver_exit = proc.returncode

    # ── ⑤ 判定（路径断言仅在给了 expected 时做）──
    if effective_expected is not None:
        report = masking.probe(env, arm=arm, expected=effective_expected)
        tracked = len(effective_expected.unreadable) + len(effective_expected.not_writable)
        result.probe_effective = tracked - len(report.vacuous)
        result.probe_vacuous = list(report.vacuous)
        result.problems.extend(report.violations)
    else:
        effective_count = sum(
            1 for st in states.values() if st.get("exists") and not st.get("readable")
        )
        result.probe_effective = effective_count
        result.probe_vacuous = [k for k, st in states.items() if not st.get("exists")]

    # ── ⑤ trial manifest（预算恒 0、无 model 字段）──
    result.manifest = {
        "kind": "trial",
        "arm": arm,
        "session_id": session_id,
        "run_id": run_id,
        "budget_usd": 0.0,
        "cost_usd_actual": 0.0,
        "solver": str(solver_path),
        "uid_switched": result.uid_switched,
    }
    (root / "trial-manifest.json").write_text(
        json.dumps(result.manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    result.ok = not result.problems and result.solver_exit == 0
    return result
