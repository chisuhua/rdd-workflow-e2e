---
优先级: P1
来源: "known-gaps #21（阶段工件类无真实适用 case ⇒ 收缩不得生效）+ known-gaps #22（判据实现哈希盲区）+ ADR-0008 决策 4（2026-11-30 再修订：B2 只实现前置件、不激活收缩）+ oracle 第 1 轮 REJECT / critic APPROVE_WITH_CONDITIONS"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-12-01 归档）"
---

**优先级**: P1 | **来源**: known-gaps #21 · #22 · ADR-0008 决策 4 再修订（2026-11-30）· oracle/critic 双审
**阶段**: phase-2 | **分类**: harness | **类型**: feature
**关联规范**: `docs/adr/ADR-0008-dual-path-comparison-measurement-contract.md` 决策 4（再修订 `cc5082e` / `1fa9ab1`；审稿记录 `.rddf/reviews/adr-0008-b2-revision-review.md`）
**归档**: ✅ 2026-12-01 —— `openspec/changes/archive/2026-12-01-harness-eval-domain-contraction/`（实现 `de9229c` + `cbf0afd`，归档 `7001689`）；验收 AC 16/16 PASS（514 单测全绿）。⚠ **收缩未激活**（门槛① 仍归 #21 那条线）

## Why

ADR-0008 决策 4 早已写明「任务层 oracle 的求值域收缩**当前不生效**」，并给出四条生效门槛。但其中三条只有「须收窄」「须显式列任务」这类**没有可执行口径**的表述 ⇒ 实施方无法据此写代码；同时「收缩的前置件实现」看起来被 known-gaps #21（阶段工件类无真实适用 case，另一条线）卡住。

2026-11-30 的 architect 修订（oracle 2 轮 + critic 1 轮，BLOCKER 全闭）把这件事拆成两个动作：

- **实现前置件**（本 change）：替代判据②的**收窄口径**、路径口径的**共享测试向量**、**P1 再审计**（含触发机制）、求值域口径的**行为派生**（哨兵）；
- **激活收缩**（**不在本 change**）：须四条门槛全满足后**另行决策并落规范** ⇒ 本 change 的交付**不得**被解读为门槛满足。

⚠ **本 change 不激活收缩**：求值域仍是**全工作区**。known-gaps #21（阶段工件类真实适用 case）仍未满足 ⇒ 门槛① 不满足。

## What Changes

**In Scope**：

- **替代判据②的收窄**（`harness/eval/projection.py`）：阶段工件类的「该工件是否被 commit」判定，从 `current_head != baseline_head`（任何提交都命中 ⇒ 假红）改为「**该工件路径** ∈ **提交区间路径集**」；提交区间路径集 = `git log --name-only --format= <base>..HEAD` ∪ `git diff --name-only <base>..HEAD`（**保守并集** ⇒ 被 commit 后又 revert 回基线内容**仍判「不达标」**，不假绿）；**baseline 缺失 / 不可达 ⇒ fail-closed 抛错**（不得默认「未 commit」）。
- **路径口径的共享测试向量**（`harness/tests/fixtures/` + 两侧各跑同一组断言）：判据侧 `harness/criteria/oracle.py::_porcelain_paths` 与评测侧 `harness/eval/projection.py::_parse_porcelain` 当前是**两份实现**（排序 / 去重 / 引号处理口径不同）⇒ 以**共享向量**锁口径一致；⚠ **两侧各自实现**（**判据面 `harness/criteria/**` 不得 import 评测面**；评测面 → 判据面的单向 import **允许（既有事实，不构成新增授权）**）。
- **P1 再审计**（**与本 change 同批**）：既有 case 的**变红演练重跑** + **100% 再审计**（frame = 本仓既有 3 条 cap 用例）+ 审计记录更新（新增一轮 pilot 记录）+ `judge_defect_rate` **分母重算**。**触发（可机判）**：本 change 的**提交区间路径集**命中 ① `harness/criteria/**`（含路径解析）② case JSON 的 `oracle` 块 ③ **评测侧路径解析实现**（`harness/eval/projection.py` 的路径解析部分 —— 它喂 `changed_files`，而「同分但行为不同」消费该字段）⇒ 本 change **必然触发** P1（改了 ① 与 ③）。
- **求值域口径的行为派生（哨兵）**：当前生效的求值域口径**必须由行为派生**、**不得手填**：取某 case 的 **reference 解工作区**，**只多加**一条流程工件（`.rddf/**` 等）写入 ⇒ 任务层 oracle **仍判红** ⇒ 口径 = `全工作区`（未收缩）；**判绿 ⇒ 契约破坏**（fail）。⚠ 哨兵构造前置：红**只可归因于求值域越界**（用 reference 解 ⇒ 其余检查本就绿）；**不得**用「只有流程工件、其余产物全缺」的工作区（那样红因是「缺产出」⇒ 哨兵恒红 ⇒ 机制空转）。
- **防误激活断言**：断言 `only_paths` 的求值域**仍覆盖全工作区**（流程工件写入 ⇒ 任务层 oracle 判红）—— 防止有人在本 change 里「顺手激活收缩」。
- **文档/台账**：known-gaps #21 记「收缩**未激活**（门槛① 未满足：阶段工件类无真实适用 case）」；#22 记「触发仍靠 diff 路径过滤；通用机读触发点仍开放」；ADR-0008 关联 change 行回填本 change 名。

