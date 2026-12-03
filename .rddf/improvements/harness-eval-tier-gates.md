---
优先级: P1
来源: "harness-p1.md §change-2 交付物 2 + ADR-0003 决策 1/3/4/6 与 Verification（现 0/14 已勾）+ ADR-0004 决策 P2 恢复条件 + roadmap G 项（P1 搭车清理）+ known-gaps #21(R7)/#22"
阶段: phase-2
分类: harness
类型: feature
状态: A 已获用户批准进 rdd-builder P0（2026-12-03）；B pending（待批人审工时，立项时平移为独立 improvement）
---

**优先级**: P1 | **来源**: ADR-0003 / ADR-0004 / harness-p1 §change-2 / roadmap G 项 / known-gaps #21 #22 | **阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/adr/ADR-0003-eval-tiers-and-oracle-admission.md` 决策 1/3/4/6；`ADR-0004` 的 P2 恢复条件；`ADR-0008` 决策 4（P1 义务与跨边界不可比）
**关联**: 承接 `backlog: harness-p1`（change-2：E 层主体）；与 `harness-container-tier-runner` 并行但**不依赖其实现**

## Why

`harness-p1.md §change-2` 的三项交付物，经逐项核实后**只有第 2 项还活着**：

| 交付物 | 现状（已核） | 结论 |
|---|---|---|
| 1 trace 投影 | 已由 change `harness-trace`（2026-11-28 归档）交付：`harness/trace.py` 有 `split_units:76` / `project:200` / `count_torn_lines:316` / `completeness:329` / `scrub:289`，`TRACE_VERSION = 2`；且 ADR-0002 的「±2% 抽样一致」被**更强的等价判据**（同 DB 逐字段相等，`harness-trace.md:62`）替代 | **不属于本 change**；其 ADR-0002 的 10 条 Verification 阻塞在跨仓 delegate（获批记录不存在） |
| 2 contract / adversarial 两档任务集 | 4 条 case 全 `tier=contract`、mutation 3/3/2/6 = 14 条（adversarial 按 ADR-0003:30 不拆 ✓）；但 ⚠ **`tier` 不是任何执行路径的选择子**：`cases.py:378-381` 的 `select_by_tier` 自述「本期不进任何 gate（无消费者）」，`test_cases.py` 各测试一律遍历 `case_ids()` 全集；`held_out` 在 `harness/` 代码里**零实现**；`audit.py:63` 算出 `freeze_expansion` 但**只有 print(`cli.py:202`) 与测试读它，没有任何门禁据此阻止扩量** | **本 improvement 的主体** |
| 3 轻量档隔离 | 已按用户 2026-12-02 裁定移交容器档（ADR-0006 §2 容器档 = 当前档；known-gaps #23 解封路径 = 容器档；improvement `harness-container-tier-runner` 已建） | **移出本 change** |

⇒ ADR-0003 决策 1 的三档「运行时机」（contract 每 PR / capability 夜间 / adversarial 候选 patch）**目前是纯文档，不产生任何机械行为**。本 change 的产物就是把这句话变成可核对的东西：**让 ADR-0003 的 Verification 从 0/14 开始可勾**。

### 两处先前判断的更正（metis 抓到，已自行核实，写在这里防复犯）

- ⚠ **「CI 完全不执行 cap 用例」是错的**。CI 经 `test.yml:128` 跑 `run_unit_tests.py`，而 `harness/tests/test_cases.py` 对**全部 4 条 case** 实跑：`test_reference_solution_passes:64` / `test_alternative_solution_passes:72` / `test_every_mutation_turns_oracle_red:80` / `test_oracle_is_not_vacuous_without_any_action:98` / `test_case_definition_is_unreachable_from_solver_workspace:105` —— 无模型、无网络、逐 case fixture 重放 + oracle 求值。⇒ **ADR-0003:85 实质已满足**；若照原措辞写 AC，第一天就平凡通过 = 恒真 AC。真实缺口是「**选择子不是 tier**」。
- ⚠ **「无 cron 接线」是错的**。`.github/workflows/test.yml:8-10` 已有 `schedule: cron "0 2 * * *"`（nightly，用途 = 追上游 rdd-workflow 变动，跑同一套测试）；而架构 §5.1（`agent-harness-and-rsi.md:94`）与 ADR-0005:94 明写「夜间 = **本机 cron，非 GitHub Actions**」⇒ 夜间门的形态是个**未决设计点**，且若选 CI schedule 就与架构字面冲突（architect 面）。

