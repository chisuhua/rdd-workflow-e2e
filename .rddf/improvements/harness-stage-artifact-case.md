---
优先级: P1
来源: "known-gaps #21（阶段工件类无真实适用 case ⇒ 收缩不得生效）+ 门槛②①（宿主记账只排除单条硬编码 ⇒ 假绿）+ metis 差距分析 + ADR-0008 决策 4 的 2026-12-01 再修订（4 版迭代，oracle 1+1 轮 / critic 3 轮）"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-12-01 归档）"
---

**优先级**: P1 | **来源**: known-gaps #21 · 门槛②① · metis 差距分析 · ADR-0008 决策 4（2026-12-01 再修订）
**阶段**: phase-2 | **分类**: harness | **类型**: feature
**关联规范**: `docs/adr/ADR-0008-dual-path-comparison-measurement-contract.md` 决策 4（2026-12-01 再修订；审稿记录 `.rddf/reviews/adr-0008-2026-12-01-revision-review.md` —— oracle 第 1 轮 REJECT → critic 第 1 轮 AWC → oracle 第 2 轮 REJECT → critic 第 2 轮 REJECT → critic 第 3 轮 REJECT；**末轮 2 BLOCKER 已按审查者给出的验证建议修复，且经用户裁决「停止评审循环」，修复未经第 5 轮复审** —— 该残余由本 change 的 P2.5 + verifier 用真实代码复核）
**前置**: B2 已归档（`openspec/changes/archive/2026-12-01-harness-eval-domain-contraction/`）⇒ 收窄口径 / 共享向量 / P1 义务 / 哨兵已就绪

## Why

**收缩激活的四条门槛里，有两条至今无法由实施者「诚实地」满足；而按旧口径硬做只会产出假证据。**

1. **门槛①（阶段工件类有真实适用 case）现在是「声明式」的**：只要求有一条 `process_layer.stage_artifacts: true` 的 case。但**声明 true 只让判定代码走一次 else 分支**，不改变任何事实来源（实测三个 case 全 `false`，该类真跑取值恒「不适用」）⇒ **分支覆盖冒充适用性**。ADR-0008 的 2026-12-01 再修订据此确立一般原则：**任何可由实施者自行声明即满足的门槛，不得作为激活闸门**。
2. **门槛②①（宿主记账不计入 solver 产出）仍是单条硬编码**：`projection.HARNESS_LEASE_ARTIFACTS = (".rddf/state/role-claims.json",)`（`harness/eval/projection.py:232`）⇒ 宿主写的 `role.json` / `pair.json` / `sessions.json` / 锁 / 临时残留会被当成 solver 产出的阶段工件 ⇒ 判 `pass`（假绿）。
3. **阶段工件类三子项只实现了一个**（`ownership` = 存在 + 未被 commit），且「三子项 → 单值」归一规则此前未定义；`gate_discipline` / `improvement_record` 无任何判定。
4. **流程层判定的输入面本身就是错的**：现实现扫 `PROCESS_ARTIFACTS` 全根取 `exists_paths`（`projection.py:283-290` / `:367-370`）⇒ 「删一条不影响」（`缺产出` 判不出）、且**未声明的流程工件写入不被察觉**。

**若不做**：#21 无法关闭 ⇒ 收缩**永久冻结**（门槛① 是激活前置，ADR 明文「不可改挂」）；而绕开硬做 ⇒ `.rddf/**` 写入既不被任务层判红、也不被流程层取值 ⇒ **真实检测盲区**。

## What Changes

**In Scope**

