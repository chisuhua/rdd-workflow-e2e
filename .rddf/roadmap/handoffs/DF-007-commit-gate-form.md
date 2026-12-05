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
