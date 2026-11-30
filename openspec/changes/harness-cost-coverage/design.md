# design.md — harness-cost-coverage

> 本文件由执行该 change 的 agent 撰写（rdd-builder P1 不生成 `design.md`）。
> 口径全文见 ADR-0005 §6（B3 草案，commit `68ade60`）与 `.rddf/improvements/harness-cost-coverage.md`；
> 本文件只放**不重复**的部分：实现结构、判定矩阵、版本位与迁移。

## 1. 目标与边界

把「成本不可读」与「真实 0 成本」在 **trial / P0 根 session** 两层用**同一哨兵**区分；把 `partial` 改为
可机判的截断事实（试次 / 墙钟），并让 manifest 能独立核对。**不实现** provider 账单 API、DB 隔离与凭据复制
（#20 已裁决允许，机制另立 change）、不改判据、不跑模型。

## 2. 实现结构

| 模块 | 角色 |
|---|---|
| `harness/eval/cost.py`（新增） | **纯函数**：`tokens_known(tokens)` / `total_tokens(tokens)` / `observed(cost, tokens)` / `coverage(readings)`。trial 与 P0 共用，**唯一哨兵定义** |
| `harness/eval/budget.py` | `read_cost_polling` 三态（>0 返回；用尽返回最后原始值）；`after_trial` 不再因 `None` 置 `partial=False`（partial 由 run 级截断决定） |
| `harness/eval/opencode_solver.py` | 返回 `tokens`（与 cost **同一次 DB 读取**） |
| `harness/eval/dual_path_run.py` | `TrialRecord` 增 `tokens`；`run()` 记 `planned_trials` / `trials_executed` / `wall_clock_s` / 上限；`partial` 按公式；`build_run_manifest` 扩 7 字段 |
| `harness/eval/cli.py` | 新 `--max-trials` / `--wall-clock-cap-s`；`--cost-usd-actual` 缺省 `None`；eval-manifest 增 `--cost-coverage` / `--cost-source` |
| `harness/metrics.py` | P0 根 session 级哨兵；分母 `len(clusters)`；session 行保留 `None` |
| `harness/run.py` | 口径文字同步 |
| `harness/eval/report.py` | fixture 闭集扩键；`validate_fixture` 规则；`partial` 断言；`SCHEMA_VERSION=2`；markdown 输出 |
| `harness/eval/projection.py` | `to_report_fixture` 7 参数 |
| `harness/manifest.py` | `build_eval` +7 参数、`cost_usd_actual: float\|None`、`manifest_version=2` |
| `harness/trace.py` | unit 级哨兵；`completeness()`；`TRACE_VERSION=2`；混版拒绝 |
| `harness/__init__.py` | `METRICS_VERSION` `p0-metrics-v3 → p0-metrics-v4` |

## 3. 判定矩阵（逐行落成单测）

| cost | tokens | tokens_known | total_tokens | observed | 说明 |
|---|---|---|---|---|---|
| `None` | 任意 | 任意 | 任意 | false | 读不到 |
| `>0` | 任意 | 任意 | 任意 | true | 已记账 |
| `0.0` | 五字段非 None | true | `>0` | **false** | 不可读（provider 未记账） |
| `0.0` | 五字段非 None | true | `0` | **true** | 真实 0（未调用模型） |
| `0.0` | 任一字段 None | false | — | **false** | token 也缺失 ⇒ 不能断言未调用 |

覆盖率：`coverage = observed / executed`；`executed == 0 ⇒ 0.0`；`observed == 0 ⇔ cost_usd_actual = null`。

`partial`：`(executed < planned) ∨ (wall_clock_s >= cap)`；per-trial 超限 = 该 trial 失败（`budget_exceeded`），
**不单独构成 partial**；`cap = null` ⇒ 该维度永不触发；`cap = 0` ⇒ 立即截断。

## 4. 版本位（四个，各自独立）

| 版本 | 旧 → 新 | 触发 |
|---|---|---|
| `metrics_version` | `p0-metrics-v3` → `p0-metrics-v4` | P0 成本指标公式变更（分母 / 哨兵） |
| `manifest_version` | 1 → 2 | `cost_usd_actual` 由 `0.0` 表示不可得改为 `null` |
| `SCHEMA_VERSION`（报告） | 1 → 2 | 报告 `run` / `run.cost` 扩键 |
| `TRACE_VERSION` | 1 → 2 | trace unit 级 `cost_coverage` 语义变更（ADR-0002 决策 9） |

## 5. 迁移（旧 fixture / 旧用例）

- `harness/tests/fixtures/dual-path-report/*.json`：补 `run.planned_trials` / `trials_executed` /
  `max_trials` / `wall_clock_cap_s` / `wall_clock_s`；`run.cost` 补 `cost_coverage` / `cost_source`；
  `partial.json` 用 `planned_trials=4, trials_executed=3, wall_clock_s >= cap`（构造值，注明）。
- `test_report.py:108-111`：旧 `partial ⇒ cost < budget` 用例**替换**（不是追加）。
- `test_projection_budget.py:125`：None 断言按三态语义改写。
- `test_no_model_calls`：`build_eval(cost=0.0)` 改为 `coverage=0 + cost=None`。
- `test_metrics`：coverage 期望 `0.75 → 2/3`。
- 旧 trace（v1）与新 trace（v2）混算 ⇒ 拒绝（`completeness()` 校验 `trace_version` 一致）。

## 6. 记账

- 台账：#19 标闭合；#20 补裁决（允许复制 credential 行，机制另立 change）；`docs/research/08` 加新旧口径注记。
- ADR 联动 D1–D3 已由 architect 回填（commit `63da787`）；本 change 引用，不再改 ADR。
