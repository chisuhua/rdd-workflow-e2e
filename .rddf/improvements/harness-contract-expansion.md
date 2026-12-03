---
优先级: P1
来源: "harness-eval-tier-gates improvement §B（扩量 + 审计 + 搭车清理）"
阶段: phase-2
分类: harness
类型: feature
状态: pending（待批人审工时；立项时需 metis 1 轮 gap 分析）
---

**优先级**: P1 | **来源**: harness-eval-tier gates improvement §B + ADR-0003 / ADR-0008 + roadmap G 项 | **阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `ADR-0003` 决策 1/3/4/6/7/8 · `ADR-0004` 决策 4「P1 义务」· `ADR-0005` §3–§4 · `ADR-0008` 决策 4（跨边界不可比）| **阶段**: phase-2
**关联**: 承接 `backlog: harness-p1` 的 change-2 遗留面；change B = harness-eval-tier-gates improvement 的 B 段

## Why

change A（`harness-eval-tier-gates`，2026-12-03 归档）完成了**分层门禁接线** —— tier 成为选择子、夜间门行为可证、held-out 守卫落地。但**真实 case 数仍只有 4 条**（全 `tier=contract`），且**没有扩量门禁的消费者** —— `audit.py:63` 的 `freeze_expansion` 此前只算不消费（change A 已挂到扩量动作上）。

本 change 的目标：**contract 集从 4 → 10 条**，每条走完整的准入八条 + 100% 审计 + 变红重跑 + P1 同批交付全部既有 case 再审计。这是 ADR-0003 Verification 「可勾数」从 0 跃升到有意义的门槛（≥5 条满足 :88，≥10 条才能讨论分辨率）。

⚠ **一次 P1 代价**：`p1-trigger --paths "harness/criteria/cases/*.json,harness/criteria/task-prompts/*.md"` 实测 **TRIGGERED**，命中 `commit_paths.py:27-33` 前缀①（`harness/criteria/**`）。按 roadmap G 项既定策略「搭下一个本就要付 P1 的真实判据 change」—— 把 **#22 双向哈希**、`check_exit_nonzero` 死代码处置、`criteria_version` 跨边界声明**一并并入** ⇒ 全 improvement **只付一次 P1**。

## 明确不做（路由出去）

| 项 | 为什么不做 | 路由 |
|---|---|---|
| case 的 tier 校正 / relabel | 属 architect 名下口径债（`harness-criteria-prompt.md:111`），relable 规则另案裁决 | **architect** |
| capability 层真跑多次采样 | 依赖容器档 runner 形态 + 预算 | 依赖 `harness-container-tier-runner` |
| R7（`cap-001..003` W1/W2 假红） | 消解需改 ADR-0008 豁免面 = 新口径决策 | **architect**（known-gaps #21） |
| adversarial 拆层 | ADR-0003:30 — capability <30 不拆 | 后续 |
| HARNESS_LEASE_ARTIFACTS 解除 | 属 ADR-0008 决策条文 | **architect**（ADR 修订面） |
| false_negative_rate 有信息量分母 | 需独立 solver 尝试（pilot-008 `denominator=0` 自述无信息量） | 依赖真跑 |

## What Changes

### 1. 扩量 4 → 10 条

新增 6 条 contract case（cap-005 ~ cap-010），每条须满足 ADR-0003 决策 3 的**准入八条**：

| 八条 | 本 change 实现 |
|---|---|
| ① fixture 可重放 | 隔离临时 HOME + `git init`（与现有 cap-001..004 同形态） |
| ② oracle 机械可求值 | 纯 Python 函数判定（不跑模型） |
| ③ reference 通过 | reference solution 逐字段断言通过 |
| ④ 替代正确解通过 | ≥1 替代解（仅顺序不同）被 oracle 判绿 |
| ⑤ 变红演练 | mutate one field per trial × re-run；记录变更前后结果 |
| ⑥ 变更后重跑 | ≥2 次变更记录在 audit |
| ⑦ 干净环境 | 运行时部分 blocked（依赖容器档）；静态侧可验证 |
| ⑧ case 对 solver 不可达 | `assert_unreachable` 路径探针（已有实现） |
| ⑨ 审计记录含独立性证据 | `auditor ≠ author` + 会话 id 交叉验证 |

### 2. 100% 审计 + 独立性机判

