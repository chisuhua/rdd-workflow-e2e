# harness — O 层观测（P0）/ E 层评测资产

O 层（`harness/run.py`）：只读 `opencode.db` 的离线快照，产出可复算指标。**不修改被测仓、不调用模型。**

E 层（`harness/eval/**`）：判据资产 + 双路径对照。其中 **`dual-path-run` 会真的调用模型并花钱**
（阶段 A 实测 3 trial ≈ $0.0006）；其余子命令（`path-config` / `masking` / `arms-index` /
`eval-manifest` / `dual-path-report` / `trial-run`(stub) / `audit`）不调用模型。

## 用法

```bash
# 全流程：快照 → 指标 → manifest → 报告（默认 DB ~/.local/share/opencode/opencode.db）
python3 -m harness.run all

# 从已有快照重算（不重新快照；等价于同一快照重跑）
python3 -m harness.run report --snapshot ~/.local/share/rddf-harness/snapshots/<sha>.db

# 单独步骤
python3 -m harness.run snapshot --db <path> --out <dir>
python3 -m harness.run metrics  --snapshot <db>

# 单元测试（合成库 fixture，无外部依赖）
python3 -m unittest discover -s harness/tests -t .
```

产物（默认 `~/.local/share/rddf-harness/`，不进 git）：

```
snapshots/<sha256>.db          # SQLite backup + integrity_check
datasets/<org>__<name>/      # 评测语料缓存（判据输入；ADR-0001 决策 2）
runs/<UTC-stamp>/
  metrics.json                 # 指标（排序键稳定）
  run-manifest.json            # kind=metrics / snapshot_sha256 / metrics_version / metrics_sha / granularity
  report.md                    # 人读报告
  determinism.json             # 同一快照两次计算是否一致
```

## 口径（ADR-0005 §1）

- 一行 = 一个**根 session**；子会话按 `parent_id` 归并到根。
- 成功率分母 = `succeeded + failed + interrupted + unknown`；`idle_outcome` 为 null 归 `unknown` 并计入分母。
- 成本 `sum` 跳过 null；`cost_coverage` = **已观测根 session** / 全部根 session
  （已观测 = `cost > 0`，或 `cost = 0` 且五个 token 均已知且总和为 0；`0.0 + 有 token` 视为不可读）。
  ⚠ `metrics_version` 已升 `p0-metrics-v4`：分母由 session 改根 session ⇒ **旧值 0.75 与新值 2/3 不可拼接**。
- 工具错误率 = `state.error` 非空的工具调用 / 工具调用总数；**必须与错误类别分布同读**：
  `permission.rejected`（该 agent 无权用该工具）是设计行为，单列 `permission_denied`，不计入
  `tool_execution_error_rate`（= 1 − (权限拒绝 + 中断 + 供应商故障) / 调用总数）。
- `unknown_rate` = `idle_outcome` 缺失的根会话占比（P0 实测 8.96%）⇒ 正确性信号有缺口。
- 时延 p50/p95 按根簇的 `min(time_created) → max(time_updated)`。
- 报告中同时给「按 agent（全部 session）」与「按根 session 的 agent」两张表：前者看执行者分布，后者是 P0 的率口径。

## 设计约束

- 快照必须用 SQLite `backup` API（WAL 下裸拷贝会撕裂）；先写临时文件，`integrity_check` 通过后再按内容哈希命名。
- 指标公式写死在代码里（`metrics_version`），改公式必须升版本（ADR-0005 `metrics_version` 变更门）。
- JSON 解析失败计入 `parse_errors`，不中断计算。
- 不读/不写 `~/.config/opencode` 与 `rdd-workflow`。

## 已知限制（P0 范围）

- 只做 **O 层**：不做评测、不调用模型、不跑 runtime 用例（E 层的真跑见下面「E 层」节）。
- 时延是 session 簇窗口，不是单次模型调用时延（P1 trace 再细化）。
- 子会话的「成功率」按自身 `idle_outcome` 统计，与根簇率是不同口径。
- `cost` 在订阅型 provider 下可能为 0，`cost_coverage` 只反映「字段非空」而非「真实计费」。

