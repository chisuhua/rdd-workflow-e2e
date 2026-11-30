# ADR-0009: eval 的 trial DB 隔离与 credential 注入

| 字段 | 值 |
|---|---|
| Status | Proposed（实现待 change） |
| Date | 2026-11-30 |
| Author | architect |
| Parent | ADR-0001（数据面归属 / single writer）· ADR-0006（评测隔离契约） |
| 关联 change | `.rddf/improvements/harness-db-isolation-credentials.md`（草案，22 条 AC；builder change 待立项） |
| AC 映射 | improvement 的 **AC-1–AC-22**（本 ADR 是 AC-1 的架构确认输入）。⚠ **planner 必须同步** AC-3/6/12/18 与前置表为 `db/<run_id>/` + service 初始化注入 + 无 uid 不跑（当前 improvement 仍是旧版：`run_dir/db` + 模板 + 无 uid 降级 coverage<1），未同步不得进 builder P0 |
| 本次定案 | 用户 2026-11-30 裁决「允许复制 credential 行」+ metis + oracle 第 1 轮 REJECT 的 3 个 BLOCKER 闭合 + 第 2 轮 B1 落点补齐（trial 工作目录 = 状态根外 scratch；`runs/` 只归档） |
| 审稿报告 | oracle 第 1 轮 REJECT（BLOCKER 3）→ B2/B3 第 2 轮闭合；B1 第 2 轮仍缺 run_dir 落点 ⇒ 本版补齐（trial 工作目录 = 状态根外 scratch，runs/ 只归档）；critic 第 1 轮 REJECT（1 BLOCKER：无 uid 处置与 ADR-0006 冲突）⇒ 本版改为「无 uid ⇒ 转容器/不跑」；待 critic 复审 |

## 背景与问题

B3（成本哨兵）已归档，但 eval 真跑仍把 `OPENCODE_DB` 指向**真实 DB**：只追加、不隔离。known-gaps #20 的实测给出两个事实：

1. `OPENCODE_DB=<trial 路径>` 生效 ⇒ 每 trial 可有自己的 DB；
2. trial 自有 DB 的 `session_v2.cost` 恒 `0.0`；把真实 DB 的 `credential` 行复制进去后才可读（7.275e-05）⇒ 成本可读的开关是 **credential 行**。

定案必须解决以下问题（oracle 第 1 轮已指出前三项为 BLOCKER）：

- **B1 路径包含冲突**：arm HOME 位于 `run_dir/trial-<n>-<arm>/home-<arm>`，若 DB 放 `runs/<run_id>/db` 且 `runs/**` 对 solver 不可读/不可写 ⇒ solver 连自己的 HOME 都打不开。DB 根必须与 solver 可读的 HOME 分离。
- **B2 隔离闸门现状描述错误**：`isolation.py` 在 **attestation 三键全 true** 时放行清单里**全部** `runtime:` 条目（`test_isolation.py:246-254` 锁定）；不是「只放行 arms/path-config」的静态集合。新增 `db/` 应由既有 attestation 闸门覆盖，**不得**写一套静态放行。
- **B3 credential 模板未证实**：known-gaps #20 实测的是「service 初始化好 trial DB 后复制 credential 行」；「只含 credential 表的模板 DB 文件」是否还能被 service 打开并写 cost 未验证。不得把未验证机制写成决策。
- **B0 独立 uid 是硬前提**：代码核查 `dual_path_run` / `opencode_solver` **尚未**接 `setpriv`；同 uid 下 `0600` 不能阻止 solver 读凭据。
- **其他**：`stop_service` 吞异常（`arm_runtime.py:289-298`）、`_chmod_private` 吞 `OSError`（`dual_path_run.py:207-212`）；daemon 可能成为凭据 oracle；solver 可能自起 daemon 落到自己的 HOME DB；SIGKILL 绕过 `finally`。

## 决策

