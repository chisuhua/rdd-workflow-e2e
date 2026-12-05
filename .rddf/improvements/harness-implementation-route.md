---
优先级: P1
来源: "docs/architecture/agent-harness-and-rsi.md + dual-path-model.md（Status: Proposed）+ ADR-0001..0009（0006/0008 = Accepted，其余 7 篇 Proposed）+ docs/known-gaps-and-ownership.md（30 条）+ .rddf/roadmap/README.md（phase 骨架 + 日志 A..Q）"
阶段: phase-2
分类: harness
类型: docs
状态: pending（路线文档已落盘；本篇仅做登记与判据固化，**不产生 openspec change**）
---

**优先级**: P1 | **来源**: 架构文档 §2/§4/§5/§6 + ADR-0001..0009 + known-gaps 30 条 | **阶段**: phase-2（跨 phase-1/2/3 的导航层）| **分类**: harness | **类型**: docs
**规范**: `docs/architecture/agent-harness-and-rsi.md`（O/E/R 三层、分期、约束、非目标）、`docs/architecture/dual-path-model.md`（双路径与三臂）、`docs/adr/ADR-0001..0009`
**关联**: 路线文档 `.rddf/roadmap/implementation-route.md`（本篇的落地产物）；伞形改进 `harness-p0.md` / `harness-p1.md` / `harness-p2.md`（**只引用，不重复其 AC**）；`harness-container-tier-runner.md`（T2 轨道的具体载体）；`harness-eval-tier-gates.md`（T1 轨道的已交付部分）

> ⚠ **本篇走内置流程手写**：上游 `add-improve` 的 `pre_create_brainstorm_check.sh` 在本仓**结构性不可用**（要求 7 段 + `**主题**` 字段，主题来源目录 `.rddf/roadmap/{phases,features}/` 不存在；本仓既有 23 篇 improvement 用另一套体例）—— 与 roadmap K 的同一记录一致。

## Why

正式架构文档与 ADR **都已存在**（架构 2 篇 + ADR 9 篇），目标形态到**层与契约**级是可用的；但缺一份「**代码现状 ↔ 架构要求**」的可执行视图，导致三类工作反复重新推导：

1. **状态数字在多处漂移**：capability 正式集规模在四处给出四个数 —— 架构文档「当前态」= **0**、`harness/README.md` 能力边界段 = **3**、`.planner-handoff.json` 两处 = **4** 与 **3**；机判真源只有一条：`grep -ho '"tier": "[a-z]*"' harness/criteria/cases/*.json`（实测 **10 条全 `contract`**、capability **0**）。⇒ 缺一个「唯一真源 + 判据命令」固定的现状声明。
2. **「下一步做什么」散在四处**：ADR 元数据的「关联 change」行、improvement 的 `## design 必决项` / `## P0 前置` / `## 推迟与 blocked`、roadmap 日志 A..Q、`next_sprint_candidates`（handoff，且已过期）。⇒ 「谁决定什么」（architect 决策 / builder change / 跨仓 / 用户预算）没有单一入口。
3. **现状声明没有判别力**：本仓的判定文化是「可自证即无效」（ADR-0008 元数据一般原则、扩量门由 `findings` 重算、fail-closed、`vacuous` 不计 pass）⇒ 一张「看起来完整」的路线表若不附**能把它判红的只读命令**，它就是第 7 处漂移源。

⇒ 本篇的产物是**一份判据化的路线文档**：每行状态附一条只读命令与当前输出，每个候选带前置 / 门禁 / 归属 / 预算 / 可开工五态。

## 意图边界（写死，防验收按弱的那个写）

- 本篇交付 = **路线文档 + 判据固化 + 已证伪现状的登记**；**不交付**任何代码、不新建 openspec change、不跑真模型、不代批预算。
- 路线文档是**派生视图**：不新增决策、不改 ADR / 架构正文、不改 `docs/known-gaps-and-ownership.md`（其写入归属未裁）。
- 「未落地 / 部分」**不等于**「该做」；排序另受 §3.2 不可排入项约束（预算 / 跨仓 / architect 决策三类）。

## What Changes

**A. 路线文档（已落盘）**：`.rddf/roadmap/implementation-route.md`

