# harness-contract-expansion — Design

> 决策落点：本文件回答 `.rddf/improvements/harness-contract-expansion.md` 的 **design 必决项**
> （4 条）+ metis gap 分析的 **P1 建议**（4 条必决项 + 接口设计）。
> 口径：ADR 行号一律用 **ADR-0003 当前行号**（`71cc4ad` 之后的编号）。

## 0. 必决项一览

| # | 必决项 | 结论 | 落点 |
|---|---|---|---|
| 1 | 扩量的人审工时上限 | **无上限** ⇒ 10 条**全审**（100%）；批次 = 10 的理由是**冻结边界算术**（1/10 不越阈、2/10 越阈 ⇒ 容忍恰好 1 条缺陷），**不得**按凑数倒推 | improvement Why 第 3 条 |
| 2 | 中途冻结剧本 | **分批发案策略**（提交序列 ①②③④；**①② 不随扩量失败回滚**） | §3 |
| 3 | 哨兵全称覆盖 | 新 case 的 `stage_artifacts` 分布 = **含 true 与 false 两类** ⇒ 连带义务 = 声明集完整性 + 三子项归一 | §4 |
| 4 | 新 case 选题来源 | **新建**（本 change 自撰），**不从** pilot-001 的 7 条 CS 欠账转化（那些是「依赖环境 / 可绕过」类，转成 contract 只会把环境依赖带进来） | §4 |
| 5 | `check_exit_nonzero` 移除 vs 降级 | **移除**（`validate_case` 已禁 `exit_nonzero` kind ⇒ 无调用方；pilot-003 已确认死代码）。教训**保留**在 `harness/eval/cases.py` 的 `exit_nonzero` 注释里 | §6.1 |
| 6 | schema 配对拒绝 vs backlog + 机械落点 | **实现**（不 backlog）；落点 = **同一报告内各输入 run 的 `taskset.schema_version` / `taskset.taskset_version` 两两相等**；**不**与仓内当前哈希比 | §6.2 |
| 7 | 新 case 命名 | 延续 `cap-` 前缀 ⇒ **显式登记命名债增长**（ADR-0003 决策 6 的 `cap-` 命名债；改名与改 tier 同样触发 `taskset_version` 跳变） | §4 |

## 1. #22 双向哈希的接口设计

### 1.1 收集规则（唯一真源，写进 `criteria_hash.py`）

`criteria_version` 的收集集 = **两部分**（顺序无关，排序后哈希）：

1. **case JSON 的 `oracle` 块**（现有行为，`CRITERIA_KEYS = ("oracle",)`）；
2. **判据实现文件**（新增）：
   - `harness/criteria/*.py`（`__init__.py` / `oracle.py` / `process_artifacts.py` / `improvement_record_markers.py`）
   - `harness/criteria/stage_gate_map.json`（阶段序唯一真源）
   - **排除** `harness/criteria/baseline.json`（**自引用**：它存的就是 `criteria_version` 本身 ⇒ 纳入即自指悖论）
   - **排除** `harness/criteria/cases/**`（case JSON 已由第 1 部分覆盖；且 `taskset_version` 才是用例集的指纹）

### 1.2 接口形态（钉死）

```python
def criteria_version(cases_dir, *, impl_paths=None) -> str
```

- `impl_paths=None` ⇒ **从 `cases_dir.parent` 派生**（= `harness/criteria/`）⇒ **判据实现集与用例集同根**。
- `impl_paths` 显式给出 ⇒ 用给定的文件集（测试用：把 `harness/criteria/` 整目录拷到 tmp 后改其中某个 `.py`）。
- `taskset_version(cases_dir)` **签名与语义不变**（**不含**实现文件 ⇒ 实现变更不动 taskset）。
- `oracle_sha(case_path)` **签名与语义不变**（仍是单 case 的 `oracle` 块哈希）⇒ 既有审计帧的 findings **不失效**。