## 范围与切分（含被否决方案的价格）

**本 improvement = 两个 change**：

- **change A｜分层门禁接线（不新增 case）**：tier 成为真实选择子 + 既有断言改形态 + held-out 结构 + 冻结消费者挂到扩量动作。
- **change B｜contract 集扩量 4 → 10 + 静态准入 + 100% 审计**：⚠ **必然触发 P1**（`p1-trigger --paths "harness/criteria/cases/cap-005.json,harness/criteria/task-prompts/cap-005.md,…"` 实测 **TRIGGERED**，命中 `commit_paths.py:27-33` 前缀①）。

**被比较过的替代切法（记在此，不重议）**：α =「接线 + relabel + 死代码 + #22 + 跨版本强制」一次 P1；β =「扩量 4→10 + held-out」再一次 P1。代价 = 多付一次 4 条全审（pilot-008 规模）；收益 = 机械面不被扩量的**中途冻结风险**绑架（见「边界与算术」）。**选定的折中**：A 先做且刻意**不碰 P1 触发路径**（新 gate 脚本 / `harness/tests/**` / `tests/scripts/**` / `.github/workflows/**` 都不在触发清单内）⇒ **A 是零 P1 的**；B 承载唯一一次 P1，并把 roadmap G 项挂着的搭车清理**并入 B**（#22 动 `criteria_hash.py` = 前缀⑥、删 `check_exit_nonzero` = 前缀①、`HARNESS_LEASE_ARTIFACTS` = 前缀③）⇒ 全 improvement 只付**一次** P1。

## 明确不做（路由出去，不是漏掉）

| 项 | 为什么不做 | 路由 |
|---|---|---|
| **既有 4 条 case 的 tier 校正 / 改名** | `harness-criteria-prompt.md:111` 已把此事登记为「**已知口径债**（architect 决定是否改名 / 改元数据）」，且该句写明「按准入它们**只能是 contract**」⇒ 本 change 处置别人名下的债 = 越权 | **architect** |
| capability 层的**真跑多次采样** | 需真跑形态 + 预算；容器档未批 ⇒ 只能建门、不能承诺门会跑真模型 | 依赖 `harness-container-tier-runner` |
| R7（`cap-001..003` 真跑 W1/W2 因宿主合法写 `.rddf/state/*.json` 假红） | 消解需扩豁免面 = 新的口径决策 | **architect**（known-gaps #21） |
| ADR-0002 的 10 条 Verification | 依赖跨仓 delegate 获批，而获批记录不存在（ADR-0002:98 自身即未满足） | 跨仓，需单独获批 |
| `false_negative_rate` 的有信息量分母 | 需**独立 solver 尝试**（pilot-008 的 `denominator` 字段自述「0 次 ⇒ 无信息量」，审计员复跑不算） | 依赖真跑 |
| adversarial 拆层 | ADR-0003:30：capability 正式集 < 30 条不拆 ⇒ 本 change **只交付「显式断言不拆 + 证据」**，不碰候选 patch 门（属 P2 提案面，ADR-0005:62） | 后续 |

## What Changes

### A. 分层门禁接线（零 P1）

