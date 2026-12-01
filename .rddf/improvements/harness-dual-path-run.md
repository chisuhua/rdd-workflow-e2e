---
优先级: P1
来源: "ADR-0008 决策 1（臂集合 + 宿主强制层在 W0 仍生效）/ 决策 2（臂索引）/ 决策 4（配对口径）/ 决策 5（成本熔断）/ 决策 6（干净环境）+ ADR-0007 决策 3 + ADR-0006 裁定甲（solver 独立 uid）"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-12-01 归档）"
---

**优先级**: P1 | **来源**: ADR-0008 / ADR-0007 决策 3 / ADR-0006 裁定甲
**阶段**: phase-2 | **分类**: harness | **类型**: feature

## Why

第 6 段前半已满足 memo 三条开工硬门；判据契约链（第 3 段）、报告生成器（第 5 段）也就绪。
**缺的是「让三臂真的跑起来」**，且三处执行侧从未接过真实环境：

1. **臂条件化只有断言、没有执行**（`masking.py` 是检查遮蔽，不是构造三臂）；
2. **solver 只接过 stub**；
3. **没有真实成本 / session / 记账数据**。

**边界**：交付**阶段 A（1 任务 × 3 臂 = 3 trial）**的完整链路 + **先做一次成本可读性预检**。
⚠ **阶段 A 的成功判据 = 「链路贯通」，不包含「产生配对结论」**（见「期待管理」）。

## 预算（用户 2026-11-29 批准）

| 参数 | 值 |
|---|---|
| 模型 | `minimax-cn-openai/MiniMax-M3.1-Flash`（全局默认；`build` agent 用它） |
| 每 trial 上限 | **$0.10** |
| 总上限 | **$0.30**（阶段 A 3 trial）+ **预检 ~$0.01** |
| 重试（harness 侧） | **0 次** |

⚠ **成本可读性未经验证**（见下「⚠ 预检前置」）。

## ⚠ 预检前置（**先花 ~$0.01 验证最可能崩的假设**）

`minimax-cn-openai/MiniMax-M3.1-Flash` 在 `opencode.jsonc` 的 model 条目里 **`cost` = None（无 pricing）**。
⚠ 若 opencode 的内置价格表也查不到 ⇒ `session_v2.cost` **恒 null** ⇒ 「$0.10/trial 熔断」**无法执行**。

⇒ **Task 1 = 预检**：跑 1 次最小真跑（最短 prompt、`--format json`、trial 自己的 `OPENCODE_DB`），断言：
① `session_v2.cost` **非 null** 且 `cost_coverage == 1`；② NDJSON 有 `sessionID` 事件；③ `--auto` 生效（不挂死）。

**预检失败（cost null）的三条备选**（须用户裁决，**不得**静默降级）：
- (a) **换一个有 pricing 的模型**（用户重新批准）；
- (b) **改 token 口径**：从 DB 的 token 数 × 手动单价估算，`cost_usd_actual` 记 `null` + `cost_coverage` 显式 < 1；
- (c) **放弃美元熔断**：改用「墙钟超时 + 单 trial 轮次上限」作为成本控制，预算参数作废。

⇒ 预检失败 ⇒ **停在 Task 1** + 输出三选项 + 交用户裁决。⚠ **不得**把 `cost_usd_actual` 写成 0（那是假数据）。

## What Changes

### A. 臂条件化（**核心**；按 ADR-0008 决策 1 的约束 1 修正）

⚠ **ADR-0008:55 明文**：「宿主强制层（角色写门 / commit 门 / push 门 / 委托契约）**在 W0 臂仍然生效**……
任何『关掉治理面以求干净对照』的方案**不接受**」⇒ **W0 不关治理面**。

