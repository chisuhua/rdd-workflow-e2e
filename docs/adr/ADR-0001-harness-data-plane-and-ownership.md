# ADR-0001: Harness 数据面归属与 single writer

| 字段 | 值 |
|---|---|
| Status | Proposed |
| Date | 2026-11-19 |
| Author | architect |
| 审稿报告 | `.rddf/reviews/harness-adr-review.md`（oracle + metis → critic；BLOCKER 已闭合）；**本次决策修订**：`.rddf/reviews/adr-0001-datasets-and-single-writer-review.md`（oracle 2 轮 + critic 1 轮，末轮 **APPROVE_WITH_CONDITIONS**（`mergeable: yes`））；**2026-11-30 范围移除**：`.rddf/reviews/adr-0001-external-ledger-removal-review.md`（oracle 1 轮 **APPROVE**，无 BLOCKER） |
| Parent | — |
| 关联 change | `backlog: harness-p0` |
| AC 映射 | 暂缺（change 未立项） |
| 后审补写 | 2026-11-27：single writer 表增「臂索引（runner 独占）」与「期望归属声明（判据资产）」两行；运行数据目录增 `arms/`。**未改变任何决策条款**（描述性补充，理由见 ADR-0007 / ADR-0008） |
| 后审补写 | 2026-11-27：背景中的「143 条外部用例」更正为 **149**（口径见 `README.md`：70 默认跑 + 71 真实运行时 + 8 已知失败）。**描述性更正，不影响决策** |
| 本次修订 | **2026-11-28**：① 决策 2 增补第六个目录 **`datasets/`**（**评测语料**，任务集与 gold 的来源），并把信封从「**运行数据**归本地状态目录」改为「**运行数据与评测语料（判据输入的缓存）**归本地状态目录」—— ⚠ 它与其余五项性质不同（判据输入而非 run 产物），「对 solver 不可读」是硬要求；② 决策 4 的 single writer 表把 **`proposals/`** 从「单个 harness 进程」一行**拆出**，写者更正为 **RSI 进程**（与 ADR-0004 决策 2「RSI 进程写集 = `proposals/`」对齐）⇒ 原表与 ADR-0004 存在**文档内冲突**，本次消除；③ `datasets/` 的 `runtime:` 清单条目由紧随其后的 **builder change** 同批承接（清单不在本 ADR 写集）。⚠ **本次只消除了 `proposals/` 写者冲突**；`datasets/` 的**「判据输入无专属 scope」语义缺口**仍开放，已登记为 ADR-0004 决策 4 的欠账（不新增第五 scope）。**其余决策条款、Status、两档强度均不变**。 |
| 本次修订（2026-11-30） | **移除已停用的外部 usage ledger 数据源**：背景列表、决策 6、Verification 中的引用全部删除（该外部系统不再属于 harness 数据面）。这是**范围移除**，不新增替代规则；其余决策条款与 Status 不变。 |
| 本次修订（2026-11-30 · ADR-0009 联动） | **新增顶层目录 `db/`**：`db/<run_id>/trial-<n>.db` 是含密运行工件（credential 注入后的 trial DB）；写入者 = 该 trial 的 opencode service 进程（常态）+ trial runner（注入窗口，service 已停、顺序独占）；solver 不可读、不可写。决策 2 的穷举列表与决策 4 的 single writer 表同步增补。**其余条款与 Status 不变**。 |

## 背景与问题

harness 需要同时处理三类东西：**代码**（抽取、任务集、runner）、**运行数据**（trace、报告、候选 patch）、**判定**（oracle 结果）。系统里已有三个仓：

- `~/.config/opencode`：治理面，含 agent 规则与权限；
- `rdd-workflow`：产品面，含 gate / handoff；
- `rdd-workflow-e2e`：评测面，已有 149 条外部用例。

若不先定归属，会出现两个后果：① 被测对象获得修改判据的能力；② 同一指标出现两套口径。

## 决策

1. **代码归 `rdd-workflow-e2e`**，新增 `harness/` 目录（schema、抽取脚本、任务集、runner、报告生成）。
2. **运行数据与评测语料（判据输入的缓存）归本地状态目录** `~/.local/share/rddf-harness/`（不进 git、不跨机同步）。⚠ **本列表穷举状态根的顶层目录** —— 新增目录须改本决策：
   - `snapshots/`：`opencode.db` 的离线快照 + SHA256
   - `traces/`：归一化 trace（NDJSON，P1 起）
   - `runs/`：一次评测的 manifest + 结果**归档**；⚠ **不放** trial 工作目录 / `home-{arm}` / trial DB（trial 工作目录 = 状态根之外的 scratch；DB 在 `db/<run_id>/`，ADR-0009）
   - `db/`：**trial DB 根**（`db/<run_id>/trial-<n>.db`；含 credential 注入后的 DB，ADR-0009）⇒ 权限 `0700`/`0600`，写入者 = 该 trial 的 opencode service 进程（由 trial runner 以 runner 身份起停），solver **不可读、不可写**
   - `arms/`：臂索引 `session_id ↔ run_id ↔ arm`（运行数据；ADR-0008）
   - `proposals/`：候选 patch（只读区，人审后合并；P2 起）
   - `datasets/`：**评测语料缓存**（benchmark 原始数据 —— 任务集与 gold 的来源；2026-11-28 增补）
     ⚠ 它与上面五项**性质不同**：不是 run 产物，而是**判据输入**（测试集 / gold 都在其中）⇒
     「对 solver 不可读」是**硬要求**（否则 solver 可直接读到答案）。
     **scope 归属 = `runtime:`**（不可读 + 不可写）：⚠ 这里取的是 ADR-0004 决策 4 中 `runtime:` 的
     「**隔离路径**」那一半，**不取**「运行数据」那一半 —— 四 scope 里**当前没有「判据输入」档**
     ⇒ 该语义缺口**登记为 ADR-0004 决策 4 的欠账**（不在此处新增第五个 scope：那会与「白名单恰四值」冲突）。
     ⚠ **覆盖前置条件**：清单条目只是第一步，**是否进派生断言集另由机制闸门决定** ——
     完整口径见 **ADR-0004 决策 4** 与 **ADR-0006 §1.4「机制前置」**（本 ADR 不复述，避免第二处真源）。
     ⇒ 在此之前的任一阶段，**不得**把本决策引作「`datasets/` 已隔离」的证据；对照 run 启动前须**人工确认**
     solver 工作空间不含 `~/.local/share/rddf-harness/**`。
