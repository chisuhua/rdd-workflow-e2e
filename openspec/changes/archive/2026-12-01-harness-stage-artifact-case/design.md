# 设计说明 —— `harness-stage-artifact-case`

> 本文件是 change 的**设计落地说明 + 残余风险登记**（AC-12）。规范来源 = ADR-0008 决策 4
> （2026-12-01 再修订，`.rddf/reviews/adr-0008-2026-12-01-revision-review.md`）。
> **本 change 不改 ADR 决策**；若实现与 ADR 冲突 ⇒ `design_drift` 交回 architect。

## 1. 本 change 做什么 / 不做什么

**做**（门槛① 的**证据面**）：

- 阶段工件类的**真实适用 case**（`cap-004`）+ **声明集逐条三态**判定；
- **替代判据①** = 声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫；
- 阶段工件类**三子项归一**（`ownership` / `gate_discipline` / `improvement_record`）与「单值取最严重」；
- **④a 生产路径贯通**（$0，单测注入 ⇒ 只证明「投影已接线」）；
- **sentinel** + **两口径 verdict 一致**（模拟，非真实双跑）；
- **P1 义务同批**（变红重跑 + `pilot-006` 100% 再审计 + 分母复算 + baseline 可复算等价物）；
- **审计证据强度**（`evidence_mode` 由 `reproduce.log` 的存在性推导，不自填）。

**不做**（**范围外**，各自独立立项）：

| 不做项 | 原因 / 去向 |
|---|---|
| **激活收缩** | 激活是**另一个动作**（ADR-0008 决策 4：四条门槛全满足后**另行决策并落规范**）⇒ 本 change **求值域维持全工作区**（哨兵 `harness/tests/test_eval_domain_sentinel.py` 仍绿） |
| **④b 真模型证据** | 需真跑预算（另批）⇒ 激活 change 的 `limitations` **必须**明写「对冲在真实模型下未验证」 |
| **P1 触发的 `--base` 自算区间 + 触发清单增三项** | 与 known-gaps #22 同族 ⇒ **独立小 change**（本 change 用现有 `--paths` 履行 P1 义务） |
| **#22 的哈希方案**（判据**实现**的哈希纳入回滚三元组） | 同上，独立另案 |
| **CI 接 `harness/tests`** | 本仓 CI 只跑 bats ⇒ 单测的回归保护**只在本地生效**；接入是独立 change（含清 8 处硬编码 `/tmp/opencode` 与 `test_probe` 的 sudo skip 接决策 8 四元组） |
| **report schema / 四个版本位** | `metrics v4` / `manifest 2` / `report schema 2` / `trace 2` 不动；`kind=eval` 21 字段冻结；`report.py` 的 `limitations` / `process_layer` 精确键集不变 |

## 2. 判据面单一真源（分层优先于去重）

| 真源 | 位置 | 消费者 |
|---|---|---|
| 流程工件前缀集（`.rddf/` `openspec/` `.opencode/`）+ `unexpected_paths(changed, allowed, contracted)` | `harness/criteria/process_artifacts.py` | 评测面（`eval → criteria` **单向** import，合法） |
| 阶段序映射（`improvement → proposal → plan`）+ 每条边的 `evidence` | `harness/criteria/stage_gate_map.json` | `projection.py`（**不得**再硬编码一份） |
| 改进记录 5 段标记（具名常量集） | `harness/criteria/improvement_record_markers.py` | 判据（内容检查）+ 评测面（`improvement_record` 子项） |
| 宿主写面清单（**精确相对路径**，禁通配 / 禁正则） | `harness/eval/host_state_allowlist.json` | `projection.assert_no_unregistered_state` |

**约束**：判据面**不得** import 评测面（AST 测试）；仓内**无第二份**流程工件前缀表。

## 3. 判定流程（`judge_process_layer`）

