# 本项目完整工作过程（2026-12-05 快照）

| 字段 | 值 |
|---|---|
| 性质 | **派生说明文档**（不改决策、不改判据）。事实来源：`docs/architecture/**`、`docs/adr/**`、仓内工件计数、可复跑命令 |
| 日期 | 2026-12-05 |
| 作者 | planner |
| 配套 | 路线与缺口矩阵 `.rddf/roadmap/implementation-route.md` |

---

## 0. 一句话

本仓 `rdd-workflow-e2e` 是**多智能体工作流的评测面（harness）**：把「一次委托做了什么、错了没有、花了多少」变成**可复算的证据**，再用机械判据把「改完是否真的变好」变成**可判定的实验**；它同时用四阶段流程（arch → plan → build → verify）驱动**自身**的演进。

---

## 1. 三个被测面（架构 §3）

| 面 | 载体 | 本仓的角色 |
|---|---|---|
| 治理面 | `~/.config/opencode`（角色矩阵、权限门、审查配对、越权处理） | 被观测 / 被评测 / 被改进；**安全核**所在；本仓**不写** |
| 产品面 | `rdd-workflow`（`rdd-*` skill 的阶段合同、工件归属、状态机、gate、归档） | 被观测 / 被评测 / 被改进；本仓**不写** |
| 评测面 | `rdd-workflow-e2e`（本仓：`harness/` + 判据 + 台账 + 报告） | **承载** harness 代码、指标脚本、任务集、报告 |

⇒ 双路径模型（`dual-path-model.md`）：治理面的**内置基座常驻**，产品面的 rdd skill 层是**可选叠加层**，两者**不互斥** ⇒ 对照的产出是「**哪一阶段由谁承担**」的归属边界，**不是排名、不是单一分数**（架构 §11 非目标）。

---

## 2. 目标架构：O / E / R 三层

| 层 | 做什么 | 落点 | 当前态 |
|---|---|---|---|
| **O 观测** | 离线快照 + 指标脚本 + 可复算报告；**公式即规格**（`metrics_version` 变更门） | `harness/{snapshot,metrics,manifest,run,trace,nightly}.py` | 已落地（P0 口径） |
| **E 评测** | 三层任务集（contract / capability / adversarial）+ 机械 oracle + 判据审计与扩量门 + held-out + 隔离三档 + 双路径三臂 + 双层测量 | `harness/criteria/**`（判据面）+ `harness/eval/**`（评测面） | 部分落地（contract 10 条；capability **0**；真跑被硬门 (i) 阻塞） |
| **R 改进** | 失败统计 → 选 1 个失败类 → 1 个候选 patch → A/B → 安全核扫描 → 人审 → 合并 + 回滚点；写集锁 `proposals/`，安全核 = `harness/safety-core.manifest` | 尚无实现 | **挂起**（启动条件 = capability 正式集 ≥30 + ≥3 个不同周有效夜间引用） |

关键约束（架构 §7）：判据外置（被改进对象不判自己）、按工件 single writer、版本可复现、成本一等、任何合并带 revert 点。

---

## 3. 本仓自身的工作过程（怎么把一件事做完）

### 3.1 角色循环

```
architect（决策 + 签批 + ADR/架构正文）
   └─ planner（improvement 草稿 + 路线 + metis gap 分析）
        └─ builder（change 实施 + 测试 + 归档）
             └─ verifier（AC 逐条取证 + 判定，只出证据不判实现）
                  └─ 回填（ADR 元数据 / roadmap 日志 / known-gaps / 架构当前态）
```

审查配对是**流程下限**（不是可选）：architect → `oracle` 再 `critic`；planner → `metis`；builder → `verifier`（≤3 轮）。评审预算有限 ⇒ 一次改动只问「会怎么坏」与「与既有决策是否冲突」，不无限找茬。

### 3.2 单个 change 的标准生命周期（18 个已归档 change 为证）