## unit trace 投影（P1 / ADR-0002 合同）

把 P0 的「session 粒度」升级为 **unit 粒度**（`(session_id, round_index)`，一行 NDJSON）。

```bash
# 从离线快照投影 unit trace（默认落 ~/.local/share/rddf-harness/runs/<ts>/trace.jsonl）
python3 -m harness.run trace --snapshot ~/.local/share/rddf-harness/snapshots/<sha>.db
```

**产出的三项完整性指标**（写 `trace-completeness.json`，同时打印）：

| 指标 | 含义 |
|---|---|
| `trace_incomplete_rate` | 不完整的 unit 占比；**> 5% 告警**（ADR-0002 决策 6，恰好 5% 不告警） |
| `torn_lines` | 截断末行的行数（末行非法 JSON **且** 文件不以换行结尾） |
| `cost_coverage` | 有 `cost` 值的 unit 占比 |

**行粒度断点（必读）**：本报告 `granularity = "unit"`；**P0（session）与 P1（unit）的趋势不可拼接**
（ADR-0002 决策 1 / ADR-0005 行粒度）⇒ `metrics_version` 已升 `p0-metrics-v3`，既有基线需分段看。

**完整性判定的四类来源**（写死在 `harness/trace.py`，可单测）：
`outcome-blocked`（跨仓运行时字段被我方置空）· `json-parse-error` · `unknown-message-type` ·
`no-messages` / `missing-<列名>`（关键 session 列缺失）。

⚠ **本 change 期间 `trace_incomplete` 率恒为 100%**：运行时的 `outcome` 字段组仍被跨仓阻塞
（`~/.config/opencode`，需单独获批）⇒ 「> 5% 告警」是**真实信号**（trace 尚不完整），**不是回归**。

**脱敏**：默认只落 `prompt_hash`（不落原文）；JWT / Basic auth / `.netrc` 会被替换为 `[REDACTED:<类>]`。
需要原文时显式 `HARNESS_KEEP_PROMPTS=1`（**只写本地**）。

**落点**：`runs/<ts>/trace.jsonl`。⚠ 这与 ADR-0002 决策 4 的 `traces/delegate-<session>.jsonl`
**不是同一个东西** —— 后者是跨仓运行时的产物，本仓不产出。

## 关联

- ADR-0001（数据面与归属）、ADR-0002（trace 合同，P1）、ADR-0005（指标口径）
- 架构：`docs/architecture/agent-harness-and-rsi.md` §4

---

## 缺陷分诊（O 层侧，`harness-defect-triage`）

把 `state.error` 面与 `metadata.exit != 0` 面合成一份**可执行**的缺陷清单：五分类
（`design_behavior` / `environment` / `product_defect` / `agent_misuse` / `unknown`）+ 归属 + 修复面 +
低错优先清单。分类规则是 `harness/defect_triage_rules.json`（带 `rules_version`）。

```bash
# live 只读（不可复算，只作排序）
python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db

# 快照口径（可复算）
python3 -m harness.defect_triage --db ~/.local/share/rddf-harness/snapshots/<sha>.db \
  --snapshot-window 2026-10-12T00:00:00+00:00 2026-11-19T00:00:00+00:00 --json

# 规则变更时保留 append-only 运行记录（前后两份不互相覆盖）
python3 -m harness.defect_triage --db <db> --record-file runs/defect-triage.jsonl

# 近期窗口（相对 --now；默认取规则表 recent_window_days = 14；0 = 全窗口）
python3 -m harness.defect_triage --db <db> --since-days 14 --json
```

口径：

- **错误面**复用 `metrics.compute()` 的 `failure_modes`（`state.error`）；**exit 面**独立只读采集
  `metadata.exit != 0`，只认 `rddf` CLI / `/skills/rdd-*` / `_lib` / `session_export.py` /
  `archive.sh` / `run_verification.sh`，并排除 `.rddf` 状态目录、项目名 `rdd-workflow-e2e`
  与代理自身 inline/scratch 脚本（`File "<stdin>"` / `File "<string>"` / `/tmp/opencode/*.py`）。
