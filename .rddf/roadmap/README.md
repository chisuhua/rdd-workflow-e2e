# Roadmap — rdd-workflow-e2e Harness

> 说明：planner 的写集是 `.rddf/roadmap/**`，故路线图落在此目录；根 `.rddf/roadmap.md` 由 rdd-* 工具生成，本文件是人工维护的版本。

## Phase Skeleton
| Phase | Theme | Status | 依据 |
|-------|-------|--------|------|
| phase-1 | Harness O 观测层（P0） | active | ADR-0001 / 0002 / 0005、架构 §2/§4 |
| phase-2 | E 评测层 + 双路径对照就绪（P1） | planned | ADR-0002 / 0003 / 0005 / 0006 / 0007 / 0008、架构 §5 |
| phase-3 | R 限域改进（P2） | deferred | ADR-0004、架构 §6 |

## 依赖与门禁

```
phase-1 (O) ──> phase-2 (E) ──> phase-3 (R)
    │                │                │
    │                └─ 恢复条件：P0 指标暴露出现有字段回答不了的具体问题（须落成文件，≥3 个问题 + 所需字段）
    └─ 完成判据：同一快照重跑必得同数
                                     └─ 恢复条件：capability 正式集 ≥30 条 + 连续 4 周中 ≥3 周报告被引用
```

## 本期（phase-1）交付

| # | 交付 | 判据 |
|---|---|---|
| 1 | 离线快照（SQLite backup + SHA256） | `PRAGMA integrity_check=ok`；快照可独立打开 |
| 2 | 指标脚本（公式写死，根 session 粒度） | 同一快照两次运行数值一致；报告含分母定义 |
| 3 | run-manifest（`kind=metrics`） | 含 `snapshot_sha256` / `metrics_version` / `metrics_sha` / `granularity` |
| 4 | 报告（Markdown + JSON） | 成功率/成本/错误率/失败聚类可复算 |
| 5 | 单元测试（合成库 fixture） | 覆盖分母、null、子会话归并、截断 |

## phase-2（P1）范围预告

