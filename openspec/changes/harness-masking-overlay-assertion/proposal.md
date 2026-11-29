# harness-masking-overlay-assertion
**优先级**: P1


## Why

`masking.py` 的遮蔽断言按 `rdd-` **前缀**判叠加层，而真实约定是按**软链目标**判。`~/.agents/skills` 现有 **15 个不带 `rdd-` 前缀**但软链到 rdd-workflow 仓的条目 ⇒ 禁用臂的遮蔽断言对它们**恒绿**。

**这是判据语义变更，不是纯 bug 修复**：断言集合变了（禁用臂多一条「必须为空」），「通过」的定义随之变。阶段 A 的结论是在**旧口径**下得出的 ⇒ 本 change 必须交代它在**新口径**下如何被读（见 AC-14）。

### 三条已实测事实（2026-11-29）

1. **假绿**：假 HOME 只放 `add-improve` / `deps` / `roadmap` 三个非前缀叠加层 + `cmake`（非叠加层）⇒ `skill_links_present(现口径)=False` / 按软链目标实际 **3 项** / `probe(W1, behavior_assertions=False).ok = True`（零违规）。

2. **锚点会换出新的假绿**：`is_overlay` 的锚是模块级常量 `SKILLS_ROOT = Path.home()/".agents"/"skills"`（**真实根**）。假 HOME 里放一个真实根**不存在**的软链 `fake-overlay-xyz → rdd-workflow` ⇒ `is_overlay` 判 **False**，按臂 HOME 判 **True**。⇒ 直接借 `is_overlay` 只是把假绿从「非 `rdd-` 前缀」换成「真实根里没有的条目」。

3. **前缀误判（已存在的生产 bug）**：`RDD_WORKFLOW_REPO = /workspace/main/rdd-workflow`，而本仓工作区是 `/workspace/main/rdd-workflow-e2e`。实测：

```
/workspace/main/rdd-workflow-e2e/harness/eval
  startswith('/workspace/main/rdd-workflow')      = True    ← 误判为叠加层
  Path(...).is_relative_to('/workspace/main/rdd-workflow') = False   ← 正确
```

⇒ 任何指向 `rdd-workflow-e2e` 的软链当前都会被算成叠加层。

### 更深的问题：三套定义并存

| 定义 | 落点 | 口径 |
|---|---|---|
| `_rdd_skills` | `masking.py:86` | `rdd-` 前缀 |
| `skill_links_present` | `dual_path_run.py:137` | `rdd-` 前缀 bool |
| `overlay_lib_present` | `dual_path_run.py:138` | 名字白名单 `{_lib, rdd-workflow}` |
| `is_overlay` | `arm_runtime.py:85` | 软链目标（锚真实根） |

⇒ 同一个概念四套定义，这正是 #18 的**成因**。只加一个字段不收敛定义，关闭 #18 之后必然复发。

### 真正的诉求（本 change 的验收哲学）

**「任何一次通过都必须附带『测到了什么』的清单，且该清单不可被静默丢弃」** —— 现状 `Report.ok = not violations` 而 `uncovered` 被 `preflight.py:44-48` 丢弃、`trial_runner.py` 直接读 `.ok` ⇒ 漏填即通过（fail-open）。

## What Changes

**In Scope**:

- `arm_runtime`：新增 `is_overlay_in(home, name)` 与 `overlay_names_in(home)`；`is_overlay` 改为委托（锚点不变）；`startswith` 改 `Path.is_relative_to`；悬空软链不算叠加层
- `masking.Environment`：新增三态字段 `skill_overlay_names`（`None` 未观测 / `()` 观测到空 / 非空）
- `masking.probe`：新增两条断言（禁用臂 `None` → violation 的 fail-closed；启用臂 `None` → vacuous）
- `dual_path_run.facts_environment`：改用**臂根**实算；`skill_links_present` 改为从 `skill_overlay_names` 派生
- `trial_runner` 的 env 构造：补**实测值**（否则禁用臂因「未观测」判红 ⇒ 既有隔离机制测试全红）
- `cli.py::_cmd_masking`：payload 解析改三态（缺 key/null → `None`，`[]` → `()`，数组 → 元组），禁止 `bool()` 强转
- 测试：`test_arm_runtime` / `test_masking_behavior` / `test_dual_path_run` / `test_cli_masking`（新建）+ 既有 env 构造点补字段
- 文档：known-gaps 第 18 条的关闭判据、阶段 A 结论的口径标注、`runtime-assertion-discipline` 的三态判定

**Out of Scope**:

