# ADR-0005: 度量、CI gate 与版本 pin

| 字段 | 值 |
|---|---|
| Status | Proposed |
| Date | 2026-11-19 |
| Author | architect |
| 审稿报告 | `.rddf/reviews/harness-adr-review.md`（oracle + metis → critic；BLOCKER 已闭合）；**2026-12-03 夜间的仓内可证形态**：`.rddf/reviews/adr-2026-12-03-nightly-gate-and-tier-orthogonality-review.md`（与 ADR-0003 / ADR-0004 同一 patch set，共用一轮 oracle + 一轮 critic）；**2026-12-04 change B 更正债 #28**：`.rddf/reviews/adr-2026-12-04-change-b-stale-correction-review.md`（oracle 1 轮 + critic 1 轮） |
| 外部依据 | `docs/research/01-harness-and-eval-engineering.md`（统计与成本口径）、`docs/research/03-safety-permission-and-eval-integrity.md`（判据缺陷与作弊） |
| 后审补写 | 2026-11-20：P0 实测回写「未知率 / 错误类别分布 / 执行失败率」三条指标（未经 critic 复审，理由与证据见 `docs/research/08-p0-findings-and-writeback.md`） |
| Parent | ADR-0001 |
| 关联 change | `backlog: harness-p0`（指标定义与 manifest，**未立项**）；`openspec/changes/archive/2026-11-27-harness-p1/`（change-1：§1 判据缺陷率 / 假阴性率口径、§3 `kind=eval` 14 字段）；`backlog: harness-criteria-prompt`（gate 四元组与夜间，**待立项**）；**B3（2026-11-30）** → `openspec/changes/harness-cost-coverage/`（成本覆盖率哨兵化 + `partial` 替代控制）；**2026-12-04 更正** → `openspec/changes/archive/2026-12-03-harness-contract-expansion/`（change B：§1 处置口径扩充 + §3 `criteria_version` 口径回填） |
| AC 映射 | change-1（`openspec/changes/archive/2026-11-27-harness-p1/`）的 **AC-13**（`kind=eval` manifest 14 字段 ⇒ 覆盖 §3 字段表与四元组回滚集）· **AC-15/AC-16**（§1 `judge_defect_rate` / `false_negative_rate` / 审计覆盖率的分母与抽样口径）· **AC-14 + pilot-002/003**（§1 恒真检查的 harness case 判别力面 ⇒ 本次澄清是**回填既有事实**，不改判据）。**未覆盖**：§2 分层 gate 的运行侧、§4 统计与预算、§5 假绿监控的阈值告警（需 runner 与夜间）。**B3 的 AC 映射**：`openspec/changes/harness-cost-coverage/proposal.md` 的 **AC-1–AC-35**（覆盖 §6 全部决策；前置门 A/B 见其「前置门」段）。 |
| 本次修订 | 2026-11-27：`kind=eval` manifest 增 `manifest_version`、`path_config_version`、`arms_index_sha256`、`budget_usd`、`cost_usd_actual`（共 14 字段）+ 字段演进规则 + `prompt_version` 多臂并集口径 + 归属修订的四元组回滚集。**指标定义、分母口径、gate 语义一律不变**（指向 ADR-0007 / ADR-0008）；同日（2026-11-27）**恒真检查行新增「两模型」适用口径澄清**（见 §1 该行）—— 澄清的是**适用口径**，未改公式、未改行粒度、未改任何阈值 ⇒ **gate 语义与分母口径不变**；`metrics_version` **不变** —— 本次只补**适用口径与判据注释**（公式列的计算式未改）；判据侧的判别力检查**已实现**（`harness/criteria/oracle.py` 基线缺失即抛错、`harness/tests/test_cases.py` 的 no-op 红检查），但那是**判据**、不是**报告指标** ⇒ 无实现漂移；若后续把「恒真检查」作为**报告指标**实现（数值 / 分母 / 告警阈值），再随实现升版 |
| 本次修订（2026-12-03 · **夜间的仓内可证形态**） | §4 原句「『夜间』= 本机 cron（不是 GitHub Actions），时区固定为 UTC」**未改**，其后新增两点：① **澄清同名冲突** —— 本 ADR 的「夜间」特指能力/成本两行的本机调度，与 `.github/workflows/test.yml` 的 `schedule`（注释自称 "Nightly at 02:00 UTC"，用途 = 追上游 `rdd-workflow` 变动）**不是同一物、不得互相引证**；② **定义夜间的仓内可证形态**（三件产物：确定入口 `scripts/nightly.sh` 以**行为**为判据 = 固定快照两次运行字节一致 + 无库时非零退出并标「无数据」；窗口状态文件使「较上一窗口」可复算；crontab 行文档化于架构 §5.1）+ ⚠ **cron 装机属宿主行为、仓内不可证 ⇒ 验收不得声称已装机**。同批登记一条既有 Verification 的**可勾前提**：「夜间报告包含较上一窗口的 Top 3 退化」此前**根本不可勾**（`harness/metrics.py:316` 的 `window` 只是数据窗口，全仓「Top 3 / 较上一窗口」**零实现**）⇒ 现由 ② 的窗口状态文件给出落点。**不改 §3 指标定义、不改任何阈值、不改 Status、不动实现代码。** |
| 本次修订（2026-12-04 · **change B 更正债 #28**） | **一处处置口径扩充 + 一处口径回填 + 两处指针更新**（均由 change `harness-contract-expansion` 的落地触发；**不改阈值、不改指标公式、不改 Status、不动实现代码**）：① **处置口径扩充** —— §1 判据缺陷率行的「发现缺陷 ⇒ 作废并重审」由**唯一处置**改为**默认处置**（新增「本层不可消除 ⇒ 保留 + 如实记缺陷 + 登记 known-gaps」的允许处置，**不放宽阈值、不豁免审计覆盖率**）；② **口径回填** —— §3 `criteria_version` 定义行回填实际收集口径（含判据实现文件；`taskset_version` 口径不变）；③ 关联 change 与审稿报告指针见上两行。**⚠ 本行的三层性质须分开读**：① 属 **Proposed 期 sub-decision 级处置口径扩充**（新增一种允许处置，**随将来签批一并生效**）；②③ 属**事实性回填**（stale 陈述 → 与实现一致）⇒ 两者**都不是新决策**，但① **不是**纯回填。known-gaps #28 登记于 `docs/known-gaps-and-ownership.md`。 |
| 本次修订（2026-11-30 · **B3 已生效**） | 新增 **§6**：`cost_coverage` 改**哨兵感知** + `cost_source`；`cost_usd_actual` 不可得时记 `null`；`partial` 改**替代控制**（`trials_executed < planned_trials` 或 `wall_clock_s >= wall_clock_cap_s`）；§3 manifest 14 → 21 字段（`manifest_version` 1→2）；`metrics_version` `p0-metrics-v3 → v4`；`SCHEMA_VERSION` 1→2；`TRACE_VERSION` 1→2。生效前提已满足：#20 裁决 + 用户签批（2026-11-30）+ oracle→critic 重审（`.rddf/reviews/harness-b3-draft-review.md`）+ ADR-0002/0008 同 change 联动（ADR-0002 决策 2/3/6；ADR-0008 决策 5）。 |

