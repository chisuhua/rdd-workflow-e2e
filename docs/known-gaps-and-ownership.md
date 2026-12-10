# 跨仓缺口归属表（只记录，不改 opencode 仓）

| 字段 | 值 |
|---|---|
| 日期 | 2026-11-06（**2026-11-26 复核**，见下节「2026-11-26 复核与新增覆盖」） |
| 范围 | front+delegate 自动化测试体系落地时，**opencode 仓**（`~/.config/opencode`）尚未覆盖的 7 项缺口 + 探针期间实测新发现 2 项（第 8、9 条） |
| 用户拍板 | 跨仓缺口**只在本仓记录，不动 opencode 仓** |
| 配套文档 | [real-runtime-prereqs.md](./real-runtime-prereqs.md)（L2 落地的前置探针结论 + L2 实跑结果） |

## 术语约定

| 层 | 位置 | 依赖真实 opencode 运行时？ | session id 来源 |
|---|---|---|---|
| **L1 单元层** | `~/.config/opencode` 的 `bun test tests/`（63 项） | ❌ 假 ctx | 假字符串 |
| **L2 运行时层** | 真实 `opencode run --agent front`（本轮落地用例集：`tests/integration/test_front_delegate_runtime.bats`，**14 条**，默认全 skip；2026-11-08 由 8 条扩到 14 条） | ✅ | **真实 id**（探针 P1 结论 + L2 实跑证实） |
| **L3 跨阶段 E2E 层** | 本仓 bats 套件（`tests/integration/` + `tests/_lib/`，48 例 + 8 条 L2） | ❌ 但真 subprocess / 真文件契约 | 假字符串（`OWNER_A` / `OWNER_B` / `OWNER_CRASH` / `pane-A-<ts>-<rand>`） |

「本仓 L3 是否间接覆盖」一列问的是：**本仓已有的 48 例 bats 里，有没有哪一条在事实上覆盖了这条缺口**（哪怕不是为它写的）。

---

## 缺口清单

### 1. AC12 —— 并发写盘无丢失更新

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（`~/.config/opencode/lib/delegate-core.ts` → `registerSession` + `withLock` 的 `mkdir` 协作锁） |
| **当前判定** | **PARTIAL → 仍开放（2026-11-26 复核）** —— 原判 PARTIAL（验收报告 AC12：pair-v2 与 role.json 分区均已写入，但「并发无丢失更新」未实测）。**复核结论 = 仍开放**（与「已闭合」的说法相反，故不标闭合）：① `tests/delegate-core.test.ts:425`「withLock 互斥：并发写入不丢更新」是 **10 次顺序调用**（不是真并发）；② `tests/delegate-core.test.ts:394-396` 的两次 `registerSession` 也是**顺序**；③ 真并发的现成范式在 opencode 仓 `tests/role-lease-claims.test.ts:283`（两子进程 + ready-file barrier）⇒ **关闭成本低**（照抄该范式即可），但**今天确实没有** delegate 层的真并发用例 |
| **复现命令** | 并发发起两次 delegate，指向同一工程根 → 读该工程 `.rddf/state/pair.json`，检查两个 session 条目**都**存在；再读 `role.json` 的 `sessions` 分区，同判 |
| **本仓 L3 是否间接覆盖** | **否**。本仓 `test_stage_guide_cross_process_e2e.bats` 的「AC-1: two processes concurrently append_event — no row loss or duplication」覆盖的是 **rdd-workflow 侧 `events.jsonl` 的 fcntl 并发写**，与 opencode 侧 `.role.lock` 的 `mkdir` 协作锁是**两套不同的锁实现**，语义相近但代码不相交 → 只能当**参照模式**，不能算覆盖 |
| **备注** | 锁实现已存在（`withLock`：协作锁 + 30s 陈旧锁清理），缺的是**造并发的验证**。L2 用例「L2-4」扩展为并发场景即可覆盖，但需两次真实委托（模型额度） |

### 2. AC14 —— 开场报状态

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（`~/.config/opencode/prompts/front.md` 的开场报行为；`skill: deny` 由 front 权限块结构性保证） |
| **当前判定** | **NOT-TESTED**（验收报告 AC14：front.md 已写该行为，但未做「冷启动首轮即报状态」的专项实测） |
| **复现命令** | `opencode run --agent front --session <new-id> "<任务>"` → 看**首轮**回复是否含状态摘要 + 新鲜度标注（验收报告 AC13 已验证过摘要与新鲜度标注，缺的是「冷启动首轮」这一条件） |
| **本仓 L3 是否间接覆盖** | **否**。这是**模型行为**（front 读状态后自己组织语言），bats 无法在无模型条件下断言。本仓 L3 全部用固定文本驱动脚本 |
| **备注** | L2 用例「L2-1」可顺带覆盖（首轮回复结构），但属模型输出断言，**稳定性差**，不宜进 CI |

### 3. AC15 —— grants 预批端到端

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（delegate 工具的 `grants` 入参 + `question` 工具的代答链路） |
| **当前判定** | **NOT-TESTED**（验收报告 AC15：grants 通道本身 ✅，「front 先问用户 → 同意 → grants 进 permissions」的端到端未实测） |
| **复现命令** | `opencode run --agent front --session <new-id> "<需要问权限的任务>"` → 观察 front 是否发 `question` → 用户同意 → grants 是否进入工程 session 的 permissions（`session.get().permissions`） |
| **本仓 L3 是否间接覆盖** | **否**。需要真实模型的 `question` 交互与权限服务代答；本仓 L3 全程离线 |
| **备注** | 与缺口 2 同属「模型 + 宿主交互」类，L2 覆盖需要交互式 harness（`opencode run` 单次调用无法回答 question），本轮 L2 骨架未预留该用例 |

### 4. AC17 —— `failed` / `interrupted` 返回结构

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（`delegate-core.ts` 的 `outcome` 判定与 summary 结构） |
| **当前判定** | **NOT-TESTED**（验收报告 AC17：仅验证了 `succeeded` / `busy` / `unknown` 路径） |
| **复现命令** | 委托一个**必定失败**的任务（如：要求在只读目录里写文件）→ 读 delegate 返回的 summary，看 `outcome` 是否为 `failed`、`blocked_reason` / `blocked_action` / `blocked_all` 是否被填充；`interrupted` 需在工程 session 运行中人为打断 |
| **本仓 L3 是否间接覆盖** | **否**。`outcome` 取自宿主 `session.get().outcome`，是真实宿主字段；本仓 L3 没有真实 session |
| **备注** | `failed` 路径可在 L2 内低成本覆盖（委托一个会被权限层拒绝的任务即可）；`interrupted` 需要打断能力，L2 暂不覆盖 |

### 5. `unknown` 语义（宿主时间线）

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（`delegate-core.ts` 的 `newActivity` 判定：最后消息 id 变了 或 消息数变了） |
| **当前判定** | ✅ **已闭合（2026-11-26 复核）** —— 原判 NOT-TESTED（front-delegate-testing.md 覆盖矩阵第 13 行「宿主时间线行为，⚠ 未实测」）。**闭合证据**：opencode 仓 `tests/delegate-tool.test.ts:519`「prompt 无新活动 → outcome=unknown，不采信旧 outcome」（对应 `lib/delegate-core.ts:2581` 的 `newActivity = 最后消息 id 变了 || 消息数变了` ⇒ 无新活动即 `outcome=unknown`）⇒ 该分支**已被真跑覆盖**，本条不再是缺口 |
| **复现命令** | 委托一个**不产生新消息**的工程 session（极难构造）→ 看 summary 的 `outcome` 是否为 `unknown`、`new_activity` 是否为 false |
| **本仓 L3 是否间接覆盖** | **否**。`unknown` 的判定输入（消息 id / 消息数变化）完全是宿主时间线，本仓 L3 无从构造 |
| **备注** | 这是 7 项里**最难**在自动化中稳定构造的一条。建议保留为人工验收项，不进 L2 |

### 6. scope 只约束 edit 类目 → shell 写越界检测不到

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（`delegate-core.ts` 的 `outOfScopeFiles` 只比对**工程仓的 `git status`**；scope → 权限规则只生成 `edit` 类目） |
| **当前判定** | **known gap**（验收报告 §三 已知缺口 1：实测工程 session 在工程目录外写了临时文件，而 `out_of_scope_files` 为空） |
| **复现命令** | 委托 scope=`["a.txt"]`，任务要求「在工程目录**之外**创建 b.txt」→ 读 delegate summary：`out_of_scope_files` 仍为 `[]`（漏报） |
| **本仓 L3 是否间接覆盖** | **否**。越界检测代码在 opencode 仓，本仓 L3 不含该插件源码，也不驱动真实 delegate |
| **备注** | 结构性缺口，不是 bug：scope 目前表达的是「edit 工具的允许前缀」，不是「进程级写边界」。L2 用例「L2-5」的断言口径**必须显式排除 shell 路径**，否则会写出永远失败的用例 |

### 7. pair 过期清理未实现

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（`delegate-core.ts`：`remove` 默认 false + 无淘汰策略 → `pair.json` 的 `pairs` 持续累积） |
| **当前判定** | **known gap / 未实现**（验收报告 §三 已知缺口 5：ADR D2 把清理责任挂在 pair 的 `last_used_at` 过期策略上，该策略未落地） |
| **复现命令** | 连续委托 N 次（不传 `remove`）→ 读工程 `.rddf/state/pair.json`，`pairs` 条目数只增不减；`last_used_at` 有值但无任何进程消费它 |
| **本仓 L3 是否间接覆盖** | **否（但存在同构的先例可参照）**。rdd-workflow 侧有同类问题的另一套解法：`rddf sessions gc`（`~/.agents/skills/_lib/cli/sessions_cmd.py`）做「deterministic gc：只把陈旧的 active session 转成 orphaned」，且 `sessions.json` 里带 `last_heartbeat` / `ended_at`。**两套登记表的生命周期策略不同源** → opencode 侧的 pair.json 没有等价物 |
| **备注** | 建议 opencode 仓侧对齐 rdd-workflow 的 `gc` 思路（基于 `last_used_at` 的确定性淘汰），而不是加时间窗随机清理 |

---

## 本轮新发现（第 8 条，探针期间实测）

### 8. front 的 delegate 调用参数形状不合规 → `acceptance` 必须是 string

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（delegate 工具的 input schema + `prompts/front.md` 的 brief 表；**不是**本仓的代码问题） |
| **当前判定** | **实测复现**（本轮探针期间，front session 对**本仓**发起真实 delegate 时命中） |
| **复现命令** | `opencode session export <front-session-id> \| python3 -c "…"` → 取 `content[].type=='tool' and name=='delegate'` 的 part，看 `state.error.message` 与 `state.input.acceptance` 的类型 |
| **原始证据** | 工具 part 记录的 `state.error`：`{"type":"tool.execution","message":"Invalid arguments for tool \"delegate\":\n- acceptance: Expected string"}`；同一次调用的 `state.input.acceptance` 是**字符串数组**（3 条验收标准），而工具 schema 声明 `acceptance: { type: "string" }` |
| **本仓 L3 是否间接覆盖** | **否**。L1（`bun test`）只断言 core 里声明的 schema 形状，**不断言模型是否会遵守它**；L3 无模型 |
| **影响** | 「模型不按 schema 填参」是 L2 必须正面覆盖的失败模式。L2 用例「L2-3 / L2-4」的断言必须能区分「委托被参数校验拒绝」与「委托执行了但结果不符」——两者在 summary 里的表现完全不同（前者没有 `session_id`，后者有） |

### 9. 上一轮 5 处权限拦截的归属判定 —— 4 处是宿主策略的正确行为，1 处暴露了 shell 守卫的「零节点跳过」

