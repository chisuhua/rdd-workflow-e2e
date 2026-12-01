---
优先级: P1
来源: "planner-handoff next_sprint_candidates（harness-ci-unit-tests）+ ADR-0003 决策 8（skip 纪律）+ known-gaps 台账「CI 未跑 harness/tests」"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-12-02 归档）"
---

**优先级**: P1 | **来源**: planner-handoff · ADR-0003 决策 8 · 回归网缺口
**阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/adr/ADR-0003-eval-tiers-and-oracle-admission.md` 决策 8（skip 纪律：gate 读 `executed/pass/fail/skip` 四元组；`skip` 超过基线即判红；**不允许「全 skip 但 0 新增失败」通过**）
**归档**: ✅ 2026-12-02 —— `openspec/changes/archive/2026-12-02-harness-ci-unit-tests/`（16 条 AC 全通过；642 单测全绿；CI 环境仿真全绿）

## Why

`harness/tests/` 的单测（判据实现 + 契约 + 台账一致性的回归网）**不在 CI** ⇒ 判据改坏、
契约漂移、版本位被动，**PR 上不会变红**。

接 CI 时暴露了 5 个**既有隐患**（不接 CI 就永远不暴露）：

| # | 隐患 | 后果 |
|---|---|---|
| F1 | 单测依赖**本机凭据** | `solver_env` 抛 `SystemExit` ⇒ CI 上**整个测试进程退出**（不是「一条红」） |
| F2 | `RDD_WORKFLOW_REPO` **硬编码**本机路径 | CI 的临时克隆路径不在仓根下 ⇒ `is_overlay` 全判 False ⇒ 遮蔽断言**假绿** |
| F3 | 启用臂 W2 要求「PATH 上有 rddf」 | GH runner 默认 PATH 不含 `~/.local/bin` ⇒ 必红 |
| F4 | CI 无 opencode 内置 skill | 「存在非叠加层 skill」的断言无事实基础 ⇒ 必红 |
| F5 | 8 处硬编码 `/tmp/opencode` | CI 无该目录 ⇒ `mkdtemp(dir=…)` 直接抛错 |

## What Changes

- `harness/tests/_tmp.py`（新）：临时根**单一真源**（默认 `/tmp/opencode` + `HARNESS_TEST_TMP`
  覆盖 + 调用即创建）⇒ 清零 8 处硬编码。
- `harness/tests/_env.py`（新）：**自足**的 solver env（哑值凭据）⇒ 单测不依赖本机密钥。
- `tests/scripts/run_unit_tests.py`（新）：CI 入口 + **ADR-0003 决策 8 的 skip 纪律**
  （四元组 + `executed == 0` / `pass == 0` 判红 + 未登记 skip 判红）。
- `tests/scripts/unit_test_skip_allowlist.json`（新）：可跳过用例的**显式登记**
  （用例 id + 触发条件 + 理由）⇒ 未登记或条件不成立的 skip ⇒ 判红。
- `harness/tests/test_probe.py`：skip 条件补全（sudo + `setpriv` + 系统 python3）。
- `harness/eval/arm_runtime.py`：`RDD_WORKFLOW_REPO` 可由环境变量覆盖（**默认值不变**）。
- `harness/tests/test_arm_runtime.py`：防空转守卫 + 各臂非叠加层集合的关系式断言。
- `.github/workflows/test.yml`：单测步骤（python 3.12）+ 三项环境事实接线
  （`RDD_WORKFLOW_REPO` / PATH 含 `~/.local/bin` / 非叠加层 skill fixture）+ 步骤顺序
  （必须在「克隆 opencode 配置仓」**之后**）。
- `harness/tests/test_ci_gate.py`（新）：gate 自身的单测（含「全 skip ⇒ 判红」的 e2e）。

## Acceptance

- [x] AC-1…AC-16（16 条）逐条通过 —— 详见 `.rddf/reviews/harness-ci-unit-tests-verify.md`
      （验收 16/16 PASS；642 单测全绿；**CI 环境仿真**全绿）。

## Capabilities

- 判据 / 契约 / 台账一致性的回归从「只在本地生效」变为「**每个 PR 都跑**」。
- CI 绿灯**不可假绿**：skip 受**显式登记 + 条件核验 + 四元组**约束。

## Impact

- CI 成本：新增约 25–30 秒（单测步骤排在 bats **之前** ⇒ 快速反馈）。
- **不变**：判据语义、报告 schema、版本位、bats 套件行为。
- **已知边界**（不得宣称「CI 覆盖 = 全部判据」）：① bats 与单测是两族，失败不在同一四元组；
  ② 首次**真** CI 运行尚未发生（本报告的 CI 证据 = 环境仿真 + 工作流静态解析）；
  ③ 仍有单测依赖真实环境（`~/.config/opencode`、真实 skills 根）⇒ CI 已提供，非绕过。
