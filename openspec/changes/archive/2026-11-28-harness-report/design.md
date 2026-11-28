# Design: harness-report

> 配套 `proposal.md`（30 条验收标准）与 `.rddf/plans/harness-report.md`（11 个 Task）。
> 本文件只记**技术决策与取舍**；ADR 决策正文不改（ADR-0008 已把测量契约定死，本 change 只实现它）。

## 1. 交付物的重心

**主交付物是「不排名可证」，不是「报告能产出」。** ADR-0008 决策 8 明文「用报告**模板结构断言**验收，
**不靠措辞 grep**」⇒ 必须有一个**闭集 schema** + **固定章节模板**；否则「不排名」只能事后靠人读。

`dual-path-report.md` 仍是交付物（ADR :220 的「章节」是 md 概念），但 **JSON 是唯一真源、md 从它渲染**
—— 这是**设计选择**（便于结构断言与可复算），不是 ADR 要求。

## 2. 三个关键取舍

| 决策 | 选中 | 被否方案与理由 |
|---|---|---|
| **「无总分/排名」怎么守** | **闭集 schema**：每层恰好哪些 key + 未知 key ⇒ 退出码 1 + 数值只允许在枚举过的聚合字段 | **key 黑名单**（原草稿）：两种模式都失效 —— 子串匹配会被 `same-score-different-behavior`（ADR 字面）与 `sub_scores` **自己判违规**；精确匹配又**漏掉** `delta.value`。⇒ 黑名单降级为**附加断言**并在 AC 里明写「它不是保证」 |
| **「无排序章节」怎么守** | **golden 文件 + 三重守卫**：① md 的 `##` 序列 == 手写 golden ② 模板常量 == golden ③ **变异注入含「总分」章节 ⇒ 测试必红** | 只断言「md 章节 == 模板常量」是**自证循环**（改常量，测试照样过）⇒ 必须有**独立**参照物（golden）+ 变异证明约束力 |
| **`partial` 不得产出 Δ 怎么测** | `conclusions[].kind ∈ {delta, compliance, limitation}` + `kind=delta` 的 `evidence.run_ids` **全部非 partial** + **正控**（合法 fixture ⇒ 至少一条 delta） | 只写「partial ⇒ conclusions 里无 Δ」：**Δ 在词表里不存在** ⇒ 既不可违反也不可测；且「所有 verdict 为无结论/列入观察」会被**空 conclusions** 恒真满足 |

## 3. schema 是数据（防「fixture 与生成器同源」）

- schema 写成**纯数据常量**（`FIXTURE_EXACT_KEYS` / `REPORT_EXACT_KEYS` / `VERDICTS` / `CONCLUSION_KINDS` / `ARMS`）；
- **先写 schema，再据它手写 fixture**（Task 1 → Task 2 的强制顺序）；
- 补「删一个必填 key ⇒ 非零退出并**指名该 key**」的变异测试 —— 这是防同源的唯一有效办法。

## 4. 派生规则（唯一实现，`build_pairs`）

| 规则 | 判定 | 注意 |
|---|---|---|
| `excluded.path_switch` | 该 task **任一** trial `interrupted_by_path_switch` ⇒ 退出配对 | — |
| `excluded.intrinsic` | 该 task `task_orchestration_intrinsic` ⇒ 不进 W1/W2 相对比较 | ⚠ 只在 `w0_vs_w12` 单独成表 |
| `excluded.overlay` | 该 task **任一臂**出现 `overlay_induced_failure` ⇒ **两臂同时**退出 | ⚠ 单边剔除会抬高 W1 失败率（ADR :107 明文禁止） |
| `unpaired_missing_arm` | 该 task 的臂集合 ⊊ `arm_order` | ADR :121：W0 只跑预声明子集 ⇒ 必然有 |
| `unusable` | `overlay_excluded_ratio = excluded.overlay / **candidates** >= OVERLAY_EXCLUDED_RATIO_MAX` | ⚠ 分母是 **candidates** 不是 paired（否则占比可被 `paired` 缩小而虚高） |

**两条等式**（都必须有 AC）：
`paired + excluded.path_switch + excluded.intrinsic + excluded.overlay + unpaired_missing_arm == candidates`；
`taskset_size == candidates`、`cases == len(trials)`。

## 5. 四类翻转（修重复计数）

`flip_counts = {improved, regressed, same, rejected_same_score_different_behavior}` —— **四类**。
「同分但行为不同」**就是**被拒收的那批（ADR :108-109）⇒ 只出现一次、不参与 Δ。

**比较域**：`artifacts_domain: {include, exclude}`（**由 fixture 声明** —— 现有 case JSON 只有 `contract`，
ADR-0006 §4.1 的 `artifacts` 清单还没落地 ⇒ 不能声称「从 case 读」）+ 路径**归一化**（去 `./`、尾 `/`、`\\` → `/`）
+ `sub_scores` 按 `sorted(items)` 比较（键序无关）。

**两条对照**：① 域内 `changed_files` 不同或 `sub_scores` 不同 ⇒ 拒收；② **仅**域外差异（`.rddf/state/**`、
`openspec/changes/**`）⇒ **不得**拒收（正控 —— 最容易被实现成「任何差异都拒收」）。

## 6. 阈值写死（ADR 说「由实施层写死」，本 change 就是那个实施层）

`OVERLAY_EXCLUDED_RATIO_MAX = 0.20`，写在 `harness/eval/report.py`（docstring 指 ADR-0008 决策 4，
先例：`harness/eval/audit.py` 的 `FREEZE_THRESHOLD`）；报告输出 `overlay_excluded_ratio_threshold`
⇒ 占比可复算、可审。AC 给**两点边界**（恰等 ⇒ `unusable`；略大 ⇒ `unusable`）。

## 7. 匿名化

- **判据是「位置 + 值」**：所有臂**位置字段**（`trials[].arm` 的输出侧、`process_layer.*.<arm>` 的 key、
  `pairs`/`flip_counts` 的臂标签）取值 ∉ `{W0, W1, W2}` —— 而**不是**「全文不含 `W0` 字面」
  （后者会被 `task_id` 里的 `W0` 误伤）。
- 默认产物**无** `arm_map`、**无** `reveal`；`--reveal` **只新增**这两项（正文仍 `arm_*`）⇒ 两份报告可 diff。
- `arm_1..arm_N` 的赋值 = `arm_order` 的**首次出现顺序**（确定性）。
- `--reveal` 缺 `--revealed-by` ⇒ 退出码 **2**（用法错，沿用 `cli.py:10` 的 1/2 约定）。

## 8. 可复算

`runs[].fixture_sha256`（每个 fixture）+ 顶层 `input_sha256`（各 fixture 拼接哈希）+ `--generated-at` 可注入
（golden 比对前 normalize）。仿 ADR :79 的 `arms_index_sha256` 思路 —— 「唯一真源」必须可回溯到输入。

## 9. 显式不做

- **不实现 runner、不跑真模型、不产真实对照结论**（第 6 段）。
- **不读 `harness/criteria/cases/*.json` 的 `artifacts`**（该清单尚未落地）。
- **不把 fixture 放 `harness/criteria/**`**（那是 case fixture 的语义位；`criteria_hash` 非递归 glob 今天不误伤，
  但语义错）⇒ 放 `harness/tests/fixtures/dual-path-report/`。