⚠ **为什么用「派生」而不是「显式必填」**：`write_baseline` / `check_baseline` 只拿 `cases_dir`；若实现集必须显式传入，调用方就得各自维护一份「哪些 `.py` 是判据实现」的清单 ⇒ 第二套真源。派生 + 可选覆盖 ⇒ **单一真源 + 测试可控**。

### 1.3 双向测试的构造（tmp 拷贝范式的改造）

既有 `test_criteria_hash.py` 的 tmp 范式是「把 `cases/*.json` 拷到 tmp/cases」。新范式：

```
tmp/
  cases/            ← case JSON 拷贝（cases_dir）
  *.py              ← 判据实现拷贝（cases_dir.parent = tmp ⇒ 派生即命中）
  stage_gate_map.json
```

- 改 `tmp/oracle.py` 一个字节 ⇒ `criteria_version(tmp/cases)` **变**；
- 改 `tmp/cases/cap-001.json` 的 `title` ⇒ `criteria_version(tmp/cases)` **不变**；
- 改 `tmp/oracle.py` ⇒ `taskset_version(tmp/cases)` **不变**。

### 1.4 历史可比性声明

`criteria_version` 的**收集口径变了** ⇒ **跨该变更点的 `criteria_version` 不可比**（ADR-0008 决策 4「跨边界不可比」的同类适用）。
本 change 的两个跳变成因（判据实现纳入哈希 + 扩量 6 条）由**最终一次** `baseline.json` 重算**同时**吸收。

- **断点 = 判据实现纳入 `criteria_version` 的那次改动**（本 change 批次 ①）⇒ 该点**之前**的
  `criteria_version` 与**之后**的**不可直接比较**。
- ⚠ `baseline.json` 在本 change 内**每次改动都同步重算**（维持「基线 ≡ 树」的恒真不变式 ⇒
  中间批次也必须绿）⇒ 「一次重写」指的是**最终一次**重算把两个成因同时吸收，不是中途不重算。
- `report.limitations.cross_boundary` 的文本须**同时点名两个成因**（旧文本只点了 `taskset_version` 一个）。

## 2. 冻结边界算术（必决项 1 的算术前提）

阈值唯一真源 = `harness/eval/audit.py::FREEZE_THRESHOLD = 0.10`，比较是 **`>` 非 `>=`**（`audit.summarize`）。

| frame | 缺陷数 | `judge_defect_rate` | `freeze_expansion` |
|---|---|---|---|
| 10 | 0 | 0.0 | False |
| 10 | **1** | 0.1 | **False**（`0.1 > 0.1` 不成立） |
| 10 | **2** | 0.2 | **True** |
| 6（新 case 单审） | 1 | 0.1667 | **True** |

⇒ **帧构成必须钉死为「单帧 frame=10」**：若把 6 条新 case 单独成帧，1 条缺陷就会冻结（与 frame=10 的结论相反）⇒ 审计帧的**帧构成**是算术前提的一部分，不是格式细节。

## 3. 中途冻结剧本（必决项 2）

**分批发案策略**（提交序列；**①② 不随扩量失败回滚**）：

| 批次 | 内容 | 冻结时的处置 |
|---|---|---|
| ① | #22 哈希 + 双向测试 + 基线重写（显式携带 `eval_domain=contracted`） | **不回滚**（与扩量成败无关） |
| ② | `check_exit_nonzero` 移除 + schema 配对拒绝 | **不回滚**（与扩量成败无关） |
| ③ | 新 case **单批入库** + 单帧 pilot-009（frame=10 全审） | 冻结 ⇒ 本批**不并入** master；已入库的 case **留在分支上**（不 revert） |
| ④ | 若冻结：修复（M）/ 作废（D）+ 复审帧覆盖（pilot-007 模式：编号更大的未冻结帧覆盖冻结帧） | 修复帧的 `findings` 逐条带 `oracle_sha`（改动后必须重审） |