```
事实采集（collect_facts）
  ├─ stage_artifact_exists        : 声明集逐条 stat
  ├─ stage_artifact_contents      : 声明集逐条**全量** read
  └─ undeclared_process_artifacts : 闭式根 PROCESS_ARTIFACTS \ 声明集 \ {.rddf/state/**}
判定（judge_process_layer）
  ├─ ownership         : 声明集逐条 —— 存在且未被 commit ⇒ pass；任一缺失 ⇒ 缺产出；任一被 commit ⇒ 不达标
  ├─ gate_discipline   : 阶段序前置链（按 stage_gate_map.json）—— 前置工件缺失 ⇒ 缺产出
  ├─ improvement_record: 改进记录缺任一具名段标记 ⇒ 不达标
  ├─ 未声明流程工件非空 ⇒ 该类「不达标」（越权写未声明的流程工件）
  └─ 单值 = 按「不达标 > 缺产出 > pass」取最严重（禁「任一 pass 即 pass」）
```

⚠ **两层分工**：任务层判**内容**（`content_*`），流程层判**归属与纪律** ⇒ **不得**声称「content 失败 ⇒ 流程层不达标」。
⚠ **`.rddf/state/**` 退出流程层输入**（由窄守卫接管）⇒ 不与「判定输入显式化」冲突、也不构成「登记 = 豁免」口子。

## 4. `.rddf/state/**` 窄守卫

- **无条件运行**（与 `stage_artifacts` 是否声明、与臂无关 —— 含 `stage_artifacts: false` 的 case 与 W0 臂）；
- 扫描根 = **trial 工作区 + solver HOME**（与 `preflight` 同两根）；
- 按**相对路径**匹配（**不是** basename ⇒ `.rddf/state/sub/role-claims.json` 不能借同名绕过层级）；
- 清单外 ⇒ **抛错**（**只报错、不放行**），不参与 `stage_artifact_paths` 判定；
- 宿主若产生**随机名** ⇒ **抛错是期望行为**（暴露真实写面）；处置 = 精确枚举**或**列为残余风险，**不得**用通配放行。

## 5. `cap-004` 的设计选择

- **单工件**：`stage_artifact_paths = [".rddf/improvements/cap-004.md"]`（`gate_discipline` 在该 case 上单条即闭合）；
- **stage path 选 `.rddf/improvements/**`** 的理由：⚠ 本仓 `.gitignore:20` 是 `.rddf/*`（只对 `roadmap/` `improvements/` `config/` 开白名单）⇒ **`.rddf/plans/**` 被忽略** ⇒ 若选 plan 类，默认 `git add -A` **不会**暂存它 ⇒ 「工件被 commit」子项**空转**（假绿）。该陷阱已由 `harness/tests/test_stage_artifact_gitignore_trap.py` **跑出来**（不是散文断言），并证明 `git add -f` 是唯一绕法 ⇒ 本 case 选未被忽略的前缀；
- `contract.artifact_path`（`out/summary.md`）与声明集**不相交**；`prompt_driven: false`；
- `task_orchestration_intrinsic: false`（statement 显式指定路径 ⇒ W0 也可能照做 ⇒ **不能**声明「内在需要编排」）；
- 4 条 mutation 的 `expect_red` **只覆盖任务层 check**；流程层的「被 commit ⇒ 不达标」「未声明流程工件 ⇒ 不达标」由**单测**覆盖（`test_stage_artifacts_applicability.py` / `test_stage_artifact_two_domains.py`）。

## 6. ④a 的证明边界（**不得**夸大）

- 形态：**单元测试**注入 stub runner（跑 reference / alternative 的 `actions`）+ `service_hooks=False` + 注入 `preflight_fn` + `workspace_factory=cases.scratch_workspace` ⇒ 调 `dual_path_run.run(...)` 走 `collect_facts` / `judge_process_layer` / `to_fixture_trial` 的**真实代码路径**；
- **证明的**：投影**已接线**（阶段工件类在生产路径上得 `pass`）；
- **不证明的**：`preflight` / 遮蔽 / 隔离被旁路、runner 是 stub ⇒ **不**证明隔离与宿主写入（那属 **④b**）；
- ⚠ **不得**写成跑 CLI `dual-path-run`（`--model` 必填 ⇒ 不可能 $0）。

## 7. 残余风险登记（**不得**宣称该面「完全判定」）