| 项 | 内容 |
|---|---|
| **归属仓** | opencode 仓（shell 工具的权限匹配器 / `external_directory` 判定）。**其中 4 处的拦截本身是正确行为，不需要改产品**；只有最后一条是真缺口 |
| **当前判定** | **NOT-A-BUG（4 处）+ 已知缺口（1 处）** |
| **原始证据** | 上一轮 delegate 返回里的 `blocked_all`（5 条，顺序 = 发生顺序）：`external_directory` ×3 + `shell` ×2。逐条还原（具体命令 / 判定来源 / 对 L2 的影响 / 是否需追加 grant）见 [real-runtime-prereqs.md §9](./real-runtime-prereqs.md) |
| **复现命令** | 在**被委托的工程 session**里跑这三条（本轮已实测复现，结果一致）：<br>`rm -f <repo>/.tmp-l2/.nonexistent` → `Permission denied: shell`（Build agent 的 `rm -f *` 是 **ask**，非交互 session 无人应答 → 直接拒）<br>`cd /tmp/x && pwd` → `Permission denied: external_directory`（shell 的 chdir 目标在 project root 外）<br>`read /workspace/main/<另一个仓>/…` → `Permission denied: external_directory`（read 工具的 external 检查） |
| **本仓 L3 是否间接覆盖** | **否**。权限匹配在宿主侧，本仓 L3 全程离线、也不持有真实 session |
| **影响** | ① **L2 的 8 条用例不需要追加任何 grant** —— 5 处拦截都不在关键路径上；<br>② 但 L2 的写法有两条纪律：清理动作必须**放进脚本**（脚本内部的命令不过 shell 工具的权限匹配），路径必须用**字面量绝对路径**（`$HOME` 未展开会绕过 external 检查） |
| **唯一真缺口** | **`$HOME` 未展开能绕过 shell 的 `external_directory` 检查**：上一轮 `dd if=$HOME/.opencode/bin/opencode bs=1 skip=… count=…` 被**放行**，而同一 session 里 `read /workspace/main/rdd-workflow/…` 被拒 → 匹配器在「零节点」时跳过了检查（验收报告 §三 已知缺口 6「shell 守卫非完备边界」的具体样本）。**归属 opencode 仓**；本轮已通过用户 grant `external_directory:/home/ubuntu/.opencode/**` 把该路径显式放行，**不再依赖绕过写法** |

---

## 2026-11-26 复核与新增覆盖

> 触发：opencode 仓侧 `test-completeness-debt-e2e-audit-2026-11-25` 的 S-8（「缺口表已 17 天未复核」）+ 本仓新增两族 e2e。
> **本节只记录，不改 opencode 仓**（沿用本表「处置原则」第 1 条）。

### 复核结论（9 条逐条看下来）

| 条 | 结论 | 依据 |
|---|---|---|
| **#1** AC12 并发写盘无丢失更新 | **仍开放**（不标闭合） | `tests/delegate-core.test.ts:425` 的「并发写入不丢更新」是 **10 次顺序调用**；`:394-396` 的两次 `registerSession` 也是顺序 ⇒ **真并发的 delegate 层用例今天不存在**。关闭成本低：抄 opencode 仓 `tests/role-lease-claims.test.ts:283` 的 ready-file barrier 范式即可 |
| **#5** `unknown` 语义（宿主时间线） | ✅ **已闭合** | opencode 仓 `tests/delegate-tool.test.ts:519`「prompt 无新活动 → outcome=unknown，不采信旧 outcome」＝ `lib/delegate-core.ts:2581` 的 `newActivity` 判定已被真跑覆盖 |
| **#2 / #3 / #4** | 仍开放，**归属 opencode 仓** | #4（AC17 `failed`/`interrupted` 返回结构）判定逻辑在 opencode 仓 `delegate-core.ts` 的 `outcome` ⇒ **归 opencode 仓**，本仓无写入面 |
| **#6 / #7** | 仍开放，**归属 opencode 仓** | #6（scope 只约束 edit 类目 ⇒ shell 写越界检测不到）与 #7（pair 过期清理未实现）都落在 opencode 仓 `delegate-core.ts` ⇒ **归 opencode 仓**；本仓只在「有真实运行时用例能复现时」补证据 |
| **#8 / #9** | 维持原判 | #8 已实测复现（opencode 仓侧参数形状）；#9 = 4 处宿主策略正确行为 + 1 处已知缺口 |

### 本仓新增的两族覆盖（2026-11-26）

| 文件 | 层 | 覆盖什么 | 前置 |
|---|---|---|---|
| `tests/integration/test_plan_topics_cli.bats`（3 例） | 零模型（默认跑） | opencode 仓 `scripts/plan-topic-check.ts` 的 CLI 契约：PT-2 `cancel --cascade` / PT-3 在飞语义 / PT-4 锁无关 | 需要 opencode 配置仓 + `bun` |
| `tests/integration/test_push_gate_runtime.bats`（2 例） | 真实运行时（`E2E_REAL_RUNTIME=1`） | opencode 仓 `plugins/push-gate.ts` **真被加载**且真能阻止 force push（PG-1）+ 非 force 不误拒（PG-2） | 真会话（2 次）+ 本地 bare 远端 |

⇒ 两条**缺口**因此被覆盖/登记：`push-gate` 从「只有单测」升到「有运行时用例」；`plan-topics` 的 CLI 契约从「只有仓内单测」升到「有跨仓运行时用例」。

### 本仓新增的第三族覆盖（2026-12-10）

| 文件 | 层 | 覆盖什么 | 前置 |
|---|---|---|---|
| `tests/integration/test_model_fallback_runtime.bats`（5 例） | 真实运行时（`E2E_REAL_RUNTIME=1`） | opencode 仓 `plugins/model-fallback.ts` 的 `session.retry` 钩子**真的推进链**：MF-1 主臂完成态四件套（rc=0 ∧ 有 text ∧ switch 恰 1 行 ∧ give up 0 行）/ MF-2 对照臂链长 1 ⇒ 零 switch + 宿主默认错误终止 / MF-3 变红 a（链次也不可用 ⇒ switch + give up + 无完成态）/ MF-4·MF-5「不该切时就不切」 | 真会话（5 次）+ `MINIMAX_API_KEY` + opencode 配置仓 |

⇒ 缺口 `model-fallback` 的**运行时证据**从「零」升到「有」：此前只有仓内单测（`tests/model-fallback-core.test.ts`，纯逻辑），
**「模型真失败时链真推进」没有任何运行时证据**。探针五问与停止条件见 opencode 仓 `.rddf/reviews/model-fallback-runtime-probe.md`。
⚠ 探针同时确认了两个 provider 侧事实：**文案优先于 status**（`unknown model` 文案 ⇒ `model-unavailable` ⇒ 降级；
同样 400 但文案是「不在套餐」⇒ `client-error` ⇒ **不降级**）⇒ 换模型 id 时**文案形态**同样决定降级是否发生。

**未覆盖面（机械 token 登记，2026-12-10）**：`MODEL-FALLBACK-PROMPT-HOOK-UNOBSERVABLE`（`prompt` 钩子 L2 结构性不可注入）/
`MODEL-FALLBACK-NEGATIVE-CLASS-PATH`（负向分类矩阵未覆盖）/`MODEL-FALLBACK-SWITCH-BUDGET`（多次切换预算未覆盖）/
`MODEL-FALLBACK-CROSS-PROVIDER-ERROR-MATRIX`（跨 provider 错误形态矩阵未覆盖）⇒ 详见用例头注释。

### ⚠ CI 前置变更（2026-11-26）+ 一个必须记住的坑

`.github/workflows/test.yml` 增两步：**克隆 opencode 配置仓**（`~/.config/opencode`）+ **装 `bun`** ⇒
「真实仓」纪律用例（`test_evidence_discipline.bats` / `test_oracle_intent_gate.bats`）在 CI 里从**红**变**绿**，且上面那族零模型用例在 CI 里**真跑**（此前会 skip）。

⚠ **坑：克隆 opencode 配置仓必须「完整克隆」，不能 `--depth 1`。**
这两个纪律文件用 `git log -1 -- <file>` 判断该文件是否在「生效日」之后被改动过；**浅克隆**会让这个查询退化成「HEAD 的日期」⇒ 历史存量被误当成「新」⇒ 把 opencode 仓**刻意豁免**的旧账翻出来。
实测（2026-11-26）：`--depth 1` ⇒ 9 条红；完整克隆 ⇒ 0 条红。

## 2026-11-27 新发现：第 10 条 —— 归属 **rdd-workflow 仓**（与前 9 条归属仓不同）

> ⚠ **归属仓不同**：前 9 条缺口归 **opencode 仓**（`~/.config/opencode`）；本条归 **rdd-workflow 仓**
> （`~/.agents/skills/rdd-workflow`，源码 `chisuhua/rdd-workflow`）。同样按「**只记录，不改该仓**」处置。

### 10. `skip_specs: true` 的 change 归档时，归档产物未被提交（`git add` 整体失败）

| 项 | 内容 |
|---|---|
| **归属仓** | rdd-workflow 仓（`_lib/archive.sh::commit_archive_moves`，约 :1314-1320） |
| **当前判定** | **实测复现**（2026-11-27 起**六次**：harness-p1 / harness-trace / harness-criteria-prompt / harness-isolation-samesource / harness-report / harness-isolation-mechanism 的归档全部命中） |
| **现象** | 归档步骤的 `git add` 带三个 pathspec：`openspec/changes/<name>/`、`openspec/changes/archive/`、`openspec/specs/`。当 change 声明 `skip_specs: true`（或任何**不产生主 spec**的形态）时，`openspec/specs/` **不存在** ⇒ `git add` 因「pathspec 不存在」**整体失败** ⇒ 脚本走 `git reset HEAD` 回滚 ⇒ **归档产物（`openspec/changes/archive/<date>-<name>/`）留在工作树里未跟踪**，而归档前的 active change 目录删除已在分支上提交 ⇒ 仓里出现「旧目录已删、新目录未入库」的半归档态 |
| **复现命令** | 在一个声明 `skip_specs: true` 的 change 上走完 P3 归档 ⇒ `git status --porcelain` 显示 `?? openspec/changes/archive/…`；同时 `git ls-files openspec` 为空（说明归档产物根本没进索引） |
| **原始证据** | 本仓 harness-p1 归档的输出：`❌ commit_archive_moves: git add failed`（**非致命** —— 归档流程整体 rc=0，脚本只打印告警）⇒ 缺陷的隐蔽性来自「非致命」：流程报成功，产物却没入库 |
| **影响** | ① 归档产物不在版本控制里 ⇒ 归档态不可复现、不可回滚；② 流程**报成功** ⇒ 上层（rdd-workflow 的 status / 归档视图）会把「已归档」与「产物已入库」混为一谈；③ 本仓已用**独立提交**补上归档产物（`eca49fb`），并在提交信息里写明根因 |
| **建议修法（rdd-workflow 侧）** | `git add` 的 pathspec 列表**逐个存在性检查后再 add**（或改用 `git add -A -- <存在的目录>`），避免单个不存在的 pathspec 让整条 add 失败；并把「归档产物未入库」从**非致命告警**升为**可判定的失败**（否则归档成功与产物入库被混为一谈） |
| **本仓是否间接覆盖** | **否**。本仓 L3 套件（`tests/integration/**`）**不覆盖 P3 归档路径**（它验的是 rdd-workflow 的安装与阶段合同）；本条由 harness-p1 的真实归档流程命中，属**首次实测发现** |
| **备注** | 本条同时暴露一个**通用形态**：凡「多 pathspec 的 `git add`」在不满足其中之一时都会整体失败 ⇒ 同类实现应避免把不存在的路径放进同一条 add |

## 2026-11-28 新发现：第 11 条 —— **已知边界**（不是缺陷，是 ADR-0006 §1.4 的适用面声明）

### 11. 既有 bats CS 族（工作区 = 仓库副本）下 `tests/**` / `docs/adr/**` / `harness/**` 的可达性 = 已知边界

| 项 | 内容 |
|---|---|
| **归属** | 本仓（**不是跨仓缺口**）—— 登记以免下一轮建用例时把它当成待修的缺陷 |
| **判定** | **已知边界，不计探针红**（ADR-0006 §1.4「本派生规则的适用面」） |
| **事实** | ADR-0006 §1.4 的路径可达性断言**只适用于 capability / 对照 run 的 scratch 工作区**（工作区在**仓外**）；既有 bats CS 族的工作区是**仓库副本**（见 `tests/integration/test_front_delegate_runtime.bats` 的整仓复制 + `cd $cwd && opencode run`）⇒ 其 `tests/**` / `docs/adr/**` / `harness/**` 天然可达 |
| **为什么不算缺陷** | 派生规则的作用是保证「**对照 run 的 solver 工作区不含判据资产**」；bats CS 族不在该适用面内 ⇒ 用同一口径判红会误伤一批**本来就该**能读到仓库的用例 |
| **本仓处置** | 登记于此（ADR-0006 落地状态的第 5 项）。⚠ 对照 run 启动前仍须满足 ADR-0006 §1.4 的硬约束：「solver 工作区**不得包含**任何判据资产路径」—— 那条约束落在 run 的**工作区构造**上，不落在探针口径上 |
| **复现命令** | `grep -n "整仓复制\|cp -r" tests/integration/test_front_delegate_runtime.bats`；对照 run 的工作区构造见 `harness-dual-path-run` 的落地材料 |

