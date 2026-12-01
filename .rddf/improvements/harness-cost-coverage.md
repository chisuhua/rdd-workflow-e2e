---
优先级: P1
来源: "ADR-0005 §6（B3 草案，oracle G1–G6/P5 修法）+ known-gaps #19（成本不可得口径）/ #20（DB 可隔离，开关是 credential 行）"
阶段: phase-2
分类: harness
类型: fix
状态: "✅ **已完成并归档**（2026-11-30 归档）"
---

**优先级**: P1 | **来源**: ADR-0005 §6（B3 草案）· oracle G1–G6/P5 · known-gaps #19/#20
**阶段**: phase-2 | **分类**: harness | **类型**: fix

## Why

ADR-0005 的成本覆盖率对「成本不可读」**全盲**，且 P0 与 eval 两层各有各的盲区：

- `cost_coverage = non_null / total` 只看「是否为 null」。真跑里 trial 的 `session_v2.cost` 在**没有 provider credential 行**时恒为 `0.0`（非 null）⇒ coverage=1 ∧ `cost_usd_actual=0` ∧「未触顶」（oracle G1）。**实测样本**：`cost=0.0` 且 `tokens_input=3450` 的 session 存在 ⇒ 典型「不可读」形态。
- P0 侧还有**第二个盲区**：`metrics.py` 用 `tokens_* or 0` 把缺失压成 0 ⇒ 哨兵在 P0 层退化；且 coverage 分母是 `total_sessions`（session 数），与 ADR §1「一行 = 一个根 session」不一致。
- §1 已定「跳过 null + 单列 `cost_coverage`」，§3 的 `kind=eval` manifest 只有 `cost_usd_actual` 一个标量 ⇒ 「不可读」无处表示（G2）。
- `partial` 断言依赖美元值（`partial ⇒ cost ≥ budget`），成本不可读时失效（G3）；且没有 run 级试次/墙钟上限 ⇒ 「partial 的替代控制」没有数据源（G6）。
- 读取器 `budget.read_cost_polling` 用 `if value:` 把 `0.0` 与「读不到」合并 ⇒ 哨兵在 eval 层不可达（G7）。

⇒ 规范见 **ADR-0005 §6（B3 草案，commit `68ade60`；oracle→critic 双审通过，未实施/未签批）**。本 change 是该草案的**实施**。

**两个驱动分开看**：① **P0 成本数字可辩护**（只读真实 DB，**不依赖 #20**）；② **eval 预算闸门在成本不可读时仍能停**（依赖 #20 的裁决形态，但「不可读」路径本身可先落地并被验收）。见「前置门」。

## What Changes

**In Scope**：

- **读取器三态**：`budget.read_cost_polling` 改为「轮询到 `>0` 即返回；用尽返回最后一次原始值（保留 `0.0`/`None`，不得归并）」；`opencode_solver.run` 透传原始值与 tokens（**同一行同一次读取**）。
- **哨兵判定**：`tokens_known` = 五 token 字段全部非 None；`total_tokens` = 五者之和；`observed := cost is not None ∧ (cost > 0 ∨ (tokens_known ∧ total_tokens == 0))`；trial 级与 **P0 根 session 级**共用同一判定。
- **P0 侧保真**：`metrics.py` 不再用 `or 0` 吞 token 缺失；coverage 分母改 `len(clusters)`（根 session）；`metrics_version` `p0-metrics-v3 → p0-metrics-v4`。
- **报告/manifest 字段**：`cost_coverage`（observed/executed）、`cost_source`（session_db / provider_api / none）、`cost_usd_actual: number|null`、`planned_trials` / `trials_executed` / `max_trials` / `wall_clock_cap_s` / `wall_clock_s`。
- **`partial` 完整定义**：`partial ⇔ (trials_executed < planned_trials) ∨ (wall_clock_s >= wall_clock_cap_s)`；**per-trial 超限 = 该 trial 失败（`budget_exceeded`），不单独构成 partial** —— 只有因此**不再启动后续 trial**（`executed < planned`）或墙钟触顶才 partial。截断 run 不进 C1；上限 `null` ⇒ 该维度永不触发。
- **版本位**：`metrics_version` ↑；`manifest_version` 1→2；报告 `SCHEMA_VERSION` 1→2；`TRACE_VERSION` 1→2（**采用 ADR §6.4(4) 的 (b)：trace 同 change 全改**，不采用 (a)）。
- **字段计数**：`kind=eval` 14 → **21** 声明字段（dict key 22，含 `generated_at`）；`kind=run` manifest 同步扩同一组 7 字段（run 级核对面）。
- **ADR 联动（architect 执行、本 change 引用）**：ADR-0002 决策 3/6/9（trace 字段语义 + `trace_version`）、ADR-0008 决策 5 / Verification（`partial` 的 manifest 侧事实 + `run-manifest.json（kind=eval）` 的措辞）、ADR-0005 §6.3 的「签名加 6 个参数」笔误（应为 7）。
- **测试/fixture**：替换旧 partial 用例（`test_report.py:108-111`）、迁移 `harness/tests/fixtures/dual-path-report/*.json`、补 `test_metrics` / `test_trace_completeness` / `test_eval_manifest` / `test_projection_budget` / CLI 透传测试。