1. **行集合闭合可复算** = 架构文档 §4/§5/§6 二级小节 13 个 + ADR-0001 决策 2 数据面 1 个 + 缺陷分诊 1 个 = **15 行**，行数断言写进验收。
2. **状态词表五值**：`已落地` / `机制在·真跑不生效` / `部分` / `未落地` / `不适用`；并**写死两个被证伪的候选判据**（ADR Verification 勾选框：160 条仅 1 条已勾、且属 verifier 动作；ADR 元数据「关联 change」行：ADR-0003 仍指向已归档 change）。
3. **每行一条只读判据命令 + 当前输出**；缺口只引用 known-gaps `#N`，落点只引用既有清单，**不复制**决策正文。
4. **顺序表**：5 条轨道（T0 决策收口 / T1 E 层收口 / T2 容器档 / T3 R 层 / T4 跨仓），每行标前置、门禁命令、归属、预算、可开工。
5. **规范门 vs 机械门分栏**：真跑禁令来自 ADR-0006 硬门 (i)（规范），**不是**来自 attestation 机械门（后者三键全 true、`read_attestation` 无 TTL 且不校验 `checked_at`，与 `dual_path_run.py` 注释不符）⇒ 路线不得写「对照 run 被门挡住」。
6. **已证伪的现状声明只登记不改**（4 处，各带复现命令与归属）。
7. **更新机制**：单写者（planner）+ 4 条触发条件 + append-only 变更记录 + 过期自检命令；并标注 `.rddf/reviews/**`、`.rddf/state/**` 不入库 ⇒ 证据须给入库替代真源。

**B. 本篇（登记与判据固化）**：把上述口径、门禁与「不可排入项」写成本仓体例的 improvement，使后续 builder change 可直接引用行 id 与门禁命令。

## Acceptance

- [ ] **AC-1 行数**：`grep -c '^| [OERD]-[0-9]' .rddf/roadmap/implementation-route.md` ⇒ **15**（行集合闭合可复算；v3 起含 O-5「缺陷回收与分诊」）。
- [ ] **AC-2 每行有判据**：15 行均有「只读命令 + 当前输出」两列，且无空格命令（不得含需修改状态的动词）。
- [ ] **AC-3 计数基线**：`grep -c '^### [0-9]' docs/known-gaps-and-ownership.md` ⇒ 30；`grep -h -c '^\s*-\s*\[[ x]\]' docs/adr/ADR-*.md` 求和 ⇒ 160，其中 `[x]` ⇒ 1；`ls .rddf/improvements/*.md | wc -l` ⇒ **23**（截至 2026-12-05，含本篇与 `harness-defect-triage.md`；两篇新增前 21，handoff 写的「18」已过期）；`grep -ho '"tier": "[a-z]*"' harness/criteria/cases/*.json | sort | uniq -c` ⇒ 10 全 contract。
- [ ] **AC-4 状态词表**只出现五值；文中显式列出两个被证伪判据（Verification 勾选框 / ADR 元数据行）并禁止用作判据。
- [ ] **AC-5 门禁两栏**：存在「规范门 vs 机械门」小节；且路线**未**出现「对照 run 被门挡住」这类把机械门当规范的表述。
- [ ] **AC-6 三类不可排入项齐全**：需预算 / 跨仓无写入面 / 需 architect 决策；且写明「capability 0 条不得靠 relabel 扩量」（ADR-0003 决策 6）。
- [ ] **AC-7 现状声明隔离**：第 4 节列出的 4 处 stale/冲突**未被修改**（`git status --short` 只出现两个新增文件 `?? .rddf/roadmap/implementation-route.md` 与 `?? .rddf/improvements/harness-implementation-route.md`），且每处带复现命令与归属。
- [ ] **AC-8 更新机制**：单写者声明、≥3 条触发条件、append-only 变更记录表、≥2 条过期自检命令。
- [ ] **AC-9 引用锚**：正文引用一律用 ADR 条款号 / known-gaps `#N` / slug / 命令；`path:line` 只作辅助并标注「行号会漂移」。
- [ ] **AC-10 证据落点**：凡指向 `.rddf/reviews/**` 或 `.rddf/state/**` 的证据旁，标注「不入库（`.gitignore`）⇒ 换机/CI 不可复核」。
- [ ] **AC-11 不触发 P1**：本 change 只新增两个文档文件，不触碰 ADR-0008 决策 4 的 P1 触发清单路径（`harness/criteria/**`、`harness/eval/cases.py`、`harness/eval/projection.py`、`harness/eval/criteria_hash.py`、宿主写面清单）⇒ `python3 -m harness.eval.cli p1-trigger` ⇒ NOT TRIGGERED。
- [ ] **AC-12 落点权限登记**：路线文档的落点依据、与他人口径的冲突与回退方案（迁入本篇附录）三者齐备。

## design 必决项（歧义收口点，逐条有答案与理由）

