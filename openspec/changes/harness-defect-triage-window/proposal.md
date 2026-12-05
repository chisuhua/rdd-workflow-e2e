# harness-defect-triage-window

**ac_sharing**: full
**source_improvement**: harness-defect-triage-window
**siblings**: []
**优先级**: P1


## Why

分诊管线已落地（`harness/defect_triage.py`），但**只按全窗口聚合**，无法回答「最近还犯吗」。2026-12-06 用 live DB 实测：

| 低错类 | 全窗口累计 | 最后发生日 |
|---|---:|---|
| `No tool named "bash"` | 132 | 2026-11-06 |
| `Invalid arguments for tool` | 249 | 2026-11-23 |
| `tool input 不可解析为 JSON` | 274 | 2026-11-24 |
| `commit-gate 必须单独成段` | 196 | 2026-11-24 |

⇒ **11-24 起全部零发生**（13 天），但聚合报告仍把这些历史存量排成「低错优先清单」的前几位 —— 本轮差点据此去开跨仓修复。**聚合口径把存量当当前债**，是分诊自身的判断缺口（DF-003）。

## What Changes

**In Scope**:

- **规则表**新增 `recent_window_days`（默认 **14**），可被 CLI 覆盖。
- **CLI** 新增 `--since-days N`（`0` = 全窗口，与现状等价）。
- **按日聚合采集（双载体）**：一次原始扫描同时产出两个面的逐条记录，各带**会话创建日**
   （`session_v2.time_created`）；载体 = `session_message.data` 内嵌 parts **+** `session_part` 表，
   按 `(session_id, part.id)` 去重（两载体 part id 同为 `call_*`）。
   据此算出每个模式的 `last_seen` 与窗口内计数。**不**改 `harness/metrics.compute()`（其聚合无时间维）。
   ⚠ 载体 B 的工具名含 `execute`（Code Mode，输入在 `input.code` 而非 `input.command`）⇒ 命令抽取要兼容。
- **报告结构**：
   - 顶部结论位：`recent_window: {days, since, low_error_total, verdict: none|present}`；
   - 低错清单每条增 `last_seen` / `count_in_window` / `count_total`；
   - 全窗口条目显式标注「历史存量」。
- **两口径并存**：全窗口（存量）与近期窗口（当前债）分母分列，不混写；快照 stale 标注仍按窗口结束日判定。

**Out of Scope**:

- (no items specified)

## Capabilities

- 让分诊回答「**现在**还有没有低错」，而不仅是「历史上错在哪」。
- 防止把历史存量当当前债去开跨仓修复（本轮的真实风险）。
- 存量与当前债分离后，复发检测（同一模式重新出现）成为可机判信号。

## Impact

- **代码**：`harness/defect_triage.py`（+ 新增按日聚合采集）+ `harness/defect_triage_rules.json`（新增 `recent_window_days`）+ `harness/tests/test_defect_triage.py`。
- **P1**：不触发（AC-7）。
- **成本**：$0；只读。
- **对外**：报告结构变化（新增字段，不删旧字段）⇒ 既有消费方（本仓暂无外部消费方）不受影响。

## Acceptance

- [ ] **AC-1 窗口生效**：`--since-days N` 只统计 `session_v2.time_created >= now - N 天` 的失败；`--since-days 0` 与全窗口结果一致。
- [ ] **AC-2 时间字段**：每个低错类带 `last_seen`（ISO 日期）、`count_in_window`、`count_total`。
- [ ] **AC-3 结论位**：报告顶部给出「本窗口低错 = N（verdict: none|present）」；`N = 0` 时明确写「无近期低错」，不得留空。
- [ ] **AC-4 可复算**：同一快照 + 同一 `--since-days` + 同一 `--now` 两次运行结论一致（determinism）。
- [ ] **AC-5 分母分列**：全窗口与近期窗口的分母各自独立呈现（`errors/calls/roots` 与 `errors_in_window/calls_in_window`）。
- [ ] **AC-6 锚点独立**：窗口相对 `--now`；stale 仍相对窗口结束日 —— 两者互不影响，可同时为真。
- [ ] **AC-7 不触发 P1**：新增/修改文件不触碰 `harness/criteria/**`、`harness/eval/{cases,projection,criteria_hash}.py`、宿主写面清单 ⇒ `p1-trigger` NOT TRIGGERED。
- [ ] **AC-8 单测**：窗口过滤、`last_seen` 计算、结论位、`--since-days 0` 等价性、锚点独立性。
- [ ] **AC-9 文档**：`harness/README.md` 更新口径与用法；路线文档 §2.2 补「近期窗口」结论位说明。
- [ ] **AC-11 载体覆盖**：采集同时覆盖 `session_message` 内嵌 parts 与 `session_part` 表；报告给出
      `coverage = {session_message, session_part, duplicated}`；两载体同 id 的 part 只计一次。
- [ ] **AC-12 载体缺失可见**：若库无 `session_part` 表 ⇒ 报告 `coverage.session_part = 0` 且
      `coverage.complete = false`（不得让读者以为已覆盖全量）。
- [ ] **AC-10 局限不变**：分类准确率仍只做抽样复核；live 口径仍只作排序（`reproducible: false`）。

