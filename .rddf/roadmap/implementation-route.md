# 实施路线：架构要素 → 代码现状 → 缺口 → 顺序

| 字段 | 值 |
|---|---|
| 性质 | **派生视图**（derived view）。只做映射与排序，**不新增决策**；决策真源 = `docs/adr/**` + `docs/architecture/**` |
| 日期 | 2026-12-05（v3；v2 按 metis 重写，v3 追加缺陷分诊与 T0.4 裁决） |
| 作者 | planner |
| 落点与权限 | `.rddf/roadmap/**`。依据：本仓 `.rddf/roadmap/README.md:3`「planner 的写集是 `.rddf/roadmap/**`」+ 机制层写集（`role-write-set:planner` 含 `.rddf/roadmap`）。⚠ 上游 `rdd-planner` skill 的 owns 清单更窄（只列 `roadmap.md` 与 `.rddf/roadmap/{features,phases,objectives}/*.md`）⇒ **两套口径不一致**；本文件按前者落盘并在此登记，若上游判定越界 ⇒ 迁入 `.rddf/improvements/harness-implementation-route.md` 附录（planner 明确 owns），内容不变 |
| 关联 | 改进提案 `.rddf/improvements/harness-implementation-route.md`（metis 1 轮已审） |
| 不修改 | `docs/architecture/**`、`docs/adr/**`、`docs/known-gaps-and-ownership.md`、`harness/**`、`.rddf/roadmap/README.md` |

---

## 0. 判定：正式架构文档存在，但是否定义了「最终架构形态」

| 项 | 事实 | 判定 |
|---|---|---|
| 正式架构文档 | `docs/architecture/agent-harness-and-rsi.md`、`dual-path-model.md`，两篇 Status 均 `Proposed` | **有**；定义 O/E/R 三层、双路径三臂、双层测量、约束与非目标 |
| 正式 ADR | 9 篇；`ADR-0006`、`ADR-0008` = `Accepted`，其余 **7 篇 `Proposed`** | **有** |
| 缺口台账 | `docs/known-gaps-and-ownership.md` 30 条 | **有** |
| 定义粒度 | 层的职责、数据面、trace/outcome 合同、三档任务集、隔离三档、对照测量契约、RSI 写入边界 | 可作路线基准 |
| 未定案 | capability 集 **0 条**、R 层无实现、容器档未落地、部分合同跨仓未落盘 | **不得写成已决**；本文件第 3 节按「前置决策」列 |

⚠ 两条口径（不得混用）：
- `Proposed` **≠** 未落地（ADR-0009 仍 `Proposed`，但 trial DB 隔离已实现并归档）；
- `Accepted` **≠** 开工许可（ADR-0006 表头写明「签批不等于开工许可」；硬门 (i) 未满足）。

---

## 1. 行集合、状态词表与计数基线

### 1.1 行集合（闭合、可复算）

行来源 = 架构文档 §4 / §5 / §6 的二级小节（13 个）+ ADR-0001 决策 2 的数据面（1 个）+ 跨 §4.4（FAIL 模式）与 §6.1（失败统计）的**同一条能力**「缺陷回收与分诊」（1 个）= **15 行**，每行有稳定 id（`O-*` / `E-*` / `R-*` / `D-*`）。
行数判据：`grep -c '^| [OERD]-[0-9]' .rddf/roadmap/implementation-route.md` ⇒ **15**。

### 1.2 状态词表（闭合五值）

| 值 | 判据 |
|---|---|
| **已落地** | 存在一条**只读命令**，其**当前输出**即证明真源要求的行为成立 |
| **机制在·真跑不生效** | 构件存在，但按真源口径在真实执行路径上不产生效果（样板：ADR-0006 §1.4「声明侧 ✅ / 观测输入端 △ / 机制端 △」） |
| **部分** | 主路径存在，且**指名**缺哪一段 |
| **未落地** | 真源要求的能力在代码中不存在 |
| **不适用** | 真源明确挂起或列为非目标（须附依据） |

⚠ **两个已被证伪的候选判据（禁止使用）**：
1. **ADR Verification 勾选框** —— 实测 160 条中仅 **1** 条已勾，且 ADR-0006 表头写明「勾选属 verifier 动作」⇒ **未勾 ≠ 未实现**；
2. **ADR 元数据「关联 change」行** —— ADR-0003 表头仍写 `backlog: harness-criteria-prompt`，而该 change 已归档 ⇒ 会给出假「未落地」。