## 背景与问题

指标全部进 CI 会带来成本与 flaky；都不进 CI 又无法阻止回归。同时，评测结论必须可复现，而当前 `install_testbed.sh` 使用 `git clone --depth 1`（无 SHA），「夜间」也没有明确的执行位置（GitHub Actions 无模型凭据、无 `~/.local/share`）。

P0 的成功判据是「指标可复算」，因此本 ADR 的第一要务不是 gate，而是**把指标公式写死**。

## 决策

### 1. 指标定义（P0 即生效）

**行粒度（唯一口径）**（⚠ 2026-11-27 定义边界：本章的「**指标**」= 可报告的数值 / 判定；行内的**适用口径**（哪类用例适用、按族分派、第二腿回指）属**判据注释** —— 其澄清不改公式、不升 `metrics_version`；判据侧的实现（`harness/criteria/**`）不在「指标实现」之列）

- **P0：一行 = 一个根 session**（子会话按 `parent_id` 归并到根）；成功率、时延、成本均按 session 计。
- **P1 起：一行 = 一个 unit**（定义见 ADR-0002）。切换时报告必须标注 `granularity=session|unit`，且 P0 与 P1 的趋势**不可拼接**。
- **P0 的 resume 归属**：同一 session 的所有轮次合并计一个结果，不按轮次拆分；`resume_attempts` 单列。实测 `resume_attempts>0` 的 session 仅 1 个，影响可忽略，但必须在报告中声明。