| # | 交付 | 落点 |
|---|---|---|
| 1 | `stage_artifact_paths`（case **顶层**、**判据侧**字段）：阶段工件的产物语义路径（精确路径、无通配；只为 `openspec/changes/`、`.rddf/plans/`、`.rddf/improvements/` 三类前缀；禁 `.rddf/state/**` / `.opencode/**`） | `harness/eval/cases.py` / `harness/criteria/cases/*.json` |
| 2 | **形态与交叉校验**（`validate_case` 机判，fail-closed）：① 每条路径精确 / 命中三类前缀 / 不命中禁清单；② `process_layer.stage_artifacts` 布尔**保留**，`true`+空或 `false`+非空 ⇒ 报错；③ **声明集完整性**：`stage_artifact_paths` **⊇** `reference_solution` / `alternative_solution` 的 `actions` 写出的**全部流程工件路径** | `cases.py::validate_case` |
| 3 | **域中立四条件**：`∩ contract.allowed_write_paths = ∅`；每条 ∈ 某个 `only_paths` 检查的 `allowed`（且该 check 的 `path` 根**是该路径的祖先**）；每条有 `content_*` 检查；阶段工件 case 的 `contract.artifact_path` 与声明集**不相交**（或该类 `prompt_driven: false`） | `cases.py::validate_case` |
| 4 | **事实采集**：`WorkspaceFacts` 增 `stage_artifact_exists` / `stage_artifact_contents`（**全量**采集，不复用单文件 `artifact_content`）/ `undeclared_process_artifacts`；`collect_facts` 一次读齐 | `harness/eval/projection.py` |
| 5 | **判定输入改闭式根**：声明集逐条判三态 ∪ **未声明流程工件扫描**（`PROCESS_ARTIFACTS \ 声明集 \ {.rddf/state/**}` ⇒ `.rddf/**`〔除 `state/`〕/ `openspec/**` / `.opencode/**`）；**非空 ⇒ 该类 `不达标`** | `projection.py::judge_process_layer` |
| 6 | **三子项实现**：`ownership`（输入见 5）/ `gate_discipline`（设计期声明闭合 + 运行期前置链工件实在 ⇒ 缺失取 `缺产出`）/ `improvement_record`（`.rddf/improvements/<x>.md` 含**具名常量集** 5 段标记，常量唯一定义处）；单值按 `不达标 > 缺产出 > pass`；**禁「任一 pass 即 pass」** | `projection.py` + 新 `harness/criteria/stage_gate_map.json` + `harness/criteria/improvement_record_markers.py`（或同类常量模块） |
| 7 | **`.rddf/state/**` 窄守卫**：`harness/eval/host_state_allowlist.json`（**精确相对路径**，无通配/正则）+ 守卫**无条件运行**（含 `stage_artifacts: false` 与 W0 臂）、扫描根 = trial 工作区 + solver HOME；清单外文件 ⇒ **抛错** | 新文件 + `projection.py`/`runner` + `harness/tests/` |
| 8 | **谓词与单一真源**：`unexpected_paths(changed, allowed, contracted)` 落**判据面**（`harness/criteria/oracle.py`）；流程工件前缀集**上移判据面**（`harness/criteria/` 一处定义），评测面 `eval → criteria` 单向 import | `harness/criteria/oracle.py` / `harness/criteria/*` |
| 9 | **cap-004**（阶段工件类真实适用，**单工件设计**）：fixture 不含 `.gitignore`、不含 stage 路径；`reference` / `alternative` 各只写该用例声明的**一个**阶段工件；`contract.artifact_path` 用任务产物且与声明集不相交 | `harness/criteria/cases/cap-004.json` |
| 10 | **门槛① 的 sentinel**：仓内 ≥1 个满足「声明+绑定+三态」的 case；删 case / 摘路径 / 改坏三态之一 ⇒ 变红 | 新 `harness/tests/test_stage_artifacts_applicability.py` |
| 11 | **两口径模拟**：共用 `unexpected_paths(..., contracted=True)`（收缩 = 流程工件根下的项豁免 `only_paths`）⇒ 三态结论不变 | 新测试 |
| 12 | **P1 义务同批**：既有 3 条 case 变红重跑 + **100% 再审计 `pilot-006`**（分母 = **4** = 3 重审 + 1 首审；与 pilot-001 的 7 条存量**不合并**）+ 分母重算 CLI 复算 + **baseline 双哈希人审更新** | `harness/eval/audits/pilot-006.*` / `harness/criteria/baseline.json` |
| 13 | 文档台账：known-gaps **#21**（门槛① 判定口径已落地 / **④b 真跑待预算**）、**#22**（P1 触发：`--base` 拆出另案）、**#14**（改「已闭合（2026-12-01）」+ 复现命令改 `sed -n '28p'`）、**#15**（ADR-0006 已补 `datasets/` ⇒ 闭合）；ADR-0008「关联 change」行回填本 change 名 | `docs/known-gaps-and-ownership.md` / ADR 元数据行 |

**Out of Scope（已拆为独立后续项）**

