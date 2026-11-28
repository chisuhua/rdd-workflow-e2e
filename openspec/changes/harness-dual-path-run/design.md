# Design: harness-dual-path-run

> 配套 `proposal.md`（31 条 AC）与 `.rddf/plans/harness-dual-path-run.md`（7 Task）。
> **阶段 A**：`cap-001` × {W0,W1,W2}。预算（用户已批准）：`minimax-cn-openai/MiniMax-M3.1-Flash` · $0.10/trial · 总 $0.30 · 0 重试。

## 1. 三个最容易做错的地方（都来自 metis 的实测依据）

| 容易做错 | 正确做法 | 依据 |
|---|---|---|
| **W0 关掉治理面**以求干净对照 | **治理面全保留**，只摘**叠加层** + 换 prompt | ADR-0008:55「宿主强制层在 W0 仍生效……关掉治理面的方案不接受」 |
| 按 **`rdd-` 前缀**摘 skill | 按**软链目标**判定（`~/.agents/skills` 40 项中 10+ 个非前缀名但软链到 rdd-workflow 仓） | 实测 `ls -la ~/.agents/skills/` |
| 用 `--format json` 的 usage 读成本 | 成本唯一来源 = trial **自己 DB** 的 `session_v2.cost`；NDJSON **无** usage **无** cost 字段 | metis 引 `docs/real-runtime-prereqs.md` |

## 2. 成本可读性是本 change 的最大风险 ⇒ Task 1 预检

`minimax-cn-openai/MiniMax-M3.1-Flash` 的 model 条目 **`cost = None`**（实测）。
⇒ 若 opencode 内置价格表也查不到 ⇒ `session_v2.cost` 恒 null ⇒ **$0.10/trial 熔断无法执行**。

⇒ **先花 ~$0.01 验三件事**（cost 非 null / `sessionID` 可回读 / `--auto` 生效）；失败 ⇒ **停在 Task 1**，三备选交用户：
(a) 换有 pricing 的模型 (b) 改 token 口径 (c) 放弃美元熔断改用墙钟 + 轮次上限。
⚠ **不得把 `cost_usd_actual` 写成 0**（假数据）。

## 3. 臂条件化 = 一个独立 HOME

| 臂 | 治理面 | 叠加层 | agent（prompt） | PATH / env |
|---|---|---|---|---|
| W0 | ✅ 全保留（复制白名单） | ❌ | **`w0`**（`w0-base.md` 副本） | `~/.local/bin` 移出；`RDD_WORKFLOW_REPO`/`PYTHONPATH` 置空 |
| W1 | ✅ | ❌ | `build` | 同上 |
| W2 | ✅ | ✅ 软链 | `build` | 真实 |

- **配置复制 = 白名单**（`prompts/` `plugins/` `lib/` `scripts/` `subagent-contract.json` `AGENTS.md` `opencode.jsonc`），
  显式排除 `.env` `.git` `node_modules` `.rddf` `openspec` `project` `skills.disable` `skills/`。
- **凭据三件套**：`MINIMAX_API_KEY`（来自 `.env`，**显式注入** —— `sudo setpriv` 的 `env_reset` 会剥）+ `OPENCODE_CONFIG` + `OPENCODE_DB`（trial 内绝对路径，**不**软链真实 DB）。
- **env 白名单**，不继承 `os.environ`（否则禁用臂仍能拿到 `RDD_WORKFLOW_REPO`）。

## 4. 投影层（此前完全缺失）

`report.py` 要求 `trial` 的闭集字段，但**没有生产代码产出它** ⇒ 新增 `projection.py`：
`changed_files` = 工作区 `git status --porcelain -uall`；`sub_scores` = oracle 各 check 的 **0/1 向量**；
`oracle_passed` = 全通过；`artifacts_domain` = case 声明；`process_layer` 由事实推导（W0 的 ②③ = `不适用`）。

⚠ **`host_enforced` 各臂必须一致** —— 不一致 `report.py` 直接 `ReportError`，**报告整个产不出**。

## 5. 熔断是「三件套」，不是单一美元上限

| 件 | 作用 |
|---|---|
| **前置闸门** | 启动下一 trial 前查累计已花 ≥ 上限 ⇒ 不启动 + `partial` |
| **墙钟** | 600–900s（实测一次真实委托 >600s 不自愈；model-fallback 还有 300s 冷却）⇒ `solver_timeout` |
| **后置判定** | trial 结束后超限 ⇒ `budget_exceeded` + `partial` |

⚠ **单 trial 的真实止损靠墙钟与 `--auto`，不是美元上限**（成本事后才可读）。

## 6. 期待管理（写死）

- **阶段 A 的成功判据 = 链路贯通**，不是「产生配对结论」。
- **n=1 的 Δ 无分辨率意义**（1/1 = 100pp，5pp 阈值对它无抑制）⇒ `kind=delta` 若存在，`verdict` 必须 `列入观察` 且
  `evidence` 含 `tasks_n == 1` + `no_decision_use == true`。
- **n=1 时任一次对称剔除 ⇒ `paired=0` ⇒ 无 Δ** —— 这是预期结果。
- **`limitations` 四条塞进既有五键**（不改 schema）：盲化 + API key 可达 / 权限拒绝 / n=1 无分辨率 / 对称剔除敏感性。

## 7. 已知不做

- **不改判据**：`cap-001` 的 `only_paths` 扫整个工作区 ⇒ W2 写 `.rddf/**` 就判越权写 ⇒ **阶段 A 的 Δ 极可能反映流程工件差异而非任务质量**（登记，不在本 change 修）。
- **阶段 B**（3 任务 × 3 臂 / $0.90）· **归属决策**（capability 正式集 3 < 30）· **容器档** · **臂序随机化**（`report.py` 硬编码 `arm_order[0]` 为参照臂）· **per-arm 成本进 manifest**（需升 `manifest_version`）。