### 1.3 计数基线（可复跑，2026-12-05 实测）

| 计数 | 命令 | 实测 |
|---|---|---|
| known-gaps 编号条数 | `grep -c '^### [0-9]' docs/known-gaps-and-ownership.md` | **30** |
| ADR Verification 勾选框 / 其中已勾 | `grep -h -c '^\s*-\s*\[[ x]\]' docs/adr/ADR-*.md` 求和 / 同法 `[x]` | **160 / 1** |
| improvement 篇数 | `ls .rddf/improvements/*.md \| wc -l` | **23**（⚠ 本轮两篇新 improvement 落盘前为 21；handoff 与 roadmap K 写的「18」已过期） |
| case 总数 / tier 分布 | `grep -h -o '"tier": "[a-z]*"' harness/criteria/cases/*.json \| sort \| uniq -c` | **10，全 `contract`**；**capability = 0** |
| ADR Status | `grep -h '^| Status' docs/adr/ADR-*.md` | 0006/0008 = Accepted，其余 7 篇 Proposed |
| 本仓单测（全量） | `python3 tests/scripts/run_unit_tests.py` | **736 tests / 0 fail / 0 skip**（2026-12-05 实测，exit 0；子集 209 亦 OK） |

⚠ **30 条 known-gaps 不是待办分母**：含已闭合（#5/#13/#14/#15/#19/#20/#22/#28）、不可消解（#29）、已知边界（#11）、部分闭合（#25）、跨仓（#1–#10/#30），另有 4 条未编号条目。其状态词是**自由文本混用**（已闭合 / 未闭合 / 仍开放 / 部分闭合 / 已知边界 / 不可消解 / 已修复）⇒ 本路线**只引用 `#N`**，不复制状态、不另立缺口编号。

---

## 2. 状态判据表（15 行）