1. **tier 成为真实选择子**：新增门禁入口按 `select_by_tier(dir, tier)` 选集执行（⚠ 门禁只 **import 调用**，**不修改** `harness/eval/cases.py` 本身——它 = P1 前缀④，见 AC「A 不触碰 P1 触发前缀」）；PR 门选 `contract`、夜间门选 `capability`；⚠ 判别必须**双向集合相等**（见 AC），否则就是「调了一次、什么都没变」。
2. **既有断言改形态**（⚠ 2026-12-03 实核更正措辞：**A 内不红**——真实 4 条 case 全 `tier=contract` 且 A 不 relabel、不加真实 case ⇒ `:39` 与 `:110-112` 在 A 交付后仍绿；红发生在 **B 扩量日**，M6 原文即「会被 relabel/扩量打破」。A 仍须提前改形态，使 B 新增 case 不撞无关红）：`test_cases.py:39` 硬断言每条 case `tier == "contract"`、`:110-112` 断言 `select_by_tier(contract) == case_ids()` 全集 ∧ `select_by_tier(adversarial) == []` ⇒ 改为「显式 id 清单 + 按 tier 分列」的新形态。
3. **held-out 落点**（当前 `harness/` 内零实现）：先定放置再写 AC —— 候选：git 内目录（⚠ 对 RSI 提案回路可见，须论证不违背 ADR-0003 决策 5/6）vs `datasets/`（`runtime:` scope、不入 git；⚠ 入 git 的审计记录会泄露 held-out case 的存在与内容）。写集检查**按写目标**（ADR-0003:87）：枚举真实写者入口（`write_baseline` / 审计记录写入 / task-prompts 渲染 / `write_ndjson`）逐一断言其默认写集不含 held-out 根，**不得**写成 `grep`。
4. **冻结消费者**：把 `audit.py:63` 已算出的 `freeze_expansion` **挂到扩量动作上**（新增 case 的门禁读最新审计帧）；⚠ 现状是「只算不消费」——`cli.py:202` 打印 + 测试断言，没有任何 gate 据它阻止扩量。

### B. contract 集扩量（一次 P1，含搭车清理）

> ⚠ **B 的立项路由（2026-12-03，用户批准 R1）**：**已独立起草**。独立 improvement = `.rddf/improvements/harness-contract-expansion.md`（含 metis gap 分析 + 全部 B 段 AC / design 必决项）；用户批准人审工时为硬前置。change A 的 proposal **不含**本节的任何条目。⚠ B 不自动立项 —— 须按必决项 4（人审工时上限）实算后再定批次。

5. **4 → 10 条**（静态可交付部分）：每条走 ADR-0003 决策 3 的准入八条 —— 隔离 fixture 可重放 / 机械 oracle / **reference 通过** / **替代正确解通过** / 变红演练且每次变更后重跑 / 每 trial 干净环境（运行时部分 blocked，见下）/ case 对 solver 不可达（现成 `cases.assert_unreachable:367`）/ 审计记录。
6. **100% 审计 + 独立性机判**：`auditor ≠ author` 须有**可机判**证据（审计会话 id ≠ 作者会话 id + 报告声明交叉审局限）；⚠ `audit.py::validate_evidence` 只校验 `evidence_mode=executed` ⟺ `reproduce.log` 存在 + exit 0 + sha256，**不校验会话独立性** ⇒ 名字字符串不同不算数。
7. **P1 搭车清理**（roadmap G 项既定策略「搭下一个本就要付 P1 的真实判据 change」）：`criteria/oracle.py::check_exit_nonzero` 处置；known-gaps #22（⚠ **不是加一个 key**：`criteria_hash.py:54-60` 的 `_collect` 只读 case JSON ⇒ 纳入实现哈希需新增按文件内容收集的路径 + **双向**测试「改 fixture .py 一字节 ⇒ `criteria_version` 变」/「改 case 无关键 ⇒ 不变」+ 声明 `criteria_version` 口径变更后历史值是否可比）；跨 `schema_version` 配对自动拒绝从文档约束变机械强制；`HARNESS_LEASE_ARTIFACTS` 的「留作过渡兼容」解除**属 ADR 面** ⇒ 只登记，不在本 change 解除。
8. **baseline 迁移**：`tier ∈ TASKSET_KEYS`（`criteria_hash.py:25-26`）⇒ 扩量改 `taskset_version` ⇒ `baseline.json` 双哈希必然 stale ⇒ 走 `write_baseline` 现场重算（`:98` 缺省即现场重算）+ 人审 `review_ref`（既有机制，pilot-008 走过）。⚠ **一次 change 内若同时 relabel 会两次跳变** ⇒ `cross_boundary` 文本须同时点名（ADR-0008:146）。