| # | 残余面 | 后果 | 处置 |
|---|---|---|---|
| R1 | **清单内同名写入不可归因**：solver 写一个与宿主同名的 `.rddf/state/role-claims.json` | 既**不报错**也**无法**与宿主写入区分 | 激活 change 的 `limitations` **必须**登记；**不得**称该面「完全判定」 |
| R2 | **W0 结构性短路**：`judge_process_layer` 对 W0 **恒「不适用」**（决策 1 约束 3 ③ 的依据），而本类 case 的 `task_statement` **必须**显式指定路径 ⇒ W0 也可能照做 | 「不适用」与事实不符 ⇒ **信息缺失 / 假阴性面**（**不是**假绿面） | 本 case `task_orchestration_intrinsic: false` + 审计记录含结构化键 `w0_structural_claim: false`；改「W0 恒不适用」牵动按臂聚合 ⇒ **另案** |
| R3 | **不可预知面**：W1/W2 按 rdd 流程**自然多写出**的工件（如 `openspec/changes/<x>/design.md` / `tasks.md` / `.rddf/plans/<x>.md`）无法由声明集穷举 | 收缩后可能落入「未声明 ⇒ 不达标」 | 只能由 **④b 真跑**暴露；若发生 ⇒ 要么扩声明集、要么该 case 不参与该臂（记 `limitations`）⇒ **不得**靠放宽「未声明即有罪」掩盖 |
| R4 | **清单完备性**：宿主升级新增写入 ⇒ 首次真跑**抛错** | 真跑被拦 | 处置 = **补清单**（精确相对路径），**不得**改判据绕过 |
| R5 | **两口径只是模拟**：本 change 的「收缩前后 verdict 一致」用 `unexpected_paths(..., contracted=True)` **模拟**（生产实现与测试共用同一函数） | 非真实双跑 | 真实双跑只在**激活 change** 里做 |

## 8. P1 义务与审计证据强度

- **触发**：本 change 的提交区间路径集命中 ① `harness/criteria/**` ⇒ P1 **必然触发**（`harness/eval/commit_paths.py::p1_trigger_hits` + `cli p1-trigger`）。
- **同批交付**：变红重跑（`cases.mutation_report()` ⇒ `red_match_rate` / `check_mutation_coverage` 均 1.0）+ **100% 再审计**（`pilot-006`：`auditor ≠ author`，`frame_size = 4` = 3 重审 + 1 首审，**分母 = 4**，**与 pilot-001 的 7 条存量不合并**）+ 三率 CLI 复算 + **baseline 双哈希人审更新**。
- **baseline 的可复算等价物**（AC-21）：`baseline.json` 的 `rerun` 扩为 `{mutations, red_match_rate, check_mutation_coverage}` ⇒ 由测试**现场重算**并**逐字段相等**；每条审计记录的 `oracle_sha` 必须等于 `criteria_hash.oracle_sha(case_path)` ⇒ 「先改基线后补审计/重跑」会直接红。
- **审计证据强度**（AC-22）：`evidence_mode ∈ {executed, static_read, not_observed}`，**由 `reproduce.log` 的存在性 + `exit_code` 推导**（**不由作者自填**）：`executed` ⟺ log 存在且 `exit_code == 0`（**双向**）；log 的 `sha256` 必须与记录一致；无 log ⇒ 只能 `static_read` / `not_observed` 且 `evidence_grade: reduced`。该校验做进 **`cli audit` 的输入校验**（退出码 2）。

## 9. 审计轮次与判出缺陷的处置（**不掩盖**）

| 轮次 | frame | 分母 | `judge_defect_rate` | 冻结 | 结论 |
|---|---|---|---|---|---|
| `pilot-006` | 4（3 重审 + 1 首审） | 4 | **0.25** | **冻结扩量 = true** | cap-001/002/003 = `null`；**cap-004 = `过窄` ⇒ 作废** |
| `pilot-007` | 1（cap-004 重审） | 1 | 见记录 | 见记录 | 重审结论（**不得沿用 pilot-006 的旧结论**） |

**pilot-006 判出的 cap-004 缺陷（`过窄`）**：

