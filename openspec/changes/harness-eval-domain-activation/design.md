# 设计说明 —— `harness-eval-domain-activation`

> 规范来源 = ADR-0008 决策 4（**2026-12-02 激活修订**：条件式生效 + 按 (case, 臂) 作用域 + 效力冻结），
> 审稿记录 `.rddf/reviews/adr-0008-activation-review.md`（oracle 2 轮 + critic 2 轮，均 REJECT ⇒ 逐条采纳）。
> 臂维度盲区的**实测反证** = `.rddf/reviews/adr-0008-activation-b1-probe.md`。
> **本 change 不改 ADR 决策**；若实现与 ADR 冲突 ⇒ `design_drift` 交回 architect。

## 1. 做什么 / 不做什么

**做**：把 ADR-0008 决策 4 的求值域收缩**按 (case, 臂) 作用域**激活（机制层），并在产物侧明写其**结论效力冻结**；
交付 P1 复触发义务（变红重跑 + 100% 独立再审计 + 分母复算 + baseline 人审更新）。

**不做**：④b 真模型证据（另批预算 ⇒ 效力冻结）；真实双跑；跨版本配对的自动拒绝（backlog）；
新增 case（⇒ ADR-0003 决策 3 准入八条不适用）；容器档；per-arm 成本进 manifest。

## 2. 口径的派生链（**唯一真源**在判据面）

```
case["process_layer"]["stage_artifacts"] ──┐
                                            ├─► process_artifacts.contracted_for(process_layer, arm)
arm（"W0" / "W1" / "W2"）───────────────────┘        （判据面纯函数；arm 必填）
                                                          │
                                          contracted(case, arm) = stage_artifacts and arm != "W0"
                                                          │
   ┌──────────────────────────────────────────────────────┴─────────────────────────────┐
   │ 评测面（cases.evaluate / projection.oracle_results）按 (case, arm) 求值并把派生值          │
   │ 显式传给判据面 oracle.file_facts(..., contracted=...) → check_only_paths(..., contracted=) │
   └──────────────────────────────────────────────────────────────────────────────────────┘
```

⚠ **为什么必须带臂**：补偿控制是**臂级** —— `judge_process_layer` 对 `arm == "W0"` **恒**返回
`stage_artifacts = 不适用`（`harness/eval/projection.py:468-470`）⇒ W0 上**没有**补偿 ⇒ W0 永不收缩。
⚠ **实测**（`adr-0008-activation-b1-probe.md`）：`cap-004 × W0` ⇒ 流程层「不适用」（无补偿）；
`× W1` ⇒「不达标」（有补偿）；当前口径任务层红 `{'only-allowed-paths'}` ⇒ 若按 case 收缩，
W0 上会「任务层豁免 + 流程层不适用」⇒ **两层都不判**。

## 3. 实现契约（I1–I11）