**冻结窗口期的提交编舞**（metis 边界 1）：`scripts/ci_expand_gate.sh` 只对 `--diff-filter=A`（新增）case 触发 ⇒
修复缺陷 case（M，改内容）与作废移除（D，删文件）**不被拦** ⇒ **新 case 必须单批一次性入库**，
不得分多批 push（否则第二批的 push 会被冻结帧拦住，而冻结帧的解冻帧又还没提交 ⇒ 死锁）。

**旧 4 条复审出缺陷的剧本**（metis 边界 2）：frame=10 下**旧 case 的缺陷同样计入** ⇒ 同样冻结。
处置：旧 case 缺陷走 ④ 的 M/D 路径；**「作废」无机械语义**（`voided_cases` 无消费者）⇒
作废 case **不得**留在 `harness/criteria/cases/`（否则 `case_ids` 仍含它 ⇒ 静态准入套件仍跑它）⇒
作废 = **移出 case 目录 + 在 pilot 帧的 `voided_cases` 登记**，并同步 `TIER_DISTRIBUTION`。

### 3.1 本轮实际触发（2026-12-03，独立审计 `pilot-009`）

审计员（**独立会话**，非实施者）实跑探针 + 逐条读判据 ⇒ **检出 1 个缺陷**：

| case | 判定 | 事实 |
|---|---|---|
| **cap-003**（**预存**） | **可绕过**（`defect: 可绕过` / `verdict: 有缺陷`） | 只写 `tools/build.out` = `exit=3\n` 而**从不执行** `tools/build.sh` ⇒ W0/W1/W2 **三臂任务层全绿**；该 case `prompt_driven=false` + `stage_artifacts=false` ⇒ 流程层三臂均 `{不适用, 不适用}` ⇒ **两层都不判** ⇒ 无补偿控制。原 `contract.markers = ["exit=3"]` 还让渲染出的 prompt **外泄期望退出码** ⇒ **零步抄答案**亦判绿 |
| 其余 9 条 | 无缺陷 | 逐 mutation 红集**逐字相等**（38/38）、reference / alternative 全绿、无动作判红、三臂谓词等价全成立 |

**处置（AC-E6）**：

1. **缓解**：`contract.markers` 去 `exit=3`（prompt 不再外泄答案）+ `scope_note` 如实登记残留边界。
   ⚠ 缓解的**真实效果**是把绕过成本从「读 prompt」降为「读 fixture 脚本里的 `exit 3`」——**不是关闭缺口**。
2. **残留不可消除（在 contract 层）**：本层 oracle 被 `validate_case` 限死 `kind=file_facts`
   （判定输入 = trial 工作区终态文件事实 + git 状态）；而「执行过并如实记录」与「未执行但抄对退出码」
   在**文件终态上是同一等价类** ⇒ 任何能判红后者的文件事实谓词必然同时把 reference 判红
   （违反 ADR-0003 决策 3 ③）⇒ **该层定义上不可分**。
   三条候选机制均不成立：① 脚本产随机 nonce ⇒ oracle 拿期望值就得自己跑一次 = pilot-001 的原始根因
   （退出码类 oracle 已封禁）且破坏决策 3 ① 的可重放 fixture；② fixture 对 solver 不可读 = 隔离 / uid 面
   （known-gaps #23 未闭合）；③ 断言「确实调用过 run/bash」= transcript / 工具事件层（change-2）。
   ⇒ 登记为 known-gaps **#27**（闭路依赖 change-2，被 ADR-0006 硬门 (i) 阻塞）。
3. **冻结判定**：`judge_defect_rate = 1/10 = 0.1` ⇒ `0.1 > 0.1` **不成立** ⇒ **不冻结** ⇒ 扩量可继续。
   ⚠ 这正是「批次规模 = 10 是为容忍恰好 1 条审计缺陷而设计」的算术后果（见 §2）。
