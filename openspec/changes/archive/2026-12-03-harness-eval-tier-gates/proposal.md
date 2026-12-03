# harness-eval-tier-gates
**优先级**: P1

> **范围**：本 change = improvement `harness-eval-tier-gates` 的 **A 段（分层门禁接线）**。
> B 段（contract 集扩量 4→10，一次 P1）已路由为独立 change，立项时平移为
> `.rddf/improvements/harness-contract-expansion.md`（用户批准人审工时为硬前置）。
> 本 proposal 的 What Changes / Acceptance **不含** B 段任何条目。

## Why

`harness-p1.md §change-2` 的三项交付物，经逐项核实后**只有第 2 项还活着**（trace 投影已由 `harness-trace` 交付、轻量档隔离已移交容器档）。第 2 项的真实缺口**不是「case 太少」，是「`tier` 不是任何执行路径的选择子」**：

- `harness/eval/cases.py:378-381` 的 `select_by_tier` 自述「本期不进任何 gate（无消费者）」——函数存在，**无人调用**；
- `harness/tests/test_cases.py` 各测试一律遍历 `case_ids()` 全集；
- `held_out` 在 `harness/` 代码内**零实现**；
- `harness/eval/audit.py:63` 算出 `freeze_expansion` 但**只有 `cli.py:202` print 与测试读它，没有任何门禁据此阻止扩量**。

⇒ ADR-0003 决策 1 的三档「运行时机」（contract 每 PR / capability 夜间 / adversarial 候选 patch）**目前是纯文档，不产生任何机械行为**。本 change 的产物就是把这句话变成可核对的东西：**让 ADR-0003 的 Verification 从 0/14 开始可勾**（闭合映射表见 improvement）。

时间敏感性：ADR-0004 的 P2 恢复**第二条件**（4 个 ISO 周中 ≥3 个不同活动周有有效夜间引用）需要**夜间门先存在且产出第一份报告**才开始计时（计时起点已写进 ADR-0004「分期」行）；4 周窗口不可压缩、不可并行 ⇒ 夜间入口在关键路径上。

两处先前判断的更正（metis 抓到、已核实，写在这里防复犯）：「CI 完全不执行 cap 用例」**错**——CI 经 `test.yml` 单测步骤实跑全部 case 的静态准入（ADR-0003:85 实质已满足，真实缺口是「选择子不是 tier」）；「无 cron 接线」**错**——`test.yml:8-10` 已有 `schedule: cron "0 2 * * *"`，但其用途是追上游变动，**不是** ADR-0005 §4 的夜间（同名冲突已由 architect 消歧于 `71cc4ad`）。

## What Changes

**In Scope**（= improvement A 段 4 项）：

- **tier 成为真实选择子**：新增门禁入口按 `select_by_tier(dir, tier)` 选集执行（⚠ 门禁只 **import 调用**，**不修改** `harness/eval/cases.py` 本身——它 = P1 前缀④，见 AC「A 不触碰 P1 触发前缀」）；PR 门选 `contract`、夜间门选 `capability`；判别必须**双向集合相等**，否则就是「调了一次、什么都没变」。
- **既有断言改形态**：`test_cases.py:39` 硬断言每条 case `tier == "contract"`、`:110-112` 断言 `select_by_tier(contract) == case_ids()` 全集 ∧ `select_by_tier(adversarial) == []` ⇒ 改为「显式 id 清单 + 按 tier 分列」的新形态。（⚠ 实核措辞：**A 内不红**——真实 4 条 case 全 `tier=contract` 且 A 不 relabel、不加真实 case；红发生在 **B 扩量日**。A 提前改形态使 B 不撞无关红。）
- **held-out 落点**（当前 `harness/` 内零实现）：放置 = design 必决项（候选与硬约束见 design.md D-1）；写集检查**按写目标**（ADR-0003:87）：枚举真实写者入口（`write_baseline` / 审计记录写入 / task-prompts 渲染 / `write_ndjson`）逐一断言其默认写集不含 held-out 根，**不得**写成 `grep`。
- **冻结消费者**：把 `audit.py:63` 已算出的 `freeze_expansion` **挂到扩量动作上**（新增 case 的门禁读最新审计帧并据此拒绝）；并交付夜间门三件仓内产物（`scripts/nightly.sh` / 窗口状态文件 / crontab 装机行**演练**——§5.1 文档行已由 `71cc4ad` 落盘）与 **P2 有效引用 checker**（ADR-0004「分期」行的可判形态）。