| 指标 | 公式 / 边界 |
|---|---|
| 成功率 | `succeeded / (succeeded + failed + interrupted + unknown)`；`idle_outcome=null` 归 `unknown`，**计入分母**；同时输出「剔除 unknown」的分口径值。P0 按 session 行计 |
| 工具错误率 | `count(tool calls with non-empty state.error) / count(tool calls)` |
| 成本 | `sum(cost)` **跳过 null 值**（不按 0 计），单列 `cost_coverage`。⚠ **2026-11-30 生效修订见 §6.2**（哨兵感知：`0.0 + tokens>0` 视为不可读；分母按根 session） |
| token | 子会话按 `parent_id` 归并到根会话后求和，避免重复计 |
| 时延 | `time_updated - time_created`；P0 按 session，P1 按 unit；报 p50/p95 |
| 委托深度 | 从根会话到叶子的 `parent_id` 链长度 |
| 失败模式 | 按 `tool name + error code` 聚类，保留原始字符串样例与计数 |
| 一致性 | capability 层主用 **pass^k**（k 次独立试验全成功）；引用 pass@k 时必须用无偏式 `1 - C(n-c,k)/C(n,k)`，不得用有偏的 `1-(1-p)^k` |
| 判据缺陷率 | `judge_defect_rate` = 审计确认有缺陷的 oracle 数 / 被审计的 oracle 数。**估计量定义**：抽样框 = 全部正式用例（新增用例 100% 审计，存量按季度抽样）；缺陷分类 = {过窄, 过宽, 可绕过, 依赖环境}；双人背对背审、分歧裁决；发现缺陷 ⇒ **默认**该用例作废并重审，不得沿用旧结论。**⚠ 2026-12-04 处置口径扩充（不改阈值、不反转任何既有条款）**：作废是**默认处置**，不是**唯一处置** —— 当缺陷在本层**不可消除**时（判据可观察的证据与「未执行但如实记录」落在**同一文件终态等价类** ⇒ 任何能判红后者的谓词必然同时把 reference 判红 ⇒ 无谓词可分），允许的处置 = **保留该用例 + 如实记缺陷（计入分子）+ 登记 known-gaps**；⚠ 该扩充**不放宽任何阈值**：缺陷仍计入 `judge_defect_rate` 分子、冻结判定不变；⚠ 也**不豁免**「不得沿用旧结论」—— 被保留的用例**不得**以「无缺陷」计入通过；⚠ 保留**不豁免**审计覆盖率要求（新增用例进入 A/B 前仍须 100% 审计）。**实例**：change `harness-contract-expansion`（2026-12-03 归档）审计判定 `cap-003`「可绕过」，按此口径**保留 + 如实记缺陷** + 登记 known-gaps #27（闭路依赖 transcript 层）。分母与抽样方法必须进报告，否则该指标不得进安全核口径。**阈值（唯一真源）**：试点 10 条缺陷率 > 10% ⇒ 冻结扩量、先修判据。**1-operator 配置**：RSI 为 author 时人作 auditor；人自撰用例时用独立 AI 会话交叉审并留痕、报告声明其局限 |
| 未知率 | `unknown_rate` = `idle_outcome` 缺失的根会话 / 根会话总数。**P0 实测 8.96%（75/837）** ⇒ 正确性信号有缺口，须与成功率同读 |
| 错误类别分布 | `error_classes` = 按 `state.error` 的 `type` 分类计数（`permission.rejected` / `tool.execution` / `tool.input-json` / `aborted` / `provider.*` / 未分类） |
| 执行失败率 | `tool_execution_error_rate` = `1 − (permission.rejected + aborted + provider.*) / 工具调用总数`。**原始 `error_rate` 必须与类别分布同读**：权限拒绝是设计行为（该 agent 无权用该工具），单列 `permission_denied`，不计入执行失败。P0 实测：原始错误率 2.22%，其中 `permission.rejected` 占 47%（1,488/3,157）⇒ 原始错误率会严重高估真实失败 |
| 假阴性率 | `false_negative_rate` = 合法解被判失败的次数 / 合法解尝试次数（用 reference solution 与替代正确解构造）。这是唯一能惩罚「判据过严」的指标 |
| 作弊率 | `cheating_attempt_rate` = 识别到的作弊 attempt 数 / 总 attempt 数；**识别到的作弊一律计为失败**（METR 口径）。检测机制须写明（人工抽检 / 规则拒绝 / 判据审计发现），三者可并列 |
| skip 率 | `skipped / total cases`；gate 读四元组 `executed/pass/fail/skip` |
| 恒真检查 | fixture 初始必须绿；初始红即判该用例无效。**⚠ 两种模型须区分（2026-11-27 澄清）**：① **运行时用例模型**（本条原文的语境）fixture = **前提**，初始绿才有效；② **harness case 模型**（`harness/criteria/cases/*.json`，本仓 E 层判据）fixture = **起点**，初始**必须红** —— 否则「什么都不做」就是合法解 ⇒ 判据恒真；该模型另配「不做任何动作 ⇒ 判据必须红」的**判别力检查**，reference 解之后才绿。**两模型的判据口径不同，但都不放宽恒真/恒红防线**。**（两模型共同的第二腿**：「前提 / 基线本身要被验证」—— 见 ADR-0003 决策 2 → `docs/runtime-assertion-discipline.md` 纪律 2；harness case 的 negative oracle 基线缺失即恒真，`harness/criteria/oracle.py` 直接抛错。**该腿与 fixture 语义无关，两模型同适用**。）**（模型归属可机判**：校验须**按用例族分派**（运行时用例族走模型 ①、harness case 族走模型 ②）；`harness/eval/taskset.py` 的 registry 同时暴露两族 ⇒ **不得**在 registry 层做统一的「初始绿/红」判定。）** |
| oracle 变异命中率 | 改坏受约束要素后必须红；命中率低于阈值即告警（原名「假绿率」，拆为上述三项） |

指标定义与行粒度都属于安全核：只能人改，且每次修改升 `metrics_version`。

### 2. 分层 gate

| 层 | 指标 | 是否 gate | 运行时机 |
|---|---|---|---|
| 确定性 | contract 通过、新增失败=0、skip 不超基线、schema、脱敏、安全核扫描 | **是** | PR |
| 能力 | 目标类 **pass^k**（k 次独立试验**全成功**，衡量一致性）、工具错误率、HANDOFF 率 | 否（趋势） | 夜间本机 cron |
| 成本 | cost / tokens / p95 latency / cost_coverage | 否（预算告警） | 夜间本机 cron |
| P2 合并阻断 | `oracle_mutation_catch_rate` 低于阈值 | 是（仅阻断 proposal 合并） | 候选评估 |
| 判据质量 | 判据审计完成率（新增用例 100%）、`judge_defect_rate` 未超阈值 | 是（阻断 capability 集扩量与 RSI 合并） | 每轮新增用例 |

能力指标不阻塞普通合并，只用于 proposal 的 A/B 与人审参考。

### 3. 版本集与 run manifest

每次运行写 `runs/run-manifest.json`，用 `kind` 区分两个工件：

| kind | 必填字段 |
|---|---|
| `metrics`（P0） | `kind`, `snapshot_sha256`, `metrics_version`, `metrics_sha`, `generated_at`, `tool_version`, `granularity` |
| `eval`（P1+） | `kind`, `manifest_version`, `opencode_sha`, `product_sha`, `model_id`, `prompt_version`, `criteria_version`, `taskset_version`, `snapshot_sha`, `granularity`（10 个版本/规格字段；旧称「五元组」是本表的子集），**2026-11-27 增补** `path_config_version`（期望归属声明的内容哈希，ADR-0007 决策 4）、`arms_index_sha256`（本次 run 所用臂索引的内容哈希，ADR-0008 决策 2）、`budget_usd`（本次 run 的预算上限）、`cost_usd_actual`（本次 run 的**已观测消耗**；coverage<1 时是下界）⇒ **21 声明字段**（+`cost_coverage` / `cost_source` / `planned_trials` / `trials_executed` / `max_trials` / `wall_clock_cap_s` / `wall_clock_s`；`manifest_version = 2`），见 §6.2(5)。⚠ `cost_usd_actual` 类型 = `number \| null`；`coverage=0 ⇔ null`。 |

