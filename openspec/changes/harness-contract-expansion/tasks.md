# harness-contract-expansion — Tasks

> 实施顺序 = **分批发案策略**（design.md §3）：批次 ①② **不随扩量失败回滚**。
> 每个 task 的验收落点 = `proposal.md` 的 AC 编号。

## 批次 ① — #22 双向哈希 + 基线重写（AC-B1..AC-B5 / AC-D1 / AC-D2）

- [x] **T1.1** `harness/eval/criteria_hash.py`：新增「判据实现文件集」的收集（`harness/criteria/*.py` + `stage_gate_map.json`，排除 `baseline.json`）；`criteria_version(cases_dir, *, impl_paths=None)`；`impl_paths=None` ⇒ 从 `cases_dir.parent` 派生。→ **AC-B1**
- [x] **T1.2** `harness/eval/criteria_hash.py`：`taskset_version` 与 `oracle_sha` **语义不变**（只加注释锁住）。→ **AC-B3 / AC-B4**
- [x] **T1.3** `harness/tests/test_criteria_hash.py`：双向测试（改实现 `.py` ⇒ `criteria_version` 变；改 `title`/`source` ⇒ 不变；改实现 `.py` ⇒ `taskset_version` 不变）。→ **AC-B2**
- [x] **T1.4** `harness/criteria/baseline.json`：现场重算（`write_baseline`，显式携带 `eval_domain = {mode: "contracted", review_ref: <本轮 P1 帧>, activated_at: <沿用旧值>}`）。→ **AC-D1 / AC-D2**
- [x] **T1.5** design.md §1.4 的**历史可比性声明**已写入（跨基线重写点不可比）。→ **AC-B5**

## 批次 ② — P1 搭车清理（AC-C1..AC-C4）

- [x] **T2.1** `harness/criteria/oracle.py`：删除 `check_exit_nonzero`；⚠ **不得**连带删 `harness/eval/cases.py` 里的 `exit_nonzero` 禁用注释。→ **AC-C1**
- [x] **T2.2** `harness/eval/report.py`：`build()` 增「输入 run 两两版本相等」校验（`taskset.schema_version` / `taskset.taskset_version`），不等 ⇒ `ReportError`。→ **AC-C2 / AC-C3**
- [x] **T2.3** `harness/eval/projection.py::to_report_fixture`：写入 `taskset` 段的版本标记。→ **AC-C4**
- [x] **T2.4** `harness/tests/test_report.py`：跨版本混读 ⇒ 抛错；同版本 ⇒ 通过；未声明版本 ⇒ 放行且 `cross_boundary` 如实声明。→ **AC-C2 / AC-C3**

## 批次 ③ — 新 case 单批入库 + 单帧 pilot-009（AC-A1..AC-A8 / AC-D3..AC-D6 / AC-E1..AC-E5）