1. **improvement 草稿**（5 段：Why / What Changes / Acceptance / Capabilities / Impact + design 必决项 + 推迟与 blocked）—— 现有 **23** 篇；
2. **metis gap 分析 1 轮** ⇒ 6 节材料逐条处置进草稿（材料，不是判定）；
3. **rdd-builder P0**（5 选项批准门，用户拍板）⇒ 生成 `openspec/changes/<name>/proposal.md`；
4. **P1**：TDD 5 步计划（`.rddf/plans/<name>.md`）+ design 必决项收口 + `tasks.md`；
5. **P1.5**：依赖图 + 执行模式（worktree / lightweight）；
6. **P2**：worktree 实施 ⇒ 判据面与评测面**分层**（判据面不得 import 评测面），写集门控生效；
7. **P2.5**：评审（oracle → critic）；
8. **P3**：归档 + **verifier 判定**（`.rddf/reviews/<change>-verify.md`，现有 **20** 份）+ 回填 ADR / roadmap / known-gaps / 架构当前态。

### 3.3 每一步都有机械判据（质量门禁清单）

| 门 | 落点 | 判据形态 |
|---|---|---|
| 判据外置 + 机械 oracle | `harness/criteria/oracle.py` | 只认文件事实 / 结构化字段 / 退出码；**禁止**断言模型措辞（`docs/runtime-assertion-discipline.md`） |
| oracle 准入八条 | ADR-0003 决策 3 | reference / 替代正解 / 变红演练 / 干净环境 / 不可达 / 审计独立性… |
| 新增用例 100% 审计 + 缺陷率门 | `harness/eval/audit.py`、`expansion_gate.py`、`scripts/ci_expand_gate.sh` | `judge_defect_rate > 10%` ⇒ 冻结扩量；扩量帧必须 `audit_coverage = 1` 且自洽 |
| P1 触发清单 | `harness/eval/commit_paths.py`（`p1-trigger`） | 改判据/评测路径 ⇒ 同批交付「变红重跑 + 100% 再审计 + 分母重算」 |
| 双哈希版本 pin | `harness/eval/criteria_hash.py`、`harness/manifest.py` | `criteria_version` / `taskset_version`；跨 `schema_version` 配对自动拒绝 |
| 隔离三档 | ADR-0006；`harness/eval/{isolation,masking,probe,preflight}.py` + `safety-core.manifest` | 判据资产对 solver 不可读不可写；断言集从**单源**派生 |
| 角色写集 + 租约 + commit 门 | `lib/role-policy.ts`、`role-lease.ts`、`commit-gate.ts` | ⚠ 本仓**未声明** `.rddf/commit-gate.json` ⇒ 三判据不设门禁 ⇒ **不得称「已验证」** |
| 预算门 | 用户 | 容器档 L0/L1、④b 真模型证据需显式批准 |

---

## 4. 缺陷是怎么被发现的（4 条通道 + 1 个已知盲区）

| 通道 | 落点 | 产出 | 盲区/限制 |
|---|---|---|---|
| ① 运行时工具错误 | `opencode.db` → `harness/metrics.py` 的 `failure_modes` / `error_classes` | Top 失败模式（工具名 × 归一化错误） | 需快照才可复算；`permission.rejected` 等**设计行为**占大头（实测 47%），不分类就会误伤 |
| ② 套件回归 | `tests/**` + `tests/KNOWN_FAILURES.txt` 基线 + 回归报告 | 「新增失败」vs「已知失败」 | 已知失败会**掩盖**回归；上游漂移靠基线化（先例：上游退役 guide skill ⇒ 8 条已知失败） |
| ③ 门禁与流程事件 | `.rddf/state/{events,ledger,commit-gate-notices}.jsonl` | 阶段流转、租约接管、门禁声明 | **不入库**（`.gitignore`）⇒ 换机不可复核 |
| ④ 人工评审与状态回填 | `.rddf/reviews/**`（**54** 份）+ `docs/known-gaps-and-ownership.md`（**30** 条）+ ADR dated 注记 | 文档漂移、口径分叉、归属债 | 依赖评审预算；`Proposed` ADR 的元数据行会过期 |
| ⚠ **已知盲区** | known-gaps **#30** | 会话导出器不覆盖本机 schema 的 parts 载体 ⇒ **挖掘结果静默恒零** | 采集面本身可能骗人 ⇒ 任何「零缺陷」结论都必须先证明采集非空 |