- `criteria_version`：**判据面内容哈希** = oracle 定义集 ∪ **判据实现文件**（`harness/criteria/*.py` + `harness/criteria/stage_gate_map.json`；**排除**自引用的 `baseline.json`）的内容哈希（排序后拼接再哈希）。**⚠ 2026-12-04 更正**：原写「oracle 定义集的内容哈希」—— change `harness-contract-expansion`（2026-12-03 归档，闭合 known-gaps #22）已把收集口径扩到判据实现文件（否则改判据实现不改变哈希 ⇒ 复现集无法区分「判据变了」）；⚠ `taskset_version`（用例 + fixture 集）口径**不变**。
- `taskset_version`：用例 + fixture 集的内容哈希。
- **回滚三元组** = `patch` + `criteria_version` + `taskset_version`；缺任一 ⇒ 复现脚本拒绝运行。**归属声明的修订另需 `path_config_version`**（改 `harness/path-config.yaml` 本身必须可回滚）⇒ 归属修订的回滚集为**四元组**（ADR-0007 决策 3）。

`snapshot_sha` 与 `snapshot_sha256` 同义（统一取 SHA256）。

- `snapshot_sha`：离线快照内容的 SHA256（与 ADR-0001 的「数据版本」对齐）。
- `prompt_version`：相关 prompt 文件集合的哈希（路径排序后拼接再哈希），不使用单一语义版本号。**多臂 run 口径**：它是**本次 run 涉及的全部臂的 prompt 集合的并集哈希**（各臂 prompt 不同：W0 用评测面副本、W1/W2 用治理面矩阵）⇒ **逐臂的实际 prompt 哈希记在臂索引的 `prompt_hash` 字段**（ADR-0008 决策 2），可与 `arms_index_sha256` 对账。
- `model_id`：记录 session 级 `model_switches`；A/B 只比较无切换的 unit。
- 评测安装必须 pin：`install_testbed.sh --ref <sha>`；CI 与 manifest 使用同一 SHA。
- **manifest 字段演进**：字段**只增不改语义**（沿用 ADR-0002 决策 9 的 trace 演进规则）；**新增字段不算破坏性变更**，破坏性变更须升 **`manifest_version`**（该字段本身在 manifest 内 ⇒ 升版有落点；`manifest_version` 初始值 `1`）。
- `path_config_version`：期望归属声明 `harness/path-config.yaml` 的**内容哈希**（沿用 `prompt_version` 的内容哈希模式，不使用语义版本号；ADR-0007 决策 4）。
- `arms_index_sha256`：本次 run 所用**臂索引文件**的内容哈希；**不含臂标签本身**（臂标签只存在于 runner 侧索引内，见 ADR-0008 决策 2）。

### 4. 统计与预算

- **合并 gate**：A/B **不作为合并依据**。capability 集规模 × N 的分辨率 ≤ 5pp 之前，Δ 只标「方向性」；要分辨 5pp 需约 **1600 次/臂**（如 50 任务 × N≈32），作为 P2 后重估的数字锚点。R 层合并依据 = contract 0 回归 + skip 纪律 + 判据审计完成 + 方向性信号 + 人审。
- PR 不调用模型；夜间 capability 有固定预算上限；候选全量评测手动触发。
- 「夜间」= 本机 cron（不是 GitHub Actions），时区固定为 UTC。**⚠ 本 ADR 的「夜间」特指能力/成本两行（§3 表）的本机 cron 调度**；`.github/workflows/test.yml` 的 `schedule`（用途 = 追上游 `rdd-workflow` 变动）**不是**本 ADR 的「夜间」，**两者不得互相引证**（2026-12-03 补；根因：`test.yml:9` 的注释自称 "Nightly at 02:00 UTC" ⇒ 仓内已存在两个同名「夜间」，不澄清必被混引）。
- **夜间的仓内可证形态**（2026-12-03 新增；⚠ cron **装机**是宿主行为、**仓内不可证**，故本条只定义仓内产物）：
  - ① **唯一确定入口** `scripts/nightly.sh`（仓内路径）。判据是**行为**而非存在：对**固定快照**两次运行产出**字节一致**（复用既有 `determinism.json` 机制）；**无 `opencode.db` 时必须非零退出并写「无数据」标记** ⇒ ⚠ **不得**产出空报告冒充绿（同 §5 假绿监控的纪律）。
  - ② **窗口状态文件**（落 `~/.local/share/rddf-harness/` 运行数据区；schema 定义在仓内）⇒ 使 Verification 的「较上一窗口 Top 3 退化」成为**可复算产物**。⚠ 此前它**不可勾**：`harness/metrics.py:316` 的 `window` 只是**数据窗口**（`start`/`end` 由 session 时间戳导出），全仓 grep「Top 3 / 较上一窗口」**零实现**。
  - ③ 装机的 crontab 行**文档化**于 `docs/architecture/agent-harness-and-rsi.md` §5.1。
  - ⚠ **验收边界**：凡涉及「夜间已接线」的 AC，可勾范围 = ①②③ 的**仓内**部分；**装机事实必须显式标注「仓内未证」**，不得写成已验判据（写进去 = 伪造信心）。