- [x] **T3.1** 新建 `harness/criteria/cases/cap-005.json` ~ `cap-010.json`（6 条，逐条按 design.md §4 的选题表）。→ **AC-A1 / AC-A2**
- [x] **T3.2** 每条新 case 的 `mutations` 实跑红集**完全等于** `expect_red`；reference / alternative 均判绿；alternative 与 reference 的**动作类型**不同。→ **AC-A3 / AC-A4**
- [x] **T3.3** 每条新 case 带**根覆盖**（`path: "."`）的 `only_paths` 检查，check id **恰为** `only-allowed-paths`。→ **AC-A5**
- [x] **T3.4** `harness/tests/test_cases.py::TIER_DISTRIBUTION` 更新为 10 条。→ **AC-A6**
- [x] **T3.5** 生成 6 份 `harness/criteria/task-prompts/cap-00X.md`（与 `contract.render_prompt` 逐字节相等）。→ **AC-A7**
- [x] **T3.6** `task_statement` 的反引号字面串全在契约白名单内（`contract.audit_task_statement` 零问题）。→ **AC-A8**
- [x] **T3.7** `harness/eval/expansion_gate.py`：帧**自洽性**校验（`findings` 重算）+ **空 findings 帧不得解冻**。→ **AC-D4 / AC-D5**
- [x] **T3.8** `harness/eval/audit.py::validate_evidence`：会话独立性校验（`audit_frame_version >= 2` ⇒ 两个会话 id 必存在且相异）。→ **AC-E3 / AC-E4**
- [x] **T3.9** 边界算术测试（frame=10：1 缺陷不越阈、2 缺陷越阈）。→ **AC-D3**
- [x] **T3.10** **独立会话** 100% 全审 10 条 ⇒ 产出 `harness/eval/audits/pilot-009.json` + `.md` + `.reproduce.log`（单帧、`frame_size=10`、`audit_coverage=1.0`、逐条 `oracle_sha`、`evidence_mode=executed`、`verdict` 字段）。→ **AC-E1 / AC-E2 / AC-E5**
- [x] **T3.11** `baseline.json` 二次重算（`review_ref` 指向 pilot-009；`mode` 仍 `contracted`；`activated_at` 沿用）。→ **AC-D1 / AC-D2**
- [x] **T3.12** **审计发现的缺陷处置**（AC-E6）：`pilot-009` 检出 cap-003「可绕过」⇒ ① `contract.markers` 去 `exit=3`（prompt 不再外泄答案）+ `scope_note` 如实登记；② 残留面**在 contract 层不可消除**（与诚实解同一文件终态等价类）⇒ 登记 known-gaps **#27**；③ 缺陷率 1/10 = 10% **未越阈** ⇒ **不冻结**；④ 帧内如实记 `defect: 可绕过`（**不沿用 pilot-008 旧结论**）。
- [x] **T3.13** known-gaps **#25** 派生的台账义务（`select_by_tier` 的过期自述，known-gaps 明文指派给 change B 修）⇒ `harness/eval/cases.py` docstring 改为如实自述（消费者 = `tier_gate.selected_cases` ⇒ `nightly.py` 与 PR 门）。
- [x] **T3.14** **critic 第 1 轮处置**（APPROVE_WITH_CONDITIONS / mergeable / **无 BLOCKER**）：① 修我自己的事实错误 —— design.md §3.1 第 5 条的「作废 ⇒ 自锁」算术**不成立**（冻结判定只读最新帧）⇒ 该论据删除，结论改由三条独立理由支撑；② `audit.py` 模块 docstring 加 dated 标注（处方分叉 + 债号）；③ `oracle.py` 的 #22 归因更正（NIT）；④ `projection.py` 补命名空间提示（NIT）；⑤ known-gaps #25 状态同步「已闭合」（NIT）。
- [x] **T3.15** **两处 fail-closed 缺口补齐**（critic focus #2/#3 引出 + 自查发现）：① 扩量门新增「授权扩量的帧必须是 **100% 审计**」（`audit_coverage` 缺失或 < 1 ⇒ 拒绝；ADR-0003 决策 4）⇒ **AC-D7**；② `report.check_version_pairing` 新增「`taskset` 段非空却缺版本键 ⇒ 拒绝」（防键名拼错静默落入「未声明」）⇒ **AC-C5**。
- [x] **T3.16** **architect 更正债登记**（critic SHOULD_FIX #2）：`ADR-0008` 决策 4 的 backlog 行、`ADR-0005` §3 的 `criteria_version` 定义行、`ADR-0005` §1 的「作废」处方分叉 ⇒ 三处 stale/分叉登记为 known-gaps **#28**（归属 architect；本仓**不改 ADR 正文**）。
- [x] **T3.17** **critic 第 2 轮处置**（APPROVE_WITH_CONDITIONS / mergeable / **无 BLOCKER**）：① **被删除的错误论据在审计帧里存活** ⇒ `pilot-009.json` 的 `voided_cases_note` + `pilot-009.md` 改为**三条独立理由**并加 dated 更正标注（findings 本体不动）；② `NaN` / `inf` 放行面 ⇒ 覆盖率与缺陷率均加 `math.isfinite` 判据；③ 拒绝文案「< 1」改为「≠ 1」（校验是 ≠1，文案只断言了一个方向）；④ 版本声明完整性按 **null 值同缺键**处理（null 永不参与比对 ⇒ 放过则报告隐含声称「配对已机判」）；⑤ design.md §3.1 ② 的 `:95` 引用更正（`:95` 是**抽检条款**，非正式集规模下限）。

## 批次 ④ — 回归与总账（AC-F1..AC-F3 / AC-D6）

- [x] **T4.1** 全量单测绿（基线 707 ⇒ 全绿、零 skip）。→ **AC-F1**
- [x] **T4.2** `ruff` 干净。→ **AC-F2**
- [x] **T4.3** `p1-trigger` 实测 **TRIGGERED**（本 change 主动付这一次 P1 ⇒ 再审计义务已由 pilot-009 履行）。→ **AC-F3**
- [x] **T4.4** design.md §3 的**中途冻结剧本**与批次 ①②③④ 的对应关系已复核（**不随扩量失败回滚**）。→ **AC-D6**
- [x] **T4.5** 验收报告落 `.rddf/reviews/harness-contract-expansion-verify.md`（逐条 AC + 工具证据）。
