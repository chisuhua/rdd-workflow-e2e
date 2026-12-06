# Handoff Brief — DF-007 commit-gate 调用形态反复被拒

> 面向**在 `~/.config/opencode` 仓新建会话**执行；本仓（评测面）只提供证据，不代改。
> 记录全文：`.rddf/roadmap/defect-findings-2026-12-06.md` §DF-007。

## 1. defect_id / owner_repo

- `defect_id`: **DF-007**
- `owner_repo`: `~/.config/opencode`（治理面）
- `component`: `plugins/commit-gate.ts` + `prompts/build.md`（`git commit` 必须单独成段的规则表述）
- 严重度: **最高优先级低错**（7 天 135 次 ≈ 19 次/天）

## 2. repro（命令 + 期望/实际 + 版本 pin）

- 现象: agent 用**多段命令**提交（`git commit -m "..." && echo done`），门禁按既定规则拒绝：
  `commit-gate: \`git commit\` 必须**单独成段**（不得与 \`;\` / \`&&\` / \`||\` / \`|\` / \`&\` / 换行拼接）⇒ 拒绝`
- 期望: agent **首次**即以单独成段提交（零拒绝）
- 实际: 7 天窗口 135 次被拒（last_seen 2026-12-05）；关联形态：「取不到 shell 命令」13 次、「`git -C` 会换仓」8 次
- 复现（治理面仓内）:
  1. 准备临时 git 仓库（`git init` + 一次提交）
  2. 通过 agent 发出 `git commit -m "x" && echo done`
  3. 观察门禁拒绝 ⇒ agent 重试 ⇒ 记录一轮往返的形态
- 版本 pin: 治理面 `~/.config/opencode` 当前 commit（用 `git -C ~/.config/opencode rev-parse HEAD` 取）+ 门禁规则出处 `prompts/build.md` D5⑧

## 3. scope（允许改什么）

- `~/.config/opencode/prompts/build.md`（D5⑧ 段落的**可执行表述**）
- `~/.config/opencode/plugins/commit-gate.ts`（拒绝消息的**可操作性**；判定逻辑逐字不动）
- 允许新增：针对该形态的回归用例（若该仓有对应测试目录）

## 4. non_goals（不要做什么）

- 不要改**判定语义**（哪些形态该拒必须不变；只改「怎么告诉 agent 怎么改」）
- 不要改 `rdd-workflow-e2e` 仓（本仓只提供证据；改动需另开 change）
- 不要放宽 `commit-gate` 的多段拒绝规则本身
- 不要跑真模型批量回归（除非另有批准）

## 5. acceptance（修复 + 测试 + commit + 复测方法）

- 修复: agent 在**首次**尝试即以单独成段提交（拒绝次数显著下降；判据：**7 天窗口内 ≤ 5 次**，当前 135 次）
- 测试: 为该形态补一条回归用例（断言「多段提交被拒」仍成立，且拒绝消息包含**可执行的改写示例**）
- commit: 单一 commit，含「为什么这样改」与「判定语义未变」的声明
- 复测方法: 本仓跑 `python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --since-days 7 --json` ⇒ 看 `misuse.commit-form` 的 `count_in_window`

## 6. return（请回什么）

- commit sha + 改了什么（逐条对应 §3）
- 回归用例的运行证据
- **归因修正**（若你判定这不是 prompt/工具层问题而是门禁判定问题 ⇒ 直接说，给证据）
- 如何回本仓复测（是否需要本仓重跑任何东西）

---

## 7. 回执（治理面返回 · 2026-12-06）

> 治理面会话：`~/.config/opencode`（角色 `builder`；`lib/**` 属治理面机制面 ⇒ oracle → critic **双审**）。
> commit：**`3cf6dde`**（分支 `master`）—— `fix(commit-gate): 拒绝消息改为可行动诊断（判定语义逐字未动）`

### 7.1 改了什么（逐条对应 §3 scope）

