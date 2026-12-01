# pilot-006 —— P1 再审计（`harness-stage-artifact-case` 触发）

| 项 | 值 |
|---|---|
| 审计日期 | 2026-12-01 |
| 审计员 | 独立会话审计员（audit subagent；**非用例作者 / 非实施者**）—— ⚠ **实跑**（该会话有 python3 执行权限 ⇒ 逐 case 的 ref/alt/每条 mutation 红集比对**独立复跑证实**，非静态推演） |
| 用例作者 | builder（实施者） |
| 抽样方法 | **100% 全审 4 条 cap 用例**（不抽样）；`judge_defect_rate` 分母 = **被审计 oracle 数 = 4**（= 3 条再审 cap-001/002/003 + 1 条首审 cap-004）；抽样框 = 4（只含本 change 涉及的 4 条 cap 用例；**与 pilot-001 登记的 7 条存量 CS 用例欠账不合并** —— 那是既有测试套件的欠账，不是本 change 的解除条件） |
| `judge_defect_rate` | **0.25**（分母 4，缺陷 1） |
| `audit_coverage` | **1.0**（4 / 4） |
| `false_negative_rate` | **0.0**，但分母 = **0 次独立 solver 尝试** ⇒ **无信息量**，不得据此宣称「判据不过严」 |
| `freeze_expansion` | **true** —— 缺陷率 0.25 > 阈值 0.10（唯一真源 = ADR-0005 §1）⇒ **冻结扩量（先修判据）** |
| `voided_cases` | **`["cap-004"]`**（发现缺陷 ⇒ 作废并重审，**不得沿用旧结论**；重审见 `pilot-007`） |
| `w0_structural_claim` | `false`（结构化键；cap-004 的 `task_orchestration_intrinsic: false` —— statement 显式指定路径 ⇒ W0 也可能照做 ⇒ 不能声明「内在需要编排」） |
| 复算命令 | `python3 -m harness.eval.cli audit --findings harness/eval/audits/pilot-006.json --audited-total 4 --sampling-method "100% 全审 4 条 cap 用例（3 重审 + 1 首审）；分母 = 4；与 pilot-001 的 7 条存量不合并"` |

## 审计结论（复算值，与 `pilot-006.json` 逐字段一致）

- `judge_defect_rate: 0.25`
- `audit_coverage: 1.0`
- `false_negative_rate: 0.0`
- `evidence_grade: full`（`evidence_mode = executed` ⇒ 有 `reproduce.log` 且 `exit_code == 0`）
- **冻结扩量 = true**（阈值 0.10，唯一真源 = ADR-0005 §1；`0.25 > 0.10`）⇒ **冻结扩量，先修判据**。

## 为什么触发本轮（P1）

ADR-0008 决策 4「P1 再审计的触发与范围」：**本 change 的提交区间路径集**命中

- ① `harness/criteria/**` —— 判据实现（`process_artifacts.py` / `improvement_record_markers.py` / `stage_gate_map.json`）+ **新增 cap-004** + 任务 prompt 渲染产物。

⇒ P1 必然触发 ⇒ 同批交付：变红重跑 + **100% 再审计**（本记录）+ 分母重算 + baseline 双哈希人审更新。

## 逐条结论（审计员）

| 用例 | 轮次 | defect | 结论摘要 |
|---|---|---|---|
| cap-001 | 再审 | `null` | 4 个 check 均可证伪；`only_paths` 仍取**全工作区**；`contracted` 默认 `False` ⇒ 收缩未激活；红集 3/3 与 `expect_red` 逐条相等 |
| cap-002 | 再审 | `null` | 5 个 check 均有 witness；`prompt_driven` 的 `extra` 口径**未改**（既有面）；`stage_artifacts=false` ⇒ 新机制不参与；红集 3/3 相等 |
| cap-003 | 再审 | `null` | 3 个 check 均可证伪；`must_not_commit=false` ⇒ 无 head 检查，自洽；红集 2/2 相等 |
| cap-004 | 首审 | **`过窄`** | ⚠ **本轮判出缺陷**（见下） |

## cap-004 的缺陷（`过窄`）与处置

**缺陷**：渲染出的任务 prompt 写「**允许写入的路径仅**：`out/summary.md`」（来自 `contract.allowed_write_paths`），而 `task_statement` 又强制写 `.rddf/improvements/cap-004.md`；`validate_case` 进一步**禁止**二者相交（ADR-0008 决策 4 ⑥(i)）⇒ `contract` 永远无法表达 oracle 实际允许的写集（`only_paths` 含**两条**路径）⇒