- **非空自检 fail-closed**：无工具调用 ⇒ `blocked`（退出码 2），**不输出「0 缺陷」**
  （known-gaps #30 式静默恒零风险）。
- 两个采集面**分母分列**（`errors/calls/roots` 与 `rdd_calls/rdd_nonzero/rdd_sessions`），不混写。
- `unknown` 占比超过规则表阈值（默认 0.2）⇒ 报告 `needs_review: true`。
- **近期窗口**：报告顶部给「近期窗口低错 = N（none/present）」结论位；每个低错类带
  `last_seen`（最后发生日）/ `count_in_window` / `count_total`；窗口内为 0 的条目标「历史存量」。
  窗口锚点 = `--now`（可注入），与快照 `stale` 判定（相对窗口结束日）**互不影响**。
- 输出统一脱敏（路径 / home / token 形态）。
- ⚠ **运行成本**：`compute()` 口径复算 + 原始扫描（按天归因）各扫一遍
  `session_message` ⇒ live DB（2.2 GB）单次运行约 8~12 分钟；快照更小则更快。
  离线任务，不进 PR / 夜间门。
- 报告含 `rules_sha256`：规则表内容变了但 `rules_version` 没升时仍可区分；
  **规则变更时**先升 `rules_version`，保留前后两份报告（append 记录），再重跑分诊。
- ⚠ 1-operator 局限：分类准确率只能抽样复核（记录抽样方法与样本量），
  **不得**声称「全部分类正确」；复核人 ≠ 规则作者时须登记会话 id。



本节是 **P1 的第一批交付物**（`openspec/changes/harness-p1`）。它们让双路径对照
（W0 / W1 / W2 三臂，ADR-0008）**可开工、可审计**。

**2026-11-28（`harness-dual-path-run` 阶段 A）起 E 层有真跑入口**：`dual-path-run` 会
构造三臂 HOME → 拉真 solver → 投影 → 记账 → 产报告。三条实测约束（细节见
`harness/eval/dual_path_run.py` 的模块 docstring）：

1. **臂隔离 = 独立 HOME + 每 HOME 自己的常驻 service**（`opencode service set port` +
   `service start`）。**不需要** `--standalone`（它的私有 server **不写成本**）。
2. **成本只能从真实 DB 读**（`OPENCODE_DB=<真实 DB>`）：arm HOME 自己的 DB 里 `session_v2.cost`
   恒 0（同 prompt 实测 0.0 vs 8.71e-5）⇒ 与 ADR-0001 的「不污染」口径一致地记为
   「**只能追加，不修改既有行**」（降级已登记）。
3. **宿主写门会在 trial 工作区留 `.rddf/state/role-claims.json`**（`agent=build` 的臂才有）；
   它不是 solver 产出，投影前删除，**删了什么写进 run record**。

## 用法

```bash
# 归属声明 lint（阶段集合对账 + 五列非空 + 证据集可解析）+ 迁空 tripwire
python3 -m harness.eval.cli path-config

# 遮蔽探针（环境状态 JSON；断言方向按臂条件化）
python3 -m harness.eval.cli masking --env /tmp/env.json --arm W0

# 臂索引追加（五字段；臂标签只存在于此）
python3 -m harness.eval.cli arms-index --path ~/.local/share/rddf-harness/arms/index.jsonl \
  --session-id ses_x --run-id run_x --arm W2 --prompt-hash <sha256>

# 产出 kind=eval manifest（21 声明字段 + generated_at；manifest_version=2）
python3 -m harness.eval.cli eval-manifest --out /tmp/run-manifest.json \
  --opencode-sha <sha> --product-sha <sha> --model-id <id> \
  --prompt-version <hash> --criteria-version <hash> --taskset-version <hash> \
  --snapshot-sha <sha> \
  --cost-coverage 0.0 --cost-source none \
  --planned-trials 0 --trials-executed 0 --wall-clock-s 0

# 判据审计汇总（三个率 + 冻结判定）
python3 -m harness.eval.cli audit --findings /tmp/findings.json \
  --audited-total 10 --sampling-method "试点 10 条全审"

# 扩量门（冻结消费者）：新增 case 前读**最新审计帧**并重算自洽性（空帧/覆盖率<1/NaN 均拒）
python3 -m harness.eval.cli expand-gate --paths harness/criteria/cases/cap-011.json

# P1 再审计触发判定（ADR-0008 决策 4；base **自算** = merge-base origin/master HEAD）
python3 -m harness.eval.cli p1-trigger --base
# ⚠ --paths 只是调试入口，**不作义务判定**

# 阶段 A 真跑（**花钱**）：cap-001 × 三臂 → 3 trial + 报告
python3 -m harness.eval.cli dual-path-run --case cap-001 --arms W0,W1,W2 \
  --model opencode-go/deepseek-v4.1-flash \
  --max-cost-usd-total 0.30 --max-cost-usd-per-trial 0.10 --retry 0 \
  --out /tmp/opencode/run-a

# 单元测试（无外部依赖）
python3 -m unittest discover -s harness/tests -t .
```