## Acceptance

**A（零 P1）**

- [ ] **双向集合相等**：fixture `cases_dir` 含 `tier=contract` 与 `tier=capability` 各一条 ⇒ PR 门选集 **==** {contract 那条} 且**排除** capability 那条；夜间门选集 **==** {capability 那条}；并断言「PR 门实际执行的 case 集 == `select_by_tier(contract)`」（集合相等，不是「跑了些什么」）。
- [ ] **防退化**：新增一条 `tier=capability` 的 fixture case 后，PR 门**不得**执行它 —— 构造该样例 ⇒ 断言它被排除（明天有人加 capability case 时，「恒全执行」的退化会被打红）。
- [ ] **PR 门空转判红**：PR 门四元组 `executed == 0` ⇒ 判红（**复用** `run_unit_tests.py` 既有纪律，不新造口径）。
- [ ] **A 不触碰 P1 触发前缀（可机判）**：change A 的提交区间路径集与 `P1_TRIGGER_PREFIXES` 五前缀**零交集**；验收判据 = `python3 -m harness.eval.cli p1-trigger` ⇒ NOT TRIGGERED（该命令即本 AC 的红样例——实现若顺手改了 `cases.py`，验收当场判红）。原「docstring 与实现一致」AC **改期至 B**（用户 2026-12-03 R1 批准）：`select_by_tier` 位于 `harness/eval/cases.py:378` = 整文件前缀④，ADR-0008:145 明文「连注释错字也触发全量 P1——刻意粗糙」⇒ 原措辞与「A 零 P1」自相矛盾（2026-12-03 builder 实读核实）。A 交付后 `cases.py:379` 的「本期不进任何 gate（无消费者）」即**已登记的过期自述**：known-gaps 新增一条（事实 + 可复现命令 + 修复批次 = B 的 P1 同批）⇒ **留不符自述而不登记 = 未交付**。
- [ ] **held-out 按写目标可证**：枚举的真实写者入口（`write_baseline` / 审计写入 / prompt 渲染 / `write_ndjson`）默认写集**均不含** held-out 根；测试**不得**以 grep 源码为判据（ADR-0003:87）。
- [ ] **冻结消费者真起作用**：构造「最新审计帧 `freeze_expansion = true`」⇒ 新增 case 的门禁**拒绝**；边界算术：frame=10 时 1 条缺陷 = 10% **不越阈**、2 条 = 20% 越阈（阈值唯一真源 ADR-0005 §4）。
- [ ] **夜间门的无模型可证形态**：AC = 夜间任务按 `tier=capability` 选集、执行**静态准入套件**（reference / alt / mutation / no-op / **case 定义不可达**）；⚠ 「真模型多次采样」**单列为 blocked**，不得用「门存在」冒充「门会跑真跑」。⚠ 不用「sentinel」一词 —— 本仓该术语指求值域哨兵族（critic R1 后 proposal 已更正，2026-12-03 同步此处）。
- [ ] **夜间入口的行为判据**（`ADR-0005` §4 ①）：同一**固定快照**两次运行产出**字节一致**（复用既有 `determinism.json` 机制）；无 `opencode.db` 时**非零退出 + 写「无数据」标记** ⇒ 空报告不得算通过。
- [ ] **空选集语义可断言**（`ADR-0003` 决策 1）：fixture 中 capability 成员 = 0 ⇒ 夜间产物含 `capability_set_size: 0` **+「未武装」标记**；⚠ 既不得判红，**亦不得判绿**。
- [ ] **窗口状态文件可复算**（`ADR-0005` §4 ②）：喂两个 fixture 窗口 ⇒「较上一窗口 Top 3 退化」产出确定结果；schema 在仓内、产物落运行数据区。
- [ ] **P2 引用 checker 五样例**（`ADR-0004:12` 新机制）：① 有效引用；② 锚（`runs/<UTC戳>/run-manifest.json`）**不存在**；③ `metrics_sha` 与引用**不符**；④ **同一份报告被引三次凑满三周** ⇒ 必须判**不满足**；⑤ 引用进入周**早于**报告生成周 ⇒ 判无效。
- [ ] **日期源分叉样例**：构造 author date 与 committer date 跨周不一致的提交 ⇒ checker 一律按 **committer date** 判定（两种取值各验一次）。⚠ 同时承认诚实限定：机判挡的是**声明式自证**，**不挡**蓄意伪造历史。
- [ ] **crontab 文档照抄可跑**：架构 §5.1 的装机行**逐字演练**一次（含日志重定向路径存在性）；⚠ 解释器必须是 `bash` —— 本仓文档曾写 `python3 scripts/nightly.sh`（critic 抓出，已修），此 AC 就是它的回归保护。

