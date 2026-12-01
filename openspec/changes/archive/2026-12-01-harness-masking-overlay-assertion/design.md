# design.md — harness-masking-overlay-assertion

> 本文件由**执行该 change 的 agent** 撰写（rdd-builder P1 不生成 `design.md`）。
> 详细设计（A–F 段）见 `.rddf/improvements/harness-masking-overlay-assertion.md` 的 `## What Changes`；
> 本文件只放**不重复**的部分：改动面、风险、实施注意、判据变更记账。

## 1. 这个 change 是什么

**修一个已实测证实的假绿**，顺带修一个**已存在的生产 bug**（前缀误判），并把同一个概念的**四套定义收敛成一套派生关系**。

⚠ **这是判据语义变更，不是纯 bug 修复**：禁用臂的断言集合变了（「必须为空」是新增的），「通过」的定义随之变 ⇒ 阶段 A 的结论是在**旧口径**下得出的，必须交代它在新口径下如何被读（AC-14② / AC-16）。

| 类别 | 内容 |
|---|---|
| **假绿（已实测）** | 禁用臂的 HOME 里躺着 3 个可调用的非 `rdd-` 前缀叠加层 skill ⇒ `probe(W1).ok == True`（零违规） |
| **生产 bug（已实测）** | `str.startswith(RDD_WORKFLOW_REPO)` 把 `/workspace/main/rdd-workflow-e2e` 误判为在 repo 下 ⇒ 任何指向本仓的软链都被算成叠加层 |
| **定义分裂（#18 的成因）** | `_rdd_skills`（前缀）· `skill_links_present`（前缀 bool）· `overlay_lib_present`（名字白名单）· `is_overlay`（软链目标，锚真实根）⇒ 四套 |
| **fail-open** | `Report.ok = not violations` 而 `uncovered` 被 `preflight` 丢弃、`trial_runner` 直接读 `.ok` ⇒ 漏填即通过 |

## 2. 改动面（`## Impact` 段不进 proposal，故在此留档）

| 文件 | 改动 | 风险 |
|---|---|---|
| `harness/eval/arm_runtime.py` | +`is_overlay_in(home, name)` / +`overlay_names_in(home)`；`is_overlay` 改为委托；`startswith` → `Path.is_relative_to`；悬空软链不算叠加层 | 构造侧（`_link_skills`）的输出集合可能因两处语义修正而变 ⇒ AC-12 要求**逐条说明** |
| `harness/eval/masking.py` | `Environment` +三态字段 `skill_overlay_names`；`probe` +两条断言 | 禁用臂 `None` → violation ⇒ **所有未填该字段的调用方会判红**（这是有意的 fail-closed） |
| `harness/eval/dual_path_run.py` | `facts_environment` 改用臂根实算；`skill_links_present` 改为派生 | `_lib` / `rdd-workflow` 被排除 ⇒ `overlay_lib_present` 的职责边界须保持 |
| `harness/eval/trial_runner.py` | env 构造补**实测值** | 漏改 ⇒ 既有隔离机制测试全红（禁用臂「未观测」判红） |
| `harness/eval/cli.py` | payload 解析改三态 | `bool()` 强转会把三态压成两态 ⇒ 必须显式三态 |
| `harness/tests/**` | 新增 `test_cli_masking.py`；扩 `test_arm_runtime` / `test_masking_behavior` / `test_dual_path_run`；既有 env 构造点补字段 | — |

## 3. 风险与约束

- ⚠ **安全核**：`harness/eval/**` 在 `harness/safety-core.manifest:22` 内 ⇒ 改动需人审，**审的是判据语义**不是代码风格。
- ⚠ **干净环境**：真实根里没有那 15 个软链的机器（干净 CI / 新机器）上，W2 的 `skill_overlay_names` 会是 `()` ⇒ **启用臂判红**。这是**合理环境**不是缺陷 ⇒ 走 AC-6 的 `vacuous` 路径 + preflight 前置报错；**不得**因此把断言改弱。
- ⚠ **`SKILLS_ROOT` 在 import 时冻结**（`Path.home()`）：若 harness 自身跑在 `HOME=arm_home` 的进程里，模块级常量会指向臂内 ⇒ 这是引入**可注入判定根**的另一个理由。
- ⚠ **`cli.py masking` 的使用者需新增字段**：payload 无 `skill_overlay_names` ⇒ 禁用臂判红（fail-closed 的预期行为）。⚠ 当前仓内**无任何脚本 / CI 调用**该子命令 ⇒ 不会让 CI 红。
- ⚠ **四套定义的收敛是渐进的**：本 change 只把 `skill_links_present` 改为派生；`overlay_lib_present` 保持独立（它管的是「非可调用条目」，语义不同）。⇒ 注释里写明「新增第五种定义 = 回归」。