- **`p1-trigger --base`（自算提交区间、`merge-base` only、fail-closed）** ⇒ 独立小 change（与 #22 哈希方案同一族）。本 change 的 P1 义务用**现有** `--paths` 方式履行。
- **CI 接 `harness/tests`（514 个单测）+ 清 8 处硬编码 `/tmp/opencode` + `test_probe` 的 sudo skip 接 ADR-0003 决策 8 的四元组** ⇒ 独立小 change。
- **④b 真模型证据**（真实 run 的 W1 trial `pass`）⇒ 需**另批预算**。
- **收缩激活**（report schema 扩展 + 产物侧覆盖声明 + 版本位决策 + 哨兵翻转为判绿）⇒ 另案。
- 四个版本位（metrics v4 / manifest 2 / report schema 2 / trace 2）与 `kind=eval` 21 字段**不动**。

## Acceptance

### 架构与声明层
- [ ] **AC-1 架构前置已闭合**：ADR-0008 决策 4 的 2026-12-01 再修订已定案（审稿记录含 4 轮链；末轮 BLOCKER 按审查者验证建议修复）。builder **不得**改 ADR 决策（冲突 ⇒ `design_drift` 停下交回）。
- [ ] **AC-2 形态机判**（`validate_case`，每条一个反例测试）：非精确路径（含 `*`）/ 不在三类前缀 / 命中 `.rddf/state/**` 或 `.opencode/**` ⇒ **报错**。
- [ ] **AC-3 交叉校验**：`stage_artifacts: true` + 空列表、`false` + 非空 ⇒ **报错**（两测试）；`stage_artifact_paths` **不进** `CONTRACT_FIELDS`（恰等校验不动）、**进** `TASKSET_KEYS`。
- [ ] **AC-4 声明集完整性**：`stage_artifact_paths` ⊇ `reference_solution` / `alternative_solution` 写出的全部流程工件路径；构造「reference 写了未声明的流程工件」⇒ `validate_case` **报错**。
- [ ] **AC-5 域中立四条件**（各一反例）：∩ `allowed_write_paths` ≠ ∅ ⇒ 报错；不在任何 `only_paths.allowed` ⇒ 报错；`only_paths` 的 `path` 根**不是**该路径祖先（如 `path:"src"` 而路径在 `.rddf/`）⇒ 报错；无 `content_*` 检查 ⇒ 报错；`contract.artifact_path` 与声明集相交且 `prompt_driven: true` ⇒ 报错。
- [ ] **AC-6 `allowed_tokens` 扩函数**：`contract.allowed_tokens()`（函数，非字段）纳入 `case.get("stage_artifact_paths")` ⇒ 一条测试：散文提及该路径**不再**报「契约外字面串」；另一条：`render_prompt` 产物**不含**该路径说明（判据侧字段不进渲染）。

### 事实与取值
- [ ] **AC-7 事实采集**：`WorkspaceFacts` 增三字段；`collect_facts` 对声明集**全量** stat + read；`undeclared_process_artifacts` 用**闭式根** `PROCESS_ARTIFACTS \ 声明集 \ {.rddf/state/**}` 计算（含 `.rddf/roadmap/**` / `.rddf/config/**` / `.rddf/reviews/**`）。三条测试：三字段被填 / 全量内容可读 / 闭式根含 `.rddf/roadmap`。
- [ ] **AC-8 取值三态**（`judge_process_layer` 单测矩阵，**不改 mutation 框架**）：reference ⇒ `pass`；**删任意一条**（多路径用例）⇒ `缺产出`；任一被 commit ⇒ `不达标`；**额外写一条未声明流程工件**（`.opencode/x` / `.rddf/plans/junk.md` / `.rddf/roadmap/x.md` 三个反例）⇒ `不达标`。
- [ ] **AC-9 三子项**：`ownership`（输入见 AC-7/8）/ `gate_discipline`（设计期声明闭合：声明 `plan` 而无 `proposal` ⇒ `validate_case` 报错；运行期前置缺失 ⇒ `缺产出`）/ `improvement_record`（缺任一具名段标记 ⇒ `不达标`）；单值按 `不达标 > 缺产出 > pass`；**「任一 pass 即 pass」有反例**；**「某子项未实现 ⇒ 该类不得取 `pass`」有测试**（把一子项替换为未实现 ⇒ 取值 ≠ `pass` 且 `limitations` 有记录）。
- [ ] **AC-10 阶段序映射**：`harness/criteria/stage_gate_map.json` 条目 `{from, to, evidence}`、`evidence = {kind ∈ {doc,check,test}, ref: 非空}`；**方向 `improvement → proposal → plan`**（⚠ 不是反向）；`<x>` 三条路径按固定模板解析且**同一字符串**；映射是**唯一真源**（`projection.py` 不得再硬编码）；`validate_case` 校验形状与闭合。

