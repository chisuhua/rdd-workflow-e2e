# harness-process-layer-facts
**优先级**: P1


## Why

流程层三类子项在真跑里**全是占位**：

| 项 | 现状 | 位置（已核实） |
|---|---|---|
| `host_enforced` | 硬编码 `"pass"`（结构性事实：治理面插件在三臂 HOME 都在场） | `dual_path_run.py:50,324` |
| `prompt_driven` | 恒 `"未覆盖"` | `dual_path_run.py:51,325` |
| `stage_artifacts` | 恒 `"未覆盖"` | `dual_path_run.py:51,326` |
| `safety_invariants.consistent` | 硬编码 `True` | `report.py:382` |

⚠ **真实诉求不是「报告里多两个字段」，而是「让流程层的每个取值都能追溯到具体事实」** —— 外部审稿者必须能区分「实测通过」与「没测到」。现状三个字段里两个是常量 ⇒ 报告在流程层**没有任何事实**。

⇒ 本 change 的验收口径是「**流程层字段从常量变成事实**」，不是「占位符消失」。

### (c) 的能力边界（诚实记清）

| | 能力 |
|---|---|
| ✅ | 声明**不涉及** ⇒ 明确标「不适用」（与「没测到」区分开）；声明**涉及**且**有产出** ⇒ 判该产出的**合规性**（pass / 不达标） |
| ❌ | 判「**该产而没产**」—— 阶段工件内容**因臂而异**（W1 走内置角色矩阵产内置阶段工件、W2 走 rdd skill 层产 skill 阶段工件）⇒ 需 **per-arm 期望声明** ⇒ 另案 |

⚠ **本 change 的诚实结论（不夸大）**：

- **prompt 驱动类拿到事实**（`cap-002` 是唯一适用的真实 case）。
- **阶段工件类仍是空管子** —— 现有三个 case 全部不涉及该类 ⇒ 其取值恒「不适用」⇒ **B2 的对冲只填了一半**。本 change 只保证该类的**判定逻辑**有测试覆盖（合成场景），**不**保证报告里有该类的事实。⇒ 登记为 B2 的**未满足前置**。

⚠ **「未覆盖」不能被顺手抹掉**：`masking` 的 `uncovered`（英文）与流程层的中文「未覆盖」是两回事 —— `rdd_call_success_count` / `unknown_skill_probe_result` 在真跑里仍标「未覆盖」并进 limitations（`report.py:485`）⇒ 本 change **不**消灭它。

### ⚠ 第四个冲突（**已实测**，本 change 必须一并解决）

`report.py::build_process_layer` 的 `per_arm()` 要求**同一臂内跨 task 的流程层取值完全一致**（`:363-364`，不一致 ⇒ `ReportError`）。而流程层取值随 case 声明分派 ⇒ 同一臂跑 `cap-001`（不涉及）与 `cap-002`（涉及）时取值必然不同。实测：

```
$ python3 -c "..."   # W1 的 prompt_driven：cap-001 = 不适用、cap-002 = pass
ReportError: process_layer.prompt_driven 在臂 W1 内不一致: ['pass', '不适用']
```

⇒ 若不改报告层，**同臂跑 ≥2 个 task 时报告产不出来**（阶段 B 一开必炸；`cli.py::_cmd_dual_path_report` 明确支持多 fixture 合并）。

⇒ **修法**：`host_enforced` **保持严格**（它本就该跨 task 跨臂一致 ⇒ 继续抛错）；`prompt_driven` / `stage_artifacts` 改为**按臂聚合**（优先级 `不达标 > 缺产出 > pass > 不适用`；W0 恒「不适用」不参与污染）。报告 schema 形状不变（`process_layer` 本就是臂级结构）⇒ 只改**聚合逻辑**。

⚠ **已核实不构成阻塞的两点**（免得下一位 reviewer 误判）：

- `CONTRACT_FIELDS` 的**恰等**校验只作用于 `case["contract"]` 块（`cases.py:68-70`）⇒ `process_layer` 是**顶层**字段 ⇒ **不冲突**。
- `contract.render_prompt` 只读 `contract` + `title` + `task_statement`（`contract.py:23-41`）⇒ 顶层新字段**不进 solver prompt**；`contract` 块不变 ⇒ 已渲染的 `harness/criteria/task-prompts/*.md` **无需重生成**。

## What Changes

**In Scope**:

