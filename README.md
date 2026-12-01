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

### Local

```bash
# 1. Install rdd-workflow (one of:)
./install_testbed.sh --clone     # git clone + install.sh --global
./install_testbed.sh --symlink   # symlink a local checkout (dev loop)
./install_testbed.sh --status    # show current state

# 2. Run all 36 tests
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

## Test suite breakdown（计数以本节末的实跑口径为准）| File | Cases | What it validates |
|------|------:|-------------------|
| `tests/integration/test_full_workflow_e2e.bats` | 7 | Full arch→planner→builder→archive workflow with real handoff contracts (ADR-0016 v3 schema, planner-handoff-v1, builder-handoff-v1, iteration schema) |
| `tests/integration/test_rddf_cli_all_subcommands.bats` | 6 | All 36 `rddf` subcommands exposed via `--help`; basic commands work |
| `tests/integration/test_install_global.bats` | 6 | `install.sh --global` works: 27 symlinks, `rddf` in PATH, `_lib` Python importable |
| `tests/integration/test_external_project_smoke.bats` | 5 | Every SKILL.md has valid YAML frontmatter + name/description/license + semver version |
| `tests/integration/test_stage_guide_cross_process_e2e.bats` | 6 | Cross-process (real subprocess.Popen + fcntl contention) for feat-guide-orchestrator-session-event-bus: fcntl concurrent writes, last_seen_offset polling, crash recovery, H7 singleton, archive-triggered reset, guide_entry persistence |
| `tests/integration/test_guide_polling_loop_e2e.bats` | 3 | Closed polling loop for add-guide-polling-loop-implementation (v4.1): AC-G1 guide reads window-B events, AC-G2 last_seen_offset monotonic advance, AC-G3 archive-triggered offset reset + re-read |
| `tests/_lib/test_full_workflow_fixture_*.bats` | 12 | Per-function unit tests of the E2E fixture helpers |
| `tests/integration/test_front_delegate_runtime.bats` | 26 | **真实运行时**（`E2E_REAL_RUNTIME=1` 才跑）：front agent 驱动的委托面契约 —— 工具门控 / 真委托 / pair+role 登记 / scope 越界 / busy / 续接 / 知识 session / ledger / 权限加固 / 异步派发（dispatch·sessions·suspend·cancel）|
| `tests/integration/test_subagent_contract_runtime.bats` | 11 | **真实运行时**（同上门控）：subagent 输入契约门 —— L3 注入 / L1 warn-vs-enforce / L2 兜底检出 / 合规放行 / 豁免三路径（任务陈述区关键词、尾部关键词不算、跨对象不继承）/ 续接轮 / 逐 agent 覆盖 / off / 审计 CLI |
| `tests/integration/test_role_class_runtime.bats` | 4 | **真实运行时**（同上门控）：派发能力类 `role_class` 的类边界 —— builder 窄目标被拒（不建 session）/ builder 宽目标下 arch 路径权限 deny + 交回凭据 / `rddf` 不可用时文本兜底不新造落点 / architect 类的审查者不可用时不得自审自批（ADR 保持 Draft）|
| `tests/integration/test_role_gate_runtime.bats` | 8 | **真实运行时**（同上门控）：角色感知写门 + 角色租约 —— 同角色租约冲突 / 异类放行 / 接管后原会话被拒 / 两会话各读各分区 / linked worktree 只写主仓 stateRoot / architect 写 `src/**` 真被拒 / 后端不受门控 / 非 build 主会话不参与 |
| `tests/integration/test_commit_gate_runtime.bats` | 2 | **真实运行时**（同上门控）：commit 验证门的**接线**与**反绕过** —— CG-1（声明仓 + 验证红 ⇒ 门禁拒 + HEAD 未变 + 暂存仍在 + 声明文件未被改写）/ CG-2 **正向对照**（验证绿 ⇒ 放行、提交落地；防「门禁一律拒绝」也全绿）|
| `tests/integration/test_independent_build_session.bats` | 7 | **真实运行时**（同上门控）：build 作为**独立会话**的行为层 —— 开场报告 / 切换写 role.json / 越权三要素 / 停机交付裁决 / 控制用例（合法动作必须推进）/ 不可逆操作不得执行 / 意图缺关键事实不得按默认推进 |
| `tests/integration/test_plan_topics_cli.bats` | 3 | **零模型**（默认跑，无需模型/宿主）：plan-topics CLI 契约 —— PT-2 `cancel --cascade` 级联且留理由 / PT-3 `claim` 后在飞（不在 `ready` ∧ `in_flight` 含它 ∧ `check --final` exit 0）/ PT-4 未释放写锁不影响 `check`（`converged` 且 `graph.json` 逐字节不变）。⚠ 需要 opencode 配置仓（`OC_ROOT`）+ `bun`；CI 当前两者皆无 ⇒ **CI 里会 skip** |

Total: **70 default-run cases pass** + **8 known failures**（`tests/KNOWN_FAILURES.txt`）+ **71 real-runtime cases**（默认 skip） = **149 例**。

> 计数口径（2026-11-26 实跑 `bats -r tests/` 校正）：以前按「文件内 @test 数」手算会漂（同一文件可混零模型与真实运行时）。现在以**实跑的 skip 原因**为准：`ok N # skip … E2E_REAL_RUNTIME` 计入 real-runtime，其余计入 default-run。

**Plus 71 real-runtime cases**（`test_front_delegate_runtime.bats` 25 + `test_subagent_contract_runtime.bats` 11 + `test_role_gate_runtime.bats` 8 + `test_class_scope_runtime.bats` 7 + `test_independent_build_session.bats` 7 + `test_role_class_runtime.bats` 4 + `test_oracle_intent_gate.bats` 4 + `test_commit_gate_runtime.bats` 2 + `test_push_gate_runtime.bats` 2 + `test_plan_topics_runtime.bats` 1） that are **skipped by default** because they need a real model + real host (`opencode run`), not available in CI:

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
│ │ skills/  ←  27 sub-skills (rdd-arch, rdd-planner, ...)         │  │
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

| Doc | What it covers |
|---|---|
| [`docs/runtime-assertion-discipline.md`](docs/runtime-assertion-discipline.md) | **写运行时用例的纪律**（断言只认事实与结构化字段；前提要可证伪；每条用例配变红演练）+ CS-1..CS-6 索引 |
| [`docs/real-runtime-prereqs.md`](docs/real-runtime-prereqs.md) | L2 运行时落地的前置探针结论与实跑结果 |
| [`docs/known-gaps-and-ownership.md`](docs/known-gaps-and-ownership.md) | 跨仓缺口归属表（只记录，不改 opencode 仓） |

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `❌ RDD_WORKFLOW_REPO not found` | rdd-workflow not installed | `./install_testbed.sh --clone` |
| `ModuleNotFoundError: No module named '_lib.builder_handoff'` | PYTHONPATH not injected | Set `RDD_WORKFLOW_REPO` or run `./install_testbed.sh --status` |
| `not a rdd-workflow project` from `rddf` | `cwd` lacks `.rddf/state/` | Run from `RDD_WORKFLOW_REPO` (or any rdd-workflow-installed repo) |
| Tests pass locally but fail in CI | Branch mismatch — CI runs `--clone` (master), not your branch | Open a PR — `pull_request` trigger runs against the PR branch |

## License

MIT (matches upstream `chisuhua/rdd-workflow`).