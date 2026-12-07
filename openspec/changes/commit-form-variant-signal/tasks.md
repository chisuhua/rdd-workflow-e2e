# Tasks: commit-form-variant-signal

## 1. 实现（`harness/defect_triage.py`）

- [x] T1 `message_variant()` 纯函数：`actionable:<class>` / `legacy-compound` / `other-commit-gate` / `""`
- [x] T2 逐条错误项加 `message_variant`；低错清单条目加 `message_variant`
- [x] T3 `collect_error_face` 内计算 `by_rule` 聚合（在 `items[:top_n]` 截断**之前** ⇒ 全量口径）
- [x] T4 `build_report` 顶层加 `by_rule`；`render_markdown` 加「拒绝消息变体」小节

## 2. 回归判据（`harness/tests/test_defect_triage.py`）

- [x] T5 `test_message_variant_helper`（四种变体 + 无关消息为空串）
- [x] T6 `test_commit_form_variant_split`（同规则下 legacy / actionable 分流；计数口径不变）
- [x] T7 `test_by_rule_not_truncated_by_top_n`（`top_n=1` 时聚合仍覆盖全部项）
- [x] T7b `test_commit_form_rule_not_split`（**防退烧**：不得把 commit-form 拆成多条规则）
- [x] T7c `test_low_error_items_carry_variant`（低错清单条目带变体）

## 3. 验证

- [x] T8 `python3 -m unittest discover -s harness/tests -t .` 退出码 0（**776 tests / OK**）
- [x] T9 `ruff check harness/` 绿（All checks passed）
- [x] T10 规则表未改（`git diff -- harness/defect_triage_rules.json` 为空）⇒ `rules_version=1` / `rules_sha256` 不变
- [x] T11 回填 DF-007 记录的 `regression` 行（指向本 change 与复测命令）

## 4. 扩容（2026-12-07 · DF-007 判据拆分带出）

- [x] T12 `commit_form_verdict()` 纯函数：机制部署 / agent 行为**两条**判据 + `other-commit-gate` 显式排除
- [x] T13 报告字段 `commit_form_verdict` + markdown「DF-007 closure 判据」小节
- [x] T14 `scripts/commit-form-probe.sh`：一条命令出结论，退出码 0 / 1 / 2；支持 `--since-days` / `--now` / `DB=`
- [x] T15 单测 `CommitFormVerdictTest`（5 条）+ 探针两条路径实测（PASS/exit 0 与 FAIL/exit 1 各一次）
- [x] T16 DF-007 记录 `closure` 行与 handoff 回执 §7.4 指向探针（AC-10）

## 5. 验证（扩容后重跑）

- [x] T17 `python3 -m unittest discover -s harness/tests -t .` ⇒ **781 tests / OK**
- [x] T18 `ruff check harness/ scripts/` 绿

## 6. 扩容（2026-12-07 · DF-009 closure 的分诊信号）

- [x] T19 `message_variant()` 新增变体 `misreject:df009-closed-form`（闭口字母在带值短选项之后 ⇒ 必是误拒）
- [x] T20 `df009_verdict(by_rule)` 独立判据（窗口内该变体 == 0 ⇒ 未复发）
- [x] T21 报告 JSON 带 `df009_verdict` + markdown「DF-009 closure 判据（独立一条）」小节
- [x] T22 单测 `Df009VariantTest`（8 条）：误拒分流 / 真闭口**不**误判 / DF-007 判据不受影响 / 报告带 verdict / 规则表未改
- [x] T23 DF-009 记录更新（status → fixed-in-upstream + 修复证据 + closure 落地 + **层 2 实测订正「簇扫描口径」表述**）
- [x] T24 全量复跑 `python3 -m unittest discover -s harness/tests -t .` ⇒ **789 tests / OK**；`ruff check harness/ scripts/` 绿；规则表仍未改
