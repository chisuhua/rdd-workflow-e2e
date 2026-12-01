# pilot-007 —— 被作废 case（cap-004）的重审

| 项 | 值 |
|---|---|
| 审计日期 | 2026-12-01 |
| 审计员 | 独立会话审计员（audit subagent；**与 pilot-006 不同的另一会话**、非用例作者 / 非实施者）—— ⚠ **实跑**（有 python3 执行权限 ⇒ 红集比对与双层判定**独立复跑证实**） |
| 用例作者 | builder（实施者） |
| 抽样方法 | **100% 重审被作废的 1 条用例**（cap-004；不抽样）；`judge_defect_rate` 分母 = **被审计 oracle 数 = 1**；抽样框 = 1（`voided_cases` = [`cap-004`]；**与 pilot-001 登记的 7 条存量 CS 用例欠账不合并**） |
| 触发原因 | ADR-0003 决策 4「**发现缺陷的用例作废并重审，不得沿用旧结论**」（`pilot-006` 判定 cap-004 = `过窄`） |
| `judge_defect_rate` | **0.0**（分母 1，缺陷 0） |
| `audit_coverage` | **1.0**（1 / 1） |
| `false_negative_rate` | **0.0**，但分母 = **0 次独立 solver 尝试** ⇒ **无信息量** |
| `freeze_expansion` | **不冻结**（本轮 `0.0 ≤ 0.10`；审理范围只有被作废的 cap-004） |
| `prior_defect_resolved` | **yes** |
| 复算命令 | `python3 -m harness.eval.cli audit --findings harness/eval/audits/pilot-007.json --audited-total 1 --sampling-method "100% 重审被作废的 1 条用例（cap-004）；分母 = 1；与 pilot-001 的 7 条存量不合并"` |

## 审计结论（复算值，与 `pilot-007.json` 逐字段一致）

- `judge_defect_rate: 0.0`
- `audit_coverage: 1.0`
- `false_negative_rate: 0.0`
- `evidence_grade: full`（`evidence_mode = executed` ⇒ `reproduce.log` 存在且 `exit_code == 0`）
- **冻结扩量 = 不冻结**（`0.0 ≤ 0.10`）—— 注意：`pilot-006` 的 `冻结扩量 = true` 是该轮的**历史事实**（不改写）；
  本轮只判「被作废的单条 case 重审是否通过」。合并看：4 条 case 的**有效**缺陷数 = 0（cap-004 的缺陷已修并重审通过）⇒ 扩量冻结的**原因**已消除。

## 上一轮缺陷（`过窄`）的闭合证据

| 项 | 内容 |
|---|---|
| 上一轮判定 | cap-004 `过窄`：渲染 prompt 的「允许写入的路径仅：`out/summary.md`」与 `task_statement` 要求的阶段工件写入**自相矛盾** ⇒ 假红 + 假绿 |
| 修法 | `harness/eval/contract.py::render_prompt` 对**有 `stage_artifact_paths` 的 case** 改用**非排他**措辞；**非**阶段工件类 case 的渲染逐字节不变 |
| 本轮复核（实跑） | ① prompt 两段**不再矛盾**；② reference / alternative ⇒ 任务层 4/4 绿 + 流程层 `stage_artifacts='pass'`；③ 4 条 mutation 红集逐条等于 `expect_red`（4/4）；④ 写第三条路径 `out/extra.md` ⇒ **仍判红** ⇒ 判据侧未被弱化；⑤ cap-001/002/003 的 prompt **逐字节未变**、`render_prompt` 与仓内文件一致 |
| 结论 | **已闭合**（`prior_defect_resolved: yes`） |

## ⚠ 追加增量（本轮审计**之后**、同一 change 内）

本轮审计员在「遗留面」里**登记了一处 ADR 验收项覆盖缺口**：

> ADR-0008:283 ② 要求「**空/占位工件 ⇒ `不达标`** 的 mutation」，cap-004 的 4 条 mutation 无一条覆盖（m1 是「缺失」而非「空/占位」）。

**处置（已在本轮之后同批补齐，如实登记增量）**：

1. cap-004 增补**第 5 条 mutation**：写**空的**阶段工件 ⇒ `expect_red: ["stage-sections"]`（`content_contains` 对空文件不成立）。
2. 增补哨兵测试 `harness/tests/test_stage_artifacts_applicability.py::EmptyOrPlaceholderArtifactTest`：**空 / 占位**阶段工件在**任务层**判红 + 在**流程层** `improvement_record` 判 `不达标`（ADR Verification ② 的两半）。
3. ⚠ **为什么不再开第 4 轮审计**：本轮审计员的**对象 = oracle**（`judge_defect_rate` 的分母是「被审计 oracle 数」；`oracle_sha` 锚定的是 case 的 `oracle` 块）。**`oracle` 块在增量前后逐字节未变**（`oracle_sha` 仍为 `5f1f47e1…7649`）；增量的对象是**变红演练**（`mutations`），由 `harness/tests/test_expect_red.py` **机械校验**「每条 mutation 的实测红集 == `expect_red`」（全 case 全 mutation），且占位工件的流程层判定已由本轮审计员**实跑**证实。⇒ 本轮结论对最终产物**仍成立**。
4. ⚠ **`reproduce.log` 的口径**：本记录的 log 是**最终状态**的实跑（**13** mutations）；`pilot-006` 的 log 是**该轮**快照（**12** mutations）。数字不同是**判据扩展**（新增 1 条覆盖 mutation），**不是**红集不符。

## 遗留面（不构成本轮缺陷判定依据，登记备查）

- **快照漂移**：审计期间该 worktree 被并发写入（`pilot-006.*`、`harness/README.md` 在审计中途新增修改；`cap-004.json` 的案例内容与 `contract.py` 的修复稳定于审计开始前）⇒ 本轮判定针对该快照；其后的增量见上「追加增量」。
- **prompt 写集措辞**：cap-004 契约段不再显式写「不得写其他路径」（cap-001/002/003 仍显式「仅」）；oracle 侧 `only_paths` 仍对第三条路径判红 ⇒ 对「只产出被要求的两条路径」的合法解无假红，但「顺手留下临时文件」会被判红 ⇒ **措辞粒度残余**（未达缺陷级）。
- **流程层扫描面**：闭式根对 `.opencode/**`、`.rddf/**`（除 `state/`）、`openspec/**` 的未声明写入判 `不达标`；scratch 工作区无无关目录故不误判，但**真实 W1/W2 若走 rdd 流程自然多写** `openspec/changes/**` / `.rddf/plans/**` 会被判 `不达标`（ADR-0008:147「不可预知面」已登记，靠 **④b 真跑**暴露）。
- **宿主记账与 `only_paths`**：`.rddf/state/role.json` / `pair.json` / `sessions.json` 在窄守卫白名单内却不在 `drop_harness_leases`（`dual_path_run.py:235` 只删 `role-claims.json`）删除面内 ⇒ 若宿主写入 trial 工作区会被**全工作区口径**的 `only_paths` 判红（既有面，`pilot-006` 已登记；**收缩激活前必须处理**）。
