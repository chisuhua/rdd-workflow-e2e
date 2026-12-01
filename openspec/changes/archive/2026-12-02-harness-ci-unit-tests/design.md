# 设计说明 —— `harness-ci-unit-tests`

> 规范依据 = **ADR-0003 决策 8**（skip 纪律：gate 必须读 `executed / pass / fail / skip` 四元组；
> `skip` 总数超过基线即判红；**不允许「全 skip 但 0 新增失败」通过**）。
> 本 change **不改任何 ADR 决策**，只落地其运行侧。

## 1. 做什么 / 不做什么

**做**：CI 真跑 `harness/tests`；临时根去硬编码；skip 四元组纪律（**登记 + 条件核验**）；
probe 的 skip 条件补全（缺依赖 ⇒ skip 而非 error）。

**不做**：判据语义 / 报告 schema / 版本位；删 skip；bats 与单测的合并报告。

## 2. 临时根：为什么是「helper + 环境变量」而不是「CI 里 mkdir」

| 方案 | 问题 |
|---|---|
| CI 步骤里 `mkdir -p /tmp/opencode` | 治标：硬编码仍在；换环境（只读根 / 沙箱）依旧炸 |
| 测试里直接用 `tempfile.mkdtemp()`（系统 temp） | 违反本机约定（`/tmp/opencode` 是约定的 scratch 根）；且系统 temp 可能被清理 |
| **helper（默认 `/tmp/opencode` + `HARNESS_TEST_TMP` 覆盖 + 调用即创建）** | ✅ 单一真源 + 环境可换 + **不存在也不会炸** |

⇒ `harness/tests/_tmp.py::tmp_root()` 是**唯一**入口；测试文件**零**字面量 `/tmp/opencode`。

## 3. skip 纪律：为什么是「登记 + 条件核验」而不是「一个数字基线」

ADR 的原话是「`skip` 总数超过基线即判红」—— 但**基线依赖环境**：

| 环境 | 合法 skip 数 | 原因 |
|---|---|---|
| 非 root + 有 sudo | **0** | 两类条件都不成立 ⇒ 不该有任何 skip |
| 非 root + 无 sudo | **2** | sudo 依赖的集成层 2 条 |
| root（+有/无 sudo） | **2 或 4** | root 依赖的 2 条也跳过 |

⇒ 写死一个数字会**两头出错**（要么在 CI 假红，要么在本地放过真实 skip）。
⇒ 改为**显式登记**：每条可跳过用例登记「用例 id + 触发条件 + 原因」；gate 按**当前环境**
判定哪些登记项**允许**跳过 ⇒

| 情形 | 判定 |
|---|---|
| skip 的用例**未登记** | 🔴 判红 |
| 登记了、但**条件在当前环境不成立**（却跳过了） | 🔴 判红（防「登记了就不管」） |
| 登记了、且**条件成立** | 🟢 放行（计入基线） |
| `executed == 0`（全 skip） | 🔴 判红（ADR 明文） |
| `fail > 0` | 🔴 判红 |

⇒ **新增一条可跳过用例 ⇒ 必须先在登记里写明条件与理由**，否则 CI 变红 ⇒ 纪律可见、可审。

## 4. probe 的 skip 条件为何要补全

`test_probe` 的集成层实际依赖三样外部件：`sudo`（免密）、`setpriv`、`/usr/bin/python3`
（探针在独立 uid 下用**系统** python；venv 里的 nobody 读不到）。原实现**只**检查 sudo ⇒

- 环境有 sudo 但**无 setpriv** ⇒ `subprocess` 抛 `FileNotFoundError` ⇒ **error**（红），而真实原因是「前置不满足」；
- 环境无 sudo ⇒ 正常 skip（但**未登记** ⇒ 按新纪律会被判红 ⇒ 必须登记）。

⇒ 条件补全为「三者齐备」；缺任一项 ⇒ **skip**（不计 pass），并在 skip 文本里写明缺哪一件。

