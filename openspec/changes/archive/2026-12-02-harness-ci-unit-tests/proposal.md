# harness-ci-unit-tests

**优先级**: P1

## Why

`harness/tests/` 的 **628 条**单测（判据实现 + 契约 + 台账一致性的回归网）**不在 CI**：
`.github/workflows/test.yml` 只跑 bats ⇒ 判据改坏、契约漂移、版本位被动，**PR 上不会变红**。

两个具体拦路点（都已在 planner-handoff 登记）：

1. **8 处硬编码 `/tmp/opencode`**（`test_arm_runtime` 5 · `test_cli_masking` 1 · `test_dual_path_run` 1 ·
   `test_trial_db` 1）⇒ 该目录在 CI（及任何无此目录的环境）**不存在** ⇒
   `tempfile.mkdtemp(dir=…)` / `TemporaryDirectory(dir=…)` 直接抛错 ⇒ 单测**跑不起来**。
2. **skip 未接四元组**（ADR-0003 决策 8）：`test_probe` 的 sudo 依赖用例在无 passwordless sudo 的环境
   **skip** ⇒ 一个「**全 skip 但 0 新增失败**」的运行会**看起来是绿的** ⇒ CI 绿灯可能是假的。

⇒ 本 change 的诉求：**让 CI 真跑这 628 条**，且**绿灯必须是真的**。

## What Changes

**In Scope**:

- `harness/tests/_tmp.py`（新）：临时根**单一真源** —— 默认 `/tmp/opencode`、
  可由 `HARNESS_TEST_TMP` 覆盖、**并确保存在**（CI 无此目录 ⇒ 本模块创建）。
- `harness/tests/_env.py`（新）：**自足**的 solver env（哑值凭据）—— 单测**不得**依赖
  本机凭据（否则 CI 上 `solver_env` 抛 `SystemExit` ⇒ **整个测试进程退出**，不是「一条红」）。
- 4 个测试文件的 **8 处** `/tmp/opencode` 硬编码 ⇒ 改用该 helper（**清零硬编码**）。
- `tests/scripts/run_unit_tests.py`（新）：CI 入口 —— 跑 `harness/tests` +
  按 **ADR-0003 决策 8 的 skip 纪律**判红（读 `executed / pass / fail / skip` 四元组）。
- `tests/scripts/unit_test_skip_allowlist.json`（新）：**可跳过用例的显式登记**
  （哪条 + 什么条件下跳过 + 为什么）⇒ 未登记的 skip ⇒ 判红。
- `harness/tests/test_probe.py`：skip 条件**补全**（passwordless sudo **且** `setpriv` **且**
  系统 python3 三者齐备才算前置满足）⇒ 缺任一项 ⇒ 跳过（**不计 pass**），不再因缺依赖而**报错**。
- `harness/eval/arm_runtime.py`：`RDD_WORKFLOW_REPO` **可由环境变量覆盖**（**默认值逐字不变**
  ⇒ 本机行为零变化）—— CI 里 rdd-workflow 装在**临时克隆路径** ⇒ 写死本机路径会让
  叠加层判定（`is_overlay`）**全部失效** ⇒ 遮蔽断言**假绿**。
- `harness/tests/test_arm_runtime.py`：新增**防空转**守卫（skills 根里有 rdd-* 条目却全判
  非叠加层 ⇒ 仓根指错 ⇒ 判红）；新增**关系式**断言（各臂非叠加层集合逐项相同）。
- `.github/workflows/test.yml`：新增「跑 harness 单测」步骤 + 固定 python 版本 +
  **三项 CI 事实接线**（`RDD_WORKFLOW_REPO` / PATH 含 `~/.local/bin` / 非叠加层 skill fixture）。
- `harness/tests/test_ci_gate.py`（新）：gate 自身的单测（含 ADR-0003 决策 8 要求的
  「构造一个『全 skip』运行，gate 必须判红」）。

**Out of Scope**:

- **不改**任何判据语义 / 报告 schema / 版本位（`harness/criteria/**`、`harness/eval/report.py`、
  `harness/metrics.py`、`harness/trace.py` 不动）；⚠ `harness/eval/arm_runtime.py` 的
  **一行**环境变量覆盖是**环境适配**（默认值不变 ⇒ 本机行为零变化），不是判据口径变更；
- **不删**任何 skip（sudo 依赖的两个用例在无 sudo 环境**仍应跳过**，只是被登记 + 计数）；
- **不接** bats 套件与单测的合并报告（bats 已有 `report_regression.sh`）；
- **不做**「把 bats 失败也纳入四元组」（bats 有自己的 `KNOWN_FAILURES.txt` 口径）；
- **不改** bats 步骤的环境接线（bats 已有自己的 `RDD_WORKFLOW_REPO` 导出）。

## Acceptance