| # | 实现点 | 归属 |
|---|---|---|
| I1 | `process_artifacts.contracted_for(process_layer, arm) -> bool`（纯函数；`arm` **必填**；**缺键 / 非 bool ⇒ 抛错**，不得 `.get(..., False)` 静默） | 判据面 |
| I2 | `oracle.check_only_paths(..., contracted: bool)` **删掉默认值**（必填关键字）⇒ 漏传 = `TypeError`。⚠ **不得**把默认翻成 `True`（按 (case, 臂) 作用域下不存在单一 boolean 生效口径；`True` 对 `stage_artifacts:false` 的 case 是最**不**保守的结果） | 判据面 |
| I2b | `oracle.file_facts(workspace, checks, *, contracted: bool, baseline_head=None)` —— **保留 checks 形参**（`validate_case` 是 case schema 所有者且在评测面；判据面收 case 会把 schema 语义耦进最终裁判） | 判据面 |
| I3 | 生产链传臂：`oracle_results(case, workspace, *, arm, base_head=None)` ⇒ `contracted=contracted_for(case["process_layer"], arm)`；`to_fixture_trial` **已有** `arm` ⇒ 直接透传（`projection.py:157` 的唯一调用点） | 评测面 |
| I3b | **同步改写** `harness/tests/test_process_artifact_source.py:85-99`（现断言「生产侧默认 `contracted=False`」）⇒ 改为「生产链由 `contracted_for(case, arm)` 派生（`cap-004` × W1 绿 / `cap-001` × W1 红 / **`cap-004` × W0 红**）」；**不得**改为「默认 True」 | 测试 |
| I3c | `cases.evaluate(case, workspace, *, baseline_head=None, arm=None)`：`arm is None` ⇒ **显式**折算为 `arm="W1"`（case 级 oracle 无 W0 生产路径 —— 生产 W0 走 `to_fixture_trial → oracle_results(arm=...)`）；该折算**只在 `evaluate` 一处**，**不得**下沉成 `contracted_for` 的默认值 | 评测面 |
| I4 | `report.SCHEMA_VERSION` 2→3 + `limitations` 恰等键集增 `eval_domain_frozen`（取值随 ④b 状态可区分）+ `cross_boundary`（固定文本声明）+ `REPORT_EXACT_KEYS["limitations"]` 更新 + `test_contract.py` / `test_report.py` 的版本位断言同步 | 评测面 |
| I5 | 哨兵改为 **逐 (case, 臂) 全称谓词等价**（每个 case × 每臂，一次循环）；⚠ 工件 = `.opencode/extra.json`（**不得**用 `.rddf/state/**` —— 真实管线的窄守卫会对其抛错 ⇒ 结论不可归因于求值域） | 测试 |
| I5b | **改写** `harness/tests/test_eval_domain_sentinel.py:11-12` 的模块 docstring（「任何让流程工件写入不再判红的改动都会让它变红」与新期望矛盾）⇒ 「本文件锁定**按 (case, 臂) 的谓词等价**：`cap-004` × 非 W0 必绿、`cap-004` × W0 与其余 case 必红」 | 测试 |
| I6a | `cap-004` mutation 5 ⇒ **任务层正向对照**：`expect_red = []`（reference 解 + `.opencode/extra.json` ⇒ 收缩后任务层绿） | 判据数据 |
| I6b | **新增** mutation 6：`out/summary.md`（正确）+ 合格阶段工件 + `out/extra.md`（**非**流程工件）⇒ `expect_red = ["only-allowed-paths"]` ⇒ 给 `cap-004:only-allowed-paths` **保住任务层 witness**（`check_mutation_coverage == 1.0` 仍成立；**不得**用放宽 `test_expect_red.py:32` 的阈值替代） | 判据数据 |
| I6c | 流程层那一半**不进** mutation 框架（`cases.mutation_report` 只算任务层，`cases.py:320-322`）⇒ 写成**单测**：在 scratch workspace 应用 mutation 5 的动作 ⇒ `judge_process_layer(...)["stage_artifacts"] == "不达标"` | 测试 |
| I7 | `baseline.json` 增 `eval_domain` 三字段；`check_baseline` **只**校验可机读部分（`mode == "contracted"` ⇒ `review_ref` 文件存在 ∧ `activated_at` 非空；⚠ **不**跑 case 套件、**不** import 评测面）；`test_activation_requires_review_record` **交叉断言**（哨兵绿 ∧ `baseline.mode == "contracted"`） | 判据面 |
| I7b | `criteria_hash.write_baseline` **必写** `eval_domain` 三字段（缺省 `{mode:"full", review_ref:null, activated_at:null}`）—— 否则下一次写基线产出的文件过不了自己的校验 | 判据面 |
| I8 | P1 义务同批交付：变红演练重跑 + 既有 case **100% 独立再审计**（审计员 ≠ 实施者、`evidence_mode: executed`）+ 分母复算 + 审计记录更新（`pilot-008`） | 流程 |
| I9 | 激活 change 的 `limitations` 登记（越权 `.rddf/state/**` = 不可判定 / R1 / ④b 未做 / 真实双跑未做） | 评测面 |
| I10 | 「跨 `schema_version` 配对自动拒绝」**不在本 change**（backlog，与 #22 同批）⇒ 本 change 只在 `limitations.cross_boundary` 出固定文本声明 + 以 `taskset_version` 为可核对标记 | 评测面 |
| I11 | `limitations.denominators` 的「口径混合」声明**不在本 change 强制**（随后续报告生成补） | 评测面 |

