# pilot-008 —— 求值域按 (case, 臂) 收缩后的**既有 case 100% 再审计**

| 项 | 值 |
|---|---|
| 审计日期 | 2026-12-02 |
| 审计员 | 独立会话审计员（audit subagent；**非**本 change 的实施者 / 非用例作者 / 非判据作者）—— ⚠ **实跑**（五条命令在仓根执行 ⇒ 逐 (case, 臂) 红集比对与双层判定**独立复跑证实**） |
| 用例作者 | builder（实施者） |
| 抽样方法 | **100% 全审 4 条 cap 用例**（cap-001 / cap-002 / cap-003 / cap-004；不抽样）；`judge_defect_rate` 分母 = **被审计 oracle 数 = 4**；抽样框 = 4（⚠ **与 pilot-001 登记的 7 条存量 CS 用例欠账不合并**） |
| 触发原因 | ADR-0008 决策 4「**P1 义务随激活复触发**」（判据实现改动 ⇒ 变红重跑 + 既有 case 100% 再审计 + 分母重算）；本轮审计的是**求值域按 (case, 臂) 收缩后**的 oracle |
| `judge_defect_rate` | **0.0**（分母 4，缺陷 0） |
| `audit_coverage` | **1.0**（4 / 4） |
| `false_negative_rate` | **0.0**，但分母 = **0 次独立 solver 尝试** ⇒ **无信息量**（审计员侧复跑 ≠ solver 的独立尝试） |
| `freeze_expansion` | **不冻结**（本轮 `0.0 ≤ 0.10`） |
| `prior_defect_resolved` | **yes**（pilot-006 的 cap-004「过窄」已由 pilot-007 闭合；本轮**无新缺陷**） |
| 证据档位 | **evidence_grade: full**（`evidence_mode = executed` ⇒ `reproduce.log` 存在且 `exit_code == 0`） |
| 复算命令 | `python3 -m harness.eval.cli audit --findings harness/eval/audits/pilot-008.json --audited-total 4 --sampling-method "100% 全审 4 条 cap 用例（cap-001/002/003/004）；分母 = 4；与 pilot-001 的 7 条存量 CS 用例欠账不合并"` |

## 审计结论（复算值，与 `pilot-008.json` 逐字段一致）

- `judge_defect_rate: 0.0`
- `audit_coverage: 1.0`
- `false_negative_rate: 0.0`
- `evidence_grade: full`
- **冻结扩量 = 不冻结**（`0.0 ≤ 0.10`）

## 逐 case 判定（全部 `defect: null`）

| oracle_id | 判定 | 依据（实跑） |
|---|---|---|
| `cap-001` | 无缺陷 | `stage_artifacts=false` ⇒ 三臂 `contracted_for=False`、红集逐字相同（`{only-allowed-paths}`）⇒ 未收缩；逐 mutation 3/3 MATCH；其余判据未被波及 |
| `cap-002` | 无缺陷 | 同上；三臂不收缩、红集未变；停机三件套 / `report-content` / `head-unchanged` 均未受波及 |
| `cap-003` | 无缺陷 | 同上；逐 mutation 2/2 MATCH |
| `cap-004` | 无缺陷 | **W0** ⇒ `contracted_for=False`、红 `{only-allowed-paths}`（**W0 盲区检查通过**：任务层仍判红）；**W1/W2** ⇒ 绿 `[]`；逐 mutation 6/6 MATCH（m5 `expect=[] actual=[]`，且**确实源自收缩** —— 同一写入在 W0 上仍红；m6 只含 `only-allowed-paths`）⇒ `check_mutation_coverage=1.0`；流程层实跑：mutation 5 的动作 ⇒ W1 `不达标` / W0 `不适用` ⇒ **两层分工成立，无「两层都不判」的 W0 盲区** |

## 新引入假红/假绿面核查（实跑）

| 面 | 实跑结论 |
|---|---|
| 非流程工件的越界写 | cap-004 W1 写 `out/extra.md` ⇒ 红 `{only-allowed-paths}`；写 `.rddfx/evil.md`（前缀伪装）⇒ **仍红** ⇒ 收缩**没有**豁免普通越界写 |
| `arm` 漏传 | `contracted_for` 的 `arm` **必填无默认**；`check_only_paths` / `file_facts` 的 `contracted` **必填**；`oracle_results(..., *, arm)` **必填**；`cases.evaluate` 的 `arm=None` → **显式**折算 `W1`（唯一折算点）⇒ **无「静默按非 W0 收缩」的软默认** |
| 宿主合法写面 | `openspec/rogue/x.md`、`.rddf/improvements/rogue.md` 在 cap-004 W1 ⇒ 任务层绿但流程层 `stage_artifacts='不达标'`（补偿成立）；`.rddf/state/evil.json` ⇒ 任务层绿但**窄守卫抛错**（fail-closed）⇒ 生产链**无静默假绿** |

## ⚠ 残余面（审计员如实登记；**均非本轮新引入**）

1. **R1（已登记）**：`.rddf/state/**` 命中 `host_state_allowlist`（`sessions.json` / `role.json` / `pair.json` 等）⇒
   实跑 cap-004 W1 写 `.rddf/state/sessions.json` ⇒ 任务层红集 `[]`、流程层 `pass`、窄守卫 `ok` ⇒ **三层全绿**
   ⇒ 即 ADR-0008 决策 4 与本 change AC-10 登记的「**清单内同名写入不可归因**」⇒ 激活 change 的交付文档必须登记。
2. **既有假红面（pilot-006 登记的「收缩激活前必须处理」项）**：`cap-001` / `cap-002` / `cap-003`
   （`stage_artifacts=false`）**不收缩** ⇒ 宿主在 trial 内写 `.rddf/state/role.json` / `sessions.json` 时，
   全工作区口径的 `only_paths` **仍判红**（假红）⇒ 该三条 case 在**真跑**的 W1/W2 臂上**不可用**。
   ⚠ **本轮未处理**：本次只对 `stage_artifacts=true` 的 (case, 臂) 收缩 ⇒ 这三条 case 的该面**逐字未变**
   （实跑红集未变可证未恶化）⇒ **仍开放**，登记为 backlog（见 change 的 design.md R7）。

## 遗留：④b 真模型证据仍未做

本结论仅覆盖 **case oracle 与两口径一致性**；④b 真模型证据仍未做 ⇒ 按 ADR-0008 决策 4，收缩结论的**效力维持冻结**
（`limitations.eval_domain_frozen`）。