**Out of Scope**：

- **不激活收缩**（求值域维持全工作区）；激活是另一个动作（须四条门槛全满足后另行决策）。
- **不做** #21 的阶段工件类真实适用 case（另一条线）。
- **不做** #22 的通用机读触发点（把 `harness/criteria/*.py` 实现哈希纳入回滚三元组）—— 仍 backlog。
- **不扩 report schema**（`limitations` / `process_layer` 精确键集不动 ⇒ **四个版本位不动**）；产物侧的「覆盖状态声明 + schema 扩展」推迟到激活那个 change。
- **不做**替代判据① 的「按登记机制排除全部宿主记账」（现状=窄样例；扩为登记机制 = backlog）。
- **不改** `only_paths` 的**求值域语义**（收缩不激活 ⇒ oracle 的判域行为不变）；本 change 只改**路径解析口径**与**流程层阶段工件类的判定**。
- 不跑真模型（$0）；不新增 case；不改 `kind=eval` 字段集。

## 验收标准

### 前置与范围

- [ ] **AC-1 架构前置已闭合**：ADR-0008 决策 4 再修订已定案（oracle 第 1 轮 REJECT → 改写 → 第 2 轮 APPROVE；critic APPROVE_WITH_CONDITIONS，8 条 SHOULD_FIX 已逐条处置；记录 `.rddf/reviews/adr-0008-b2-revision-review.md`）。builder **不得**改 ADR 决策（冲突 ⇒ `design_drift`）。
- [ ] **AC-2 不激活收缩**：本 change 落地后，求值域**仍为全工作区**；`only_paths` 的求值域语义**未变**（流程工件写入仍被判红）；任何「收缩已生效」的口径不得出现在代码 / 文档 / 产物里。

### 收窄口径（替代判据②）

- [ ] **AC-3 无关提交不假红**：构造「提交了与流程工件无关的文件」⇒ 阶段工件类**不得**判「不达标」（当前实现 `current_head != baseline_head` 会判不达标 ⇒ 必须改）。
- [ ] **AC-4 revert 仍判不达标**：构造「工件被 commit 后又 revert 回基线内容」⇒ **仍判「不达标」**（禁用「只用净差分」口径）。
- [ ] **AC-5 baseline 缺失 fail-closed**：baseline 不可得（None / 不可达）⇒ **抛错**（fail-closed），**不得**判「未 commit」、不得静默判「不达标」或「达标」。
- [ ] **AC-6 rename / 删除归一**：`--name-only` 对 rename 输出**新路径**、对删除输出**旧路径**；工件被删除后该类取「**缺产出**」（不得因「删除不在新路径里」而漏判）。

### 路径口径（共享向量）

- [ ] **AC-7 两侧同输入同输出**：判据侧与评测侧对**同一组共享测试向量**（排序 / 去重 / rename / 引号 / 非 ASCII 路径）产出**同一**结果；向量落在 `harness/tests/fixtures/` 且两侧**各跑同一组断言**。
- [ ] **AC-8 不跨层 import**：静态断言 `harness/criteria/**` **不** import `harness/eval/**` ⇒ 判据面保持独立（ADR-0004 决策 4；⚠ 评测面 → 判据面的单向 import **允许且既有**，见 ADR-0008 决策 4「路径口径的唯一真源」2026-12-01 更正）。

### P1 再审计（同一 change 内）

- [ ] **AC-9 P1 触发可机判**：提供可复跑的触发判定（提交区间路径集 = 提交历史 ∪ 净差分）⇒ 命中 ① `harness/criteria/**` ② case JSON `oracle` 块 ③ 评测侧路径解析实现 时，**必须**存在 P1 记录；本 change 自身命中 ① 与 ③ ⇒ P1 必然触发（用本 change 的真实 diff 复跑该判定）。
- [ ] **AC-10 变红演练重跑**：既有 3 条 cap 用例（`cap-001` / `cap-002` / `cap-003`）的**变红演练**全部重跑并仍为红（`harness/eval/cases.py::evaluate` + `expect_red` 语义）；重跑记录落盘可查。
- [ ] **AC-11 100% 再审计 + 审计记录更新**：frame = 既有 3 条 cap 用例，**100% 再审计**（`auditor ≠ author`）⇒ 新增一轮审计记录（`harness/eval/audits/pilot-00X.json` + `.md`，沿用既有字段：`pilot` / `audited_at` / `sampling_method` / `frame_size` / `auditor` / `author_of_cases` / `judge_defect_rate` / `false_negative_rate` / `audit_coverage` / `freeze_expansion` / `findings`）。
- [ ] **AC-12 分母重算可复算**：`judge_defect_rate` / `false_negative_rate` / `audit_coverage` 用 `python3 -m harness.eval.cli audit --findings <json> --audited-total <N> --sampling-method <...>` **复算一致**，且**分母口径与抽样方法在记录里写明**（ADR-0005 指标定义要求）。