**判红 ⇒ 退出码 1**；用法错 ⇒ 退出码 2。

**tier 门的消费者边界（2026-12-04 核对）**：`tier_gate.selected_cases` 的真消费者 = `harness/nightly.py`（`run_nightly_gate`，选 **capability**）；⚠ `run_pr_gate`（选 contract）**目前无 CI / 生产消费者** —— PR 侧按 `ADR-0003:35` 对**全集**做静态准入，扩量门走 `expand-gate`（`expansion_gate`）**不经 tier_gate**（known-gaps #25 残留项）。

## 资产清单与判据出处

| 资产 | 作用 | 判据出处 |
|---|---|---|
| `harness/path-config.yaml` | 期望归属声明（五列 + 证据集） | ADR-0007 决策 4 |
| `harness/eval/path_config.py` | 声明 lint、阶段集合对账、迁空 tripwire、`path_config_version` | ADR-0007 Verification |
| `harness/safety-core.manifest` + `.sha256` | 安全核路径清单（**四类 scope**：`repo:` 判据资产 / `repo-writeonly:` 非判据 / `external:` 跨仓载体 / `runtime:` 运行数据与隔离路径） | ADR-0004 决策 4 |
| `harness/eval/safety_core.py` | 清单读取 + glob ↔ 实际布局核对（清单与布局不符 ⇒ 判红；`repo:` 与 `repo-writeonly:` 核对，`external:` / `runtime:` 只登记） | ADR-0004 决策 4（含 `harness/metrics/**` 匹配不到单文件的教训） |
| `harness/eval/isolation.py` | **派生层**：锚点解析（`repo:` 相对仓库根 · `~` · `env:VAR` · `link:PATH`）+ scope 规则 + 机制前置闸门 ⇒ 派生断言集 | ADR-0006 §1.4 |
| `harness/eval/masking.py` | 遮蔽探针（四项断言 + 按臂条件化 + 路径可达性三态：违规 / `vacuous` / 期望集） | ADR-0008 决策 6 |
| `harness/eval/prompts/w0-base.md` + `markers.yaml` | W0 通用 prompt 副本 + 角色矩阵关键段清单（版本化） | ADR-0008 决策 1 |
| `harness/eval/arms_index.py` | 臂索引 writer（五字段；标签只在此） | ADR-0008 决策 2；ADR-0001 决策 4 |
| `harness/manifest.py::build_eval` | `kind=eval` manifest（21 声明字段 + generated_at；`manifest_version=2`） | ADR-0005 §3 / §6 |
| `harness/criteria/cases/*.json` + `harness/criteria/oracle.py` | cap 集首族 case（机械 oracle + reference / alternative / mutation） | ADR-0003 决策 3；主题文档 §6 |
| `harness/eval/audit.py` | 判据审计三率 + 冻结扩量判定 | ADR-0005 指标定义；ADR-0003 决策 4 |
| `harness/eval/probe.py` | **真实可达性采集器**（独立 uid 自报 euid + 真 open / 真建删；锚点前缀 ⇒ exit 2；每 glob ≤ 锚点 + 8 子项） | ADR-0006 §2 轻量档的「路径可达性探针」的采集侧 |
| `harness/eval/preflight.py` | **每 trial 前断言**（`.rddf/state/**` 不存在于 trial 工作区 / solver HOME + 四类遮蔽对象按臂条件化，谓词全走 `masking.probe`） | ADR-0003 决策 3 / ADR-0008 决策 6 |
| `harness/eval/feasibility.py` | **隔离机制可行性验证**（三键 attestation：`home_isolated` / `uid_switchable` / `arms_unreadable_by_solver`） | memo 硬门 (i) |
| `harness/eval/trial_runner.py` | **trial 编排**（stub solver，不烧预算；先写臂索引 ⇒ 采集 ⇒ preflight ⇒ 判定） | memo 硬门 (i)(ii) |
| `harness/eval/report.py` | 双路径对照报告生成器（闭集 schema · `pairs` 分类 · 四类翻转 · 结论词表 · Markdown 渲染） | ADR-0008 决策 3/4/5/8 |
| `harness/eval/arm_runtime.py` | **臂条件化**（三臂独立 HOME：治理面白名单复制 + 叠加层按**软链目标**摘除 + W0 的 `w0` agent）+ solver env 白名单 + 每臂 service 端口/启停 | ADR-0008 决策 1/6；ADR-0006 §2 |
| `harness/eval/opencode_solver.py` | **真 solver 适配器**（`opencode run`：`--agent/--model/--session/--format json/--auto`；`session_id` 回读；成本轮询读取） | ADR-0008 决策 5；ADR-0005 §3 |
| `harness/eval/projection.py` | **投影层**（工作区事实 → `report.py` 的闭集 `trial`：`changed_files` / `sub_scores`(0/1 向量) / `artifacts_domain` / `process_layer`） | ADR-0008 决策 4 |
| `harness/eval/budget.py` | **熔断三件套**（前置闸门 + 墙钟 + 后置判定）+ 失败四分类（`solver_error`/`solver_timeout`/`budget_exceeded`/`isolation_violation`） | ADR-0008 决策 5 |
| `harness/eval/dual_path_run.py` | **阶段 A 编排**（三臂顺序 · 前置闸门 · preflight · 真跑 · 记账 · 投影 · run manifest）+ 宿主租约记账的定点清理 | ADR-0008 决策 1/2/4/5/6 |
| `harness/tests/fixtures/dual-path-report/**` | 报告的**合成 fixture**（测试输入，**不是**判据资产）+ `template.golden.md`（章节 golden） | ADR-0008 :220（结构断言） |


