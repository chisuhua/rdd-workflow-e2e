---
优先级: P1
来源: "用户 2026-12-05 裁决（低级/明显错误先查出、最高优先级）+ 架构 §4.4「FAIL 模式」/ §6.1「失败统计」+ harness/metrics.py 的 failure_modes 实测 + known-gaps #30"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ 已完成并归档（2026-12-06；openspec/changes/archive/2026-12-06-harness-defect-triage/）"
---

**优先级**: P1 | **来源**: 用户 2026-12-05 裁决 + 架构 §4.4/§6.1 + `harness/metrics.py` 实测 + known-gaps #30 | **阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/architecture/agent-harness-and-rsi.md` §4.4（FAIL 模式：按 `tool name + error code` 聚类）与 §6.1（失败统计 → 选 1 个失败类）；ADR-0005 §1（指标口径）、ADR-0003 决策 2（机械 oracle 优先）
**关联**: 路线 `.rddf/roadmap/implementation-route.md` 第 O-5 行与 T1.5；工作过程 `.rddf/roadmap/working-process.md` §4（缺陷发现通道）

> ⚠ **本 improvment 未启用 metis**：调用返回 `Model unavailable: opencode/deepseek-v4.1-flash`（配额/模型不可用），未重试；已按下文「内置自检」逐条代替（6 节齐备，但不构成独立审查证据）。

## Why

**使用期错误已经抓得到，但抓到的只是计数，不是可执行的修复队列。**

- 本仓 O 层已有采集：`harness/metrics.py::compute()`（只读 `mode=ro`）输出 `failure_modes`（`tool: 归一化 error` top-20）与 `error_classes`（按 `state.error.type`）。
- 实测（2026-11-20 快照，窗口 2026-10-12 → 2026-11-19；1,854 sessions / 142,349 工具调用 / 3,157 错误）：
  - **设计行为 + 环境 ≈ 2,087（66%）**：`permission.rejected` 1,488 + `unknown` 468 + `aborted` 127 + `provider.*` 4；
  - **可归因 ≈ 1,070（34%）**：`tool.execution` 1,035 + `tool.input-json` 35；
  - top-25 里**低级明显错误 ≥ 381 次**：`bash: No tool named "bash"` 130、`shell: commit-gate 必须单独成段拒绝` 57、`edit: Invalid arguments（path/oldString/newString Missing key）` 95+、`edit: oldString 与 newString 相同` 33、`shell: 输入不可解析为 JSON` 29、`edit: Could not find oldString` 37。
- 这些是**每次会话都在付的税**，而修复**不需要预算、不需要容器**（多为 prompt / 工具 schema / 规则形态问题）⇒ 按用户裁决应排在容器档之前。
- 当前缺三样：① **分类**（设计行为 / 环境 / 真实缺陷 / 模型侧低错）；② **归属路由**（本仓 / rdd-workflow / opencode 仓）；③ **优先级策略**（低错优先，且可判）。缺了这三样，`failure_modes` 只是一张计数表，不能变成修复队列。
- 另有一个**采集面盲区**必须前置处理：known-gaps #30（会话导出器不覆盖本机 schema 的 parts 载体 ⇒ 挖掘结果**静默恒零**）⇒ 任何「零缺陷」都必须先证明采集非空。

- **结构性盲区（2026-12-05 实测确认）**：`harness/metrics.py` 的 `failure_modes` 只统计 `state.error`；而 **rdd-workflow 命令失败通常不是工具错误** —— 它们表现为 `state.status = "completed"` + `state.metadata.exit != 0`，`state.error` 为空（实测 shell part 的 state keys = `content` / `input` / `metadata` / `status`，`metadata = {"status":"completed","truncated":false,"exit":0}`）。⇒ **只按 `state.error` 挖，看不到 rdd-workflow 的 CLI/脚本失败**。必须增加第二采集面：`metadata.exit != 0` + `state.content`（stderr/输出）+ 命令归因。

### 本次预分诊（live 只读增量，2026-12-05；`reproducible: false`）