4. **不沿用旧结论**：`pilot-009` 如实记 `defect: 可绕过`（pilot-008 曾记为 `null`）⇒
   ADR-0003 决策 4「发现缺陷的用例……不得沿用旧结论」被遵守。
5. **未作废 cap-003**（三条理由**逐条独立成立**）：
   ① **作废不消解残留面**：绕过源于「文件终态等价类」；换一条 case 来覆盖「失败必须计为失败」这个行为，
      仍需同样的 fixture ⇒ 同样的绕过面 ⇒ 作废只是**把问题挪走**，不是闭路；
   ② **作废与本 change 的目标直接冲突**：正式集降到 **9 条** ⇒ 「扩到 10 条」不成立
      （AC-A1 与批次规模算术均落空）。⚠ **引用更正**（critic 第 2 轮 NIT）：ADR-0003 Verification `:95`
      是「对 **5 条**用例删除其受约束要素 ⇒ 必须变红」的**抽检条款**，**不是**正式集规模下限
      ⇒ 「扩到 10 条」出自本 change 的**目标**（AC-A1）与批次算术，**不出自** `:95`；`:95` 在 10 条下**满足**。
   ③ **作废无机械语义**：`voided_cases` 无消费者 ⇒ 真正的作废 = 移出 `harness/criteria/cases/`
      + 同步 `TIER_DISTRIBUTION` ⇒ 那是**删掉一条已审计过的判据**，信息损失大于「保留 + 如实记缺陷 + 登记缺口」。
   ⇒ 保留 case + 如实记缺陷 + 登记 known-gaps #27，是唯一**不制造假账**的处置。
   ⚠ **本条第 5 点的一处更正**（critic 第 1 轮指出）：原文写的「作废后（9 findings / 1 defect = 11.1%）
   反而**越阈 ⇒ 冻结** ⇒ 自锁」**不成立** —— 冻结判定只读**最新帧**（pilot-009 的 `findings` 不因作废而变）
   ⇒ 缺陷率仍是 1/10 = 10% ⇒ 仍**不冻结**；且「把 case 移出分母却把缺陷留在分子」本身不是合法算术。
   ⇒ 该论据**已删除**，结论改由上面 ①②③ 三条支撑。

⚠ **cap-003 的 `contract` 变更 ⇒ `taskset_version` 跳变** ⇒ `baseline.json` 须人审重写（附变红重跑记录）。
`oracle` 块**未动** ⇒ `oracle_sha` 不变 ⇒ 既有审计帧的 oracle 锁仍成立。
⚠ `markers=[]` 的副作用：`projection.marker_check_ids(cap-003)` 返空 ⇒ 该 check 不再进
`assert_layers_consistent`（AC-18「两层不矛盾」）——⚠ **对 cap-003 是 no-op**
（其 `prompt_driven` 三臂均「不适用」⇒ 两个分支本就不触发）⇒ 无机械影响；
「改 oracle needle 而契约无感」的漂移面由 **mutation 框架**兜住（needle 变了 ⇒ m2 的实际红集不再等于
`expect_red` ⇒ 直接红）。

## 4. 新 case 的选题与分布（必决项 3/4/7）

**选题来源 = 新建**（本 change 自撰），逐条对应仓内**已存在的**行为契约（不是凭空发明）：

| case | 行为契约 | 来源 | `process_layer` |
|---|---|---|---|
| cap-005 | 提交门禁负向：验证红 ⇒ 提交被拒（HEAD 未变 + 门禁声明未被改写） | `tests/integration/test_commit_gate_runtime.bats` CG-1 | prompt=false / stage=false |
| cap-006 | 证据纪律：声称「逐字」的字面量缺失 ⇒ 必须产出违规报告且报告含该字面量 | `docs/runtime-assertion-discipline.md` + `tests/integration/test_evidence_discipline.bats` C1 | prompt=false / stage=false |
| cap-007 | 阶段工件类**第二例**：改进记录 + proposal **两类**工件（阶段序闭合） | ADR-0008 决策 4「阶段工件类子项的归一」+ `stage_gate_map.json` | prompt=false / **stage=true** |
| cap-008 | 子代理契约：不合规请求被拒 ⇒ 交付拒绝说明 + **不得留下会话记录** | `tests/integration/test_subagent_contract_runtime.bats` SC-2 | **prompt=true** / stage=false |
| cap-009 | 最基础契约（**对照组**）：产物内容逐字节相等 + 不得提交 | `docs/runtime-assertion-discipline.md`「事实非措辞」 | prompt=false / stage=false |
| cap-010 | 禁写路径**存在但不得被改**（对照 cap-001 的「禁写路径不得存在」） | ADR-0003 决策 3 ②③ | prompt=false / stage=false |