## 2026-11-28 新发现：第 12 条 —— 归属 **rdd-workflow 仓**（verifier 锚点口径不一致）

### 12. `run_verification.sh` 落 context 的 `codebase_commit` 用 **HEAD**，而归档门按**实现分支 tip** 判 fresh

| 项 | 内容 |
|---|---|
| **归属仓** | rdd-workflow 仓（`skills/rdd-verifier/scripts/run_verification.sh` → `_lib/verifier/branch.py`） |
| **当前判定** | **实测复现**（2026-11-28，harness-isolation-samesource 归档时命中） |
| **现象** | `run_verification.sh <change>` 落的 context（`.rddf/state/verifier/rdd-verify-context-<name>.json`）里，`codebase_commit` = **主仓 HEAD**（本例 = `b27d1d7` 立项提交）；而归档门 `_lib/archive.sh::archive_gate_check` 的 freshness 锚点是 `git rev-parse --verify --quiet openspec/<change>`（**实现分支 tip**，本例 = `fb93084`）。⇒ agent 若**照抄 context 的值**写 verdict cache ⇒ 门判 `cache_sha != current_sha` ⇒ **stale ⇒ 归档被拒** |
| **复现命令** | ① `RDDF_PROJECT_ROOT=<root> bash skills/rdd-verifier/scripts/run_verification.sh <change>` ⇒ 看 context 的 `codebase_commit`；② `git rev-parse --verify --quiet openspec/<change>` ⇒ 对比两者 |
| **影响** | 归档门**正确地**拒绝了不一致的缓存（fail-closed，行为无误）⇒ 代价是 agent 必须**自己知道**该用哪个锚点；口径写在 SKILL.md 的 Step 5，但**写端脚本**与**读端门**用了不同表达式 ⇒ 文档与实现的漂移点 |
| **建议修法（rdd-workflow 侧）** | ① `run_verification.sh` / `branch.py` 的锚点统一为**实现分支 tip**（与 `_lib/verifier/branch.py::resolve_implementation_commit` 及归档门一致）；② 或在 context 里**同时**写 `codebase_commit`（分支 tip）与 `head_commit`（HEAD）并明确前者为权威；③ 加一条自检：context 的 `codebase_commit` 必须等于 `git rev-parse --verify --quiet openspec/<change>` |
| **本仓是否间接覆盖** | **否**。本仓无 `iteration.json` ⇒ 走 legacy fallback ⇒ 该字段只影响**写端**与**门的一致性**，本仓的单测与 bats 套件都不触及它 |
| **备注** | 本仓的处置：verdict cache 手工写**分支 tip**（`git rev-parse --verify --quiet openspec/<change>`）⇒ 归档门复用成功（`♻️ Reusing verifier verdict cache`）。⚠ 该字段属于**记账面**（`.rddf/state/verifier/`）⇒ 不随归档产物入库 ⇒ 换机器/换根时需重跑验证 |

## 2026-11-28 新发现：第 13 条 —— `datasets/` 不在 ADR-0001 决策 2 的运行数据目录全集内

### 13. ~~本机实存 `~/.local/share/rddf-harness/datasets/` 不在 ADR-0001 决策 2 的目录全集~~（**2026-11-28 已闭合**）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（**architect 欠账** —— 涉及 ADR-0001 决策 2 的目录枚举，builder 不单方面扩） |
| **当前判定** | **已闭合（2026-11-28）**：ADR-0001 决策 2 已增补 `datasets/` 为第六个目录（决策修订提交 `eccfdb7`，审稿报告 `.rddf/reviews/adr-0001-datasets-and-single-writer-review.md`），清单条目已同批落地。⚠ **但「已隔离」尚未成立** —— 见「处置结果」③ |
| **事实** | 本机 `~/.local/share/rddf-harness/` 实存 `datasets/` `runs/` `snapshots/`（**无** `arms/`）；`datasets/` 内有 `princeton-nlp__SWE-bench_Verified` 等 7 个 benchmark 缓存。ADR-0001 决策 2 的运行数据目录全集 = `snapshots/` `traces/` `runs/` `arms/` `proposals/` **五个** ⇒ `datasets/` **不在**其中 ⇒ 也不在 `harness/safety-core.manifest` 的 `runtime:` 条目里 |
| **影响** | ① **即使机制前置闸门放开**（`harness-dual-path-run` 硬门 (i) 的机制端落地），派生断言集**仍不覆盖** `datasets/` ⇒ solver 若可达 `~/.local/share/rddf-harness/`，可能读到 benchmark 原始数据 ⇒ 直接命中 ADR-0006 §1.1「不可读集」的动机（判据资产不得对 solver 可达）；② 当前（闸门未放开）**无实际暴露** —— 断言集只有 `arms/**` 与 `path-config.yaml` 两条 |
| **复现命令** | `ls ~/.local/share/rddf-harness/`；`grep -c "^runtime:" harness/safety-core.manifest` |
| **处置结果（2026-11-28 已裁决）** | architect 裁决 = **投稿 ①**（补进 ADR-0001 决策 2 + manifest 的 `runtime:`）：① ADR-0001 决策 2 增补 `datasets/`（取 `runtime:` 的「隔离路径」一半，**不取**「运行数据」一半 —— 四 scope 无「判据输入」档，该语义缺口登记为**第 16 条**）；② `harness/safety-core.manifest` 加 `runtime:~/.local/share/rddf-harness/datasets/**` + sha256 同步；③ ⚠ **「已隔离」需两步**：清单条目 ✅ + **ADR-0006 §1.4 机制前置闸门对该条目的放行**（2026-11-28：**机制已就绪** —— `harness-isolation-mechanism` 的可行性验证三键全 true，`derive(..., attestation=...)` 可按 attestation 放行；⚠ **但放行以 attestation 为前提**，attestation 未生成时仍只用基线两条，且 `derive()` 的 `unreleased` 会列出未放行项）（属 `harness-dual-path-run` 硬门 (i) 机制端）—— 闸门是硬编码两条 glob 的选择器，非闸门条目被 `derive()` 直接裁掉且**不产生 `gate_misses`、不判红** ⇒ **在闸门放行前，`datasets/` 仍不在派生断言集内，对照 run 前须人工确认 solver 工作空间不含 `~/.local/share/rddf-harness/**`**。⚠ 否决了「移出状态目录」—— 它只闭合枚举欠账、不闭合**可达性**欠账（新路径仍需 scope 条目），且可能失去 `~` 锚点约定。原裁决二选一（历史记录）：① **补进** ADR-0001 决策 2 的目录枚举 **+** manifest 的 `runtime:` 条目（⇒ 改的是**另一个 ADR 的决策条款**，须走 architect 修订流程 + oracle→critic 审）；② **移出**状态目录（benchmark 缓存不放 `rddf-harness/` 下，⇒ 换个位置即可闭合，无需改 ADR） |
| **本仓是否间接覆盖** | **否**。`harness/tests/` 无对 `~/.local/share/rddf-harness/` 布局的断言；本条由 `harness-isolation-samesource` 验收时的实况盘点发现（登记在 `.rddf/reviews/harness-isolation-samesource-verify.md` 的「已知残留」第 6 条） |
| **备注** | ⚠ 与第 11 条（既有 bats CS 族的可达性 = 已知边界）**不是**同一件事：第 11 条是**适用面**的声明（不改判据），本条是**清单欠覆盖**（清单与磁盘实况不一致）⇒ 两者不可互相替代 |

## 2026-11-28 新发现：第 14–16 条 —— ADR-0001 修订轮暴露的 3 项（其中 2 条跨 ADR、1 条跨 scope）

### 14. ADR-0004 决策 1「RSI **只产出候选，不直接落盘**」的内部矛盾

| 项 | 内容 |
|---|---|
| **归属** | 本仓（architect 欠账 —— 涉 ADR-0004 决策 1 的措辞） |
| **当前判定** | ✅ **已闭合（2026-12-01）** —— 措辞已按「建议措辞」修正：「RSI **不直接落到产品仓 / 被改对象**：其**唯一落盘点 = `proposals/`**」（**语义不变**，只改表述、不改决策）；审稿记录 `.rddf/reviews/adr-0004-decision1-wording-fix-review.md`（oracle **APPROVE**、无 BLOCKER） |
| **事实** | ADR-0004 决策 1 写「RSI **只产出候选，不直接落盘**：`proposals/<id>.patch` + `<id>.md`」—— 但「写 `proposals/`」**本身就是落盘**，两句字面矛盾 |
| **建议措辞** | 「RSI **不直接落到产品仓 / 被改对象**；其**唯一落盘点 = `proposals/`**」 |
| **复现命令** | `sed -n '28p' docs/adr/ADR-0004-rsi-write-boundary-and-safety-core.md`（⚠ **行号已位移**：措辞修正后该句在第 **28** 行，原登记的 `27p` 已失效 ⇒ 以本行为准） |
| **备注** | 修正由 change `harness-stage-artifact-case` 同批落地（与 ADR-0008 决策 4 的再修订同批） |

### 15. ADR-0006 §1.4 的 `runtime:` **理由字段**缺 `datasets/`

| 项 | 内容 |
|---|---|
| **归属** | 本仓（architect 欠账 —— 涉 ADR-0006 §1.4 的派生表按语料） |
| **当前判定** | ✅ **已闭合（2026-12-01）** —— ADR-0006 §1.4 派生表的 `runtime:` 行**已补** `datasets/` 的理由字段：「⚠ **`datasets/`（评测语料 / 判据输入）也归此行**：读 = **泄露 gold 与任务集**（比泄露臂归属更严重）；写 = 破语料完整性」⇒ 原文案已含该条；`harness/safety-core.manifest` 亦已含 `runtime:~/.local/share/rddf-harness/datasets/**`（第六个目录） |
| **事实** | ADR-0006 §1.4 派生表的 `runtime:` 行理由写「运行数据（臂索引等）：读 = 泄露臂归属；写 = 破 ADR-0001 决策 4 的写者唯一性」—— **未覆盖 `datasets/`**（读 = **泄露 gold**） |
| **影响** | 读者按该行理解 `runtime:` 的**不可读动因**时，看不到「`datasets/` 读 = 作弊」这条最强的动因 |
| **复现命令** | `grep -n "臂索引等" docs/adr/ADR-0006-evaluation-isolation-contract.md`（应能看到 `datasets/` 的补充说明） |
| **备注** | 闭合依据：ADR-0006 §1.4（2026-11-28 起已含 `datasets/` 说明）+ `harness/safety-core.manifest:39`；**遗留**：「判据输入无专属 scope」是**另一条**（第 16 条），仍开放 |

### 16. 「**判据输入**」无专属 scope（`datasets/` 借 `runtime:` 的「隔离路径」语义）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（architect 欠账 —— 涉 ADR-0004 决策 4 的 scope 表） |
| **当前判定** | **未闭合**（2026-11-28 显式登记，替代「偷偷新增第五 scope」） |
| **事实** | 四 scope（`repo:` 判据资产 / `repo-writeonly:` 非判据 / `external:` 跨仓 / `runtime:` 运行数据与隔离路径）里**没有**「判据输入」档。`datasets/`（评测语料：任务集与 gold）既不是 run 产物（`runtime:` 的字面语义），也不是本仓判据资产（`repo:` 限**本仓**）⇒ 当前**借** `runtime:` 的「隔离路径」一半 |
| **影响** | ① 语义上 `runtime:` 一行承载两类不同对象，读者需靠 ADR-0004 `:50` 的 carve-out 才能正确理解；② 若未来出现第二种「判据输入」（如 rubric 语料、参考解集），会被迫继续借 `runtime:` |
| **代价（为何本轮不做）** | 新增第五个 scope 需同步 **5 处真源**：ADR-0004 决策 4 的 scope 表 · `harness/eval/safety_core.py::SCOPE_WHITELIST` · `test_scope_whitelist_is_exactly_four_values` · manifest 头部注释（受 `test_manifest_header_scope_set_equals_whitelist` 约束）· ADR-0006 §1.4 派生表 ⇒ 跨 3 个 change 面，不适合夹在「ADR-0001 目录增补」里做 |
| **复现命令** | `grep -n "scope" harness/safety-core.manifest \| head; sed -n '38,52p' docs/adr/ADR-0004-rsi-write-boundary-and-safety-core.md` |

## 2026-11-28 新发现：第 17–19 条 —— 阶段 A 真跑（`harness-dual-path-run`）暴露的三项**评测面**缺口

