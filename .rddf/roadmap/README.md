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
- **C（known-gaps #21：阶段工件类真实适用 case）**：最后。需 ADR-0003 决策 3 准入八条（reference / 替代正解 / 变红演练 / 100% 审计）。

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
