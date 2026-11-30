---
优先级: P1
来源: "known-gaps #20（DB 真隔离，成本可读的开关是 credential 行）+ 用户 2026-11-30 裁决「允许复制 credential 行」+ ADR-0006 轻量档（独立 uid / 受限 HOME）+ ADR-0005 §6 成本哨兵 + metis 2026-11-30 gap 分析"
阶段: phase-2
分类: harness
类型: feature
---

**优先级**: P1 | **来源**: known-gaps #20 · 用户 2026-11-30 裁决 · ADR-0006 · ADR-0005 §6 · metis
**阶段**: phase-2 | **分类**: harness | **类型**: feature

## Why

B3 让「成本不可读」可区分，但 eval 真跑仍**没有真正做到 DB 隔离**：`dual_path_run` 目前把 `OPENCODE_DB` 指向**真实 DB**（只追加、不改既有行）。known-gaps #20 的实测给出两个事实：

1. `OPENCODE_DB=<trial 内路径>` **生效** ⇒ 每个 trial 可以有**自己的 DB**，不必写真实 DB；
2. 但 trial 自有 DB 的 `session_v2.cost` 恒 `0.0`（即使 token 数一致）；把真实 DB 的 `credential` 表复制进去后，**成本立刻可读**（7.275e-05）⇒ 成本可读性的开关是「DB 里有没有 provider credential 行」，不是 DB 路径。

三项**隐藏前提**（metis，必须显式处理）：

- **per-trial DB 要求 per-trial service**：实测只有 session 连到**常驻 daemon** 才写 cost ⇒ service 必须按 trial 起停，且 **stop 在删 DB 之前**；否则 DB 不可能真正 per-trial。
- **「测量底座做实」还包含 per-arm 归属的结构前提**：per-trial DB 是让成本可归到臂的前提；本 change 只做结构，**不**把 per-arm 成本加入 `kind=eval` manifest（那会再破 `manifest_version`）。
- **凭据面不止 DB**：solver 已通过 env 拿到明文 key（known-gaps #17）⇒ 本 change 只把 **DB 一路**做成受控；env 面登记为已知风险，不在本 change 解决。

⚠ 代价：credential 行落盘到 trial DB ⇒ 若 solver 进程能读到该文件，凭据就暴露给被测对象。用户 2026-11-30 已裁决**允许复制**，但机制必须解决「凭据落盘位置 / 权限 / 清理 / 安全审」，否则不能声称「真隔离 + coverage=1」。

**目标**：eval 的每个 trial 使用**独立 service + 独立 DB**，真实 DB **只读**；只在**独立 uid 隔离成立**时复制 credential 行，使成本可读；任何失败路径都能证明凭据已清理。**本 change 用 stub/合成 DB 证明机制，不跑真模型；`cost_coverage=1` 只证「结构上可判 observed」，真跑可达 1 仍需另批预算验证。**

## What Changes

**In Scope**：