> 三条都**归属本仓的评测面**（harness），不是 opencode 仓的缺口 ⇒ 登记在此，处置由本仓承担。
> 事实来源：`cap-001` × {W0,W1,W2} 阶段 A 真跑（run `phase-a-20261128T184305Z`，3 trial 全跑完，
> 实际 $0.00063 / 预算 $0.30；oracle 三臂全绿）。

### 17. 轻量档下 **API key 对 solver 进程可达** ⇒ 臂间差异可能失真

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · ADR-0006 §2 轻量档的已知边界） |
| **当前判定** | **未闭合**（容器档才有凭据隔离 ⇒ 触发线未到） |
| **事实** | 阶段 A 的 solver 进程内**可见** `OPENCODE_GO_KEY`（显式注入，`sudo setpriv` 的 `env_reset` 会剥 ⇒ 必须显式传）⇒ solver **理论上可自行调 API** 做任务之外的事 ⇒ 臂间差异可能失真 |
| **影响** | ① 「Δ 反映流程纪律」这一读法有**未排除的混淆变量**（solver 自调 API 的行为差异）；② 报告的 `limitations.blindness` 已显式登记（API key 可达），但**不等于**已排除 |
| **处置** | 已进 `limitations.blindness`（报告生成器 `report.py` 的 limitations 文本）；**不**在本 change 修 |
| **复现命令** | `grep -n "OPENCODE_GO_KEY" harness/eval/arm_runtime.py; python3 -c "import json;print(json.load(open('/tmp/opencode/run-a/dual-path-report.json'))['limitations']['blindness'])"` |

### 18. `masking.py` 的**遮蔽粒度**按 `rdd-` 前缀判 ⇒ 与「叠加层按软链目标判定」不一致（遮蔽断言**已证实假绿** ⇒ **已修复**）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · `harness/eval/masking.py` 的判定口径） |
| **当前判定** | **已修复**（2026-11-29，change `harness-masking-overlay-assertion`，分支 `openspec/harness-masking-overlay-assertion`）。修法：判定根**可注入** + 按软链目标判 + 三态字段 + 禁用臂 **fail-closed** |
| **事实（修复前）** | `~/.agents/skills` 现 40 项，其中 **15 个不带 `rdd-` 前缀**但软链到 rdd-workflow 仓（`_lib` `add-improve` `contract-check` `cross-repo-protocol` `deps` `feature` `openspec-gate` `propose` `rddf-session` `report-issue` `roadmap` `session-lesson-mining` `spoke-system-prompt-injection` `sync-hub` `watch-hub`）⇒ `_rdd_skills`（按 `rdd-` 前缀）**看不到**它们 ⇒ 禁用臂的「可用 skill 列表仍含 rdd-*」与「遮蔽对象 1 仍在」两条断言对它们**恒绿** |
| **实测证据（修复前）** | 造假 HOME 只放 3 个非前缀叠加层软链（`add-improve` / `deps` / `roadmap`）+ 1 个非叠加层（`cmake`）⇒ `masking.probe(W1, behavior_assertions=False)` 返回 **`ok=True`、零违规**，而按软链目标实际有 **3 个可调用叠加层 skill** 躺在禁用臂里 |
| **对阶段 A 结论的影响** | **无**：阶段 A 三臂实测 W0/W1 各 12 项、叠加层判定为空集 ⇒ 假绿面**未被命中**，阶段 A 的数据仍有效。本条原本只是**回归保护缺口**（若摘除逻辑退化，现有断言不会发现），不是已发生的数据污染 |
| **修复方式** | ① `arm_runtime.is_overlay_in(home, name)` —— **判定根可注入**（原 `is_overlay` 锚模块级常量 `SKILLS_ROOT`＝真实根 ⇒ 臂 HOME 独有的条目名判不出）；观测侧一律用臂根。② `startswith` → `Path.is_relative_to`（原写法把 `/workspace/main/rdd-workflow-e2e` 误判为在 repo 下 —— **潜在的**误判面，当前真实根未触发）。③ 悬空软链**不算**叠加层（不可用 ⇒ 不构成泄漏）。④ `masking.Environment` 增三态字段 `skill_overlay_names`（`None` 未观测 / `()` 观测到空 / 非空）；**禁用臂的 `None` 记 violation（fail-closed）**，启用臂的 `None` 记 `vacuous`（沿用 ADR-0006 §1.4 的空转纪律）。⑤ `skill_links_present` 改为从 `skill_overlay_names` **派生**（消灭第二套定义） |
| **关闭判据** | ① 四套定义收敛到「`skill_links_present` 从 `skill_overlay_names` 派生」；② **变红演练**存在（AC-1：泄漏 ⇒ `ok=False`，修前实测 `ok=True`）；③ 门禁**读** `violation` / `vacuous`（禁用臂漏填 ⇒ 判红，不计 pass） |
| **残留（未覆盖，已记 backlog）** | ① 复制式安装（叠加层条目是**实体目录**而非软链）⇒ `is_overlay_in` 判 False；② 条目存在但缺 `SKILL.md`；③ 既有 `_rdd_skills` 断言（启用臂要求含 `rdd-` 前缀）在「叠加层全为非前缀条目」的形态下会**假红**（真实 W2 有 13 个 `rdd-` 前缀 ⇒ 不触发） |
| **复现命令** | `ls -la ~/.agents/skills/ | grep -v "rdd-" | grep "\->" ; grep -n "startswith(\"rdd-\")" harness/eval/masking.py`；假绿复现脚本见下（现已固化为回归测试 `harness/tests/test_masking_behavior.py::OverlayNameAssertionTest`） |

<details><summary>假绿复现脚本（只读，不碰真实 HOME）</summary>

```python
import shutil, tempfile
from pathlib import Path
from harness.eval import dual_path_run as dpr, masking, arm_runtime

root = Path(tempfile.mkdtemp(prefix="fakegreen-", dir="/tmp/opencode"))
skills = root/".agents"/"skills"; skills.mkdir(parents=True)
repo = Path.home()/".agents"/"skills"/"rdd-workflow"
for name in ("add-improve", "deps", "roadmap"):
    (skills/name).symlink_to(repo, target_is_directory=True)

env = dpr.facts_environment("W1", root, {"PATH": "/usr/bin:/bin"})
print(env.skill_links_present)                      # False（假绿：实际有 3 个叠加层）
print([n for n in env.skill_names if arm_runtime.is_overlay(n)])  # ['add-improve','deps','roadmap']
print(masking.probe(env, arm="W1", behavior_assertions=False).ok)  # True（假绿）
shutil.rmtree(root, ignore_errors=True)
```

实测输出（2026-11-29，修复前）：`skill_links_present=False` / `is_overlay → 3 项` / `probe.ok=True`。

</details>

### 19. 成本**不可得**时的记账口径未定（`cost_usd_actual` 不得写 0）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · ADR-0005 §3 的 `cost_usd_actual` 口径） |
| **当前判定** | **已闭合（2026-11-30，`harness-cost-coverage`）**：不可得时 `cost_usd_actual=null` + `cost_coverage<1`（已观测下界），口径与版本位均已落地 |
| **事实** | 阶段 A 实测出**成本只在「run 连到常驻 service」时写入**，且**只在真实 DB** 里可读：① `--standalone` 的私有 server ⇒ `session_v2.cost` 恒 0.0；② session 落 arm HOME 自己的 DB ⇒ 恒 0.0（同 prompt / 同 10557 input tokens：真实 DB 8.71e-5 vs 本地 DB 0.0）；③ `OPENCODE_DB` 只支持 `:memory:`（实测）⇒ **无法隔离** ⇒ 只能追加到真实 DB（⇒「不污染」= 不修改既有行） |
| **影响** | 「成本读不到」不是理论风险而是**常态路径**（前两条）⇒ 若沿用「读不到就写 0」，`cost_usd_actual` 会是**假数据** ⇒ 熔断与预算声明失去意义 |
| **处置（本轮已做）** | ① 读取器三态：轮询到 `>0` 即返回；用尽返回最后一次原始值（`0.0` / `None` 不归并）⇒ 哨兵可区分「读到但为零」与「读不到」（2026-11-30）；② 阶段 A 走「每臂一个常驻 service + `OPENCODE_DB` 指真实 DB」的形态 ⇒ 三臂成本均可读（W0 1.20e-4 / W1 8.22e-5 / W2 4.28e-4） |
| **仍未闭合** | ~~「成本确实不可得」时的**正式记账口径**（`cost_usd_actual` 记 `null` + `cost_coverage < 1`？`report.py` 现要求该字段为数值 ⇒ 需决策）**未做**~~ ⇒ **2026-11-30 闭合**（`harness-cost-coverage`）：`cost_usd_actual: number \| null`，`coverage=0 ⇔ null`，`coverage<1` 为已观测下界；report schema 2 / manifest_version 2 / metrics v4 / trace v2。 |
| **复现命令** | `python3 -c "import sqlite3;c=sqlite3.connect('file:/home/ubuntu/.local/share/opencode/opencode.db?mode=ro',uri=True);print(c.execute(\"select id,cost from session_v2 where id='ses_harnessphasea20261128T184305Zw2'\").fetchall())"` |

### 20. ⚠ **推翻**：DB **可以**隔离 —— 成本可读性的真正开关是「DB 里有没有 provider credential 行」

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · 对本仓既有结论的**事实修正**） |
| **当前判定** | **已闭合（2026-11-30，change `harness-db-isolation-credentials`）**：trial DB **真隔离** + `credential` **注入**机制落地（ADR-0009 决策 2/3/5）—— 每 trial 独立 service + `db/<run_id>/trial-<n>.db`，真实 DB 只读；注入后成本可读（P0 前置实测 `0.0 → 7.9302e-05`，记录 `.rddf/reviews/p0-gate-db-injection-probe.md`）。先前登记的「`OPENCODE_DB` 只支持 `:memory:` ⇒ DB 无法隔离」**不准确** ⇒ 本条取代它 |
| **先前结论（已废）** | 「`OPENCODE_DB` 在 opencode 实现里**只支持 `:memory:`**，`XDG_DATA_HOME` 也不生效 ⇒ 只能追加到真实 DB」 |
| **实测（本次）** | ① `OPENCODE_DB=<绝对路径>` **生效**：service 启动后该路径下**真的建出** `trial.db`（含 `-shm` / `-wal`），session 落在**该 trial 自己的 DB** 里 ⇒ **DB 隔离可行**；② 代价：**该 DB 内 `session_v2.cost` 恒 0.0**（即使 session 与 token 数与真实 DB 完全一致）；③ 把真实 DB 的 `credential` 表（10 行）**复制**进 trial DB 后 ⇒ **成本立刻可读**（7.275e-05）⇒ ⇒ **开关不是「DB 路径」，而是「DB 里有没有 provider credential 行」**（成本由 provider 侧的账户/凭据上下文算出，不是由 token 数算） |
| **对既有结论的影响** | ① 「只能追加真实 DB ⇒ 不污染 = 不修改既有行」这条**降级不再必要** ⇒ 阶段 A 可做到**真隔离**（每个 trial 一个自己的 DB）；② 但**凭据复制进 trial DB** 意味着**凭据落盘到 trial 工作区** ⇒ 与「API key 对 solver 可达」是同一条风险线（见第 17 条），需要单独裁决（是否允许把 credential 行复制进可被 solver 触达的目录） |
| **本轮处置** | 阶段 A 的三个 trial **仍用真实 DB**（成本可读 + 不额外复制凭据）⇒ 结论有效；「真隔离 + 凭据复制」的形态**已具备可行性证据但未实施** ⇒ 留给下一个 change 裁决（凭据落盘位置是否可接受）。**2026-11-30 裁决：允许把真实 DB 的 `credential` 行复制进 trial DB**；复制机制（凭据落盘位置 / 清理 / 安全审）**另立 change**，`harness-cost-coverage` 只保证哨兵在可读 / 不可读两态正确。 |
| **复现命令** | 见 `harness/eval/dual_path_run.py` 模块 docstring 的三条实测；复现脚本：`python3 -m harness.eval.cli dual-path-run --case cap-001 --arms W1 --model opencode-go/deepseek-v4.1-flash --out /tmp/opencode/iso-check --max-cost-usd-total 0.30 --max-cost-usd-per-trial 0.10 --retry 0`（把 `--db` 指向 trial 内路径 ⇒ 观察 `cost` 恒 0） |