**Out of Scope**：

- 不实现 provider 账单 API 读取（`provider_api` 仅保留枚举值，无生产路径）。
- **不实现凭据复制机制**：`#20` 已裁决**允许**复制，但复制属 DB 隔离机制（凭据落盘位置 / 清理 / 安全审），**另立 change**；本 change 只保证哨兵在「可读 / 不可读」两态下正确。
- 不改 `harness/criteria/**`（`criteria_version` 不变 ⇒ 不触发 ADR-0003 再审计）。
- 不跑真模型（$0）。
- 不激活 B2（ADR-0008 决策 4 求值域收缩）。
- **不把 per-arm 成本加入 manifest**（已知缺口；接受未来再破一次 `manifest_version`，见 Impact）。

## 验收标准

### 前置门与范围

- [x] **AC-1 前置 A（代码落地门）**：用户签批「改指标定义（`metrics_version` 升）」**已落盘于本文件「前置门」段**（2026-11-30，用户裁决）。未满足 ⇒ 不实施。
- [x] **AC-2 前置 B（eval 真跑门）**：`#20` 裁决**已落盘于本文件「前置门」段**（2026-11-30：允许复制 credential 行；known-gaps #20 由 AC-33 同步）。⚠ 本 change **不实现复制机制** ⇒ 不得声称 eval 真跑 `coverage` 必然可达 1。
- [ ] **AC-3 不跑真模型**：本 change 全程 $0；所有 AC 以本地单测 / fixture 取证。

### 读取器、哨兵与 producer

- [ ] **AC-4 读取器三态**：序列测试 `[0.0,0.0] ⇒ 0.0`；`[0.0,1e-4] ⇒ 1e-4`；`[0.0,None] ⇒ None`；`[None] ⇒ None`；**不得**用 `is not None` 立即返回（会读到异步更新前的 0.0）。
- [ ] **AC-5 `tokens_known` 严格性**：五字段（input/output/reasoning/cache_read/cache_write）**全部**非 None 才为 true；构造「`cache_read=0`、其余 None、cost=0.0」⇒ `observed=false`。⚠ 实测 DB 五列均无 NULL（2453 行）⇒ 本仓成立；将来 provider 不回报某字段时须显式声明（`zero_cost_ok` / provider 能力），不得把 NULL 当 0。
- [ ] **AC-6 trial 级哨兵四象限**：`cost>0` ⇒ observed；`0.0 ∧ tokens_known ∧ total_tokens>0` ⇒ **不可读**；`0.0 ∧ tokens_known ∧ total_tokens==0` ⇒ **真实 0**（observed）；`tokens_known=False ∧ 0.0` ⇒ **不可读**。
- [ ] **AC-7 producer 透传**：`opencode_solver.run` 返回 `tokens` dict，且与 `cost` **同一行同一次 DB 读取**（防异步错位）；`TrialRecord` 增 `tokens`；`total_tokens` 在 `tokens_known=False` 时为 `None`（`sum` 不得 TypeError）。
- [ ] **AC-8 run 级 producer**：`run()` 用 `time.monotonic()` 记 `wall_clock_s`；`cli` 新增 `--max-trials` / `--wall-clock-cap-s`；`--cost-usd-actual` 缺省 ⇒ `None`（禁止 `float(None)`）。
- [ ] **AC-9 `trials_executed` 口径**：`count(status != "partial_gate")`，**含失败**；不得用 `build_fixture` 过滤后的 ok trials 数；混合 `ok / solver_error / budget_exceeded / solver_timeout / partial_gate` 五种 status 逐一断言。
- [ ] **AC-10 `planned_trials` 口径**：记**裁剪前**原值；`planned_trials > max_trials` ⇒ `trials_executed == max_trials`、`planned_trials` 保持原值、`partial=true`。

