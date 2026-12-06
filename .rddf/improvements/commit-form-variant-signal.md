---
优先级: P1
来源: "DF-007 跨仓闭环的最后一段（治理面 ~/.config/opencode commit 3cf6dde 已修告知层；本仓需「回归固化 + 可机判的复测信号」）"
阶段: phase-2
分类: harness
类型: feature
状态: "🟡 已实现并提交（2026-12-06；openspec/changes/commit-form-variant-signal/）"
---

**优先级**: P1 | **来源**: DF-007 跨仓闭环 | **阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/architecture/agent-harness-and-rsi.md` §4.4；ADR-0005 §1（口径变更须升版本 —— 本条**不改口径**，只加附加维度）
**关联**: `.rddf/roadmap/defect-findings-2026-12-06.md` §DF-007；`.rddf/roadmap/cross-repo-closure-sop.md`（跨仓闭环规程 §2 S4）；`.rddf/roadmap/handoffs/DF-007-commit-gate-form.md`（治理面回执）；`harness-defect-triage` / `harness-defect-triage-window`（已归档）

## Why

DF-007（`git commit` 调用形态反复被拒，7 天 135 次 ≈ 19 次/天）已在治理面 `~/.config/opencode`
修掉**告知层**（commit `3cf6dde`）：拒绝消息改成 `commit-gate[<class>]: …` + 形状 + **下一步**，
并给出唯一合规出路（shell 工具的 `workdir` 参数 + 单段 `git commit`）。**判定矩阵逐字未动** ⇒
被拒的形态仍会被拒 ⇒ **拒绝次数的下降取决于 agent 是否照做**。

本仓（评测面）缺两样东西，导致闭环无法判定：

1. **没有能盯住这次修复的信号**：现有规则 `misuse.commit-form` 只按 `message_contains: ["commit-gate"]`
   匹配 ⇒ 修复前后**同一条规则、同一个计数** ⇒ 分不出「旧文案（无出路 ⇒ agent 重试）」与「新文案（有出路）」。
2. **拆规则会制造假退烧**：若把旧/新形态拆成两条规则，旧形态的计数会「因为规则被拆」而归零
   ⇒ **拿掉温度计说退烧**（跨仓闭环 SOP §1 明令禁止：不通过弱化判据把跨仓缺陷关掉）。

⇒ 缺的不是「更多规则」，而是**一个附加的变体维度**：同一条规则、同一个计数口径，额外标出「这条拒绝消息属于哪种形态」。

## 意图边界

- 交付 = **附加维度**（`message_variant`）+ **按规则聚合**（`by_rule`）+ 配套单测。
- **不改**规则表（`rules_version` / `rules_sha256` 不变）⇒ 历史计数连续、before/after 可比。
- **不改** `harness/metrics.compute()`（无时间维的聚合口径不动）。
- **不改**分类规则语义、五分类闭集、窗口口径（`recent_window_days` / `--since-days`）。
- **不**做「重复被拒率（同一 session 内同一形态被拒 ≥2 次）」指标 —— 属独立改动（见「推迟与 blocked」）。

## What Changes

1. **变体判定（纯函数）** `message_variant(message)`：
   | 变体 | 判定 | 含义 |
   |---|---|---|
   | `actionable:<class>` | 含 `commit-gate[<class>]` | 治理面 v2.102 起的可行动诊断（机读前缀） |
   | `legacy-compound` | 含「单独成段」但**无**机读前缀 | **DF-007 的目标形态**：旧文案、无出路 ⇒ agent 重试 |
   | `other-commit-gate` | 含 `commit-gate` 但既无前缀也无「单独成段」 | 其它闭口文案（解释器 / 命令替换 / 不可解析 / fail-closed） |
   | `""` | 其余 | 与 commit-gate 无关（不参与该维度） |
2. **逐条错误项**新增 `message_variant`；**低错清单条目**新增 `message_variant`。
3. **按规则聚合** `by_rule`：`{rule_id: {class, owner, count_total, count_in_window, variants, variants_total}}`
   （`variants` = 窗口内计数、`variants_total` = 全窗口计数）。
   ⚠ 聚合在 `collect_error_face` 内计算（**不是**从 `items[:top_n]` 反推 ⇒ 不受展示条数截断影响）。
4. **报告**：JSON 顶层新增 `by_rule`；markdown 报告新增「拒绝消息变体」小节（只列有变体的规则）。
5. **【扩容 2026-12-07】DF-007 的两条 closure 判据固化**：`commit_form_verdict()`（纯函数）+ 报告字段
   `commit_form_verdict` + markdown「DF-007 closure 判据」小节 + `scripts/commit-form-probe.sh`（一条命令出结论）。
   **起因**：写 DF-007 记录时发现原 closure 把「机制已部署」与「agent 已学会」混成一条 ⇒ 不拆则 2026-12-13
   会因旧样本出窗而**自动误判通过**。

## Acceptance

- [x] **AC-1 同规则分流**：同一条 `misuse.commit-form` 规则下，`legacy-compound` 与 `actionable:<class>`
      被分别标出；**规则 id 与计数口径不变**（`test_commit_form_variant_split`）。
- [x] **AC-2 聚合全量**：`by_rule` 覆盖**全部**错误项，不受 `top_n` 截断影响（`test_by_rule_not_truncated_by_top_n`）。
- [x] **AC-3 不污染**：与 commit-gate 无关的消息变体为空串（`test_message_variant_helper`）。
- [x] **AC-4 口径连续**：规则表**未改** ⇒ `rules_version=1` / `rules_sha256=8063bed3…`（与 DF-007 修复前
      的 live 复测**同一份**规则表）⇒ 历史计数连续、before/after 可比。
      另加防退烧断言：`test_commit_form_rule_not_split`（**不得**把 commit-form 拆成多条规则）。
- [x] **AC-5 全量单测**：`python3 -m unittest discover -s harness/tests -t .` 退出码 0（**781 tests / OK**，含本 change 的 10 条）。
- [x] **AC-6 lint**：`ruff check harness/` 绿（All checks passed）。
- [x] **AC-7 低错清单可读**：低错清单条目带 `message_variant`（`test_low_error_items_carry_variant`）。
- [x] **AC-8 两条判据不可合并**：`commit_form_verdict` 分别给出「机制部署（`legacy-compound==0`，弱）」与
      「agent 行为（`legacy-compound + actionable:* ≤ 5`，真主判据）」，`other-commit-gate` **显式排除**
      （`CommitFormVerdictTest` 5 条）。
- [x] **AC-9 探针可跑 + 退出码语义**：`bash scripts/commit-form-probe.sh` ⇒ 0 全过 / 1 有未过 / 2 取数失败；
      窗口锚点可注入（`--now`）⇒ 可复算。**实测两条路径**：fixture（时间戳 1970 ⇒ 窗口内 0）exit 0；
      注入 7 条 legacy 的 fixture（当天时间戳）⇒ 两条 FAIL + exit 1。
- [x] **AC-10 记录指向探针**：DF-007 的 `closure` 行与 handoff 回执 §7.4 均给出探针命令（不留悬空口径）。

## design 必决项

| # | 必决项 | 答案 | 理由 |
|---|---|---|---|
| 1 | 变体放在**规则内**还是**规则间** | **规则内**（附加字段 + 聚合） | 拆规则会让旧形态计数假归零 ⇒ 假退烧 |
| 2 | 聚合口径 | **全量**（在 `top_n` 截断前算） | 从截断后的 items 反推 ⇒ 展示条数一变口径就漂 |
| 3 | `legacy-compound` 的判定 | 含「单独成段」且**无**机读前缀 | 新文案**保留**「单独成段」锚点 ⇒ 必须先判前缀，否则新旧同形 |
| 4 | 其它闭口文案 | 归 `other-commit-gate`（不并入 legacy） | 它们本来就有出路（不是 DF-007 的目标形态）⇒ 并进去会把判据做废 |
| 5 | 是否顺带做「重复被拒率」 | **不做** | 需 session 级重复计数 ⇒ 独立改动，避免把两个口径塞进一次变更 |

## Capabilities

- 让「治理面消息层改动是否真的生效 / 是否回退」在**本仓**成为可机判信号（`legacy-compound` 占比）。
- 保持 before/after 可比：规则表不动 ⇒ DF-007 的 135（修复前）与后续窗口的数字同口径。
- 为「拒绝消息可行动性」这类**跨仓告知层**修复提供通用的观测维度（不限于 commit-gate）。

## Impact

- **代码**：`harness/defect_triage.py`（+ 变体判定 + 聚合 + 报告字段 + markdown 小节）、`harness/tests/test_defect_triage.py`（+ 5 条用例）。
- **规则表**：**未改**（`harness/defect_triage_rules.json` 字节不变 ⇒ `rules_sha256` 不变）。
- **P1**：不触发（未触碰 `harness/criteria/**`、`harness/eval/**`、宿主写面清单）。
- **成本**：$0；只读。
- **对外**：报告**新增**字段（`by_rule` / `message_variant`），**不删旧字段** ⇒ 既有消费方不受影响。

## 预算与人审

- 本 change $0；不跑真模型、不调外部服务、不改其它仓。

## 推迟与 blocked

| 项 | 状态 | 原因 |
|---|---|---|
| DF-007 主判据复测（7 天窗口 `count_in_window` ≤ 5） | **blocked（等窗口）** | 判定未放宽 ⇒ 下降取决于 agent 照做 ⇒ 需治理面 commit 之后**满 7 天**的新会话样本 |
| 「重复被拒率（同一 session 同一形态 ≥2 次）」指标 | 推迟 | 需 session 级重复计数 ⇒ 独立改动 |
| ADR 措辞冲突（治理面 `docs/adr/ADR-commit-verification-gate.md:158`） | 路由给 **architect** | 决策记录属 architect；critic 已核实该句不在 rollback pin 面 |
| `prompts/build.md` D5⑧「唯一出路」措辞 | 路由给 **architect** | 落在 `.rddf/rollback/commit-gate.json` 的 pin 块内 ⇒ 改它要撤 `last_drill` + 重跑 drill + 回填 |

## 明确不做（路由出去，不是漏掉）

| 不做 | 路由目标 | 依据 | 触发条件 |
|---|---|---|---|
| 放宽治理面的 commit 门禁判定 | 治理面 architect | ADR D5⑧ / D9⑪ 决策记录 | 需要判定层变更时 |
| 改治理面 ADR / prompt 措辞 | 治理面 architect | 治理面写集 + rollback pin | 措辞修正另案 |
| 拆 `misuse.commit-form` 规则 | **永不做** | 会造成假退烧（计数因规则被拆而归零） | 永不做 |

---

## 完成记录（2026-12-06 / 扩容 2026-12-07）

- commit：`a67bb38`（变体维度 + DF-007 闭环记录 + handoff 回执）；两条判据 + 探针紧随其后
  （`git log --oneline -- scripts/commit-form-probe.sh harness/defect_triage.py`）。
- 验证：`python3 -m unittest discover -s harness/tests -t .` ⇒ **781 tests / OK**；`ruff check harness/ scripts/` ⇒ All checks passed；
  `sha256sum harness/defect_triage_rules.json` ⇒ `8063bed3…`（与 DF-007 修复前的 live 复测**同一份**规则表）；
  探针两条路径实测：1970 时间戳 fixture ⇒ 两条 PASS / exit 0；注入 7 条当天 legacy 的 fixture ⇒ 两条 FAIL / exit 1。
- 审查：**本地验收 PASS（10/10 判据，逐条有工具证据）**。⚠ 验收报告落 `.rddf/reviews/commit-form-variant-signal-verify.md`
  —— 本仓 `.gitignore` **不入库** `.rddf/reviews/**` ⇒ 该报告**换机不可复核**；**入库替代真源** = 本文件
  `## Acceptance` 的 10 条 AC + `openspec/changes/commit-form-variant-signal/proposal.md` 的 AC 表 + 下列命令：
  ```bash
  python3 -m unittest harness.tests.test_defect_triage.CommitFormVariantTest -v   # 变体维度 5 条
  python3 -m unittest harness.tests.test_defect_triage.CommitFormVerdictTest -v   # 两条判据 5 条
  python3 -m unittest discover -s harness/tests -t .                              # 全量 781
  ruff check harness/ scripts/                                                    # lint
  sha256sum harness/defect_triage_rules.json                                      # 口径连续（8063bed3…）
  bash scripts/commit-form-probe.sh --since-days 7                                # 探针（live 约 5–10 分钟）
  ```
- ⚠ **未走 `rdd-verifier` skill**：该 skill 属**当前会话的项目**（`~/.config/opencode`），而本 change 在
  **另一仓**（`rdd-workflow-e2e`）⇒ 在本会话调用会验错仓；改走本地验收（判据来源 = 本 proposal 的 AC 表）。