1. **独立 uid + 真实使用隔离 DB 是复制凭据的硬前提**：
   - solver 必须以 `solver_uid`（≠ runner uid）运行；`uid_switchable=false` 或无法证明 euid 不同 ⇒ **不启动真实 eval**（按 ADR-0006 §5 触发线 1 **转容器档**，或标 `blocked` 交用户裁决）；**不得**降级为「继续跑但 coverage<1」——无 uid 时 solver 可读状态根（含 `snapshots/**` 的 credential），继续跑即违反 ADR-0006；
   - **join 断言**：run 结束后以 `session_id` 在 trial DB 的 `session_v2` 中命中为「本 trial 真的用了隔离 DB」的唯一证据；未命中 ⇒ fail-closed；
   - **daemon 非凭据 oracle**：用源凭据字节扫描 daemon HTTP API 的**配置 / provider 响应**；命中 ⇒ fail。⚠ 检测面仅覆盖这两类响应，其余端点未覆盖（合作型威胁模型下的已知缺口，报告单列）；
   - `stop_service` / `_chmod_private` / DB 删除的失败必须**致命**（改为抛错或在调用点断言），不得静默继续。
   - ⚠ **本 ADR 不豁免 ADR-0006 §5 触发线 1**：无 uid ⇒ 容器档/不跑，不是轻量档降级。
2. **DB 根与 trial 工作目录分离**：
   - trial DB 根 = `~/.local/share/rddf-harness/db/<run_id>/trial-<n>.db`（**新增顶层目录 `db/`**，ADR-0001 决策 2 同步）；
   - **trial 工作目录（`run_dir`，CLI `--out`）= 状态根之外的 scratch 目录**（例如 `/tmp/opencode/...`），承载 `home-{arm}` / trial 工作区，**solver 可读可写**；`runs/<run_id>/` 只做**最终 manifest / 结果归档**，**不得**放 HOME / DB / trial 工作目录；
   - preflight 断言：`run_dir` 与 `home-{arm}` **不在** `~/.local/share/rddf-harness/**` 的任何受保护根（`db/`、`runs/`、`snapshots/` …）之内；违反 ⇒ fail。这样「按 ADR-0001 归档到 runs/」与「HOME 可读」不再互斥；
   - **归档动作**：run 结束（含失败）由 CLI/runner 把 `run-manifest.json` / `eval-manifest.json` / 报告副本写入 `runs/<run_id>/`；`run_id` ↔ 目录一一映射；测试断言 `runs/` 能还原 run 级事实（不依赖 scratch 残留）。
3. **credential 时序 = service 初始化 + 每 trial 注入**（否决模板 DB 文件）：
   - run 开始从真实 DB **只读连接**（`mode=ro` + 只读事务）读 `credential` **整表**到内存快照（只读一次，不每 trial 读活库）；
   - 每 trial：① 以 `OPENCODE_DB=trial-<n>.db` 起 service（初始化 schema，**runner 身份**）→ ② stop service（失败致命）→ ③ 用内存快照把 `credential` 整表注入（单事务）→ ④ 再起 service → ⑤ 跑 solver；
   - 不创建「只含 credential 表的模板 DB 文件」——该工件形态未经 #20 验证；如需模板，必须先做与 #20 同范式的实测并另开修订；
   - ⚠ **该 stop → inject → restart 时序尚未实测**：known-gaps #20 只验证了「service 建 DB → 复制 credential 行 → cost 可读」，**未验证 restart 后服务仍能读到注入行并写 cost**。该实测（与 #20 同范式）是进 builder P0 的**前置门**；未通过 ⇒ 决策 3 不成立，退回另议（不得直接实现）。