| id | 架构要素（真源） | 代码落点 | 状态 | 判据命令（只读） | 当前输出 | 缺口（引用） |
|---|---|---|---|---|---|---|
| O-1 | O 层快照与可复算指标（架构 §4.1–4.3；ADR-0001/0005） | `harness/{snapshot,metrics,manifest,run}.py` | 已落地 | `python3 -m unittest harness.tests.test_metrics` | OK | — |
| O-2 | P1 指标：delegate outcome / critic·verifier verdict / 按臂切片（架构 §4.4） | 同上 | **未落地** | `grep -c 'critic_verdict\|verifier_verdict\|delegate_outcome' harness/metrics.py` | **0** | 跨仓：ADR-0002 的 `outcome` 字段组未落盘 |
| O-3 | unit trace 合同（ADR-0002） | `harness/trace.py` | 部分 | `python3 -m unittest harness.tests.test_trace_units harness.tests.test_trace_completeness` | OK | 完整性现状需实跑快照复核；`harness/README.md`「unit trace 投影」段的 **100%** 是 `harness-trace` change **期间**记录，**非现状** |
| O-4 | 夜间门与窗口状态（ADR-0005 §4） | `harness/nightly.py`、`scripts/nightly.sh`、`harness/eval/window_state.py` | 部分 | `python3 -m unittest harness.tests.test_nightly`；`grep -c '"tier": "capability"' harness/criteria/cases/*.json` | OK；**0** | capability 空集 ⇒ 报「未武装」，不判红亦不得判绿（ADR-0003 决策 1）；真模型采样 `real_sampling` = blocked（依赖容器档） |
| O-5 | **缺陷回收与分诊**：FAIL 模式 → 分类 → 归属 → 优先级（架构 §4.4「FAIL 模式」+ §6.1「失败统计」同一条能力） | `harness/defect_triage.py` + `harness/defect_triage_rules.json`（复用 `harness/metrics.py`） | **已落地（2026-12-06 归档）** | `python3 -m unittest harness.tests.test_defect_triage`；`python3 -m harness.defect_triage --db <snapshot> --snapshot-window <start> <end> --json` | 35 tests OK；**双载体 + 窗口口径**（见 §2.2）：7 天窗口低错 188（verdict=present），头号 commit-gate 135、role-gate 50 | 跨仓修复仍归对应仓（DF-007 / DF-008，两份 brief 待裁决）；分诊只产出候选，不替归属仓修 | 本仓（分诊）+ 跨仓（修复需批准） | 已归档：`openspec/changes/archive/2026-12-06-harness-defect-triage/`；闭环规程：`.rddf/roadmap/cross-repo-closure-sop.md`；记录：`.rddf/roadmap/defect-findings-2026-12-06.md` |
| E-1 | 三档任务集与运行时机（ADR-0003 决策 1） | `harness/eval/cases.py`、`harness/eval/tier_gate.py` | 部分 | `grep -c 'run_pr_gate' harness/eval/tier_gate.py` | 有定义、**无 CI/生产消费者**（`tier_gate.py` 自述） | PR 门是否接线待定案；capability 0 条；adversarial 未拆（ADR-0003 决策 6 允许） |
| E-2 | oracle 准入 + 判据审计 + 扩量门（ADR-0003 决策 3/4、ADR-0005 §1） | `harness/criteria/oracle.py`、`harness/eval/audit.py`、`expansion_gate.py`、`audits/`、`scripts/ci_expand_gate.sh` | 已落地 | `python3 -m unittest harness.tests.test_audit_record harness.tests.test_expansion_gate`；读 `audits/pilot-009.json` | OK；`judge_defect_rate=0.1`、`audit_coverage=1.0` | 缺陷计入分子（known-gaps #27）；7 条 CS 欠账**不并入**分母（口径已登记） |
| E-3 | held-out（架构 §5.3） | `harness/eval/heldout.py` | 已落地 | `python3 -m unittest harness.tests.test_heldout_write_targets` | OK | capability <50 前手动切分（设计如此） |
| E-4 | 评测隔离（ADR-0006 §1.4 三档） | `harness/eval/{isolation,masking,probe,preflight}.py`、`harness/safety-core.manifest`、`harness/path-config.yaml` | **机制在·真跑不生效** | `grep -n 'assertEqual(len(derived.unreadable), 2)' harness/tests/test_isolation.py` | 基线 不可读 **2** / 不可写 **1**；attestation 三键全 true 时 **8 / 7** | 真跑 solver 未以独立 uid 运行 ⇒ 隔离在真跑中不生效（known-gaps #23） |
| E-5 | 容器档 runner（ADR-0006 §2；容器档 = 当前档） | 无实现；仅 `.rddf/improvements/harness-container-tier-runner.md` | **未落地** | `ls harness/eval/ \| grep -c 'container\|eci'` | **0** | L0a/L0b/L0c + L1 smoke 未做；需用户批预算 |
| E-6 | 双路径对照（ADR-0007/0008） | `harness/eval/{dual_path_run,arm_runtime,arms_index,projection,report}.py` | 部分 | `python3 -m unittest harness.tests.test_dual_path_run` | OK（合成路径） | 真跑 n=1 ⇒ 无分辨率；受 E-4/E-5 阻塞；容器内 skill 集起点为空（known-gaps #24） |
| E-7 | 报告 schema 与版本 pin（ADR-0005、ADR-0008 决策 4） | `harness/eval/report.py`、`criteria_hash.py`、`harness/manifest.py` | 已落地 | `python3 -m unittest harness.tests.test_report harness.tests.test_criteria_hash` | OK | 跨版本配对只在**输入之间**比对（设计如此，历史 fixture 不全红） |
| R-1 | 限域 RSI（架构 §6、ADR-0004） | 无 RSI 实现；仅 `harness/safety-core.manifest` + `proposals/` 边界 | 未落地 | `grep -c 'p2.refs\|p2_refs' harness/eval/cli.py`；capability 计数（见 O-4） | **0**；**0** | ① 分子真源 = ADR-0003 决策 6（当前 0）；② 第二条件 checker 存在（`harness/eval/p2_refs.py`）但**未接 CLI**；③ 计时起点判据 = `any(runs.glob("*/run-manifest.json"))` ⇒ **手工 run 亦满足** |
| D-1 | 运行数据目录与 single writer（ADR-0001 决策 2/4） | 状态根 `~/.local/share/rddf-harness/` | 已落地 | `grep -c 'db/' docs/adr/ADR-0001-*.md` | **七目录**（含 `db/`） | `docs/README.md` 的 ADR-0001 行仍写「六目录」⇒ 文档 stale（第 4 节） |
| D-2 | 决策文档自身一致性（ADR-0001..0009 表头） | `docs/adr/*`、`docs/architecture/*` | 部分 | `grep -h '^| Status' docs/adr/ADR-*.md` | 7 篇 Proposed | 签批属 architect；known-gaps #28 六处 stale 已闭合，但需逐篇复核 |

