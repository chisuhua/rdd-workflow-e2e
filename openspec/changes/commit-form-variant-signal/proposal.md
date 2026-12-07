# commit-form-variant-signal

**ac_sharing**: full
**source_improvement**: commit-form-variant-signal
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
- **【扩容 2026-12-07】DF-007 closure 的两条判据固化为纯函数 + 探针**：
  - `commit_form_verdict(by_rule, limit=5)` ⇒ `{mechanism:{value,ok}, behavior:{value,limit,ok}, excluded, ok}`；
    **两条判据不可合并**（机制部署 = `legacy-compound == 0`，弱判据、旧样本出窗后自动满足；
    agent 行为 = `legacy-compound + actionable:* <= 5`，真主判据）；`other-commit-gate` **显式排除**。
  - 报告顶层新增 `commit_form_verdict`；markdown 报告新增「DF-007 closure 判据」小节。
  - 新脚本 `scripts/commit-form-probe.sh`：一条命令出结论，**退出码 0 = 两条都过 / 1 = 有未过项 / 2 = 取数失败**；
    支持 `--since-days` / `--now`（窗口锚点可注入 ⇒ 可复算）与 `DB=<path>` 覆盖。
- **【扩容 2026-12-07】DF-009 closure 的分诊信号（**不拆规则表**，沿用本 change 的变体机制）**：
  - `message_variant()` 新增变体 **`misreject:df009-closed-form`**：判据 = 闭口字母出现在**带值短选项之后**
    ⇒ 按 git 语义（从左到右、遇带值选项即止）该字母是**值**、不是标志 ⇒ **必是误拒**。
    ⚠ 真闭口形态（`-a` / `-am` / `--all`）**不匹配**本式（闭口字母在带值选项之前，或簇内无带值选项）。
  - 独立判据 `df009_verdict(by_rule)` ⇒ `{name, value, ok}`：**窗口内该变体计数 == 0** ⇒ 未复发。
  - 报告 JSON 新增 `df009_verdict` 字段；markdown 新增「DF-009 closure 判据（独立一条）」小节。
  - ⚠ **DF-007 的两条判据数值不受影响**（`other-commit-gate` 本就**不纳入** DF-007 判据 ⇒ DF-009 样本从该桶分出
    **不改变** DF-007 的 `legacy-compound` / `actionable:*` 计数）⇒ 单测 `test_df009_verdict_does_not_touch_df007_verdict` 钉住。

**扩容原因（计划漂移，非顺手加料）**：DF-009 的 closure 行原写「本仓加一条分诊规则」——
但**拆规则会让计数口径断裂**（DF-007 已确立「不拆规则、只加变体维度」的纪律）⇒ 改挂到**同一个变体机制**上。


**扩容原因（计划漂移，非顺手加料）**：写 DF-007 记录时发现原 `closure` 把「机制已部署」与「agent 已学会」
混成一条 ⇒ 不拆则 2026-12-13 会因旧样本出窗而**自动误判通过**。拆分需要「判定逻辑 + 一条可重复命令」，
故补 AC8 / AC9 / AC10（记录同步：`.rddf/roadmap/defect-findings-2026-12-06.md` §DF-007 的 `closure` 行）。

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
| AC7 | 低错清单条目带 `message_variant` | 单测 `test_low_error_items_carry_variant` |
| AC8 | **两条判据不可合并**：机制部署（`legacy-compound==0`，弱）与 agent 行为（`legacy-compound + actionable:* ≤ 5`，真主判据）分别给出；`other-commit-gate` **不纳入** | 单测 `CommitFormVerdictTest`（5 条：全过 / legacy 存在 ⇒ 两条 FAIL / legacy+actionable 求和 / other 排除 / 报告带 verdict） |
| AC9 | 探针一条命令出结论，退出码 `0/1/2` 分别为「两条都过 / 有未过项 / 取数失败」；窗口锚点可注入（`--now`）⇒ 可复算 | `bash scripts/commit-form-probe.sh`（fixture 正例 exit 0；注入 7 条 legacy 的反例 exit 1） |
| AC10 | DF-007 记录与 handoff 回执的复测段指向该探针命令（不留悬空口径） | `grep -n commit-form-probe .rddf/roadmap/defect-findings-2026-12-06.md .rddf/roadmap/handoffs/DF-007-commit-gate-form.md` |
| AC11 | DF-009 误拒形态可被**机判**分流：变体 `misreject:df009-closed-form` 命中误拒文案；**真闭口**（`-a` / `-am` / `--all`）**不**命中 | 单测 `Df009VariantTest.test_misreject_messages_split_into_df009_variant` + `test_true_closed_forms_not_classified_as_misreject` |
| AC12 | DF-009 独立判据 `df009_verdict`：窗口内该变体计数 == 0 ⇒ 未复发；**且 DF-007 的两条判据数值不受影响** | 单测 `Df009VariantTest.test_df009_verdict_pass_when_absent` / `test_df009_verdict_fails_when_present` / `test_df009_verdict_does_not_touch_df007_verdict` |
| AC13 | 报告带 `df009_verdict`；**规则表仍未改**（不拆规则 ⇒ 计数口径连续） | 单测 `test_report_carries_df009_verdict` + `test_rules_table_unchanged` + `git diff -- harness/defect_triage_rules.json` 为空 |

## 复测口径（DF-007 闭环用）

```bash
bash scripts/commit-form-probe.sh --since-days 7            # 一条命令出两条判据 + 退出码
bash scripts/commit-form-probe.sh --since-days 7 --now 2026-12-15T00:00:00Z   # 注入锚点（可复算）
```

- **机制部署判据（弱）**：`legacy-compound == 0` —— 旧文案不再产生；**旧样本出窗后自动满足**，只证明消息层已上线。
- **agent 行为判据（真主判据）**：`legacy-compound + actionable:* ≤ 5` —— 复合形态拒绝几乎归零；
  **需治理面提示层对齐之后满 7 天**才可能达标（机制只改了「被拒之后」的文案，首次形态仍会撞门禁）。
- `other-commit-gate` 由探针**显式排除**（别的形态，分类枚举有意未穷尽 ⇒ 不会归零）。
- 只想看原始分布时用底层口径：`python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --since-days 7 --json | jq '.by_rule["misuse.commit-form"]'`。