4. **只读源与快照一致性**：源连接必须 `mode=ro`；读取在单一只读事务内完成；**不得** `cp` 活库。真实 DB 是当前 agent 的活库 ⇒ **禁止**全文件哈希 / 行数断言；改为断言「harness 未建立写连接、未产出 `-wal`」。
5. **清理与恢复**：
   - 顺序固定：**stop service（致命）→ 删 DB → 删 `-wal` / `-shm` / `-journal`**；
   - 清理失败 ⇒ **整个 run fail**（非零退出），不得继续下一 trial；
   - SQLite 临时溢出：连接 `PRAGMA temp_store=MEMORY` + `SQLITE_TMPDIR` 指向 run 内临时目录，并清理；
   - core：对 daemon 与 solver 两侧设 `ulimit -c 0`，并断言 run/state 根无 core 文件；
   - **启动期残留扫描**：在本次 run 产生任何凭据之前，扫描 `db/**` 与 `runs/**` 的历史 `*.db` / `-wal` / `-shm` / `-journal`；每个 run 在 `db/<run_id>/.lock` 写 `pid` / `owner` / `start`，扫描**跳过活锁（pid alive 且 owner 匹配）与当前 run**，只清理无活锁且 `run_id != 本 run` 的陈旧目录（锁文件随 run 结束删除）；命中则清理或 fail；扫描用**内存源凭据值**做字节匹配（只报告命中计数，不落日志）。
6. **字段与版本**：`kind=eval` 的 21 字段 / `manifest_version=2` / `SCHEMA_VERSION=2` / `TRACE_VERSION=2` **不变**；`kind=run` 的 `TrialRecord` 增 `db_isolated` / `credential_rows_copied` / `db_cleanup_ok`，由 CLI trial 摘要消费（运维/审计）。
7. **数据面归属（ADR-0001 联动）**：新增状态根顶层目录 `db/`（含密运行工件）；写入者 = **该 trial 的 opencode service 进程**（由 trial runner 以 runner 身份起停）；solver **不可读、不可写**。ADR-0001 决策 2 的穷举列表与决策 4 的 single writer 表同步增补（**这是强制项**，因为 `db/` 是新顶层目录）。
8. **隔离断言（ADR-0006 联动）**：`db/**` 进 `harness/safety-core.manifest` 的 `runtime:` 集；放行由**既有 attestation 闸门**覆盖（三键全 true ⇒ 整批放行 `runtime:`），**不新增静态放行、不改逐条语义**。**每 run 必须重新验证 attestation**（当前 `read_attestation` 无 TTL ⇒ 需加 run 级复验）；陈旧 attestation ⇒ fail-closed。
9. **失败矩阵（fail-closed）**：

   | 条件 | 行为 |
   |---|---|
   | 独立 uid 不可用 / euid 相同 | **不启动真实 eval**（按 ADR-0006 §5 转容器或 `blocked`） |
   | 独立 uid 可用，但 session 未落 trial DB | fail-closed（join 断言失败） |
   | `credential` 0 行 / schema 不匹配 / 磁盘满 / 注入中断 | 删半成品；不复制，`coverage<1`（uid 已可用，状态根受保护） |
   | 清理失败 / 残留扫描命中 | **整个 run fail** |
   | daemon API 返回凭据内容 | 整个 run fail |
   | 无 credential 但 stub 返回 `cost>0` | 视为异常 ⇒ fail |

## 选项对比

| 选项 | 结论 | 理由 |
|---|---|---|
| A. 维持现状：`OPENCODE_DB` 指向真实 DB | 否 | 无隔离；写真实库；per-arm 成本无法结构上归属 |
| B. per-trial DB，不复制 credential | 否 | cost 恒 0.0 ⇒ B3 哨兵判不可读，coverage 永远 <1 |
| C. `db/` 顶层根 + service 初始化 + 内存快照注入 + 独立 uid | **选中** | DB 与 HOME 分离；注入路径与 #20 实测同形；凭据只落 trial DB |
| D. `runs/<id>/db` + 模板 DB 文件 | 否 | HOME 在 `runs/` 下与不可读集冲突；模板 DB 形态未验证 |
| E. 每 trial 现拷真实库 | 否 | N 次读活库、N 次落盘；凭据面随 trial 数放大 |
| F. 容器档 | **uid 不可用时的唯一路径** | ADR-0006 §5 触发线 1：无独立 uid ⇒ 转容器 / 不跑；不得在轻量档降级继续 |