## 5. CI 形态

```yaml
- uses: actions/setup-python@v5      # 固定 3.12（本地开发/验证的版本）
  with: { python-version: "3.12" }
- name: "Fixture: non-overlay skill (harness unit tests)"
  run: mkdir -p "$HOME/.agents/skills/cmake" && ...   # 非叠加层 fixture
- name: Run harness unit tests (skip discipline)
  run: |
    export RDD_WORKFLOW_REPO=$(readlink -f "$HOME/.agents/skills/rdd-workflow")
    export PATH="$HOME/.local/bin:$PATH"
    python3 tests/scripts/run_unit_tests.py
```

⚠ 版本固定的理由：本地验证环境是 3.12；runner 默认的 3.10 **未经验证** ⇒ 固定到已验证版本，
避免「CI 因解释器差异红」这种与判据无关的噪声。

### 5.1 三项**环境事实**接线（缺一 ⇒ CI 必红）

| # | 事实 | 缺了会怎样 | 接线方式 |
|---|---|---|---|
| ① | `RDD_WORKFLOW_REPO` = **实际安装路径** | 写死 `/workspace/main/rdd-workflow` ⇒ CI 的临时克隆路径不在仓根下 ⇒ `is_overlay` **全判 False** ⇒ 叠加层分类失效 ⇒ **遮蔽断言假绿** | 步骤内 `export RDD_WORKFLOW_REPO=$(readlink -f …)`（与 bats 步骤同口径） |
| ② | PATH 含 `~/.local/bin`（`rddf` CLI 在那） | 启用臂 W2 的遮蔽断言要求「PATH 上有 rddf」⇒ 缺 ⇒ 判红 | 步骤内 `export PATH="$HOME/.local/bin:$PATH"`（GH runner 默认 PATH **不含**它） |
| ③ | skills 根里有**非叠加层** skill | 单测断言「存在非叠加层 skill」无事实基础 ⇒ 判红 | fixture：建一个**普通目录** skill（非软链 ⇒ 非叠加层） |

⇒ ①③ 是**环境适配**（不造事实：① 是指对真实安装位置，③ 是补 opencode 内置 skill 在 CI 上的缺位）。

### 5.2 单测必须**自足**（否则 CI 不是「一条红」而是「全灭」）

`arm_runtime.solver_env` 在凭据全空时抛 **`SystemExit`** ⇒ `SystemExit` **不被 unittest 捕获**
⇒ 若单测靠环境里的真实凭据，CI 上会**整个测试进程退出**（看起来像「套件没跑」）。

⇒ 单测一律传 `harness/tests/_env.py::dummy_base_env()`（哑值凭据）⇒ 自足。

## 6. 残余风险登记

| # | 风险 | 处置 |
|---|---|---|
| R1 | CI 无 `setpriv` / sudo ⇒ 那 2 条 skip | 登记 + 条件核验 ⇒ **不判红**（不制造假红）；但 ⇒ CI 的**覆盖**少于本地 ⇒ 四元组如实打印（skip 数可见） |
| R2 | 登记表与实际用例**脱钩**（用例改名 / 删除） | gate 只在**发生 skip** 时核对 ⇒ 登记项失效不会报错；但「登记了却从不 skip」也不报错 ⇒ 登记表由评审把关；另加一条单测断言「登记的用例 id **真实存在**」⇒ 死登记会被发现 |
| R3 | 四元组的 `pass` 由减法得出 | `executed = pass + fail + skip` 的恒等式在 runner 内**断言**（不一致 ⇒ 判红） |
| R4 | 仍有单测依赖**真实环境**（`~/.config/opencode` 的治理面白名单、真实 skills 根） | CI 已提供这两者（克隆配置仓 + 装 rdd-workflow）⇒ 依赖是**被满足的**而非被绕过的；⚠ 仓根指错 ⇒ 由新增的**防空转守卫**判红 |