---

### 2.1 缺陷可抓取性（实测，2026-12-05）

**结论：可以抓取。** O 层已有采集机制（`harness/metrics.py` 的 `failure_modes` / `error_classes`），缺的是**分诊、归属路由与优先级策略**。

数据口径（双栏，不混写）：
- **快照口径（可复算）**：2026-11-20 快照 `c4f1e85c…`，窗口 2026-10-12 → 2026-11-19，1,854 sessions / 142,349 工具调用 / 3,157 错误；
- **live 只读口径（不可复算）**：`~/.local/share/opencode/opencode.db`，2026-12-05 读取，窗口 2026-10-12 → 2026-12-05，3,023 sessions / 172,801 工具调用 / 4,237 错误（并发写 ⇒ 无快照哈希，`reproducible: false`）。

| 指标 | 快照（→11-19） | live（→12-05） | 增量 |
|---|---:|---:|---:|
| errors / calls / 错误率 | 3,157 / 142,349 / 2.22% | 4,237 / 172,801 / **2.45%** | errors **+1,080** |
| 执行失败率（去权限/中断/供应商） | 1.08% | **1.24%** | — |
| `tool.input-json` | 35 | **275** | **+240** |
| commit-gate「必须单独成段」拒绝 | 57 | **127** | **+70** |
| `role-gate: 无法从 edit 参数解析目标路径` | 0（top-40 未现） | **33** | **+33（新）** |
| `permission.rejected` | 1,488 | 1,942 | +454 |
| `tool.execution` | 1,035 | 1,221 | +186 |
| `unknown` | 468 | 649 | +181 |

⚠ 窗口起点相同（DB 含 10-12 起的全部历史），所以「增量」= 11-19 → 12-05 新增。

**本次 live 口径新增的三条可修信号（按可修性排序）**：
1. **`role-gate` 解析失败 33 次**（`无法从 edit 的参数解析目标路径（工具契约变更？）⇒ 拒绝写类调用（fail-closed）`）—— **治理面机制**的疑似契约漂移；fail-closed 行为本身正确，但它可能**误拒合法写**，应最先查（归属：治理面机制面 = builder）。
2. **tool input 不可解析为 JSON +240**（`tool.input-json` 35 → 275；top 中 shell 单条 197 次）—— 模型侧低错，重发即可成功；修面 = 工具 schema / prompt（归属：治理面 prompt 或工具层）。
3. **commit-gate 拒绝 +70**（57 → 127）—— 规则已写死仍重复违反；修面 = prompt（归属：治理面）。

**严格归因（rdd-workflow 产品缺陷，2026-12-05）**：对 5,957 次「实际调用 rdd-workflow 代码」的 shell 调用做 exit-code 归因 ⇒ **107 次非零退出 / 31 条带异常**；逐条核后 **0 条新确认的产品缺陷**（候选均为代理 inline/scratch 脚本、相对路径误读、链里 `ls` 的退出码、旧目录布局假设）。⇒ **运行期日志适合抓「代理行为缺陷」（治理面 / 模型侧），不适合给「产品代码缺陷」定案**；后者走产品仓测试/冒烟 + `KNOWN_FAILURES` 基线。已确认的产品缺陷仍是：8 条 guide 回归、#30、#10、#12。