| # | 必决项 | 答案 | 理由 |
|---|---|---|---|
| 1 | 行来源是什么？ | 架构文档 §4/§5/§6 的二级小节（13）+ ADR-0001 决策 2 数据面（1）+ 跨 §4.4/§6.1 的「缺陷回收与分诊」（1）= **15 行** | 候选量级差 1–2 个数量级（3 / 13 / ADR 决策条 / 160 个 Verification 框）⇒ 必须闭合声明 + 行数断言，否则漏行不可发现 |
| 2 | 状态判据用什么？ | 只读命令 + 当前输出；五值词表 | Verification 勾选框与 ADR 元数据行均已被证伪 |
| 3 | 「部分」的粒度？ | 必须**指名缺哪一段**；另设「机制在·真跑不生效」单值 | ADR-0006 §1.4 的三段口径是本仓既有真源，四值会压掉 known-gaps #23 的关键区分 |
| 4 | 落点在哪？ | `.rddf/roadmap/implementation-route.md`；冲突已登记，回退 = 迁入本篇附录 | 本仓 `.rddf/roadmap/README.md:3` 与机制层写集都支持 `.rddf/roadmap/**`；上游 skill 的 owns 更窄 ⇒ 登记而非默认 |
| 5 | 「不重复既有 improvement」怎么判？ | 以 `openspec/changes/archive/` + `git log` 判交付，**不读** `状态:` 行；范围 = 落盘前 **21** 篇（不含本篇） | 已证伪 2 处状态行（`harness-contract-expansion` 写 in_progress 但已归档；`harness-eval-tier-gates` 写 A/B pending 但均已归档） |
| 6 | known-gaps 30 条怎么用？ | 只引用 `#N`，不复制状态、不当待办分母 | 含已闭合 / 不可消解 / 已知边界 / 部分闭合 / 跨仓 / 4 条未编号；状态词是自由文本混用 |
| 7 | 路线更新由谁做？ | planner 单写者 + 4 条触发条件 + append-only 台账 | 无机制 = 一次性快照；先例：handoff 停在 `planner_complete_at: 2026-12-03` |

## Capabilities

- 把「架构要求 ↔ 代码现状 ↔ 可执行顺序」收敛为**一份带判据的派生视图**，并明确谁决定什么。
- 为后续 builder change 提供**可引用的行 id 与门禁命令**（避免每个 change 重新推导现状）。
- 把「已证伪的现状声明」显式登记并路由，避免被当成事实继续引用。

## Impact

- **代码**：无。**测试**：无。**P1**：不触发（AC-11）。
- **文档**：新增 2 个文件 —— `.rddf/roadmap/implementation-route.md`、`.rddf/improvements/harness-implementation-route.md`；**不修改**任何既有文件。
- **下游影响**：builder 若按本路线立项，须引用行 id；本路线**不替代** ADR 的决策权，也不构成对任何 ADR 的签批。
- **新增漂移面**：本文件自身即新状态面 ⇒ 以「每行附判据命令 + append-only + 过期自检」约束；metis 指出的「七列复制品」风险已通过缩表消除。

## 预算与人审

- **本 change $0**：纯文档，不跑真模型、不调用 ECI。
- ⚠ **路线内的预算条目一律标 `待用户批准`，不排入可开工序列**：容器档 L0a/L0b/L0c + L1 smoke（ECI spot 实报 + L1 ≤$0.01）、④b 真模型证据。**本路线不代批预算**。
- ⚠ **人审工时**：capability 扩量（ADR-0003 决策 7 / ADR-0008 决策 7 明写不得按凑数倒推）⇒ 10~20 条候选的人审工时须**先实算**再定批次。

## 推迟与 blocked

| 项 | 状态 | 原因 |
|---|---|---|
| capability 集扩量（10~20 条） | blocked | 人审工时未实算；且 `capability = 0` 现状下扩量须先有 tier 语义定案 |
| 容器档（L0/L1 + ④b） | blocked | 待用户批准预算；L0 四层预检未做 |
| R 层任何实现 | blocked（挂起） | ADR-0003 决策 6 分子 = 0；第二条件 checker 未接 CLI；计时起点判据可被手工 run 满足 |
| PR 门接线（T1.1） | 待定案 | 属「PR 侧是否按全集静态准入」的 architect 面口径问题 |
| 缺口状态机读化 | 推迟 | `docs/known-gaps-and-ownership.md` 的写入归属未裁（历史多角色写过） |

## 明确不做（路由出去，不是漏掉）

| 不做 | 路由目标 | 依据 | 触发条件 |
|---|---|---|---|
| 改 ADR / 架构正文 | architect | architect owns | 需要时由 architect 轮处理 |
| 改 `docs/known-gaps-and-ownership.md` | architect / builder（归属未裁） | metis 结论 | 归属裁定后 |
| 改 `harness/**` | builder | 本篇是文档 | 进入具体 change |
| 跑真模型 / 代批预算 | — / 用户 | 硬门 (i) 未满足 | 硬门满足 + 用户批准 |
| 新建 openspec change / 写 `proposal.md` | rdd-builder P0 | 增强层工件归属 | 用户批准立项后 |
| 手写 `.rddf/state/.planner-handoff.json`（修正其 stale） | rdd-planner（增强层 owns；`rdd-skills.sh --json` ⇒ installed=26/26） | 工件归属规则 | 由 rdd-planner 轮处理；本篇**只登记**为 stale（路线 §4） |
| 覆盖 `.rddf/roadmap/README.md` | — | 它是追加式日志 | — |