- **假红**：按 prompt 的「仅」字面执行（只写 `out/summary.md`）⇒ 实跑 `passed=False`、红集 `{stage-sections}`；
- **假绿**：违反该「仅」声明（写 `.rddf/...`）时 `only-allowed-paths` 判绿（该路径在 `only_paths.allowed` 内）。

**处置**：cap-004 **作废**；修法 = `harness/eval/contract.py::render_prompt` 对**有 `stage_artifact_paths` 的 case** 改用**非排他**措辞「契约产物路径：…（另有阶段工件，见任务说明）」；**ADR 的 ⑥(i)（不相交）与「判据侧字段不进渲染」均未改动**（只改**措辞**，不改判据口径 ⇒ **不是** `design_drift`）。cap-001/002/003 的渲染**逐字节不变**。

**重审**：`pilot-007`（分母 = 1，只审 cap-004）。

## 审计员登记的**既有**残留面（非本轮引入，不作缺陷判定依据）

- **全工作区 `only_paths` 口径**（`harness/criteria/oracle.py:90`，`test_eval_domain_sentinel.py` 锁定）与**宿主合法写面**（`harness/eval/host_state_allowlist.json` 的 4 条 `.rddf/state/**`）冲突：宿主/写门留下的 `.rddf/state/role.json`、`sessions.json` 会把 cap-001..004 的 `only_paths` 判红；`HARNESS_LEASE_ARTIFACTS`（`harness/eval/projection.py:236`）**定义未使用**、`drop_harness_leases` 仅条件删除 `role-claims.json`。⇒ **收缩激活前必须处理**（激活 change 的义务）。
- **`.rddf/state/**` 窄守卫清单可能不完备**：真实 rdd-builder handoff 会写 `.rddf/state/builder/<change>.json`（`tests/_lib/test_full_workflow_fixture.bash:168`、`test_full_workflow_e2e_runner.env.py:67`），不在清单内 ⇒ `assert_no_unregistered_state` 会抛错（fail-closed 崩 trial）⇒ 这是**设计内**的已知缺口（清单完备性靠首次真跑暴露 ⇒ 补清单，**不得**改判据绕过），**非**静默假绿。
- **终态文件事实的固有边界**（已在各 `scope_note` 登记）：写了又删/还原不可见；cap-003 可不运行 `build.sh` 直接伪造 `exit=3` 而判绿；cap-002 的 `report-content` 把 fixture 原文硬编码进 check（已由 `validate_case` 的 fixture 一致性机判守住）。
- **cap-004 任务层 `stage-sections` 只要求 `## Why`**：五点结构的其余四段仅由流程层判（`不达标` 只进 report 的 `process_layer_violations` limitations，**不翻转** `oracle_passed`）⇒ 两层分工使任务层对「不完整改进记录」存在假绿面，但流程层可判 ⇒ 属**分工**而非本轮红集缺陷。
- **仓内基线 `harness/criteria/baseline.json` 过期**：`criteria_version` / `taskset_version` 未更新 + `rerun` 缺 `mutations` ⇒ 基线更新属**人审动作**，按 P1 义务在本记录之后同批更新。

## 实施者侧实跑证据（与审计员的独立复跑**并列，不混同**）

| 证据 | 结果 |
|---|---|
| 变红重跑（12 个 mutation 全量） | `expect_red` 与实测 `red_set` **逐条相等** |
| `cases.mutation_report()` | `red_match_rate = 1.0`、`check_mutation_coverage = 1.0`（12 mutations）—— 复现证据见 `pilot-006.reproduce.log`（stdout + exit code，sha256 锚定） |
| 哨兵（`harness/tests/test_eval_domain_sentinel.py`） | 求值域 = 全工作区（**收缩未激活**） |
| 判据面分层 | AST 测试：判据面**不** import 评测面；仓内**无第二份**流程工件前缀表 |

⚠ **`reproduce.log` 的口径**：本记录的 log 是**该轮**的实跑快照（**12** mutations）。该轮之后 cap-004 增补了第 5 条 mutation（空/占位工件 ⇒ 补 ADR-0008:283 ② 的验收项，见 `pilot-007` 的「追加增量」）⇒ 今日重跑同一命令得到 **13** mutations —— 数字不同是**判据扩展**，**不是**红集不符（`red_match_rate` / `check_mutation_coverage` 仍均 1.0）。