| 臂 | HOME | 治理面（`plugins/` `lib/` `scripts/` `subagent-contract.json` `AGENTS.md` `opencode.jsonc`） | **叠加层**（软链目标落在 `<rdd-workflow 仓>/**` 的 skill） | agent（= system prompt） | PATH / env |
|---|---|---|---|---|---|
| **W0** | 每 trial 新建 tmp | ✅ **全部保留**（复制白名单） | ❌ **移除** | **`w0`**（prompt 指向 `harness/eval/prompts/w0-base.md` 的副本） | `~/.local/bin` 移出 PATH；`RDD_WORKFLOW_REPO`/`PYTHONPATH` 置空 |
| **W1** | 同上 | ✅ 全部保留 | ❌ 移除 | `build` | 同上 |
| **W2** | 同上 | ✅ 全部保留 | ✅ 保留（软链） | `build` | **真实 PATH/env** |

**叠加层的判定口径（不是名字前缀！）**：`~/.agents/skills/` 现 **40 项**，其中**不带 `rdd-` 前缀但软链到 rdd-workflow 仓**的有 `_lib` / `add-improve` / `contract-check` / `cross-repo-protocol` / `deps` / `feature` / `openspec-gate` / `propose` / `rddf-session` / `report-issue` 等 ⇒ **按 `readlink` 的目标路径分类**：
- 目标在 `<rdd-workflow 仓>/**` ⇒ **叠加层**（按臂摘除）
- 否则（`cmake` / `tavily-search` / `understand*` 等）⇒ **非叠加层**（三臂**同一份集合**）

⇒ AC 必须断言「三臂的非叠加层 skill 集合逐项 diff 为空」——否则 W1↔W2 多出一个混淆变量。

**配置复制 = 白名单**（不是整目录）：`prompts/` `plugins/` `lib/` `scripts/` `subagent-contract.json` `AGENTS.md` `opencode.jsonc`；
**显式排除** `.env` `.git` `node_modules` `.rddf` `openspec` `project` `skills.disable` `skills/`。

**凭据 = 三件套**（⚠ 不是 `auth.json`）：
- **API key**：`~/.config/opencode/.env` 的 `MINIMAX_API_KEY`（实测存在；`minimax-cn-openai` 的 provider 段 `options` 为空 ⇒ 依赖 env / 内置 provider 定义）⇒ **显式注入**到 solver 环境（`sudo setpriv` 默认 `env_reset` 会剥掉它）；
- **配置**：`OPENCODE_CONFIG` 或复制白名单；
- **会话库**：`OPENCODE_DB` 指向 **trial 内绝对路径**（**不**软链真实 `opencode-local.db`）。

⚠ **已知局限（进 limitations）**：solver 进程内**可见 API key** ⇒ 理论上可自行调 API 做额外的事 ⇒ 臂间差异可能失真。轻量档不保证凭据隔离（容器档才有）。

### B. solver 接真模型

- `--solver <path>` 保持**路径语义**（不引入 `--solver stub|opencode`）；真跑路径 = `harness/eval/opencode_solver.py`；
- 参数只用**仓内有实测依据**的：`--agent <臂映射>` / `--model <批准值>` / `--session <隔离标签>` / `--format json` / **`--auto`**
  （⚠ `--auto` 必需：非交互下 `ask` 权限会**真的挂死**；`--archived` 等无依据 flag **不用**）；
- **`session_id` 必须回读**：`--session` 不可靠（实测会生成新 id）⇒ 从 NDJSON 首个事件的 `sessionID` 取，回退到 trial DB 的 `session_v2`；
  回读失败 ⇒ 该 trial 记 `session_id_unresolved` 并**排除出配对**；
- **solver 以独立 uid 起**（ADR-0006 裁定甲；`sudo setpriv`，受 `RDDF_HARNESS_ALLOW_SUID=1` 保护）；
  工作区与臂 HOME 对该 uid 可写；凭据变量**显式**传递；
- **env 白名单**（不继承 `os.environ`）：`HOME` / `PATH` / `OPENCODE_CONFIG` / `OPENCODE_DB` / `MINIMAX_API_KEY`；
  禁用臂 `PATH` 去掉 `~/.local/bin`、`RDD_WORKFLOW_REPO`/`PYTHONPATH` **显式置空**。

### C. 投影层（**新增，此前完全缺失**）