- [ ] **AC-1 CI 真跑单测**：`.github/workflows/test.yml` 新增步骤执行
      `python3 tests/scripts/run_unit_tests.py`；本地实跑该脚本 ⇒ 退出码 0 且四元组 JSON 可见。
- [ ] **AC-2 临时根去硬编码**：`harness/tests/**` 中 **零**处字面量 `/tmp/opencode`
      （`grep` 证）；临时根统一走 `harness/tests/_tmp.py::tmp_root()`（默认 `/tmp/opencode`，
      可由 `HARNESS_TEST_TMP` 覆盖，**调用即创建**）。
- [ ] **AC-3 无临时根也能跑**：把 `HARNESS_TEST_TMP` 指向一个**不存在**的路径 ⇒ 单测仍全绿
      （helper 负责创建）—— 这正是 CI 的形态。
- [ ] **AC-4 四元组输出**：runner 输出 JSON 四元组 `{executed, pass, fail, skip}`；
      `executed = pass + fail + skip`（**可复算**）。
- [ ] **AC-5 「全 skip 但 0 新增失败」判红**：`executed == 0` ⇒ gate 判红（ADR-0003 决策 8 的明文要求）。
- [ ] **AC-6 未登记的 skip 判红**：出现不在登记里的 skip ⇒ 判红；
      **已登记但条件在当前环境不成立** ⇒ 同样判红（防止「登记了就不管」）。
- [ ] **AC-7 登记项条件成立时允许跳过**：登记的 4 条（root 依赖 2 条 + sudo 依赖 2 条）
      在对应环境下跳过 ⇒ **不判红**（gate 只惩罚**超出基线**的 skip）。
- [ ] **AC-8 gate 是纯函数且有单测**：`evaluate_gate(...)` 为纯函数；
      `harness/tests/test_ci_gate.py` 覆盖「正常 / 有失败 / 全 skip / 未登记 skip /
      条件不成立的 skip / 条件成立的 skip」六种形态。
- [ ] **AC-9 e2e 证据**：runner 对一个**只含 always-skip 用例**的临时套件 ⇒ **退出码 1**；
      对一个**只含通过用例**的临时套件 ⇒ **退出码 0**（真跑，不是纯函数自证）。
- [ ] **AC-10 probe skip 条件补全**：`test_probe` 的集成层仅在
      **passwordless sudo + `setpriv` + 系统 python3**三者齐备时才运行；缺任一项 ⇒
      **skip**（不是 error）；理由写入 skip 文本（可从 CI 日志看出为何跳过）。
- [ ] **AC-11 版本位不动**：`METRICS_VERSION` / `SCHEMA_VERSION` / `TRACE_VERSION` /
      `manifest_version` 四处逐字不变；`harness/criteria/**` 与 `harness/eval/**` **零改动**。
- [ ] **AC-12 全量回归**：本地 `python3 -m unittest discover -s harness/tests -t .` ⇒ **0 失败**
      （用例数 ≥ 628 + 本 change 新增）。
- [ ] **AC-13 遗留清扫**：本 change 触及的文件内 **TODO / FIXME / XXX / HACK = 0**、
      注释掉的代码 = 0、临时调试日志 = 0；**不新增**被 skip 的测试。
- [ ] **AC-14 台账**：`README.md` 的「CI」段补 Python 单测入口 + skip 纪律 + 三项环境事实；
      roadmap 的 E 项更新为归档状态（known-gaps 是**跨仓**缺口台账 ⇒ 本条属本仓自身，不入该表）。
- [ ] **AC-15 单测自足（CI 可跑的前提）**：单测**不依赖**本机凭据
      （`MINIMAX_API_KEY` / `OPENCODE_GO_KEY`）⇒ `solver_env` 的 `SystemExit` 不会在 CI 上
      **终止整个测试进程**；`RDD_WORKFLOW_REPO` 可由环境变量覆盖（默认值不变）。
- [ ] **AC-16 CI 环境仿真全绿**：用**模拟 CI 的 HOME**（只有 rdd-workflow 技能 + 一个非叠加层
      fixture + `RDD_WORKFLOW_REPO` 指向临时克隆路径 + PATH 含 `~/.local/bin` + **无凭据**）
      跑 runner ⇒ **0 失败**（⇒ 真 CI 的环境事实已被覆盖）。

## Capabilities

- 判据 / 契约 / 台账一致性的回归从「只在本地生效」变为「**每个 PR 都跑**」。
- CI 绿灯**不可假绿**：skip 受**显式登记 + 条件核验 + 四元组**约束（ADR-0003 决策 8）。

## Impact

- **CI 成本**：新增约 25–30 秒（本地 628 条 ≈ 21s；CI 机器略慢）。
- **风险**：CI 环境若缺 `setpriv` / sudo ⇒ 那 2 条会 skip ⇒ **被登记 ⇒ 不判红**（不制造假红）。
- **不变**：判据语义、报告 schema、版本位、bats 套件行为均不变。