**B（一次 P1）**

- [ ] 每条新 case：reference 通过 ∧ 替代正确解通过 ∧ ≥1 变红演练 ∧ 变更后重跑记录 ∧ case 定义对 solver 不可达（路径探针）∧ 审计记录含可机判的独立性证据。
- [ ] **反自我证明**：审计记录须回答「解的独立性证据是什么」；⚠ 判别签名 —— reference 写集与 oracle 检查路径 **1:1 重合**、alternative 与 reference 仅动作顺序不同 ⇒ 命中即判缺陷（`harness-criteria-prompt.md:28` 已登记该局限）。
- [ ] **哨兵全称覆盖不破**：`test_eval_domain_sentinel.py:79/92` 对**每个** case × 每臂断言谓词等价 ⇒ 新 case 的 `stage_artifact_paths` 取值分布是**显式决策**（全 false ⇒ 收缩仍只有 cap-004 单点适用；有 true ⇒ 连带 ADR-0008:147 的声明集完整性 + 三子项归一）。
- [ ] **P1 同批交付**：既有 case 变红重跑 + 100% 独立再审计 + `judge_defect_rate` 分母重算 + 审计记录入库；抽样框沿用 pilot-005/006/008 的口径（**与 pilot-001 的 7 条存量 CS 欠账不合并**），否则分母口径漂移。
- [ ] **#22 双向哈希测试**（见 What Changes 7）+ `criteria_version` 跨边界处置写明。
- [ ] **跨 `schema_version` 配对**：自动拒绝**或**继续留 backlog —— ⚠ 不得只改文档措辞冒充机械强制。
- [ ] **诚实条款**：`false_negative_rate` 分母若仍为 0 ⇒ 报告与验收报告须保留 pilot-008 `denominator` 字段的**文字**（「0 次独立 solver 尝试 ⇒ 无信息量」），**不得**只写 `0.0` 让人误读为已覆盖。
- [ ] **ADR 勾选映射**：见下表，逐条给「本 change 可勾 / 仍 blocked」，验收报告按此勾。

## ADR-0003 Verification 闭合映射（本 change 的目标产物）

| 行 | 判据 | 本 improvement |
|---|---|---|
| :82 :83 :84 | 每条有 oracle + 变红记录 / 有 reference 且通过 / ≥1 替代正确解通过 | A 已对既有 4 条成立；B 对新 6 条成立 ⇒ **可勾** |
| :85 | contract 层在无模型无网络 CI 可全部执行 | 实质已满足（`test.yml:128` + `test_cases.py`）；A 使其**按 tier 显式** ⇒ **可勾** |
| :86 | gate 输出四元组；全 skip ⇒ 判红 | 已有纪律，A 复用 ⇒ **可勾** |
| :87 | held-out 不在任何自动化写集（按写目标） | A 交付 ⇒ **可勾** |
| :88 | 对 **5 条**用例删除受约束要素 ⇒ 变红 | ⚠ 现 4 条 ⇒ **不可满足**；B 扩到 10 后 **可勾**（扩量的独立锚点，与「跨过 :93 方向性门槛」无关） |
| :89 :90 | 每 trial 干净环境 / case 对 solver 不可达（路径探针） | :90 静态侧可勾（`assert_unreachable`）；:89 的运行时部分 **blocked**（依赖真跑形态 = 容器档） |
| :91 :92 | 新增用例 100% 审计 `auditor ≠ author` / 缺陷率 >10% 冻结扩量 | B 交付 :91；:92 由 A 的冻结消费者 + B 的 frame=10 闭合 ⇒ **可勾** |
| :93 | 目标类 <10 条 ⇒ 只标方向性 | ⚠ 扩到 10 **不等于**可进合并依据：决策 7（:48）口径是分辨率 >5pp 仍只方向性，10 条时单次翻转 = 10pp > 5pp ⇒ **仍方向性**（本 improvement 不得暗示到 10 条就能进合并） |
| :94 :95 | 无「读模型自然语言」作唯一 oracle / 两率带分母与抽样方法 | 既有实现 + B 的分母重算 ⇒ **可勾**（:95 的 `false_negative_rate` 带「无信息量」文字声明） |

