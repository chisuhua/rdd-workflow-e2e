# commit-form-variant-signal

**ac_sharing**: full
**source_improvement**: defect-triage (DF-007 闭环 · 回归固化)
**siblings**: []
**优先级**: P1

## Why

DF-007（`git commit` 调用形态反复被拒）已在治理面 `~/.config/opencode` 修掉**告知层面**
（commit `3cf6dde`）：拒绝消息改成 `commit-gate[<class>]: …` + 形状 + **下一步**，并给出唯一合规出路
（shell 工具的 `workdir` 参数 + 单段 `git commit`）。

但**本仓（评测面）还没有能盯住这次修复的信号**：

1. 现有规则 `misuse.commit-form` 只按 `message_contains: ["commit-gate"]` 匹配 ⇒ 修复前后**同一条规则**、
   同一个计数 ⇒ 无法区分「旧文案（无出路，agent 只能重试）」与「新文案（有出路）」。
2. 若把规则**拆成两条**（按新前缀另立规则），旧形态的计数会「因为规则被拆」而归零 ⇒ **拿掉温度镜说退烧**
   —— 本仓 SOP 明令禁止（「不通过弱化判据把跨仓缺陷关掉」）。
3. DF-007 的主判据「7 天窗口 `misuse.commit-form` ≤ 5 次」在**判定未放宽**的前提下只能靠 agent 照做达成
   ⇒ 复测必须**等新会话样本** ⇒ 在那之前，本仓需要一个**不依赖等待**的、可机判的判据。

⇒ 缺的不是「更多规则」，而是**一个附加的变体维度**：同一条规则、同一个计数口径，额外标出
「这条拒绝消息属于哪种形态」。

## What Changes

**In Scope**:

- **附加变体字段（不改规则表 ⇒ `rules_version` / `rules_sha256` 不变 ⇒ 计数口径连续）**：
  - `message_variant(message)`：按拒绝消息的**形态**归类，纯函数、无外部依赖：
    | 变体 | 判定 | 含义 |
    |---|---|---|
    | `actionable:<class>` | 含 `commit-gate[<class>]` | 治理面 v2.102 起的可行动诊断（机读前缀） |
    | `legacy-compound` | 含「单独成段」但**无**机读前缀 | **DF-007 的目标形态**：旧文案、无出路 ⇒ agent 重试 |
    | `other-commit-gate` | 含 `commit-gate` 但既无前缀也无「单独成段」 | 其它闭口文案（解释器 / 命令替换 / 不可解析 / fail-closed） |
    | `""` | 其余 | 与 commit-gate 无关（不参与该维度） |
  - 逐条错误项新增 `message_variant`；低错清单条目新增 `message_variant`。
  - 错误面新增**按规则聚合** `by_rule`：`{rule_id: {class, owner, count_total, count_in_window,
    variants, variants_total}}`（`variants` = 窗口内计数，`variants_total` = 全窗口计数）。
    ⚠ 聚合在 `collect_error_face` 内计算（**不是**从 `items[:top_n]` 反推 ⇒ 不受展示条数截断影响）。
- **报告**：JSON 顶层新增 `by_rule`；markdown 报告新增「拒绝消息变体」小节（只列有变体的规则）。
- **回归判据（复发必红）**：单测覆盖「同一条规则下 legacy / actionable 分流正确、且计数口径不变」。

**Out of Scope**:

- **不改 `harness/defect_triage_rules.json`**（不拆规则、不动 `rules_version` / `rules_sha256`）⇒ 历史计数连续。
- **不改** `harness/metrics.compute()`（无时间维的聚合口径不动）。
- **不做**「重复被拒率（同一 session 内同一形态被拒 ≥2 次）」指标 —— 需要 session 级重复计数，
  属独立改动（本次只做**变体维度**）。
- **不**改治理面仓的任何文件（本仓只提供证据与判据）。

## Acceptance Criteria

| AC | 判据 | 验证 |
|---|---|---|
| AC1 | 同一条 `misuse.commit-form` 规则下，`legacy-compound` 与 `actionable:<class>` 被**分别**标出；**规则 id 与计数口径不变** | 单测 `test_commit_form_variant_split` |
| AC2 | `by_rule` 聚合覆盖**全部**错误项（不受 `top_n` 截断影响） | 单测 `test_by_rule_not_truncated_by_top_n` |
| AC3 | 与 commit-gate 无关的消息变体为空串（不污染该维度） | 单测 `test_message_variant_helper` |
| AC4 | 规则表**未改**（`rules_version=1` / `rules_sha256` 不变）⇒ 历史计数连续 | `git diff -- harness/defect_triage_rules.json` 为空 + 单测断言 |
| AC5 | 全量单测退出码 0：`python3 -m unittest discover -s harness/tests -t .` | 命令退出码 |
| AC6 | ruff 绿 | `ruff check harness/` |

## 复测口径（DF-007 闭环用）

```bash
python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --since-days 7 --json \
  | jq '.by_rule["misuse.commit-form"]'
```

- **附加判据**：`variants` 里 `legacy-compound` 计数 = 0（治理面若无旧文案 ⇒ 该维度归零）。
- **主判据仍为** DF-007 记录的「窗口起点后移后的 `count_in_window` ≤ 5」⇒ 需新会话样本。