- 行为断言（`rdd_call_success_count` / `unknown_skill_probe_result`）的未覆盖面 —— 真跑拿不到事实，仍标 `uncovered`
- 复制式安装（叠加层条目是**实体目录**而非软链）与「缺 `SKILL.md`」两种形态的识别
- ADR-0006 / ADR-0008 的决策文本（决策 8 的「显式非目标与不削弱条款」保持不变）
- 阶段 A 重跑、阶段 B、`criteria_version` / `taskset_version` 变更
- 模型调用（本 change **$0**，不跑真模型）
### A. `arm_runtime`：分类根可注入 + 修前缀误判 + 悬空策略
```python
def is_overlay_in(home: Path, name: str) -> bool:
    """**指定 HOME** 下该条目是否为可用的叠加层 skill。"""
    entry = Path(home) / ".agents" / "skills" / name
    if not entry.is_symlink():
        return False
    if not entry.exists():          # 悬空软链 ⇒ 不可用 ⇒ 不算叠加层（否则禁用臂假红）
        return False
    return Path(os.path.realpath(entry)).is_relative_to(RDD_WORKFLOW_REPO)   # 不用 startswith
def overlay_names_in(home: Path) -> set[str]:
    root = Path(home) / ".agents" / "skills"
    return {p.name for p in root.iterdir() if is_overlay_in(home, p.name)} if root.is_dir() else set()
def is_overlay(name: str) -> bool:                    # 保留语义与锚点
    return is_overlay_in(SKILLS_ROOT, name)
```
⚠ `overlay_skills()` / `non_overlay_skills()` 的**输出集合不得变化**（它们是臂 HOME 的构造输入）—— 除了 `startswith → is_relative_to` 与「悬空不算」这两处修正。
### B. `masking.Environment` 增字段（append-only，**三态**，放在 `path_states` 之后）
```python
skill_overlay_names: tuple[str, ...] | None = None
#   None  = 调用方未观测
#   ()    = 观测到「无可调用叠加层 skill」
#   非空   = 观测到这些
```
⚠ 默认必须是 `None` 不是 `()` —— `()` 会让「禁用臂必须为空」**因漏填而通过**。
### C. `masking.probe` 加两条断言（三态感知，**fail-closed**）
- **禁用臂 · `None`** ⇒ **violation**：`未观测到叠加层条目 —— 不得判绿`
- **禁用臂 · `()`** ⇒ 通过
- **禁用臂 · 非空** ⇒ **violation**：`禁用臂仍可调用叠加层 skill: [...]`
- **启用臂 · `None`** ⇒ **vacuous**：`未观测到叠加层条目（空转，不计 pass）`
- **启用臂 · 非空** ⇒ 通过
- **启用臂 · `()`** ⇒ **violation**：`启用臂查不到任何可调用叠加层 skill`
**为什么禁用臂的 `None` 记 violation 而不是 vacuous**：在当前调用链里 `facts_environment` **总会**填 ⇒ 禁用臂出现 `None` 只可能是漏填（缺陷）⇒ fail-closed。启用臂的 `None` 可能是真环境缺失 ⇒ 走既有 `vacuous` 纪律（`preflight` 已把它升级成 problems ⇒ 仍判红，但语义是「空转」而非「违规」）。
⚠ **`_rdd_skills` 保留**（`rdd-` 前缀那条断言本身正确），但 `skill_links_present` **改为从 `skill_overlay_names` 派生**（见 E）⇒ 消灭双重定义。
### D. `cli.py::_cmd_masking` **必须改**（三态解析，禁止 `bool()` 强转）
现为 `bool(payload.get("skill_links_present", False))` 风格 ⇒ 三态会被压成两态。改为：
```
key 缺失 → None   |   null → None   |   [] → ()   |   ["a","b"] → ("a","b")
```
### E. `facts_environment`：用臂根判定 + 派生旧字段
```python
overlay = tuple(sorted(n for n in arm_runtime.overlay_names_in(arm_home)
                       if n not in {"_lib", "rdd-workflow"}))       # 这两个不是可调用 skill
skill_overlay_names=overlay,
skill_links_present=any(n.startswith("rdd-") for n in overlay),     # 派生，不再是独立定义
```
⚠ `_lib` / `rdd-workflow` 由 `overlay_lib_present` 单独管 —— 否则违规文案会写「仍可调用叠加层 skill: ['_lib']」（假话）。
### E2. `trial_runner.py` 的 env 构造**必须补实测值**（实施时最易漏）
`harness/eval/trial_runner.py:103` 构造 `Environment` 时**不填**新字段 ⇒ 禁用臂因「未观测」判 **violation**（fail-closed）⇒ `preflight` 判红 ⇒ **既有的隔离机制测试全红**。
修法：填**实测值**（不是 `None`）—— `solver_home` 是 `root/"solver-home"`（每次 trial 新建的临时 HOME）⇒ 实算必为空集：
```python
skill_overlay_names=tuple(sorted(arm_runtime.overlay_names_in(solver_home))),
```
（`test_trial_runner.py` 只测 **W1**（禁用臂），不涉及启用臂断言。）
### F. 收敛路径（写进注释，防止下一次回归）
`skill_links_present` / `overlay_lib_present` 两个旧字段**逐步从 `skill_overlay_names` 派生**；`masking.py` 内**不得**再新增第五种定义。注释里注明「新增第五种定义 = 回归」。

## Capabilities