## design 必决项（逐条要有答案与理由）

1. ~~夜间门形态~~ ✅ **已由 architect 定案（2026-12-03，`ADR-0005` §4 + 架构 §5.1，提交 `71cc4ad`）**：**保留「夜间 = 本机 cron（非 Actions）」原句不动**，其后新增「夜间的仓内可证形态」三件产物 —— ① 确定入口 `scripts/nightly.sh`（判据是**行为**：固定快照两次运行字节一致；无 `opencode.db` 时**非零退出 + 写「无数据」标记**，不得产出空报告冒充绿）；② **窗口状态文件**（落 `~/.local/share/rddf-harness/`，schema 定义在仓内）⇒ 使 ADR-0005 Verification「较上一窗口 Top 3 退化」第一次可勾（此前 `metrics.py:316` 的 `window` 只是数据窗口、全仓 Top 3 零实现）；③ crontab 行文档化于架构 §5.1，⚠ **cron 装机属宿主行为、仓内不可证 ⇒ 验收必须显式标注「未证」**。同名冲突已消歧（`test.yml:9` 自称 Nightly 的 schedule 不是本 ADR 的夜间，**不得互相引证**）。第二问也已定：**capability case 的静态检查留 PR**（新句「静态准入套件的执行位置」）⇒ 本 change 的 AC 不得把静态套件挪到夜间。
   - ⚠ 仍开放的**实现层**细节（不需 architect）：入口的退出码契约、窗口状态文件的字段与滚动策略、日志重定向路径的存在性前置。
2. **held-out 放置**（⚠ 仍未决，A 的 AC 依赖它）：git 内（对 RSI 提案回路可见 ⇒ 须论证不违背 ADR-0003 决策 5/6）vs `datasets/`（`runtime:` scope、不入 git ⇒ 须解「入 git 的审计记录泄露 held-out case 的存在与内容」）；含「审计记录允许出现哪些字段」的定义。写集检查**按写目标**（`:87`）：枚举真实写者入口逐一断言，**不得**写成 grep。⚠ **新增硬约束（2026-12-03 builder 实核）**：放置根**不得**落 `harness/criteria/**`（= P1 前缀①，目录内**新建文件**即触发，与 A 零 P1 冲突）；候选实际收敛为「git 内**其它**目录」vs `datasets/`（runtime 区、不入 git）。
3. ~~R7 × 分层的耦合~~ ✅ **已由 architect 定案（2026-12-03，`ADR-0003` 决策 1 与决策 6）**：**配对是测量维度、tier 是调度维度，二者正交**（原句读作**目标态** = capability ≥30 且 R7 消解后），⇒ 本 change **不 relabel 任何 case**、配对成员由 run 配置表达、**本期不新增元数据键**。P2 分子的成员定义已钉死：`tier=capability` ∧ 通过准入八条 ∧ **不在 known-gaps「真跑不可用」登记内** ⇒ **relabel 不构成员资格，缺口消解才构成**；R7 消解是任何 relabel 的**前置**（`ADR-0004:12` 只引用该定义）。⇒ 本 improvement 的「分层」不再与 R7 互相阻塞。
   - ⚠ 仍开放：新 case 的 `stage_artifacts` 取值分布（全 false ⇒ 求值域收缩仍只有 cap-004 单点适用；有 true ⇒ 连带声明集完整性 + 三子项归一 + 哨兵全称覆盖）。