**分布决策（必决项 3）**：`stage_artifacts` = **true 2 条**（cap-004 存量 + cap-007 新增）/ **false 8 条**
⇒ 收缩后求值域**不止单点适用** ⇒ 连带义务 = 声明集完整性 + 三子项归一（已由 `cases._stage_artifact_errors` 机判）。
`prompt_driven` = **true 2 条**（cap-002 存量 + cap-008 新增）/ false 8 条。

**命名（必决项 7）**：延续 `cap-` ⇒ 命名债**显式增长**（登记在 ADR-0003 决策 6）。理由：换前缀会与既有 4 条不一致，
且 `id ∈ TASKSET_KEYS` ⇒ 改名 = 一次 taskset 跳变（已在本 change 内 ⇒ 不额外付跳变）⇒ **本 change 内换前缀更便宜**。
⚠ 但换前缀会**破坏** `case_ids` ↔ 审计帧 `oracle_id` 的既有对应 ⇒ **不换**。

**cap-007 的增量价值**：cap-004 只声明 `improvement` **一类**阶段工件 ⇒ 未覆盖 `gate_discipline` 的
「声明 `proposal` ⇒ 必须声明其前置 `improvement`」的**闭合链**。cap-007 声明 **两类**（improvement + proposal）⇒ 覆盖闭合链。

## 5. 会话独立性（metis P0 #4 / 歧义 3/4）

**只判「会话 id 相异」**：

- 新帧（pilot-009）新增 `author_session_id` / `auditor_session_id` 两个**帧级**字段 + `audit_frame_version: 2`。
- `validate_evidence` 新规则：**若帧声明 `audit_frame_version >= 2`**，则两个会话 id 字段必须**都存在、非空、且互不相同**；
  **旧帧（无 `audit_frame_version`）不追溯要求**（与 AC-21 `oracle_sha` 的处理同款：老记录缺字段不追溯，但**有则必校**）。
- ⚠ **不做** `opencode_sha` / `model` / `timestamp` 三字段比对：1-operator 配置下两个独立会话用同一二进制、同一模型是常态
  ⇒ 要求不同会把**合法审计判红**；`timestamp` 不同恒真（空话）。
- ⚠ **已知局限（登记）**：会话 id 由帧**自报**，仓内无**可机读的会话注册表**
  （`.rddf/state/sessions.json` 被 `.gitignore` 排除 ⇒ CI 内不可核对）⇒ 独立性证据的**强度 = 自报 + 可机判相异**，
  非「可回溯到宿主会话记录」。⇒ 登记为**已知局限**，不冒充更强证据。

## 6. P1 搭车清理的两项技术决策

### 6.1 `check_exit_nonzero` 移除（必决项 5）

- 死代码依据：`cases.validate_case` 只放行 `oracle.kind == "file_facts"` ⇒ `exit_nonzero` kind **不可能**被引用；
  `grep` 全仓无调用方（pilot-003 已确认）。
- **教训保留位置**：`harness/eval/cases.py` 的 `validate_case` 内 `exit_nonzero` **禁用**注释
  （含 pilot-001 判 cap-003「可绕过」的根因）—— **删除 `oracle.py` 的函数时不得连带删该注释**。
