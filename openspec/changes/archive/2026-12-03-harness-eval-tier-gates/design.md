# design — harness-eval-tier-gates（change A：分层门禁接线）

规范依据：`ADR-0003` 决策 1/3/6（分层 + 空选集语义 + held-out）、`ADR-0004` 表头「分期」行（P2 第二条件可判形态）、`ADR-0005` §4（夜间的仓内可证形态 ①②③）、`ADR-0008` 决策 4（P1 触发清单，本 change **零触碰**）、`ADR-0001` 决策 2（状态根顶层目录**穷举**，新增目录须改该决策）。

## 总览（交付物 × 落点）

| 交付物 | 落点（全部非 P1 触发路径） | 对应 AC |
|---|---|---|
| tier 门禁模块 | `harness/eval/tier_gate.py`（新） | 双向集合相等 / 防退化 / 空转判红 |
| 夜间唯一入口 | `scripts/nightly.sh`（新，ADR-0005 §4 ① 钉死的**仓内路径**） | 夜间入口行为判据 / 空选集语义 |
| 夜间主体 | `harness/nightly.py`（新）：metrics 段复用 `harness/run.py` 的 determinism 机制 | 同上 |
| 窗口状态文件 | 产物 `<state_root>/runs/window-state.json`；schema 仓内 `harness/eval/window_state.py` | 窗口复算 |
| P2 引用 checker | `harness/eval/p2_refs.py`（新，纯函数 + CLI） | 五样例 / 日期源分叉 |
| 扩量门（冻结消费者） | `harness/eval/expansion_gate.py`（新）+ `cli.py` 子命令挂载 | 冻结消费者真起作用 |
| held-out 结构与写者守卫 | 根 = `<state_root>/datasets/held-out/`；守卫测试 `harness/tests/test_heldout_write_targets.py` | held-out 按写目标可证 |
| 既有断言改形态 | `harness/tests/test_cases.py`（`:39`、`:110-112` 及全集遍历的 tier 显式化） | 防退化 |
| crontab 演练 | 装机行**已在** `docs/architecture/agent-harness-and-rsi.md` §5.1（`71cc4ad`）⇒ A 只做**逐字演练 + 回归保护断言**，不新建文档行 | crontab 照抄可跑 |
| known-gaps 登记 | `docs/known-gaps-and-ownership.md` 新增 2 条（见 D-8） | AC「A 不触碰 P1 前缀」 |

## D-1 held-out 放置（必决项 2，本设计落锤）

**决定**：held-out 根 = `<state_root>/datasets/held-out/`（运行数据区 `datasets/` 子目录，**不入 git**）。审计记录对 held-out 的引用走**内容键补集守卫**（见下第 4 点；原「字段白名单」措辞已按实现收敛）。

**理由（逐条带据）**：
1. **git 内放置与提案回路正面冲突**：ADR-0004 决策 2 的 RSI 提案生成器以**仓内上下文**为输入（提案落 `proposals/` 后落地即读仓），held-out 若在 git ⇒ 提案回路可读其内容 = 违背 ADR-0003 决策 5/6「冻结集不回灌候选池」的信息边界初衷。仓内既有的同族判定：`cases.assert_unreachable:367` 要求 case 定义对 solver 工作区不可达 —— 提案回路按同一逻辑对待。
2. **不新增第八个顶层目录**：`ADR-0001` 决策 2 明文「本列表**穷举**状态根的顶层目录——新增目录须改本决策」。`datasets/` 已在清单（2026-11-28 修订增补，且其定性 = 判据输入缓存、对 solver 不可读），held-out 是其语义子集 ⇒ 用子目录**不动 ADR**。
3. **P1 前缀硬约束**（improvement 必决项 2 的 2026-12-03 补充）：不得落 `harness/criteria/**`。
4. **泄露问题（原「vs datasets/」的反项）就地解决**：git 内会留下 held-out 痕迹的载体只有**审计记录**（`harness/eval/audits/pilot-*.json` 入 git，实存 8 帧）。守卫形态（`heldout.audit_record_violations`，critic SF-4 后与实现一致）：**内容键补集**（`task_statement`/`oracle`/`fixture`/`prompt`/`mutations`/`reference_solution`/`alternative_solution` 在任何层级出现即违规）+ **根路径文本**（绝对与相对 `datasets/held-out` 形态、键与值都扫）+ 任何 `held_out: true`（含嵌套）须以 `case_ref="sha256:<hex>"` 引用。之所以用补集而非逐字段白名单：白名单会拦 B 期合法新增元数据；补集只钉「内容性」这一族泄露面。该守卫是**可执行**的（阳/阴对照测试），不是文档措辞。