### 窄守卫
- [ ] **AC-11 窄守卫**：`host_state_allowlist.json` 条目 = **精确相对路径**（无通配/正则）；**无条件运行**（在 `stage_artifacts: false` 的 case 与 **W0 臂**上亦运行）；扫描根 = trial 工作区 + solver HOME；清单外文件 ⇒ **抛错**（三测试：未登记抛错 / `sub/x` 借同名不通过 / `stage_artifacts:false` 与 W0 也抛错）。
- [ ] **AC-12 残余风险登记**：清单内**同名**写入不可归因（solver 写与宿主同名文件既不报错也无法区分）⇒ 写进本 change 的 `design.md` + 后续激活 change 的 `limitations`（不得宣称该面「完全判定」）。

### 谓词与两口径
- [ ] **AC-13 谓词单一真源**：流程工件前缀集在**判据面** `harness/criteria/` 一处定义；评测面 `eval → criteria` **单向 import**；用 AST 断言「判据面**不** import 评测面」且「仓内**无第二份**前缀表」；`unexpected_paths(changed, allowed, contracted)` 落判据面。
- [ ] **AC-14 两口径模拟**：共用 `unexpected_paths(..., contracted=True)`（收缩 = 流程工件根下的项豁免 `only_paths`）⇒ reference / 删一条 / commit 三态结论**不变**。

### cap-004 与 sentinel
- [ ] **AC-15 cap-004 过 ADR-0003 决策 3 八条**：① 隔离 fixture 可重放；② 机械 oracle（`kind=file_facts`）；③ reference **通过**；④ alternative（不同工具序列）**也通过**；⑤ 有变红演练（多条 mutation + `expect_red`）；⑥ 每 trial 干净环境；⑦ case 定义对 solver **不可达**（路径探针）；⑧ 审计记录（见 AC-17）。
- [ ] **AC-16 cap-004 设计约束**：**单工件**（`stage_artifact_paths` 一条；`gate_discipline` 在该 case 上单条即闭合）；fixture **不含** `.gitignore`、**不含** stage 路径；`reference` / `alternative` 各只写该一条；`contract.artifact_path` 与声明集不相交；stage path **优选** `openspec/changes/**` 或 `.rddf/improvements/**`（**不选** `.rddf/plans/**` —— 被 `.gitignore` 忽略 ⇒ commit 判定空转）；若确要选 plan 类 ⇒ commit mutation 必须 `git add -f` 且有测试。
- [ ] **AC-17 `task_orchestration_intrinsic` = `false`** + 理由（statement 显式指定路径 ⇒ W0 也可能照做 ⇒ 不能声明「内在需要编排」）；审计记录含结构化键 `w0_structural_claim: false`（**不得**散文），一条测试断言其存在且为 false。
- [ ] **AC-18 ④a（$0 硬闸门）**：**单元测试**注入 stub runner（跑 ref/alt 的 `actions`）+ `service_hooks=False` + 注入 `preflight_fn` + `workspace_factory=cases.scratch_workspace`，调 `dual_path_run.run(...)` ⇒ 该类 `pass`。⚠ docstring 与 `limitations` 写明「preflight/masking 被旁路、runner 为 stub ⇒ **证明投影已接线**，不证明隔离/宿主写入」；⚠ **不得**写成跑 CLI（`--model` 必填 ⇒ 不可能 $0）。
- [ ] **AC-19 sentinel**：`test_stage_artifacts_applicability.py` 断言「仓内 ≥1 个满足声明+绑定+三态的 case」；删 cap-004 / 摘一条 path / 改坏三态之一 ⇒ **测试变红**（三者各验）。

### P1 与审计
- [ ] **AC-20 P1 义务同批**：既有 3 条 case 变红重跑（`mutation_report()` 的 `red_match_rate` / `check_mutation_coverage` 均 1.0）；**100% 再审计 `pilot-006`**（`auditor ≠ author`，`frame_size = 4`，分母 = 4 = 3 重审 + 1 首审，记录里写明「与 pilot-001 的 7 条存量不合并」）；三率用 `harness.eval.cli audit` **复算一致**。
- [ ] **AC-21 baseline 更新的可复算等价物**（替代「提交历史可证」）：`baseline.json` 的 `rerun` 扩为 `{mutations, red_match_rate, check_mutation_coverage}`，由测试用 `cases.mutation_report()` **现场重算并逐字段相等**；且每条审计记录的 `oracle_sha` 必须等于 `criteria_hash.oracle_sha(case_path)`（⇒「先改基线后补审计/重跑」会因计数或红集不符直接红）。
- [ ] **AC-22 审计证据强度（不由作者自填）**：审计记录增 `reproduce_command` + `reproduce.log`（含 stdout 与 exit code、记录 sha256）；`evidence_mode ∈ {executed, static_read, not_observed}`；测试断言 **`evidence_mode = executed` ⟺ `reproduce.log` 存在且 exit == 0**；无 log ⇒ 只能 `static_read` 且 `judge_defect_rate` 附 `evidence_grade: reduced`；该校验做进 `audit` CLI 的输入校验（不只测单一文件）。