4. **扩量的人审工时上限**（⚠ 仍需用户批）：ADR-0003 决策 7 与 ADR-0008 决策 7 明写「配对子集使**审计预算翻倍**，试点规模须按审计工时反推，**不得**按凑数倒推」⇒ 实算口径是「**10 条全审** + 每条双向哈希/哨兵/独立性检查」，**不是** 6 条新增。
5. **中途冻结剧本**（⚠ 未决则 B 有中途无合法退出的风险）：pilot-006 有先例（首审判出 cap-004「过窄」⇒ 作废重审 pilot-007）⇒ 若 6 条新 case 审出 ≥2 条缺陷 ⇒ frame=10 时 `freeze_expansion` 为 true ⇒ **扩量在 change 中途被冻结**。须预写：已接线的 A 是否先合、B 如何切片退出。⚠ 配套要求（2026-12-03 新增）：`audit.py:63` 的 `freeze_expansion` 此前**只算不消费**（只有 `cli.py:202` print 与测试读取）⇒ A 必须把它**挂到扩量动作**上。

## 预算与人审

- 模型调用 **$0**（A、B 均不跑真模型；B 的静态准入与哨兵全在单测内）。
- **人审是主要成本**：10 条 × 准入八条 + 100% 审计（`auditor ≠ author`，须独立会话）+ baseline 人审 `review_ref` + P1 的既有 case 再审计 ⇒ 需按必决项 4 实算后再定 B 的批次，**不得**先承诺 10 条。
- P1 触发实算：A ⇒ **NOT TRIGGERED**（前提 = AC「A 不触碰 P1 触发前缀」的修订版；原措辞「改 docstring」会要求改 `cases.py` = 前缀④，与零 P1 矛盾 ⇒ 该修正已移 B 同批，用户 2026-12-03 R1 批准）；B ⇒ **TRIGGERED**（前缀①，做 #22 再命中⑥）。A 验收时以 `python3 -m harness.eval.cli p1-trigger` 机械复核。

## 推迟与 blocked

- capability 真跑采样、`false_negative_rate` 有信息量分母、R7 消解、`HARNESS_LEASE_ARTIFACTS` 解除、tier 语义校正/改名、ADR-0002 的 10 条（跨仓）—— 逐条路由见「明确不做」表。
- **本 change 不解锁对照 run**：ADR-0006 §1.4 硬门 (i) 仍未满足 ⇒ 与 `harness-container-tier-runner` 无先后依赖（A 可即刻做；B 的静态准入也不依赖真跑）。

## metis 结论（1 轮，2026-12-03；输出为**材料**，不是判定）

metis 提出 4 隐藏意图 / 7 歧义 / 7 slop 风险 / 8 缺失判据 / 9 边界情况 + 10 条建议。**逐条处置**（含我认错的两处）：