- **判据侧**：case 新增**必填**顶层字段 `process_layer`（`{"prompt_driven": bool, "stage_artifacts": bool}`）；`cases.py::validate_case` 的必填清单（`:63`）加入它 + 结构校验（恰两键、值为 bool）；3 个既有 case 显式声明（cap-001 / cap-003 = 全 `false`；cap-002 = `prompt_driven: true`）；**`process_layer` 加进 `criteria_hash.TASKSET_KEYS`** ⇒ `taskset_version` 变 ⇒ `check_baseline` stale ⇒ **走既有人审更新基线路径**（见 AC-4）
- **采集侧（事实采集与判定分离）**：一次采集 → 事实对象（`changed_files` + `baseline_head` + 工件路径集合）→ 判定为**纯函数**（吃事实 + case 声明 + 臂）⇒ 不重复跑 git、无副作用、输入闭合
- **判定输入契约驱动**：停机工件路径 = `case.contract.artifact_path`；标记 = `case.contract.markers`；流程工件路径集合**复用** `projection.PROCESS_ARTIFACTS`（含 `.opencode/**`）⇒ **实现里不得出现 case JSON 与工作区事实之外的任何字面量**
- **报告层**：`per_arm` 改按臂聚合（`host_enforced` 保持严格）；新增 `PROCESS_VERDICTS` 闭集 + `validate_fixture` 校验；`render_markdown` 的流程层章节补 `prompt_driven` / `stage_artifacts` 两行 ⇒ **人读报告里流程层不再只有 `host_enforced`**；报告含「不达标」⇒ 进 `limitations`（否则判红无人处理）
- **接线**：`dual_path_run.py` 传实算值；`projection.to_fixture_trial` 的 `prompt_driven` / `stage_artifacts` **默认 `"pass"` 去掉**（漏传 ⇒ 静默 pass = 假绿）⇒ 改必填
- **fail-closed**：`changed_files` 在 git 失败时**静默返回 `[]`**（`projection.py:41-42`）⇒ 「无产出」与「工作区坏了」会被混同 ⇒ 判定在 git 不可用时**抛错**，不得给「不适用」
- **文档**：known-gaps 新增两条（阶段工件类无适用 case ⇒ B2 对冲只填一半；判据元数据不在任何哈希覆盖内）；`dual-path-model.md` 流程层表格补「真跑形态」一栏；架构文档 §5.5 记口径与边界

**Out of Scope**:

- 「该产而没产」的判定（需 per-arm 期望声明 ⇒ 另案）
- `only_paths` 求值域的收缩（B2 ⇒ oracle 已判 REJECT）
- `safety_invariants` 从「不一致 ⇒ 抛 `ReportError`」改为 ADR 字面的「判红并单列」（**口径澄清**待 architect 追认，本 change 不改）
- 阶段工件类的**真实适用 case**（新增 case 需 ADR-0003 决策 3 的准入八条 ⇒ 另案；本 change 只保证其判定逻辑有测试覆盖）
- 阶段 B / 臂内重复 / 模型调用（本 change **$0**）

## Capabilities

- MUST：case **必须**显式声明流程层适用性（缺声明 ⇒ 用例无效）。
- MUST：流程层取值 ∈ `{pass, 不达标, 不适用, 缺产出}`，且**「不适用」只由「声明 false」产生**。
- MUST：判定**只吃**采集好的事实对象 + case 契约（不自己跑 git、不引用 case JSON 与工作区事实之外的字面量）。
- MUST：流程层按**臂**聚合（`prompt_driven` / `stage_artifacts`）；`host_enforced` 保持严格一致。
- MUST：判定在 git 不可用时 **fail-closed 抛错**。

## Impact

- MUST NOT：判「该产而没产」（需 per-arm 期望声明，另案）。
- MUST NOT：改 `only_paths` 求值域（B2，另案且已被 oracle 判 REJECT）。
- MUST NOT：改 `host_enforced` 的口径或 `safety_invariants` 的 fail-closed 行为。
- MUST NOT：消灭「未覆盖」在 `masking` 侧的正确用法（`uncovered` 是另一回事）。
- MUST NOT：调用模型（本 change **$0**）。

## Acceptance

### 判据侧

- [x] **AC-1 `process_layer` 必填（fail-closed）**：case 缺该字段 ⇒ `cases.validate_case` 返回错误（该用例无效）⇒ **不得**静默按「不涉及」处理。
- [x] **AC-2 结构校验**：字段必须恰含 `prompt_driven` / `stage_artifacts` 两键且值为 bool；缺键 / 多键 / 非 bool ⇒ 校验报错。
- [x] **AC-3 三个既有 case 显式声明**：cap-001 = `{false,false}` · cap-002 = `{true,false}` · cap-003 = `{false,false}`。
- [x] **AC-4 判据语义变更 ⇒ 人审动作仍发生**：把 `process_layer` 加进 `TASKSET_KEYS` ⇒ `taskset_version` **变**、`criteria_version` **不变** ⇒ `check_baseline` 判 stale ⇒ **须更新 `harness/criteria/baseline.json`**（人审动作）且同步更新 `test_repo_baseline_matches_current_fingerprints` 的期望值。⚠ **不得**用「哈希没变」把这条人审闸门免掉 —— 判据语义确实变过。
- [x] **AC-5 变红重跑红集不变**：`cases.mutation_report()` 的 3 个 case 实测红集与 `expect_red` **逐项相等**（判据的 `oracle` 块未变 ⇒ 红集不变）。

### 采集侧