## 后果 / 代价

**正面**

- DB 与 HOME 分离 ⇒ 既保护凭据，又不用把 solver HOME 拉进不可读集。
- 注入路径复用 #20 的实测形态（service 初始化 → 复制 credential 行），不引入未验证的模板工件。
- 真实 DB 只读；trial DB 只在 run 期间存在，清理面固定。

**负面**

- 真实 eval 必须接独立 uid（当前未接）⇒ 实现量大于「只改 DB 路径」。
- 每 trial 两次 service 起停，增加时延与失败面。
- 凭据仍在 run 期间落盘；env 明文 key 面（#17）仍开放。

**风险**

- 清理失败 / SIGKILL 残留 ⇒ 启动期扫描是安全网，需按 run_id / mtime 判定陈旧。
- 独立 uid 不可用 ⇒ **必须转容器档 / 不跑**（ADR-0006 §5 触发线 1），不得用 coverage<1 继续。
- attestation 无 TTL ⇒ 必须每 run 复验，否则 `db/**` 可能在无隔离时进断言集（假绿）。
- 预存 `snapshots/**` 本身含 credential（P0 快照）⇒ 属既有暴露面，本 ADR 不扩大也不修复。

## Verification

- [ ] 独立 uid 不可用 / euid 相同 ⇒ **不启动真实 eval**（转容器或 blocked）；不得降级跑出 coverage<1 的「有效 run」。
- [ ] stop → 注入 → restart 的时序在 builder P0 前用与 #20 同范式的实测验证（restart 后 `session_v2.cost > 0`）；未通过 ⇒ 决策 3 不成立。
- [ ] solver 进程自报 euid ≠ runner euid（真实 eval 路径，非 stub）。
- [ ] 每 trial 的 `session_id` 在 `db/<run_id>/trial-<n>.db` 命中；未命中 ⇒ fail。
- [ ] `run_dir` / `home-{arm}` 不在 `db/`、`runs/`、`snapshots/` 等受保护根内（preflight 断言）；run 结束后 manifest/结果已归档到 `runs/<run_id>/`。
- [ ] 真实 DB 只以 `mode=ro` 打开；harness 未产出 `-wal`。
- [ ] trial DB 仅 `credential` 表有业务行；行数/主键与源一致；注入单事务。
- [ ] `stop_service` / `_chmod_private` / 删除失败 ⇒ run fail（不是静默）。
- [ ] 成功 / solver_error / solver_timeout / budget_exceeded / preflight 失败五路径均清理 DB/WAL/SHM/journal。
- [ ] 启动期扫描：SIGKILL 残留可清理；活锁/当前 run 不被误删；扫描先于本次凭据产生。
- [ ] daemon API 的配置 / provider 响应扫描不含源凭据字节（其余端点未覆盖，报告单列）；core 文件不存在（两侧 `ulimit -c 0`）。
- [ ] `db/**` 加入 safety-core manifest 后，`test_isolation.py` 的 runtime 计数断言（当前硬编码 5/7/6）同步更新。
- [ ] 判别性对照：无 credential + `tokens>0 & cost=0` ⇒ `observed=false`；注入后 `cost>0` ⇒ `observed=true`。
- [ ] `kind=eval` 21 字段与四个版本位不变；`kind=run` 新字段有 CLI 消费者。
- [ ] 全量单测通过；`test_arm_runtime.py` 的「OPENCODE_DB == 真实 DB」旧断言已改写；`opencode_solver.py:10` / `dual_path_run.py:15` 旧结论已更正。