| scope 项 | 实际 | 说明 |
|---|---|---|
| `plugins/commit-gate.ts`（拒绝消息可操作性） | ⚠ **实际改的是 `lib/commit-gate.ts`** | 拒绝消息的**生成点**在 `lib/commit-gate.ts`（`plugins/commit-gate.ts` 只是接线：读判定 → 抛错）⇒ 改消息必须落在 lib。**判定逻辑逐字未动**（§4 non_goals 遵守） |
| `prompts/build.md`（D5⑧ 表述） | **未改** | D5⑧ 那句「唯一出路」落在 `.rddf/rollback/commit-gate.json` 的 **pin 块**内 ⇒ 改它要撤 `last_drill` + 重跑 drill + 回填 ⇒ 本次不动（改为在**拒绝消息**里给出出路） |
| 回归用例 | ✅ | 层 1b +25（含 10 条「**仍拒**」负例）、接线层 +4（含 `workdir ≠ 会话目录` 两条**有判别力**用例 + heredoc live 形态正例） |

### 7.2 归因修正（§6 要求回的三项之一）

- **不是判定问题**：门禁判定矩阵与 `detail` 取值**逐字未动** ⇒ 仍拒同样形态（10 条负例钉住）。
- **真根因**：旧文案把「命令内部换目录」误归因为「整串以 `git commit ` 开头 ⇒ permission 档位失效」—— 但这类串**不以** `git commit` 开头 ⇒ 真实成因是**判定对象错位**（门禁按 shell 的 `workdir` 判暂存区 / 写集 / 验证命令，ADR D9⑪）⇒ agent 被引向错误修正方向 ⇒ 反复重试。
- **出路本就存在、只是没被告知**：shell 工具的 `workdir` 参数 + 单段 `git commit`。⇒ 修的是「**告知层面**」（消息给出可照做的下一步 + 机读分类前缀），**不是**「放行层面」。

### 7.3 验证证据

- `bun test tests/`：**1532 pass / 1 skip / 0 fail**；`tests/commit-gate.test.ts` 165 pass；`tests/commit-gate-plugin.test.ts` 15 pass；`bash scripts/check-upstream-anchors.sh` 31/31。
- 审稿：oracle（治理面）PASS-WITH-NOTES；critic **APPROVE_WITH_CONDITIONS**（`mergeable: yes` / `scope_exceeded: false`；**无 BLOCKER** ⇒ 无复审轮；3 条 SHOULD_FIX：2 条本批已修、1 条转 architect 面并已精确登记）⇒ 记录 `~/.config/opencode/.rddf/reviews/commit-gate-actionable-diagnosis-review.md`。

### 7.4 如何回本仓复测（§6 要求回的四项之一）

```bash
bash scripts/commit-form-probe.sh --since-days 7          # 一条命令出两条判据 + 退出码（0 全过 / 1 有未过 / 2 取数失败）
# 底层取数（需要看原始分布时）：
python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --since-days 7 --json \
  | jq '.by_rule["misuse.commit-form"]'
```

- ⚠ **窗口起点必须后移**到治理面 commit `3cf6dde` **之后的新会话** —— 旧窗口里全是修复前的样本 ⇒ 现在复测只会看到**窗口滚动**造成的下降（2026-12-06T15:28Z 同口径复测 = 115，**非修复效果**）。
- **两条判据要分开看**（2026-12-07 更正，原定义把「机制已部署」与「agent 已学会」混成一条）：
  | 判据 | 取数 | 何时可判 | 现状 |
  |---|---|---|---|
  | **机制部署** | `variants.legacy-compound == 0` | **2026-12-13**（旧样本出窗即满足） | 当前 115（全为修复前样本） |
  | **agent 行为（真主判据）** | `variants["legacy-compound"] + actionable:* ≤ 5` | 需**提示层对齐之后满 7 天**（≈2026-12-15 起） | 当前 115+4=119 ⇒ **不可达**：消息只改了「被拒之后」，首次形态仍撞门禁 |
- **`other-commit-gate` 不纳入**（别的形态，分类枚举有意未穷尽 ⇒ 不会归零）。

### 7.5 治理面残留（不阻塞本条闭环，但已登记）

1. **ADR 措辞冲突（architect 面）**：`docs/adr/ADR-commit-verification-gate.md:158`（D5⑩）仍写「门禁只能判定会话所在的仓」⇒ 与 D9⑪:241 冲突（该句**不在** rollback pin 面 ⇒ 改它不触发 drill）。
2. `prompts/build.md` D5⑧ 的「唯一出路」未改（pin 块内）。
3. 层 2 真宿主定向探针 3 条待跑；`cd` 是否跨 shell 调用保留未核实（文案不断言，只推荐 `workdir`）。