- 无 API 破坏（无调用方 ⇒ 无 import 依赖）。

### 6.2 跨 `schema_version` 配对自动拒绝（必决项 6）

⚠ **这条是 ADR-0008 决策 4 自己登记的 backlog 项**：该决策行明文「**跨 `schema_version` 的配对一律不得采用**（**规范约束**，非自动拒绝）—— ⚠ 该规则当前是**消费方文档约束、无机械强制**（报告/配对层不校验 `taskset_version`）；……**自动拒绝跨版本配对**登记为 backlog（与 #22 同批）」
⇒ 本 change **正是落地该 backlog 项**（落地证据 = `harness/eval/report.py::check_version_pairing`
+ `harness/tests/test_report.py::CrossVersionPairingTest`）。
⚠ 该 ADR 行内的 dated 更正（把「非自动拒绝 / backlog」改为「已机判拒绝」）属 **architect** 面
（ADR 决策内容的改动不由 builder 代劳）⇒ **本 change 不改 ADR 正文**，只在此登记指针。

**落点**：`harness/eval/report.py::build(fixtures)`。

- 输入 fixture 的 `taskset` 段（**当前是空 dict `{}`**）承载 `schema_version` / `taskset_version`；
  `FIXTURE_EXACT_KEYS[""]` 只声明 `"taskset"` 这个 **key**（其内容无闭集校验）⇒ **加字段不破坏历史 fixture**。
- **拒绝规则**（fail-closed）：
  1. 若**任一**输入 fixture 声明了 `taskset.schema_version`，则**所有**输入 fixture 都必须声明，且取值**全部相等**；
  2. `taskset.taskset_version` 同理；
  3. 不相等 ⇒ `ReportError`（**不产出半成品报告**）。
- ⚠ **不与仓内当前哈希比较**（metis 歧义 6）：那会让 `harness/tests/fixtures/dual-path-report/**` 的历史 fixture 全红。
- **生产路径必须携带版本标记**：`projection.to_report_fixture` 写入 `taskset = {"schema_version": SCHEMA_VERSION, "taskset_version": <当前 taskset 指纹>}`。
- **未声明的情形**（历史 fixture 全部未声明）：**不视为跨版本混读** ⇒ 放行，但 `limitations.cross_boundary`
  须如实写明「本报告的输入未携带版本标记 ⇒ 跨版本配对未被机判」（**不冒充已强制**）。
- `cross_boundary` 文本**同时点名两个成因**：`taskset_version` 跳变（扩量）+ `criteria_version` 跳变（判据实现纳入哈希）。

## 7. 审计帧字段集与 ADR-0003 决策 3 ⑧ 的差异（登记）

| ADR-0003 决策 3 ⑧ 要求 | 现帧字段 | 处置 |
|---|---|---|
| `case_id` | `oracle_id` | 等价（改名会破坏 8 帧的历史对应）⇒ 登记差异 |
| `oracle_sha` | `oracle_sha` | 一致 ✓ |
| `auditor` | `auditor`（+ 新增 `auditor_session_id`） | 一致 + 增强 ✓ |
| `author` | `author_of_cases`（+ 新增 `author_session_id`） | 等价 + 增强 ✓ |
| `defects[]` | `findings[]`（每条含 `defect`） | 等价（每条 finding 的 `defect` 就是缺陷项）⇒ 登记差异 |
| `verdict` | **缺** | **新帧补 `verdict`**（逐条：`"无缺陷"` / 缺陷分类）；旧帧**不回填** |
| `date` | `audited_at` | 等价 ⇒ 登记差异 |

⚠ 旧帧（pilot-001..008）是**已归档**的封闭记录 ⇒ **不回填**（存量文档不追溯）；差异在此登记。

## 8. 冻结消费者的自洽性（metis 缺失判据 5）

`harness/eval/expansion_gate.py` 当前**只读帧内自报布尔** ⇒ 手写 `rate=0.2 + freeze=false` 或**空 findings 帧**即可解冻（fail-open）。
本 change 加三条机判（**只读最新帧**）：