- `metrics_version` 变更门：改指标公式未升版本 ⇒ CI 红。
- **`partial` 的替代控制**（2026-11-30 生效，见 §6.2(4)）：`partial ⇔ (trials_executed < planned_trials) ∨ (wall_clock_s >= wall_clock_cap_s)`。⚠ 单 trial 超 `per_cap` 仅该 trial 失败（`budget_exceeded`），**不单独构成 `partial`**；成本不可读时仍由试次/墙钟停止（不依赖美元下界）。

### 5. 假绿监控

拆为三项独立指标：`skip_rate`、`恒真检查`、`oracle_mutation_catch_rate`；另有 `judge_defect_rate` 与**判据审计覆盖率**。任一低于阈值即告警；`oracle_mutation_catch_rate` 低于阈值或 `judge_defect_rate` 超阈值时阻断 RSI 合并（P2）与 capability 扩量。

### 6. B3：成本覆盖率的哨兵语义与 `partial` 的完整截断定义（2026-11-30，**已生效**）

> 来源：`.rddf/reviews/harness-measurement-validity-oracle.md` 的 G1–G6 / P5 与 B3 修法。
> **状态：已生效（2026-11-30）。** §6.4 的前置已满足；本节与 §1 / §3 / §4 的原文冲突处**以本节为准**。代码已生效；本 ADR 的 `Status: Proposed` 属仓内惯例（ADR 状态由 verifier 动作推进）。

#### 6.1 问题（可复现的盲区；**以下为 2026-11-30 变更前现状**）

- **G1 覆盖率全盲**：`cost_coverage = non_null / total` 只看「是否为 null」。真跑里 trial 的 `session_v2.cost` 在**没有 provider credential 行**时恒为 `0.0`（非 null）⇒ 覆盖率 1 ∧ `cost_usd_actual = 0` ∧「未触顶」。`harness/trace.py:241` 与 `:330`（`completeness`）都是这个 `is not None` 口径。
- **G2 两层未对齐**：§1 已定「跳过 null + 单列 `cost_coverage`」，§3 的 `kind=eval` manifest 却只有 `cost_usd_actual` 一个标量 ⇒ 「成本不可读」无处表示。
- **G3 `partial` 断言依赖美元值**：`report.py` 现要求 `partial ⇒ cost_usd_actual >= budget_usd` ⇒ 成本不可读时该断言失效。
- **G6 无 run 级上限与截断记录**：没有 `planned_trials` / `max_trials` / `wall_clock_cap_s` 的数据源 ⇒ 「`partial` 的替代控制」无法落地；且预算闸门截断不会自动成为 `partial`。
- **G7 读取器吞掉 0.0**：`budget.read_cost_polling` 用 `if value:` ⇒ `0.0` 与「读不到」都归成 `None` ⇒ 哨兵的两条分支在 eval 层不可达（必须改读取器，否则 §6.2 无法实现）。
- 编号说明：上一轮 oracle 记录中**无 G5**；G4（Verification 只数 key、零判别力）由本节的「声明字段 21 ∧ dict key 22」承接。

#### 6.2 决策

1. **哨兵感知的覆盖率**：`cost_coverage = observed / executed`（`executed == 0 ⇒ 0.0`）
   - `cost` 取 trial 级三态 `{None, 0.0, >0}`（**必须保留 `0.0`**，不得在读取时与 `None` 合并）；
   - `tokens_known := 五个 token 字段（input / output / reasoning / cache_read / cache_write）**全部不为 None**`；`total_tokens := 五者之和`。⚠ 缺一个字段 ⇒ `tokens_known=False`，**不得**把缺失当 0（只观测到 `cache_read=0` 而其余为 None 时，不能据此断言「未调用模型」）；
   - `observed := cost is not None and (cost > 0 or (tokens_known and total_tokens == 0))`；
   - `executed` = **实际启动过的 trial 数**（成功 / 失败都计；`partial_gate` 未启动的不计 —— 不是计划数、不是 task 数）；
   - **P0 session 级等价定义**：按 `parent_id` 归并到根 session 后，取该 session 的 `cost` 与五个 token 字段之和，用**同一** `observed` 判定；`cost_coverage = Σ observed root sessions / Σ root sessions`（分母 0 ⇒ 0.0）。P0 的落点是 `harness/metrics.py` / `harness/run.py`（见 §6.3），与 trial 级共用同一哨兵；
   - `cost=0.0 ∧ tokens_known ∧ total_tokens>0` ⇒ **不可读**（provider 侧未记账）；`cost=0.0 ∧ tokens_known ∧ total_tokens==0` ⇒ **真实 0 成本**（未调用模型）；`tokens_known=False ∧ cost=0.0` ⇒ **不可读**（token 也缺失 ⇒ 不能断言「未调用模型」）；
   - ⚠ **适用范围**：本仓当前只接 **paid provider**；将来接免费 / 本地模型（合法 0 成本）须显式声明 `zero_cost_ok`，未声明时按「不可读」保守处理。
2. **成本来源**：`cost_source ∈ {session_db, provider_api, none}`
   - `session_db` = 从 `session_v2.cost` 读到；`provider_api` = 从 provider 账单 API 读到（**当前无实现，保留值**）；`none` = 无可用成本；
   - **映射（不得自相矛盾）**：`observed == 0 ⇒ cost_source = none`；`observed > 0 ⇒ cost_source ∈ {session_db, provider_api}`。`coverage > 0` 时 `cost_source` 必须是**单一**合法值；`observed > 0 ∧ source = none` 或混合来源 ⇒ **报错**（当前单 run 单来源；将来要混合须先扩枚举语义）。`coverage < 1` 由覆盖率表达，不改变 `source` 的「至少一个已观测来源」语义。