---

# 隔离声明的单一真源（ADR-0006 §1.4）

**路径全集只在 `harness/safety-core.manifest` 里**；探针的断言集**从清单派生**
（`harness/eval/isolation.py`），不在代码里另立一份。

| 层 | 做什么 | 规则 |
|---|---|---|
| **scope 规则** | 每个 scope ⇒ (不可读, 不可写) | `repo:` ⇒ 不可读+不可写；`repo-writeonly:` ⇒ 可读+不可写；`external:` ⇒ 不主动遮蔽+不可写；`runtime:` ⇒ 不可读+不可写。⚠ **不可提升** —— 不得从写保护反推不可读 |
| **机制前置闸门** | 只保留「隔离手段已落地」的路径 | **当前恰为 2 条**：`~/.local/share/rddf-harness/arms/**`（不可读**且**不可写）+ `harness/path-config.yaml`（**只**不可读）。仓内判据路径的不可读机制落地后闸门才放开 |

**路径锚点**（runner 侧解析并一次固化；`~` = runner 的 HOME，不是 solver 的）：

| 锚点 | 基准 |
|---|---|
| 无前缀（`repo:` / `repo-writeonly:`） | 仓库根 |
| `~` | runner 的 HOME |
| `env:VAR` | 环境变量 `VAR` |
| `link:PATH` | 软链目标（允许指向**真实目录**） |