| Top 失败模式（工具: 错误） | 次数 | 分类 | 归属 | 备注 |
|---|---:|---|---|---|
| shell: `permission.rejected` | 1,345 | 设计行为 | — | 无 shell 权限的 agent；占全部错误 47% |
| bash: `No tool named "bash"` | 130 | **低级明显错误** | 治理面 prompt / 工具清单 | 调用了不存在的工具 |
| shell: commit-gate「必须单独成段」拒绝 | 57 | **低级明显错误** | 治理面 prompt | 规则已写死仍反复违反 |
| edit: `Invalid arguments`（path/oldString/newString Missing key） | 95+（46+20+16+13+…） | **低级明显错误** | 模型侧 / 工具 schema | 参数形状错 |
| edit: `oldString` 与 `newString` 相同 | 33 | 低级明显错误 | 模型侧 | 空操作 |
| shell: 输入不可解析为 JSON | 29 | 低级明显错误 | 模型侧 | 重发即可 |
| edit: `Could not find oldString` | 37（19+18） | 低级明显错误 | 模型侧 | 编辑锚点失效 |
| question: 非交互运行不能提问 | 35 | 设计行为（已有停机兜底） | 治理面 | 兜底存在但路径仍被触发 |
| read / shell: `external_directory` 拒绝 | 62（46+16） | 设计行为 | — | 越界读 |
| webfetch 超时 / Command cancelled / aborted / location shutdown | 41 / 37 / 46+ | 环境 | — | 不计缺陷 |
| dispatch: 并发上限 3/3 | 16 | 产品设计行为 | rdd-workflow | 设计上限 |

**可算的结论**：
- 3,157 个错误中，**设计行为 + 环境 ≈ 2,087（66%）**（permission 1,488 + unknown 468 + aborted 127 + provider 4）；剩余 **≈ 1,070（34%）** 可归因（`tool.execution` 1,035 + `tool.input-json` 35）。
- top-25 里「**低级明显错误**」已 **≥ 381 次**（bash 不存在 130 + commit 形态 57 + edit 参数 95 + 空操作 33 + JSON 29 + oldString 37）。
- 这些是**每次会话都在付的税**，且修复**不需要预算、不需要容器** ⇒ 按「低级/明显错误优先」的裁决，应排在容器档之前。
- 采集通道与限制见 `.rddf/roadmap/working-process.md` §4；⚠ **盲区**：known-gaps #30（会话导出器不覆盖 parts 载体 ⇒ 挖掘结果**静默恒零**）⇒ 任何「零缺陷」结论必须先证明采集非空。

### 2.2 2026-12-06 复盘：低错**仍在发生**（首版结论是载体重象，已更正）

⚠ **更正**：本节首版结论「五类低错 2026-11-24 起归零 / role-gate 已闭合」**是错的** —— 它只看了
`session_message.data` 内嵌 parts（老载体，止于 11-24）；**近期活动全在 `session_part` 表**
（新载体，131,367 行，覆盖 11-12 → 12-05）。⇒ 那是「看不见」，不是「已修复」。

**双载体 + 7 天窗口（live 只读，不可复算，仅排序）真值**：

| 类别 | 7 天窗口 | 累计 | 最后发生 | 归属 / 修面 |
|---|---:|---:|---|---|
| **低错合计** | **188**（verdict=present） | — | 2026-12-05 | — |
| `commit-gate 必须单独成段` | **135** | 368 | 2026-12-05 | 治理面 prompt / commit-gate 消息 |
| `role-gate 目标路径解析失败`（edit/write） | **50** | — | 2026-12-05 | 治理面机制面（上游提案待实施） |
| `Found 2 matches for oldString` | 13 | 31 | 2026-12-05 | 工具 schema |
| `commit-gate 取不到 shell 命令` | 13 | 13 | 2026-12-02 | 治理面 prompt |
| `oldString 与 newString 相同` | 7 | 53 | 2026-12-03 | 工具 schema |
| `Could not find oldString` | 7 | 7 | 2026-12-03 | 工具 schema |
| `Invalid arguments for tool` | 5 | 7 | 2026-12-02 | 工具 schema |

窗口分母：errors_in_window 1,374 / calls_in_window 47,856 / roots_in_window 47,856
（全量 errors 4,237 / calls 172,801 / roots 1,379）⇒ **窗口只覆盖了约 8% 的调用量**，故「近期低错 188」
是**下限**，不是全貌。

**本轮结论与后续动作**：

