# docs 索引

本仓文档的**唯一入口**。按「决策 / 现状模型 / 调研 / 台账」四类组织。

> ⚠ **落点路由规则**（哪个内容写去哪一类）：
> 决策与取舍 → `adr/`；当前态模型与模块关系 → `architecture/`；
> 实现步骤与验收判据 → `openspec/changes/*/design.md`；可枚举改动清单 → `tasks.md`；
> **未闭合缺口与其归属者** → 本目录的 `known-gaps-and-ownership.md`；
> **「怎么用」** → 本目录的 `user-guide.md`（上手手册 —— 手册讲**怎么用**，本页讲**东西在哪**）。

> 🚀 **新用户请从 [`user-guide.md`](user-guide.md) 开始**：这是什么 / 能做什么 / **不能**做什么 / 5 分钟上手 / 加一条自己的判据 / 常见坑。本页是**索引**，手册是**上手路径**。

---

## 1. 架构决策记录（`adr/`，9 篇）

| ADR | 标题 | Status | Date | 一句话：定了什么 |
|---|---|---|---|---|
| [0001](adr/ADR-0001-harness-data-plane-and-ownership.md) | Harness 数据面归属与 single writer | Proposed | 2026-11-19 | 运行数据六目录（`snapshots/` `traces/` `runs/` `arms/` `proposals/` `datasets/`）的归属与**单一写者** |
| [0002](adr/ADR-0002-unified-trace-and-outcome-contract.md) | 统一 trace 与 outcome 合同 | Proposed | 2026-11-19 | trace 字段集、join key、`outcome` 词表与 `schemaVersion` |
| [0003](adr/ADR-0003-eval-tiers-and-oracle-admission.md) | 评测集分层与 oracle 准入 | Proposed | 2026-11-19 | `contract` / `capability` / `adversarial` 三档 + 新用例**准入八条** + 决策 8 的 **skip 纪律** |
| [0004](adr/ADR-0004-rsi-write-boundary-and-safety-core.md) | RSI 写入边界与安全核 | Proposed | 2026-11-19 | 四 scope（`repo:` / `repo-writeonly:` / `external:` / `runtime:`）；RSI **不落到产品仓**，唯一落点 = `proposals/` |
| [0005](adr/ADR-0005-metrics-gate-and-version-pinning.md) | 度量、CI gate 与版本 pin | Proposed | 2026-11-19 | 双哈希（`criteria_version` / `taskset_version`）+ 回滚三元组 + §6 成本覆盖率与 `partial` |
| [0006](adr/ADR-0006-evaluation-isolation-contract.md) | 评测隔离契约（评分器不可达） | **Accepted** | 2026-11-19 | 判据资产对 solver **不可读不可写**；§1.4 派生断言集；**容器档（2026-12-02 已触发 = 当前档）** |
| [0007](adr/ADR-0007-dual-path-layering-and-improvement-surface.md) | 双流程的层属、归属声明与改进面归属 | Proposed | 2026-11-27 | 内置基座 vs rdd skill 叠加层 —— 两载体**不互斥**；改进面归哪一层 |
| [0008](adr/ADR-0008-dual-path-comparison-measurement-contract.md) | 双路径对照的测量契约 | **Accepted** | 2026-11-27 | **W0/W1/W2 三臂**定义、配对口径、求值域收缩（2026-12-02 已激活）、P1 再审计触发与范围、**既有 run 的证据效力** |
| [0009](adr/ADR-0009-eval-db-isolation-and-credential-copy.md) | eval 的 trial DB 隔离与 credential 注入 | Proposed | 2026-11-30 | 每 trial 独立 DB + 真实 DB 只读 + credential 内存快照注入（成本可读性的开关） |

⚠ **Status 口径**：**0006 与 0008 已于 2026-12-02 由用户批准签批 ⇒ `Accepted`**；其余七篇仍停在 `Proposed`（无一篇被否）。`Proposed` **不代表未落地** —— 各 ADR 的落地进度记在其元数据「关联 change」行与 `known-gaps-and-ownership.md`；⚠ **`Accepted` 也不等于开工许可** —— ADR-0006 §1.4 的硬门 (i) 仍未满足 ⇒ **对照 run 仍不得开工**。签批口径由 architect 决定，见文末「待办」。

