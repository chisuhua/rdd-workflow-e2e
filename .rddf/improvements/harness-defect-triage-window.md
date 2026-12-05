---
优先级: P1
来源: "DF-003（本仓缺陷记录：.rddf/roadmap/defect-findings-2026-12-06.md）+ 2026-12-06 live 复跑实证（五类低错 2026-11-24 起零发生，但聚合报告仍按全窗口计数）"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ 已完成并归档（2026-12-06；openspec/changes/archive/2026-12-06-harness-defect-triage-window/）"
---

**优先级**: P1 | **来源**: DF-003 + live 复跑实证 | **阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/architecture/agent-harness-and-rsi.md` §4.4（FAIL 模式聚类）；ADR-0005 §1（指标口径 + 口径变更须升版本）
**关联**: `harness/defect-triage`（已归档 2026-12-06）；`.rddf/roadmap/cross-repo-closure-sop.md`（跨仓闭环规程）；`.rddf/roadmap/implementation-route.md` §2.2

## Why

分诊管线已落地（`harness/defect_triage.py`），但**只按全窗口聚合**，无法回答「最近还犯吗」。2026-12-06 用 live DB 实测：

| 低错类 | 全窗口累计 | 最后发生日 |
|---|---:|---|
| `No tool named "bash"` | 132 | 2026-11-06 |
| `Invalid arguments for tool` | 249 | 2026-11-23 |
| `tool input 不可解析为 JSON` | 274 | 2026-11-24 |
| `commit-gate 必须单独成段` | 196 | 2026-11-24 |

⇒ **11-24 起全部零发生**（13 天），但聚合报告仍把这些历史存量排成「低错优先清单」的前几位 —— 本轮差点据此去开跨仓修复。**聚合口径把存量当当前债**，是分诊自身的判断缺口（DF-003）。

## 意图边界

- 交付 = **近期窗口视图**（`--since-days`）+ 每个低错类的 `last_seen` + 报告顶部的「本窗口是否仍有低错」结论位；全窗口视图保留但明确标为「历史存量」。
- **不**改分类规则语义、**不**改五分类闭集、**不**改指标口径。
- ⚠ **采集面必须扩为双载体**（实测修正）：本库有两个 parts 载体 —— `session_message.data` 内嵌（老 schema）
  与 `session_part` 表（**新 schema；近期活动全在这里**）。只读前者会让「近期窗口」测到一个**过时总体**：
  实测 2026-11-24 之后的低错在旧载体里「归零」、在新载体里**每天仍在发生** ⇒ 采集面必须 A+B 合并
  （按 `(session_id, part.id)` 去重），并给出**覆盖度自检**。
- 窗口锚点 = `--now`（可注入）⇒ 相对「现在」而非相对窗口结束；与快照 stale 标注是两个独立维度。

## What Changes

1. **规则表**新增 `recent_window_days`（默认 **14**），可被 CLI 覆盖。
2. **CLI** 新增 `--since-days N`（`0` = 全窗口，与现状等价）。
3. **按日聚合采集（双载体）**：一次原始扫描同时产出两个面的逐条记录，各带**会话创建日**
   （`session_v2.time_created`）；载体 = `session_message.data` 内嵌 parts **+** `session_part` 表，
   按 `(session_id, part.id)` 去重（两载体 part id 同为 `call_*`）。
   据此算出每个模式的 `last_seen` 与窗口内计数。**不**改 `harness/metrics.compute()`（其聚合无时间维）。
   ⚠ 载体 B 的工具名含 `execute`（Code Mode，输入在 `input.code` 而非 `input.command`）⇒ 命令抽取要兼容。
4. **报告结构**：
   - 顶部结论位：`recent_window: {days, since, low_error_total, verdict: none|present}`；
   - 低错清单每条增 `last_seen` / `count_in_window` / `count_total`；
   - 全窗口条目显式标注「历史存量」。
5. **两口径并存**：全窗口（存量）与近期窗口（当前债）分母分列，不混写；快照 stale 标注仍按窗口结束日判定。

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

## design 必决项

| # | 必决项 | 答案 | 理由 |
|---|---|---|---|
| 1 | 窗口锚点 | 相对 `--now`（可注入），**不**相对快照窗口结束 | 快照是历史数据；「最近 14 天」应相对当下判断，否则老快照永远显示 0 |
| 2 | 时间来源 | `session_v2.time_created`（会话创建日） | 工具 part 本身无时间戳；会话创建日是现成可复算口径（与本次复盘一致） |
| 3 | 窗口与 stale | 两个独立维度，可同时成立 | 一个说「数据有多旧」，一个说「最近有没有犯错」 |
| 4 | 采集成本 | 一次额外全表扫描（live 约 2~4 分钟） | 分诊本就是离线任务；换取「当前债」判据 |
| 5 | 全窗口视图 | 保留但标「历史存量」 | 存量仍有价值（复发检测），只是不能当当前债 |
| 6 | 规则表默认值 | `recent_window_days = 14` | 与夜间门节奏一致；可由用户改 |

## Capabilities

- 让分诊回答「**现在**还有没有低错」，而不仅是「历史上错在哪」。
- 防止把历史存量当当前债去开跨仓修复（本轮的真实风险）。
- 存量与当前债分离后，复发检测（同一模式重新出现）成为可机判信号。

## Impact

- **代码**：`harness/defect_triage.py`（+ 新增按日聚合采集）+ `harness/defect_triage_rules.json`（新增 `recent_window_days`）+ `harness/tests/test_defect_triage.py`。
- **P1**：不触发（AC-7）。
- **成本**：$0；只读。
- **对外**：报告结构变化（新增字段，不删旧字段）⇒ 既有消费方（本仓暂无外部消费方）不受影响。

## 预算与人审

- 本 change $0；不跑真模型、不调外部服务。
- 分类准确率仍只做抽样复核。

## 推迟与 blocked

| 项 | 状态 | 原因 |
|---|---|---|
| 跨仓候选的实时复测 | blocked | 归属仓各自的流程（见跨仓闭环规程） |
| 按「工具调用时间」而非「会话创建日」分窗 | 推迟 | 工具 part 无时间戳；会话创建日是现成口径，若要更精确需 host 侧补字段（跨仓） |

## 明确不做（路由出去，不是漏掉）

| 不做 | 路由目标 | 依据 | 触发条件 |
|---|---|---|---|
| 改 `harness/metrics.py` 的指标口径 | builder + 版本门 | ADR-0005 `metrics_version` 变更门 | 需要新指标时 |
| 改 `~/.config/opencode/**` | architect / builder（机制面） | 治理面写集 | 跨仓闭环规程触发时 |
| 改 `rdd-workflow/**` | rdd-workflow 仓 | 跨仓 | 同上 |
| 用 LLM judge 做分类 | — | 会引入模型不确定性与成本 | 永不做 |

---

## 完成记录（2026-12-06）

- commits：`c0563ab`（窗口维度 + 双载体采集）、`df0e91c`（determinism / 覆盖度自检 / role-gate 新消息规则）；归档产物 `44d94ad`。
- 验证：35 条专项测试 + 全量 769 单测 OK（0 skip）；`ruff check .` 通过；`p1-trigger` NOT TRIGGERED。
- Verdict cache：`.rddf/state/verifier/.ac-verdict-harness-defect-triage-window.json`（12 AC 全 pass）。
- ⚠ 实施期间发现**计划漂移**并已同步：原「不改采集面」被实测推翻（只读单一载体 ⇒ 结论是载体重象）⇒ improvement/proposal 已扩容（双载体 + 覆盖度自检 + AC-11/AC-12）并重跑 P0，`Acceptance` 与 improvement 逐字一致。
- ⚠ 已知：归档脚本 `commit_archive_moves` 仍失败（known-gaps #10），归档产物由 `44d94ad` 手工补提交。