- live 窗口 2026-10-12 → 2026-12-05：3,023 sessions / 172,801 调用 / **4,237 错误**（错误率 2.22% → **2.45%**，执行失败率 1.08% → **1.24%**）。
- 11-19 → 12-05 新增错误中，可修信号前三：
  1. **`role-gate: 无法从 edit 参数解析目标路径` 33 次（新）** —— 治理面机制疑似契约漂移；fail-closed 本身正确，但可能**误拒合法写** ⇒ 归属 builder（机制面），应最先查；
  2. **`tool.input-json` +240**（35 → 275；top 中 `shell` 单条 197 次）—— 模型侧低错，重发即成功 ⇒ 修面 = 工具 schema / prompt；
  3. **commit-gate 拒绝 +70**（57 → 127）—— 规则已写死仍重复违反 ⇒ 修面 = prompt。
- ⚠ live 无快照哈希、并发写 ⇒ 只能作**排序输入**，不能作复算证据；复算证据仍以快照口径为准。

### 严格归因结果（2026-12-05）：0 条新确认的产品缺陷

对 5,957 次「实际调用 rdd-workflow 代码」的 shell 调用做 exit-code 归因：**107 次非零退出**，31 条带异常/usage。逐条看后：

| 候选 | 实际归因 | 判定 |
|---|---|---|
| `append_history.py` 后的 `KeyError: 'name'` | 脚本自身已打印 `appended: ...`（成功）；KeyError 来自**代理后续的审计脚本** | 代理侧，不是产品缺陷 |
| `rdd_verify_cmd.py` 后 `FileNotFoundError` | 脚本已打印**绝对路径** `/workspace/main/rdd-workflow/.rddf/state/verifier/...`；代理用**相对路径**去读 | 代理侧 |
| `pre_create_brainstorm_check.sh` exit 2 | 退出码来自链里的 `ls`（一个路径不存在），不是脚本 | 代理侧 |
| `skills/_lib/cli/*.py` 比较失败 | 目录已迁移到 `_lib/cli/`，代理用了旧布局 | 代理侧 / 文档漂移 |
| `ruff` F401（`test_cli_guide.py:6`） | 主线当前文件**无**该 import；来自旧状态 / 已删工作树 | 非当前缺陷 |
| 其余 Traceback | `File "<stdin>"` / `File "<string>"` / `/tmp/opencode/*.py` = **代理 inline/scratch 脚本** | 代理侧 |

⇒ **结论：运行期日志的强项是「代理行为缺陷」（治理面 / 模型侧），不是「产品代码缺陷」。** 产品缺陷的权威通道 = 产品仓自己的测试/冒烟 + `KNOWN_FAILURES` 基线；agent 日志只能产出**候选**，不能直接定案。

## 意图边界（写死，防验收按弱的那个写）

- 本 change 交付 = **分诊规则表 + 分诊脚本 + 低错优先清单 + 采集自检**；**不交付**任何修复（跨仓修复需对应仓批准）、不跑真模型、不改 `~/.config/opencode/**` 与 `rdd-workflow/**`。
- 「低级明显错误」必须是**可判定义**（见 design 必决项 2），不靠感觉。
- 分诊**一级锚 = 结构化字段 `state.error.type`**；message 只做二级子类（理由：错误消息本地化 / 版本漂移 / 内嵌路径）。
- 快照口径（可复算）与 live 只读口径（当前态、**不可复算**）**分开标注**，不得混写。

## What Changes

1. **分诊规则表**（`harness/defect_triage_rules.json`，数据化、带版本）：
   `{rule_id, match: {tool, error_type, message_contains?}, class, owner, fix_surface, requires_approval}`
   - `class` 闭集：`design_behavior` / `environment` / `product_defect` / `agent_misuse` / `unknown`；
   - `owner` 闭集：`本仓` / `rdd-workflow` / `opencode` / `—`；
   - `fix_surface`：`prompt` / `tool_schema` / `rule` / `none`。