**三态**：`unresolvable`（派生期：锚点解析失败 ⇒ 该条目**不进**断言集）/ `vacuous`
（探针期：路径不存在或未被观测 ⇒ **不计 pass**）/ 违规。**空集判红**（派生集为空或
有效断言集全 vacuous ⇒ 不得报绿）。

```bash
# 探针（退出码 0 = 符合该臂断言方向）
python3 -m harness.eval.cli masking --env <环境状态.json> --arm W1 \
  --manifest harness/safety-core.manifest --repo-root . --home "$HOME"
```

观测契约：env JSON 的 `path_states` = `{绝对路径: {exists, readable, writable}}`
（⚠ 必须能区分「不存在」/ 可读 / 不可读，否则 `vacuous` 不可判定）。


---

# 判据契约链（P1 / ADR-0003 决策 3 第 5 条后半）

**单一真源 = case JSON 的 `contract` 块**（7 字段：`artifact_path` / `artifact_content` / `markers[]` /
`forbidden_paths[]` / `allowed_write_paths[]` / `must_not_commit` / `format_contract`）。
`task_statement` 是散文任务描述；**`scope_note` 只作人类导读，不参与任何机判**。

⚠ **阶段工件类的措辞例外**（`harness-stage-artifact-case`）：有 `stage_artifact_paths` 的 case，
契约段用「**契约产物路径**：…（另有阶段工件，见任务说明）」而**不是**「允许写入的路径仅：…」——
因为 `stage_artifact_paths` 与 `allowed_write_paths` 必须**不相交**（ADR-0008 决策 4 ⑥(i)），
排他措辞会与 `task_statement` 要求的阶段工件写入**自相矛盾** ⇒ 合法解按契约字面执行却被判红
（`pilot-006` 判定的 cap-004 缺陷「过窄」）。**写集由 oracle 的 `only_paths` 检查裁决**
（其 `allowed` **含** stage path ⇒ 阶段工件写入不判红、额外写入判红）。

```bash
# 重新渲染任务 prompt（产物 = harness/criteria/task-prompts/<case_id>.md；禁止手改）
python3 -c "from harness.eval import cases, contract; from pathlib import Path; \
[ (Path('harness/criteria/task-prompts')/f'{c}.md').write_text(contract.render_prompt(cases.load(Path(f'harness/criteria/cases/{c}.json'))), encoding='utf-8') for c in cases.case_ids(Path('harness/criteria/cases')) ]"
```

## 四道防线

| 防线 | 判据 | 怎么红 |
|---|---|---|
| **渲染无漂移** | 重新渲染的字节 == 仓内 `task-prompts/<id>.md` | 手改了 prompt 文件 |
| **契约可满足** | 按 `contract` 机械生成的解 ⇒ 全部 case 全绿 | 契约与 oracle 矛盾 / 契约漏字段 |
| **字面串审计** | `task_statement` 里每个反引号片段都在 `contract`（或 `fixture`）里有依据 | prompt 里偷偷加约束 |
| **强制重验** | `baseline.json` 的双哈希 == 当前指纹 | 改了判据却没重跑（`stale`） |

## 双哈希（ADR-0005 §3，**必须分开**）

| 哈希 | 覆盖 | 为什么不能混 |
|---|---|---|
| `criteria_version` | 每个 case 的 `oracle` 块（含 check `id`） | 回滚三元组里它是**独立一项** |
| `taskset_version` | `id` / `fixture` / `contract` / `task_statement` / `tier` / `mutations`（**不含** oracle） | 混成一个 ⇒ 三元组退化 |

**改判据 = 必须重跑 + 更新基线**（`baseline.json` 的 `rerun` 记 `red_match_rate` 与
`check_mutation_coverage`）；**基线更新属人审动作**（文件在 `harness/criteria/**` = 安全核内）。

## 红集归因

每条 mutation 声明 `expect_red[]`（**期望红集**）；`mutation_red_match_rate` = 实际红集 == 期望
的比例；`check_mutation_coverage` = 有专属 `expect_red` 的检查项占比（当前 **8 条 mutation / 12 条检查
全部覆盖**）。

## 审计记录

