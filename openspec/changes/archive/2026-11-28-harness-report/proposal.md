# harness-report
**优先级**: P1


## Why

ADR-0008 把双路径对照的**测量契约**定死了（两层分列、禁止合成单一分数、四类翻转数、对称剔除、分母分列、
`partial` 不产出 Δ、结论字段受限词表），但**报告还没有生成器** ⇒ 契约只是纸面。

**本段真正要交付的不是「报告能产出」，而是「不排名这件事可证」**（ADR-0008 决策 8 明文「用报告**模板结构断言**验收，
**不靠措辞 grep**」）。次要交付物是**第 6 段的输入契约**（trace / eval manifest / 臂索引 / 审计三率的组合形态声明）——
第 6 段（`harness-dual-path-run`）会照这份 schema 写 runner；schema 有漏，第 6 段就会先按错形状产出数据。

现状的三个具体缺口：

1. **契约无处落地**：ADR-0008 有 17 条报告类 Verification，**无一有实现**；
2. **「不排名」缺少结构性守卫**：必须有一个**闭集 schema**（每层恰好哪些 key）+ **固定章节模板**，
   否则「不排名」只能事后靠人读；
3. **命名冲突（实测）**：`harness/run.py` 已有 `render_report` 并产出 `runs/<ts>/report.md`（O 层指标报告）
   ⇒ 本段**不得**再叫 `report` / `report.md`，否则 README 与 CLI 各出现两套同名物。

**终态边界（写死）**：交付 **`dual-path-report` 生成器 + 输入 fixture schema**，用**合成 fixture** 驱动；
**不跑真模型、不实现 runner、不产出真实对照结论**（属第 6 段）。

## What Changes

**In Scope**:

- **命名（消除撞名）**：CLI 子命令 **`dual-path-report`**；产物 **`dual-path-report.json`** / **`dual-path-report.md`**。
  ⚠ 与 `harness/run.py` 的 `report`（O 层指标报告）是**两类不同的报告**，README 加一张对照表。