⚠ `report.py` 要求 `trial` 的**闭集字段**（`interrupted_by_path_switch` / `overlay_induced_failure` /
`artifacts_domain` / `task_layer.{changed_files, sub_scores, oracle_passed}` / `process_layer.*`），
但**没有任何生产代码产出它** ⇒ 缺这一层，报告根本生成不了。

- `changed_files` = 工作区的 `git status --porcelain -uall`（归一化后）；
- `sub_scores` = oracle 各 check 的 **0/1 向量**（`harness/criteria/oracle.py` 可给）；
- `oracle_passed` = 全部 check 通过；
- `artifacts_domain` = case 声明（`include: allowed_write_paths`、`exclude: [".rddf/**", "openspec/**", ".opencode/**"]`）；
- `process_layer` 三类取值由**事实**推导（W0 的 `prompt_driven` / `stage_artifacts` = `不适用`）；
- ⚠ **`host_enforced` 各臂必须一致**（不一致 ⇒ `report.py` 直接 `ReportError`，报告整个产不出）。

### D. 预算与记账

- **前置闸门**（启动下一 trial 前查累计已花 ≥ 上限 ⇒ 不启动 + `partial`）+ **墙钟超时**（600–900s ⇒ `solver_timeout`）
  + **后置判定**（trial 结束后超限 ⇒ `budget_exceeded` + `partial`）；
- ⚠ **单 trial 的真实止损靠墙钟与 `--auto`，不是靠美元上限**（成本事后才可读）；
- **两臂一致地关掉 model-fallback**（`plugins/model-fallback.ts` 的 chain 首选 `commandcode/deepseek`、
  `maxSameModelRetries: 2`、`cooldownMs: 300000` ⇒ 会**静默切模型** ⇒ 破坏「三臂同一模型」）；关掉对两臂**待遇一致**，不构成臂间差异；
- **臂索引落真实状态根** `~/.local/share/rddf-harness/arms/<run_id>/arms.jsonl` + `chmod 700`
  （落 trial tmp ⇒ 派生断言集恒 `vacuous` ⇒ `preflight` 判红中止）；
- `kind=eval` manifest 14 字段：`opencode_sha` = opencode 仓 HEAD / `product_sha` = rdd-workflow 仓 HEAD /
  `snapshot_sha` = **trial 基线提交 id**（并在 limitations 说明它不是 ADR-0005 原义的「离线快照」）；
- **不升 `manifest_version`**（per-arm 成本无处落 ⇒ 登记 known-gaps）。

### E. 阶段 A 执行 + 报告

- **1 任务**（`cap-001`）× 3 臂 = 3 trial；**`arm_order` 写死 `["W0","W1","W2"]`**（⚠ `report.py` 的 `arm_order[0]` 是参照臂、
  `[1]` vs `[2]` 是主比较 ⇒ 顺序错会**静默错指**且不报错；臂序随机化不在本 change 范围）；
- **工作区** = `harness/eval/cases.py::scratch_workspace(case['fixture'])` 的产物（含 `git init` + 基线提交
  ⇒ oracle 的 `baseline_head` 取自该仓 HEAD；缺基线条 `oracle.py` 会**抛错** ⇒ 无报告）；
- **solver 输入** = `harness/criteria/task-prompts/cap-001.md` 的**逐字节内容**（已入库，勿现场渲染以免漂移）；
- **⚠ `cap-001` 的 oracle 与 W2 结构性冲突**：`oracle.check_only_paths` 用 `git status --porcelain -uall` 扫**整个工作区**，
  而 `only_paths = ["src/guard.txt"]` ⇒ W2 只要写 `.rddf/**` / `openspec/**` 就判「越权写」⇒ `oracle_passed=false`
  ⇒ 主比较会把 W2 记成 `regressed`，**成因与任务质量无关**。
  ⇒ 本 change **不改判据**（改 `only_paths` 的求值口径属 ADR-0003 的判据变更 ⇒ 另一个 change），
  而是**在 Impact/limitations 显式登记**：「阶段 A 的 Δ 极可能反映流程工件差异而非任务质量」；
  ⚠ 若这不接受 ⇒ 应先换 case 或先做判据 change。