2. **分诊脚本**（`harness/defect_triage.py`）：双采集面 —— ① 复用 `harness.metrics.compute()` 的 `state.error` 面；② **新增 exit-code 面**：`shell` 调用中 `metadata.exit != 0` 且命令命中 rdd-workflow 标记的，读 `state.content` 做签名分类（Traceback / ModuleNotFound / usage / assertion / permission）。输出：
   - top-N 失败模式的「分类 + 规则 id + 归属 + 修复面」；
   - **低错优先清单**（`agent_misuse` 按次数降序，附复现命令与分母）；
   - `unknown` 占比与待办标记。
3. **采集自检（fail-closed）**：`tool_calls >= 1` 且 `failure_modes` 非空；否则输出 `blocked`（原因 = 采集空/不可用），**不得**输出「0 缺陷」。
4. **产出路由**：本仓可改的（判据 / 分诊规则）→ `.rddf/improvements/<defect>.md`；跨仓 → issue 草案（需对应仓批准），**不直接改**被测仓。

## Acceptance

- [ ] **AC-1 分类闭集**：`class` 只出现 5 值；`unknown` 在 top-20 中占比 ≤ 20%，否则必须列待办而不是报完成。
- [ ] **AC-2 覆盖**：top-20 失败模式每条都有 `class` + `rule_id` + 归属；无「未分类」漏项。
- [ ] **AC-3 低错清单可执行**：Top 10 每条含「错误 type / 脱敏样例 / 计数 / 三个分母（错误数、工具调用数、根 session 数）/ 复现命令 / 归属 / 修复面 / 是否需批准」。
- [ ] **AC-4 非空证明**：空 DB / 无 parts ⇒ `blocked`；有数据才允许出报告（防 known-gaps #30 静默恒零）。
- [ ] **AC-5 双口径**：快照结果标 `reproducible: true` + 窗口起止；live 结果标 `reproducible: false` + 读取时刻；快照窗口结束早于阈值 ⇒ 标 `stale`。
- [ ] **AC-6 结构化优先**：一级分类只读 `state.error.type`（不依赖 message 文案）；message 仅用于二级子类且可为空。
- [ ] **AC-7 脱敏**：输出不含绝对路径 / 密钥 / 用户 home（复用 `harness/trace.py` 的 scrub 口径或等价规则，并有单测）。
- [ ] **AC-8 不触发 P1**：新增文件不触碰 `harness/criteria/**`、`harness/eval/cases.py`、`harness/eval/projection.py`、`harness/eval/criteria_hash.py`；`python3 -m harness.eval.cli p1-trigger` ⇒ NOT TRIGGERED。
- [ ] **AC-9 规则表版本化**：规则表含 `rules_version`；规则变更 ⇒ 重跑分诊并 append 一条「规则变更 + 前后分类差异」记录，不重写历史。
- [ ] **AC-11 exit-code 通道**：`metadata.exit != 0` 的 rdd-workflow 命令被单独计数（与 `state.error` 面分开），每条含 exit code + 命令 + 输出签名；不得把「非零退出」混入 `failure_modes`（两者分母不同）。
- [ ] **AC-12 命令归因精度**：命令匹配必须排除 `.rddf` 状态目录与项目名 `rdd-workflow-e2e`（实测 `rdd-[a-z]` 会把项目路径全命中 ⇒ 1,042 条误报）；同时排除**代理自身的 inline / scratch 脚本**（`File "<stdin>"`、`File "<string>"`、`/tmp/opencode/*.py`）——实测 27 条 Traceback 里大部分属此类，不是产品缺陷。只认 `rddf` CLI、`/skills/rdd-*`、`session_export.py`、`archive.sh`、`run_verification.sh`。
- [ ] **AC-13 候选定案门槛**：一条候选要算「产品缺陷」必须同时满足 —— ① 失败发生在**产品脚本自身**（不是代理 inline/scratch 脚本，也不是链里其它命令）；② 有产品脚本的 stderr/exit（stdout 成功 + 后续代理脚本失败 ≠ 产品缺陷）；③ 有可复现命令。缺一即降级为「代理侧 / 待查」。
- [ ] **AC-10 1-operator 局限声明**：分类准确率只能抽样复核（记录抽样方法与样本量），**不得**声称「全部分类正确」；复核人 ≠ 规则作者时须登记会话 id。