- **per-trial service + DB 生命周期**：`OPENCODE_DB=<run_dir>/db/trial-<n>.db`（**不在** solver 工作区，也**不在** `home-{arm}` 子树）；每 trial 以该 DB 起 daemon，结束后 **stop service → 删 DB → 删 `-wal` / `-shm`**。
- **真实 DB 只读**：拷贝源用 `sqlite3.connect("file:...?mode=ro", uri=True)` + 只读事务；断言 harness 未对真实 DB 建立写连接、未产出 `-wal`。（**不**用全文件哈希 / 行数断言 —— 真实 DB 是当前 agent 的活库，持续被写，必然 flaky。）
- **credential 复制（run 级模板 + 每 trial 文件复制）**：run 开始时从只读源建**模板 DB**，只含 `credential` 表整表；每 trial 复制模板文件；模板与 trial DB 都在 `finally` 清理。理由：凭据只在 run 内落盘一次，清理面明确；**否决「每 trial 现拷真实库」**（N 次落盘、N 次读活库）。
- **权限边界**：复用既有 `_chmod_private`；DB 目录 `0700`、文件 `0600`、属主 runner；solver 以**独立 uid** 运行，可达性探针断言 **solver uid 打不开** DB。
- **清理与失败处置**：成功 / 失败 / 超时 / preflight 失败 / budget_exceeded 全部走 `finally`；**清理失败 = 硬中止整个 run 并 fail**（安全默认，不是「标一下继续」）。
- **残留清扫**：run 启动时扫描 `runs/**` 的历史 `*.db` / `-wal` / `-shm`，用**内存中的源凭据值**做字节扫描（只报告命中计数，不落日志）⇒ 命中则清理或 fail。
- **fail-closed 回退**：独立 uid 不可用 / credential 复制失败 / `credential` 表为空 / schema 不匹配 / 磁盘满 ⇒ **不复制凭据**，trial 用空隔离 DB；记 `db_isolated=false`、`cost_source=none`、`coverage<1`，不崩溃、不伪造。
- **记账（有消费者）**：`TrialRecord` 增 `db_isolated` / `credential_rows_copied` / `db_cleanup_ok`，由 `kind=run` manifest 落盘，并由 CLI 的 trial 摘要打印（运维/审计消费者）；`kind=eval` 21 字段**不变**。
- **测试**：合成 DB（含 `credential` 表）+ stub solver（$0）；覆盖「无 credential ⇒ unobserved」「有 credential ⇒ observed」的**判别性对照**。
- **文档**：known-gaps #20 标「闭合 / 机制落地」；更新 `opencode_solver.py` 与 `dual_path_run.py` 中「DB 无法隔离 / 只能追加真实 DB」的陈旧 docstring；`tests/test_arm_runtime.py` 中 `OPENCODE_DB == 真实 DB` 的断言改写。

**Out of Scope**：

- 不实现 provider 账单 API；不解决 env 明文 key 面（known-gaps #17）。
- 不改 B3 的哨兵 / `partial` / `kind=eval` 21 字段。
- 不启用容器档（ADR-0006 §5 触发线不变）。
- 不把 per-arm 成本加入 `kind=eval` manifest（结构前提由本 change 提供，字段另案）。
- 不在本 change 跑真模型，或把真跑结果当验收证据。
- 不复制 `credential` 之外的任何表；不修改真实 DB。
- 不实现并发 trial（保持串行）。

## 验收标准

### 前置与范围

- [ ] **AC-1 前置裁决与架构确认**：#20 用户裁决（2026-11-30）已落盘；architect 对「trial DB 路径 / credential 模板 / 清理失败处置 / ADR-0001 决策 2/4 + ADR-0006 回填」给出书面确认（见「前置与待确认」）。未确认 ⇒ 不进入 builder P0。
- [ ] **AC-2 不跑真模型**：全程 $0（stub solver / 合成 DB）；真跑可达 `coverage=1` **不在本 change 验收范围**。

### per-trial service 与 DB

- [ ] **AC-3 per-trial service**：每个 trial 以 `OPENCODE_DB=<run_dir>/db/trial-<n>.db` 起独立 daemon；trial 结束 **先 stop service** 再动 DB。
- [ ] **AC-4 DB 路径边界**：DB 不在 solver 工作区、不在 `home-{arm}` 子树；每个 trial / run 路径唯一（含 run id，避免并发撞路径）。
- [ ] **AC-5 真实 DB 只读**：拷贝源连接 `mode=ro` + 只读事务；断言 harness 未建立写连接、未产出 `-wal`（**不**断言活库行数/全文件哈希）。

### credential 复制

- [ ] **AC-6 只复制 credential 整表**：模板 DB 与 trial DB 仅 `credential` 表含业务行；行数 / 主键集合与源一致；其他表无业务行。
- [ ] **AC-7 一次性快照**：复制在单个只读事务 / backup API 内完成，不读取未提交数据；不直接 `cp` 活库文件。
- [ ] **AC-8 schema / 空表 / 磁盘满**：`credential` schema 不匹配、0 行、复制中途失败 ⇒ 删除半成品并 fail-closed 到 `coverage<1`，不得崩溃或留部分凭据。
- [ ] **AC-9 多 provider 整表**：10 行（多 provider）整表复制；部分 provider 缺失 ⇒ 不得声称 coverage=1。

### 权限与清理