### 版本位与回归
- [ ] **AC-23 版本位不动**：`metrics_version` / `manifest_version` / `SCHEMA_VERSION` / `TRACE_VERSION` 不变；`kind=eval` 21 字段不变；`report.py` 的 `limitations` / `process_layer` 精确键集不变。
- [ ] **AC-24 全量单测 ≥514 且 0 失败**（`python3 -m unittest discover -s harness/tests -t .`）；⚠ 写明「`harness/tests` **不在 CI**（`.github/workflows/test.yml` 只跑 bats）⇒ 本 AC 的回归保护**只在本地生效**，CI 接入是独立 change」。

### 文档与清扫
- [ ] **AC-25 台账**：known-gaps **#21**（门槛① 判定口径已落地 / **④b 真跑待预算**）、**#22**（P1 触发 `--base` 拆出另案）、**#14**（已闭合 2026-12-01 + 复现命令 `sed -n '28p'`）、**#15**（ADR-0006 已补 `datasets/` ⇒ 闭合）；ADR-0008「关联 change」行回填本 change 名。
- [ ] **AC-26 遗留清扫**：本次范围内的 TODO / 半截实现 / 注释掉的代码 / 临时调试日志 / 被 skip 的测试 / 未替换的 mock / 临时 fallback 逐条清点并处置（或写明「本次不做」交用户）。

## metis 差距分析结论与处置（本 improvement 计 1 轮）

> metis 是本 improvement 的固定审查者（planner 规则）。其输出是**材料**（无判定行），按落点纪律写入本头部。

**隐藏意图（metis）**：真正要的是「收缩激活的最后一块前置能诚实满足」，不是「把 ADR 条文逐条实现」；已据此调整 AC 的重心（AC-15..19 全是「证明证据真的成立」而非「实现条文」）。

**歧义（已消除）**
- ④a 的「真实投影链」：ADR 已写实为**单测注入**形态（AC-18）。
- 5 段标记的具名常量集：落 `harness/criteria/improvement_record_markers.py`（AC-9/AC-6）。
- `stage_gate_map.json` 形状 / `<x>` 对齐：ADR 已写契约（AC-10）。
- 「未登记 ⇒ 抛错」的作用点：ADR 已写死（窄守卫**无条件运行**、两根扫描、精确相对路径；AC-11）。
- `task_orchestration_intrinsic`：ADR 已裁定 `false` + `w0_structural_claim: false`（AC-17）。

**metis 的 13 条「缺失的验收标准」→ 全部并入 AC**
| metis | 并入 |
|---|---|
| G1 路径形态校验 | AC-2 |
| G2 进程层 mutation 表达力 | AC-8（**改用 `judge_process_layer` 单测矩阵**，不扩 mutation 框架 —— 采纳 metis 的「后者更小」） |
| G3 事实采集缺内容 | AC-7 |
| G4 两口径 verdict 一致 | AC-14 |
| G5 `only_paths` 覆盖根须为祖先 | AC-5 |
| G6 fixture 不得预置 stage 工件 | AC-16 |
| G7 映射表契约 | AC-10 |
| G8 段标记常量唯一定义处 | AC-9 |
| G9 任一子项未实现 ⇒ 不得 `pass` | AC-9 |
| G10 registry 语义边界 | AC-11 + AC-12（registry 已按 ADR 改为**窄守卫**；同名不可归因列残余风险） |
| G11 `--base` 失败路径 | **拆出本 change**（独立小 change）；本 change 用现有 `--paths` 履行 P1 |
| G12 AC-17 不可证 | AC-21（改为 `baseline.rerun` 扩字段 + `oracle_sha` 锚定，可现场重算） |
| G13 AC-20 表述 | AC-24（「≥514 且 0 失败」+ 明写 CI 未接） |

