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