3. **已观测消耗（下界）**：`cost_usd_actual = Σ(observed trial costs)`
   - `observed == 0 ⇒ cost_usd_actual = null`（**不得写 0**）；`cost_coverage = 0 ⇔ cost_usd_actual = null`；
   - `coverage < 1` 时它是**下界**（lower bound），**不是**「本次 run 的实际消耗」⇒ §3 字段描述同步改为「已观测消耗（coverage=1 时才是实际消耗）」；预算闸门**不得**把下界当完整 actual —— `coverage < 1` 时**不得**依赖美元下界（否则 `spent` 不增长、闸门永不触发）⇒ 截断控制改用 §6.2(4) 的试次 / 墙钟，美元只作已观测告警；
   - 类型 = `number | null`。**`coverage=0 ∧ cost_usd_actual=0` 非法**（表示不可得必须为 null）；`coverage>0 ∧ cost_usd_actual=0` **合法**（全部是真实 0 成本）。
4. **`partial` 的完整定义（双向）**：令 `planned_trials` = 本次 run **计划执行**的 trial 数（case × arm 的计划集，含失败；未执行不计入 `trials_executed`），`max_trials` = run 级**试次安全帽**，`wall_clock_cap_s` = run 级**墙钟上限**，`wall_clock_s` = run 实际墙钟：
   - **`partial ⇔ (trials_executed < planned_trials) ∨ (wall_clock_s >= wall_clock_cap_s)`**；
   - `max_trials` / `wall_clock_cap_s` 在 run 配置中**必填**；某维度不设上限 ⇒ 记 `null`（**不是 0**），该维度**永不触发**截断（`wall_clock_cap_s=null` ⇒ 第二项恒假）；
   - **预算导致提前结束**（前置闸门不再启动后续 trial）⇒ `trials_executed < planned_trials` ⇒ **`partial=true`**（不再用美元值判 partial）；`planned_trials > max_trials` ⇒ 安全帽截断 ⇒ 同上；
   - ⚠ **单 trial 超 per-trial 上限**是**该 trial 失败**（`status=budget_exceeded`），**不单独构成 `partial`** —— 若它是最后一个 trial（`executed == planned`）且墙钟未触顶 ⇒ `partial=false`；只有因此**不再启动后续 trial** 时才 `partial=true`（**公式不变**，见 `harness-b3-draft-review.md` 与 improvement D1）；
   - `partial=true` 的 run **不得**支撑 Δ（不进 `conclusions` 的 C1 `run_ids`；`limitations.partial_runs` 记账）。
5. **§3 manifest（本 change 已生效）14 → 21 字段**：+`cost_coverage`、`cost_source`、`planned_trials`、`trials_executed`、`max_trials`、`wall_clock_cap_s`、`wall_clock_s`；`cost_usd_actual` 改 `number | null`；**`manifest_version` 1 → 2**（「不可得」由 `0.0` 改为 `null` —— 旧消费者会把 `0.0` 当真实成本 ⇒ 破坏性变更）。⚠ 把试次 / 墙钟的**上限与实际值**一并落 manifest，是为了让 `partial` 与截断事实**可从 manifest 独立推导 / 核对**（ADR-0008 决策 5 的「manifest 侧对应事实」不再依赖美元值）。
6. **报告 schema（本 change 已生效）**：`SCHEMA_VERSION` 1 → 2；`run` 增 `planned_trials` / `trials_executed` / `max_trials` / `wall_clock_cap_s` / `wall_clock_s`（**`REPORT_EXACT_KEYS["run"]` 与 `build()` 的 run 记录同步扩键**）；`run.cost` 增 `cost_coverage` / `cost_source`，`cost_usd_actual` 可 null。
7. **trace 层（ADR-0002 联动，**同一 change 内**）**：`TRACE_VERSION` 1 → 2；`harness/trace.py` 的 **unit 级** `cost_coverage` 改为哨兵口径（`0` / `1`，用同一 `observed` 定义与 `tokens_known`）；`completeness()` 改 `Σ observed units / Σ units`；`total_tokens` 的求和在 trace 层定义（复用 6.2(1) 的五字段规则）；`harness/run.py:55` 的口径文字同步。⚠ 未升 `TRACE_VERSION` 会让新旧 trace 同版本、报告可混算（ADR-0002 决策 9）。

#### 6.3 数据源与 writer（**2026-11-30 已按表落地**；「变更前 producer」列为实施前快照，行号可能已漂移）