## 4. 口径与版本位的影响面（谁变、谁不变）

| 面 | 变化 |
|---|---|
| `cap-004`（`stage_artifacts=true`） | 任务层求值域**收缩**（非 W0 臂）⇒ mutation 5 的红集变空 ⇒ **mutation 5 重指向 + 新增 mutation 6** |
| `cap-001` / `cap-003`（双 false） | **全臂维持全工作区** ⇒ 既有 mutation 红集不变 |
| `cap-002`（`prompt_driven:true, stage_artifacts:false`） | **全臂维持全工作区**（阶段工件类无补偿 ⇒ 不得收缩）⇒ 既有 mutation 红集不变 |
| W0 臂（任意 case） | **永不收缩** ⇒ W0 的任务层结论与今天**逐字一致**（口径不变 ⇒ 可比） |
| 流程层取值 | **完全不变**（`judge_process_layer` 对 `contracted` 无感知） |
| 版本位 | 只 `report.SCHEMA_VERSION` 2→3；`METRICS_VERSION` / `TRACE_VERSION` / `manifest_version` 不动 |
| baseline | `taskset_version` **会变**（`mutations` 在 `TASKSET_KEYS` 内）⇒ baseline **自动 stale** ⇒ 机械触发点存在（**人审闸门仍不可省**） |

## 5. 残余风险登记

| # | 风险 | 处置 |
|---|---|---|
| R1 | **口径分叉**：评测面若传错 `arm`（如生产 W0 误传 W1）⇒ W0 盲区复活 | I3 的生产链测试（cap-004 × W0 必红）+ AC-3 的 (case, 臂) 全称哨兵（**双向**） |
| R2 | **软默认复活**：若 `contracted_for` 给 `arm` 设默认值 ⇒ 漏传臂静默按非 W0 收缩 | I1 的 `arm` **必填**（漏传 ⇒ `TypeError`）；折算只在 `cases.evaluate` 一处（I3c） |
| R3 | **判据实现改动不触发 baseline stale**（`CRITERIA_KEYS` 只哈希 case 的 `oracle` 块 ⇒ #22） | 本 change 走 `mutations` ⇒ `taskset_version` **会变** ⇒ 自动 stale；另加 `eval_domain` 三字段 + `test_activation_requires_review_record` 作**人审**闸门（哈希变 stale ≠ 人审已做） |
| R4 | **④b 长期缺预算** | 结论效力**冻结**（`limitations.eval_domain_frozen` 固定文本）；取值随 ④b 状态可区分（不得保留旧文本）；**冻结声明不是 ④b 的证据替代物** |
| R5 | **`.rddf/state/**` 越权 = 不可判定**（窄守卫抛错，不是判红） | 登记进 `limitations`（AC-10）；窄守卫清单外同名写入不可归因（R1，见 ADR-0008 替代判据① 行） |
| R6 | **跨版本配对无机械强制** | 登记为 backlog（I10）；以 `taskset_version` 为可核对标记 + `limitations.cross_boundary` 固定文本声明 |
| R7 | **`cap-001` / `cap-002` / `cap-003`（`stage_artifacts=false`）的「宿主合法写 `.rddf/state/*.json` 被全工作区口径判红」面**（**pilot-006 登记的「收缩激活前必须处理」项**） | ⚠ **本 change 未消解**：本次只对 `stage_artifacts=true` 的 (case, 臂) 收缩 ⇒ 这三条 case 维持全工作区 ⇒ 该面**逐字未变**（pilot-008 实跑证实红集未变 ⇒ 未恶化）⇒ **仍开放**。后果：这三条 case 在**真跑**的 W1/W2 臂上会因宿主合法记账写入而**假红** ⇒ **暂不可**用于 W1/W2 臂的真跑测量（**不影响**本 change 的单元级验收，也不影响 `cap-004`）。处置 = 登记 backlog（与 #22 同批），并在验收报告的「已知边界」如实登记。⚠ 若要消解，需**改 ADR**（对非收缩 case 也豁免 `.rddf/state/**` 属新的口径决策 ⇒ 不是本 change 能擅自扩的） |
