# 跨仓缺陷闭环 SOP（默认记录 → 确认后新建会话修复）

| 字段 | 值 |
|---|---|
| 性质 | **流程规程**（runbook）。不改决策、不改判据；与 `.rddf/roadmap/implementation-route.md`（路线）配套 |
| 日期 | 2026-12-06 |
| 适用 | 本仓（评测面）发现**归属其它仓**的缺陷：`rdd-workflow`（产品面）/ `~/.config/opencode`（治理面） |
| 配套 | `.rddf/improvements/harness-defect-triage.md`（分诊管线）、`.rddf/roadmap/working-process.md` §4（缺陷发现通道）、`.rddf/roadmap/defect-findings-2026-12-06.md`（首批记录） |

---

## 0. 一句话

**默认只在本仓出记录；归因完成、确认是跨仓缺陷后停下来问「是否新建会话到目标仓修」；修完回本仓同口径复测，才算闭环。**

---

## 1. 三条通道与写入者

| 通道 | 谁能写 | 本仓能做什么 | 闭环判据 |
|---|---|---|---|
| 本仓（判据 / 分诊 / 采集 / 报告） | 本仓 planner -> builder -> verifier | 发现、分诊、复现、判据、回归 | 同口径复测 + 回归固化 |
| `rdd-workflow`（产品面） | 该仓自己的 planner/builder/verifier | 只出 **issue 草案**（复现 + 版本 + 期望/实际） | 该仓修完 -> 回本仓复测 |
| `~/.config/opencode`（治理面） | **architect**（prompt/AGENTS/commands/opencode.json）/ **builder**（`lib/**`、`plugins/**` 机制面，仍须 oracle->critic） | 只出 **缺陷记录 + 证据** | 治理面修完 -> 回本仓复测 |

注意：本仓**不改**被测仓，也**不通过弱化判据**把跨仓缺陷「关掉」（那是拿掉温度计说退烧）。

---

## 2. 五段 SOP

```
S0 本仓记录（默认，$0）
   自包含记录：id / owner / versions / fixture / steps / expected / actual /
   negative_control / frequency / attribution / impact / fix_surface / closure /
   reproducibility / redaction
        |
S1 归因确认
   owner = 本仓        -> 本仓 planner -> builder -> verifier
   owner = 跨仓        -> 停在决策点，给三个选项：
                          (1) 新建会话到目标仓修复（推荐）
                          (2) 提 GitHub issue（可选台账；两仓均属 chisuhua）
                          (3) 暂不修（记录待办）
   你不答 => 默认 (3)（只记录，不越界）
        |
S2 新建会话（目标仓）
   cwd = rdd-workflow | ~/.config/opencode
   必须显式切角色（新会话默认 general = 写集全开）：
     scripts/role-switch.sh planner|builder|architect --by user --session "$OPENCODE_SESSION_ID"
   输入 = 缺陷记录（不带本仓会话历史）
        |
S3 修复（目标仓自己的流程）
   rdd-workflow：improvement -> openspec change -> verifier
   opencode：architect + oracle->critic（或 builder 机制面 + oracle->critic）
   产出：commit / 版本 / 测试证据 / 「如何复测」
        |
S4 回本仓复测 + 回归 + 关闭
   同一 fixture / 同一快照口径 -> before/after
   新增回归判据（case/oracle/probe）-> 复发必红
   记录状态 -> closed（写 before/after + commit）
```

## 3. handoff brief 六要素（缺一不可）

```
defect_id / owner_repo
repro: <命令 + 期望/实际 + 版本 pin>
scope: <允许改的文件/模块>
non_goals: <不要改本仓；不要跑真模型；不要改另一仓>
acceptance: <修复 + 测试 + commit + 报告复测方法>
return: <commit sha / 测试证据 / 归因修正 / 如何回本仓复测>
```

## 4. 候选定案门槛（AC-13）

一条候选要算「目标仓缺陷」，必须同时满足：

1. 失败发生在**目标仓脚本自身**（不是代理 inline/scratch 脚本，也不是命令链里其它命令的退出码）；
2. 有目标仓脚本的 stderr/exit（stdout 成功 + 后续代理脚本失败 != 产品缺陷）；
3. 有可复现命令（快照口径；live 只能作排序输入）。

**并且必须先查目标仓的 git 历史**：若该失败模式已在目标仓被诊断/修复 => 判为**已闭合**，不另立缺陷。

> 实例（2026-12-06 实测）：本仓分诊抓到的 `role-gate: 无法从 edit 的参数解析目标路径` 33 次 => 上游 `~/.config/opencode` 已有改进提案 `role-gate-edit-tool-contract-drift`（`e07024c` 立项 -> `57e7223` 改根因为「宿主 repair 删别名键」-> `e2eb59f` 批准待实施），且 `6b7e1e9` 已把拒绝改为可行动诊断 => **本仓独立复现了上游根因，不另立缺陷**。

## 5. 失败与重试

- 复测仍红 => 记录 `reopened`，回目标仓；**最多 2 轮**，第 3 轮交用户裁决。
- 目标仓判定「不是本仓缺陷」=> 改 owner、重走 S1，**不静默关闭**。
- 目标仓说「已修」但无 commit/测试证据 => 记录保持 `candidate`，不得关闭。

## 6. 落点

- 记录正文：本仓 `.rddf/` 下（improvement / roadmap 目录皆可追踪）；**不入** `docs/adr/**`（architect owns）。
- 跨仓缺口台账 `docs/known-gaps-and-ownership.md`：由 architect/builder 汇总（本规程不代写）。
- 证据落点限制：`.rddf/reviews/**`、`.rddf/state/**` **不入库** => 指向它们的证据须标注「换机不可复核」，并给出入库替代真源。

## 7. 与「缺陷分诊」的关系

分诊管线（`harness/defect_triage.py`）负责**发现与排序**；本规程负责**跨仓归属后的交接与闭环**。两者共享三条硬纪律：

- **采集非空自检**：无数据 => `blocked`，不得报「0 缺陷」；
- **双口径分离**：快照（可复算）作证据，live（不可复算）只作排序；
- **按时间窗看**：「最近一次发生」比「历史累计」更能代表当前债 —— 实测五类低错**全部止于 2026-11-24**，聚合口径会把历史存量当成当前问题。