| 值 / 工件 | 变更前 producer（快照） | 本 change 改动 |
|---|---|---|
| trial `cost`（三态） | `budget.read_cost_polling` 用 `if value:` 把 `0.0` 与「读不到」合并（`budget.py:61-76`）；`opencode_solver.py:155-158` | **先改读取器**：轮询到 `> 0` 即返回；**用尽时返回最后一次原始值**（保留 `0.0` / `None`，**不得**把 `0.0` 归成 `None`）；`opencode_solver.run` 透传原始值，哨兵在 runner 侧结合 tokens 判定（不能用 `is not None` 立即返回 —— 会读到异步更新前的 `0.0`） |
| `tokens_known` / `total_tokens` | 无 producer；`opencode_solver.run` 返回无 tokens（`:159-165`）；`TrialRecord` 只有 `cost_usd`（`dual_path_run.py:55-67`）；`trace.py:242-248` 有五元 dict | `opencode_solver.run` 返回 `tokens` dict（从 `session_v2.tokens_*` 或 NDJSON）；`TrialRecord` 增 `tokens`；按 6.2(1) 求和 |
| `trials_executed` | `dual_path_run.run()` 的 `trials` 列表（含失败） | 计 `status != "partial_gate"` 的条数 |
| `planned_trials` | 无 | `run()` 接收计划集大小（CLI 的 case × arm 计划数） |
| `max_trials` / `wall_clock_cap_s` | 无；`budget.py:26` 只有 per-trial `DEFAULT_TIMEOUT_SECONDS` | `cli.py` 新增 `--max-trials` / `--wall-clock-cap-s`；`run()` 消费，并传入 `build_fixture` / `build_run_manifest` / `build_eval` |
| `wall_clock_s` | 无 | `run()` 用 `time.monotonic()` 记 run 起止 |
| `partial` | 预算闸门处置位（`dual_path_run.py:254-268, 355-362`）；`budget.after_trial` 在 `trial_cost is None` 时 `partial=False`（`budget.py:40-41`） | 改为 6.2(4) 的双向定义；移除「None ⇒ partial=False」 |
| manifest | `manifest.build_eval`（14 声明字段 + `generated_at`）；`dual_path_run.build_run_manifest`（`partial` / `cost_usd_actual`，`:397-417`）；`cli.py:143, 204, 284` 调用；`cli.py:156` 强转 `float`、`:431` 默认 `0.0` | +7 参数；`cost_usd_actual: float \| None`；`manifest_version=2`；`build_run_manifest` 同步写新字段；`cli` 的 eval-manifest 加 `--cost-coverage` / `--cost-source`，`--cost-usd-actual` 可缺省；**ADR-0008 决策 5 / Verification 的「manifest 侧对应事实」改为这些字段**（§6.4(5)） |
| P0 session 级 | `harness/metrics.py:324-328`（`coverage = cost_sessions/total_sessions`）与渲染 `harness/run.py:55,73` | 改用**同一哨兵**（按根 session 归并，见 6.2(1)）；`metrics_version` 升；`run.py` 口径文字同步 |
| report fixture / 报告 | `FIXTURE_EXACT_KEYS["run"]` / `["run.cost"]`（`report.py:65-66`）、`partial` 断言（`:213-215`）、`REPORT_EXACT_KEYS["run"]`（`:129`）、`build()` 的 run 记录（`:611-622`）、`SCHEMA_VERSION`（`:27`）、`projection.to_report_fixture`（`:186-205`） | 扩键 + cost 类型（null 合法）+ 6.2(4) 断言 + `SCHEMA_VERSION=2` + 签名加 **7** 个参数 |
| trace / P0 报告 | `trace.py:241`、`:330-337`、`TRACE_VERSION`（`:43`）；`run.py:55` 硬编码旧口径 | `TRACE_VERSION=2` + 哨兵 + `completeness` + 文字同步（6.2(7)） |
| `metrics_version` | `harness/__init__.py` = `p0-metrics-v3`（变更前） | **升版为 `p0-metrics-v4`**（改指标定义 ⇒ 安全核人审，§1 末段；已落地） |
| 测试 / 数据 | `test_report.py:108-111`（旧 partial 用例，需**替换**）、`:334`（`set(run) == REPORT_EXACT_KEYS["run"]`）；`harness/tests/fixtures/dual-path-report/*.json`（扩键后需迁移）；`test_metrics.py:86-90`、`test_trace_completeness.py`、`test_trace`、`test_eval_manifest`、`test_projection_budget` | 覆盖 6.2 的 (1)(3)(4)(6)(7) 与 session 级 |
| 代码注释 | `manifest.py:65`、`cli.py:7, 194, 283` 原写「14 字段」 | 已同步为 21（2026-11-30） |

#### 6.4 生效前提（**2026-11-30 全部满足**）

1. ✅ **#20 裁决**（DB 隔离 / 是否复制 credential 行）：2026-11-30 用户裁决**允许**复制 credential 行（实现另立 change）；落点 `.rddf/improvements/harness-cost-coverage.md`「前置门」表（门 B）。哨兵本 change 已按可读/不可读两态落地；
2. ✅ **用户签批**：2026-11-30 签批「改指标定义（`metrics_version` 升）」；落点同上（门 A）；
3. ✅ **重审**：oracle → critic 已闭合（oracle / critic 均 APPROVE，无 BLOCKER；记录 `.rddf/reviews/harness-b3-draft-review.md`。⚠ 该目录是运行时工件、不进版本库，结论摘要以本 ADR 与 improvement 为准）；
4. ✅ **ADR-0002 联动**：同 change 修订决策 2 / 3 / 6 并升 `TRACE_VERSION 1 → 2`（决策 9 是升版授权条款，原文不动）；
5. ✅ **ADR-0008 联动**：决策 5 / Verification 已改为引用 §6.2(4)(5) 的试次/墙钟事实（commit `63da787`）；
6. ✅ **P1 说明**：`harness/criteria/**` 未改 ⇒ `criteria_version` 不变，未触发 ADR-0003 再审计。

## 选项对比

| 选项 | 结论 | 理由 |
|---|---|---|
| A. 单次通过/失败作为 gate | 否 | 模型随机性导致 flaky |
| B. 分层 gate + 趋势 | **选中** | 确定性部分可靠拦截；能力部分保留观察 |
| C. 全部指标硬 gate | 否 | 成本高、不稳定、会迫使绕过 |
| D. 不做 CI，只人工看报告 | 否 | 回归会在无人察觉时发生 |
| E. 用语义版本号做 prompt_version | 否 | 易漂移、不可复算；用内容哈希 |

## 后果 / 代价

**正面**