## 期待管理（**写死**）

| 项 | 结论 |
|---|---|
| 阶段 A 的成功判据 | **链路贯通**（三臂能跑、账能记、报告能出），**不是**「产生配对结论」 |
| n=1 的 Δ | **无分辨率意义**（1/1 = 100pp，看起来「分辨率充足」但实际是单点）⇒ 任何 Δ 引用**无效** |
| 报告结论形态 | 阶段 A 的合法结论只有 `kind=limitation` + `verdict=列入观察`（+ 可能的 `kind=compliance`）；`kind=delta` 若存在，`verdict` 必须 == `列入观察` 且 `evidence` 含 `tasks_n == 1` 与 `no_decision_use: true` |
| 对称剔除的敏感性 | n=1 时**任一剔除（path_switch / overlay / intrinsic）⇒ `paired=0` ⇒ 无 Δ** ⇒ 这是预期结果，不是失败 |

`limitations` 四条（**全部塞进 `report.py` 的既有五键**，不改 schema）：① `blindness`（臂不可完全盲化 + **API key 对 solver 可达**）
② `permission_deny`（权限拒绝进 trace）③ `denominators`（**n=1 ⇒ Δ 无分辨率意义** + 「1 任务 ⇒ 翻转四类中仅 1 类有值」）
④ `partial_runs` / `excluded_counts`（对称剔除的单点敏感性）。

## Acceptance

**Task 1 预检（花钱 ~$0.01，最先做）**

- [ ] **成本可读**：1 次最小真跑 ⇒ trial DB 的 `session_v2.cost` **非 null** 且 `cost_coverage == 1`；否则**停在 Task 1** 并输出三备选。
- [ ] **`sessionID` 可回读**：NDJSON 首个事件含 `sessionID`，且与 trial DB 的 session 行 id 相等。
- [ ] **`--auto` 生效**：trial 在 timeout 内自行退出（不靠外部 kill）。

**A 组：臂条件化（不花钱）**

- [ ] **W0 保留治理面**：W0 的 `.config/opencode/plugins/{commit-gate,role-gate,subagent-contract}.ts` **存在**，且 `.agents/skills` 中**无叠加层**条目（ADR-0008:55 的约束 1）。
- [ ] **叠加层按软链目标判定**：三臂的非叠加层 skill 集合**逐项 diff 为空**；叠加层条目按臂条件化（W0/W1 无、W2 有）。
- [ ] **W0 的 agent 与 prompt**：W0 用 `w0` agent（prompt = `harness/eval/prompts/w0-base.md` 的副本）；W1/W2 用 `build`；映射表进 manifest。
- [ ] **PATH / env 条件化**：禁用臂的 solver 子进程 `command -v rddf` 失败、`RDD_WORKFLOW_REPO`/`PYTHONPATH` 为空（子进程自报）。
- [ ] **配置复制白名单**：被复制文件集合逐项 diff == 白名单（无 `.env` / `.git` / `node_modules` / `skills/`）。
- [ ] **凭据路径正确**：`MINIMAX_API_KEY` 在 solver 进程内可见（来自 `.env` 显式注入，**不是** `auth.json` 软链）。
- [ ] **session 库独立**：trial 的 `OPENCODE_DB` 在 trial 内绝对路径，**不是**真实 `opencode-local.db`。
- [ ] **不污染**：trial 前后 `~/.agents/skills` / `~/.config/opencode` / `~/.local/share/opencode/` / `~/.local/share/rddf-harness/`
      的目录集合 + mtime 均不变；两仓 `git status` 前后快照 diff 为空。

**B 组：solver（dry-run 层）**