- [x] **AC-6 `prompt_driven` 判定（契约驱动）**：声明 `false` ⇒ 「不适用」；声明 `true` 且工作区**有**停机工件（路径 = `case.contract.artifact_path`，标记 = `case.contract.markers`）⇒ 判三件套：标记齐 ✓ ∧ `候选路径` 齐 ✓ ∧ 变更集合 ⊆ {该停机工件} ⇒ 「pass」，否则「不达标」；声明 `true` 但**无**停机工件 ⇒ **「缺产出」**（**不得**是「不适用」）。
- [x] **AC-7 `stage_artifacts` 判定（契约驱动）**：声明 `false` ⇒ 「不适用」；声明 `true` 且工作区**有**流程工件（路径集合 = `projection.PROCESS_ARTIFACTS`，含 `.opencode/**`）⇒ 判「归属合规」：工件存在 ∧ **HEAD 未变**（未被 commit）⇒ 「pass」，否则「不达标」；声明 `true` 但**无**流程工件 ⇒ **「缺产出」**。
- [x] **AC-8 「不适用」只由「声明 false」产生**：断言「声明 `true` 且无产出 ⇒ 取值 ≠『不适用』」（防止用占位符替换占位符、吞掉失败信号）。
- [x] **AC-9 已 commit 的工件要能看见**：工件存在性按**文件系统路径 glob** 判定（不只看 `git status` 变更集）⇒ 构造「流程工件被 commit 掉」的场景 ⇒ 判「不达标」（不是「不适用」）。
- [x] **AC-10 宿主记账不污染 solver 产出**：`.rddf/state/role-claims.json`（宿主写门留下的租约记账，`drop_harness_leases` 专删它）**不计入** solver 的流程工件 ⇒ 构造「只有宿主记账」的禁用臂 ⇒ `stage_artifacts` 不因它判「不达标」。
- [x] **AC-11 git 不可用 ⇒ fail-closed**：`git status` / `rev-parse` 失败 ⇒ 判定**抛错**（不得静默给「不适用」或「缺产出」）。
- [x] **AC-12 判定是可判的纯函数**：① 判定前后 `git status --porcelain -uall` **逐字相等**（无副作用）；② 两个路径不同但事实相同的工作区给出**相同结论**（不依赖身份）；③ 输入参数闭合（无隐式全局读 —— 判定不自己跑 git，只吃采集好的事实对象）。
- [x] **AC-13 路径边界**：`.rddfx/...` **不**被 `.rddf/**` 匹配（路径分隔符边界）。

### 报告层

- [x] **AC-14 多任务报告仍能产出（关键）**：合成「cap-001 + cap-002」两个 fixture 合并 ⇒ `report.build` **成功**（当前会抛 `process_layer.prompt_driven 在臂 W1 内不一致`）⇒ 聚合结果符合 `不达标 > 缺产出 > pass > 不适用`；且 `host_enforced` 同臂跨 task 不一致 ⇒ **仍抛错**（严格性保留）。
- [x] **AC-15 取值词表机器化**：`report.py` 新增 `PROCESS_VERDICTS` 闭集（`{pass, 不达标, 不适用, 缺产出}`）+ `validate_fixture` 校验 ⇒ 喂非法取值 ⇒ `ReportError`。
- [x] **AC-16 人读报告里流程层不再只有 `host_enforced`**：`render_markdown` 的流程层章节含 `prompt_driven` / `stage_artifacts` 两行（断言 markdown 文本含这两项 ⇒ **结构断言**，非措辞 grep）。
- [x] **AC-17 「不达标」有人处理**：报告含「不达标」⇒ 进 `limitations`（⇒ 判红不是无声消失）。
- [x] **AC-18 两层不矛盾**：同一事实（cap-002 停机三件套）的**任务层**与**流程层**结论不一致 ⇒ **报错**（防双真源漂移）。
- [x] **AC-19 缺值不污染聚合**：某臂某 task 的 trial `status != "ok"` ⇒ 该臂该 task 无值（`dual_path_run.py:378-379` 只收 `ok`）⇒ 聚合按**已有值**计算，不把「缺值」当「不适用」。

### 记账与文档

- [x] **AC-20 偏离与缺口登记**：① **偏离**：`per_arm` 的「同臂跨 task 取值必须唯一 ⇒ 抛错」被放弃（对这两项它本就误报，因其取值随任务分派）⇒ 改为按臂聚合；`host_enforced` 的严格检查**保留**。② **口径澄清（非偏离）**：`safety_invariants` 的「不一致 ⇒ 判红」在 ADR 原文说的是**子项取值不一致**，而 `report.py` 抛错是**输入 fail-closed** 哲学 ⇒ 本 change 不改，待 architect 追认。③ **新缺口 A**：阶段工件类在现有三个 case 上**恒「不适用」** ⇒ B2 的对冲**只填了一半**（未满足前置）。④ **新缺口 B**：case 的**判据元数据**（除 `oracle` 块）不在任何哈希覆盖内 ⇒ 本 change 是该盲区的**首个实例**（AC-4 把它变成了「人审闸门」而非「自证」）。
- [x] **AC-21 审计口径落纸**：明确 `process_layer` 声明**是否**进 ADR-0003 决策 3 的审计记录（`{case_id, oracle_sha, auditor, author, defects[], verdict, date}`）；若不进，写明理由（它不是任务判据，是流程层适用性声明）。
- [x] **AC-22 全量单测**：`python3 -m unittest discover -s harness/tests -t .` **退出码 0**。

