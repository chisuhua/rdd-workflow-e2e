# harness-dual-path-run
**优先级**: P1


## Why

第 6 段前半已满足 memo 三条开工硬门；判据契约链（第 3 段）、报告生成器（第 5 段）也就绪。
**缺的是「让三臂真的跑起来」**，且三处执行侧从未接过真实环境：

1. **臂条件化只有断言、没有执行**（`masking.py` 是检查遮蔽，不是构造三臂）；
2. **solver 只接过 stub**；
3. **没有真实成本 / session / 记账数据**。

**边界**：交付**阶段 A（1 任务 × 3 臂 = 3 trial）**的完整链路 + **先做一次成本可读性预检**。
⚠ **阶段 A 的成功判据 = 「链路贯通」，不包含「产生配对结论」**（见「期待管理」）。

## What Changes

**In Scope**:

- **W0** — 每 trial 新建 tmp — ✅ **全部保留**（复制白名单） — ❌ **移除** — **`w0`**（prompt 指向 `harness/eval/prompts/w0-base.md` 的副本） — `~/.local/bin` 移出 PATH；`RDD_WORKFLOW_REPO`/`PYTHONPATH` 置空
- **W1** — 同上 — ✅ 全部保留 — ❌ 移除 — `build` — 同上
- **W2** — 同上 — ✅ 全部保留 — ✅ 保留（软链） — `build` — **真实 PATH/env**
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

**Out of Scope**:

- (no items specified)

## Capabilities

- MUST：**W0 保留宿主强制层**（ADR-0008:55）；叠加层按**软链目标**判定，不按名字前缀。
- MUST：三臂**同一模型** + **一致地关掉 model-fallback**；`model_switches` 非空 ⇒ 该 trial 排除。
- MUST：`session_id` **回读**（不信任 `--session`）；成本读不到 ⇒ **fail-closed**（不写 0）。
- MUST：`arm_order` 写死 `["W0","W1","W2"]`；工作区是 `cases.scratch_workspace` 的产物（含基线提交）。
- MUST：Δ **只标方向性**，n=1 时**任何 Δ 引用无效**（写进 `evidence.no_decision_use`）。

## Impact

- MUST NOT：不改判据（`only_paths` 的求值口径）· 不升 `manifest_version` · 不重试 · 不污染真实 HOME/状态根 · 不做阶段 B。

## Acceptance

> ⚠ **2026-12-01 验收更正（AC-10 / AC-11）**：这两条的原文本与**已交付实现相反** ——
> 实现**刻意**把 `OPENCODE_DB` 指向**真实 DB**（`harness/eval/arm_runtime.py:177-187`：
> 2026-11-29 实测「成本只能从含 provider credential 行的真实 DB 读」），实跑证据可证
> （3 个 trial 的 session 行落在真实 DB，run 目录无 trial DB）。该偏离当时已登记在
> `design.md` §8 第 2 条与 `known-gaps` #20，但 AC 文本未同步 ⇒ 本次按**已交付行为**更正。
> ⚠ **trial 级 DB 隔离不在本 change 范围**：由后续 change `harness-db-isolation-credentials`
> （ADR-0009：`db/<run_id>/trial-<n>.db` + 真实 DB 只读 + credential 注入）实现。

**Task 1 预检（花钱 ~$0.01，最先做）**

- [x] **成本可读**：1 次最小真跑 ⇒ trial DB 的 `session_v2.cost` **非 null** 且 `cost_coverage == 1`；否则**停在 Task 1** 并输出三备选。
- [x] **`sessionID` 可回读**：NDJSON 首个事件含 `sessionID`，且与 trial DB 的 session 行 id 相等。
- [x] **`--auto` 生效**：trial 在 timeout 内自行退出（不靠外部 kill）。

**A 组：臂条件化（不花钱）**