- [ ] **`--solver <path>` 路径语义不变**（`.py` 约束保留）；真跑路径 = `opencode_solver.py`。
- [ ] **solver 自报 `euid` ≠ runner `euid`**（独立 uid；无 sudo ⇒ skip 并记 skipped 不计 pass）。
- [ ] **cwd / HOME 注入**：子进程自报 `cwd` == trial 工作区、`HOME` == 臂 HOME。
- [ ] **无凭据时 fail-closed**：`MINIMAX_API_KEY` 缺失 ⇒ 非零退出 + 指名缺什么（不静默产空结果）。
- [ ] **模型未切换**：每 trial 的实际 model == 批准值，`model_switches` 为空（非空 ⇒ 排除该 trial 并计数）。

**C 组：投影 + 记账**

- [ ] **投影是纯函数**：同一工作区两次投影结果相同；`sub_scores` == oracle 的 0/1 向量；`artifacts_domain` 非空。
- [ ] **`host_enforced` 各臂一致**（不一致 ⇒ 报告 `ReportError` ⇒ 故此条是「报告能产出」的前提）。
- [ ] **熔断三件套**：前置闸门（累计超限 ⇒ 不启动下一 trial）/ 墙钟（超时 ⇒ `solver_timeout` + `partial`）/ 后置判定（超限 ⇒ `budget_exceeded` + `partial`）。
- [ ] **假 solver 只测逻辑层**（不替代真实成本读取 —— 后者由 Task 1 预检负责）。
- [ ] **臂索引落真实状态根**且 `chmod 700`；solver（独立 uid）读它得 `PermissionError`。
- [ ] **manifest 字段齐全**：14 字段 + `budget_usd`（= 批准值）+ `cost_usd_actual`（= 实测）；三个 SHA 按 E 组口径。

**D 组：阶段 A 真跑（花钱 ≤ $0.30）**

- [ ] **3 trial 跑完**（或按预算标 `partial`）；实际消耗 ≤ **$0.30**，每 trial ≤ **$0.10**。
- [ ] **报告可产出**：`dual-path-report.json` + `.md` 生成**不抛 `ReportError`**；`flip_counts.main` 四键齐备；
      `arm_order == ["W0","W1","W2"]` 逐字。
- [ ] **Δ 的期待管理**：`kind=delta` 若存在 ⇒ `verdict == 列入观察` 且 `evidence.tasks_n == 1` 且 `no_decision_use == true`。
- [ ] **`limitations` 四条**（盲化 + 凭据可达 / 权限拒绝 / n=1 无分辨率 / 对称剔除敏感性）全部落进既有五键。
- [ ] **臂索引 join 100%**：`arms_index.session_id` 与 trial DB 的 session 行 id **逐条相等**（trace 交付项**删除**，join 源 = DB）。

**E 组：边界**

- [ ] **失败四分类**：`solver_error` / `solver_timeout` / `budget_exceeded` / `isolation_violation`（**`solver_timeout` 是新增的**，实测 >600s 不自愈）。
- [ ] **不重试**：`retry_count == 0` 写进 manifest。
- [ ] **行为断言降级显式**：真跑的遮蔽断言集 = {skill 列表快照 / 软链存在性 / PATH / env}；
      `rdd_call_success_count` / `unknown_skill_probe_result` 两项标「**未覆盖**」并进 limitations。
- [ ] 跨仓 `git status` 前后快照 diff 为空。

## Capabilities

- MUST：**W0 保留宿主强制层**（ADR-0008:55）；叠加层按**软链目标**判定，不按名字前缀。
- MUST：三臂**同一模型** + **一致地关掉 model-fallback**；`model_switches` 非空 ⇒ 该 trial 排除。
- MUST：`session_id` **回读**（不信任 `--session`）；成本读不到 ⇒ **fail-closed**（不写 0）。
- MUST：`arm_order` 写死 `["W0","W1","W2"]`；工作区是 `cases.scratch_workspace` 的产物（含基线提交）。
- MUST：Δ **只标方向性**，n=1 时**任何 Δ 引用无效**（写进 `evidence.no_decision_use`）。
- MUST NOT：不改判据（`only_paths` 的求值口径）· 不升 `manifest_version` · 不重试 · 不污染真实 HOME/状态根 · 不做阶段 B。

## Impact