## D-2 门禁模块与「双向集合相等」

`harness/eval/tier_gate.py`：

- `selected_cases(cases_dir, tier) -> list[str]`：**直接转发** `cases.select_by_tier`（import 调用；**不修改** `harness/eval/cases.py` —— 它 = P1 前缀④，改动即违反「A 零 P1」）。
- `run_pr_gate(cases_dir, *, runner=None) -> dict`：对 `selected_cases(dir,"contract")` 逐条执行**静态准入**（reference / alt / mutation / no-op / unreachable 五项，复用 `cases.evaluate` 与 fixture 重放，无模型无网络），返回四元组 `{executed, pass, fail, skip}`；**`executed == 0` ⇒ `ok=False`（判红）** —— 复用 `run_unit_tests.py` 的四元组纪律（import 该模块的比较函数或同构实现，不新造口径）。
- 判别力（防「调了一次什么都没变」）：测试用 **fixture cases_dir**（`tempfile` 内构造 contract+capability 各一条，合法最小 case JSON）**双向集合相等**断言：`set(run_pr_gate(dir)["executed_ids"]) == set(select_by_tier(dir,"contract"))` ∧ capability 那条**不在** executed_ids；夜间门同构（选集 == capability）。fixture 不入 `harness/criteria/cases/` ⇒ 零 P1。
- ⚠ **与 ADR-0003「静态准入留 PR 对全集」的关系**：PR 门（tier 选择子）与既有 `test_cases.py` 的**全集静态遍历**并存，不互相替代 —— tier 选择子约束的是「真跑采样与趋势报告」的时机；**真实集**的静态检查仍全量在 PR（现有测试保持遍历 `case_ids()`，见 D-6）。

## D-3 夜间入口（ADR-0005 §4 ①）

`scripts/nightly.sh`（`set -euo pipefail`，转调 `python3 -m harness.nightly`）：

- **步骤 1（metrics 段）**：定位 `opencode.db`（默认宿主路径，`OPENCODE_DB` 可覆盖）；**不存在 ⇒ 写 `<state_root>/nightly-nodata.json`（含 UTC 时间戳与判定原因）+ 非零退出（rc=2）**，不产出任何 run 目录（空报告冒充绿 = 违 §5 假绿监控）。存在 ⇒ 走 `harness/run.py` 既有管线：快照 + 双算 `determinism.json`；`HARNESS_NIGHTLY_SNAPSHOT=<快照路径>` 时**跳过重采、复用固定快照**（供行为判据演练，AC 见下）。
- **步骤 2（capability 静态趋势段）**：`run_nightly_gate(selected_cases(dir,"capability"))`；选集为空 ⇒ 产物含 **`capability_set_size: 0` + `armed: false`**（ADR-0003 空选集语义：**不判红亦不得判绿** —— 空 ⇒ exit 0 但 armed=false，下游不得读作绿）；非空 ⇒ 执行静态准入套件，产出四元组与 `judge_defect_rate` 分母（真模型多次采样 **blocked**，产物中 `real_sampling: "blocked: 依赖容器档"`）。
- **步骤 3（窗口状态）**：更新 `runs/window-state.json`（D-4）。
- **行为判据（AC 的形态）**：同一固定快照连跑两次 ⇒ 两次 `metrics.json` **字节一致**（`cmp`），即「夜间门可证形态」的第一锚。⚠ 两次运行的 `generated_at`/run 目录名**必然不同** ⇒ 字节判据只钉在 `metrics.json` 内容上（与 `determinism.json` 机制同对象）；该限定写进测试名与验收报告，不含糊。
- **退出码契约（必决项 1 遗留的实现细节）**：`0` = 正常（含 armed=false）；`1` = 套件失败/不可复算；`2` = 无数据（已写 nodata 标记）；`3` = 环境/参数错误。crontab 行 `>> ~/.local/share/rddf-harness/nightly.log 2>&1` 的目录 = state_root。⚠ **修正（critic NIT）**：重定向的目录展开发生在**入口执行之前**（shell 层）⇒ 「缺目录时入口自建再重定向」不成立——**装机前置 = 目录必须已存在**（本仓首次 `harness.run all` / nightly 正常路径都会 `mkdir -p` 状态根，装机前先跑一次入口或手工 `mkdir -p`）；`nightly.py` 内的 `state.mkdir` 只保自身产物，救不了先行的重定向。该前置写入装机验收清单。⚠ `nightly-nodata.json` 落状态根顶层（非七目录内文件；穷举条款只管目录）——文件形态是否收纳进某目录，并入 #26 一并待 architect 裁。