- **输入 fixture schema（数据驱动，不是「照输出形状写输入」）**：
  - schema 写成**纯数据常量**（`REQUIRED_KEYS` / `KEY_TYPES` / `ENUMS` / `EXACT_KEY_SETS` 的 dict），校验器是通用函数；
  - **先写 schema，再据 schema 手写 fixture**（防「fixture 与生成器同源”）；
  - fixture 落点 **`harness/tests/fixtures/dual-path-report/*.json`**（是**测试输入**，不是判据资产；
    ⚠ 放 `harness/criteria/**` 语义错 —— 那里是 case fixture）；
  - fixture 形态：`{run: {run_id, partial, arm_order, cost: {budget_usd, cost_usd_actual}},
    trials: [{task_id, arm, interrupted_by_path_switch, overlay_induced_failure,
    task_orchestration_intrinsic, intrinsic_reason, artifacts_domain: {include, exclude},
    task_layer: {oracle_passed, changed_files, sub_scores}, process_layer: {...}}],
    taskset: {}}\n  ⚠ **`delta_eligible` 不在 fixture 里** —— 由生成器从三个标记推导（声明式派生字段是刷分入口）；
  - **`arm_order` 是臂集合的唯一来源**，`trials[].arm ⊆ arm_order`，否则退出码 1；
  - **未知 key ⇒ 退出码 1**（schema 不静默忽略多余字段）。
- **报告结构（闭集 schema，JSON 是唯一真源）**：
  ```text
  {schema_version, generated_at, input_sha256,
   runs: [{run_id, partial, arm_order, fixture_sha256, task_count, cost: {budget_usd, cost_usd_actual}}],
   pairs: {main: {candidates, paired, excluded: {path_switch, intrinsic, overlay}, unpaired_missing_arm, unusable},
           w0:   {同上}},
   flip_counts: {main: {improved, regressed, same, rejected_same_score_different_behavior}, w0: {同上}},
   task_layer: {w1_vs_w2: {...}, w0_vs_w12: {...}, taskset_size, cases},
   process_layer: {host_enforced: {<arm>: ...}, prompt_driven: {<arm>: ...},
                   stage_artifacts: {<arm>: ...}, safety_invariants: {consistent, mismatches}},
   conclusions: [{id, kind: "delta"|"compliance"|"limitation", verdict: <enum>,
                  basis_refs: [<报告内 JSON pointer>], evidence: {task_ids: [], run_ids: []}}],
   limitations: {blindness, permission_deny, denominators, excluded_counts, partial_runs},
   pair_sources: {<task_id>: [<run_id>...]}}
  ```
  - **每层声明「恰好」的 key 集**（`EXACT_KEY_SETS`），出现未声明 key ⇒ 退出码 1；
  - **数值只允许出现在枚举过的聚合字段**（计数 / 比率 / 大小）⇒ 堵住「把分数藏进 `delta.value`」；
  - **`conclusions[].kind`** 让「Δ」可表达（否则「partial 不得产出 Δ」既不可违反也不可测）；
    `basis_refs` 是**指向报告内字段的 JSON pointer**（可解析校验）⇒ 堵住「用自由文本塞排名」；
  - **匿名臂名**：所有**臂位置字段**的取值 ∉ `{W0, W1, W2}`；默认无 `arm_map`；
    `--reveal` ⇒ **只新增** `arm_map: {arm_1: "W0", ...}` + `reveal: {revealed_by, revealed_at, reason}`，
    正文仍用 `arm_*`（两份报告可 diff；`arm_1..N` 的赋值 = `arm_order` 首次出现顺序）。
- **Markdown 渲染**：**固定章节模板**（常量元组）+ **golden 文件**（`harness/tests/fixtures/dual-path-report/template.golden.md`，手写、进 git）
  ⇒ 「无排序 / 总分章节」由 golden + 变异测试保证（**不是**断言「常量等于自己」）。
  ⚠ **md 是本段的交付物**：ADR-0008 :220 说的「报告**无排序 / 总分章节**」中的「章节」是 **md** 概念 ⇒
  「JSON 唯一真源、md 从它渲染」是**设计选择**（便于结构断言与可复算），**不是** ADR 的要求。
- **阈值写死**：`harness/eval/report.py` 定义 `OVERLAY_EXCLUDED_RATIO_MAX = <数值>`，docstring 注明
  「唯一真源 = ADR-0008 决策 4；本值是**实施层写死**」（先例：`harness/eval/audit.py` 的 `FREEZE_THRESHOLD`）；
  报告输出 `pairs.main.overlay_excluded_ratio_threshold` ⇒ 占比可复算、可审。
- **CLI 契约**（沿用 `cli.py` 的「判红 = 1 / 用法错 = 2」）：
  `dual-path-report --fixture <path>（可重复）--out <dir> [--reveal --revealed-by <name> --reason <text>] [--generated-at <iso>]`；
  `--reveal` 缺 `--revealed-by` ⇒ **退出码 2**。
- **文档同步**：`harness/README.md` 加「两类报告」对照表 + 资产清单条目；架构文档双路径段补「报告生成器已就绪（真跑待第 6 段）」。

**Out of Scope**:

- (no items specified)

## Capabilities

- MUST：报告 JSON 是**唯一真源**，每层 key 集**闭集**（未声明 key ⇒ 非零退出）；数值只出现在枚举过的聚合字段。
- MUST：`conclusions[].kind ∈ {delta, compliance, limitation}`，`kind=delta` 的证据 run 必须全部非 partial。
- MUST：配对分母**完整分类**（`candidates / paired / excluded{path_switch,intrinsic,overlay} / unpaired_missing_arm / unusable`）
- MUST：overlay 诱发失败**任一侧触发 ⇒ 双侧退出**；阈值**在本 change 写死**并进报告。
- MUST：输入 fixture **fail-closed**（缺 / 多 / 类型错都非零退出，不补默认值）。

## Impact

- MUST NOT：不跑真模型 · 不实现 runner · 不产出真实对照结论 · 不用措辞 grep 代替结构断言。

## Acceptance

- [ ] **生成器可跑**：`python3 -m harness.eval.cli dual-path-report --fixture <合法 fixture> --out <tmp>` ⇒ 退出码 0，
      产出 `dual-path-report.json` 与 `dual-path-report.md`。
- [ ] **fixture fail-closed（缺 / 多 / 类型错）**：删一个必填 key ⇒ 非零退出并**指名该 key**；
      加一个未声明 key ⇒ 非零退出；`"partial": "true"`（字符串）⇒ 非零退出（不得 `bool("false")==True`）。
- [ ] **闭集 schema**：`report.json` 每层（`runs[]` / `pairs.main` / `pairs.w0` / `flip_counts.*` / `task_layer` /
      `process_layer` / `conclusions[]` / `limitations`）的 key 集**恰好等于** `EXACT_KEY_SETS` 里声明的集合。
- [ ] **无总分 / 排名字段（附加断言，非保证）**：递归扫描所有层级 key，**精确匹配**（大小写不敏感）
      `{score, total, total_score, rank, ranking, leaderboard, overall}` 均不出现。⚠ 本条**降级为附加断言** ——
      真正的保证是上一条的闭集 schema（黑名单既会因 `same-score-different-behavior` / `sub_scores` 自伤，也会漏 `delta.value`）。
- [ ] **md 章节 = golden（三重独立守卫）**：① 渲染出的 `##` 序列 == 手写 golden；② 模板常量元组 == golden；
      ③ **变异测试**：把模板注入一个「总分」章节的副本 ⇒ 测试 ① **必红**（证明断言有约束力，不是自证循环）。