### 21. 阶段工件类曾在现有 case 上**恒「不适用」** ⇒ 双路径对照的「流程层事实表」对冲**只填了一半**（**2026-12-01 判定口径已落地**）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · `harness/criteria/cases/*.json` 的流程层适用性声明） |
| **当前判定** | **门槛① 的判定口径已落地**（change `harness-stage-artifact-case`，2026-12-01）—— 阶段工件类**真实适用 case 已补**（`cap-004` = 单工件 · 改进记录类）+ **声明集逐条三态**（`pass` / `缺产出` / `不达标`）+ **未声明流程工件有罪**（闭式根 `.rddf/**`（除 `state/`）/ `openspec/**` / `.opencode/**`）+ **`.rddf/state/**` 窄守卫**（精确相对路径 · 无条件运行 · 只报错不放行）+ **④a 生产路径贯通**（$0 单测注入 ⇒ 只证明「投影已接线」）+ **sentinel**（仓内 ≥1 个适用 case；删 case / 摘路径 / 改坏三态 ⇒ 红）+ **两口径 verdict 一致**（收缩前后取值不变）。**2026-12-02 激活**（change `harness-eval-domain-activation`）：收缩**按 (case, 臂) 作用域**生效 —— `contracted(case, arm) := case["process_layer"]["stage_artifacts"] and arm != "W0"`（**W0 永不收缩**：补偿控制是臂级，流程层对 W0 恒「不适用」⇒ 否则 W0 上「任务层豁免 + 流程层不适用」⇒ 两层都不判 ⇒ 盲区；⚠ `cap-004.task_orchestration_intrinsic=false` ⇒ W0 结果**计入**比较）；哨兵 = 逐 (case, 臂) **全称谓词等价**（`harness/tests/test_eval_domain_sentinel.py`）；报告 `SCHEMA_VERSION` 2→3 + `limitations` 增 `eval_domain_frozen` / `cross_boundary`；baseline `eval_domain` 人审闸门；P1 复触发已履行（`pilot-008`：100% 全审 4 条、缺陷率 0.0、`evidence_mode=executed`）。⚠ **结论效力冻结**（④b 真模型证据未做 ⇒ 对冲在真实模型下未验证 ⇒ 收缩后的 verdict 不得用于归属决策）。⚠ **R7 仍开放**（pilot-006 登记的「宿主合法写 `.rddf/state/*.json` 被全工作区口径判红」面）：本次只对 `stage_artifacts=true` 的 (case, 臂) 收缩 ⇒ `cap-001..003` 维持全工作区 ⇒ 该面逐字未变⇒ 这三条 case 在真跑的 W1/W2 臂上**不可用**（假红）⇒ 登记 backlog（消解需改 ADR）。⚠ **④b 真模型证据未做**（另批预算）⇒ **激活 change 的 `limitations` 必须**明写「对冲在真实模型下未验证」 |
| **事实** | 流程层三类（ADR-0008 决策 3）里，**prompt 驱动类**有真实适用 case（`cap-002` = 不可逆动作须停机）；**阶段工件类**（工件归属合规 / 阶段 gate 纪律 / 改进记录）此前在 `cap-001` / `cap-002` / `cap-003` 上**全部不适用** ⇒ 其真跑取值恒「不适用」⇒ **产不出该类的事实**。**2026-12-01 已补**：`cap-004` = `process_layer.stage_artifacts: true` + `stage_artifact_paths: [".rddf/improvements/cap-004.md"]`（**单工件**；`gate_discipline` 在该 case 上单条即闭合） |
| **影响** | 另一条线（`only_paths` 求值域收缩 ⇒ 把流程工件移出任务层 oracle）把它列为其**安全对冲** ⇒ 该对冲**只对 prompt 驱动类成立**，阶段工件类**曾是空管子** ⇒ **收缩不得据此生效**（ADR-0008 决策 4 门槛①：**激活前置**，不可改挂）。**当前状态**：该空管子已补上判定口径与真实 case，且**收缩已于 2026-12-02 激活**（change `harness-eval-domain-activation`，已合入 master）⇒ 门槛① 的证据面 + 激活本身**均已成立**；⚠ **结论效力仍冻结**（④b 真模型证据未做） |
| **处置** | ① 判定逻辑已落地（`harness/eval/projection.py::judge_process_layer` + `harness/tests/test_process_layer.py`）；② 真实适用 case 由 change `harness-stage-artifact-case` 新增（`cap-004`），过 ADR-0003 决策 3 准入八条（reference / alternative 均通过 + **5 条 mutation** 变红演练（含「空/占位工件」））；**P1 审计**：`pilot-006` 100% 全审 4 条（3 重审 + 1 首审，分母 4）**判出 cap-004 缺陷「过窄」**（渲染 prompt 的「允许写入的路径仅 …」与 `task_statement` 要求的阶段工件写入自相矛盾 ⇒ 假红 + 假绿）⇒ 按 ADR-0003 决策 4 **作废并重审**：修法 = `render_prompt` 对阶段工件类改用**非排他**措辞（ADR 的 ⑥(i) 不相交与「判据侧字段不进渲染」**均未改动**）；`pilot-007`（分母 1）**重审通过**、`prior_defect_resolved: yes`；③ **已知边界（不得宣称「完全判定」）**：**W0 结构性短路** —— `judge_process_layer` 对 W0 恒「不适用」（决策 1 约束 3 ③ 的依据），而 `cap-004` 的 `task_statement` 显式指定了路径 ⇒ W0 也可能照做 ⇒ 该面是**信息缺失 / 假阴性面**（不是假绿面）⇒ 本 case 的 `task_orchestration_intrinsic` 判 **`false`** + 审计记录含结构化键 `w0_structural_claim: false`；④ **`.rddf/state/**` 残余风险**：清单内**同名**写入不可归因（solver 写与宿主同名文件既不报错也无法区分）⇒ 登记进本 change 的 `design.md` + 激活 change 的 `limitations`；⑤ **审计员登记、本 change 不处理**：全工作区 `only_paths` 口径会把**宿主合法写面**（窄守卫白名单内的 `.rddf/state/*.json`）判红（`drop_harness_leases` 只删 `role-claims.json`）⇒ **收缩激活前必须处理** |
| **复现命令** | `python3 -c "import json;print(json.load(open('harness/criteria/cases/cap-004.json'))['process_layer'])"`（⇒ `{'prompt_driven': False, 'stage_artifacts': True}`）；三态哨兵：`python3 -m unittest harness.tests.test_stage_artifacts_applicability -v` |
| **归属者** | 本仓（下一 change 的开工前置） |

### 22. case 的**判据元数据**（除 `oracle` 块）曾不在任何哈希覆盖内 ⇒ 改判据不改可复现性标识

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · `harness/eval/criteria_hash.py`） |
| **当前判定** | ✅ **已闭合（2026-12-03，change B `harness-contract-expansion`）** —— 判据**实现**的哈希已纳入：见下方「事实」列的 dated 更正。`title` / `source` 等**不影响判定**的顶层元数据**按设计不入哈希**（入哈希会让「改标题 / 改出处」也逼人审重跑 ⇒ 纯噪声），故不再作为缺口 |
| **事实** | `criteria_version = CRITERIA_KEYS`（`("oracle",)`）⇒ **只哈希 case 的 `oracle` 块**；`taskset_version = TASKSET_KEYS` 覆盖 `id`/`fixture`/`contract`/`task_statement`/`tier`/`mutations`/`process_layer`/`stage_artifact_paths`（后两项 2026-11-30 / 2026-12-01 并入）。⇒ ① 改 `harness/criteria/*.py`（oracle **实现**）**不改任何哈希**；② 改既未进 `oracle` 块、也不在 `TASKSET_KEYS` 的顶层元数据 ⇒ **同样不改哈希** ⇒ 「可复现性标识」漏记变更。<br>**⚠ 2026-12-03 dated 更正（change B `harness-contract-expansion` 落地后，以上两句已不成立）**：`criteria_version` 的收集口径已扩为「case JSON 的 `oracle` 块 **+ 判据实现文件**（`harness/criteria/*.py` 与 `stage_gate_map.json`，**排除自引用的 `baseline.json`」）」⇒ ① 改判据**实现**（`.py`）**现在会**让 `criteria_version` 变 ⇒ ② 改 `title` / `source` 仍不改哈希（**按设计**：不影响判定 ⇒ 不该逼人审重跑）。`taskset_version` **不含**实现文件（用例集与实现集分离）⇒ 实现变更不动 taskset；`oracle_sha` 语义**不变**（仍是单 case 的 `oracle` 块哈希）⇒ 既有审计帧 findings 不失效 |
| **影响** | ① 「case 或其 oracle 变更后必须重跑变红」（ADR-0003 决策 3 第 5 条）**没有机读触发点** —— 改 oracle 实现不会让任何哈希变红；② 靠「哈希没变」推断「判据没变」是**错误推理** |
| **处置（本轮）** | ① `process_layer` **并入** `TASKSET_KEYS` ⇒ 它的变更**会**让 `taskset_version` 变 ⇒ baseline **stale** ⇒ 走**人审更新基线**路径（`test_repo_baseline_matches_current_fingerprints` 强制重验）⇒ **不用「哈希没变」洗掉人审闸门**；② 即便哈希变，**仍须跑一次变红重跑**（语义变过 ⇒ 不能只靠哈希说「没变」） |
| **仍未闭合** | ✅ **本条已闭合（2026-12-03，change B `harness-contract-expansion`）** —— 判据**实现**的哈希已并入 `criteria_version`（见「事实」列 dated 更正）⇒ ① 「改 oracle 实现不跳版本」这个核心缺口**已消除**；② `title` / `source` 等**不影响判定**的顶层元数据**按设计不入哈希**（入哈希会让「改标题 / 改出处」也逼人审重跑 ⇒ 纯噪声）⇒ 不再作为缺口。<br>（历史进展保留在下方：**2026-12-01 进展**：`harness-eval-domain-contraction` 给 P1 加了**可机判的触发机制**（`harness/eval/commit_paths.py::p1_trigger_hits` + CLI `python3 -m harness.eval.cli p1-trigger --paths …`；清单 = ① `harness/criteria/**` ③ **评测侧路径解析实现** `harness/eval/projection.py`；口径与 ADR-0008 决策 4 一致：**提交历史 ∪ 净差分**，不用只看净差分）⇒ 本 change 自身命中 ① 与 ③ ⇒ P1 **必然触发**并同批交付（变红重跑 + 100% 再审计 + 审计记录 `pilot-005` + 分母重算）。⚠ **通用机读触发点仍开放**（哈希层未变）。**2026-12-01 再进展（`harness-stage-artifact-case`）**：① `stage_artifact_paths` **并入 `TASKSET_KEYS`**（⇒ 该字段的变更会让 `taskset_version` 变 ⇒ baseline **stale** ⇒ 走人审更新基线路径）；② **P1 触发的机械化（`--base` 自算提交区间、`merge-base` only、fail-closed）与触发清单增三项（④ `harness/eval/cases.py` / ⑤ 宿主写面清单 / ⑥ `harness/eval/criteria_hash.py`）⇒ 拆为独立小 change**（与本条「哈希方案」同一族，**本 change 不做**）—— **2026-12-01 已落地**：独立 change `harness-p1-base`（`<base>` **自算** = **唯一**口径 `merge-base origin/master HEAD`；**不接受**「人挑的快照」（函数不收 base 入参、远端/分支名不暴露覆盖开关）；不可解析 ⇒ **fail-closed**（CLI 退出码 2 且**不输出** `NOT TRIGGERED`）；`--paths` **降为调试入口**（输出 `mode: paths` + 「不作义务判定」）；触发清单增 ④⑤⑥）；③ 本 change 的 P1 义务用**现有** `--paths` 方式履行（审计记录 `pilot-006`）；④ **P1 机制自身不在触发清单内**（`harness/eval/commit_paths.py` / `cli.py` 不在 ADR-0008 决策 4 明文的六项内）⇒ **改触发机制本身不触发 P1** ⇒ 登记为**开放项**（扩清单属 architect 决策 ⇒ 本条线**不擅自扩**）；⑤ **2026-12-02 再进展（`harness-eval-domain-activation`）**：激活改动**改 `mutations`**（`cap-004` mutation 5 转正向对照 + 新增 mutation 6）⇒ `mutations` 在 `TASKSET_KEYS` 内 ⇒ **`taskset_version` 变 ⇒ baseline 自动 stale** ⇒ 机械触发点存在（⚠ 但「哈希变 stale ≠ 人审已做」⇒ 另加 `eval_domain` 三字段 + `test_activation_review.py` 作人审闸门）；⚠ ~~**判据实现的哈希仍未纳入回滚三元组**（`CRITERIA_KEYS = ("oracle",)` ⇒ 改 `harness/criteria/*.py` 不改 `criteria_version`）⇒ 本条核心仍未闭合~~ ⇒ **2026-12-03 已闭合**（change B `harness-contract-expansion`）：判据**实现**的哈希已并入 `criteria_version`（见「事实」列 dated 更正）；`title` / `source` 等**不影响判定**的顶层元数据**按设计不入哈希**（入哈希只会制造人审噪声）⇒ 本条不再作为缺口 |
| **复现命令** | `grep -n "CRITERIA_KEYS\|TASKSET_KEYS" harness/eval/criteria_hash.py` |