**metis 的 AI slop 风险（已回避）**
- 「registry 空转」⇒ ADR 已删大 registry，改窄守卫（不参与判定、只报错）。
- 「`evidence_mode` 自报」⇒ 改为 `reproduce.log` 存在性 + exit code（AC-22），不再由作者填。
- 「一次测试当 ADR 结论的证明」⇒ AC-5 的反例按**机制**（祖先关系）判，不依赖 fixture 抖动。
- 「三子项 + 映射 + 常量 + registry 四件同批、任一口径不对即停」⇒ 已拆出 `--base` 与 CI 两件；余四件用 26 条 AC 分档 + metis 建议的依赖顺序。
- 「AC-23 清扫清单过笼统」⇒ 保留但明确「逐条清点并处置，或写明本次不做」，不设机判（它本身不可机判，故不列为 gate）。

**metis 的依赖顺序（采纳，写入实施顺序）**：① ADR 定案（已完成）→ ② cap-004 设计（AC-15/16/17）→ ③ 字段+校验+逐条判定+事实采集+三子项（AC-2..10）→ ④ ④a stub 测试 + sentinel + 两口径模拟（AC-14/18/19）→ ⑤ P1：变红重跑 + `pilot-006` + baseline 更新（AC-20..22）→ ⑥（另案）CI 接单测 → ⑦（另案）收缩激活 + ④b 真跑。⚠ metis 强调「两口径 verdict 一致必须在第 ③ 步就设计进去，否则第 ⑦ 步才发现 cap-004 靠 `only_paths` 泄漏维持绿 ⇒ 返工」。

## Capabilities

- 「阶段工件类」从**空管子**变成**有真实取值、且额外流程工件写入会被判红**的类 ⇒ 收缩的「唯一补偿控制是流程层」这条安全论证**第一次有真证据**。
- **宿主记账不再污染判定**：`.rddf/state/**` 由精确相对路径窄守卫无条件接管，清单外写入直接抛错。
- 判据审计的**证据强度可机判**（`reproduce.log` 的存在性 + exit code ⇒ `evidence_mode`），杜绝「静态审读冒充独立复跑」。
- 阶段序映射成为**唯一真源**，`gate_discipline` 有非空转的判定。

## Impact

**正面**
- 关闭 #21 的静态部分；门槛① 从「声明」变成「可机判 + 可回归」；收缩激活的前置从「两条空口径」变成「一条待真跑、一条已就绪」。

**负面 / 代价**
- **判据面扩展**：新增 case 字段 / 阶段序映射 / 段标记常量 / 窄守卫清单 ⇒ `taskset_version` **全变**（`_collect` 用 `data.get`，新增键让所有 case 序列化子集出现 `null`）⇒ baseline 必须**人审更新**。
- **审计工作量**：100% 再审计（frame = 4）+ 变红重跑 + 分母重算，属固定预算行。
- 三子项 + 映射表 + 窄守卫 + 谓词上移，四件新机制同批落地 ⇒ 任一口径不对即 `design_drift` 停（已用 26 条 AC 分档降低耦合）。

**风险**
- **W1/W2 自然多产出**：cap-004 声明集只能覆盖 ref/alt 写出的路径；W2 按 rdd 流程自然多写 `design.md` / `tasks.md` / `.rddf/plans/<x>.md` ⇒ 会被判「未声明流程工件 ⇒ 不达标」= **假红**。处置：由 ④b 真跑暴露 ⇒ 扩声明集或该 case 不参与该臂，记 `limitations`；**不得**放宽「未声明即有罪」来掩盖。
- **④a 的 $0 可达性**：`dual_path_run` 的 preflight / isolation 相关开关若阻断，④a 表述需回填 ADR（AC-18 已写死不得静默放宽）。
- **ADR 末轮 BLOCKER 的修复未经第 5 轮复审**（用户已裁决停止评审循环）⇒ 由本 change 的 P2.5 + verifier 用真实代码复核；若代码实现暴露 ADR 口径不可行 ⇒ `design_drift` 交回 architect。
- **收缩仍未激活**：本 change 完成 ≠ 收缩生效；门槛②① 落地后仍需 ④b 真跑证据与激活决策。

**依赖 / 顺序**
- `baseline` 更新用 AC-21 的可复算等价物保证「不能先改基线后补审计」。
- ④b 真跑需另批预算；`--base` 与「CI 接单测」已拆为独立 change。