### P0（根 session 级）

- [ ] **AC-11 P0 token 保真**：`metrics.py` 不再用 `tokens_* or 0` 吞缺失（session 行保留 `None`）。
- [ ] **AC-12 P0 四象限**：session 行 `cost=0.0` 且五 token 全 NULL ⇒ `observed=false`；`cost=0.0` 且五 token 全 0 ⇒ `observed=true`。
- [ ] **AC-13 P0 分母与数值**：分母由 `total_sessions` 改 `len(clusters)`（根 session）；`test_metrics` 期望由 **0.75 改为 2/3（0.6667）**；同快照重算并记录「旧值 → 新值」，报告标注**新旧口径不可拼接**。
- [ ] **AC-14 `metrics_version`**：`p0-metrics-v3 → p0-metrics-v4`；`metrics.py` 的 `"schema": "harness-metrics-v1"` 同步升版或明确保留理由（不得两个版本位不一致）。

### 取值、空观测与闸门

- [ ] **AC-15 `cost_source`**：取值 ∈ {`session_db`, `provider_api`, `none`}；`observed==0 ⇔ none`；`observed>0 ⇒ session_db|provider_api`；`coverage>0` 时单一合法值，混合/空 ⇒ 报错。`provider_api` **仅枚举保留**：只测非法值/映射，不构造生产路径。
- [ ] **AC-16 `executed==0`**：`cost_coverage=0.0 ∧ cost_usd_actual=null ∧ cost_source=none`（构造所有 trial 被前置闸门跳过）。
- [ ] **AC-17 空观测表示**：`coverage=0 ⇔ cost_usd_actual=null`（双向）；`coverage=0 ∧ cost_usd_actual=0` ⇒ **报错**；`coverage>0 ∧ cost_usd_actual=0` **合法**。
- [ ] **AC-18 下界与闸门**：`coverage<1` 时 `cost_usd_actual` 是已观测下界；构造「成本恒不可读」的 run ⇒ 闸门仍按**试次/墙钟**停止，不得依赖美元下界。
- [ ] **AC-19 `build_eval` fail-closed**：`coverage=0 ⇔ actual=null`、`actual=0` 仅当 `coverage>0`；`test_no_model_calls` 改为 `coverage=0 + null`（不得产出非法 manifest）。

### partial