**本次实测（2026-12-05）**：快照口径（→11-19）3,157 错误；live 只读口径（→12-05）**4,237 错误 / 172,801 调用 / 2.45%**。新增错误里可修信号前三 = `role-gate` 解析失败 **33 次（新）**、`tool.input-json` **+240**、commit-gate 拒绝 **+70**（详见 `.rddf/roadmap/implementation-route.md` §2.1 与 `.rddf/improvements/harness-defect-triage.md`）。⚠ live 不可复算，只作排序输入。

**载体纪律（2026-12-06 实测教训）**：本库的 parts 有**两个载体** —— `session_message.data` 内嵌（老 schema）
与 **`session_part` 表**（新 schema，近期活动全在这里）。只扫一个 ⇒ 「近期归零」是**载体重象**。
分诊管线已改双载体 + `coverage` 自检；任何结论前先看 `coverage.complete`。

**跨仓闭环规程与首批记录（2026-12-06）**：默认只在本仓出记录；归因完成、确认跨仓缺陷后停下来问「是否新建会话到目标仓修」；修完回本仓同口径复测才算闭环。
规程 = `.rddf/roadmap/cross-repo-closure-sop.md`；首批记录 = `.rddf/roadmap/defect-findings-2026-12-06.md`（DF-001 role-gate 已闭合 / DF-002 低错税归零 / DF-003 缺近期窗口维度 / DF-004 已修）。

**严格归因补充（2026-12-05）**：对 5,957 次 rdd-workflow 命令调用做 exit-code 归因（107 非零退出 / 31 带异常），逐条核后 **0 条新确认产品缺陷**——候选都是代理自身 inline/scratch 脚本、相对路径误读或链里其它命令的退出码。⇒ 运行期日志强在「代理行为缺陷」，产品缺陷的权威通道是产品仓测试/冒烟 + `KNOWN_FAILURES`。

---

## 5. 当前快照（2026-12-05，均可复跑）

| 项 | 值 | 复核命令 |
|---|---|---|
| ADR / 架构文档 | 9 篇（`Accepted` 2 / `Proposed` 7）/ 2 篇（均 `Proposed`） | `grep -h '^| Status' docs/adr/ADR-*.md` |
| improvement 篇数 | 23 | `ls .rddf/improvements/*.md \| wc -l` |
| 归档 change | 18 | `ls openspec/changes/archive \| wc -l` |
| 验收报告 / 评审报告 | 20 / 54 | `ls .rddf/reviews \| grep -c verify` |
| known-gaps | 30 | `grep -c '^### [0-9]' docs/known-gaps-and-ownership.md` |
| contract case / capability | 10（全部 `tier=contract`）/ **0** | `grep -ho '"tier": "[a-z]*"' harness/criteria/cases/*.json \| sort \| uniq -c` |
| 判据审计帧 | 9 帧（`judge_defect_rate` 0.0 ~ 1.0；最新 pilot-009 = 0.1） | `ls harness/eval/audits/pilot-*.json` |
| commits | 218 | `git log --oneline \| wc -l` |
| 单测 | **736 tests / 0 fail / 0 skip**（2026-12-05 实测，exit 0） | `python3 tests/scripts/run_unit_tests.py` |

---

## 6. 现在卡在哪

见 `.rddf/roadmap/implementation-route.md`（14 行缺口矩阵 + 5 轨顺序 + 三类不可排入项）。一句话：**O 层已成、E 层部分成（真跑被硬门 (i) 阻塞）、R 层未启动；最便宜的下一步是缺陷回收与分诊（$0、只读采集已在仓内），不是容器档（需预算与 infra）。**