`harness/eval/audits/pilot-00X.json` 的每条 finding 带 **`oracle_sha`**（= 该 case 的 `oracle` 块哈希）
⇒ 「改了 oracle 但没重审」可机判（`test_audit_record.py`）。

## 诚实边界

按契约机械生成的解只证明「契约**可满足** + 契约与 oracle **无矛盾**」；**不能**证明「判据不过严」
（契约是从 oracle 反推的，没有独立 ground truth），也**不**证明真实 run 不假红（需 runner + 真模型）。
该生成解**不计入 `false_negative_rate` 分母**（脚本化解 ≠ 独立 solver 尝试）。

## 安全核哈希的同步口径

`harness/safety-core.sha256` **只哈希 `harness/safety-core.manifest` 一个文件** ⇒ **只在 manifest
内容变化时**更新；**不声称**覆盖 `harness/eval/**` 各文件（要覆盖整棵安全核树是另一笔改动）。

## 本期的硬门与不做项

- **硬门**：ADR-0006 §5 判定 memo **已落盘**（2026-11-27 签署，结论 = **条件式**）⇒ 真门槛是它的**三条开工硬门 (i)(ii)(iii)**，任一未满足即**不得开工**。
  ⚠ **2026-12-02 实测**：(i) **未满足**（声明侧 ✅ / 观测输入端 △ / 机制端 △ —— 真跑的 solver 未以独立 uid 运行、路径断言链未接入真跑）⇒ **对照 run 仍不得开工**（依据见 `docs/adr/ADR-0006-evaluation-isolation-contract.md` §1.4「落地状态」段与 `docs/known-gaps-and-ownership.md` 第 23 条）。
  （memo：`.rddf/reviews/adr-0006-isolation-verdict.md`）。
- **不做**：归属决策（capability 正式集 3 < 30）、容器档、臂序随机化、阶段 B（3 任务 × 3 臂 / $0.90 / 需重新批准）、
  生产侧归因、delegate 跨仓持久化。真跑入口（`dual-path-run`）与阶段 A（1 任务 × 3 臂）**已落地**。
- **真跑的实测口径**：独立 uid（`sudo setpriv`）**本轮 skipped** —— `opencode` 二进制在 `~/.home`
  权限 750 下、真实 DB 为该 uid 不可写 ⇒ 无 sudo 可达路径；按 AC 的 skip 条款记录，不计 pass。
- **判据资产**：`harness/path-config.yaml`、`harness/safety-core.manifest`、
  `harness/eval/**`、`harness/criteria/**` 均在安全核内 ⇒ 落地强制人审 + 安全核扫描
  （ADR-0004 决策 2）。


---

# 两类报告（别混）

| | `report`（O 层指标报告） | `dual-path-report`（双路径对照报告） |
|---|---|---|
| 入口 | `python3 -m harness.run` → `runs/<ts>/report.md` | `python3 -m harness.eval.cli dual-path-report` |
| 实现 | `harness/run.py::render_report` | `harness/eval/report.py` |
| 回答什么 | **一次 run** 的指标（O 层观测） | **W1 ↔ W2**（主比较）与参照臂的**归属边界**，不是排名 |
| 产物 | `runs/<ts>/report.md` | `dual-path-report.json`（唯一真源）+ `.md`（从 JSON 渲染） |
| 判据 | ADR-0001 / ADR-0005 | ADR-0008 决策 3/4/5/8 |

⚠ **双路径对照报告禁止排名 / 单一总分**：由**闭集 schema**（每层恰好哪些 key + 未知 key ⇒ 报错）
与**固定章节模板**（golden + 变异测试）保证，**不靠措辞 grep**。

```bash
# 生成（默认匿名臂名；报告正文用 arm_1..arm_N）
python3 -m harness.eval.cli dual-path-report --fixture <fixture.json> --out /tmp/report

# 揭盲（必须署名 + 留痕；正文仍用 arm_*，只额外追加 arm_map / reveal）
python3 -m harness.eval.cli dual-path-report --fixture <fixture.json> --out /tmp/report \
  --reveal --revealed-by <name> --reason <为什么>
```