## D-4 窗口状态文件（ADR-0005 §4 ②）

- 产物：`<state_root>/runs/window-state.json`（**不新增顶层目录**，理由=D-1 第 2 条；`runs/` 写者 = harness 进程，single writer 兼容）。
- 仓内 schema + 纯函数：`harness/eval/window_state.py`（`SCHEMA_VERSION=1`；持久形态 = `{"schema_version", "windows": {<window_id>: {window_id, run_dir, metrics_sha, at, failure_counts(全量 key→count，源自 metrics 的 failure_modes top-N 列表)}}}`，滚动上限 8 窗；**退化结论不落盘**——`recompute(path)` 为纯投影，按窗口序取前窗比较 Top 3。此前设计草稿的 `prev`/`degraded_vs_prev_top3` 落盘字段已按实现收敛（critic SF-3）：派生值不入库，杜绝“存量字段与重算结果漂移”的第二真源）。
- **退化规则（写死，可复算）**：对当前窗口 Top 3 的每个 key，`count > prev.failure_modes_top.get(key, 0)` ⇒ 该 key 退化；`degraded = any(...)`。prev 窗口**无数据** ⇒ `degraded = None`（不可判 ≠ 无退化）。
- 复算 AC：喂两个 fixture 窗口（构造两份 metrics.json dict）⇒ `compare_windows()` 输出确定结果（测试钉 4 象限：增/平/减/缺 prev）。
- ⚠ **登记项**：ADR-0005 §4 ② 只说「落运行数据区」，与 ADR-0001 穷举列表的读法歧义（是否允许第八目录 `windows/`）本设计**不解决、只登记**入 known-gaps（D-8 ②）——A 选既有目录合规落点，architect 若要专设目录走 ADR-0001 修订。

## D-5 P2 引用 checker（ADR-0004「分期」行）

`harness/eval/p2_refs.py`（纯函数 + `python3 -m harness.eval.p2_refs` CLI，**本机执行**，不进 Actions）：

- 引用行格式钉死：`夜间引用: runs/<UTC-stamp> metrics_sha=<hex>`（正则全匹配，多余前缀/后缀即无效行）。
- `check_nightly_references(*, refs_with_weeks, reports_root, now) -> P2Decision`：
  - **(a) 锚可解析**：`reports_root/runs/<stamp>/run-manifest.json` 存在 ∧ `manifest["metrics_sha"] == <hex>`（字段实测存在于 `kind=metrics` manifest，`harness/manifest.py:36`）；
  - **(b) 周判定**：引用进入 git 的 ISO 周（UTC）——`collect_weeks(repo)` 用 `git log -S <行文本> --format=%cw`（**committer date 周**，显式 `%cw` 避免 author date 分叉）；引用周 **早于** 被引报告生成周 ⇒ 无效；
  - **满足** = 申请时点前 4 个 ISO 周中 **≥3 个不同活动周**各有 ≥1 条有效引用，**且**被引报告覆盖 **≥3 个不同报告周**（同一报告引三周 ⇒ 报告周数 = 1 ⇒ 判不满足）；
  - 诚实限定写入 docstring 与 CLI 输出：机判挡声明式自证，不挡 `GIT_COMMITTER_DATE` 蓄意伪造（后者由人审/reflog 交叉承担）。
- 五样例 + 日期源分叉全部为**单测**：①-⑤ 用 fixture `reports_root`（tmp 目录造 manifest）+ 预置 refs_with_weeks；日期源分叉用真实 git fixture（`cases.scratch_workspace` 同族手法，`GIT_COMMITTER_DATE` 造 author/committer 跨周提交，两个方向各断言一次）。
- **计时起点**：`nightly_entry_exists()`（`scripts/nightly.sh` 存在）∧ 首个报告目录存在 ⇒ 否则 checker 输出「按『本 ADR 决定保持冻结』读」——**不是满足，也不是不满足**，是冻结态显式输出。

## D-6 既有断言改形态（`harness/tests/test_cases.py`）