## 2. 架构主题文档（`architecture/`，2 篇）

| 文档 | 内容 | 与 ADR 的分工 |
|---|---|---|
| [agent-harness-and-rsi.md](architecture/agent-harness-and-rsi.md) | O 观测层 / E 评测层 / R 限域改进层 的当前态模型与模块关系 | 决策不在本文（ADR-0001~0005） |
| [dual-path-model.md](architecture/dual-path-model.md) | 双路径（内置基座 + rdd skill 层）的被测模型、三臂结构与臂间比较的适用面 | 层属见 ADR-0007，测量契约见 ADR-0008 |

## 3. 调研（`research/`，8 篇 + 索引）

入口：[research/README.md](research/README.md)（含 4 组 librarian 联网调研的十条结论、与 ADR 的映射速查、许可与隐私红线）。

## 4. 纪律与台账（本目录）

| 文档 | 内容 | 什么时候读 |
|---|---|---|
| [known-gaps-and-ownership.md](known-gaps-and-ownership.md) | **缺口台账**（30 条）：每条给归属仓、当前判定、可复现命令、是否被本仓间接覆盖 | 想知道「还有什么没闭合 / 该由哪个仓修」 |
| [runtime-assertion-discipline.md](runtime-assertion-discipline.md) | 写**运行时用例**的纪律（断言只认事实与结构化字段 / 前提可证伪 / 每条配变红演练）+ CS-1..CS-6 索引 | 写或改 `tests/integration/**` 用例前 |
| [real-runtime-prereqs.md](real-runtime-prereqs.md) | L2 落地的前置探针（P1–P5）结论与实跑结果、宿主权限实测 | 排查真实运行时用例为何 skip / 被拒 |

## 5. 其它

- **上手手册**：[`user-guide.md`](user-guide.md) —— 能力清单 + **能力边界**（不能做什么 + 为什么）+ 5 分钟上手 + 三个场景（加自己的判据 / 改判据的义务链 / 真跑对照）+ 常见坑 + 命令速查（**新用户第一篇**）
- 路线图（人工维护版）：`../.rddf/roadmap/README.md`
- 改进提案与验收报告：`../.rddf/improvements/`、`../.rddf/reviews/`
- 用例计数底账：`../README.md` §Test suite breakdown（以实跑 TAP 为准）

---

## 待办（本次登记，未处理）

| 项 | 归属 | 说明 |
|---|---|---|
| ADR 签批：**0006 / 0008 已 `Accepted`（2026-12-02 用户批准）**，其余七篇仍 `Proposed` | **architect** | 转 `Accepted` 属决策动作（须双审完成 + ADR 完成标志 5 条齐备）⇒ 不由 builder 代为推进；两篇的签批记录见各自表头「裁决记录」行 + 审稿报告 `.rddf/reviews/adr-0006-container-tier-network-review.md`、`adr-0008-2026-12-02-evidence-rule-review.md`；⚠ 剩余七篇的签批仍待 architect 逐篇判定（双审是否齐备因篇而异） |
| ~~判据**实现**（`harness/criteria/*.py`）未纳入任何哈希~~ | 本仓（known-gaps **#22**，**2026-12-03 已闭合**） | ✅ change B `harness-contract-expansion` 把判据**实现**（`harness/criteria/*.py` + `stage_gate_map.json`，排除自引用的 `baseline.json`）并入 `criteria_version` ⇒ 改实现必跳版本 ⇒ 「哈希没变」不能再推断「判据没变」 |
| 收缩结论**效力冻结**（④b 真模型证据未做） | 本仓（known-gaps **#21**） | 机制已激活且不回退；但冻结的是「能否用于归属决策」⇒ 消费方须读 `report.limitations.eval_domain_frozen` |
| `cap-001..003` 在真跑 W1/W2 臂不可用（R7） | 本仓（**需改 ADR**） | 全工作区 `only_paths` 口径会把宿主合法写 `.rddf/state/*.json` 判红 ⇒ 消解需扩豁免面，属新的口径决策 |