- **DF-005（本仓，已修）**：采集面扩为双载体 + `coverage` 自检 ⇒ 结论不再受载体重象影响。
- **DF-006（本仓，已修）**：规则表补 `role-gate[contract]:` 新消息形态（原漏判到 unknown）。
- **DF-007（跨仓候选，open）**：commit-gate 调用形态 135 次/7 天 ⇒ brief：`.rddf/roadmap/handoffs/DF-007-commit-gate-form.md`。
- **DF-008（跨仓候选，open）**：role-gate 目标路径解析 50 次/7 天（= 上游已批准待实施的提案）⇒ brief：`.rddf/roadmap/handoffs/DF-008-role-gate-target-path.md`。
- **两个 brief 等你裁决**：是否在 `~/.config/opencode` 新建会话执行（治理面：prompt 面 ⇒ architect；机制面 ⇒ builder）。

## 3. 顺序表

| 序 | 候选 | 前置 | 门禁（命令） | 归属 | 预算 | 可开工 |
|---|---|---|---|---|---|---|
| T0.1 | ADR-0006 硬门 (i) 当前口径复核 | — | `grep -n '硬门 (i)' docs/adr/ADR-0006-*.md` | architect | 否 | 是（文档） |
| T0.2 | ADR-0008「既有 run 证据效力」三条件 | 已 Accepted（2026-12-02）⇒ 只做 dated 更正，不重开决策 | `grep -n '既有 run 的证据效力' docs/adr/ADR-0008-*.md` | architect | 否 | 是 |
| T0.3 | 7 篇 `Proposed` 的签批判定 + stale 复核 | oracle → critic | `grep -h '^| Status' docs/adr/ADR-000md`（逐篇） | architect | 否 | 是 |
| T0.4 | 是否另立「终态规格」文档 | **2026-12-05 用户裁决：以现有 2 篇架构 + 9 篇 ADR 为准，不另立** | — | architect + 用户 | 否 | **已裁决** |
| T1.1 | PR 门是否接线 `run_pr_gate` | T0.4 已裁决（无阻塞） | `python3 -m harness.eval.tier_gate --cases-dir harness/criteria/cases` | builder | 否 | 是 |
| T1.2 | capability 试点（10~20 候选） | 审计 + 变红演练 | `python3 -m harness.eval.cli expand-gate --paths <新增 case>` | builder | 否 | 人审工时实算后 |
| T1.3 | 报告字段扩展（`limitations` / 臂切片） | 字段落点定案 | `python3 -m unittest harness.tests.test_report` | builder | 否 | 定案后 |
| T1.4 | 7 条 CS 存量欠账：只登记，不并分母 | — | `grep -c '7' .rddf/improvements/harness-eval-tier-gates.md`（口径行） | architect/builder | 否 | 是 |
| **T1.5** | **缺陷回收与分诊（✅ 已完成并归档 2026-12-06）**：三通道采集 → 分类 → 归属路由 → 「低级明显错误」优先修。**首批候选（live 实测）**：① `role-gate` 解析失败 33 次（新，治理面机制，疑似误拒合法写）；② `tool.input-json` +240；③ commit-gate 拒绝 +70 | 无（只读采集已在仓内；`$0`） | 采集自检（非空证明，防 known-gaps #30 静默恒零）+ 分诊表复核（§2.1 口径） | 本仓（分诊）+ 跨仓（修复需对应仓批准） | 否 | **已完成（2026-12-06 归档）** |
| T2.1 | 容器档 L0a 网络 / L0b 通道 / L0c 镜像 digest | **用户批预算** | — | builder | **是** | 否 |
| T2.2 | 注入物全集 + 探针非空转三件套 | T2.1 | — | builder | 是 | 否 |
| T2.3 | `isolation_ready` 接线 + 容器失败矩阵 | T2.2 | — | builder | 是 | 否 |
| T2.4 | L1 端到端 smoke（≤$0.01） | T2.3 | — | builder | **是** | 否 |
| T2.5 | ④b 真模型证据（对照 run） | T2.4 + 硬门 (i) | `python3 -m harness.eval.cli p1-trigger`（P1 义务） | builder | 是 | 否 |
| T3.1 | R 层提案生成器 + A/B + 回滚演练 | capability ≥30 + ≥3 周有效夜间引用 | `python3 -m harness.eval.p2_refs --file <载体>`（**当前未接 CLI**） | builder | 待定 | 否（挂起） |
| T4.1 | delegate outcome 落盘 | 跨仓获批 | — | opencode 仓 | 否 | 否（本仓无写入面） |
| T4.2 | 会话导出器 parts 载体 | 跨仓 | — | rdd-workflow 仓 | 否 | 否 |
| T4.3 | `.rddf/commit-gate.json` 缺失（治理项） | — | — | 本仓 | 否 | 是 |

