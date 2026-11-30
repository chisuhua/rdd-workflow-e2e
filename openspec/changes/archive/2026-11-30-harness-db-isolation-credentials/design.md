# 设计：eval 的 trial DB 隔离与 credential 注入

> **状态**：定稿（builder 角色撰写；**不改 ADR 决策** —— ADR-0009 是本设计的上游输入）。
> **上游**：`docs/adr/ADR-0009-eval-db-isolation-and-credential-copy.md`（oracle 2 轮 + critic 2 轮，BLOCKER 全闭）；
> `docs/adr/ADR-0001-harness-data-plane-and-ownership.md` 决策 2/4；`docs/adr/ADR-0006-evaluation-isolation-contract.md` §1.4。
> **P0 前置门**：`.rddf/reviews/p0-gate-db-injection-probe.md`（stop→inject→restart ⇒ `cost = 7.9302e-05 > 0`）。

## 1. 目标与边界

**目标**：eval 的每个 trial 用**自己的 service + 自己的 DB**（状态根新顶层 `db/<run_id>/`），真实 DB **只读**；
只在**独立 uid 隔离成立**时注入 `credential` 行（成本可读的开关）；任何退出路径都能证明凭据已清理。

**边界**：本 change 只做**机制与结构**（stub / 合成 DB，$0）；不改 `kind=eval` 21 字段与四个版本位；
不把 per-arm 成本塞进 eval manifest；不实现容器档；不解决 env 明文 key（known-gaps #17）。

## 2. 组件与职责

| 组件 | 职责 | 状态 |
|---|---|---|
| `harness/eval/trial_db.py`（新） | trial DB 根解析 / 路径唯一性 / 只读 credential 快照 / 单事务注入 / 清理顺序 / `.lock` 判活 / 残留字节扫描 / core·temp 约束 | 新增 |
| `harness/eval/arm_runtime.py` | `stop_service` 改**致命**（不吞异常）+ 新增「端口确已释放」校验；`_chmod_private` 失败致命 | 改 |
| `harness/eval/dual_path_run.py` | per-trial 编排（起→停→注入→起→跑→停→删）+ `TrialRecord` 增 3 字段 + fail-closed 分支 | 改 |
| `harness/eval/probe.py`（既有） | `collect_as_uid` 复用：solver uid 下探 `db/**` 不可读（自报 euid） | 复用 |
| `harness/eval/feasibility.py`（既有） | `read_attestation` 复用 + **每 run 复验**（无 TTL ⇒ 陈旧 attestation 不得放行） | 复用 + 改调用点 |
| `harness/safety-core.manifest` | 新增 `runtime:~/.local/share/rddf-harness/db/**` | 改 |
| `harness/eval/cli.py` | `--db-root`（默认状态根 `db/`）；trial 摘要打印 3 个新字段 | 改 |

## 3. 关键流程（每个 trial）

```
preflight（run 级）
  ├─ attestation 复验（feasibility.gate_open 三键全 true）
  ├─ 独立 uid 可用？ 否 ⇒ **不启动真实 eval**（ADR-0006 §5 转容器 / blocked）⇒ run 直接 blocked
  ├─ run_dir / home-{arm} 不在 db/ runs/ snapshots/ 等受保护根内？ 否 ⇒ fail
  └─ 残留扫描（先于本次凭据产生）：db/** + runs/** 的 *.db/-wal/-shm/-journal
       ├─ .lock 活锁（pid alive 且 owner 匹配）或 run_id == 本 run ⇒ 跳过
       └─ 其余陈旧目录 ⇒ 清理；清理失败 ⇒ **run fail**
credential 快照（run 级，一次）
  └─ 真实 DB `mode=ro` + 单一只读事务 ⇒ 内存快照（值不落日志）

每个 trial n：
  1. db_path = <db_root>/<run_id>/trial-<n>.db ；目录 0700、文件 0600（失败致命）
  2. 起 service（runner 身份，OPENCODE_DB=db_path）⇒ service 初始化 schema
  3. **stop service（致命）** ⇒ 校验端口已释放
  4. 单事务注入 credential 整表（失败 ⇒ 回滚 + 删半成品 + 本 trial fail-closed）
  5. **restart service** ⇒ 跑 solver
  6. join 断言：session_id ∈ trial DB 的 session_v2 ⇒ 未命中 ⇒ fail-closed
  7. **stop service（致命）** ⇒ 删 DB / -wal / -shm / -journal ⇒ 任一失败 ⇒ **整个 run fail**
```

## 4. 失败矩阵（fail-closed）

| 条件 | 行为 |
|---|---|
| 独立 uid 不可用 / euid 相同 | **不启动真实 eval**（ADR-0006 §5 转容器 / `blocked`）；不得降级跑 `coverage<1` 的「有效 run」 |
| attestation 陈旧 / 不全 true | 不放行 `db/**` ⇒ 隔离断言不成立 ⇒ run fail |
| credential 0 行 / schema 不匹配 / 磁盘满 / 注入中断 | 回滚 + 删半成品；不注入；`db_isolated=false`、`cost_source=none`、`coverage<1` |
| stop service 失败 / 端口仍在监听 | 致命 ⇒ 该 trial 失败，且**不删 DB**（daemon 可能仍持有句柄）⇒ run fail |
| 清理失败（DB / WAL / SHM / journal / temp） | **整个 run fail**（非零退出 + 明确问题），不继续下一 trial |
| 残留扫描命中凭据字节 | 清理或 fail；日志只记命中计数 |
| session 未落 trial DB（join 未命中） | fail-closed（隔离 DB 未被真正使用） |
| daemon API 返回凭据内容 | run fail（字节扫描命中即 fail） |

## 5. 不变量（实现与测试都必须守）

1. **真实 DB 只读**：只经 `mode=ro` URI 打开；不 `cp` 活库；不对活库做全文件哈希 / 行数断言。
2. **凭据值不外泄**：不写日志 / manifest / 报告（只记计数与布尔）；不进 trace。
3. **版本位冻结**：`kind=eval` 21 字段 + `manifest_version=2` + `SCHEMA_VERSION=2` + `TRACE_VERSION=2` 不动；新字段只在 `kind=run`。
4. **不降级**：无 uid ⇒ 不跑；注入失败 ⇒ `coverage<1` 且**不伪造**成本。
5. **清理必达**：五条退出路径（ok / solver_error / solver_timeout / budget_exceeded / preflight 失败）都要走清理；
   清理失败 ⇒ 硬中止。

## 6. 遗留（不在本 change）

- env 明文 key 面（known-gaps #17）：本 change 不扩大、不修复。
- `snapshots/**` 内既有 credential 暴露面：登记为已知边界，不处理。
- per-arm 成本进 eval manifest：结构前提由本 change 提供，字段另案。
- 容器档：仅在 uid 不可用时被触发，实现不在本 change。
