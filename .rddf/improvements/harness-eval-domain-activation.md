---
优先级: P1
来源: "ADR-0008 决策 4（2026-12-02 激活修订：按 case 作用域 + 条件式生效 + 效力冻结）+ 用户 2026-12-02 裁决「路线甲：$0 激活，明写『收缩保持冻结』」+ planner-handoff next_sprint_candidates（收缩激活 change）"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-12-02 归档）"
---

**优先级**: P1 | **来源**: ADR-0008 决策 4（2026-12-02 激活修订）· 用户裁决 · planner-handoff
**阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/adr/ADR-0008-dual-path-comparison-measurement-contract.md` 决策 4（求值域收缩 · 四条门槛 · 跨边界不可比 · 生效门槛）
**前置**: 门槛①–③ 已闭合（`cap-004` + `harness-stage-artifact-case` + `harness-eval-domain-contraction`）；门槛④ 随激活**复触发**
**状态**: 已完成并归档（2026-12-02 归档；drafted 2026-12-02）

## Why

ADR-0008 决策 4 的「任务层 oracle 求值域收缩」**前置件全部就绪**，但**从未激活**：
`harness/criteria/oracle.py::check_only_paths` 的默认仍是 `contracted=False`（= 求值域 = 全工作区），
且**生产链三处**（`oracle.py:90` 默认值 / `:137` 从不传 / `cases.py:301` + `projection.py:86` 的调用）**全部**走全工作区口径。

⇒ 不激活的代价（ADR 门槛① 的原始论证）：`only_paths` 把**正常写阶段工件的臂**在**到达**比较域之前就判任务失败
⇒ 与「流程工件不计入任务层比较域」**自相矛盾** ⇒ 现有 case 的任务层结论对 W1/W2 **系统性偏负**。

⇒ 但**不得**用「全局收缩」激活（oracle 第 1 轮 REJECT 的最重一条）：`cap-001` / `cap-003` 的
`process_layer` 是**双 false** ⇒ 收缩后任务层豁免流程工件、流程层该类判「不适用」、窄守卫只管 `.rddf/state/**`
⇒ 在这两个 case 里写 `.opencode/x` **两层都不判** ⇒ **真实检测盲区**。

⇒ 用户 2026-12-02 裁决：**路线甲** —— $0 激活（不补 ④b 真模型证据的模型预算），
且**必须**在产物里明写收缩结论的**效力冻结**（对冲在真实模型下未验证）。

## What Changes

**判据面**（口径规则的唯一落点）：

- `process_artifacts.contracted_for(process_layer, arm) -> bool`（纯函数；`arm` **必填**；**缺键 / 非 bool ⇒ 抛错**，不得 `.get(..., False)` 静默）；
- `oracle.check_only_paths(..., contracted: bool)` **删掉默认值**（改必填关键字）⇒ 漏传 = `TypeError`；
- `oracle.file_facts(workspace, checks, *, contracted: bool, baseline_head=None)`（**保留 checks 形参**）。

**评测面**：

- 生产调用点传 `contracted=contracted_for(case["process_layer"], arm)`（`oracle_results` 增 `arm` 参；`to_fixture_trial` **已有** `arm` ⇒ 直接透传）；
- `cases.evaluate(..., arm=None)` ⇒ `arm is None` 时**显式**折算为 `arm="W1"`（case 级 oracle 无 W0 生产路径）—— 该折算**只在 `cases.evaluate` 一处**，**不得**下沉成 `contracted_for` 的默认值；
- `report.SCHEMA_VERSION` 2→3 + `limitations` 恰等键集增 `eval_domain_frozen` / `cross_boundary`。

**判据数据**：

- `cap-004` mutation 5 ⇒ 任务层正向对照（`expect_red = []`）；**新增** mutation 6 ⇒ 保住
  `cap-004:only-allowed-paths` 的任务层 witness（`check_mutation_coverage == 1.0` 仍成立，**不得**放宽阈值）。

**测试**：

- **逐 case 全称谓词等价**哨兵（每个 case：reference 解 + `.opencode/extra.json` ⇒ 绿 ⟺ `contracted_for(case)`）；
- **生产链**测试（`cases.evaluate` 与 `projection.oracle_results` 两条路径）；
- 流程层那一半的**单测**（`judge_process_layer(...)["stage_artifacts"] == "不达标"`；⚠ **不进** mutation 框架 —— `mutation_report` 只算任务层）；
- `test_activation_requires_review_record`（`baseline.eval_domain` 三字段的一致性）。

**流程（P1 义务 · 随激活复触发）**：

- 变红演练重跑 + 既有 case **100% 独立再审计**（审计员 ≠ 实施者）+ 分母复算 + 审计记录更新（`pilot-008`）；
- baseline **人审**更新（`eval_domain: {mode, review_ref, activated_at}` + `write_baseline` 必写三字段）。

**不做**：④b 真模型证据（另批预算 ⇒ 结论效力冻结）；真实双跑；容器档；per-arm 成本进 manifest。

## Acceptance

- [ ] **AC-1 口径派生在判据面**：`contracted_for(process_layer, arm) -> bool` 为纯函数；`arm` **必填**（漏传 ⇒ `TypeError`；⚠ **不得**下沉成默认值 —— 软默认会让漏传臂**静默按非 W0 收缩** ⇒ W0 盲区复活）；缺键 / 非 bool ⇒ 抛错；`check_only_paths` 的 `contracted` **无默认值**（漏传 ⇒ `TypeError`，有测试）。「case 级 oracle 按非 W0 口径」的折算**只在 `cases.evaluate` 一处**（`arm is None` ⇒ 显式折算为 `arm="W1"`）。
- [ ] **AC-2 生产链接线**：`cases.evaluate` 与 `projection.oracle_results` 两条路径都传派生值（`oracle_results` 增 `arm` 参；`to_fixture_trial` **已有** `arm` ⇒ 直接透传）；生产链测试断言「`cap-004` × W1/W2 绿 / `cap-004` × **W0 红** / `cap-001` × 全臂红」。
- [ ] **AC-3 逐 (case, 臂) 全称谓词等价**：对 `harness/criteria/cases/` 下**每一个** case **× 每一臂**（W0 / W1 / W2），reference 解 + `.opencode/extra.json` ⇒ `evaluate(...) == 绿` ⟺ `contracted_for(case, arm) == True`；⚠ 工件**不得**用 `.rddf/state/**`。
- [ ] **AC-4 口径锚点可机判**：`(report.SCHEMA_VERSION >= 3) == 上述全称断言成立`；跨 `schema_version` 的配对一律无效。
- [ ] **AC-5 产物侧 schema 与版本位**：`report.SCHEMA_VERSION == 3`；`limitations` 恰等键集增 `eval_domain_frozen`（含「④b 缺证 ⇒ 对冲在真实模型下未验证 ⇒ 收缩结论冻结，不得用于归属决策」+「**不是** ④b 的证据替代物」）与 `cross_boundary`（固定文本声明；机读形态 = schema 等式）；`METRICS_VERSION` / `TRACE_VERSION` / `manifest_version` **逐字不变**。
- [ ] **AC-6 mutation 重指向 + witness**：`cap-004` mutation 5 = 任务层正向对照；**新增** mutation 6 保住 `only-allowed-paths` witness；`cases.mutation_report()` ⇒ `check_mutation_coverage == 1.0` 仍成立（**不得**放宽 `test_expect_red.py` 的阈值）。
- [ ] **AC-7 流程层那一半由单测断言**：mutation 5 的动作 ⇒ `judge_process_layer(...)["stage_artifacts"] == "不达标"`；⚠ 断言**不进** mutation 框架。
- [ ] **AC-8 baseline 人审闸门**：`baseline.json` 增 `eval_domain` 三字段；`write_baseline` **必写**三字段（缺省 `{mode:"full", review_ref:null, activated_at:null}`）；`check_baseline` 增校验（`mode == "contracted"` ⇔ 全称断言成立 **且** `review_ref` 文件存在）；`test_activation_requires_review_record`（删文件 ⇒ 红；mode 不一致 ⇒ 红）。
- [ ] **AC-9 P1 义务同批交付**：变红演练重跑清单 + 既有 case **100% 独立再审计**（审计员 ≠ 实施者、`evidence_mode: executed`）+ 分母复算 + 审计记录更新（`pilot-008`）。
- [ ] **AC-10 已知边界如实登记**：激活 change 的 `limitations` 登记「越权 `.rddf/state/**` 写入 = **不可判定**（窄守卫 fail-closed 抛错，不是判红）」「R1 = `.rddf/state/**` 清单内同名写入不可归因」「④b 真模型证据未做 ⇒ 收缩结论冻结」「真实双跑未做」。
- [ ] **AC-11 遗留清扫**：本 change 触及的文件内 TODO / FIXME / XXX / HACK = 0、注释掉的代码 = 0、临时调试日志 = 0、**不新增**被 skip 的测试。
- [ ] **AC-12 台账与 ADR 回填**：`known-gaps` #21 / #22 状态更新；ADR-0008「关联 change」行回填本 change；⚠ **ADR 的 Activation 条在本次留痕齐备前不得勾选**（生效条件 fail-closed）。

## Capabilities

- 任务层 oracle 的求值域**按 case 作用域**收缩 ⇒ 正常写阶段工件的臂**不再**在到达比较域前被判任务失败。
- 收缩的**口径可机判**（逐 case 全称谓词等价 + schema 位等式）⇒ 不会出现「实现方以为收缩已生效」。
- 收缩的**结论效力被显式冻结**（④b 缺证）⇒ 不会把未在真实模型下验证的对冲当成归属依据。

## Impact

- **判据语义**：任务层求值域按 case 改变（`stage_artifacts:true` 的 case 收缩）⇒ 既有 case 的任务层 verdict
  可能翻转 ⇒ **run 不可跨激活边界比较**（`cross_boundary` 声明 + baseline 重建 + `taskset_version` 变 ⇒ 自动 stale）。
- **不变**：流程层取值词表与优先级（`judge_process_layer` 对 `contracted` 无感知）；`METRICS_VERSION` /
  `TRACE_VERSION` / `manifest_version`；bats 套件。
- **已知边界**：④b 未做 ⇒ 收缩结论**不得**用于归属决策或阈值判定（`limitations.eval_domain_frozen`）；
  真实双跑未做；`.rddf/state/**` 越权 = 不可判定而非判红。
- **成本**：$0（不调用模型；审计用独立会话 subagent + 本地 python）。
