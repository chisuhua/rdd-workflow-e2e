---
priority: P1
status: proposed
created: 2026-12-03
goal: contract 集扩量 4→10 + 100% 审计 + P1 搭车清理（#22 双向哈希 + check_exit_nonzero 处置 + schema_version 配对拒绝）
affected_areas:
  - harness/criteria/cases
  - harness/criteria/task-prompts
  - harness/criteria/oracle.py
  - harness/eval/criteria_hash.py
  - harness/eval/report.py
  - harness/eval/projection.py
  - harness/eval/expansion_gate.py
  - harness/eval/audit.py
  - harness/eval/audits/**
  - harness/tests/test_cases.py
  - harness/tests/test_criteria_hash.py
  - harness/tests/test_report.py
  - harness/tests/test_expansion_gate.py
---

## Why

change A（`harness-eval-tier-gates`，2026-12-03 归档）完成了**分层门禁接线** —— tier 成为选择子、夜间门行为可证、held-out 守卫落地。但**真实 case 数仍只有 4 条**（全 `tier=contract`），且**没有扩量门禁的消费者** —— `audit.py` 的 `freeze_expansion` 此前只算不消费（change A 已挂到扩量动作上）。

本 change 的目标：**contract 集从 4 → 10 条**，每条走 ADR-0003 决策 3 的**准入八条** + 100% 审计 + 变红重跑 + P1 同批交付全部既有 case 再审计。

**规模的三条锚点**（metis 修订后钉死）：

1. **可勾锚点** = ADR-0003 Verification `:95`「对 **5 条**用例删除其受约束要素 ⇒ 必须变红」⇒ **≥5 条**才可能满足；4 条**不可满足**，10 条满足。
2. **不得暗示的结论** = ADR-0003 决策 7 的**分辨率口径**（分辨率 >5pp 期间 Δ 只标「方向性」）⇒ **扩到 10 条仍只方向性**（单次翻转 = 10pp > 5pp）⇒ 本 change **不得**暗示「到 10 条就能进合并依据」。
3. **批次规模 = 10 的真实理由** = 冻结阈值的**边界算术**：frame=10 时 **1 条缺陷 = 10% 不越阈**（阈值比较是 `>` 非 `>=`）、**2 条 = 20% 越阈** ⇒ 批次规模是为「**容忍恰好 1 条审计缺陷**」设计的。

⚠ **一次 P1 代价**：`p1-trigger --paths "harness/criteria/cases/*.json,harness/criteria/task-prompts/*.md"` 实测 **TRIGGERED**，命中 `commit_paths.py` 前缀①（`harness/criteria/**`）。按 roadmap G 项既定策略「搭下一个本就要付 P1 的真实判据 change」—— 把 **#22 双向哈希**、`check_exit_nonzero` 死代码处置、`schema_version` 配对拒绝**一并并入** ⇒ 全 improvement **只付一次 P1**。

## What Changes

**In Scope**:

- ① **扩量**：新增 6 条 contract case（cap-005 ~ cap-010），每条满足 ADR-0003 决策 3 的**准入八条**（隔离 fixture 可重放 / 机械 oracle / reference 通过 / 替代正确解通过 / 变红演练 + 变更后重跑 / 每 trial 干净环境（运行时 blocked）/ case 定义对 solver 不可达 / 审计记录 + auditor ≠ author）。
- ② **#22 双向哈希**：`criteria_version` 的收集集扩到「case JSON 的 `oracle` 块 **+ 判据实现文件**」（`harness/criteria/*.py` + `stage_gate_map.json`，**排除** `baseline.json` 自引用）；`oracle_sha` 语义**不变**；`taskset_version` **不含**实现文件。
- ③ **死代码处置**：`harness/criteria/oracle.py::check_exit_nonzero` **删除**（`validate_case` 已禁该 kind ⇒ 无调用方）；「为什么禁」的教训保留在 `harness/eval/cases.py` 的注释里。
- ④ **跨版本配对自动拒绝**：同一报告内各输入 run 的 `taskset.schema_version` / `taskset.taskset_version` **两两相等**，否则 `report.build` 抛 `ReportError`（原为纯文档约束）。
- ⑤ **baseline 迁移**：现场重算 + `eval_domain.mode` 保持 `contracted` + `review_ref` 重指向本轮 P1 帧 + `activated_at` 沿用不伪造。
- ⑥ **冻结消费者自洽**：`expansion_gate` 由 `findings` **重算** `judge_defect_rate` / `freeze_expansion`，与帧内自报值不一致 ⇒ 拒绝；**空 findings 帧不得作为解冻证据**。
- ⑦ **会话独立性**：`validate_evidence` 校验 `author_session_id` / `auditor_session_id`（**会话 id 相异**）；⚠ **不做** `opencode_sha` / `model` / `timestamp` 比对（会把合法审计判红）。
- ⑧ **单帧 pilot-009**：10 条 100% 全审，单帧 `frame_size=10`，`audit_coverage=1.0`。

**Out of Scope**:

- case 的 tier 校正 / relabel（architect 口径债）。
- capability 层真跑多次采样（依赖容器档 runner，预算已批待开工）。
- R7（`cap-001..003` W1/W2 假红）消解（需改 ADR-0008 豁免面 = 新口径决策）。
- 审计帧字段集**回填** pilot-001..008（已归档的封闭记录）。
- false_negative_rate 的有信息量分母（需独立 solver 尝试）。

## Acceptance

### A. 扩量 4 → 10

- [ ] **AC-A1** 新增 `cap-005` ~ `cap-010` 共 6 条（`tier=contract`，`id` == 文件名 stem）⇒ 正式集 10 条。
- [ ] **AC-A2** 每条满足 ADR-0003 决策 3 准入八条（①~⑧；可机判项由 `validate_case` + 专项测试覆盖，⑥ 的运行时部分登记为 blocked）。
- [ ] **AC-A3** 每条 ≥1 条 mutation，实跑红集**完全等于** `expect_red` ⇒ `red_match_rate == 1.0`。
- [ ] **AC-A4** **新增 6 条**的 reference 与 alternative 均判绿，且两者**动作类型**不同（不只顺序不同）。
      ⚠ **存量 cap-003 不满足**这条更严内规（两者**均为 `run`**，但**命令序列**不同 ⇒ 满足 ADR-0003 决策 3 ④「不同工具序列」）⇒ 动作类型差异只对新 case 强制；cap-003 **不改**（改成 `write` 会把「真的捕获了退出码」退化成「写死字符串」）⇒ 登记为**已知局限**。
- [ ] **AC-A5** 每条新 case 带**根覆盖**（`path: "."`）的 `only_paths` 检查，check id **恰为** `only-allowed-paths` ⇒ 哨兵逐 (case, 臂) 全称断言不红。
- [ ] **AC-A6** `harness/tests/test_cases.py::TIER_DISTRIBUTION` 显式清单**同步更新**为 10 条（day-1 红防护）。
- [ ] **AC-A7** 每条新 case 的渲染产物 `harness/criteria/task-prompts/cap-00X.md` 落盘，且与 `contract.render_prompt(case)` **逐字节相等**。
- [ ] **AC-A8** 每条新 case 的 `task_statement` 反引号字面串全在契约白名单内（`contract.audit_task_statement` 零问题）。

### B. #22 双向哈希

- [ ] **AC-B1** `criteria_hash.criteria_version` 的收集集 = `harness/criteria/*.py` + `harness/criteria/stage_gate_map.json`，**排除** `baseline.json`（自引用）。
- [ ] **AC-B2** 双向测试成立：改判据实现 `.py` 一字节 ⇒ `criteria_version` **变**；改非关键顶层字段（`title` / `source`）⇒ `criteria_version` **不变**。
- [ ] **AC-B3** `taskset_version` **不含**判据实现文件（用例集与实现集分离 ⇒ 实现变更不动 taskset）。
- [ ] **AC-B4** `oracle_sha` 语义**不变**（仍 = 单 case 的 `oracle` 块哈希）⇒ 既有审计帧 findings 不失效。
- [ ] **AC-B5** 口径变更的**历史可比性声明**写入 design.md（跨 baseline 的断点范围）。

### C. P1 搭车清理

- [ ] **AC-C1** `harness/criteria/oracle.py::check_exit_nonzero` **删除**；「为什么禁」的教训保留在 `harness/eval/cases.py` 的 `exit_nonzero` 注释里（**不得连带删**）。
- [ ] **AC-C2** 跨版本配对**自动拒绝**：同一报告的多个输入 run 的 `taskset.schema_version` / `taskset.taskset_version` 两两相等，否则 `report.build` 抛 `ReportError`。
- [ ] **AC-C3** 拒绝**只做输入之间的两两比对**，**不得**与仓内当前哈希比较（否则历史 fixture 全红）。
- [ ] **AC-C4** 生产路径产出的 fixture **必须携带**版本标记（`projection.to_report_fixture` 写入 `taskset` 段）。
- [ ] **AC-C5** `taskset` 段**非空**却缺版本键或版本键的值为 **null**（键名拼错 / 声明残缺）⇒ **拒绝**；`taskset` 段**整体为空**才是「未声明」（历史 fixture 形态）⇒ 放行且 `cross_boundary` 如实声明「未被机判」。

### D. baseline 迁移 + 冻结消费者

- [ ] **AC-D1** `harness/criteria/baseline.json` 现场重算（`write_baseline`）⇒ 双哈希与 `rerun` 记录自洽（可逐字段复算）。
- [ ] **AC-D2** `eval_domain.mode` 保持 `contracted`；`review_ref` 重指向本轮 P1 帧（`harness/eval/audits/pilot-009.json`）；`activated_at` **沿用**旧值不伪造。
- [ ] **AC-D3** 边界算术成立：frame=10 时 1 条缺陷 = 10% **不越阈**、2 条 = 20% **越阈**（阈值真源 `audit.FREEZE_THRESHOLD`，比较是 `>` 非 `>=`）。
- [ ] **AC-D4** 审计帧**自洽性**：`expansion_gate` 必须由 `findings` **重算** `judge_defect_rate` 与 `freeze_expansion`；与帧内自报值不一致 ⇒ **拒绝**（fail-closed，不得只读自报布尔）。
- [ ] **AC-D5** **空 findings 帧不得作为解冻证据**（无审计 ⇒ 不得放行扩量）。
- [ ] **AC-D6** 中途冻结剧本写入 design.md（分批发案策略 + ①② 不随扩量失败回滚）。
- [ ] **AC-D7** 授权扩量的帧必须是 **100% 审计**（ADR-0003 决策 4「进入 A/B 前 100% 审计」）：`audit_coverage` 缺失 ⇒ **拒绝**（覆盖率不可判定）；`audit_coverage` **不可解析或非有限**（如 `NaN` / `inf`）⇒ **拒绝**；`audit_coverage ≠ 1` ⇒ **拒绝** ⇒ 「只审了没缺陷的那一半」的帧**不得**放行扩量。（`judge_defect_rate` 同款：非有限 ⇒ 拒绝。）

### E. 100% 审计 + 会话独立性

- [ ] **AC-E1** pilot-009 **单帧**含全部 10 条 findings（`frame_size=10`，`audit_coverage=1.0`）—— 帧构成钉死为单帧（否则 frame=6 与 frame=10 的缺陷率算术结论相反）。
- [ ] **AC-E2** `evidence_mode=executed` + `reproduce.log` 存在且 `exit_code == 0` + sha256 相符。
- [ ] **AC-E3** 会话独立性：`auditor_session_id ≠ author_session_id`（**会话 id 相异**）；`validate_evidence` 校验「有则必校 + 两两相异」。
- [ ] **AC-E4** ⚠ **不做** `opencode_sha` / `model` / `timestamp` 三字段比对（会把合法审计判红）。
- [ ] **AC-E5** 每条 finding 带 `oracle_sha` 且等于**当前** oracle 哈希。
- [ ] **AC-E6** 审计发现的缺陷**全部处置**（不得静默留尾巴）：`pilot-009` 检出 **cap-003「可绕过」**（**预存** case；只写 `exit=3` 而**从不执行** `tools/build.sh` ⇒ W0/W1/W2 **三臂任务层全绿** + 流程层双「不适用」⇒ **两层都不判**）⇒
      ① **已缓解**：`contract.markers` 去 `exit=3`（**prompt 不再外泄答案**）+ `scope_note` 如实登记残留边界；
      ② 残留绕过**在 contract 层不可消除**（与诚实解**同一文件终态等价类** ⇒ 任何能判红它的文件事实谓词必然把 reference 也判红 ⇒ 违反 ADR-0003 决策 3 ③）⇒ 登记为 known-gaps **#27**（闭路依赖 change-2 的 transcript / 工具事件层，被 ADR-0006 硬门 (i) 阻塞）；
      ③ 缺陷率 **1/10 = 10% 未越阈**（阈值比较是 `>` 非 `>=`）⇒ **不冻结** ⇒ 扩量可继续；
      ④ `pilot-009` 如实记 `defect: 可绕过` + `verdict: 有缺陷`（**不沿用 pilot-008 的旧结论**）。

### F. 回归与总账

- [ ] **AC-F1** 全量单测绿（基线 707 ⇒ 新增后仍全绿、零 skip）。
- [ ] **AC-F2** `ruff` 干净。
- [ ] **AC-F3** `p1-trigger` 实测 **TRIGGERED**（本 change **主动**付这一次 P1 ⇒ 不是「零 P1」，而是「只付一次且已履行再审计义务」）。

### G. ADR-0003 Verification 闭合映射（**当前行号**）

| 行 | 判据 | 变化 |
|---|---|---|
| :89–91 | 每条有 oracle 说明 + 变红记录 / reference 通过 / 替代正确解通过 | B 对新 6 条成立（A 对旧 4 条已成立）⇒ **可勾** |
| :92 | contract 层 CI 可全部执行 | A 已使按 tier 显式，B 新增不改变 |
| :93 | gate 四元组 + 全 skip ⇒ 判红 | A 已交付 |
| :94 | held-out 不在自动化写集 | A 已交付 |
| :95 | 5 条用例删除受约束要素 ⇒ 变红 | **B 扩到 10 后**可勾（A 时只有 4 条，不可满足） |
| :98 | 新增用例 100% 审计 auditor ≠ author | **B 交付** |
| :99 | >10% 冻结扩量 | A 的冻结消费者 + B 的 frame=10 闭合 ⇒ **可勾** |
| :102 | 两率带分母与抽样方法 | B 的分母重算 ⇒ **可勾** |

## Capabilities

- contract 静态准入套件：4 → 10 条（无模型、无网络的 CI 内可执行）。
- `criteria_version`：从「只覆盖 case JSON」扩到「**同时覆盖判据实现**」⇒ 改判据实现必跳版本（#22 闭环）。
- `report.build`：跨 `schema_version` / `taskset_version` 的配对**自动拒绝**（原为纯文档约束）。
- `expansion_gate`：帧**自洽性**校验（`freeze_expansion` 由 `findings` 重算）+ 空帧不得解冻 ⇒ 关掉「手写布尔解冻」的 fail-open。
- `validate_evidence`：会话独立性校验（会话 id 相异）。

## Impact

- **P1 触发**：`harness/criteria/**`（前缀①）+ `harness/eval/criteria_hash.py`（前缀⑥）⇒ 本 change 承担**一次** P1 再审计（10 条 100% 全审）。
- **双哈希跳变**：`criteria_version`（判据实现纳入哈希）与 `taskset_version`（扩量）**两个成因，一次基线重写吸收** ⇒ `baseline.json` 与其**之前**的历史**跨边界不可比**。
- **API 变更**：`criteria_version` / `taskset_version` 的**收集口径**变了（值变了、签名未变）；`check_exit_nonzero` 删除（**无调用方** ⇒ 无 API 破坏）；`report.build` 在**跨版本混读**时新增抛错路径（原为静默产出）。
- **成本**：`mutation_report` 的 mutation 数 14 → ~26（每次一个 `git init` scratch）⇒ `write_baseline` / `check_baseline` 每次全量重算，CI 时长预期上升。
- **命名债继续增长**：`cap-` 前缀（ADR-0003 决策 6 登记的债）—— 改名与改 tier 同样触发 `taskset_version` 跳变。