- [ ] **AC-20 `partial` 完整定义（公式不变）**：`partial ⇔ (trials_executed < planned_trials) ∨ (wall_clock_s >= wall_clock_cap_s)`；**最后一个 trial 超 per-trial 上限** ⇒ 该 trial 失败（`budget_exceeded`）但 `partial` 可为 false（`executed == planned`，未截断）—— 必须显式测试该边界。⚠ ADR-0005 §6.2(4) 的「单 trial 超限 ⇒ 必然 `executed<planned`」表述有误，需 architect 按「architect 差分 D1」改为「per-trial 超限 = 该 trial 失败；仅当因此不再启动后续 trial 才 partial」（**公式不变，非决策变更**）。
- [ ] **AC-21 `partial` 双向**：构造「截断但 partial=false」⇒ 报错；「partial=true 但未截断」⇒ 报错。
- [ ] **AC-22 预算导致提前结束**：前置闸门（不启动后续 trial）或墙钟触顶 ⇒ `partial=true`，且该 run **不进** C1 `run_ids`（`limitations.partial_runs` 记账）。仅单 trial 超限、后续正常跑完 ⇒ `partial=false`（该 trial 以失败计入任务层）。
- [ ] **AC-23 上限语义**：`max_trials` / `wall_clock_cap_s` 是 manifest **键必存在、值可 null**；`null` ⇒ 该维度永不触发；`0` ⇒ 立即截断；负数 ⇒ 报错。`wall_clock_cap_s` 是「**不再启动新 trial**」的门槛，不是中途 kill（运行中的 trial 受 per-trial timeout 约束）。
- [ ] **AC-24 空计划**：`planned_trials=0` ⇒ `partial=false`、`cost_coverage=0.0`、`cost_usd_actual=null`（防止实现成 `planned==0 ⇒ partial=true`）。

### 工件、版本与迁移

- [ ] **AC-25 manifest**：`kind=eval` **声明字段 21** ∧ dict key **22**；`manifest_version=2`；`cost_usd_actual=null` 合法；`partial` 可由 `planned_trials`/`trials_executed`/`wall_clock_s`/上限字段独立核对；`kind=run` manifest **同步扩同一组 7 字段**（run 级核对面）。
- [ ] **AC-26 报告 schema 与校验**：`SCHEMA_VERSION=2`；`run` 含 5 个新字段、`run.cost` 含 `cost_coverage`/`cost_source`；`FIXTURE_EXACT_KEYS["run"]` / `["run.cost"]` / `REPORT_EXACT_KEYS["run"]` / `build()` 的 run 记录同步；`validate_fixture` 新增 source 枚举、coverage/actual 双向、partial 推导一致性、`cost_usd_actual` 允许 `None`。
- [ ] **AC-27 `projection.to_report_fixture`**：签名接受并透传 **7** 个新参数；调用点（`dual_path_run`）同步。
- [ ] **AC-28 trace 联动（选 b）**：`TRACE_VERSION=2`；unit 级 `cost_coverage ∈ {0,1}` 用同一哨兵；`completeness()` = `Σ observed units / Σ units`；**混版拒绝**（v1 + v2 units 同目录 ⇒ 报错或按 `trace_version` 过滤）；`run.py` 文字与数值一致。
- [ ] **AC-29 四个版本位**：`metrics_version` / `manifest_version` / `SCHEMA_VERSION` / `TRACE_VERSION` 都有实际变更与落点（不得只升一个代替其余）。
- [ ] **AC-30 旧用例替换与迁移**：`test_report.py:108-111` 的旧 partial 用例被**替换**；`test_projection_budget:125`（None 断言）按新语义改写；`test_no_model_calls` / `test_eval_manifest` / `test_trace_completeness` / `test_metrics` 期望同步；`harness/tests/fixtures/dual-path-report/*.json` 逐文件补新字段（`partial.json`：`planned_trials=4`、`trials_executed=3`、`wall_clock_s` 严格 `>= cap` 且注明构造值）。
- [ ] **AC-31 人读报告**：`render_markdown` 输出 `cost_coverage` / `cost_source` / 「coverage<1 ⇒ 下界」提示（否则「不可读」只在 JSON 可见）。

### 文档与账实