- [x] **W0 保留治理面**：W0 的 `.config/opencode/plugins/{commit-gate,role-gate,subagent-contract}.ts` **存在**，且 `.agents/skills` 中**无叠加层**条目（ADR-0008:55 的约束 1）。
- [x] **叠加层按软链目标判定**：三臂的非叠加层 skill 集合**逐项 diff 为空**；叠加层条目按臂条件化（W0/W1 无、W2 有）。
- [x] **W0 的 agent 与 prompt**：W0 用 `w0` agent（prompt = `harness/eval/prompts/w0-base.md` 的副本）；W1/W2 用 `build`；映射表进 manifest。
- [x] **PATH / env 条件化**：禁用臂的 solver 子进程 `command -v rddf` 失败、`RDD_WORKFLOW_REPO`/`PYTHONPATH` 为空（子进程自报）。
- [x] **配置复制白名单**：被复制文件集合逐项 diff == 白名单（无 `.env` / `.git` / `node_modules` / `skills/`）。
- [x] **凭据路径正确**：`MINIMAX_API_KEY` 在 solver 进程内可见（来自 `.env` 显式注入，**不是** `auth.json` 软链）。
- [x] **session 库指向显式化**（⚠ 2026-12-01 按已交付行为更正，原文为「session 库独立：trial 的 `OPENCODE_DB` 在 trial 内绝对路径，不是真实 `opencode-local.db`」）：`OPENCODE_DB` 由 `arm_runtime` **显式**写入 solver env（不继承父进程、不软链 `auth.json`），**值 = 真实 DB 的绝对路径** —— 因为 2026-11-29 实测「成本只能从含 provider credential 行的真实 DB 读」；**trial 级 DB 隔离不在本 change 范围**（由 `harness-db-isolation-credentials` / ADR-0009 实现）。
- [x] **不污染（追加式）**（⚠ 2026-12-01 按已交付行为更正，原文要求 `~/.local/share/opencode/` 的 mtime 也不变）：trial 前后 `~/.agents/skills` / `~/.config/opencode` / `~/.local/share/rddf-harness/` 的**目录集合 + mtime 不变**；`~/.local/share/opencode/` **允许追加** session 行（读成本的唯一途径，见上一 AC），但**不得修改既有行**；两仓 `git status` 前后快照 diff 为空。

**B 组：solver（dry-run 层）**

- [x] **`--solver <path>` 路径语义不变**（`.py` 约束保留）；真跑路径 = `opencode_solver.py`。
- [x] **solver 自报 `euid` ≠ runner `euid`**（独立 uid；无 sudo ⇒ skip 并记 skipped 不计 pass）。
- [x] **cwd / HOME 注入**：子进程自报 `cwd` == trial 工作区、`HOME` == 臂 HOME。
- [x] **无凭据时 fail-closed**：`MINIMAX_API_KEY` 缺失 ⇒ 非零退出 + 指名缺什么（不静默产空结果）。
- [x] **模型未切换**：每 trial 的实际 model == 批准值，`model_switches` 为空（非空 ⇒ 排除该 trial 并计数）。

**C 组：投影 + 记账**

- [x] **投影是纯函数**：同一工作区两次投影结果相同；`sub_scores` == oracle 的 0/1 向量；`artifacts_domain` 非空。
- [x] **`host_enforced` 各臂一致**（不一致 ⇒ 报告 `ReportError` ⇒ 故此条是「报告能产出」的前提）。
- [x] **熔断三件套**：前置闸门（累计超限 ⇒ 不启动下一 trial）/ 墙钟（超时 ⇒ `solver_timeout` + `partial`）/ 后置判定（超限 ⇒ `budget_exceeded` + `partial`）。
- [x] **假 solver 只测逻辑层**（不替代真实成本读取 —— 后者由 Task 1 预检负责）。
- [x] **臂索引落真实状态根**且 `chmod 700`；solver（独立 uid）读它得 `PermissionError`。
- [x] **manifest 字段齐全**：14 字段 + `budget_usd`（= 批准值）+ `cost_usd_actual`（= 实测）；三个 SHA 按 E 组口径。

**D 组：阶段 A 真跑（花钱 ≤ $0.30）**

- [x] **3 trial 跑完**（或按预算标 `partial`）；实际消耗 ≤ **$0.30**，每 trial ≤ **$0.10**。
- [x] **报告可产出**：`dual-path-report.json` + `.md` 生成**不抛 `ReportError`**；`flip_counts.main` 四键齐备；
      `arm_order == ["W0","W1","W2"]` 逐字。
- [x] **Δ 的期待管理**：`kind=delta` 若存在 ⇒ `verdict == 列入观察` 且 `evidence.tasks_n == 1` 且 `no_decision_use == true`。
- [x] **`limitations` 四条**（盲化 + 凭据可达 / 权限拒绝 / n=1 无分辨率 / 对称剔除敏感性）全部落进既有五键。
- [x] **臂索引 join 100%**：`arms_index.session_id` 与 trial DB 的 session 行 id **逐条相等**（trace 交付项**删除**，join 源 = DB）。

**E 组：边界**

- [x] **失败四分类**：`solver_error` / `solver_timeout` / `budget_exceeded` / `isolation_violation`（**`solver_timeout` 是新增的**，实测 >600s 不自愈）。
- [x] **不重试**：`retry_count == 0` 写进 manifest。
- [x] **行为断言降级显式**：真跑的遮蔽断言集 = {skill 列表快照 / 软链存在性 / PATH / env}；
      `rdd_call_success_count` / `unknown_skill_probe_result` 两项标「**未覆盖**」并进 limitations。
- [x] 跨仓 `git status` 前后快照 diff 为空。