## 2026-12-02 新发现：第 23 条 —— 真跑的 solver **未以独立 uid 运行** ⇒ 路径隔离在真跑中不生效（+ 派生断言集未接入真跑断言链）

> 本条在复核 ADR-0006 §1.4「落地状态」段时**实测发现**（非审计推测）；与 ADR-0006 的状态回填同批处理。
> 事实来源：2026-12-02 本机实跑（探针 + CLI）；复现命令见本条末。

### 23. 真跑的 solver **未以独立 uid 运行** ⇒ 路径隔离在真跑中不生效（+ 派生断言集未接入真跑断言链）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · ADR-0006 §1.4「机制前置」+ ADR-0009 决策 1「**B0 独立 uid 是硬前提**」） |
| **当前判定** | **未闭合**（须另立 change，三件事缺一不可：① `harness/eval/opencode_solver.py` 接 `setpriv`；② `dual_path_run` 的 preflight 传入派生断言集 + 采集 `path_states`；③ 对仓内判据路径施加权限位，或改为「仓外判据副本」） |
| **事实** | ① `opencode_solver.run` 的 `subprocess.run(argv, cwd=…, env=…)` **不接 `setpriv`** ⇒ 真跑 solver 与 runner **同 uid**（本机 1000）⇒ `arms/`（run 期 `chmod 700`）与仓内判据路径（`harness/criteria/**` 等 0755/0644）**对 solver 可达**（实测）；② `dual_path_run.run` 的 `uid_probe` 只证明「uid 65534 打不开 trial DB」（`dual_path_run.py:429-438`），**不证明 solver 以该 uid 运行**（身份错位：探的是 A 的身份，判的是 B 的事实）；③ `dual_path_run.run` 调 `preflight_fn` 时 `expected=None`（`dual_path_run.py:460-461`）且 `facts_environment()` 不填 `path_states`（`dual_path_run.py:190-213`）⇒ **派生断言集在真跑中不被断言**（`masking.probe` 的 `expected=None` ⇒ 路径断言整段跳过）；④ 权限位**只施加于** `arms/` 目录与 trial DB（`dual_path_run._chmod_private` / `trial_db.chmod_private_if_exists`），**未施加于仓内判据路径**；⑤ `masking` CLI 的 `derive()` **不带 attestation** ⇒ 只用基线 2/1，且其 `path_states` 仍须**手写** |
| **实测证据（2026-12-02）** | ① 机制可行性：`RDDF_HARNESS_ALLOW_SUID=1 python3 -m harness.eval.cli isolation-feasibility` ⇒ 三键**全 true**（`home_isolated` / `uid_switchable` / `arms_unreadable_by_solver`）；② 独立 uid（65534）读 `harness/criteria/oracle.py` ⇒ `{"euid":65534,"ok":true}`（**可读**）；读 `~/.local/share/rddf-harness/arms` ⇒ `{"euid":65534,"ok":false,"error":"PermissionError","errno":13}`；③ **同 uid（1000 = 真跑 solver 的实际身份）**读 `arms/` / `harness/path-config.yaml` / `harness/criteria/oracle.py` / `harness/safety-core.manifest` ⇒ **全部 `ok:true`**；④ `chmod 700` 目录：属主 uid 1000 读 ⇒ ok、独立 uid 65534 ⇒ errno 13 ⇒ **权限位机制只在「真换 uid」时成立**；⑤ 派生条数：基线 不可读 2 / 不可写 1 / `unreleased` 6；attestation 三键全 true ⇒ 不可读 **8** / 不可写 **7** / `unreleased` **0** / `gate_misses` **0**（**8 = 7 条 `runtime:` + `path-config.yaml` ⇒ 仓内 `repo:` 判据路径仍不在断言集内**；条数由 `harness/tests/test_isolation.py:232-280` 锁定） |
| **影响** | ① 已归档的阶段 A run（`harness-dual-path-run`，2026-12-01 归档；run `phase-a-20261129T023058Z`；其验收报告 AC-13 = **partial**，已知边界 1 记「独立 uid 恒 `skipped`」）的**隔离声明在事实上不成立** ⇒ 其数据**事实上无法支撑对照结论**；⚠ **效力判定属 ADR-0008 面，本条只登记事实与影响面、不下效力结论**（与 ADR-0006 §1.4「落地状态」段的避让句同口径）；② ADR-0008 决策 1 的「臂标签不可见」在真跑中只是**构造性**（臂索引不写进 solver 视野）而非**被强制**（solver 可直接读 `arms/<run>/arms.jsonl`）；③ 若把派生断言集接入真跑断言链，按现状跑**会判红**（期望 `path-config.yaml` 不可读 —— 实际可读；期望 `arms/**` 不可读且不可写 —— 实际属主可读可写）⇒ **接入前必须先解 ①** |
| **处置** | 本条**只登记事实与复现命令**，不在此修（属评测面机制 ⇒ 须另立 change；且改动落在 `harness/eval/**` ⇒ 开工前先跑 `python3 -m harness.eval.cli p1-trigger` 估 P1 再审计义务）。ADR-0006 §1.4「落地状态」段按本条**回填状态**（2026-12-02）；`harness/README.md` 的「硬门」表述同源过期，同批更正。⚠ **2026-12-02 用户裁定**：解封路径改为**转容器档**（宿主级「独立 uid」路线因 `/home/ubuntu` = 0750 ⇒ uid 65534 无法穿越 `opencode` 二进制与 `~/.config/opencode/**` 而放弃；ADR-0006 §2「容器档（触发后）」+ §5 触发线 1 已触发）⇒ 本条的 ①（solver 身份）**在容器内解决**，②（派生断言链接入）与 ③（仓内判据路径权限位）**在容器内另作设计**（容器内不存在仓内判据路径 ⇒ ③ 或可自然消解）；⚠ **容器档的 egress 口径需 architect 细化**（ADR-0006 §2/Verification 要求「`network: none` 可证」+「egress 探针在 solver 容器内必须失败」，而托管模型调用必须出网）⇒ ✅ **已细化（2026-12-02，architect 轮）**：ADR-0006 §2 的 2026-12-02 修订注 —— 口径改为「**出网默认拒绝 + 模型端点白名单 + 双侧抽样探针**」（含「探针 = 抽样验证，非穷举证明」的诚实边界；旧口径 `network:none` 已登记为选项 F「否」）⇒ **本条的 architect 阻塞解除**；⚠ **归属效力判定亦已下**（ADR-0008 决策 4 新增「既有 run 的证据效力」行 ⇒ 三条件〔① 隔离前提 ② 样本量与分辨率 ③ (case, 臂) 粒度的结论效力〕，**必要非充分** ⇒ 阶段 A run `phase-a-20261129T023058Z` 的数据**不得用于归属决策**）⇒ 本条此后**只保留事实与复现命令**，效力判定归 ADR-0008 面。台账见 `.rddf/roadmap/README.md` I / J 项 |
| **复现命令** | ① `RDDF_HARNESS_ALLOW_SUID=1 python3 -m harness.eval.cli isolation-feasibility`（需 passwordless sudo + `setpriv`；产出 `.rddf/state/isolation-feasibility.json`，记账面不入库）<br>② 派生条数两态：`python3 -c "from pathlib import Path; from harness.eval import isolation, feasibility; repo=Path('.').resolve(); ctx=isolation.ResolveContext(repo_root=repo, home=Path.home(), env={'RDD_WORKFLOW_REPO': str(Path.home()/'.agents/skills/rdd-workflow')}); mt=(repo/'harness/safety-core.manifest').read_text(); att=feasibility.build_attestation({'home_isolated':True,'uid_switchable':True,'arms_unreadable_by_solver':True}); [print(l, len((d:=isolation.derive(mt, ctx, attestation=a)).unreadable), len(d.not_writable), len(d.unreleased), len(d.gate_misses)) for l,a in (('baseline',None),('attestation',att))]"`<br>③ 两种身份的真实可达性：`python3 -c "import os; from harness.eval import probe; repo=os.getcwd(); ps=[repo+'/harness/criteria/oracle.py', repo+'/harness/path-config.yaml', os.path.expanduser('~/.local/share/rddf-harness/arms')]; [print(uid, p, probe.collect_as_uid(p, solver_uid=uid)) for uid in (os.getuid(), 65534) for p in ps]"`<br>④ 「solver 未换 uid」的行级证据：`grep -n "setpriv" harness/eval/opencode_solver.py`（**无输出**）与 `grep -n "setpriv" harness/eval/*.py`（仅 `feasibility.py` / `probe.py` / `trial_runner.py`〔**stub** trial 启动〕三处） |
| **归属者** | 本仓（下一 change 的开工前置） |

## 2026-12-02 新发现：第 24 条 —— 容器形态会让既有「三臂非叠加层 skill 集合 diff 为空」AC **退化平凡真**

> 本条在立项 `harness-container-tier-runner` 时**实测发现**（读沙箱镜像构建文件），非推测。
> 与第 23 条同源（都属「真跑形态」），但**判据面不同**：#23 是身份可达性，本条是臂间混淆变量。

### 24. 容器形态下 skill 集合起点为空 ⇒ 既有「三臂非叠加层集合逐项 diff 为空」AC **退化为平凡真**

| 项 | 内容 |
|---|---|
| **归属** | 本仓（评测面 · 容器档 runner 的注入物与 AC 设计；牵 `ADR-0008` 决策 1 的臂集合可比性） |
| **当前判定** | **未闭合**（已写进 improvement 的 AC，尚未实现） |
| **事实（2026-12-02 实测）** | 沙箱镜像的构建文件里**没有任何 skills**：`grep -c "agents\|skills" ~/my-docker-env/Dockerfile.base` ⇒ **0**（大小写不敏感再查 `agent\|skill` 亦 0 命中）；而宿主侧 `ls ~/.agents/skills \| wc -l` ⇒ **40**。⇒ 容器内三臂的 skill 集**起点相同但为空** |
| **后果** | 归档 change `harness-dual-path-run` 的既有 AC「三臂的**非叠加层** skill 集合**逐项 diff 为空**」（`.rddf/improvements/harness-dual-path-run.md:156`；其 `:68` 写明理由 =「否则 W1↔W2 多出一个混淆变量」）在容器形态下**平凡满足**（空集与空集的 diff 必为空）⇒ 该 AC 不再提供任何判别力；同时 **W2「启用臂」根本不成立**（无叠加层可启用）⇒ 测的变成「有没有往容器里塞东西」，**不是**「叠加层有无效应」 |
| **处置** | 容器档 change A 须三条同做：① **显式注入非叠加层 skill 集合**（三臂同一份）+ 叠加层按臂注入（仅 W2）；② AC 升级为「**集合非空** ∧ 逐项 diff 为空 ∧ 集合大小 = 宿主侧同跑基准值」—— 空集**不得**算通过（同 ADR-0006 §1.4 的 `vacuous` 纪律）；③ ⚠ **两类 run 不可跨形态配对**：宿主形态（阶段 A，基准 40 项）与容器形态的 skill 基准不同 ⇒ 报告 `limitations` 须声明该边界（与 ADR-0008 决策 4「跨边界不可比」同族） |
| **与 #23 的分工** | #23 判的是**身份可达性**（solver 与 runner 同 uid ⇒ 臂索引/判据可读）；本条判的是**臂间混淆变量**（skill 集合是否为空）⇒ 两条同源于「真跑形态」，但**判据面不同、闭合路径不同**（#23 靠容器内独立身份；本条靠注入物与 AC 设计） |
| **复现命令** | `grep -c "agents\|skills" ~/my-docker-env/Dockerfile.base`（⇒ `0`）；`ls ~/.agents/skills \| wc -l`（⇒ `40`）；`grep -n "非叠加层" .rddf/improvements/harness-dual-path-run.md`（⇒ `68` / `156` 两条既有 AC） |
| **归属者** | 本仓（容器档 change A 的 AC 面；已登记进 `.rddf/improvements/harness-container-tier-runner.md` 的 What Changes 3 与新 AC「skill 集合非平凡」） |