### 3.1 规范门 vs 机械门（两栏，不得混写）

| 门 | 类型 | 当前状态 | 事实 |
|---|---|---|---|
| 真模型对照 run | **规范门**（ADR-0006 §1.4 硬门 (i)） | **未满足** | known-gaps #23；本仓无写入面可修（属 E-5 容器档） |
| 隔离 attestation | **机械门** | **可能放行** | `.rddf/state/isolation-feasibility.json` 三键全 true；`harness/eval/feasibility.py::read_attestation` **无 TTL、不校验 `checked_at`**；而 `harness/eval/dual_path_run.py:341` 注释声称「陈旧 attestation 不得放行」⇒ **注释与机制不符**；该文件是否删除 = 用户裁决 |

⇒ **路线不得写「对照 run 被门挡住」**：真跑禁令来自 ADR-0006 硬门 (i) 的规范判断与 known-gaps #23，**不是**来自 attestation 机械门。

### 3.2 不可排入项（显式列出，不排期）

| 类别 | 具体项 |
|---|---|
| 需用户批预算 | T2.1–T2.5（容器档 L0/L1 + ④b 真模型证据） |
| 跨仓无写入面 | known-gaps #1–#10、#30；ADR-0002 的 10 条 Verification（跨仓 delegate 未获批） |
| 需 architect 决策 | #21 R7 消解；tier 语义 / `cap-` 前缀改名（`harness-criteria-prompt.md` 登记的架构口径债）；#26 是否新增 `windows/` 目录；#16 第五 scope；7 篇 `Proposed` 的签批 |
| 判据纪律 | **capability 0 条不得靠 relabel 扩量** —— ADR-0003 决策 6「relabel 不构成员资格，缺口消解才构成」⇒ R 层分子唯一真源 = 该条 |

---

## 4. 已证伪的现状声明（只登记，不改）

| 位置 | 声明 | 实测 | 归属（谁去修） |
|---|---|---|---|
| `harness/README.md`（能力边界段） | capability 正式集 **3** | **0** | architect/builder 文案 |
| `.rddf/state/.planner-handoff.json` | `proposals_ready` 含**已归档** change；capability **4** 与 **3** 并存 | 已归档 | planner（下一版 handoff 修正） |
| `docs/README.md` 的 ADR-0001 行 | 运行数据**六目录** | **七目录**（含 `db/`） | architect |
| `docs/adr/ADR-0009-*.md` Verification 行 | `test_isolation.py` 硬编码 **5/7/6** | 代码基线 **2/1/6**；attestation 全 true 时 **8/7/0** | builder（ADR 正文属 architect） |

⚠ 四处**只登记不改**（越界）。本路线不代改任何架构面 / 被测仓文档；只给出复现命令与归属。

---

## 5. 更新机制

- **单写者**：planner（同一工作树同角色至多一活跃 session，由租约机制保证）。
- **触发条件**：① 任一 ADR 的 `| Status |` 变更；② 新 change 归档；③ `.planner-handoff.json` 变更；④ known-gaps 新增或闭合。
- **留痕**：文末「变更记录」表 **append-only**（不重写历史行）。
- **过期自检命令**（可复跑）：`grep -h '^| Status' docs/adr/ADR-*.md`；`ls .rddf/improvements/*.md | wc -l`；`grep -c '^### [0-9]' docs/known-gaps-and-ownership.md`；`ls openspec/changes/archive | wc -l`。
- ⚠ **证据落点限制**：`.rddf/reviews/**` 与 `.rddf/state/**` **不入库**（`.gitignore` 只放行 `.rddf/roadmap/`、`.rddf/improvements/`、`.rddf/config/`）⇒ 指向它们的证据须标注「换机 / CI 不可复核」，并给出入库替代真源（优先 ADR 条款号 / known-gaps `#N` / slug / 命令）。
- ⚠ **归档 ≠ 入库**：known-gaps #10（`skip_specs: true` ⇒ 归档产物未被 `git add`）⇒ 「已交付」判据不能只看 `openspec/changes/archive/` 目录存在，须结合 `git log`。