- MUST：遮蔽断言能看见**非 `rdd-` 前缀**的叠加层条目（`masking.probe` 两条新断言，三态 + fail-closed）。
- MUST：判定根**可指定**（`arm_runtime.is_overlay_in` / `overlay_names_in`），且前缀不误判（`Path.is_relative_to`，不用 `startswith`）。
- MUST：**四套定义收敛** —— `skill_links_present` 从 `skill_overlay_names` 派生；`masking.py` 内不得新增第五种定义。
- MUST：**漏填不可被静默放过** —— 禁用臂 `None` → violation；启用臂 `None` → vacuous（preflight 已把 vacuous 升级为 problems）。

## Impact

- MUST NOT：改 `harness/criteria/**`（case 定义与 oracle）、`criteria_version` / `taskset_version`。
- MUST NOT：改 ADR-0006 / ADR-0008 的决策文本。
- MUST NOT：调用模型（本 change **$0**）。

## Acceptance

### 判据正确性

- [ ] **AC-1 假绿消除（变红演练）**：假 HOME（`tempfile.mkdtemp(dir="/tmp/opencode")`）放 3 个非前缀叠加层 + `cmake` ⇒ `probe(W1).ok == False`，violations 含这三个名字。**修前实测 `ok == True`**。
- [ ] **AC-2 无假红（干净禁用臂）**：只放非叠加层 ⇒ `ok == True`。
- [ ] **AC-3 无假红（启用臂）**：放叠加层（含非前缀）⇒ `ok == True` 且 `skill_overlay_names` 非空。
- [ ] **AC-4 分类根一致性（关键）**：同一临时根里放 ① 只在临时根存在的叠加层 `tmp-only`、② 只在真实根存在的名字 `real-only` ⇒ 断言 `overlay_names_in(临时根)` 含 `tmp-only`、**不含** `real-only`；再把根指到一个空目录 ⇒ 结果为空集（行为随根走，不随 `SKILLS_ROOT`）。**这是 AC-1 能真正变红的前提。**
- [ ] **AC-5 禁用臂漏填 fail-closed**：不填 `skill_overlay_names` 的禁用臂 env ⇒ `ok == False`（violation，不是 uncovered）。
- [ ] **AC-6 启用臂漏填 = vacuous**：不填的启用臂 env ⇒ `ok == True` 但 `vacuous` 含该断言名；且 `preflight` 对该 env **判红**（既有 vacuous→problems 路径）。
- [ ] **AC-7 悬空软链不假红**：假 HOME 放 `dangling → <不存在的路径>` ⇒ 禁用臂 `ok == True`（不可用 ⇒ 不算泄漏）。
- [ ] **AC-8 前缀误判修正**：造一个指向 `RDD_WORKFLOW_REPO` **同级前缀目录**（如 `/workspace/main/rdd-workflow-e2e`）的软链 ⇒ `is_overlay_in` 判 **False**（修前 `is_overlay` 判 True）。

### 调用链与兼容

- [ ] **AC-9 `cli.py` 三态解析**：payload 三态各一条单测（key 缺失 → `None` / `null` → `None` / `[]` → `()` / `["a"]` → `("a",)`）；禁止 `bool()` 强转（AST 断言）。
- [ ] **AC-10 序列化兼容**：不含新 key 的旧 payload ⇒ 解析为 `None`（**不是** `False`、**不是** `()`）。
- [ ] **AC-11 单一真源（AST，不是 grep）**：`masking.py` 内**不得**出现任何文件系统调用（AST 遍历：无 `Path(`、`open(`、`os.` 属性访问）；软链解析只出现在 `arm_runtime.py`。
- [ ] **AC-12 构造侧零回归**：`overlay_skills()` / `non_overlay_skills()` 在真实根上的输出集合与改动前逐项相等（除 `startswith→is_relative_to` 与「悬空不算」两处修正，需逐条说明）。
- [ ] **AC-13 全量单测**：`python3 -m unittest discover -s harness/tests -t .` **退出码 0**（不写死用例数，避免数字失效）。

### 判据变更的记账（本 change 是语义变更，必须有）

- [ ] **AC-14 判据变更记录**：① known-gaps #18 的**关闭判据** = 「四套定义收敛到 ≤1 套派生关系 + 变红演练 + 门禁读 vacuous/violation」；② 阶段 A 的结论标注 probe 口径版本（旧口径 / 新口径，且说明「旧口径下三臂全绿，新口径下重判仍全绿」）；③ 判定 `docs/runtime-assertion-discipline.md` 是否需要新增「三态」条目（若不需要，写明理由）。
- [ ] **AC-15 `trial_runner` stub 路径不回归**：既有 `harness/tests/test_trial_runner.py`（W1 路径）**全绿**；其 env 的 `skill_overlay_names` 为**实测值**（`solver_home` 实算 = 空集），不是 `None`。
- [ ] **AC-16 阶段 A 事实复算（可复现，不依赖 `/tmp`）**：用 `arm_runtime.build_arm_home` 现造 W0/W1/W2 三个臂 HOME（不跑模型，$0）⇒ `overlay_names_in` 计数：W0 = 0、W1 = 0、W2 = **非零**（⚠ 写清口径：`skill_names` 总数 ≈28、`skill_overlay_names` 是其中可调用 skill 的子集，两个数字**不同**）。