## metis 结论（1 轮，2026-12-05；输出为**材料**，不是判定）

metis 给出 6 节 + 16 条建议（P0 9 / P1 5 / P2 2）。逐条处置如下（**全部采纳**，均已落到路线文档 v2 或本篇）：

| # | metis 建议 | 处置 | 落点 |
|---|---|---|---|
| P0-1 | 交付物 1 缩为「状态判据表 + 顺序表」，缺口/落点只引用 | ✅ 采纳 | 路线 v2 §2 / §3（v2 = 14 行 7 列 → 判据表 + 顺序表；v3 追加 O-5 = 15 行） |
| P0-2 | 状态枚举改可判五值，保留三值粒度；禁用 Verification 勾选框 | ✅ 采纳 | 路线 v2 §1.2 |
| P0-3 | 行数断言写进 Acceptance（30 / 160 / 21 / 10 全 contract / capability 0） | ✅ 采纳 | 路线 v2 §1.3 + AC-1/AC-3 |
| P0-4 | 增设「规范门 vs 机械门」两栏 + 登记 attestation 残留事实 | ✅ 采纳 | 路线 v2 §3.1 + AC-5 |
| P0-5 | 先裁落点权限（三选一 + 理由） | ✅ 采纳（选「现状落盘 + 显式登记 + 回退方案」） | 路线 v2 表头「落点与权限」+ design 必决项 4 + AC-12 |
| P0-6 | 「不重复既有 improvement」改以 archive + `git log` 判交付，范围 21 篇；「18」登记为过期 | ✅ 采纳（落盘前 21；两篇新增后 23） | design 必决项 5 + §1.3 + §4（handoff 一行） |
| P0-7 | 第一版**隔离而非修改**四处已证伪现状声明 | ✅ 采纳 | 路线 v2 §4 + AC-7 |
| P0-8 | 顺序表显式标三类不可排入项；「容器档 = 当前档但未开工」不得读成「已就绪」 | ✅ 采纳 | 路线 v2 §3.2 + E-5 行 + §3 T2 行 |
| P0-9 | capability 0 条不得靠 relabel 扩量（ADR-0003 决策 6） | ✅ 采纳 | 路线 v2 §3.2 + 推迟与 blocked |
| P1-10 | 更新机制 = append-only + 触发条件 + 自检命令 + 单写者 | ✅ 采纳 | 路线 v2 §5 + AC-8 |
| P1-11 | 体例对齐本仓 23 篇（补「明确不做（路由出去）」「推迟与 blocked」「预算与人审」「metis 结论」） | ✅ 采纳 | 本篇结构 |
| P1-12 | 引用规范：稳定锚优先，`path:line` 标注「行号会漂移」 | ✅ 采纳 | 路线 v2 §6 + AC-9 |
| P1-13 | 指向 `.rddf/reviews/**` / `.rddf/state/**` 的证据标注「不入库」 | ✅ 采纳 | 路线 v2 §5 + AC-10 |
| P1-14 | R 层那行写三件事而非「未落地」 | ✅ 采纳 | 路线 v2 R-1 行（分子真源 / checker 未接 CLI / 计时起点判据） |
| P2-15 | 机读缺口状态：先裁 known-gaps 写入归属 | ⏸ 推迟（已登记） | 推迟与 blocked + 明确不做 |
| P2-16 | 新文件不被 `roadmap_validate_fragments.sh` 覆盖，是否需 `rddf doctor` 覆盖待裁 | ✅ 登记（不做工具改动） | 路线 v2 §5（更新机制自检命令人工可跑） |

⚠ metis 提出的**未核实项**（状态根实际内容、git 工作树与分支状态、`.rddf/plans/` 与 `.rddf/reviews/` 内容）本篇**未做任何断言**；涉及处一律写成「须由一条只读命令实测」。

---

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-12-05 | 首版：路线文档 + 本篇（metis 1 轮，16 条逐条处置） | — |
| 2026-12-05 | 追加：① 用户裁决 T0.4「以现有 2 篇架构 + 9 篇 ADR 为准，不另立终态规格」；② 新增 O-5「缺陷回收与分诊」与 T1.5 轨道（$0，先于容器档）；③ 行数断言 14 → 15 | 用户 2026-12-05 裁决 + `harness.metrics.compute()` 只读复算（快照窗口 2026-10-12 → 2026-11-19） |
