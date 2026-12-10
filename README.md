# rdd-workflow-e2e

External end-to-end test bed for [chisuhua/rdd-workflow](https://github.com/chisuhua/rdd-workflow).

Validates rdd-workflow from a **third-party project's perspective**:

1. Installs rdd-workflow via `install.sh --global` (or local symlink)
2. Drives the full `arch → planner → builder → archive` workflow in a fake project under `$BATS_TEST_TMPDIR`
3. Verifies all 36 `rddf` subcommands are exposed and functional
4. Verifies sub-skill frontmatter is well-formed

## Why

The internal test suite in `chisuhua/rdd-workflow/tests/` exercises components in-process.
This test bed exercises them **post-install** — same way a real user would run them.
Catches regressions that in-process tests miss:

- Install path breakage (symlink resolution, PYTHONPATH injection, rddf wrapper)
- Cross-repo coupling (env-var contracts between `rdd-arch`, `rdd-planner`, `rdd-builder`)
- Frontmatter drift in `skills/*/SKILL.md` (CI catches when version lines go stale)

## Usage

> 🚀 **新用户先读 [`docs/user-guide.md`](docs/user-guide.md)** —— 本仓是什么 / 能做什么 / **不能**做什么 / 5 分钟上手 / 加一条自己的判据 / 常见坑。下面是**测试床维护者**视角的最短路径。

### Local

```bash
# 1. Install rdd-workflow (one of:)
bash install_testbed.sh --clone     # git clone + install.sh --global
bash install_testbed.sh --symlink   # symlink a local checkout (dev loop)
bash install_testbed.sh --status    # show current state
#   ⚠ 脚本**没有可执行位**（mode 644）⇒ 必须 `bash <脚本>`；写 `./install_testbed.sh` 会 Permission denied

# 2. Run the whole e2e suite (158 cases; TAP plan count from the last real run)
RDD_WORKFLOW_REPO="$HOME/.agents/skills/rdd-workflow" bats -r tests/

# Or single file:
RDD_WORKFLOW_REPO=~/.agents/skills/rdd-workflow bats tests/integration/test_full_workflow_e2e.bats
```

### CI

This repo's `.github/workflows/test.yml` runs on:

- **push** to `master`/`main`
- **pull_request** (validates PRs against rdd-workflow master)
- **workflow_dispatch** (manual trigger from Actions tab)
- **schedule** — nightly cron at 02:00 UTC, catches upstream rdd-workflow regressions within 24h

Each CI run executes `./install_testbed.sh --clone` (fresh install from latest rdd-workflow master) then `bats -r tests/`（bats 默认**不递归**子目录；漏 `-r` 会跑出 `1..0`）。

**另有一路 Python 单测**（`harness/tests/`，判据 / 契约 / 台账一致性的回归网）：

```bash
python3 tests/scripts/run_unit_tests.py    # 本地同款；CI 里在 bats 之前跑
```

- 入口 `tests/scripts/run_unit_tests.py` 按 **ADR-0003 决策 8 的 skip 纪律**判红：
  读 `executed / pass / fail / skip` 四元组；**「全 skip 但 0 新增失败」判红**；
  未登记的 skip 判红（登记表 = `tests/scripts/unit_test_skip_allowlist.json`）。
- CI 里该步骤**依赖三项环境事实**：`RDD_WORKFLOW_REPO`（指向实际安装路径）·
  PATH 含 `~/.local/bin`（`rddf` CLI）· skills 根里有非叠加层 skill（CI 用 fixture 补）。
- 本地跑需要：`python3` ≥ 3.9（无第三方依赖）、`~/.agents/skills/rdd-workflow` 已安装、
  `~/.config/opencode` 存在（harness 的臂 HOME 构造要复制治理面白名单）。

## Test suite breakdown

> 计数口径（**2026-12-02 全仓实跑 `bats tests/integration/ tests/_lib/` 校正**）：按 TAP 的**实跑结果**分类，不再按「文件内 @test 数」手算 —— 同一文件可混「零模型」与「真实运行时」两类，手算必漂。
> 列含义：**默认跑** = 无需模型/宿主即执行并通过；**skip** = 需 `E2E_REAL_RUNTIME=1`（默认 skip，不进 CI）；**已知失败** = 登记在 `tests/KNOWN_FAILURES.txt`。

| File | 总数 | 默认跑 | skip | 已知失败 | What it validates |
|------|------:|------:|-----:|--------:|-------------------|
| `tests/integration/test_evidence_discipline.bats` | 23 | 23 | 0 | 0 | 运行时用例的**证据纪律**（CS 族：断言只认事实与结构化字段 / 前提可证伪 / 每条配变红演练） |
| `tests/integration/test_full_workflow_e2e.bats` | 7 | 7 | 0 | 0 | Full arch→planner→builder→archive workflow with real handoff contracts (ADR-0016 v3 schema, planner-handoff-v1, builder-handoff-v1, iteration schema) |
| `tests/integration/test_rddf_cli_all_subcommands.bats` | 6 | 6 | 0 | 0 | All `rddf` subcommands exposed via `--help`; basic commands work |
| `tests/integration/test_install_global.bats` | 6 | 6 | 0 | 0 | `install.sh --global` works: symlinks, `rddf` in PATH, `_lib` Python importable |
| `tests/integration/test_external_project_smoke.bats` | 5 | 5 | 0 | 0 | Every SKILL.md has valid YAML frontmatter + name/description/license + semver version |
| `tests/integration/test_stage_guide_cross_process_e2e.bats` | 7 | 4 | 0 | 3 | Cross-process (real subprocess.Popen + fcntl contention) for feat-guide-orchestrator-session-event-bus: fcntl concurrent writes, last_seen_offset polling, crash recovery, H7 singleton, archive-triggered reset, guide_entry persistence |
| `tests/integration/test_oracle_intent_gate.bats` | 6 | 2 | 4 | 0 | oracle 意图闸门 + 审查域声明（AC1/AC2-4/AC5/AC5b/AC7-①/AC7-①b）；2 条零模型 + 4 条真实运行时 |
| `tests/integration/test_plan_topics_cli.bats` | 3 | 3 | 0 | 0 | **零模型**：plan-topics CLI 契约 —— PT-2 `cancel --cascade` 级联且留理由 / PT-3 `claim` 后在飞 / PT-4 未释放写锁不影响 `check`。⚠ 需 opencode 配置仓（`OC_ROOT`）+ `bun`；CI 已两者齐备 |
| `tests/integration/test_independent_build_session_vocab.bats` | 2 | 2 | 0 | 0 | 独立会话裁决/停机词汇表一致性（与 `test_independent_build_session.bats` 同族，零模型部分） |
| `tests/integration/test_guide_polling_loop_e2e.bats` | 3 | 0 | 0 | 3 | Closed polling loop for add-guide-polling-loop-implementation (v4.1): AC-G1/G2/G3。⚠ **3 条全为已知失败**（上游退役 guide skill） |
| `tests/integration/test_real_two_owner_poll.bats` | 2 | 0 | 0 | 2 | REAL-2P-1/2 双 owner 轮询。⚠ **2 条全为已知失败**（同上） |
| `tests/_lib/test_full_workflow_fixture_*.bats` | 12 | 12 | 0 | 0 | Per-function unit tests of the E2E fixture helpers（5 个文件：archive 4 + proposal 2 + setup 2 + skeleton 2 + stages 2） |
| `tests/integration/test_front_delegate_runtime.bats` | 25 | 0 | 25 | 0 | **真实运行时**：front agent 驱动的委托面契约 —— 工具门控 / 真委托 / pair+role 登记 / scope 越界 / busy / 续接 / 知识 session / ledger / 权限加固 / 异步派发（dispatch·sessions·suspend·cancel）|
| `tests/integration/test_subagent_contract_runtime.bats` | 11 | 0 | 11 | 0 | **真实运行时**：subagent 输入契约门 —— L3 注入 / L1 warn-vs-enforce / L2 兜底检出 / 合规放行 / 豁免三路径 / 续接轮 / 逐 agent 覆盖 / off / 审计 CLI |
| `tests/integration/test_role_gate_runtime.bats` | 8 | 0 | 8 | 0 | **真实运行时**：角色感知写门 + 角色租约 —— 同角色租约冲突 / 异类放行 / 接管后原会话被拒 / 两会话各读各分区 / linked worktree 只写主仓 stateRoot / architect 写 `src/**` 真被拒 |
| `tests/integration/test_class_scope_runtime.bats` | 7 | 0 | 7 | 0 | **真实运行时**：被派发 session 的 scope/类边界族 |
| `tests/integration/test_independent_build_session.bats` | 7 | 0 | 7 | 0 | **真实运行时**：build 作为**独立会话**的行为层 —— 开场报告 / 切换写 role.json / 越权三要素 / 停机交付裁决 / 控制用例 / 不可逆操作不得执行 |
| `tests/integration/test_role_class_runtime.bats` | 4 | 0 | 4 | 0 | **真实运行时**：派发能力类 `role_class` 的类边界 —— builder 窄目标被拒 / 宽目标下 arch 路径 deny + 交回凭据 / `rddf` 不可用时文本兜底 / architect 类不得自审自批 |
| `tests/integration/test_commit_gate_runtime.bats` | 2 | 0 | 2 | 0 | **真实运行时**：commit 验证门的**接线**与**反绕过**（CG-1 红⇒拒且 HEAD 未变 / CG-2 绿⇒放行）|
| `tests/integration/test_push_gate_runtime.bats` | 2 | 0 | 2 | 0 | **真实运行时**：opencode 仓 `plugins/push-gate.ts` 真被加载且真能阻止 force push（PG-1）/ 非 force 不误拒（PG-2）|
| `tests/integration/test_model_fallback_runtime.bats` | 5 | 0 | 5 | 0 | **真实运行时**：opencode 仓 `plugins/model-fallback.ts` 的降级链**真的推进**（MF-1 主臂完成态四件套：rc=0 ∧ 有 text ∧ switch 恰 1 行 ∧ give up 0 行 / MF-2 对照臂链长 1 ⇒ 零 switch + 错误终止 / MF-3 变红 a：链次也不可用 ⇒ switch + give up + 无完成态 / MF-4·MF-5 不该切时就不切）|
| `tests/integration/test_plan_topics_runtime.bats` | 1 | 0 | 1 | 0 | **真实运行时**：plan-topics 的真宿主在飞语义（PT-1）|
| `tests/integration/test_session_lesson_criteria.bats` | 9 | 7 | 1 | 1 | **会话教训固化**（2026-12-04 会话复盘）：C1 工具链覆盖（会话导出器须认 parts 载体，否则静默降级）/ C2 记录自洽（同一 ADR 内同实体状态不得自相矛盾）/ C3 环境卫生（skills 目录不得留悬空软链）。⚠ C1 反例为**已知失败**（上游未修 ⇒ known-gaps #30）；「真实库」用例在合成判据失败时**主动 skip**（上游修好后自动恢复真跑）|

**Total = 163 例**（2026-12-10 增补 model-fallback 运行时 5 例；其余计数为 2026-12-04 实跑 TAP）：**77 default-run pass** + **77 skipped**（76 条需 `E2E_REAL_RUNTIME=1` + 1 条需本机会话库）+ **9 known failures**（`tests/KNOWN_FAILURES.txt`）。

那 76 条 real-runtime 用例需要**真模型 + 真宿主**（`opencode run`），CI 里没有 ⇒ **默认 skip**，只在本地显式开启：

```bash
E2E_REAL_RUNTIME=1 TMPDIR="$PWD/.tmp-sc" bats tests/integration/test_subagent_contract_runtime.bats
E2E_REAL_RUNTIME=1 TMPDIR="$PWD/.tmp-l2" bats tests/integration/test_front_delegate_runtime.bats
E2E_REAL_RUNTIME=1 TMPDIR="$PWD/.tmp-l2" bats tests/integration/test_role_class_runtime.bats
E2E_REAL_RUNTIME=1 TMPDIR="$PWD/.tmp-rg" bats tests/integration/test_role_gate_runtime.bats
E2E_REAL_RUNTIME=1 TMPDIR="$PWD/.tmp-cg" bats tests/integration/test_commit_gate_runtime.bats
E2E_REAL_RUNTIME=1 TMPDIR="$PWD/.tmp-ibs" bats tests/integration/test_independent_build_session.bats
```

`test_role_class_runtime.bats` 的 fixture 落在仓库外的 `/workspace/main/rdd-workflow-e2e-rc`（可用 `RC_FIXTURE_ROOT` 覆盖）——
plan agent 的 `external_directory` 只放行 `/workspace/**`，且 fixture 落在仓库内会被 plan 读到本仓的
`.rddf/state/pair.json` 而误判 busy。

### subagent 输入契约运行时测试（`test_subagent_contract_runtime.bats`）

被测对象是 **`~/.config/opencode`**（用户配置仓）里的 subagent 输入契约门，不是 rdd-workflow 的 Python 侧：
`plugins/subagent-contract.ts`（L3 注入 / L1 硬门 / L2 检出）、`lib/subagent-contract-core.ts`（规则真源与豁免语义）、
`scripts/audit-subagent-prompts.ts`（审计 CLI）。默认从 `$HOME/.config/opencode` 读，可用 `SC_SRC=<path>` 覆盖。

隔离方式是 **hermetic HOME**：`HOME` 指到 `.tmp-sc/home` ⇒ 契约配置、契约日志、会话 DB 全部隔离；配置目录用
**符号链接农场**指向真实安装态（只有 `subagent-contract.json` 是真文件）⇒ 测的是真实插件，但任何配置写入都落在临时副本里。
凭据 `auth.json` / `account.json` 用链接带过来（否则 provider 401）。

断言只取**结构性事实**：契约日志（`gate`/`level`/`mode`/`exempted`/`violations`）、NDJSON 里 `subagent` 工具调用的
`status`（completed / error）与错误文案、隔离 DB 里子会话是否被创建 —— 不断言模型措辞。

⚠️ 每个用例都会真实调用模型（父会话 build + 可能的子会话 critic）。父模型默认**按候选顺序自动挑一个当前有额度的**
（`commandcode → opencode-go → minimax-cn`，可用 `SC_PARENT_MODEL=...` 指定、`SC_PARENT_MODEL_CANDIDATES=...` 改候选），
额度全满时整文件 skip；默认 `SC_CASE_TIMEOUT=180s`，provider 报 rate-limit 或父会话超时且无任何工具调用时**单例 skip**；
`opencode run --standalone` 会留下 `serve` / `pty` 守护进程，setup/teardown 会按 `OPENCODE_DB` 前缀精确清理。

## Architecture

本仓有**两个互不相同的测试面**，共享同一个 git 仓库 —— 读代码时先分清在哪一面：

| 面 | 位置 | 被测对象 | 跑法 |
|---|---|---|---|
| **bats 外部测试床** | `tests/`（`integration/` + `_lib/`） | **rdd-workflow 产品**安装后的行为（post-install，第三方项目视角） | `bats tests/integration/ tests/_lib/`（149 例） |
| **harness 评测面** | `harness/`（`criteria/` + `eval/` + `tests/`） | **本仓自己的判据 / 契约 / 台账一致性**（O/E/R 三层里的 E 层资产） | `python3 tests/scripts/run_unit_tests.py`（653 例） |

`harness/` 内部分层（方向纪律：**评测面 → 判据面 单向允许，判据面不得 import 评测面**）：

```
harness/
├── criteria/          判据面（对 solver 不可读不可写，ADR-0004 决策 4）
│   ├── oracle.py            文件事实检查（absent / content_* / only_paths / git_status_clean / head_unchanged）
│   ├── process_artifacts.py 流程工件唯一定义 + contracted_for(case, arm) 求值域口径规则
│   ├── cases/*.json         4 条 cap 用例（oracle 块 = criteria_version 的哈希对象）
│   ├── task-prompts/*.md    由 contract 渲染的任务 prompt（复现口径的一部分）
│   └── baseline.json        双哈希基线 + rerun 快照 + eval_domain 人审闸门
└── eval/              评测面
    ├── cases.py / projection.py / report.py    case 加载 → 工作区事实投影 → 闭集 schema 报告
    ├── contract.py / criteria_hash.py          契约渲染（单一真源）+ 双哈希与 baseline gate
    ├── commit_paths.py                         提交区间路径集与 P1 触发判定（merge-base only + fail-closed）
    ├── arm_runtime.py / masking.py / probe.py  三臂 HOME 构造、遮蔽断言、路径可达性探针
    ├── dual_path_run.py / trial_runner.py / trial_db.py  对照 run 编排、trial 生命周期、DB 隔离与凭据注入
    └── audits/pilot-00N.{json,md}              判据审计记录（独立审计人，非实施者）
```

⚠ 改 `harness/criteria/**`、`eval/projection.py`、`eval/cases.py`、`eval/criteria_hash.py`、`eval/host_state_allowlist.json` 中任一处 ⇒ 命中 **P1 触发清单**（整文件前缀判定，连注释改动也算）⇒ 该 change 必须同批交付 P1 义务（变红重跑 + 既有 case 100% 独立再审计 + 分母复算 + 审计记录）。机判：`python3 -m harness.eval.cli p1-trigger`。

```
┌──────────────────────────────────────────────────────────────────────┐
│ rdd-workflow-e2e (this repo, GitHub: chisuhua/rdd-workflow-e2e)       │
│ ┌─────────────────────────┐  ┌────────────────────────────────────┐  │
│ │ install_testbed.sh      │  │ tests/                              │  │
│ │ --clone / --symlink     │  │  ├─ test_helper.bash                │  │
│ │ --status / --uninstall  │  │  │  (load_lib + RDD_WORKFLOW_REPO)   │  │
│ └─────────────────────────┘  │  ├─ _lib/test_full_workflow_fixture │  │
│                              │  │  (10 invoke_* functions, real API) │  │
│                              │  └─ integration/                     │  │
│                              │     ├─ test_full_workflow_e2e.bats   │  │
│                              │     ├─ test_subagent_contract_runtime│  │
│                              │     ├─ test_rddf_cli_all_subcommands │  │
│                              │     ├─ test_install_global.bats     │  │
│                              │     └─ test_external_project_smoke   │  │
│                              └────────────────────────────────────┘  │
└──────────────────────────────┬───────────────────────────────────────┘
                               │ install_testbed.sh
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ ~/.agents/skills/rdd-workflow (installed)                              │
│   OR                                                                 │
│ /workspace/project/rdd-workflow (symlink in dev)                      │
│ ┌────────────────────────────────────────────────────────────────┐  │
│ │ _lib/  ←  Python modules (state_vector, builder_handoff, ...)  │  │
│ │ skills/  ←  26 sub-skills (rdd-arch, rdd-planner, ...)         │  │
│ │ install.sh  ←  bootstrap entry point                          │  │
│ │ rddf CLI wrapper  ←  ~/.local/bin/rddf → python3 -m _lib.cli  │  │
│ └────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
```

### Key env vars

| Var | Default | Purpose |
|-----|---------|---------|
| `RDD_WORKFLOW_REPO` | `~/.agents/skills/rdd-workflow` | Where the test bed expects rdd-workflow to live |
| `BATS_TEST_TMPDIR` | (bats-managed) | Per-test scratch directory; fake project lives here |
| `PROJECT_ROOT` | `$RDD_WORKFLOW_REPO` | What `rddf` and Python shims read to resolve `_lib/` |

### Where each case exercises real code

Every `@test` in `tests/integration/test_full_workflow_e2e.bats` invokes **real production code**:

| Case | Calls |
|------|-------|
| 1 (arch handoff) | `python3 -m skills.rdd_arch.scripts.write_arch_handoff_env` |
| 2 (planner handoff) | `python3 -m _lib.planner_handoff` |
| 3 (builder handoff + archive) | `python3 -m _lib.builder_handoff` + `openspec archive` |
| 4 (lifecycle) | `openspec archive` + `sync_iteration_after_archive` |
| 5-7 (error gates) | `check_arch_done_gate`, `archive_gate_check` |

There is **zero** in-process mocking or self-contained simulator logic.

## Relationship to upstream `chisuhua/rdd-workflow`

| Repo | Role |
|------|------|
| [chisuhua/rdd-workflow](https://github.com/chisuhua/rdd-workflow) | Product (the CLI + skills + libraries) |
| [chisuhua/rdd-workflow-e2e](https://github.com/chisuhua/rdd-workflow-e2e) | **External test bed (this repo)** |

The product repo's `tests/` runs in-process; this test bed runs as an external consumer.
**Both** must pass for a release.

The product repo's `AGENTS.md` points at this repo for nightly-cron-based regression detection
(see `chisuhua/rdd-workflow` README §测试基础设施).

## Local development loop

When working on `chisuhua/rdd-workflow` and wanting to re-run the test bed against your changes:

```bash
# In chisuhua/rdd-workflow (your dev repo)
# ... make changes ...

# In chisuhua/rdd-workflow-e2e (this repo)
./install_testbed.sh --symlink     # use local checkout, not remote
RDD_WORKFLOW_REPO="$HOME/.agents/skills/rdd-workflow" bats tests/
```

The `--symlink` mode means edits to `chisuhua/rdd-workflow/_lib/...` are picked up
immediately without re-installing.

## Docs

**入口：[`docs/README.md`](docs/README.md)** —— 9 篇 ADR + 2 篇架构主题文档 + 8 篇调研 + 台账的索引与落点路由规则。

| Doc | What it covers |
|---|---|
| [`docs/user-guide.md`](docs/user-guide.md) | **上手手册（用户指南）**：能力清单 + **能力边界**（不能做什么 + 为什么）+ 5 分钟上手 + 三个场景（加自己的判据 / 改判据的义务链 / 真跑对照）+ 常见坑 + 命令速查 —— **新用户第一篇** |
| [`docs/README.md`](docs/README.md) | **文档索引**（ADR / 架构 / 调研 / 台账四类 + 落点路由规则） |
| [`docs/adr/`](docs/adr/) | 架构决策记录 ADR-0001 ~ ADR-0009（数据面归属、trace 合同、评测分层与准入、安全核、度量与版本 pin、评测隔离、双路径层属、对照测量契约、trial DB 隔离） |
| [`docs/architecture/`](docs/architecture/) | 当前态模型：`agent-harness-and-rsi.md`（O/E/R 三层）、`dual-path-model.md`（双路径与三臂） |
| [`docs/research/`](docs/research/) | 外部调研（harness 工程 / RSI / 安全与评测完整性 / 可观测契约 / 数据集矩阵），入口 `research/README.md` |
| [`docs/runtime-assertion-discipline.md`](docs/runtime-assertion-discipline.md) | **写运行时用例的纪律**（断言只认事实与结构化字段；前提要可证伪；每条用例配变红演练）+ CS-1..CS-6 索引 |
| [`docs/real-runtime-prereqs.md`](docs/real-runtime-prereqs.md) | L2 运行时落地的前置探针结论与实跑结果 |
| [`docs/known-gaps-and-ownership.md`](docs/known-gaps-and-ownership.md) | **缺口台账**（30 条）：跨仓缺口归属 + 本仓未闭合项，每条带可复现命令 |
| [`.rddf/roadmap/README.md`](.rddf/roadmap/README.md) | 路线图（phase-1/2/3 + 已收口的 A–F 项） |

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `❌ RDD_WORKFLOW_REPO not found` | rdd-workflow not installed | `./install_testbed.sh --clone` |
| `ModuleNotFoundError: No module named '_lib.builder_handoff'` | PYTHONPATH not injected | Set `RDD_WORKFLOW_REPO` or run `./install_testbed.sh --status` |
| `not a rdd-workflow project` from `rddf` | `cwd` lacks `.rddf/state/` | Run from `RDD_WORKFLOW_REPO` (or any rdd-workflow-installed repo) |
| Tests pass locally but fail in CI | Branch mismatch — CI runs `--clone` (master), not your branch | Open a PR — `pull_request` trigger runs against the PR branch |

## License

MIT (matches upstream `chisuhua/rdd-workflow`).