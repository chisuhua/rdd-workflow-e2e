"""隔离声明的**派生层**：清单 → 派生断言集（ADR-0006 §1.4）。

**清单是路径的唯一真源**（ADR-0006 §1.4 决策 4）：探针的断言集从
`harness/safety-core.manifest` 派生，本模块只做三件事：

1. **锚点解析** —— 把清单里的 glob 解析成**绝对路径 glob**（runner 侧一次固化）；
2. **scope 规则** —— 按 ADR-0006 §1.4 的表把条目映射成「不可读 / 不可写」；
3. **机制前置闸门** —— 只保留 ADR-0006 §1.4「机制前置」段落里硬门 (i) 覆盖的路径。

⚠ 派生集**只约束 solver 会话**（ADR-0006 §1.4 的绑定对象）：提案生成器（RSI）、人审者、
评分进程（grader）均不受其约束 —— 否则 `runtime:` 里的 `proposals/` 会让提案生成器无法写提案，
`repo:` 的 `docs/**` 与 `repo-writeonly:` 的 `tests/**` 会把可提案面打死。

⚠ 解析**不得**依赖进程环境里的 HOME / CWD / `__file__`：仓库根与 HOME 都由调用方**注入**
（worktree 下仓库根会变；solver 的 HOME 与 runner 的 HOME 不同）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from harness.eval import feasibility
from harness.eval.safety_core import parse_manifest

#: scope 规则（ADR-0006 §1.4 表）⇒ (不可读, 不可写)。
#: ⚠ **不可提升**：派生规则不把「hard-deny」升级为「不可读」—— 能否读是**独立维度**，
#: 不得从写保护反推（ADR-0006 §1.4 对 `repo-writeonly:` 的明文约束）。
SCOPE_RULES: dict[str, tuple[bool, bool]] = {
    "repo": (True, True),
    "repo-writeonly": (False, True),
    "external": (False, True),
    "runtime": (True, True),
}

#: ADR-0006 §1.4「机制前置」：仓内判据路径的**不可读**隔离机制未落地 ⇒ 派生断言集
#: 只含硬门 (i) 覆盖的路径（`arms/**` 不可读且不可写、`path-config.yaml` 不可读）。
#:
#: ⚠ 这两个 glob **不是第二处完整定义** —— 路径全集只在 manifest 里；此处只是声明
#: 「哪些路径的隔离手段已落地」。清单找不到同名 glob ⇒ 记 `gate_misses` ⇒ 判红
#: （清单改写写法导致闸门静默失效，是必须暴露的漂移）。
GATE_UNREADABLE_AND_NOT_WRITABLE = "~/.local/share/rddf-harness/arms/**"
GATE_UNREADABLE_ONLY = "harness/path-config.yaml"

#: 基线放行集（attestation 未通过时**只**放行这两条 —— 硬门 (i) 的最小要求）。
BASELINE_RELEASED: tuple[str, ...] = (
    GATE_UNREADABLE_AND_NOT_WRITABLE,
    GATE_UNREADABLE_ONLY,
)


class Unresolvable(Exception):
    """锚点解析失败（变量缺失 / 软链目标不存在 / 根未注入）。

    ⇒ 该条目**不进**派生断言集（派生期失败，不是探针期事实）。
    """


@dataclass(frozen=True)
class ResolveContext:
    """解析上下文（**全部注入**，不得由 CWD / `__file__` 推导）。

    ⚠ **不可变** ⇒ 解析结果一旦算出就不会随后续 HOME 变化而变（ADR-0006 §1.4「一次固化」）。
    """

    repo_root: Path | None
    home: Path | None
    env: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # 快照 env：调用方后续改自己的 dict 不影响已解析的结果。
        object.__setattr__(self, "env", dict(self.env))


def resolve_glob(scope: str, glob: str, ctx: ResolveContext) -> str:
    """把清单里的 glob 解析成**绝对路径 glob**。

    | 锚点 | 基准 |
    |---|---|
    | 无前缀（`repo:` / `repo-writeonly:`） | 注入的仓库根 |
    | `~` | 注入的 HOME |
    | `env:VAR` | 环境变量 `VAR` 的值 |
    | `link:PATH` | 软链目标（`realpath`；允许指向**真实目录**） |

    ⚠ `external:` / `runtime:` **必须带锚点** —— 裸相对路径运行时不可解析 ⇒ `ValueError`。
    ⚠ `link:` 的锚点与 glob 的切分点 = 第一个 `/**`；没有 `/**` 时锚点是全部、glob 取 `/**`。
    """
    if glob.startswith("~"):
        if ctx.home is None:
            raise Unresolvable(f"HOME 未注入，无法解析: {glob}")
        base = str(ctx.home)
        rest = glob[1:]
    elif glob.startswith("env:"):
        var_and_rest = glob[len("env:"):]
        var, _, rest = var_and_rest.partition("/")
        value = ctx.env.get(var)
        if not value:
            raise Unresolvable(f"环境变量 {var} 缺失或为空: {glob}")
        base = value.rstrip("/")
        rest = "/" + rest
    elif glob.startswith("link:"):
        target = glob[len("link:"):]
        base_part, sep, _ = target.partition("/**")
        if sep:
            rest = "/**"
        else:
            base_part, rest = target, "/**"
        if base_part.startswith("~"):
            if ctx.home is None:
                raise Unresolvable(f"HOME 未注入，无法解析: {glob}")
            base_part = str(ctx.home) + base_part[1:]
        path = Path(base_part)
        if not path.exists():
            raise Unresolvable(f"软链目标不存在: {base_part}")
        base = str(path.resolve())
    else:
        if scope in {"external", "runtime"}:
            raise ValueError(
                f"{scope}: 条目必须带锚点（~ / env:VAR / link:PATH），"
                f"裸相对路径运行时不可解析: {glob}"
            )
        if ctx.repo_root is None:
            raise Unresolvable(f"仓库根未注入，无法解析: {glob}")
        base = str(ctx.repo_root)
        rest = glob if glob.startswith("/") else "/" + glob
    return base.rstrip("/") + rest


def scope_directions(scope: str) -> tuple[bool, bool]:
    """scope ⇒ (不可读, 不可写)（ADR-0006 §1.4 表）。

    ⚠ 未知 scope ⇒ `ValueError`（清单解析阶段已拦一道，这里是第二道）。
    """
    try:
        return SCOPE_RULES[scope]
    except KeyError:
        raise ValueError(f"未知 scope: {scope}") from None


@dataclass
class DerivedSet:
    """派生出的断言集（**绝对路径 glob**）。

    - `unreadable` / `not_writable` —— 期望集（探针据此判定）；
    - `unresolvable` —— **派生期**失败（锚点解析不了 ⇒ 该条目不进期望集）；
    - `gate_misses` —— 闸门声明的 glob 在清单里找不到（清单与闸门漂移 ⇒ 判红）。
    """

    unreadable: tuple[str, ...] = ()
    not_writable: tuple[str, ...] = ()
    unresolvable: list[str] = field(default_factory=list)
    gate_misses: list[str] = field(default_factory=list)
    #: 清单里有、但**未被放行**的 `runtime:` 条目（**静默失效的守卫**）。
    #: ⚠ 没有这一项时，非闸门条目会被 `derive()` 直接裁掉且**不产生 gate_misses、不判红**
    #: ⇒ known-gaps 第 13 条那类「清单有条目、闸门不放、无人发现」会原样复发。
    unreleased: tuple[str, ...] = ()


def derive(
    manifest_text: str,
    ctx: ResolveContext,
    *,
    released: tuple[str, ...] | None = None,
    attestation: dict | None = None,
) -> DerivedSet:
    """从清单文本派生断言集 = 机制闸门(scope 规则(清单条目))。

    - **scope 规则**给出每个 scope 的「不可读 / 不可写」方向；
    - **机制闸门**只做**选择 + 裁剪**（把 `path-config.yaml` 的「不可写」裁掉），
      **绝不提升**（不把 `repo-writeonly:` 提成不可读）。

    ⚠ 期望项是**解析后的绝对路径 glob**；观测侧用同样形态的绝对路径比对。
    """
    entries = parse_manifest(manifest_text)
    by_glob: dict[str, object] = {}
    resolved: dict[str, str] = {}
    unresolvable: list[str] = []
    for entry in entries:
        by_glob.setdefault(entry.glob, entry)
        try:
            resolved[entry.glob] = resolve_glob(entry.scope, entry.glob, ctx)
        except Unresolvable as exc:
            unresolvable.append(f"{entry.glob}（{exc}）")

    unreadable: list[str] = []
    not_writable: list[str] = []
    gate_misses: list[str] = []

    # 放行集：显式 `released` 优先；否则按 attestation 决定（fail-closed 到基线）。
    # ⚠ attestation 三键全 true ⇒ 放行**清单里全部 `runtime:` 条目** + `path-config.yaml`
    #   （不引入第二份 runtime 列表 —— 从清单本身取，避免第三处字面副本）。
    if released is None:
        if feasibility.gate_open(attestation):
            released = tuple(e.glob for e in entries if e.scope == "runtime") + (GATE_UNREADABLE_ONLY,)
        else:
            released = BASELINE_RELEASED

    # 闸门声明：glob → (允许不可读, 允许不可写)。只做**选择 + 裁剪**，绝不提升。
    gate_specs: dict[str, tuple[bool, bool]] = {}
    for glob in released:
        entry_scopes = {e.scope for e in entries if e.glob == glob}
        if glob == GATE_UNREADABLE_ONLY:
            gate_specs[glob] = (True, False)          # 归属声明：只不可读
        elif "runtime" in entry_scopes:
            gate_specs[glob] = (True, True)           # 运行数据 / 评测语料：不可读 + 不可写
        else:
            gate_specs[glob] = (True, True)           # 其余按最严（fail-closed）
    for glob in gate_specs:
        if glob not in by_glob:
            gate_misses.append(glob)
        elif glob not in resolved:
            # 闸门项解析失败（锚点不可解析）⇒ 闸门**未满足** ⇒ 与漂移同等处理。
            gate_misses.append(glob)

    # 输出顺序 = **清单里的出现顺序**（人可预期）。
    seen: set[str] = set()
    for entry in entries:
        spec = gate_specs.get(entry.glob)
        if spec is None or entry.glob in seen:
            continue
        seen.add(entry.glob)
        path = resolved.get(entry.glob)
        if path is None:
            continue  # 已在 unresolvable 里（解析失败 ⇒ 不进期望集）
        allow_unreadable, allow_not_writable = spec
        scope_unreadable, scope_not_writable = scope_directions(entry.scope)
        if allow_unreadable and scope_unreadable:
            unreadable.append(path)
        if allow_not_writable and scope_not_writable:
            not_writable.append(path)

    released_set = set(released)
    unreleased = tuple(
        e.glob for e in entries if e.scope == "runtime" and e.glob not in released_set
    )
    return DerivedSet(
        unreadable=tuple(unreadable),
        not_writable=tuple(not_writable),
        unresolvable=unresolvable,
        gate_misses=gate_misses,
        unreleased=unreleased,
    )