---

## 6. 明确不做（路由出去，不是漏掉）

| 不做 | 路由目标 | 依据 | 触发条件 |
|---|---|---|---|
| 改 `docs/architecture/**`、`docs/adr/**` | architect | architect owns | 需要时由 architect 轮处理 |
| 改 `docs/known-gaps-and-ownership.md` | architect / builder（历史多角色写过，**写入归属未裁**） | metis 结论 | 归属裁定后再考虑机读化 |
| 改 `harness/**` | builder | 本路线是文档 | 进入具体 change |
| 跑真模型 | — | 硬门 (i) 未满足 | 硬门满足 + 预算批准 |
| 代批预算 | 用户 | 容器档 L0/L1 与 ④b 需批准 | 用户批准 |
| 新建 openspec change / 写 `proposal.md` | rdd-builder P0 | 增强层工件归属 | 用户批准立项后 |
| 覆盖 `.rddf/roadmap/README.md` | — | 它是追加式日志 | — |
| 以 `path:line` 作唯一锚 | — | 行号会漂移（先例：known-gaps #22 条目的行号已位移） | 一律用 ADR 条款 / `#N` / slug / 命令 |

---

## 7. 验收（本文件自身）

- [ ] §2 恰好 **15** 个数据行：`grep -c '^| [OERD]-[0-9]' .rddf/roadmap/implementation-route.md` = 15
- [ ] 每行有**只读**判据命令，且当前输出已记录
- [ ] §1.3 计数基线全部可复跑，期望值与实测一致
- [ ] §3 每行标注「归属 / 预算 / 可开工」三态；§3.2 不可排入项齐全
- [ ] 状态词表只用五值；**未**把 ADR Verification 勾选框或 ADR 元数据行当判据
- [ ] 未决问题只登记，未写成已决
- [ ] 变更记录表 append-only

---

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-12-05 | v1 首版：七列全填矩阵（架构要素 × 落点 × 状态 × 缺口 × 归属 × 前置 × 顺序） | — |
| 2026-12-05 | v2 按 metis 1 轮结论重写：① 缩为「状态判据表 + 顺序表」，缺口/落点只引用不复述；② 状态词表改五值并写死两个被证伪的判据（Verification 勾选框、ADR 元数据行）；③ 加计数基线与行数断言；④ 拆「规范门 vs 机械门」并登记 attestation 残留事实；⑤ 加「已证伪的现状声明（只登记不改）」；⑥ 加更新机制、落点权限登记、证据落点限制 | `.rddf/improvements/harness-implementation-route.md` §metis 结论（P0 1–9、P1 10–14、P2 15–16） |
| 2026-12-05 | v3 追加：① T0.4 已裁决（以现有 2 篇架构 + 9 篇 ADR 为准，不另立终态规格）；② 新增 O-5「缺陷回收与分诊」行（行数 14→15）；③ 新增 §2.1 缺陷可抓取性实测（快照口径）；④ 新增 T1.5 轨道（$0，先于容器档） | 用户 2026-12-05 裁决 + `harness.metrics.compute()` 只读复算 |
| 2026-12-06 | v4 追加：① 新增 §2.2 复盘（低错五类 11-24 起归零）；② O-5 行补 live 复跑状态与配套文档指针；③ 新增 DF-001/002/003/004 记录（`.rddf/roadmap/defect-findings-2026-12-06.md`）与跨仓闭环规程（`cross-repo-closure-sop.md`）；④ DF-004 已在代码中修复（exit 面分段数组形态漏排除代理脚本） | live DB 只读复跑 + 上游 git 历史核对（`e07024c`/`57e7223`/`e2eb59f`/`6b7e1e9`/`4a9f2a9`） |
| 2026-12-06 | v5 更正：① §2.2 首版结论「低错归零 / role-gate 已闭合」是**载体重象**（只读 `session_message`，漏 `session_part`）⇒ 全面更正为双载体真值（7 天窗口低错 188）；② DF-003 已落地并归档（`openspec/changes/archive/2026-12-06-harness-defect-triage-window/`）；③ 新增 DF-005（采集面，已修）/ DF-006（规则表，已修）/ DF-007 / DF-008（跨仓候选 + handoff brief） | 双载体 live 复跑 + `session_part` 载体实测 |