- **change-1（双路径对照就绪，本期不跑真模型）**：归属声明 `harness/path-config.yaml` + 校验器（五列 / 阶段集合对账 / 迁空 tripwire）、`harness/safety-core.manifest`、ADR-0006 §5 判定 memo（对照 run 的硬门）、遮蔽探针、W0 prompt 副本、臂索引 writer、`kind=eval` manifest（14 字段）、cap 首族 case、判据审计试点 10 条
- **change-2（E 层主体）**：trace 投影、contract / adversarial 两档任务集、轻量档隔离（容器档按 ADR-0006 触发线）
- **外部依赖**：delegate outcome 持久化（跨仓变更需单独获批）；runner 与真模型对照 run 另立
- **门禁**：ADR-0006 §5 判定 memo 未落盘 ⇒ 对照 run 不得开工
- **B3（成本覆盖率哨兵化 + `partial` 替代控制）**：✅ **已归档 2026-11-30**（`openspec/changes/archive/2026-11-30-harness-cost-coverage/`，归档提交 `9e28b62`）；改进记录 `.rddf/improvements/harness-cost-coverage.md`；规范 ADR-0005 §6（已生效）。
- **A（DB 隔离 + credential 注入机制）**：✅ **已归档 2026-11-30**（`openspec/changes/archive/2026-11-30-harness-db-isolation-credentials/`，实现提交 `a8ad027`，归档提交 `3fee8e3`）。improvement `.rddf/improvements/harness-db-isolation-credentials.md`（22 条 AC）；规范 ADR-0009（已生效）。落地：每 trial 独立 service + 状态根新顶层 `db/<run_id>/`、真实 DB 只读、credential 内存快照注入（无模板 DB 文件）、独立 uid 探针 + join 断言、全路径清理硬中止、残留扫描与 `.lock` 判活。验收：AC 22/22 PASS（verdict cache 24/24；489 单测全绿）。
- **B（B2：ADR-0008 决策 4 求值域收缩的**前置件** + P1 再审计）**：✅ **已归档 2026-12-01**（`openspec/changes/archive/2026-12-01-harness-eval-domain-contraction/`，实现 `de9229c` + `cbf0afd`，归档 `7001689`）。improvement `.rddf/improvements/harness-eval-domain-contraction.md`（16 条 AC）。落地：替代判据②收窄口径（提交历史 ∪ 净差分；baseline 不可得 ⇒ fail-closed）、路径口径共享向量、P1 触发可机判（`p1-trigger`）+ 义务同批交付（变红重跑 8/8 + 100% 独立再审计 `pilot-005` + 分母重算）、求值域口径**行为派生**（哨兵）。⚠ **收缩未激活**（门槛①「阶段工件类有真实适用 case」仍不满足 ⇒ 归 #21 那条线）；#22 通用触发点仍 backlog；版本位不动。验收：AC 16/16 PASS（514 单测全绿）。**2026-12-01 表述更正**：ADR-0008 决策 4「路径口径的唯一真源」行的 import 方向改为「判据面**不得** import 评测面；评测面 → 判据面单向允许（既有事实，不构成新增授权）」（oracle APPROVE / 无 BLOCKER，`fdd953f`）—— 决策实质不变；归档件保留原始表述（历史快照）⇒ **以 ADR 更正为准**。
- **C（known-gaps #21：阶段工件类真实适用 case + 门槛②① 宿主记账排除）**：✅ **已归档 2026-12-01**（`openspec/changes/archive/2026-12-01-harness-stage-artifact-case/`；验收 26/26 PASS，616 单测全绿）。improvement `.rddf/improvements/harness-stage-artifact-case.md`（**26 条 AC** + metis 差距分析结论；metis 的 G1–G13 全部并入）。规范依据 = ADR-0008 决策 4 的 **2026-12-01 再修订**（审稿记录 `.rddf/reviews/adr-0008-2026-12-01-revision-review.md`：oracle 1 轮 REJECT（B1 与决策 1 冲突 / B2 `--base` 被标成已落地 = 假账 / B3 `gate_discipline` 循环定义 ⇒ 门槛① 结构性不可满足）→ 改写；critic **APPROVE_WITH_CONDITIONS**，无 BLOCKER）。范围 = ① 门槛① 从**声明式**改**机判**（形态机判 / 交叉校验 / 声明集完整性 / 绑定层限定 `content_*` / **声明集逐条三态 + 未声明流程工件 ⇒ `不达标`〔闭式根 `PROCESS_ARTIFACTS \ 声明集 \ {.rddf/state/**}`〕** / ④a `$0` 生产路径贯通〔单测注入 stub〕+ ④b 真模型证据〔非闸门〕/ sentinel / 域中立四条件 / 谓词上移判据面）；② **三子项归一**（`ownership` + `gate_discipline`〔对 `harness/criteria/stage_gate_map.json` 声明闭合，方向 `improvement → proposal → plan`〕+ `improvement_record`〔具名常量集 5 段〕）；③ **替代判据① = 声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫**（精确相对路径、无条件运行、两根扫描、清单外 ⇒ 抛错）；④ P1 义务同批（3 条存量变红重跑 + 100% 再审计 `pilot-006`〔分母 4〕+ 分母重算）；⑤ baseline 更新的**可复算等价物**（`baseline.rerun` 扩字段 + `oracle_sha` 锚定）；⑥ 审计证据强度（`reproduce.log` 存在性 + exit code ⇒ `evidence_mode`，不由作者填）。⚠ **不激活收缩**（仍归另案）；**不做 ④b 真跑**（另批预算）；版本位不动。**已拆出两件独立小 change**：`p1-trigger --base`（与 #22 同族）、CI 接 `harness/tests`（含清 8 处 `/tmp/opencode` 硬编码 + skip 四元组）。需 ADR-0003 决策 3 准入八条（reference / 替代正解 / 变红演练 / 干净环境 / case 不可达 / 审计记录 `auditor ≠ author`）。
- **D（P1 触发判定机械化：`<base>` 自算 + 触发清单增 ④⑤⑥）**：✅ **已归档 2026-12-01**（`openspec/changes/archive/2026-12-01-harness-p1-base/`，实现 `8728bb4`）。improvement `.rddf/improvements/harness-p1-base.md`（13 条 AC）。规范 = ADR-0008 决策 4「P1 再审计的触发与范围」2026-12-01 再修订 ⑤（**规格承诺 · 未落地 → 已落地**；**事实性回填 · 非决策变更**）。落地：`<base>` **自算** = **唯一**口径 `merge-base origin/master HEAD`（**不接受**人挑的快照：函数不收 base 入参、远端/分支名不暴露覆盖开关）+ 不可解析 ⇒ **fail-closed**（退出码 2、**不输出** `NOT TRIGGERED`）+ `--paths` **降为调试入口**（不作义务判定）+ 触发清单增 ④ `harness/eval/cases.py` / ⑤ 宿主写面清单 / ⑥ `harness/eval/criteria_hash.py`。验收：AC **13/13** PASS（628 单测全绿；`openspec validate --all` 1 passed）。⚠ **收缩仍未激活**（④b 真模型证据未做 ⇒ 激活 change 须明写「收缩保持冻结」或补跑）；⚠ 新开放项：P1 **机制自身**不在触发清单内 ⇒ 改机制不触发 P1（known-gaps #22 ④）。
- **E（CI 接 `harness/tests` 单测 + skip 四元组）**：✅ **已归档 2026-12-02**（`openspec/changes/archive/2026-12-02-harness-ci-unit-tests/`，实现 `0bcff86`）。improvement `.rddf/improvements/harness-ci-unit-tests.md`（16 条 AC）。规范 = ADR-0003 决策 8 的 skip 纪律。落地：CI 新增单测步骤（python 3.12，排在 bats 之前）+ `tests/scripts/run_unit_tests.py`（四元组 + `executed==0` / `pass==0` / 未登记 skip ⇒ 判红）+ skip 登记表 + 临时根单一真源（清 8 处 `/tmp/opencode` 硬编码）+ 单测自足（哑值凭据）+ `RDD_WORKFLOW_REPO` 可由环境变量覆盖（**默认值不变**）+ 防空转守卫。验收：AC **16/16** PASS（642 单测全绿；**CI 环境仿真**全绿）。⚠ 实施期暴露并修复 5 个既有隐患（本机凭据依赖 / 仓根硬编码致假绿 / PATH 缺 rddf / CI 无非叠加层 skill / 临时根硬编码）；⚠ **首次真 CI 运行尚未发生**（证据 = 环境仿真 + 工作流静态解析）。
- **F（收缩激活：ADR-0008 决策 4 求值域收缩 · 按 (case, 臂) 作用域）**：✅ **已归档 2026-12-02**（`openspec/changes/archive/2026-12-02-harness-eval-domain-activation/`，实现 `6973a64`；验收 **12/12** PASS，651 单测全绿）。规范 = ADR-0008 决策 4 的 **2026-12-02 激活修订**（`docs/adr/ADR-0008-*.md`；审稿记录 `.rddf/reviews/adr-0008-activation-review.md`：oracle 2 轮 + critic 2 轮，均 REJECT ⇒ 逐条采纳；臂维度盲区的实测反证 `.rddf/reviews/adr-0008-activation-b1-probe.md`）。范围 = ① 判据面 `contracted_for(process_layer, arm)`（**arm 必填**）+ `check_only_paths`/`file_facts` 改**必填关键字**；② 生产链**传臂**（`to_fixture_trial` 已有 `arm`）；③ `report.SCHEMA_VERSION` 2→3 + `limitations` 增 `eval_domain_frozen`（结论效力冻结）/ `cross_boundary`；④ **逐 (case, 臂) 全称谓词等价哨兵**；⑤ `cap-004` mutation 5 改**任务层正向对照** + **新增 mutation 6** 保住 witness；⑥ baseline `eval_domain` 三字段人审闸门；⑦ **P1 复触发**（变红重跑 + 既有 case 100% 独立再审计 + 分母复算 + `pilot-008`）。⚠ **结论效力冻结**（④b 真模型证据未做 ⇒ 收缩后的 verdict 不得用于归属决策）；✅ **收缩已激活**（`6973a64` 已合入 master，2026-12-02 ⇒ ADR 的条件式生效条件已满足）；⚠ 冻结的是**结论效力**，不是机制。
- **台账校正（architect 已完成，2026-12-01）**：`ADR-0004` 决策 1 的措辞矛盾（「只产出候选，不直接落盘：`proposals/…`」）已改为「不直接落到**产品仓/被改对象**；唯一落盘点 = `proposals/`（候选；落地规则见决策 2）」（oracle **APPROVE** / 无 BLOCKER，记录 `.rddf/reviews/adr-0004-decision1-wording-fix-review.md`）。⚠ 登记册（known-gaps #14 / #15）**仍待同步** ⇒ 由 C change 同批处理（ADR 已先写「登记册状态待同步」，不得留跨文档矛盾）。
- **⏳ 未收口（已清，2026-12-01）**：先前「两个已实现但从未归档」的 change 已收口 —— `harness-dual-path-run`（`2f05934` merge + `db102be` 补提交归档产物）与 `harness-masking-overlay-assertion`（`09b6973` 归档，验收 16/16 PASS）⇒ 均有归档目录与 verify 报告；⚠ **1 个** builder state 仍停在 `archive_status: pending`（`harness-masking-overlay-assertion`，卡在 `phase-2.5`；归档脚本 `commit_archive_moves` 的已知缺陷 ⇒ known-gaps #10，**手工补写状态**即可）—— 余下 12 个均已 `phase-3 / archived`（2026-12-02 核对，原文「三个」已过期）。

## phase-3（P2）范围预告

- proposals + A/B（仅方向性）+ 人审 + 回滚三元组
- 安全核 manifest 与工具层写集限制
- 不启动条件：capability <30 条 或 报告连续 4 周无人引用

## 不做（phase-1）

- 不修改 `~/.config/opencode` 与 `rdd-workflow`；
- 不调用模型、不跑 runtime 用例；
- 不建 capability/adversarial 集；
- 不做 RSI / proposals / A-B。

## 关联

- 架构：`docs/architecture/agent-harness-and-rsi.md`
- ADR：`docs/adr/ADR-0001`、`ADR-0002`、`ADR-0005`（phase-1）；`ADR-0002`、`ADR-0003`、`ADR-0006`、`ADR-0007`、`ADR-0008`（phase-2）；`ADR-0004`（phase-3）
- 调研：`docs/research/05-adoption-map-to-our-adrs.md`、`07-downloadable-datasets-matrix.md`
- 改进草稿：`.rddf/improvements/harness-p0.md`、`harness-p1.md`、`harness-p2.md`