- [ ] **两层分列**：`report.json` 有 `task_layer` 与 `process_layer` 两个顶层对象；闭集 schema 已保证两层字段固定；
      另加单测：同一 fixture 下，顶层**数值字段集合**不因 `process_layer` 内容变化而变（无跨层派生数值）。
- [ ] **`conclusions[].kind`**：取值 ∈ `{delta, compliance, limitation}`；`kind=delta` 的条目其 `evidence.run_ids`
      **全部**是非 partial run（构造「partial run 作证据的 delta 结论」⇒ 退出码 1，可被违反、可被测试）。
- [ ] **正控：合法非 partial fixture ⇒ 至少一条 `kind=delta`**（防「永远不产 Δ」把上一条守卫空满足）。
- [ ] **`verdict` enum**：每个 `conclusions[].verdict` ∈ `{归属声明修订, 判据修订, 列入观察, 无结论}`（非法值 ⇒ 校验失败）。
- [ ] **`basis_refs` 可解析**：每个 JSON pointer 必须解析到报告内已存在的字段（构造悬空 pointer ⇒ 退出码 1）。
- [ ] **四类翻转数（无重复计数）**：`flip_counts.main` == `{improved, regressed, same, rejected_same_score_different_behavior}`
      **四类**；「同分但行为不同」**就是**被拒收的那批（只出现一次，不参与 Δ）⇒ 等式
      `improved + regressed + same + rejected == pairs.main.paired` 成立（手算 fixture 核对）。
- [ ] **配对分母完整分类 + 两条可对账等式**：`pairs.main` 含 `candidates / paired / excluded{path_switch, intrinsic, overlay} /
      unpaired_missing_arm / unusable`；等式 ① `paired + Σexcluded + unpaired_missing_arm == candidates`；
      ② `taskset_size == candidates`（一般式，不只 3×3）。
- [ ] **`excluded_by_path_switch` 有构造样例**：`interrupted_by_path_switch=true` 的 trial ⇒ `excluded.path_switch` +1，
      且该 task **不进** `paired`。
- [ ] **overlay 对称剔除（任一侧触发）**：`overlay_induced_failure` 出现在 **W1 或 W2 任一侧** ⇒ **该 task 的两臂同时**
      退出主比较（`paired` 减 2、`excluded.overlay` +1）；`overlay_excluded_ratio == excluded.overlay / candidates`
      （**分母是 candidates，不是 paired**，写死）。
- [ ] **阈值两点边界**：`ratio` **恰等于** `OVERLAY_EXCLUDED_RATIO_MAX` ⇒ `unusable` 为 false；**略大于** ⇒ `unusable` 为 true；
      报告输出 `overlay_excluded_ratio_threshold`。
- [ ] **partial ⇒ 无 Δ（per-task）**：证据**只来自 partial run** 的 task ⇒ 该 task 不产生 `kind=delta` 结论；
      报告 `limitations.partial_runs` 列出该 run_id。