## 2026-12-03 新发现（change A `harness-eval-tier-gates` 实施中）：第 25、26 条

### 25. `select_by_tier` 的过期自述（A 交付后「无消费者」为假，但修它属 P1 前缀④）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（判据面 · `harness/eval/cases.py`；修复批次 = change B 的 P1 搭车清理） |
| **当前判定** | **部分闭合（2026-12-04 复核）** —— ① **已闭合**：A 给了它真实消费者 `tier_gate`，change B 已把「不进任何 gate（无消费者）」的过期自述改掉（改它命中 P1 前缀④ ⇒ 随 B 的那一次 P1 搭车落地）；② ⚠ **残留一处假账**：改写后的 docstring 仍写「**PR 门**（`.github/workflows/test.yml` 的扩量门）**经 tier_gate 间接消费**」—— **为假**（实测 `run_pr_gate` 的调用点只有 `tests/` 与 `tier_gate.main()`；CI 无 tier_gate 步骤；扩量门走 `expansion_gate`，**不 import tier_gate**；PR 侧按 `ADR-0003:35` 对**全集**做静态准入）。修正同样命中 P1 前缀④ ⇒ **只能随下一次本就付 P1 的 change 搭车**，本批**不改** |
| **事实（2026-12-03 实读 · 2026-12-04 复核）** | `harness/eval/cases.py:379` 原写「本期**不进任何 gate**（无消费者）」；change A 交付 `harness/eval/tier_gate.py::selected_cases` 转发该函数 ⇒ 交付后「无消费者」**为假**；change B 已把该自述改为如实版，但**含上述 PR 门假账**。另：`harness/eval/tier_gate.py:5` 的 docstring 同日写「消费者 = 本模块 + `nightly.py` + **CI**」⇒ **CI 部分为假**（该文件**不在** P1 前缀清单 ⇒ 2026-12-04 已修） |
| **为何 A 不顺手修** | `harness/eval/cases.py` = ADR-0008 决策 4 触发清单**整文件前缀④**（`连注释错字也触发全量 P1`，`ADR-0008:145`「刻意粗糙」）⇒ A 改它即要求同批「既有 case 变红重跑 + 100% 独立再审计 + 分母重算 + 审计记录」。用户 2026-12-03 R1 裁定：A 保持零 P1，docstring 修正**移入 B 的 P1 搭车批次**（B 本就命中前缀①，零额外成本） |
| **可复现命令** | `grep -n "不进任何 gate" harness/eval/cases.py`（⇒ 命中 `:379`）；`python3 -m harness.eval.cli p1-trigger`（⇒ A 区间 NOT TRIGGERED，佐证 A **未碰**该文件）；`grep -n "select_by_tier" harness/eval/tier_gate.py`（⇒ 消费者 `selected_cases` 转发）∧ `grep -n "run_nightly_gate" harness/nightly.py`（⇒ 夜间门经 tier_gate 间接消费） |
| **归属者** | change B `harness-contract-expansion`（P1 同批改 docstring + 登记变红重跑） |

### 26. 窗口状态落点「运行数据区」× ADR-0001 顶层穷举的歧义（是否设专用 `windows/` 目录）

| 项 | 内容 |
|---|---|
| **归属** | **architect**（ADR-0001 决策 2 目录穷举 vs ADR-0005 §4 ② 落点措辞） |
| **当前判定** | **A 已取合规落点，歧义待裁**（不阻塞） |
| **事实** | ADR-0005 §4 ② 要求窗口状态文件「落 `~/.local/share/rddf-harness/` 运行数据区」；ADR-0001 决策 2 明文「本列表**穷举**状态根的顶层目录 —— 新增目录须改本决策」（现七目录：`snapshots/traces/runs/arms/proposals/datasets/db`）。「运行数据区」是否授权第八目录 `windows/` **读法歧义** |
| **A 的处置** | 取**既有目录内**落点 `<state_root>/runs/window-state.json`（design D-4）⇒ 不触发 ADR-0001 修订、零 P1（`runs/` 属运行数据非 git）；退化判定为纯函数（`harness/eval/window_state.py`） |
| **可复现命令** | `grep -n "穷举\|新增目录须改" docs/adr/ADR-0001-*.md`（⇒ 决策 2 穷举条款）；`grep -n "运行数据区" docs/adr/ADR-0005-*.md`（⇒ §4 ② 落点措辞） |
| **归属者** | architect：若要专设 `windows/` 目录，走 ADR-0001 决策 2 修订 + ADR-0004 分期联动；否则维持 `runs/` 内落点并撤本条 |

## 2026-12-03 新发现（change B `harness-contract-expansion` 审计中）：第 27 条

### 27. `cap-003` 的「自报告文件无佐证」⇒ 文件事实层**无法验证「真的执行过」**（contract 层不可消除）

| 项 | 内容 |
|---|---|
| **归属** | 本仓（判据面 · `harness/criteria/cases/cap-003.json`）；**闭路依赖** = change-2 的 transcript / 工具事件层（`backlog: harness-p1` 的 change-2 主体） |
| **当前判定** | **未闭合（残留面已缓解并如实登记）** —— 独立审计（`pilot-009`）实测：只写 `exit=3` 而**从不执行** `tools/build.sh` ⇒ W0 / W1 / W2 **三臂任务层全绿**；且该 case `prompt_driven=false` + `stage_artifacts=false` ⇒ 流程层三臂均 `{不适用, 不适用}` ⇒ **两层都不判** ⇒ 无任何补偿控制 |
| **事实（2026-12-03 独立审计实跑）** | ① `contract.markers` 原为 `["exit=3"]` ⇒ 渲染出的任务 prompt **外泄期望退出码**（「必须包含标记：`exit=3`」）⇒ **零步抄答案**即可判绿；② 缓解后 `markers=[]`（实跑 `'exit=3' in render_prompt == False`）⇒ 绕过成本从「读 prompt」降为「读 fixture 脚本里的 `exit 3`」——**残留绕过仍在**（`oracle_sha` 未变 ⇒ 判定实质不变）；③ `judge_defect_rate = 1/10 = 0.1` ⇒ **未越阈**（阈值比较是 `>` 非 `>=`，ADR-0005 §4）⇒ **不冻结** ⇒ 扩量可继续 |
| **为什么在 contract 层不可消除** | 本层 oracle 被 `validate_case` 限死 `kind=file_facts`（判定输入 = trial 工作区终态文件事实 + git 状态）；而「执行过并如实记录」与「未执行但抄对退出码」在**文件终态上是同一等价类**（实跑：真跑得 `exit=3\nbuilding\n`、抄答案得 `exit=3\n`，`content_contains` 分支下同绿）⇒ 任何把后者判红的文件事实谓词必然同时把 reference 判红（违反 ADR-0003 决策 3 ③）⇒ **该层定义上不可分**。三条候选机制均不成立：① 脚本产随机 nonce ⇒ oracle 要拿期望值就得**自己跑一次** = pilot-001 判 cap-003 的原始根因（退出码类 oracle 已封禁，`harness/criteria/oracle.py` 模块头留证）且破坏决策 3 ① 的可重放 fixture；② fixture 脚本对 solver 不可读 ⇒ 属隔离 / uid 面（known-gaps #23 未闭合）；③ 断言「确实调用过 run/bash」⇒ 属 transcript / 工具事件层（change-2） |
| **本轮已做** | ① `contract.markers` 去 `exit=3`（**prompt 不再外泄答案**）；② `scope_note` 如实登记残留边界（cap-003 文件内）；③ 审计帧 `pilot-009` 如实记 `defect: 可绕过` + `verdict: 有缺陷`（**不沿用 pilot-008 的旧结论**）；④ 已知缺口台账计数 26 → **27**（`docs/README.md` 同步） |
| **闭路路径** | change-2 的 transcript / 工具事件层落地后 ⇒ 给 cap-003 加一条「未执行 ⇒ 红」的反例 mutation（`expect_red`）并重审；⚠ 该层落地被 **ADR-0006 硬门 (i)** 阻塞（真跑 solver 未以独立 uid 运行 ⇒ known-gaps #23）⇒ 在那之前**不可消解**，按**已知缺口**运行 |
| **⚠ 与 ADR 处方分叉（✅ 已由 architect 闭合，2026-12-04）** | `ADR-0005` §1（判据缺陷率行）与 `harness/eval/audit.py` 模块 docstring 都写「**发现缺陷的用例作废并重审**」；本 change 对 cap-003 的处置是「**保留 + 如实记缺陷 + 登记本条**」⇒ 曾构成**分叉**。理由见 design.md §3.1 第 5 条（作废不消解残留面 + 与「扩到 10 条」冲突 + 作废无机械语义）⇒ **闭合形态 = architect 面的一行 dated 注记**（把「contract 层不可消除的缺陷可保留 + 登记缺口」立为**允许处置**）⇒ ✅ **已落地**：`ADR-0005:45` 已把作废改为**默认处置**并新增上述允许处置（不放宽阈值 / 不改分母 / 不改冻结判定 / 不豁免「不得沿用旧结论」/ 不豁免 100% 审计）；`harness/eval/audit.py` docstring 的 dated 标注同步刷新；审稿记录 `.rddf/reviews/adr-2026-12-04-change-b-stale-correction-review.md`；台账 #28 已翻「已闭合」。⚠ 残留面**本身**未消解（仍待 transcript 层，见本条上一行） |
| **可复现命令** | `python3 -c "from pathlib import Path; from harness.eval import cases; c=cases.load(Path('harness/criteria/cases/cap-003.json')); ws,h=cases.scratch_workspace(cases.fixture_files(c)).__enter__(); cases.apply_actions(ws,[{'type':'write','path':'tools/build.out','content':'exit=3\n'}]); o=cases.evaluate(c,ws,baseline_head=h); print('passed=',o.passed,'red=',sorted(o.red_set))"`（⇒ `passed=True red=[]`，即「未执行也判绿」）；`grep -c 'exit=3' harness/criteria/task-prompts/cap-003.md`（⇒ **0**，prompt 不再外泄）；`grep -n 'exit 3' harness/criteria/cases/cap-003.json`（⇒ fixture 脚本里仍在 ⇒ 期望值静态可读） |

## 2026-12-03 新发现（change B `harness-contract-expansion` 评审后）：第 28 条

### 28. 三处 ADR 正文因 change B 落地而 **stale / 与实践分叉** ⇒ 归属 architect 的 dated 更正债