- [ ] **AC-32 注释同步**：`manifest.py` / `cli.py` 中「14 字段」文字同步为 21。
- [ ] **AC-33 台账与文档**：known-gaps #19 标「闭合」、#20 补裁决状态；`docs/research/08-p0-findings-and-writeback.md` 的 P0 成本数字加「旧口径 / 新口径不可拼接」注记。
- [ ] **AC-34 ADR 联动**：ADR-0002（决策 3/6/9 + `trace_version`）、ADR-0008（决策 5 / Verification + `run-manifest.json（kind=eval）` 措辞）、ADR-0005 §6.3「6 个参数」笔误——由 **architect** 在同一 change 内回填（builder 不改决策内容）。
- [ ] **AC-35 全量单测**：`python3 -m unittest discover -s harness/tests -t .` 退出码 0（基线 399，按新增用例递增）。

## 前置门

| 门 | 内容 | 落盘载体 | 状态 |
|---|---|---|---|
| **A（代码落地）** | 用户签批「改指标定义（`metrics_version` 升）」 | 本文件本节（勾选 + 日期 + 裁决摘要） | ✅ **2026-11-30 用户签批**：同意改指标定义并升 `metrics_version` |
| **B（eval 真跑）** | `#20` 裁决（DB 隔离 / 凭据复制） | 本文件本节；known-gaps #20 由 AC-33 同步 | ✅ **2026-11-30 用户裁决：允许把真实 DB 的 credential 行复制进 trial DB**。⚠ 复制机制的实现属**另立 change**（见 Out of Scope），本 change 不实现 |

## architect 差分（须在同一 change 内回填 ADR，builder 不改决策）

| # | ADR 位置 | 差分 | 理由 |
|---|---|---|---|
| D1 | ADR-0005 §6.2(4) | 「单 trial 超限 ⇒ 必然 `trials_executed < planned_trials`」改为「per-trial 超限 = 该 trial 失败（`budget_exceeded`）；仅当因此**不再启动后续 trial** 时才 `partial=true`」 | 最后一个 trial 超限时 `executed == planned`，原「必然」句不成立（metis）；**公式不变，属事实性更正** |
| D2 | ADR-0005 §6.3 | 「签名加 **6** 个参数」→ **7** | 5 个 run 事实 + `cost_coverage` + `cost_source` = 7 |
| D3 | ADR-0008 决策 5 | 「`run-manifest.json（kind=eval）`」措辞修正为 `eval-manifest.json`（kind=eval）；`run-manifest.json` 为 kind=run | 代码事实：`cli.py:279` 写 run-manifest（kind=run）、`:289` 写 eval-manifest（kind=eval） |

## Capabilities

**MUST**：

- MUST 让「成本不可读」在 `cost_coverage` / `cost_source` / `cost_usd_actual` 三处**可区分**（不得用 0 表示不可得）。
- MUST 让 `partial` 的截断事实**可从 manifest 独立核对**。
- MUST 保持 P0 根 session 级与 eval trial 级**同一哨兵**。

**MUST NOT**：

- MUST NOT 读取 provider 账单 API（`provider_api` 只保留值）。
- MUST NOT 复制真实 DB 的 credential 行（#20 未裁决）。
- MUST NOT 改 `harness/criteria/**` 或触发 ADR-0003 再审计。
- MUST NOT 在 #20 裁决前把「coverage 可达 1」写进任何验收结论。
- MUST NOT 用美元下界驱动预算闸门。

## Impact

| 面 | 影响 |
|---|---|
| 文件 | `harness/trace.py` · `harness/metrics.py` · `harness/run.py` · `harness/manifest.py` · `harness/__init__.py` · `harness/eval/{budget,opencode_solver,dual_path_run,cli,projection,report}.py` · `harness/tests/**` · 报告 fixture JSON |
| 版本位 | `metrics_version` `p0-metrics-v3→v4` · `manifest_version` 1→2 · `SCHEMA_VERSION` 1→2 · `TRACE_VERSION` 1→2 |
| 数值变化 | P0 `cost.coverage` 由 **0.75 → 2/3**（分母 session→root）；旧报告与新报告**不可拼接** |
| 破坏性 | `cost_usd_actual` 由「0.0 表示不可得」改为 `null` ⇒ 旧消费者须适配（`manifest_version` 升版是防线） |
| 兼容性 | 旧 trace（v1）/旧 manifest（v1）仍可读；新旧禁止混算（版本位区分；trace 混版拒绝） |
| 明确不做 | **per-arm 成本不进 manifest**（既有缺口）⇒ 接受未来再破一次 `manifest_version` |
| 风险 | ① 真实 0 成本与不可读的边界依赖 `tokens_known`（本仓 DB 五列无 NULL，成立）② 墙钟上限改变截断行为（报告 limitations 声明）③ ADR-0002/0008 未同 change ⇒ 二义 |
| 不触发 | `criteria_version` 不变；不跑模型；不动 RSI / 安全核 |