| # | 内容 | 处置 |
|---|---|---|
| M1 | 真实时机动机没写出口：立项靠的是「P2 分子恒 0 / 配对子集分层矛盾 / 处置 architect 名下口径债」，不是「change-2 还剩东西」（按字面交付物 2 已近完成） | **采纳**：Why 改为「让分层产生机械行为」+ 单列「明确不做（路由）」表；口径债路由 architect，不代决定 |
| M2 | 「CI 完全不执行 cap 用例」「无 cron」两处是**事实错误**，会产出恒真 AC；:85 实质已满足 | **认错并核实**：`test_cases.py:64/72/80/98/105/116` 经 `test.yml:128` 全部实跑；`test.yml:8-10` 确有 `cron 0 2 * * *` ⇒ 两处措辞已改写，缺口重述为「选择子不是 tier」+「真跑时机不存在」 |
| M3 | 「接线」必然触发 P1 不成立：消费侧接线可完全不碰触发路径 | **采纳**：A 显式声明零 P1（新 gate 脚本 / `harness/tests/**` / `tests/scripts/**` / `.github/workflows/**` 不在前缀清单）；P1 由 B 独自承担 |
| M4 | 打包收益不只是审计工时，还省一轮 baseline 人审；但要用「激励设计」而非「工程判断」的措辞，并给出反面 | **采纳**：写明 P1 按 change 区间计 ⇒ 捆绑是激励结果；替代切法 α/β 的价格写进正文；中途冻结剧本列必决项 5 |
| M5 | 「扩到 10 跨过方向性门槛」只对了字面（决策 7 分辨率口径下 10 条仍方向性） | **采纳**：:93 行写明「不等于可进合并依据」；扩量的独立锚点改引 :88（≥5 条才可满足）与 :92（frame=10） |
| M6 | day-1 必红未提：`test_cases.py:39` 与 `:110-112` 的断言会被 relabel/新增打破 | **采纳**：写进 What Changes A-2 与 AC；并核实两行的断言内容属实 |
| M7 | tier 在 `TASKSET_KEYS` ⇒ 改 tier 即改 `taskset_version`，一次 change 可能两次跳变 | **采纳**：升格为 AC（baseline 迁移 + `cross_boundary` 点名两次）；已核 `criteria_hash.py:25-26` 含 `tier` |
| M8 | 哨兵全称量化会罩住每条新 case（连带 `stage_artifact_paths` 完整性与三子项） | **采纳**：新增 AC；「新 case 的 `stage_artifacts` 取值分布」列必决项（全 false ⇒ 收缩仍单点；有 true ⇒ 连带全部义务） |
| M9 | 「接线」做成「调一次断言非空」；夜间门做成「同一静态套件换 schedule 再跑」 | **采纳**：AC 用**双向集合相等** + 防退化样例（新增 capability case 必须被 PR 门排除）+ 夜间门明写「静态可证 / 真跑 blocked」 |
| M10 | 准入八条退化为 JSON 字段填充（reference 从 oracle 反推 = 自我证明） | **采纳**：AC 写死判别签名（1:1 重合 / 仅顺序不同 ⇒ 判缺陷），并要求审计记录回答「解的独立性证据」 |
| M11 | 审计自证（同会话既写 case 又写 pilot；`validate_evidence` 不校验会话独立性） | **采纳**：AC 要求机判独立性证据（会话 id 不同 + 局限声明），不接受名字字符串不同 |
| M12 | held-out 检查会被做成 grep（ADR-0003:87 明令「按写目标检查，而非 grep 脚本」） | **采纳**：AC 写死「枚举真实写者入口逐一断言」；放置问题列必决项 2 |
| M13 | #22 会被做成「加一个 key」，而 `_collect` 只读 case JSON | **采纳**：What Changes 7 写实（新增按文件内容收集的路径 + 双向测试 + 跨边界声明） |
| M14 | 冻结「有断言」会做成报告字段而非门禁（与 `select_by_tier` 今天的「无消费者」同构） | **采纳**：核实成立 —— `audit.py:63` 计算、`cli.py:202` 打印、测试断言，**无门禁消费者** ⇒ A-4 把判定挂到扩量动作 + 边界算术测试 |
| M15 | 「审计额度 revision_count 上限 3」全仓查无出处 | **采纳**：该机制名我不该写进设计约束 ⇒ 已从草稿删除（本文件不含该措辞） |
| M16 | 名称盖不住实际范围 | **部分采纳**：因 M1/口径债路由，capability 层归属未定 ⇒ 名称**不取** `capability-buildout`（不预设 architect 结论），改用 `harness-eval-tier-gates`；范围覆盖度靠「明确不做」表补 |
| M17 | 现在该不该立 | **采纳其结论**：立，但 AC 分层为「静态可交付 / 真跑 blocked」；并采纳其硬理由 —— ADR-0004 的 P2 恢复**第二条件**（连续 4 周中 ≥3 周有夜间报告被引用）需要夜间门**先存在**才开始计时，它在关键路径上且目前无人开工 |