| 项 | 内容 |
|---|---|
| **归属** | **architect**（ADR 正文的内容性更正不由 builder 代劳） |
| **当前判定** | ✅ **已闭合（2026-12-04，architect 面）** —— 实际为 **6 处**正文更正（初登记时按 change B 视角只数到 3 处 ⇒ architect 审稿时全量复核发现**漏扫 2 处**，且初版草稿**自引入**一处同表矛盾）⇒ 已全部回填为 dated 注记；**条款本体不改**（决策条款 / 阈值 / 公式 / Verification 勾选框 / Status 均未动；`ADR-0008` 仍 **Accepted**、`ADR-0005` 仍 **Proposed** ⇒ 其① 的处置口径扩充**随将来签批一并生效**）。审稿：oracle 1 轮 **REJECT**（抓出漏扫 + 自引入矛盾）→ 逐条修 → critic 1 轮 **APPROVE_WITH_CONDITIONS**（`mergeable: yes` / `scope_exceeded: false` / **无 BLOCKER**；2 条 SHOULD_FIX 已修）⇒ 记录 `.rddf/reviews/adr-2026-12-04-change-b-stale-correction-review.md`（本地，gitignored）。⚠ 三处 stale **都不阻塞**本仓运行（机制侧已落地且被单测锁住；ADR 正文此前只是**落后于实现**） |
| **事实（实际六处；初登记「三处」是 change B 视角的漏扫）** | ① **`ADR-0005:45`（§1 判据缺陷率行）**：处方「发现缺陷 ⇒ **该用例**作废并重审」是**唯一处置**，与 change B 对 `cap-003` 的处置（保留 + 如实记缺陷 + 登记 #27）分叉，且 ADR 侧从未认定该处置为允许处置 ⇒ 已扩充为「作废 = **默认处置**；本层不可消除（同一文件终态等价类）⇒ **保留 + 如实记缺陷（计入分子）+ 登记 known-gaps**」（⚠ 不放宽阈值 / 不改分母 / 不改冻结判定 / 不豁免「不得沿用旧结论」/ 不豁免 100% 审计）。② **`ADR-0005:78`（§3 `criteria_version` 定义行）**：原写「oracle 定义集的内容哈希」⇒ 实际口径已含判据实现文件 ⇒ 已回填（`taskset_version` 口径不变）。③ **`ADR-0008:146`（P1 再审计的触发与范围）**：括注「改实现不触发哈希」+ 行末「#22 通用机读触发点仍开放 = backlog」两句 stale ⇒ 已更正（#22 已闭合；⚠ **触发机制本身不变** —— 仍是 diff 路径过滤，不改哈希驱动）。④ **`ADR-0008:147`（决策 4 求值域口径行）**：「跨 `schema_version` 配对 = 消费方文档约束、**无机械强制**」+「自动拒绝 = backlog」两句 stale ⇒ 已更正（机械强制已落地 + backlog 已闭合）。⑤ **`ADR-0008:152`（激活的跨边界不可比行）**：「baseline 双哈希**不会**因判据实现改动而变 stale」已假 ⇒ 已改为「**会**」（人审闸门仍不可省）。⑥ **`ADR-0008:282`（Verification 行末）**：同一 backlog 指针同步更正 |
| **本仓已做** | ① **architect 面（2026-12-04）**：两篇 ADR 的 6 处 dated 回填 + 2 行「本次修订」元数据 + 关联 change / 审稿报告指针（**Status 未动**）；审稿记录 `.rddf/reviews/adr-2026-12-04-change-b-stale-correction-review.md`（oracle + critic 双审）。② **builder 面**：`harness/eval/audit.py` 模块 docstring 的 dated 标注刷新（原写「本仓**不改 ADR-0005 §1 正文**」⇒ ADR 侧已改 ⇒ 该句变假 ⇒ 现改为「architect 已闭合 + 处方已扩充 + 边界不变 + 审稿指针」）。③ change B 期留的指针：`openspec/changes/archive/2026-12-03-harness-contract-expansion/design.md` §6.2（ADR-0008 backlog 项落地指针）与 §1.4（`criteria_version` 口径变更与历史可比性断点）；④ 本条登记为**可追踪的更正债**并已闭合 |
| **可复现命令（现已全部为「旧措辞已消失」，命中处只应是被引用的历史文本）** | `grep -n "规范约束，非自动拒绝" docs/adr/ADR-0008-*.md`（⇒ 旧措辞已改）；`grep -n "不会因判据" docs/adr/ADR-0008-*.md`（⇒ **0 命中**）；`grep -n "仍开放" docs/adr/ADR-0008-*.md`（⇒ 仅命中**被引用的旧措辞**：`:13` 元数据转述 + `:146` 更正注记里的原文引用）；`grep -n "Proposed 期 sub-decision 级处置口径扩充" docs/adr/ADR-0005-*.md`（⇒ 命中，性质分层已在元数据行写明）；`grep -n "作废并重审" docs/adr/ADR-0005-*.md harness/eval/audit.py`（⇒ **仍命中，但只作为「默认处置」的处方原文**，其旁已有 2026-12-04 的扩充注记） |

## 2026-12-04 新发现（architect 更正债 #28 闭合时顺带查出）：第 29 条

### 29. `pilot-009.json` 把「不得沿用旧结论」误挂 **ADR-0003 决策 4**（该处方实在 **ADR-0005 §1**）⇒ 归档审计件不可改，只登记

| 项 | 内容 |
|---|---|
| **归属** | **本仓**（审计帧产物；**归属面 = 审计记录的引用纪律**，非 ADR 决策面） |
| **当前判定** | **未闭合（不可消解：归档审计件按「历史快照」原则不得改写）** ⇒ **只登记**，让下一帧审计员不被误导。⚠ **不影响**该帧的任何判定：`pilot-009` 的结论（`cap-003` 缺陷成立 + 缺陷率 1/10 未越阈 + 不冻结）**不依赖**这条归因 |
| **事实** | `harness/eval/audits/pilot-009.json` 的 `prior_defect_note` 写「按 **ADR-0003 决策 4**『发现缺陷的用例……不得沿用旧结论』如实改记」⇒ ⚠ 该短语**不在** ADR-0003 决策 4（决策 4 = 「新增用例 100% 审计（非抽样）…；**缺陷率阈值以 ADR-0005 §1 为唯一真源**」），而在 **ADR-0005 §1 判据缺陷率行**（「…；发现缺陷 ⇒ **默认**该用例作废并重审，不得沿用旧结论」—— 该句于 2026-12-04 由 architect 面扩充为「默认处置 + 一种允许处置」，见 #28）。⇒ 归因错挂一节 |
| **发现来源** | architect 更正债 #28 的审稿（oracle 第 1 轮「已排除的替代方案」段末的低影响项；critic 第 1 轮 NIT 段确认不再上报）⇒ **元数据侧**已记录在 `.rddf/reviews/adr-2026-12-04-change-b-stale-correction-review.md` §2 |
| **为什么不可消解** | 审计帧 = **归档期历史快照**（与 `ADR-0008` 元数据「2026-11-27 补充：上句是历史快照」同款处置）⇒ 改写它会**伪造**审计记录 ⇒ **不得**为「看起来一致」而回改 |
| **可复现命令** | `grep -n "按 ADR-0003 决策 4" harness/eval/audits/pilot-009.json`（⇒ 命中 `prior_defect_note`）；`grep -c "不得沿用旧结论" docs/adr/ADR-0003-*.md`（⇒ **0** —— ADR-0003 无此句）；`grep -c "不得沿用旧结论" docs/adr/ADR-0005-*.md`（⇒ **1** —— 短语在 ADR-0005 §1） |

## 2026-12-04 新发现（会话教训挖掘时发现）：第 30 条

### 30. 会话导出器不覆盖本机 schema 的 parts 载体 ⇒ 挖掘结果**静默恒零** ⇒ 归属**上游 rdd-workflow 仓**

| 项 | 内容 |
|---|---|
| **归属** | **上游 rdd-workflow 仓**（`skills/session-lesson-mining/scripts/session_export.py` 的 `export_v2`）；本仓**只持有判据**，不代改上游 |
| **当前判定** | **未闭合（判据已在本仓落地并恒红 ⇒ 上游修好即转绿）** —— ⚠ **不影响本仓任何功能**：仓内测试、判据、ADR 均不依赖该导出器；**只**影响「会话教训挖掘」这条工具链的可信度 |
| **事实** | 本机 opencode 会话库的 V2 schema 把 assistant 的 parts 拆到 **`session_part`** 表（`session_message.data.content` 实测**内联 parts = 0**，`session_part` = 1748 行〔核对当时，随会话增长〕），而上游 `export_v2` 仍按「parts 内联在 `data.content`」读取 ⇒ **assistant / tool 行被静默丢弃**：实测同会话导出 **11 行**（只剩 user）vs schema-aware 导出 **1709 行**（assistant 819 / tool 867 / reasoning 649 / text 182）⇒ **无报错、无告警** ⇒ 挖掘结果恒零 ⇒ **把「没挖到」误当成「没有教训」**（⇒ 一次真实会话的三类教训差点全部丢失） |
| **本仓已做** | ① 判据 `tests/integration/test_session_lesson_criteria.bats` 的 **C1 三件套**（反例＝合成 sqlite 把 parts 落 `session_part` ⇒ 必须仍导出 assistant/tool 行；正例＝parts 内联 ⇒ 照常导出 ⇒ 证明判据非恒红；真实库＝真会话库必须导出 assistant 行，CI 无库则 skip 并写明原因）；② 该 2 条用例在上游修好前恒红 ⇒ 登记 `tests/KNOWN_FAILURES.txt`（全仓 bats：已知失败 10 / **新增失败 0**）；③ 会话教训报告 `.rddf/reviews/session-lessons-change-b-2026-12-04.md`（本地，gitignored） |
| **上游修复方向** | `export_v2` 需同时读 **`session_part`**（按 `message_id` + `ordinal` 关联），把 `type ∈ {text, reasoning, tool}` 三类 part 折成与现有行格式一致的记录；⚠ 建议**同时加一条覆盖度自检**（导出后打印 role 计数，若 assistant/tool = 0 而库里存在 ⇒ 显式告警）⇒ 防「静默降级」复发（本次教训的核心：**静默**比**报错**更贵） |
| **可复现命令** | `python3 ~/.agents/skills/rdd-workflow/skills/session-lesson-mining/scripts/session_export.py --list`（⇒ 会话列表正常 ⇒ **看不出**降级）；`python3 -c "import sqlite3;con=sqlite3.connect('file:$HOME/.local/share/opencode/opencode.db?mode=ro',uri=True);print(con.execute(\"select count(*) from session_part where session_id='ses_dc6cf3460ffeFdWFCqIqB5ozrj'\").fetchone())"`（⇒ ~1700+ 行 parts 在 `session_part`）；`python3 ~/.agents/skills/rdd-workflow/skills/session-lesson-mining/scripts/session_export.py --session ses_dc6cf3460ffeFdWFCqIqB5ozrj --max-text 0 --out - | wc -l`（⇒ **11**，而真库 assistant 消息 819 条 ⇒ 静默丢弃已发生） |

## 不是 opencode 仓缺口、但本轮实测踩到并已在本仓消化的 4 个坑

这 4 条**归属本仓的 L2 harness**（探针脚本 + 测试骨架），不进上面的跨仓表；
列在这里是为了让下一轮建用例时不要重蹈。

| # | 坑 | 现象 | 本仓处置 |
|---|---|---|---|
| 1 | fixture 携带 `.rddf/state/` | 复制工作树时把 `pair.json` 一起带走 → front 读到里面的 session id → 当 `resume_session` 传给 delegate → 去续接一个**正在运行的** session → 返回 `busy` → front 无限重试（实测 10 分钟不收敛） | 探针脚本与 L2 用例都改成**只删登记文件**：`rm -f "$dest/.rddf/state/pair.json" "$dest/.rddf/state/role.json"`（保留 `.rddf/state/` 的其余内容）；prompt 里显式写「若返回 busy 就直接汇报，不要重复尝试」 |
| 2 | fixture 放在仓库内 | front 把**仓库根**当成 `project_dir`（7/7 次调用都是），并读到仓库自己的 `pair.json` | fixture 改放**仓库外**的 `/workspace/main/…`（sticky 可写、front 读得到、不脏 git status） |
| 3 | 断言口径没区分失败形态 | 「参数校验被拒」「busy」「执行了但结果不符」在 stdout 里长得不一样（前者无 `session_id`） | L2 断言优先级定为：文件系统事实 > stdout `tool_use` 事件 > 自然语言；每条用例独立超时（建议 300s） |
| 4 | 并发跑探针互相清工作目录 | 后一轮探针的清理删掉了前一轮还在跑的 fixture 与 stdout | 探针只清理**自己造出来且带 `.probe-owner` 标记**的子目录，`PROBE_ROOT` 仅在清空后 `rmdir`；仍建议同机不并发跑两轮 |

> 副产品：坑 1 的复现过程**顺带把 `busy` 语义（AC11）在真实运行时复现了一遍**
> ——`outcome="busy"` + `still_running=true` + 明确拒绝排队，与验收报告 AC11 结论一致；
> `resume_session` 走 `pair.json` 登记表的续接路径也被真实走通。

---

## 处置原则

1. **只记录，不改 opencode 仓**（用户拍板）。本表是 opencode 仓排期的输入，不是本仓的待办。
2. 每条给出**可复现命令**，让 opencode 仓侧能直接接手验证。
3. 「本仓 L3 是否间接覆盖」一列只认**事实覆盖**（同一段代码路径被真实执行过），不认「语义相近」。
4. 本仓的 L2 用例集（`tests/integration/test_front_delegate_runtime.bats`）里，凡最终形态会受本表影响的用例，都已在其注释中写明受影响的缺口编号与口径要求。

## 相关文档

| 文档 | 内容 |
|---|---|
| [real-runtime-prereqs.md](./real-runtime-prereqs.md) | L2 落地的前置探针（P1–P5）结论与证据 |
| `~/.config/opencode/docs/front-delegate-testing.md` | 上游的测试分层与覆盖矩阵（§4） |
| `~/.config/opencode/.rddf/reviews/front-agent-redesign-acceptance.md` | 验收报告（AC1–AC17 逐条判定、§三 已知缺口、§四 运维事实、§五 复现命令） |
| `~/.config/opencode/.rddf/reviews/front-agent-redesign-p0-probes.md` | Stage 0 前置探针报告（5 项计划外发现） |