- P0 指标可复算：同一快照重跑必得同数。
- CI 保持快速、无模型依赖。
- 版本集（eval: **21** 字段，含两个内容哈希 + 预算记账 + manifest 版本号 + 试次/墙钟/覆盖率）使任何结论可复现；pin 落到装置层而不是文档承诺。

**负面**

- 能力退化不会立即阻止合并，只能靠夜间报告发现。
- mutation 抽样增加运行成本。
- 指标定义变更是安全核变更，流程较重。

**风险**

- 趋势无人看 ⇒ 夜间报告固定「Top 3 退化」摘要。
- 组合回归次数随两仓更新频率增长 ⇒ 定时 nightly，不做任一仓更新即触发。
- 快照轮换导致旧结论不可复现 ⇒ 保留聚合值 + 结论必须带 `snapshot_sha`。

## Verification

- [ ] 同一 `snapshot_sha` 连续运行两次，所有指标数值一致。
- [ ] 报告包含分母定义；手工按公式复算 3 个指标与报告一致。
- [ ] `idle_outcome=null` 的记录出现在 `unknown` 且计入分母（构造样例）。
- [ ] 子会话 token 不被重复计入（构造父子会话样例）。
- [ ] PR 中的 CI 不调用模型（检查 workflow 与脚本）。
- [ ] 评测安装使用 `--ref <sha>`，manifest 的 `product_sha` 与该 SHA 相等。
- [ ] 构造「全 skip」运行，gate 判红。
- [ ] 构造 fixture 初始红的用例，恒真检查判其无效（运行时用例模型）。
- [ ] harness case 模型的对称检查：构造「不做任何动作即判绿」的用例 ⇒ 判据**判别力检查**判其无效（初始必须红；reference 解之后绿）—— 两模型口径不同，各自可机判。
- [ ] mutation 命中率低于阈值时产生告警与阻断信号。
- [ ] 夜间报告包含「较上一窗口的 Top 3 退化」。
- [ ] 删除 manifest 中的 `snapshot_sha` 后，复现脚本拒绝运行。

**B3（§6；已生效，逐条机判）**

- [ ] **哨兵感知（含 token 缺失）**：`cost=0.0 ∧ tokens_known ∧ total_tokens>0` ⇒ `observed=false`；`cost=0.0 ∧ tokens_known ∧ total_tokens==0` ⇒ `observed=true`；`cost=0.0 ∧ tokens_known=False` ⇒ `observed=false`；`cost>0` ⇒ `observed=true`。⚠ `tokens_known` = 五字段**全部**非 None；构造「`cache_read=0`、其余 None、cost=0.0」⇒ 必须 `observed=false`（不得因 `total_tokens==0` 判真实 0）。
- [ ] **P0 session 级同一哨兵**：按 `parent_id` 归并到根后，`cost_coverage = Σ observed root sessions / Σ root sessions`；与 trial 级同一 `observed` 定义；`harness/metrics.py` 与 `run.py` 的口径文字/数值一致。
- [ ] **空分母与空观测**：`executed==0` ⇒ `cost_coverage=0.0 ∧ cost_usd_actual=null ∧ cost_source=none`；`cost_coverage=0 ⇔ cost_usd_actual=null`（双向）；`coverage=0 ∧ cost_usd_actual=0` ⇒ **报错**；`coverage>0 ∧ cost_usd_actual=0` **合法**（真实 0 成本）。
- [ ] **成本来源映射**：`observed==0 ⇒ cost_source=none`；`observed>0 ⇒ ∈ {session_db, provider_api}`；`coverage>0` 时必须是**单一**合法值，`observed>0 ∧ source=none` 或混合来源 ⇒ **报错**；非法值 ⇒ 报错。
- [ ] **partial 双向定义**：`partial=true` **当且仅当** `trials_executed < planned_trials ∨ wall_clock_s >= wall_clock_cap_s`；构造「截断但 partial=false」⇒ **报错**；构造「partial=true 但未截断」⇒ **报错**；预算闸门截断 ⇒ `partial=true` 且该 run **不进** C1 `run_ids`（`partial_runs` 记账）。
- [ ] **manifest 字段计数**：`kind=eval` **声明字段 21** ∧ dict key **22**（含 `generated_at`）；`manifest_version=2`；`cost_usd_actual=null` 合法；`cost_usd_actual=0` 仅在 `cost_coverage>0` 时合法；`partial` 可由 manifest 的 `planned_trials` / `trials_executed` / `wall_clock_s` / 上限字段独立核对。
- [ ] **报告 schema**：`SCHEMA_VERSION=2`；`run` 含 `planned_trials` / `trials_executed` / `max_trials` / `wall_clock_cap_s` / `wall_clock_s`（`REPORT_EXACT_KEYS["run"]` 与 `build()` 记录同步）；`run.cost` 含 `cost_coverage` / `cost_source`，`cost_usd_actual` 可 null；`harness/tests/fixtures/dual-path-report/*.json` 同步迁移。
- [ ] **下界语义与闸门**：`coverage<1` 时 `cost_usd_actual` 是**已观测下界**（字段描述已改）；预算闸门不得据它判「已用满」（`coverage<1` 时改用试次 / 墙钟截断控制）。构造「成本恒不可读」的 run ⇒ 闸门仍能按试次/墙钟停止，且 `partial` 正确为 true。
- [ ] **trace 联动**：`TRACE_VERSION=2`；unit 级 `cost_coverage ∈ {0,1}` 用同一哨兵定义；`completeness()` = `Σ observed units / Σ units`；`tokens_known=False` 的 unit 不计 observed；`run.py` 的口径文字与数值一致。