- **现象**：渲染出的任务 prompt 写「**允许写入的路径仅**：`out/summary.md`」（来自 `contract.allowed_write_paths`），而 `task_statement` 又强制写 `.rddf/improvements/cap-004.md`；`validate_case` 禁止二者相交（ADR-0008 决策 4 ⑥(i)）⇒ `contract` 无法表达 oracle 实际允许的写集（`only_paths` 含**两条**路径）⇒ **假红**（按 prompt 字面执行 ⇒ 红集 `{stage-sections}`）+ **假绿**（违反该「仅」声明 ⇒ `only-allowed-paths` 仍绿）。
- **修法**：`harness/eval/contract.py::render_prompt` 对**有 `stage_artifact_paths` 的 case** 改用**非排他**措辞「契约产物路径：…（另有阶段工件，见任务说明）」；**非**阶段工件类 case 的渲染**逐字节不变**。
- **为什么不是 `design_drift`**：ADR 的 ⑥(i)（`stage_artifact_paths ∩ contract.allowed_write_paths = ∅`）与「判据侧字段**不进** prompt 渲染」**均未改动**；改的只是**措辞**（原措辞把「比较域产物」误写成「排他写集」⇒ 与任务说明自相矛盾）⇒ **不触碰任何 ADR 决策** ⇒ 属实现缺陷修复（ADR 的处置口径：「④a 不可达 ⇒ **case 缺陷**（修 case，**不得**为变绿调判据）」的同族）。
- **回归护栏**：`harness/tests/test_stage_artifact_validation.py` 三条新测试 —— 阶段工件 case 的契约段**不得**出现排他措辞（`允许写入的路径仅` / `仅：`）、契约段**不得**出现 stage path、非阶段工件类 case **仍**用排他措辞（⇒ 既有 prompt 逐字节不变 ⇒ 既有审计结论仍成立）。

## 10. 遗留清扫（AC-26，逐条清点）

**本 change 范围内的六类**（逐条**实扫**，不是口头声明）：

| 类别 | 结果 |
|---|---|
| TODO / FIXME / XXX / HACK | **0**（`grep` 扫本 change 触及的 `harness/criteria/**` + `harness/eval/{audit,criteria_hash,contract,projection,cases}.py` + 全部新增测试） |
| 注释掉的代码 | **0**（`git diff` 新增行里无 `# import/def/class/return/if/for/while` 形态） |
| 临时调试日志 | **0**（非 CLI 文件无 `print`；`cli.py` 的 `print` 是 CLI 输出本身） |
| 被 skip 的测试 | **0**（无 `unittest.skip` / `skipIf` / `skipUnless` / `pytest.mark.skip`） |
| 未替换的 mock | **0**；唯一 stub 是 ④a 的 `runner=stub` —— **设计如此**（$0 硬闸门的形态，docstring 写明证明边界） |
| 临时 fallback | **0**（`check_baseline` 的 fail-closed、`assert_no_unregistered_state` 的抛错都是**判据**，不是 fallback） |

**范围外（**已登记、本次不做**，交用户 / 下一 change）**：

1. **ADR-0008 的「本 ADR 新增义务的落地状态」行仍把 ⑥⑦⑧ 标为「仍未落地」** —— 本 change 实际已落地（⑥ 声明集必判 + 未声明流程工件有罪 + 窄守卫 / ⑦ 三子项归一 / ⑧ ④a）。**本次不做**：那是 ADR metadata 的**收口同步**（架构文档归 architect，且「规格 vs 实现」两档语气敏感）⇒ 交 architect 在收口时同步。
2. **known-gaps #22 的哈希方案（判据**实现**的哈希纳入回滚三元组）** ⇒ 独立另案。
3. **P1 触发的 `--base` 自算区间 + 触发清单增三项（④ `cases.py` / ⑤ 宿主写面清单 / ⑥ `criteria_hash.py`）** ⇒ 独立小 change（本 change 用现有 `--paths` 履行 P1）。
4. **CI 接 `harness/tests`** ⇒ 独立 change（含清 8 处硬编码 `/tmp/opencode` + `test_probe` 的 sudo skip 接决策 8 四元组）。
5. **收缩激活 + ④b 真跑** ⇒ 独立 change（须四条门槛全满足后另行决策；激活前**必须**先处理 R1（同名写入不可归因）与「宿主合法写面 vs 全工作区 `only_paths`」冲突 —— 见 known-gaps #21 ⑤）。
6. **`.rddf/state/**` 窄守卫清单的完备性** ⇒ 首次真跑暴露后**补清单**（精确相对路径；案例：`.rddf/state/builder/<change>.json`）⇒ 不得改判据绕过。