**Out of Scope**（路由出去，不是漏掉）：

- **B 段（扩量 4→10 + 100% 审计 + #22 双向哈希 + 跨 schema_version 强制 + baseline 迁移 + cases.py docstring 修正 + `check_exit_nonzero` 处置）** → 独立 change `harness-contract-expansion`（一次 P1；用户批人审工时为前置）。
- 既有 4 条 case 的 **tier 校正 / 改名** → architect（`harness-criteria-prompt.md:111` 登记的口径债）。
- **R7 消解**（`cap-001..003` 真跑 W1/W2 假红）→ architect（known-gaps #21）。
- **capability 层真跑多次采样**、`false_negative_rate` 有信息量分母 → 依赖容器档（`harness-container-tier-runner`）与真跑预算。
- **ADR-0002 的 10 条 Verification** → 跨仓 delegate 未获批。
- **adversarial 拆层** → ADR-0003:30：capability 正式集 < 30 条不拆（本 change 只交付「显式断言不拆 + 证据」）。
- **cron 装机事实** → 属宿主行为、仓内不可证；验收只覆盖 ①②③ 的仓内部分并**显式标注「装机未证」**。
- **不解锁对照 run**：ADR-0006 §1.4 硬门 (i) 仍未满足；本 change 与容器档无先后依赖。
- **不动 baseline / 双哈希**：A 不新增真实 case、不改 tier、不碰判据实现 ⇒ `criteria_version` / `taskset_version` 零变化，`baseline.json` 原样。

## Capabilities

- **MUST**：门禁实际执行的 case 集与 `select_by_tier(dir, tier)` 输出**双向集合相等**（PR 门 = contract 选集、夜间门 = capability 选集）；冻结消费者在「最新审计帧 `freeze_expansion = true`」时**拒绝**扩量动作；P2 引用 checker 按 ADR-0004 固定格式 `夜间引用: runs/<UTC-stamp> metrics_sha=<hex>` 机判（锚可解析 ∧ `metrics_sha` 一致 ∧ 活动周取 **committer date** ∧ 引用周不早于报告周 ∧ ≥3 不同活动周 ∧ 被引报告覆盖 ≥3 不同报告周）。
- **MUST NOT**：触碰 `P1_TRIGGER_PREFIXES` 五前缀（含 `cases.py` 的注释）；relabel 或新增真实 case；把「门存在」当「门会跑真跑」（真模型采样单列 blocked）；把装机事实写成已验判据；复制阈值数字另造第二真源（唯一真源 = ADR-0005 §4）；用 `grep` 源码替代按写目标的 held-out 检查（ADR-0003:87）。

## Impact

- **新增**：`scripts/nightly.sh`（夜间唯一入口）、门禁入口脚本（PR 门 / 夜间门 / 扩量门——落点与形态见 design.md D-2/D-4/D-5）、P2 引用 checker（纯函数，本机执行）、窗口状态文件 schema（仓内）+ 产物（运行数据区）、`harness/tests/` 新增测试族。
- **修改**：`harness/tests/test_cases.py`（断言改形态，非触发路径）、`docs/known-gaps-and-ownership.md`（新增一条：`cases.py:379` 过期自述 + 复现命令 + 修复批次 = B）、`.rddf/roadmap/README.md`（收口同步）。
- **不动**：`harness/criteria/**`、`harness/eval/cases.py`、`harness/eval/projection.py`、`harness/eval/criteria_hash.py`、`harness/eval/host_state_allowlist.json`、`baseline.json`、任何 ADR。
- **预算**：模型调用 **$0**；人审 = 本 change 无新增人审义务（B 段才有）。
- **P1**：NOT TRIGGERED（验收时 `python3 -m harness.eval.cli p1-trigger` 机械复核，见 AC）。

## Acceptance

**A（零 P1）**