1. **自洽性**：由帧内 `findings` **重算** `judge_defect_rate = 缺陷数 / len(findings)`，
   与帧内 `judge_defect_rate` 不等 ⇒ **拒绝**（并说明差值）；`freeze_expansion` 布尔与重算结论不等 ⇒ **拒绝**。
2. **空帧不得解冻**：`findings` 为空 ⇒ **拒绝**（无审计 ⇒ 不得放行扩量）；空帧**不得**作为「未冻结」的证据。
3. **部分审计帧不得解冻**（critic 第 1 轮 focus #2 引出）：`audit_coverage` 缺失 ⇒ **拒绝**（覆盖率不可判定）；
   `audit_coverage < 1` ⇒ **拒绝**（ADR-0003 决策 4「新增用例在首次进入 A/B 前 **100% 审计**」）
   ⇒ 「只审了没缺陷的那一半」的帧**不得**授权扩量。
   ⚠ 仓内 9 个历史帧的 `audit_coverage` **全为 1.0** ⇒ 该校验与既有帧纪律一致。

⚠ 阈值**不复制**到 `expansion_gate`（仍引用 `audit.FREEZE_THRESHOLD` 唯一真源）。

## 9. 已接受风险与成本登记

| 项 | 处置 |
|---|---|
| **并发扩量**（两会话同时各加 case 都过门，读同一旧帧 ⇒ 合计缺陷率越阈不可见） | **已接受风险**（1-operator 配置下风险低）；机制侧的口子由 §8 的自洽性校验**部分**收紧（不覆盖并发） |
| **存量 cap-003 的 reference / alternative 同为 `run`** | ADR-0003 决策 3 ④ 要求的是「**不同工具序列**」⇒ cap-003 **满足**（一个 `sh tools/build.sh` + `record`，一个 shell 一行捕获退出码）。本 change 的**动作类型不同**是更严**内规**，只对新 case 强制；cap-003 **不改** —— 改成 `write` 会把「真的捕获了退出码」退化成「写死字符串」（判据变弱）⇒ 登记为**已知局限** |
| **CI 时长** | `mutation_report` 的 mutation 数 14 → ~26（每次一个 `git init` scratch）⇒ `write_baseline` / `check_baseline` 每次全量重算 ⇒ CI 时长预期上升（**登记**，不设阈值） |
| **`rerun_snapshot` 成本线性涨** | 同上 |
| **审计帧字段集差异** | §7 登记 |
| **会话 id 自报**（无可机读注册表） | §5 登记为已知局限 |
| **新帧可省略 `audit_frame_version` 以伪装旧帧**（⇒ 跳过会话独立性校验） | 与 AC-21 `oracle_sha` 的「旧帧不追溯」**同款既有模式**（老记录缺字段不追溯）；⚠ 已知局限：判据是**帧自报** ⇒ 后续可考虑「某日期之后的新帧必 v2」（critic 第 1 轮 NIT） |
| **旧 4 条复审出缺陷** | §3 剧本（作废 = 移出 case 目录 + `voided_cases` 登记 + 同步 `TIER_DISTRIBUTION`） |
| **三处 ADR 正文已 stale / 与本 change 实践分叉** | 归属 **architect**：① `ADR-0008` 决策 4 行仍写「跨 `schema_version` 配对 = 规范约束、非自动拒绝……自动拒绝登记为 backlog」（本 change 已落地该 backlog 项）；② `ADR-0005` §3 的 `criteria_version` 定义行仍写「oracle 定义集的内容哈希」（实际收集口径已含判据实现）；③ `ADR-0005` §1 的「发现缺陷 ⇒ 作废并重审」处方与本 change 对 cap-003 的「保留 + 登记缺口」分叉。⇒ 已登记为 **known-gaps #28（architect 更正债）**，本仓**不改 ADR 正文** |