## design 必决项（歧义收口点，逐条有答案与理由）

| # | 必决项 | 答案 | 理由 |
|---|---|---|---|
| 1 | 分类枚举 | `design_behavior` / `environment` / `product_defect` / `agent_misuse` / `unknown`（闭集五值） | 把「设计行为」与「模型侧低错」分开，否则 47% 的 `permission.rejected` 会淹没真实缺陷；`unknown` 只作未分类 |
| 2 | 「低级明显错误」可判定义 | 满足任一：① 调用不存在的工具（如 `bash`）；② 参数 schema 违规（缺 key / 类型错）；③ 规则已写死仍重复违反（如 commit 单独成段）；④ 重发/改正即可成功（空操作、oldString 找不到、JSON 不可解析） | 四条都是**结构化可判**；不引入「看起来很低级」这种主观判断 |
| 3 | 一级分类锚 | `state.error.type`；message 只做二级 | 错误消息本地化 / 版本漂移 / 内嵌路径 ⇒ 用 message 正则做主判据会天然漂移 |
| 4 | 分母 | 错误总数 / 工具调用总数 / 根 session 数 **三列并写** | 单写「错误数」会把设计行为和环境噪声混进缺陷率 |
| 5 | 归属路由 | 本仓可改（分诊规则/判据）→ improvement；跨仓 → issue 草案（需批准）；不直接改 | 本仓无 `~/.config/opencode` / `rdd-workflow` 写权，写成「待修」会变成无法执行的清单 |
| 6b | 采集面（两条） | ① `state.error` 面；② `metadata.exit != 0` + `state.content` 面；两者**分别计数、分别分母** | rdd-workflow 失败多为非零退出（`state.error` 为空）⇒ 只挖 ① 会系统性漏掉产品缺陷 |
| 6 | 采集自检阈值 | `tool_calls >= 1` 且 `failure_modes` 非空；否则 `blocked` | known-gaps #30 的「静默恒零」必须先被拦住 |
| 7 | 快照新鲜度阈值 | 窗口结束距今天 > **7 天** ⇒ 标 `stale`；阈值写入规则表版本 | 过期快照的「当前缺陷」会误导排序；7 天是待定初值（可由用户改） |
| 8 | `product_defect` 的判据 | 至少满足：有可复现命令 + 归属仓明确 + 上游版本/commit 可指认（先例：上游退役 guide skill ⇒ 8 条已知失败） | 防止「疑似上游问题」被滥用为免责 |

## Capabilities

- 把「每次会话都在付的低错税」变成**可排序的修复队列**（按次数 × 修复面成本）。
- 为跨仓缺陷提供**带证据的 issue 草案**（复现命令 + 归属 + 版本），而不是口头描述。
- 采集非空自检，避免「零缺陷」假绿（known-gaps #30）。

## Impact

- **代码**：新增 `harness/defect_triage.py` + `harness/defect_triage_rules.json`（+ 单测）；**不改** `metrics.py`（只复用 `compute()`）。
- **P1**：不触发（不碰判据/评测触发清单，AC-8）。
- **成本**：$0；只读 DB / 快照；不调用模型。
- **跨仓**：只产出 issue 草案，不承诺修复；需对应仓批准。

## 预算与人审

- **本 change $0**：只读采集 + 纯函数分诊 + 单测。
- 跨仓修复：需 rdd-workflow / opencode 仓批准，**本节不代批**。
- 1-operator 局限：分类准确率以抽样复核为准，抽样方法与样本量写进报告。

## 推迟与 blocked