3. **报告归 `rdd-workflow-e2e/.rddf/reviews/`**（与既有验收报告同落点）。
4. **single writer 划分（按工件 + 按进程实例）**：

| 工件 | 唯一写入者 |
|---|---|
| `harness/**` schema / 脚本 | e2e 仓（builder 经 change 实施） |
| `snapshots/` | 快照脚本（运行期间独占，文件名含 SHA） |
| `traces/` `runs/` | 单个 harness 进程（同文件不允许双写） |
| `db/<run_id>/`（trial DB，含 credential，含密） | 该 trial 的 opencode service 进程（常态）+ trial runner（credential 注入窗口，service 已停、顺序独占）；solver **不可读、不可写**（ADR-0009） |
| `proposals/` | **RSI 进程**（P2 起；其写集与白名单由 **ADR-0004 决策 2** 定义；单一性由「同一时刻只有一个 RSI 进程」保证 —— ⚠ 2026-11-28 更正：原表把 `proposals/` 与 `traces/` `runs/` 并列为「单个 harness 进程」，与 ADR-0004 决策 2「RSI 进程写集 = `proposals/`」冲突）。⚠ **P2 之前任何进程与人都不得写** `proposals/`（RSI 未启用 ⇒ 无写者；不是「harness 进程代写」）；若人需放样例，须在 proposal 元数据里**署名**为写入者 |
| `datasets/` | 数据集获取脚本（`harness/` 内，**尚未实现**）；**在它落地前的唯一写入者 = 人工执行 `hf download --local-dir`**。⚠ 下载形态是 `--local-dir` ⇒ **会就地覆盖变更文件**，故「不覆盖」必须在**路径**层表达：`datasets/<org>__<name>/`（**路径**含数据集 id，非文件名）；**刷新 = 新增** `datasets/<org>__<name>@<revision>/`，**禁止**就地覆盖同名文件 |
| `arms/` 臂索引（运行数据，ADR-0008） | harness runner（独占；被测进程不得持有臂标签） |
| `harness/path-config.yaml` 期望归属声明（判据资产，ADR-0007） | e2e 仓人工维护（进安全核；runner 只读） |
| 评测报告 | verifier 角色 |
| ADR / 架构文档 | architect |
| 被测仓的规则与实现 | 各自仓的角色流程 |

5. **P0 不修改任何被测仓**：本期只读取 session DB 并生成快照；`~/.config/opencode` 的 delegate 持久化钩子属 P1，需作为跨仓治理变更单独获批（旧拍板见 `docs/known-gaps-and-ownership.md`）。

## 选项对比

| 选项 | 结论 | 理由 |
|---|---|---|
| A. 代码与数据全放 e2e 仓 | 否 | 数据进 git：体积、隐私、每次评测产生 diff 噪声 |
| B. 代码 e2e 仓 + 数据本地状态目录 | **选中** | 代码可评审、数据可丢弃；与现有 `KNOWN_FAILURES` / 报告落点一致 |
| C. 全放 `rdd-workflow` 产品仓 | 否 | 被测对象同时持有判据，违反「判据外置」 |
| D. 放 `~/.config/opencode` 治理面 | 否 | 治理面写权限过大，且 harness 跨仓使用不应绑定用户配置 |

## 后果 / 代价

**正面**

- 判据与实现分离；被测仓无法修改 harness。
- 数据不进 git，评测不会污染工作区。
- 复用 e2e 仓已有的回归基线与报告机制。

**负面**

- 跨仓读取需要额外的只读权限约定。
- 本地数据需要清理策略（否则无限增长）。
- `harness/` 与既有 `tests/` 边界需要文档化，避免职责重叠。

**风险**

- 本地数据目录在 CI 中不可用 ⇒ CI 只能跑 contract 层，能力评测必须本地/夜间执行。
- 若将来需要共享 trace，必须走脱敏导出，而不是直接同步目录。

## Verification

- [ ] `harness/` 目录存在且不含运行数据**与评测语料**（无 `snapshots/`、`traces/`、`runs/`、`proposals/`、`datasets/`）。
- [ ] 快照脚本 dry-run 能列出将清理的文件数与保留期边界；实际删除前要求确认。
- [ ] 任一 trace / snapshot / `proposals/` / `datasets/` 文件的写者唯一（按文件名 SHA 与进程锁检查，无第二进程写入同一路径；`proposals/` 的写者是 RSI 进程、`datasets/` 落地前是人工 `hf download`）。
- [ ] 评测报告只出现在 `.rddf/reviews/`，不出现在 `harness/`。
- [ ] 一次评测的 `runs/run-manifest.json`（`kind=eval`）可还原：`opencode_sha`、`product_sha`、`model_id`、`prompt_version`、`snapshot_sha`；P0 的 `kind=metrics` 子集见 ADR-0005 §3。
- [ ] P0 运行前后，`~/.config/opencode` 与 `rdd-workflow` 的 `git status` 为空。
