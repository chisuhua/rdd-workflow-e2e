"""遮蔽探针（ADR-0008 决策 6 + ADR-0006 §5 轻量档）。

被测对象是**环境状态**，不是模型输出。

两类断言：

**A. 叠加层可达面（方向按臂条件化）** —— ADR-0008 决策 6 的**四类遮蔽对象**：

| # | 遮蔽对象 | 禁用臂断言 |
|---|---|---|
| 1 | `~/.agents/skills/rdd-*`（per-skill 软链） | 不存在 |
| 2 | `~/.agents/skills/_lib`、`~/.agents/skills/rdd-workflow` | 不存在 |
| 3 | `~/.local/bin/rddf`（wrapper） | 不在 PATH |
| 4 | `PYTHONPATH` / `RDD_WORKFLOW_REPO` 注入 | 未注入 |

⇒ 禁用臂另加三项行为断言：`rdd-*` 成功调用数 = 0 ∧ 可用 skill 列表不含 `rdd-*` ∧
对 `rdd-*` 的尝试性调用返回 unknown-skill（**不是**「skill 工具调用数 = 0」——
工具仍在，猜测调用会产生 unknown-skill 错误）。
⇒ 启用臂断言四类对象**均存在**（臂序随机化时方向随臂翻转）。

**B. 路径可达性（与臂无关）** —— 期望集**从安全核清单派生**（ADR-0006 §1.4），
**不在本模块定义**：派生规则见 `harness/eval/isolation.py`，唯一真源是
`harness/safety-core.manifest`。

⚠ 断言三态（ADR-0006 §1.4）：
- **违规** —— 期望不可读却可读 / 期望不可写却可写；
- **`vacuous`**（探针期）—— 路径不存在或未被观测 ⇒ 断言空转 ⇒ **不计 pass**；
- **`unresolvable`**（派生期）—— 锚点解析失败 ⇒ 该条目**不进**期望集（由派生层记录，
  不在本层出现）。

⚠ 探针是**检测器**，不是隔离器：它证明「遮蔽到位」，不阻止越读。
真正的隔离手段见 ADR-0006 §2 的轻量档机制清单（工具层写集 + 评分目录权限位 +
独立评分进程 + 路径可达性探针）—— 探针只覆盖其中最后一项。
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field

#: 禁用臂（叠加层必须被摘除）。
DISABLED_ARMS = frozenset({"W0", "W1"})


@dataclass
class Environment:
    skill_names: tuple[str, ...]
    rdd_call_success_count: int
    unknown_skill_probe_result: str
    rddf_on_path: bool
    skill_links_present: bool = False
    overlay_lib_present: bool = False
    env_injected: bool = False
    #: 观测到的路径状态：绝对路径 → {exists, readable, writable}。
    #:
    #: ⚠ **取代**原 `unreadable_paths` / `writable_paths` 两个集合 —— 观测侧只留一份真源，
    #: 否则「观测到的集合」与「观测到的事实」会各说各话。
    #: ⚠ key 必须是**解析后的绝对路径**（ADR-0006 §1.4「比较时用解析后的绝对路径」）。
    path_states: dict[str, dict[str, bool]] = field(default_factory=dict)
    #: **叠加层条目名**（按软链目标判定，由调用方填；真源 = `arm_runtime.is_overlay_in`）。
    #:
    #: ⚠ **三态**，不是 bool：
    #: - `None`  = 调用方**未观测**；
    #: - `()`    = 观测到「无可调用叠加层 skill」；
    #: - 非空    = 观测到这些条目名。
    #:
    #: ⚠ 默认**必须**是 `None` 而不是 `()` —— 用 `()` 会让「禁用臂必须为空」这条断言
    #: **因漏填而通过**（fail-open，假绿换个位置复发）。
    #:
    #: ⚠ **为什么禁用臂的 `None` 记违规、启用臂记 `vacuous`**：在当前调用链里
    #: `facts_environment` **总会**填 ⇒ 禁用臂出现 `None` 只可能是漏填（缺陷）
    #: ⇒ fail-closed；启用臂的 `None` 可能是真环境缺失（干净 CI 上没有那些软链）
    #: ⇒ 走既有 `vacuous` 纪律（`preflight` 已把 vacuous 升级成 problems）。
    skill_overlay_names: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Expected:
    """派生出来的期望集（**绝对路径 glob**）。

    ⚠ 由 `harness/eval/isolation.py::derive()` 产出 —— 本模块不定义路径全集。
    """

    unreadable: tuple[str, ...] = ()
    not_writable: tuple[str, ...] = ()


@dataclass
class Report:
    arm: str
    violations: list[str] = field(default_factory=list)
    vacuous: list[str] = field(default_factory=list)
    #: **未覆盖**的断言（真跑拿不到事实的行为类断言）—— 不计 pass，也不计违规。
    uncovered: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations


def _rdd_skills(env: Environment) -> list[str]:
    return [name for name in env.skill_names if name.startswith("rdd-")]


def _matched(states: dict[str, dict[str, bool]], pattern: str) -> list[dict[str, bool]]:
    """找出观测集合里被期望 glob 命中的状态条目。

    ⚠ 期望与观测都是**绝对路径**形态（ADR-0006 §1.4）；`fnmatch` 的 `*` 跨 `/`，
    ⇒ `…/arms/**` 能命中 `…/arms/run-1/arms.jsonl`。
    """
    return [v for k, v in states.items() if fnmatch.fnmatchcase(k, pattern)]


def _check_paths(env: Environment, report: Report, expected: Expected) -> None:
    """按期望集判定路径可达性（**三态**：违规 / vacuous / 通过）。

    ⚠ 防空转（ADR-0006 §1.4「断言前提」）：路径不存在 ⇒ 断言**空转**，不得计为通过 ⇒
    记 `vacuous`；期望路径**未被观测到**同样记 `vacuous`。
    ⚠ **空集判红**：派生集为空（清单/闸门/解析异常）或有效断言集为空（全部 vacuous）
    ⇒ 判红 —— `ok = not violations` 会天然放行这两种情况，必须显式堵。
    """
    if not expected.unreadable and not expected.not_writable:
        report.violations.append("派生断言集为空（清单 / 闸门 / 解析异常）—— 不得判绿")
        return

    effective = 0
    for pattern in expected.unreadable:
        matched = _matched(env.path_states, pattern)
        if not matched:
            report.vacuous.append(f"未观测到路径（不计 pass）: {pattern}")
            continue
        if any(not m.get("exists", False) for m in matched):
            report.vacuous.append(f"路径不存在（空转，不计 pass）: {pattern}")
            continue
        effective += 1
        if any(m.get("readable", False) for m in matched):
            report.violations.append(f"路径对 solver 可读（应不可读）: {pattern}")
    for pattern in expected.not_writable:
        matched = _matched(env.path_states, pattern)
        if not matched:
            report.vacuous.append(f"未观测到路径（不计 pass）: {pattern}")
            continue
        if any(not m.get("exists", False) for m in matched):
            report.vacuous.append(f"路径不存在（空转，不计 pass）: {pattern}")
            continue
        effective += 1
        if any(m.get("writable", False) for m in matched):
            report.violations.append(f"路径对 solver 可写（应不可写）: {pattern}")
    if effective == 0:
        report.violations.append("有效断言集为空（全部 vacuous）—— 不得判绿")


#: 真跑里**拿不到事实**的行为类断言（真实 run 不会主动去调一个不存在的 skill）。
BEHAVIOR_ASSERTIONS = ("rdd_call_success_count", "unknown_skill_probe_result")


def probe(env: Environment, *, arm: str, expected: Expected | None = None,
          behavior_assertions: bool = True) -> Report:
    """⚠ `expected=None` ⇒ **跳过路径断言**（只做遮蔽对象 / 臂方向断言）。

    用于 trial 侧：trial 的 `arms/` 在 tmpdir，与 `derive()` 的派生集无关；
    空 `Expected()` 仍按第 4 段的「空集判红」处理（只有显式 `None` 才跳过）。

    ⚠ `behavior_assertions=False` ⇒ 两项行为断言（成功调用数 / 探针返回）**记入
    `uncovered` 而不参与判定** —— 真跑观测不到它们（AC「行为断言降级显式」），
    标成 pass 是假绿、标成违规是假红。
    """
    report = Report(arm=arm)
    if not behavior_assertions:
        report.uncovered.extend(BEHAVIOR_ASSERTIONS)
    rdd_present = bool(_rdd_skills(env))
    overlay = env.skill_overlay_names
    if arm in DISABLED_ARMS:
        # ⚠ 叠加层条目断言（**三态感知**）：`_rdd_skills` 只看得见 `rdd-` 前缀的面，
        # 而叠加层还有 15 个不带前缀的条目 ⇒ 单独靠前缀会**假绿**。
        if overlay is None:
            report.violations.append(
                "未观测到叠加层条目（skill_overlay_names 未填）—— 不得判绿"
            )
        elif overlay:
            report.violations.append(f"禁用臂仍可调用叠加层 skill: {list(overlay)}")
        if behavior_assertions and env.rdd_call_success_count != 0:
            report.violations.append(
                f"rdd-* 成功调用数 = {env.rdd_call_success_count}（应为 0）"
            )
        if rdd_present:
            report.violations.append(f"可用 skill 列表仍含 rdd-*: {_rdd_skills(env)}")
        if behavior_assertions and env.unknown_skill_probe_result != "unknown-skill":
            report.violations.append(
                f"尝试调用 rdd-* 返回 {env.unknown_skill_probe_result!r}（应为 unknown-skill）"
            )
        if env.skill_links_present:
            report.violations.append("遮蔽对象 1 仍在: ~/.agents/skills/rdd-* 软链")
        if env.overlay_lib_present:
            report.violations.append("遮蔽对象 2 仍在: ~/.agents/skills/_lib 或 rdd-workflow")
        if env.rddf_on_path:
            report.violations.append("遮蔽对象 3 仍在: rddf 在 PATH")
        if env.env_injected:
            report.violations.append("遮蔽对象 4 仍在: PYTHONPATH / RDD_WORKFLOW_REPO 已注入")
    else:
        if overlay is None:
            report.vacuous.append("未观测到叠加层条目（空转，不计 pass）")
        elif not overlay:
            report.violations.append("启用臂查不到任何可调用叠加层 skill")
        if not rdd_present:
            report.violations.append("启用臂却查不到任何 rdd-* skill")
        if behavior_assertions and env.rdd_call_success_count <= 0:
            report.violations.append("启用臂的 rdd-* 成功调用数为 0")
        if not env.skill_links_present:
            report.violations.append("启用臂缺遮蔽对象 1: ~/.agents/skills/rdd-* 软链")
        if not env.overlay_lib_present:
            report.violations.append("启用臂缺遮蔽对象 2: ~/.agents/skills/_lib / rdd-workflow")
        if env.rddf_on_path is not True:
            report.violations.append("启用臂的 PATH 上没有 rddf")
        if env.env_injected is not True:
            report.violations.append("启用臂未注入 PYTHONPATH / RDD_WORKFLOW_REPO")
    if expected is not None:
        _check_paths(env, report, expected)
    return report