- `:39`（每条真实 case `tier == "contract"`）⇒ 改为「真实集 **显式 id 清单** == {cap-001..004} ∧ 按 tier 分列 == {contract: [4 ids], capability: [], adversarial: []}`（B 新增 case 时必须**显式改清单** = 评审可见的变更点，而不是隐式红）。
- `:110-112`（`select_by_tier(contract) == case_ids()` ∧ `adversarial == []`）⇒ 选择子判别迁到 **fixture 双向集合相等**（D-2），真实集上保留「adversarial 选集为空 = ADR-0003:30 不拆层的**显式断言**」。
- 其余遍历 `case_ids()` 的静态准入测试**保持全集遍历不动**（ADR-0003「静态准入留 PR 对已入库全集」）。

## D-7 扩量门（冻结消费者）

`harness/eval/expansion_gate.py`：

- `latest_audit_frame(audits_dir)`：取编号最大的 `pilot-*.json`（现状实存 pilot-001..008，键 `freeze_expansion` 实读存在）。
- `expansion_allowed(new_case_paths, audits_dir) -> Decision`：帧 `freeze_expansion == true` ⇒ 拒绝（rc≠0，输出帧号 + `judge_defect_rate` + 阈值来源指针 ADR-0005 §4/**audit.py:20**，不复抄数字）；无帧文件 ⇒ **fail-closed 拒绝**（有扩量动作却无审计帧 = 未审先扩）。
- 挂载：`harness/eval/cli.py` 新子命令 `expand-gate`（cli.py **不在**触发清单；`cases.py` 在 ⇒ 不碰）。边界算术测试：构造 `judge_defect_rate = 1/10`（=阈值 ⇒ 不越）与 `2/10`（> ⇒ 冻结）两帧 fixture，断言 allow/deny。
- CI 接线（`.github/workflows/test.yml`，非触发路径）：单测步骤后加「扩量门」步骤，**仅当** diff 含 `harness/criteria/cases/*.json` 新增文件时运行（PR/push 场景下 base 用 `github.event.before`，取不到 ⇒ 跑 `HEAD~1` 或恒通过——取不到 ⇒ 步骤打印「基线不可得，门跳过，依赖本地纪律」而非误红；该限定如实写进步骤注释）。⚠ **critic BLOCKER 修复（2026-12-03）**：主 checkout 必须 `fetch-depth: 0`——默认 depth=1 浅克隆下两个 base 候选**恒不可解析**，门会退化为「恒跳过」=「门存在但不产生机械行为」（与 select_by_tier 无消费者同构）；已加结构断言 `test_main_checkout_is_full_history` 作回归保护。修复后「基线不可得」回退语义只保留给首提交仓库这一真实边缘情形。
- ⚠ **不实现「case 落盘钩子」**：git 无可靠 pre-receive 且本仓无服务端；消费者 = CLI 门 + CI 步骤 + B 流程指令（improvement 的「挂到扩量动作」= 这三处，验收报告如实注明机制类型）。

## D-8 known-gaps 登记（A 的两条尾巴显式化）

1. **#25 过期自述**：`harness/eval/cases.py:379` docstring「本期不进任何 gate（无消费者）」在 A 交付后为**假**（消费者 = `tier_gate.py`）；修正批次 = change B 的 P1 同批（`select_by_tier` 所在文件属前缀④，连注释改动也触发）。复现命令：`grep -n "不进任何 gate" harness/eval/cases.py` ∧ `python3 -m harness.eval.cli p1-trigger`。
2. **#26 窗口落点歧义**：ADR-0005 §4 ②「落运行数据区」× ADR-0001 决策 2 顶层穷举 ⇒ 「是否设专用 `windows/` 目录」属 architect；A 取 `runs/` 内落点（合规），歧义登记待裁。

## 不做（与 proposal Out of Scope 一致）

B 段全部 / relabel / 真实 case 增删 / `cases.py` 任何行 / baseline / 任何 ADR 文件 / cron 装机 / 真模型采样 / `harness/criteria/**` 任何路径。

## 验证锚（收口序）

1. `python3 tests/scripts/run_unit_tests.py`（四元组，新增测试计入）
2. `python3 -m harness.eval.cli p1-trigger` ⇒ **NOT TRIGGERED**（AC ④ 的机判）
3. `ruff check . --output-format=concise`
4. 固定快照双跑 `scripts/nightly.sh` ⇒ metrics.json 字节一致；删库路径演练 ⇒ rc=2 + nodata 标记
5. `bash` 照抄 §5.1 装机行（去掉 cron 调度部分）⇒ 日志路径可写、产物落盘
6. verifier：`.rddf/reviews/harness-eval-tier-gates-verify.md`（AC 13 条逐条 + 证据）