- [ ] **AC-10 权限位**：复用 `_chmod_private`；DB 目录 `0700` / 文件 `0600` / 属主 runner。
- [ ] **AC-11 solver 不可读**：以 solver uid 调可达性探针 ⇒ trial DB `readable=false`；该路径进 `path-config.yaml` / `safety-core.manifest`（否则断言无派生支撑）。
- [ ] **AC-12 全路径清理**：成功 / solver_error / solver_timeout / budget_exceeded / preflight 失败五路径均清理 DB / `-wal` / `-shm` / 模板。
- [ ] **AC-13 清理失败硬中止**：任一清理失败 ⇒ 整个 run fail（非零退出 + 明确问题），不得继续下一个 trial。
- [ ] **AC-14 残留扫描**：清理后对 `runs/**`（含 `-wal` / `-shm`）用内存源凭据值做字节扫描 ⇒ 0 命中；日志/报告只出现命中计数。
- [ ] **AC-15 core / daemon**：daemon 禁用 core dump（或断言 run 目录无 core 文件）；stop service 后其 fd 不再持有 DB。
- [ ] **AC-16 SIGKILL 恢复**：下一次 run 启动时扫描历史残留 DB/WAL；命中则清理并记事件（`finally` 不执行的安全网）。

### 判别性与回退

- [ ] **AC-17 判别性对照（必须有）**：stub 返回 `tokens 总和 > 0` 且 `cost=0.0`：
  - **无 credential** ⇒ `observed=false`、`cost_coverage<1`、`cost_source=none`；
  - **注入 credential 行后同一 stub 返回 `cost>0`** ⇒ `observed=true`、`cost_coverage=1`。
  ⚠ 不得用 `cost=0.0 + tokens 全 0` 的 stub 判 coverage=1（哨兵会认成真实 0 ⇒ 空转）。
- [ ] **AC-18 uid 不可用回退**：独立 uid 不可用 ⇒ `db_isolated=false`、不复制凭据、`cost_source=none`、`coverage<1`，且**不得**声称 `db_isolated=true`。

### 字段、测试与文档

- [ ] **AC-19 字段有消费者**：`TrialRecord` / `kind=run` 的 `db_isolated` / `credential_rows_copied` / `db_cleanup_ok` 由 CLI trial 摘要（或审计脚本）读取；`kind=eval` 21 字段 / 四个版本位不变。
- [ ] **AC-20 串行 trial**：本 change 保持串行；测试断言 trial 间 service 已 stop、DB 路径不共享。
- [ ] **AC-21 全量单测**：`python3 -m unittest discover -s harness/tests -t .` 退出码 0；`test_arm_runtime.py` 旧 `OPENCODE_DB == 真实 DB` 断言已改写。
- [ ] **AC-22 文档**：known-gaps #20 标「机制落地」；`opencode_solver.py` / `dual_path_run.py` 的「DB 无法隔离」陈旧说明已更正；ADR 回填由 architect 同 change 完成（builder 不改决策）。

## 前置与待确认（architect，AC-1 的输入）

| 项 | 建议默认 | 谁定 |
|---|---|---|
| trial DB 路径 | `run_dir/db/trial-<n>.db`（不在 workspace / home 子树），run 级唯一 | architect |
| credential 复制时机 | **run 级模板 + 每 trial 文件复制**；模板与 trial 同在 `finally` 清理（已否决「每 trial 现拷」） | architect 确认 |
| 清理失败处置 | **硬中止整个 run + fail**（已按安全默认写死） | architect 确认 |
| ADR-0001 联动 | 决策 2（状态根目录枚举）增含密运行工件；决策 4（single writer）增写入者 | architect（**必做**，非可选） |
| ADR-0006 联动 | trial DB 进入不可读集 / `path-config.yaml` / `safety-core.manifest`，使 solver 不可读断言有派生支撑 | architect |
| env 明文 key | known-gaps #17 既有风险；本 change 不扩大解决 | 记录，不阻塞 |

⚠ 以上未确认前，本 improvement 为**草案**，不得进入 builder P0。

## Capabilities

**MUST**：