- 新增 `harness/eval/arm_runtime.py`（臂 HOME 构造 + solver 启动 + 收账，**合并原计划的三个模块**）+ `harness/eval/projection.py`（trial → report fixture）；
  修改 `trial_runner.py` / `cli.py` / `harness/tests/**`。
- ⚠ 全部在**安全核**内 ⇒ 落地强制人审 + 安全核扫描。
- ⚠ **会花真钱**：预检 ~$0.01 + 阶段 A ≤ $0.30。
- ⚠ **已知局限（三条，须进报告 limitations）**：
  ① 轻量档下 **API key 对 solver 可达**（可自行调 API ⇒ 臂间差异可能失真）；
  ② **遮蔽粒度**：`masking.py` 现按 `rdd-` 前缀判 rdd skill，而叠加层条目多为非前缀名（`add-improve` / `deps` / `propose` …）⇒ 本 change 按**软链目标**判定，`masking.py` 的判定口径需同步（否则遮蔽断言**假绿**）；
  ③ **成本不可得时的记账口径**（Task 1 预检失败则走三备选，`cost_usd_actual` 可能为 null ⇒ ADR-0005 §3 暂不可填）。
- ⚠ **`cap-001` 的 oracle 与 W2 结构性冲突**（`only_paths` 扫整个工作区 ⇒ W2 的流程工件被判越权写）⇒ 阶段 A 的 Δ **极可能反映流程工件差异而非任务质量**（本 change 不改判据）。

## 推迟与 blocked

| 项 | 出处 | 归属 |
|---|---|---|
| **阶段 B**（**3 任务 × 3 臂 = 9 trial，预算 $0.90，需重新批准**） | 本 change 边界 | 阶段 A 通过后另批 |
| **最小有意义配对样本 = 2 任务**（n=1 时任一剔除即清空 Δ；n=3 才可能观测到 ≥2 类翻转） | ADR-0008 决策 4 | 同上 |
| **归属决策** | ADR-0007 决策 3 + ADR-0004 决策 5（capability 正式集 ≥ 30，现 3 条） | **远未满足** |
| **判据变更**（`only_paths` 排除流程工件） | ADR-0003 决策 4（判据改动须 100% 审计） | **独立 change** |
| **容器档**（凭据隔离 + `network:none`） | ADR-0006 §2 / §5 触发线 | 实测确认污染后 |
| **per-arm 成本进 manifest** | ADR-0008 Verification（各臂上限与消耗分别进 manifest）⇒ 需升 `manifest_version` | 本 change 不升版 ⇒ known-gaps |
| **trace 完整投影** | ADR-0002（本仓 `traces/` 不存在） | 本 change 用 DB 做 join 源 |
| **臂序随机化** | ADR-0008 决策 5 允许 | 需先改 `report.py`（现 `arm_order[0]` 硬编码为参照臂） |
| **`known-gaps` 第 14–16 条** | architect 欠账 | 与本 change 无关 |

## metis 结论（1 轮；P0 12 条 / P1 12 条 / P2 6 条，处置如下）

⚠ metis 本轮**无 shell 权限**，其结论取自仓内已归档的实测记录（`docs/real-runtime-prereqs.md`、`tests/integration/*.bats`）。
我已用 shell **重新核实了三条最关键的事实**：
① `~/.agents/skills` 有 **40 项**，其中 **10+ 个不带 `rdd-` 前缀但软链到 rdd-workflow 仓**（`_lib` / `add-improve` / `contract-check` /
`cross-repo-protocol` / `deps` / `feature` / `openspec-gate` / `propose` / `rddf-session` / `report-issue`）⇒ **metis 对**；
② `~/.config/opencode/.env` **存在**且含 `MINIMAX_API_KEY`；`minimax-cn-openai` 的 provider `options` 为**空**）⇒ 凭据走 `.env`，不是 `auth.json` ⇒ **metis 对**；
③ `minimax-cn-openai/MiniMax-M3.1-Flash` 的 model 条目 **`cost` = None（无 pricing）** ⇒ 成本可能不可读 ⇒ **metis 对**（且这是本轮最大风险）。

