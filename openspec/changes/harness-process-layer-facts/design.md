# design.md — harness-process-layer-facts

> 本文件由**执行该 change 的 agent** 撰写（rdd-builder P1 不生成 `design.md`）。
> 详细口径见 `.rddf/improvements/harness-process-layer-facts.md`；本文件只放**不重复**的部分：
> 改动面、取值词表与聚合规则、两条偏离、判据侧记账。

## 1. 目标

流程层三类子项在真跑里**全是常量**（`host_enforced = "pass"`、`prompt_driven`/`stage_artifacts` = `"未覆盖"`）⇒ 报告在流程层**没有任何事实**。本 change 让其中两类变成**可追溯到工作区事实**的判定。

⚠ **诚实边界**：**prompt 驱动类**拿到事实（`cap-002` 是唯一适用的真实 case）；**阶段工件类**的判定逻辑已实现但**现有三个 case 全不适用该类** ⇒ 真跑取值恒「不适用」⇒ **B2 的对冲只填了一半**（known-gaps 第 21 条）。

## 2. 取值词表与聚合规则

| 值 | 何时产生 |
|---|---|
| `pass` | 适用 + 有产出 + 产出合规 |
| `不达标` | 适用 + 有产出 + 产出**不合规**（标记不齐 / 工件被 commit） |
| `不适用` | **仅**「声明 false」或 W0 |
| `缺产出` | 适用 + **没有产出** |

⚠ **「不适用」只由「声明 false」或 W0 产生** —— 「声明 true 但无产出」⇒ `缺产出`（否则用占位符替换占位符、把失败信号吞掉）。

**聚合（按臂）**：优先级 `不达标 > 缺产出 > pass > 不适用`；空集 ⇒ `unknown`（**不是**「不适用」）。`host_enforced` **保持严格**（同臂跨 task 或跨臂不一致 ⇒ 抛 `ReportError`）。

⚠ **为什么必须聚合**：流程层取值随 case 声明分派 ⇒ 同臂跨 task 不同是**正常**的；原来的唯一性断言会抛 `process_layer.prompt_driven 在臂 W1 内不一致: ['pass', '不适用']` ⇒ **同臂跑 ≥2 个 task 时报告产不出来**（阶段 B 一开必炸）。

## 3. 改动面

| 文件 | 改动 |
|---|---|
| `harness/eval/projection.py` | `WorkspaceFacts` + `collect_facts()`（一次采集，git 失败 ⇒ `git_failed`）+ `judge_process_layer()`（**纯函数**，契约驱动）+ `matches_process_artifact()` + `assert_layers_consistent()`（AC-18）+ `to_fixture_trial` 的两项改**必填**（原默认 `"pass"` = 假绿）+ `_parse_porcelain` 提取（与 oracle 侧 `core.quotePath=false` 对齐） |
| `harness/eval/report.py` | `PROCESS_VERDICTS` 闭集 + 取值校验 + `per_arm(strict=)` 聚合 + `render_markdown` 补两行 + `limitations.process_layer_violations` |
| `harness/eval/cases.py` | `process_layer` 进必填清单 + 结构校验（恰两键、值为 bool） |
| `harness/eval/criteria_hash.py` | `TASKSET_KEYS` 加 `process_layer` ⇒ `taskset_version` 变 ⇒ **基线走人审更新路径** |
| `harness/eval/dual_path_run.py` | 接线：采集事实 → 判定 → 传入（不再传 `NOT_MEASURED`） |
| `harness/criteria/cases/cap-00{1,2,3}.json` | 各加 `process_layer` 声明（cap-002 = `prompt_driven: true`） |
| `harness/criteria/baseline.json` | **人审更新**（`taskset_version` 变 ⇒ stale ⇒ 强制重验） |

## 4. 两条偏离（待 architect 追认）

1. **偏离**：`per_arm` 的「同臂跨 task 取值必须唯一 ⇒ 抛错」被放弃（仅对 `prompt_driven` / `stage_artifacts`；`host_enforced` 严格性**保留**）—— 代价是失去一道**数据质量**检查（对这两项它本就误报，因其取值随任务分派）。
2. **口径澄清（非偏离）**：`safety_invariants` 的「不一致 ⇒ 判红」在 ADR 原文说的是**子项取值不一致**，而 `report.py` 抛错是**输入 fail-closed** 哲学 ⇒ 本 change **不改**，待 architect 追认。

## 5. 判据侧记账

- `process_layer` **进** `TASKSET_KEYS` ⇒ 变更**会**让 `taskset_version` 变 ⇒ baseline **stale** ⇒ **人审更新**（`test_repo_baseline_matches_current_fingerprints` 强制重验）⇒ **不用「哈希没变」把人审闸门洗掉**。
- 变红重跑：8 条 mutation，`red_match_rate = 1.0` ⇒ 判据的 `oracle` 块未变 ⇒ 红集不变。
- **审计口径**：`process_layer` 声明**不进** ADR-0003 决策 3 的判据审计记录 —— 它**不是**任务判据（不是 oracle checks），是流程层适用性声明；且已被 `taskset_version` 覆盖 ⇒ 变更可追溯且会触发基线 stale。

## 6. 关联

- 立项：`.rddf/improvements/harness-process-layer-facts.md`（22 条 AC · metis 1 轮，逐条处置见其「metis 结论」段）
- 计划：`.rddf/plans/harness-process-layer-facts.md`（TDD 5 步，7 个 Task）
- 缺口台账：`docs/known-gaps-and-ownership.md` 第 **21**（阶段工件类无适用 case ⇒ B2 对冲只填一半）、第 **22**（判据元数据的哈希盲区）
- 架构：`docs/architecture/dual-path-model.md` §3.2（流程层表格补「真跑形态」一栏）· `docs/architecture/agent-harness-and-rsi.md` §5.5
- ADR：ADR-0008 决策 3（流程层三类）· ADR-0003 决策 3（准入八条）
- 前序：`.rddf/reviews/harness-measurement-validity-oracle.md`（B2/B3 的 oracle REJECT 记录 —— 本 change 是它 **P3** 的落地）