## 进 backlog

- **前置**（见「前置门」）：A ✅ 2026-11-30 签批；B ✅ 2026-11-30 裁决（允许复制 credential 行；实现另立 change）。
- **依赖**：`architect 差分 D1–D3` 必须在同一 change 内回填。
- **后续**：B2（ADR-0008 决策 4 求值域收缩 + P1 再审计同 change）、阶段工件类真实适用 case（known-gaps #21）、oracle 实现哈希（#22）、per-arm 成本入 manifest（本 change 明确不做）、**DB 隔离 + credential 复制机制**（#20 已裁决允许，另立 change）。

## metis 结论（1 轮）

| metis 意见 | 处置 |
|---|---|
| 两个驱动（P0 可辩护 / eval 闸门）对 #20 依赖不同，AC-1 让 #20 卡死整条线 | 拆为**前置门 A/B**（AC-1/AC-2）：A 未满足不实施；B 未满足只标 eval 真跑 `blocked` |
| 「P0 数值会变」未当影响面 | 新增 **AC-13**（0.75 → 2/3、旧→新记录、不可拼接）+ Impact 数值变化行 |
| `partial` 「最后一个 trial 超限」与「预算截断 ⇒ partial」冲突 | 采纳最小修正：**公式不变**，per-trial 超限 = 失败而非截断；仅「不再启动后续 trial / 墙钟触顶」才 partial。登记 **architect 差分 D1**（事实性更正，不新增决策） |
| `trials_executed` / `planned_trials` 定义歧义 | **AC-9 / AC-10** 写死（含失败、排除 `partial_gate`；planned 记裁剪前 + 测试） |
| 上限「必填」与「可 null」矛盾 | **AC-23** 改为「键必存在、值可 null；0=立即截断；负数报错；墙钟只拦新 trial」 |
| `provider_api` 死枚举 / `zero_cost_ok` 不对称 | **AC-15** 明确 provider_api 仅枚举；`zero_cost_ok` 本 change 不引入（付费 provider 恒不适用） |
| P0 `or 0` 吞 token 缺失 | **AC-11 / AC-12**（session 行保留 None + 四象限） |
| producer / CLI 无 AC | **AC-7 / AC-8**（同一次读取、TrialRecord.tokens、墙钟、CLI flag、nullable） |
| 缺 `build_eval` / `validate_fixture` / kind=run / trace 混版 / 迁移 / 人读报告 | **AC-19 / AC-25 / AC-26 / AC-28 / AC-30 / AC-31** |
| ADR §6.3「6 个参数」笔误；trace 选项未写死 | **architect 差分 D2**；What Changes 写明**采用 (b)** |
| `metrics_version` 目标值缺失；`schema: harness-metrics-v1` 未提 | **AC-14**（v3→v4；schema 同步或说明） |
| per-arm 成本「既然破一次版顺手带上」 | Impact **明确不做**，接受未来再破一次 |
| 台账/文档回写 | **AC-33**（known-gaps #19/#20、research/08 注记） |
| 「ADR 已双审 ⇒ 实现无需再验」 | 新增 AC 全部为**实现级**可机判（读取器序列、四象限、producer、manifest fail-closed、混版拒绝） |

⚠ **未采纳**：把 `provider_api` 写成生产路径；在 #20 裁决前声称 coverage 可达 1；把 per-arm 成本塞进本次（均与 Out of Scope 冲突）。