- **auditor ≠ author**：审计会话 id 必须不等于作者会话 id（**不能**只是名字字符串不同）
- **证据强度**：`validate_evidence` 扩展 —— 除现有的 `reproduce.log` + exit 0 + sha256 外，增加**会话独立性校验**（审计会话的 `opencode_sha` / `model` / `timestamp` 均与 author session 不同）
- ⚠ 反自我证明：reference 写集与 oracle 检查路径 1:1 重合、alternative 与 reference 仅动作顺序不同 ⇒ 命中即判缺陷（已知局限登记于 `harness-criteria-prompt.md:28`）

### 3. P1 搭车清理（roadmap G 项策略执行）

#### 3a. `criteria/oracle.py::check_exit_nonzero` 处置

- 现状：整文件触发 P1 前缀①（`harness/criteria/**`）
- 方案：移除或降级为调试工具（design 必决项）

#### 3b. known-gaps #22 — 双向哈希测试

- 新增 `case_json_path` 收集逻辑（`_collect` 当前只读 case JSON 本身）
- 双向测试：改 `.py` 文件一字节 ⇒ `criteria_version` 变 / 改非关键顶层字段 ⇒ 不变
- `criteria_version` 口径变更后的历史可比性声明

#### 3c. 跨 `schema_version` 配对自动拒绝

- 报告 schema v2 ↔ v3 混读时 ⇒ 拒绝或留 backlog（不得只改文档措辞冒充强制）

### 4. baseline 迁移

- `tier ∈ TASKSET_KEYS` ⇒ 扩量改 `taskset_version` ⇒ `baseline.json` 双哈希 stale
- 走 `write_baseline` 现场重算（缺省即现场重算）+ 人审 `review_ref`
- ⚠ 若同时 relabel 会两次跳变 ⇒ `cross_boundary` 文本须同时点名

### 5. 哨兵全称覆盖

- `test_eval_domain_sentinel.py:79/92` 对每个 case × 每臂断言谓词等价
- 新 case 的 `stage_artifact_paths` 取值分布是**显式决策**
- 全 false ⇒ 收缩仍只有 cap-004 单点适用；有 true ⇒ 连带声明集完整性 + 三子项归一

### 6. ADR-0003 Verification 闭合映射

| 行 | 判据 | 变化 |
|---|---|---|
| :82–84 | 每条有 oracle + reference + alt 通过 | B 对新 6 条成立（A 对旧 4 条已成立）⇒ **可勾** |
| :85 | contract 层 CI 可全部执行 | A 已使按 tier 显式，B 新增不改变 |
| :86 | gate 四元组 + 全 skip ⇒ 判红 | A 已交付 |
| :87 | held-out 不在自动化写集 | A 已交付 |
| :88 | 5 条用例删除受约束要素 ⇒ 变红 | **B 扩到 10 后**可勾（A 时只有 4 条，不可满足） |
| :91 | 新增用例 100% 审计 auditor ≠ author | **B 交付** |
| :92 | >10% 冻结扩量 | A 的冻结消费者 + B 的 frame=10 闭合 ⇒ **可勾** |
| :95 | 两率带分母与抽样方法 | B 的分母重算 ⇒ **可勾**（`:95` 的 `false_negative_rate` 带「无信息量」文字声明） |

## design 必决项

1. ~~扩量的人审工时上限~~：ADR-0003 决策 7 与 ADR-0008 决策 7 明写「配对子集使审计预算翻倍」⇒ 实算口径 = **10 条全审** + 每条双向哈希/哨兵/独立性检查。**须按人审工时反推批次**，不得按凑数倒推。
2. ~~中途冻结剧本~~：pilot-006 有先例 ⇒ 若 6 条新 case 审出 ≥2 条缺陷 ⇒ frame=10 时 freeze_expansion=true ⇒ **扩量在中途被冻结**。须预写：已接线的 A 是否先合、B 如何切片退出。
3. ~~哨兵全称覆盖~~：新 case 的 `stage_artifacts` 取值分布是全 false 还是有 true？这决定连带义务的规模（见上述 §5）。

## 预算与人审

- 模型调用 **$0**（静态准入与哨兵全在单测内）
- **人审是主要成本**：10 条 × 准入八条 + 100% 审计（独立会话）+ baseline 人审 `review_ref` + P1 的既有 case 再审计
- P1 触发 = **TRIGGERED**（前缀① + ⑥）；按 roadmap G 项策略**只付一次**

## 推迟与 blocked

- capability 真跑采样、R7 消解、HARNESS_LEASE_ARTIFACTS 解除、tier 语义校正 —— 路由见上表
- 本 change 不解锁对照 run（硬门 (i) 仍未满足）
- P0 前置条件：人审工时评估完成