## 4. 判据变更的记账（AC-14）

| 子项 | 落点 |
|---|---|
| ① known-gaps #18 的**关闭判据** | 「四套定义收敛到 ≤1 套派生关系 + 变红演练（AC-1）+ 门禁读 `vacuous`/`violation`（AC-5/AC-6）」——**不是**「字段已存在」 |
| ② 阶段 A 结论的**口径标注** | `docs/architecture/agent-harness-and-rsi.md` §5.5：阶段 A 三臂全绿是在旧口径下得出的；新口径重算 W0/W1 叠加层 = 0、W2 非零 ⇒ **结论不变** |
| ③ `docs/runtime-assertion-discipline.md` 的三态判定 | 该文件已有「事实 / 可证伪 / 变红演练」三条；本次引入的「违规 / vacuous / 未观测」三态与 ADR-0006 §1.4 的既有三态**同构** ⇒ 不新增条目，在 known-gaps 里写明理由 |

## 5. 实施注意（执行者必读）

1. **`Environment` 新字段必须放在 `path_states` 之后** —— 前 4 个字段无默认值，插在中间会抛 `non-default argument follows default argument`。
2. **禁用臂的 `None` 是 violation，不是 `uncovered`** —— 这是与既有 `BEHAVIOR_ASSERTIONS`（真跑拿不到事实 ⇒ `uncovered`）**故意不同**的：结构事实在真跑里**总是可得**，缺了就是缺陷。
3. **`_lib` / `rdd-workflow` 不进 `skill_overlay_names`** —— 它们不是可调用的 skill；否则违规文案会写「仍可调用叠加层 skill: ['_lib']」（假话）。它们由 `overlay_lib_present` 单独管。
4. **`is_overlay` 的锚点保持真实根** —— 它服务于**构造侧**（`_link_skills` 从真实根选条目）。观测侧一律用 `is_overlay_in(home, name)`。
5. **既有 env 构造点逐个补字段** —— 逐点清单见 `.rddf/plans/harness-masking-overlay-assertion.md` 的 Task 2 Step 5。**不得**为了变绿而改弱断言。
6. **`criteria_version` 不变** —— `harness/eval/criteria_hash.py:24` 的 `CRITERIA_KEYS = ("oracle",)` 只哈希 case JSON 的 `oracle` 块，**不含** `harness/criteria/*.py` 源码 ⇒ 本 change 不触发 ADR-0003 决策 3 第 5 条 / 决策 4 的既有 case 再审计。⚠ 同一事实也意味着「改 oracle 实现**不会**让任何哈希变红」⇒ 那是**另一个**已知缺口（本次不修，记 backlog）。

## 6. 关联

- 立项：`harness-masking-overlay-assertion`（`.rddf/improvements/harness-masking-overlay-assertion.md`）
- 计划：`.rddf/plans/harness-masking-overlay-assertion.md`（TDD 5 步，6 个 Task）
- 缺口台账：`docs/known-gaps-and-ownership.md` 第 17–20 条（第 18 条本 change 关闭）
- 架构：`docs/architecture/agent-harness-and-rsi.md` §5.5 · `docs/architecture/dual-path-model.md` §4
- ADR：ADR-0006 §1.4（三态）/ §5 威胁模型 ①（遮蔽完整性）· ADR-0008 决策 6（遮蔽对象四类）· ADR-0003 决策 3（准入）
- 前序审稿：`.rddf/reviews/harness-measurement-validity-oracle.md`（B2/B3 的 oracle REJECT 记录 —— 本 change 是它的 **P4** 前置项）