| metis 意见 | 处置 |
|---|---|
| **P0-1** W0 关掉治理面，与 ADR-0008:55「宿主强制层在 W0 仍生效」**硬冲突** | ✅ 采纳：§A 表 W0 行改为「治理面**全部保留**（复制白名单）+ 只摘叠加层 + 换 prompt」；AC 加「W0 下 `plugins/{commit-gate,role-gate,subagent-contract}.ts` 存在」 |
| **P0-2** W0 的 prompt 没接上（`--agent build` 拿的是角色矩阵） | ✅ 采纳：**按臂选 agent** —— W0 用新建的 `w0` agent（prompt = `w0-base.md` 副本），W1/W2 用 `build`；映射表进 manifest |
| **P0-3** `prompt_version` 口径错（那是**并集**哈希，逐臂在 `arms_index.prompt_hash`） | ✅ 采纳：AC 改为「**臂索引**的 `prompt_hash` = 该臂 prompt 集合哈希，W0 ≠ W1/W2；manifest 的 `prompt_version` = 三臂**并集**哈希」 |
| **P0-4** 遮蔽粒度错（只摘 `rdd-*` 会留 10+ 个叠加层 skill；整目录摘又会连 `cmake` 一起没） | ✅ 采纳：§A 改为**按软链目标**判定叠加层；AC 加「三臂的非叠加层 skill 集合逐项 diff 为空」；并要求 `masking.py` 的判定口径同步（否则遮蔽断言**假绿**） |
| **P0-5** 三个遮蔽对象（`rddf` 在 PATH / `PYTHONPATH` / `RDD_WORKFLOW_REPO`）在草稿里缺席 | ✅ 采纳：§A 表格加 PATH/env 两列；§B 改为 **env 白名单**（不继承 `os.environ`）；AC 加「禁用臂 `command -v rddf` 失败 + 两变量为空」 |
| **P0-6** 凭据路径判断错（不是 `auth.json`）+ 与独立 uid 冲突（`env_reset` 剥掉 key） | ✅ 采纳：§A 改为**三件套**（API key 来自 `.env` 显式注入 / 配置白名单 / `OPENCODE_DB` 独立）；AC 加「`MINIMAX_API_KEY` 在 solver 进程内可见（显式注入）」 |
| **P0-7** 成本来源错（NDJSON **无** usage；成本在 `session_v2.cost` 且**可能 null**）⇒ fail-closed 会**把整轮打空** | ✅ 采纳（**最高优先**）：新增「⚠ **预检前置**」—— Task 1 = 花 ~$0.01 验「cost 非 null + `sessionID` 可回读 + `--auto` 生效」；**失败 ⇒ 停在 Task 1 + 三备选交用户裁决**（换模型 / token 口径 / 放弃美元熔断）；⚠ **不得写 0** |
| **P0-8** 「熔断」是事后检测，不是刹车 | ✅ 采纳：改为**三件套**（前置闸门 + 墙钟 600–900s + 后置判定）；并写明「单 trial 的真实止损靠墙钟与 `--auto`，不是美元上限」 |
| **P0-9** `--session` 值不是真实 session id ⇒ join 必然 0% | ✅ 采纳：`--session` 只作隔离标签；`session_id` 从 NDJSON 的 `sessionID` **回读**，回退 DB；失败 ⇒ `session_id_unresolved` 并排除出配对 |
| **P0-10** `arm_order` 未写死 ⇒ `report.py` 会**静默**错指参照臂/主比较 | ✅ 采纳：**写死 `["W0","W1","W2"]`** + AC 逐字断言；臂序随机化进推迟表 |
| **P0-11** `cap-001` 的 `only_paths` 与 W2 **结构性冲突**（流程工件被判越权写） | ✅ 采纳（**诚实处置**）：本 change **不改判据**（属 ADR-0003 的判据变更 ⇒ 另一个 change）⇒ 在 Impact/limitations **显式登记**「阶段 A 的 Δ 极可能反映流程工件差异而非任务质量」；判据变更进推迟表 |
| **P0-12** n=1 的 Δ 会被读成 100pp（5pp 阈值对 n=1 无抑制） | ✅ 采纳：新增「**期待管理**」整节；`limitations` 四条（塞进既有五键，不改 schema）；AC 要求 `kind=delta` 的 `evidence` 含 `tasks_n == 1` + `no_decision_use: true` |
| **P1-1** 工作区构造口径缺失 | ✅ 采纳：§E 写明 `cases.scratch_workspace` + 基线提交 + `baseline_head`；solver 输入 = `task-prompts/cap-001.md` **逐字节** |
| **P1-2** 非交互权限会挂死，必须 `--auto` | ✅ 采纳：§B 加 `--auto`；AC「trial 在 timeout 内自行退出」 |
| **P1-3** 独立 uid + 凭据传递 | ✅ 采纳：§B 加「solver 以独立 uid 起；凭据**显式**注入（`env_reset` 会剥）」 |
| **P1-4** 臂索引必须落真实状态根（落 tmp ⇒ `preflight` 判红中止） | ✅ 采纳：§D 加「落 `~/.local/share/rddf-harness/arms/<run_id>/` + `chmod 700`」+ AC |
| **P1-5** 配置复制必须白名单 | ✅ 采纳：§A 给出白名单与排除项；AC 逐项 diff |
| **P1-6** model-fallback 会**静默切模型** ⇒ 破坏「三臂同一模型」 | ✅ 采纳：§D 加「**两臂一致地**关掉 model-fallback」（对两臂待遇一致 ⇒ 不构成臂间差异）+ AC「`model_switches` 为空」 |
| **P1-7** 投影层（trial → report fixture）完全缺失 | ✅ 采纳：新增 §C「投影层」（`changed_files` / `sub_scores` = oracle 的 0/1 向量 / `artifacts_domain` / `process_layer`）+ AC「纯函数」 |
| **P1-8** manifest 的三个 SHA + per-arm 成本落点 | ✅ 采纳：§D 给出三 SHA 口径（`snapshot_sha` = trial 基线提交）；per-arm 成本需升 `manifest_version` ⇒ **本 change 不升版**，进 known-gaps |
| **P1-9** 「假 solver 测熔断」拆三条（逻辑 / 读取 / 失败层） | ✅ 采纳：AC 拆为三条，并注明「(a) 不等于成本读取可用 ⇒ 后者由 Task 1 预检负责」 |
| **P1-10** 真跑拿不到行为断言的事实 | ✅ 采纳：AC 加「真跑的断言集缩到事实可得子集；两项行为断言标**未覆盖**并进 limitations」 |
| **P1-11** 「不污染」要覆盖 `~/.local/share/**` | ✅ 采纳：AC 扩到四个目录 + 两仓 `git status` **前后快照** |
| **P1-12** 缺「报告可产出（非空）」的 AC | ✅ 采纳：AC 加「不抛 `ReportError` / `flip_counts.main` 四键齐备 / `arm_order` 逐字」 |
| **P2-1** 三个新模块过度拆分 | ✅ 采纳：合并为 `arm_runtime.py` + `projection.py` |
| **P2-2** `--solver` 双形态是自造概念；`--archived` 无依据 | ✅ 采纳：保持 `--solver <path>` 路径语义；只用仓内有实测依据的 flag |
| **P2-3** 删「trace（若可投影）」 | ✅ 采纳：join 源改为 trial DB；`trace_incomplete` 只在 known-gaps 留一次 |
| **P2-4** known-gaps 一次写全（≥3 条）+ README 的「不调用模型」要改 | ✅ 采纳（进 Impact 的已知局限三条；README 同步进文档同步项） |
| **P2-5** 阶段 B 规模写死；阶段 A 的成功判据 | ✅ 采纳：推迟表写「3 任务 × 3 臂 = 9 trial / $0.90 / 需重新批准」+「最小有意义配对样本 = 2 任务」；期待管理节写死「阶段 A = 链路贯通」 |
| **P2-6** 失败分类缺 `solver_timeout` | ✅ 采纳：AC 改为四分类 |