- MUST 让每个 trial 使用独立 service + 独立 DB，真实 DB 只读。
- MUST 只在独立 uid 隔离成立时复制 credential，并用探针证明 solver 不可读。
- MUST 在**所有退出路径**清理凭据（含模板 / WAL / SHM），清理失败硬中止。
- MUST 在隔离不成立 / 复制失败时 fail-closed 到 `coverage<1`，不伪造成本。
- MUST 用**判别性对照**证明 credential 开关（无 credential ⇒ unobserved；有 ⇒ observed）。

**MUST NOT**：

- MUST NOT 修改真实 DB（任何表、任何行）或对活库做全文件哈希断言。
- MUST NOT 复制 `credential` 之外的业务表。
- MUST NOT 把凭据内容写进日志 / manifest / 报告（只计数 / 布尔）。
- MUST NOT 改 B3 的哨兵、`partial` 或 `kind=eval` 21 字段。
- MUST NOT 在本 change 跑真模型或声称真跑 `coverage=1` 已验证。
- MUST NOT 用 `cost=0.0 + tokens 全 0` 的 stub 作为 credential 开关的证据。

## Impact

| 面 | 影响 |
|---|---|
| 文件 | `harness/eval/{arm_runtime,dual_path_run,opencode_solver,cli}.py` · `harness/path-config.yaml` · `harness/safety-core.manifest` · `harness/tests/**` · `docs/known-gaps-and-ownership.md` · ADR-0001 / ADR-0006（architect） |
| 数据面 | 真实 DB：只读；`runs/<id>/db/`：run 级模板 + per-trial DB，全清理 |
| 版本位 | **不升** B3 的四个版本位；`kind=run` 增字段由 CLI 消费，`kind=eval` 21 字段不变 |
| 安全 | 凭据落盘到受保护路径；依赖独立 uid + 权限位 + 探针；env 明文 key 面仍开放（#17） |
| 依赖 | `solver_uid` / `setpriv` / 可达性探针 / `_chmod_private` / SQLite 只读 URI |
| 风险 | ① 清理失败/进程被杀导致残留（AC-12–16）② 独立 uid 不可用只能回退（AC-18）③ 活库读取一致性（AC-7）④ ADR-0001/0006 未回填则隔离断言无支撑（AC-1/11/22） |
| 不触发 | `criteria_version` 不变；B2 不激活；容器档不启用 |

## metis 结论（2026-11-30，1 轮）

| metis 发现 | 处置 |
|---|---|
| 隐藏意图：per-arm 成本归属 / per-trial service / env 明文 key / coverage=1 未验证 | 写入 Why 与 Out of Scope：**结构前提**做，字段另案；service 生命周期写进 AC-3；env 面登记 #17；本 change 不声称真跑 coverage=1 |
| 歧义：真实 DB 活库无法全文件哈希 / 复制语义 / 复制时机 / uid 不可用强度 / 清理失败 / workspace 边界 | AC-5 改只读连接口径；AC-7 定单一只读事务；复制时机定 run 级模板；AC-18 区分 `db_isolated=false`；AC-13 硬中止；AC-4 排除 home 子树 |
| AI slop：AC-13 空转 / AC 重复 / kind=run 字段无消费者 / 权限重复 | AC-17 改**判别性对照**；合并重复 AC（现 22 条含门与记账）；字段消费者写明（CLI 摘要）；复用 `_chmod_private` |
| 缺失 AC：WAL/SHM 泄漏 / core dump / 只读源 / 并发 / 启动期残留 / 指纹 | 新增 AC-14（字节扫描）/ AC-15（core）/ AC-5（只读）/ AC-20（串行）/ AC-16（启动期扫描）/ AC-14（只计数不落日志） |
| 边界：空表 / 活库变化 / schema 差异 / 磁盘满 / SIGKILL / daemon 未停 / 多 provider | AC-8 / AC-5 / AC-8 / AC-8 / AC-16 / AC-3/12 / AC-9 |
| 冲突：ADR-0001 决策 2/4；ADR-0006 不可读集；B3 字段冻结 | 前置表与 AC-22 点名 architect 必做；AC-19 明确 `kind=eval` 不变 |
| 建议：P0 1–5 先解决 | 已写入 AC-1 / AC-3 / AC-17 / AC-5 / AC-13 / AC-14，作为进 builder 前的硬门 |