| 项 | 状态 | 原因 |
|---|---|---|
| live DB 当前值 | ✅ 已回填（2026-12-05 只读；`reproducible: false`） | 已写入本篇「本次预分诊」；复算证据仍以快照口径为准 |
| 跨仓修复（`product_defect`） | blocked | 需对应仓批准 + 版本指认 |
| 会话导出器 parts 载体（known-gaps #30） | blocked（上游） | 属 rdd-workflow 仓；本 change 只做采集非空自检 |
| 分类准确率全量复核 | 推迟 | 需独立审计员；本 change 只做抽样 |

## 明确不做（路由出去，不是漏掉）

| 不做 | 路由目标 | 依据 | 触发条件 |
|---|---|---|---|
| 改 `~/.config/opencode/prompts/**`（低错里的 prompt 类） | architect（治理面） | 治理面写集 | 分诊出低错清单后 |
| 改 `rdd-workflow/**`（产品缺陷） | rdd-workflow 仓 | 跨仓 | issue 草案获批后 |
| 改 `harness/metrics.py` 的指标口径 | builder + 版本门 | ADR-0005 `metrics_version` 变更门 | 需要新指标时 |
| 跑真模型 / 容器档 | — | 与本 change 无关 | 不适用 |
| 把分诊表当判据审计（`judge_defect_rate`） | — | 两者分母/对象不同 | 永不混用 |

## 内置自检（metis 未启用；原因：`Model unavailable`）

按 metis 的 6 节口径逐条自问并落结论（材料，不是判定）：

| 节 | 自检结论 | 落点 |
|---|---|---|
| 隐藏意图 | 真正要的是「可执行修复队列」，不是又一张报告；低错修复多在治理面 ⇒ 本仓只能出分诊与提案，不能直接修 | Why / 意图边界 / 明确不做 |
| 歧义 | 「缺陷」定义、快照 vs live 口径、「低错」边界、分母、时间窗 —— 已写死五值分类 + 四条件定义 + 三分母 + 7 天 stale 阈值 | design 必决项 1–7 / AC-5 |
| AI slop 风险 | ① 正则大全：改为「结构化 type 优先」；② unknown 兜底：设 ≤20% 上限；③ 设计行为一律豁免：要求 `permission.rejected` 仍归 `design_behavior` 并保留子类；④ 只列不写复现命令：AC-3 强制；⑤ `$0` 被读成无需批准：预算段写明跨仓需批准 | AC-1/2/3/6 + 预算段 |
| 缺失的验收标准 | 覆盖率、unknown 上限、低错可执行字段、非空证明、双口径、stale、脱敏、P1、规则版本、1-operator 局限 —— 已补 AC-1..10 | Acceptance |
| 边界情况 | 空 DB/无 parts ⇒ blocked；live 并发读 ⇒ non-reproducible；消息本地化 ⇒ type 锚；同错多因 ⇒ type 一级、message 二级；计数重复 ⇒ 模式计数与独立缺陷数分列；凭据/路径泄露 ⇒ 脱敏 | AC-4/5/6/7 + design 4 |
| 建议修改 | 全部采纳进上文；未采纳项：无（metis 实际未返回，故无外部建议可逐条对账） | 本表 |

⚠ 本表是**内置自检**，不构成独立审查证据；若后续 metis 可用，须补 1 轮并逐条对账（预算：该 improvement 1 轮）。

---

## 完成记录（2026-12-06）

- 分支 commits：`e4a23f5`（双采集面 + 分类 + 测试）、`ee9b5a7`（`--record-file` append-only）。
- 归档：`openspec/changes/archive/2026-12-06-harness-defect-triage/`；归档产物提交 `c6648ca`。
- 验证：新增 20 测试 + 全量单测通过；`ruff check` 通过；`p1-trigger` NOT TRIGGERED。
- Verdict cache：`.rddf/state/verifier/.ac-verdict-harness-defect-triage.json`（13 AC 全 pass）。
- ⚠ 已知：`commit_archive_moves` 仍失败（known-gaps #10），归档产物由 `c6648ca` 手工补提交。