### 口径派生与不变量

- [ ] **AC-13 口径由行为派生（哨兵）**：reference 解工作区 + **只多加**一条流程工件写 ⇒ 任务层 oracle **仍判红** ⇒ 口径 = `全工作区`；断言写成可复跑用例；⚠ 哨兵**不得**用「只有流程工件、其余产物全缺」的工作区（红因须只可能是越界）。
- [ ] **AC-14 版本位不动**：`manifest_version` / `metrics_version` / `SCHEMA_VERSION` / `TRACE_VERSION` 四个版本位**不变**；`kind=eval` 字段集不变；`report.py` 的 `limitations` / `process_layer` 精确键集**不变**（不扩 schema）。
- [ ] **AC-15 全量单测**：`python3 -m unittest discover -s harness/tests -t .` 退出码 0（基线 489 ⇒ 不得回归）；新增用例覆盖 AC-3/4/5/6/7/8/13。
- [ ] **AC-16 文档与台账**：known-gaps #21 记「收缩**未激活**（门槛① 未满足）」；#22 记「触发靠 diff 路径过滤，通用触发点仍开放」；ADR-0008 关联 change 行回填本 change 名（**不改 ADR 决策**）；替代判据① 的**窄样例**状态如实登记（不得声称已落地）。

## 前置确认（architect，2026-11-30 已定案）

| 项 | 定案 | 依据 |
|---|---|---|
| 门槛① | **保留**为收缩**激活**的前置（不改挂、不删减） | ADR-0008 决策 4 门槛行（oracle 第 1 轮 BLOCKER-1 闭合后） |
| 激活 vs 实现 | **分离**：B2 只实现前置件，**不激活**；激活另行决策 | ADR-0008 决策 4 |
| 收窄口径 | 提交区间路径集 = **提交历史 ∪ 净差分**（保守并集）；baseline 缺失 ⇒ fail-closed | ADR-0008 决策 4「替代判据②的收窄口径」 |
| 路径口径 | 唯一真源 = ADR 条文 + **共享测试向量**；两侧各自实现，**判据面不得 import 评测面**（评测面 → 判据面单向允许，既有） | ADR-0008 决策 4「路径口径的唯一真源」（2026-12-01 更正） |
| P1 触发 | **diff 路径过滤**（历史 ∪ 净差分）；清单含判据实现 / case `oracle` 块 / **评测侧路径解析** | ADR-0008 决策 4「P1 再审计的触发与范围」 |
| 口径声明 | **行为派生**（哨兵），**不手填**、**不扩 schema** | ADR-0008 决策 4「求值域口径的判定方式」 |
| env 明文 key | known-gaps #17 既有风险；本 change 不涉及 | 记录，不阻塞 |

## Capabilities

**MUST**：

- MUST 把「该工件是否被 commit」的判定收窄到**该工件路径**，并对 baseline 不可得 **fail-closed**。
- MUST 用**共享测试向量**锁住判据侧与评测侧的路径解析口径一致。
- MUST 在**同一 change** 内完成 P1（变红重跑 + 100% 再审计 + 审计记录更新 + 分母重算）。
- MUST 让求值域口径**由行为派生**（哨兵），不得手填、不得扩 schema。
- MUST **不激活收缩**（求值域维持全工作区），且断言可证。

**MUST NOT**：

- MUST NOT 激活收缩（改 `only_paths` 的求值域语义）。
- MUST NOT 让 `harness/criteria/**` import `harness/eval/**`（或反向）。
- MUST NOT 动四个版本位 / `kind=eval` 字段集 / `report.py` 的精确键集。
- MUST NOT 把凭据 / case 答案写进日志或产物；不跑真模型。
- MUST NOT 把「规格承诺」写成「已落地」（落地状态按 ADR-0008 的分档登记）。

## Impact

| 面 | 影响 |
|---|---|
| 文件 | `harness/eval/projection.py`（收窄判定 + 路径解析）· `harness/criteria/oracle.py`（路径解析口径对齐，**不改求值域语义**）· `harness/tests/fixtures/`（共享向量）· `harness/tests/**` · `harness/eval/audits/pilot-00X.*` · `docs/known-gaps-and-ownership.md` · `docs/adr/ADR-0008-*.md`（**仅关联 change 行回填**） |
| 数据面 | 只读审计记录新增一轮；无运行数据面变更 |
| 版本位 | **不动**四个版本位；`kind=eval` 字段集不变；不扩 report schema |
| 安全 | 判据面不可达性不变（`harness/criteria/**` 仍不可读不可写）；不引入跨层依赖 |
| 风险 | ① 收窄口径写错 ⇒ 假红/假绿（AC-3/4/5/6 覆盖）② P1 触发与义务被当成「人记得做」⇒ AC-9 机器判定 ③ 手滑激活收缩 ⇒ AC-2/AC-13 防误激活 |
| 不触发 | `criteria_version` 不变（哈希只覆盖 case JSON 的 `oracle` 块 ⇒ 改实现不触发 ⇒ #22 仍开放）；B2 不激活 ⇒ ADR-0008 门槛① 仍不满足 |