- [ ] **双向集合相等**：fixture `cases_dir` 含 `tier=contract` 与 `tier=capability` 各一条 ⇒ PR 门选集 **==** {contract 那条} 且**排除** capability 那条；夜间门选集 **==** {capability 那条}；并断言「PR 门实际执行的 case 集 == `select_by_tier(contract)`」（集合相等，不是「跑了些什么」）。
- [ ] **防退化**：新增一条 `tier=capability` 的 fixture case 后，PR 门**不得**执行它 —— 构造该样例 ⇒ 断言它被排除（明天有人加 capability case 时，「恒全执行」的退化会被打红）。
- [ ] **PR 门空转判红**：PR 门四元组 `executed == 0` ⇒ 判红（**复用** `run_unit_tests.py` 既有纪律，不新造口径）。
- [ ] **A 不触碰 P1 触发前缀（可机判）**：change A 的提交区间路径集与 `P1_TRIGGER_PREFIXES` 五前缀**零交集**；验收判据 = `python3 -m harness.eval.cli p1-trigger` ⇒ NOT TRIGGERED（该命令即本 AC 的红样例——实现若顺手改了 `cases.py`，验收当场判红）。A 交付后 `cases.py:379` 的「本期不进任何 gate（无消费者）」即**已登记的过期自述**：known-gaps 新增一条（事实 + 可复现命令 + 修复批次 = B 的 P1 同批）⇒ **留不符自述而不登记 = 未交付**。
- [ ] **held-out 按写目标可证**：枚举的真实写者入口（`write_baseline` / 审计写入 / prompt 渲染 / `write_ndjson`）默认写集**均不含** held-out 根；测试**不得**以 grep 源码为判据（ADR-0003:87）。
- [ ] **冻结消费者真起作用**：构造「最新审计帧 `freeze_expansion = true`」⇒ 新增 case 的门禁**拒绝**；边界算术：frame=10 时 1 条缺陷 = 10% **不越阈**、2 条 = 20% 越阈（阈值唯一真源 ADR-0005 §4）。
- [ ] **夜间门的无模型可证形态**：夜间任务按 `tier=capability` 选集、执行**静态准入套件**（reference / alt / mutation / no-op / **case 定义不可达**；⚠ 不用「sentinel」一词——本仓该术语指求值域哨兵族 `test_eval_domain_sentinel.py` 等，2026-12-03 critic 后更正）、产出四元组与 `judge_defect_rate` 分母；「真模型多次采样」**单列为 blocked**，不得用「门存在」冒充「门会跑真跑」。
- [ ] **夜间入口的行为判据**（`ADR-0005` §4 ①）：同一**固定快照**两次运行产出**字节一致**（复用既有 `determinism.json` 机制）；无 `opencode.db` 时**非零退出 + 写「无数据」标记** ⇒ 空报告不得算通过。
- [ ] **空选集语义可断言**（`ADR-0003` 决策 1）：fixture 中 capability 成员 = 0 ⇒ 夜间产物含 `capability_set_size: 0` **+「未武装」标记**；既不得判红，**亦不得判绿**。
- [ ] **窗口状态文件可复算**（`ADR-0005` §4 ②）：喂两个 fixture 窗口 ⇒「较上一窗口 Top 3 退化」产出确定结果；schema 在仓内、产物落运行数据区。
- [ ] **P2 引用 checker 五样例**（`ADR-0004:12` 新机制）：① 有效引用；② 锚（`runs/<UTC戳>/run-manifest.json`）**不存在**；③ `metrics_sha` 与引用**不符**；④ **同一份报告被引三次凑满三周** ⇒ 必须判**不满足**；⑤ 引用进入周**早于**报告生成周 ⇒ 判无效。
- [ ] **日期源分叉样例**：构造 author date 与 committer date 跨周不一致的提交 ⇒ checker 一律按 **committer date** 判定（两种取值各验一次）。同时承认诚实限定：机判挡的是**声明式自证**，**不挡**蓄意伪造历史。
- [ ] **crontab 文档照抄可跑**：架构 §5.1 的装机行**逐字演练**一次（含日志重定向路径存在性）；解释器必须是 `bash` —— 本仓文档曾写 `python3 scripts/nightly.sh`（critic 抓出，已修），此 AC 就是它的回归保护。

> B 段 AC（8 条：准入八条 / 反自我证明 / 哨兵全称 / P1 同批 / #22 双向哈希 / 跨 schema_version / 诚实条款 / ADR 勾选映射）随 B 立项，见 improvement `harness-eval-tier-gates.md` §B 与其「ADR-0003 Verification 闭合映射」表。