- [ ] **补配**：两个 fixture（一个 partial、一个补完）⇒ 按 `task_id` 补配；`pair_sources[<task_id>]` 列出**两个** run_id；
      `(task_id, arm)` 在两 run 中**结果相同** ⇒ 保留一条 + provenance；**结果不同** ⇒ 退出码 1。
- [ ] **`taskset_size` / `cases` 分离（一般式）**：`cases == len(trials)`；`taskset_size == len(distinct task_id)`
      —— 用「2 任务 × 3 臂 = 6 次」的 fixture 验证（不只 3×3）。
- [ ] **W0 单独成表**：`task_layer.w0_vs_w12` 与 `task_layer.w1_vs_w2` 两个独立结构；构造 W0 有数据的 fixture ⇒
      W0 结果**只**出现在 `w0_vs_w12`，不进 `w1_vs_w2`。
- [ ] **intrinsic 剔除**：`task_orchestration_intrinsic=true` 的 task ⇒ 其 W0 结果不进 W1/W2 相对比较、`excluded.intrinsic` +1；
      **`intrinsic_reason` 为空 ⇒ 退出码 1**；`limitations.denominators` 非空且含「剔除 intrinsic ⇒ 编排增量被低估（保守方向）」。
- [ ] **同分但行为不同：比较域 + 两条对照**：每个 task 有 `artifacts_domain: {include, exclude}`，路径**归一化**
      （去 `./`、尾 `/`、统一分隔符）后比较；① 域内 `changed_files` 不同 **或** `sub_scores`（排序后）不同 ⇒
      该 task 计入 `rejected_same_score_different_behavior` 且不进 Δ；② **仅**域外差异（`.rddf/state/**`、`openspec/changes/**`）
      ⇒ **不得**拒收（正控 —— 这条最容易被实现成「任何差异都拒收」）。
- [ ] **`process_layer` 四组字段齐备**：`host_enforced` / `prompt_driven` / `stage_artifacts` / `safety_invariants`；
      W0 的 `prompt_driven` 与 `stage_artifacts` == `"不适用"`；`safety_invariants.consistent == false` ⇒ 退出码 1。
- [ ] **匿名臂名（位置 + 值）**：所有臂位置字段（`trials[].arm` 的输出侧、`process_layer.*.<arm>` 的 key、
      `flip_counts` / `pairs` 的臂标签）取值 ∉ `{W0, W1, W2}`；默认产物**无** `arm_map`、**无** `reveal`；
      `--reveal --revealed-by x --reason y` ⇒ 新增 `arm_map` + `reveal`，且**正文仍用 `arm_*`**（与默认产物 body 相同、可 diff）。
- [ ] **`--reveal` 契约**：缺 `--revealed-by` ⇒ 退出码 **2**（用法错）；`reveal` 含 `{revealed_by, revealed_at, reason}`。
- [ ] **`limitations` 两项必填声明**：`blindness`（非空，声明「臂不可完全盲化：skill 列表可反推」）；
      `permission_deny`（非空，声明「权限拒绝事件进 trace、污染工具错误协变量」—— ADR-0008 :194）。
- [ ] **空 / 零 trial ⇒ 退出码 1**（不得产出「全部通过」的空报告）；`overlay_excluded_ratio` 的 `0/0` ⇒ fail-closed。
- [ ] **可复算**：`--generated-at` 可注入（golden 比对前 normalize）；`runs[].fixture_sha256` 与顶层 `input_sha256`
      存在且可复算（改 fixture 一个字节 ⇒ 哈希变）。
- [ ] **成本字段有一致性消费者**：`partial: true` 的 run ⇒ `cost_usd_actual >= budget_usd`，否则退出码 1
      （防「`partial` 标了但预算没触顶」的伪造；⚠ 若不给这条一致性校验，`cost` 就是无消费者的死字段）。
- [ ] **不跑真模型**：`harness/tests/test_no_model_calls.py` 全绿（AST 守卫；生成器只读 fixture）。
- [ ] 本 change 不引入新依赖（纯 stdlib）；`~/.config/opencode` 与 `~/.agents/skills/rdd-workflow/` 的 `git status`
      **以 change 起点快照为基线、diff 为空**。

