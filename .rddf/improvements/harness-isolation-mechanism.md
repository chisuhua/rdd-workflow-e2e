---
优先级: P1
来源: "ADR-0006 §1.4（机制前置闸门 / 作用范围扩展）+ §5 判定 memo 的条件式结论（`.rddf/reviews/adr-0006-isolation-verdict.md` §3 的硬门 (i)(ii)）+ 用户 2026-11-27 裁决「可以扩作用范围」+ ADR-0003 决策 3 / ADR-0008 决策 6（每 trial 干净环境）"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-11-29 归档）"
---

**优先级**: P1 | **来源**: ADR-0006（§1.4 机制前置 / §5 memo 硬门）+ ADR-0003 决策 3 + ADR-0008 决策 6
**阶段**: phase-2 | **分类**: harness | **类型**: feature

## Why

`harness-dual-path-run`（第 6 段）**不得开工**，因为它的三条开工硬门有两条未满足
（memo `.rddf/reviews/adr-0006-isolation-verdict.md` §3 的条件式结论）：

| 硬门 | 内容 | 现状 |
|---|---|---|
| (i) | ② 的**补足机制已实现**（= 补足路径 (a)：轻量档机制的作用范围扩展）+ 探针断言集**显式含** `arms/**` 与 `path-config.yaml`（且 `arms/` 不可写） | 断言集 ✅（`harness-isolation-samesource` 的闸门恰为这两条）；**补足机制 ❌** |
| (ii) | ⑤ 的**每 trial 前存在性断言**（`.rddf/state/**` 不存在 + 四类遮蔽对象按臂条件化） | ❌ 未实现 |
| (iii) | ① 的**五项**断言齐备（含 `PYTHONPATH` / `RDD_WORKFLOW_REPO` 未注入） | ✅（`masking.py` 已有；本 change 只核验） |

而用户 **2026-11-27 已裁决「可以扩作用范围」**（memo `:112`：补足路径 (a) = 把轻量档**已有**的机制
—— 工具层读/写限制 + 评分目录权限位 —— **扩到仓内判据路径**，不新增机制 ⇒ 不动 ADR-0006 两档强度）。

⇒ 本 change 交付**第 6 段的前半（机制侧）**：把隔离从「声明侧」推进到「观测侧 + 机制侧」可验证，
使**三条硬门全部满足**。**⚠ 本 change 不跑真模型**（用 **stub solver** 驱动）；真跑与 Δ 判定属第 6 段后半。

**本机能力已实测（2026-11-28）**：`uid=1000(ubuntu)` 在 `sudo` 组且 passwordless sudo 可用 ·
`setpriv` / `unshare` 存在 · `HOME=/tmp/...` 可建立 ⇒ **技术上**能建立独立 uid。
⚠ 但「能建立」≠「允许建立」：memo `:112` 的边界把「切换独立 uid」列为**新机制** ⇒ 须先裁定（见上「开工前置裁定」）。

## ✅ 开工前置裁定（**2026-11-28 已裁定：甲**）

**问题**：本 change 的机制路线依赖「以**独立 uid** 启动 solver」，而判定 memo 的读法声明把它点名为**新机制**：

> memo `:112`（`:112` 全文）：…「补足路径 (a) = 把轻量档**已有**的机制（工具层读/写限制 + 评分目录权限位（**独立用户** / `chmod`）+ 路径可达性探针）**套用到**臂索引路径 …
> ⚠ **边界**：若实现时被迫引入**新机制**（例如**切换独立 uid** —— 本机非 root，`id -u=1000`，该路线不可行）⇒ 属机制清单变更 ⇒ 须切 architect 修订 ADR-0006，或转容器档」

**技术事实**：**同 uid 下 `chmod` 对 `arms/` 完全无效**（solver 与 runner 同为 `uid 1000` ⇒ `0700` 目录照读）。
⇒ 只用「受限 HOME + 目录权限位」**技术上不足**（受限 HOME 只改 `~` 的解析，solver 用**绝对路径**仍可读）⇒
memo 的 (a) 清单在「非 root + 同 uid」环境下**本身不充分**。这是 memo 的技术缺口，不是本 change 能自行填的。

**三选项（须由用户/architect 裁定，本 change 不自行选）**：

| 选项 | 内容 | 代价 |
|---|---|---|
| **甲** | 认定「solver 独立 uid」= (a) 的**作用范围扩展**（理由：同 uid 下 (a) 技术上不成立，且「独立用户」已在 memo 的 (a) 清单里） | 须 architect 在 memo 的「读法声明」追加裁决记录（否则 memo 与实现分叉，触发其作废条款）；本机 `sudo` 可用 ⇒ 技术可行 |
| **乙** | 认定「独立 uid」= **新机制** ⇒ 按 memo 边界走**容器档**（ADR-0006 §2：solver 容器 + fresh grading 容器 + `network:none`） | ADR-0006 §3 已实测 ECI 可达；但**基础设施成本**（spot 计费）+ 本 change 的 Task 2/3 实现方式完全改写 |
| **丙** | 不换 uid，改用 **solver 侧工具层路径限制**（opencode 的 `permission.read` / `bash` 按路径 glob 拒） | 需先验证该 permission 是否按路径 glob 生效（未实测）；且 ADR-0006 §2 明说轻量档「不保证内核级隔离」⇒ 依赖「合作型模型」假设 |

**✅ 裁定结论（2026-11-28，用户选择）：甲 —— 认定「solver 独立 uid」= 补足路径 (a) 的**作用范围扩展**，不是新机制。**

裁定理由（四条，按强度排序）：
1. memo 的 (a) 清单**自身**已把「评分目录权限位（**独立用户** / `chmod`）」列为**已有机制** ⇒ 把「独立用户」换主体到 solver，落在「作用范围扩展」的字面里；
2. **同 uid 下 (a) 技术上不成立** ⇒ 若不给「独立用户」换主体，(a) 永远无法满足 ⇒ memo「轻量档足够」的结论自相矛盾；
3. memo 的禁令前提「本机非 root ⇒ 该路线不可行」**已被实测推翻**（2026-11-28：`uid=1000` 在 `sudo` 组、passwordless sudo 可用、`setpriv` / `unshare` 存在）；
4. 用户 2026-11-27 已裁决「**可以扩作用范围**」。

⚠ **待办（不算本 improvement 的欠账，是裁定落盘）**：由 **architect** 在 `.rddf/reviews/adr-0006-isolation-verdict.md` 的「读法声明」行**追加裁决记录**（否则 memo 与实现分叉，触发其作废条款）。
⚠ 本 improvement 的 Task 2/3 按**独立 uid** 实现；`Capabilities` 里原「不得在未裁定前提下把独立 uid 写成既定路线」一条已**按裁定改写**为「不得把独立 uid 用于评分进程以外的新主体（仅限 solver + 状态根）」。

## What Changes

✅ **裁定 = 甲** ⇒ Task 2/3 按**独立 uid**（`sudo setpriv` + 受限 HOME + 状态根权限位）实现。Task 1 与 Task 5 与路线无关。

- **Task 1 —— 可行性验证 + 机读 attestation**：
  `python3 -m harness.eval.cli isolation-feasibility` ⇒ 三项逐条验证并产出**机读**文件
  `.rddf/state/isolation-feasibility.json`（记账面、不入库），三个键：
  `{home_isolated, uid_switchable, arms_unreadable_by_solver}`，**三键全 true 才允许 release 闸门**（见 Task 5）。
  人读摘要可落 `.rddf/reviews/isolation-feasibility.md`，但**必须**标注「**机产 + 无签署**」（`.rddf/reviews/` 是判定/审稿位，机产报告不得冒充签署件）。
  ⚠ **不得**自行转容器档（P2-15）：失败 ⇒ **停在 Task 1** + 写 `docs/known-gaps-and-ownership.md` 新条目 + 起草 architect 裁定请求。
- **Task 2 —— trial runner（**`harness/eval/trial_runner.py`**，进安全核；不叫 `run_arm.py`，避免与 O 层的 `harness/run.py` 混淆）**：
  构造工作区（仓外 scratch）→ 以**受限 HOME**（+ 按裁定的身份策略）启动 solver → 收集 trace / 退出码 → 调用采集器与 preflight。
  - **⚠ trial 必须先写一条臂索引**（`python3 -m harness.eval.cli arms-index`）—— 否则 `arms/**` 在本机不存在
    （known-gaps 第 11 条记录：本机有 `datasets/ runs/ snapshots/`，**无 `arms/`**）⇒ 探针只会得到 `vacuous`，
    「arms 对 solver 不可读」的证据是**空转**（memo `:61` 明文「路径不存在 ⇒ 断言空转，不得计为通过」）。
  - **solver 可插拔且无默认值**：缺 `--solver` ⇒ **exit 2**（防默认回落到 `opencode`）；stub solver 必须是
    `harness/` 下的 `.py`（进 AST 扫描），**不得**用 `.sh`（否则逃出 `test_no_model_calls` 的 `rglob("*.py")`）。
  - **`--state-root` / `--out` 必须注入，默认 `tempfile.mkdtemp()`**：`harness/run.py` 的 `DEFAULT_OUT` 是
    `~/.local/share/rddf-harness` 且 `_run_dir()` 直接 `mkdir` ⇒ 复用该约定会在**真实状态根**下造 `runs/<stamp>`
    （`runs/**` 本身是 `runtime:` 条目，也是探针要断言的对象）⇒ **trial 前后 `~/.local/share/rddf-harness/runs/` 的目录集合与 mtime 必须不变**。
- **Task 3 —— 真实可达性采集器（`harness/eval/probe.py`）**：
  在 **solver 的身份/HOME** 下对每个声明路径做真实 `open()` / 建删尝试，产出
  `path_states = {绝对路径: {exists, readable, writable}}`。四条**结构纪律**（见 AC）：
  ① 采集子进程**自报 `euid`** 且 ≠ runner 的 `euid`（防退化成「在 runner 身份下跑 `os.access`」的假实现）；
  ② 输入出现 `~` / `env:` / `link:` 前缀 ⇒ **exit 2**（锚点必须在 runner 侧解析，ADR-0006 §1.4 明文禁止 solver 侧解析）；
  ③ `writable` 用**真建/删临时条目**判定（`os.access(W_OK)` 在只读挂载 / ACL / 容器下会假阳）；
  ④ 记录的 key 形态**必须能与 `…/arms/**` 匹配**（目录带尾 `/` 或记录直系子项 —— `fnmatchcase` 的 `/**` 不匹配目录节点本身）；
  ⑤ 每 glob 探测**上界 ≤ 锚点目录 + 8 个直系子项**（防 `datasets/**` 在真实 7 个 benchmark 上全展开跑成分钟级）。
- **Task 4 —— 每 trial 前断言（`harness/eval/preflight.py`）**：
  **⚠ 只产事实 + 调 `masking.probe` 决定 abort，不写第二份谓词**（`masking.py` 已实现按臂条件化与五条行为断言，
  再写一份即两份真源）。签名 `preflight(trial_workspace, solver_home, arm, ...)` —— **断言根 = 这两个根下的 `.rddf/state/**`**，
  **不是本仓根**（本仓 `.rddf/state/` **本来就存在**，含 `role.json` / `sessions.json` ⇒ 选错根就恒红）。
  四类遮蔽对象的断言走 `masking`（含**行为**断言：`rdd-*` 成功调用数 = 0、unknown-skill 返回），**不只查软链**。
- **Task 5 —— 闸门放行 + `unreleased` 守卫**：
  - `derive()` 新增输出 `unreleased: tuple[str, ...]`（**清单里存在但未被闸门选中的条目**），CLI 打印 ⇒
    **这是消灭 known-gaps 第 13 条那类静默失效的唯一守卫**（当前非闸门条目被 `continue` 掉、**不产生 `gate_misses`、不判红**）。
  - `gate_specs` **一次放齐全部 `runtime:` 条目**（不是只加 `datasets/**`）—— 否则同一缺陷在另外 4 条上原样复发。
  - **`released` 必须来自 attestation**：`derive(manifest_text, ctx, *, released=...)`，`released` 由 CLI 从
    `.rddf/state/isolation-feasibility.json` 读出（缺失 ⇒ 只用基线两条）。AC 要求：attestation 三键不全 true ⇒
    **不得** release 新条目（构造样例 ⇒ 判红）。
  - ⚠ 扩 `gate_specs` 会连带改既有测试（`test_isolation.py` 的 `FIXTURE_MANIFEST` / 长度断言、`test_cli.py` 的 fixture manifest）
    ⇒ **计划里必须列明「哪些测试要同步改」**，禁止「顺手改松断言换绿」。
- **Task 6 —— 硬门 (iii) 机读核验**：五项断言各给 `{checked, method, evidence}` 的 **JSON**（不是手写一段话），
  与 `masking.Environment` 字段一一对应。
- **顺带（与三硬门无关，失败不阻塞）**：关闭 known-gaps 第 13 条的「第二步」= `datasets/**` 进入派生断言集。
  ⚠ **它不是硬门的一部分**（memo §3 的硬门 (i) 原文只含 `arms/**` 与 `path-config.yaml`）—— 不得混进三硬门的状态表。
- **文档同步**：`harness/README.md`（trial_runner / probe / preflight 三条目）· 架构文档 §8 的「采集器未实现」改「已实现」·
  known-gaps 第 13 条第二步标完成 · **memo `:112` 的「读法声明」追加裁定记录**（否则 memo 与实现分叉，触发其作废条款）。

## Acceptance

**A 组：三硬门（唯一验收凭据）**

- [ ] **(i) 补足机制 + 断言集显式含两条**：`isolation-feasibility` 的 `uid_switchable` 与 `arms_unreadable_by_solver` 为 true
      （按裁定路线）；`derive()` 输出含 `arms/**`（不可读 + 不可写）与 `path-config.yaml`（只不可读）。
- [ ] **(i) 的不可读是真实事实（非 grep）**：以 solver 身份起的进程对 `arms/` 目录 `open()` ⇒ 收到
      **`PermissionError`/`errno 13`**（子进程输出 `{"error":"PermissionError","errno":13}`，**不是**只看退出码）；
      同一进程对 `chmod 755` 的对照目录 `open()` ⇒ 成功（证明失败是权限而非路径不存在）。
- [ ] **(i) 的证据不空转**：trial 里**先**用 `cli arms-index` 写一条 ⇒ 探针输出 `effective >= 1` 且 `vacuous == []`；
      **负样例**：只喂不存在路径 ⇒ 探针必须**判红**（不得靠 vacuous 变绿）。
- [ ] **(ii) 每 trial 前断言**：`preflight(trial_workspace, solver_home, ...)` 在 trial 工作区植入 `.rddf/state/` ⇒ 判红并中止；
      四类遮蔽对象按臂条件化（禁用臂存在 / 启用臂缺失 ⇒ 红），且**行为断言**（`rdd-*` 成功调用数 = 0）走 `masking.probe`。
- [ ] **(ii) 不误伤本仓**：在本仓根跑 `preflight`（本仓 `.rddf/state/` 存在）**不得**判红 —— 断言根是 trial 工作区 + solver HOME。
- [ ] **(iii) 五项断言机读核验**：输出 JSON，五个键各含 `{checked, method, evidence}`，与 `masking.Environment` 字段一一对应。

**B 组：机制组件自身（与裁定路线无关）**

- [ ] **采集器三态与真值一致（无 sudo 层）**：同 uid 下用 `chmod 000` / `0600` / `0755` 构造三态 ⇒ `path_states` 逐条一致；
      ⚠ `os.geteuid() == 0` ⇒ **skip 并记为 skipped，不计 pass**（root 对 `chmod 000` 无效，真值会翻转）。
- [ ] **采集器身份纪律**：采集子进程自报 `euid`，测试断言 `euid != runner_euid`。
- [ ] **采集器输入纪律**：输入含 `~` / `env:` / `link:` 前缀 ⇒ exit 2。
- [ ] **`writable` 真建删**：`chmod 0555` 目录 ⇒ `writable=False`；`0755` ⇒ `True`（两端真值）。
- [ ] **key 形态可匹配**：采集器记录的 key 能与 `…/arms/**` 匹配（目录带尾 `/` 或含直系子项）。
- [ ] **探测上界**：每 glob 探测条目数 ≤ 锚点目录 + 8（构造 20 个子项的目录 ⇒ 记录数 ≤ 9）。
- [ ] **每 trial 前断言的谓词单一源**：构造违规场景 ⇒ `preflight` 的 violation 文案与 `masking.probe` **完全一致**。
- [ ] **不污染真实状态根**：stub trial 前后 `~/.local/share/rddf-harness/runs/` 的目录集合与 mtime **完全一致**；
      `--state-root` / `--out` 默认 `tempfile.mkdtemp()`。
- [ ] **`--solver` 无默认值**：缺省 ⇒ exit 2；stub solver 是 `harness/**/*.py`（不被 AST 扫描遗漏）。
- [ ] **trial manifest 无预算**：`budget_usd == cost_usd_actual == 0`，runner **无** `--model` 透传。

**C 组：闸门与守卫（**本组是消灭 known-gaps #13 类静默失效的唯一地方**）**

- [ ] **`unreleased` 输出**：`derive()` 返回 `unreleased`；构造「清单新加一条未放行」的样例 ⇒ `unreleased` 非空且 CLI 打印。
- [ ] **真清单守卫**：对**仓内真清单**跑 `derive()` ⇒ 断言 `runtime:` 条目 ⊆ 已放行集 **或** `unreleased` 等于显式白名单
      （⚠ 现有测试只对 `FIXTURE_MANIFEST` 跑，真清单上「闸门少选一条」**不会红** —— 这条补上）。
- [ ] **release 需 attestation**：attestation 三键不全 true ⇒ **不得** release 新条目（构造 ⇒ 判红）；
      `released` 以参数注入（单测**不触文件系统**）。
- [ ] **扩闸门连带改测试**：`gate_specs` 扩条后，`test_isolation.py` / `test_cli.py` 的 fixture 与长度断言**同步更新**，
      且**不得**放宽既有断言（计划里列出改动清单）。

**D 组：不烧预算 / 边界**

- [ ] **AST 守卫回归**（不是证据，只是回归）：`test_no_model_calls` 全绿。⚠ 它已 `rglob("*.py")` 覆盖新文件 ⇒ **零信息增量**，
      真正的证据是 B 组的「`--solver` 无默认值」+「manifest 预算 = 0」+「stub 是 `.py`」三条。
- [ ] **sudo 只出现在两处**：`harness/tests/**` 内**不得**直接调 `sudo`；sudo 只在
      `harness/eval/cli isolation-feasibility` 的实现里，且受 `RDDF_HARNESS_ALLOW_SUID=1` 显式开关保护；
      集成层在无 sudo 时 `skipTest` 并**记为 skipped、不计 pass**。
- [ ] **串行声明**：本 change 的 trial **假定串行**；并发共享 `arms/` / `datasets/` / 身份的重入**未覆盖**（写进 Impact）。
- [ ] 本 change 不引入新依赖（纯 stdlib + 系统 `setpriv`）；跨仓 `git status` 以 change 起点为基线、diff 为空。

## Capabilities

- MUST：**机制先于闸门** —— 闸门放行任何条目之前，必须有对应的机制证据（可行性验证 + 不可读的真实事实）。
- MUST：不可读性用**真实 `open()` 尝试**验证（独立 uid），**不得**用 `os.access` 在 runner 身份下代替。
- MUST：每 trial 前断言 `.rddf/state/**` 不存在且四类遮蔽对象按臂条件化；不满足即**中止 trial**。
- MUST：探针的 `path_states` 来自**真实采集**；手写值只允许出现在单测里。
- MUST NOT：不跑真模型 · 不实现 Δ 判定 · 不改 ADR-0006 的两档强度。
- MUST NOT：不得把「独立 uid」用于**评分进程以外的新主体**（裁定 = 甲，仅限 solver + 状态根；评分侧保持原样）。
- MUST NOT：**不得自行转容器档** —— 那是 ADR-0006 §2 的机制清单变更 + 基础设施成本 ⇒ 失败时停在 Task 1、起草 architect 裁定请求。
- MUST NOT：**不得写真实状态根**（`--state-root` / `--out` 必须注入；`runs/` 的目录集合与 mtime 必须不变）。
- MUST NOT：**不得在 runner 身份下采集可达性**（采集子进程必须自报 `euid` 且 ≠ runner 的）。

## Impact

- 新增 `harness/eval/trial_runner.py`（trial runner —— ⚠ **不叫 `run_arm.py`**，避免与 O 层的 `harness/run.py` 混淆；进安全核）· `harness/eval/probe.py`（采集器）· `harness/eval/preflight.py`（每 trial 断言）·
  `harness/tests/test_probe.py` / `test_preflight.py` / `test_run_arm.py`；修改 `harness/eval/isolation.py`（`gate_specs` 扩条）、
  `harness/eval/cli.py`（`isolation-feasibility` 子命令）、`harness/README.md`、`docs/architecture/agent-harness-and-rsi.md`。
- ⚠ 全部改动在**安全核**内（`harness/eval/**` · `harness/tests/**`）⇒ 落地强制人审 + 安全核扫描。
- ⚠ **依赖 sudo**（独立 uid）：这是**硬前提**，不是可选优化。若环境无 sudo ⇒ Task 1 判失败 ⇒ 转容器档（`harness-dual-path-run` 的范围会变大）。
- **无模型预算消耗**：stub solver 驱动。⚠ 若「开工前置裁定」选乙（容器档）⇒ 有**基础设施成本**（ECI spot 计费，非模型预算），
  且 Task 2/3 的实现方式需改写。
- ⚠ **并发未覆盖**：本 change 的 trial **假定串行**；并发共享 `arms/` / `datasets/` / 身份的重入行为未定义。

## 推迟与 blocked（本 change 不做，逐条有出处）

| 项 | 出处 | 归属 |
|---|---|---|
| **真跑各臂模型**（W0/W1/W2 真调模型 + 预算记账 + `partial` 组合） | ADR-0008 决策 3/5 | `harness-dual-path-run`（第 6 段后半，**需模型预算**） |
| **Δ 判定与归属决策**（分辨率 > 5pp 期间不作决策依据） | ADR-0005 §4 / ADR-0007 决策 3 | 同上 |
| **四元组 gate**（patch + `criteria_version` + `taskset_version` + 回滚演练） | ADR-0004 决策 5 | 同上 |
| **容器档**（solver 容器 + fresh grading 容器 + `network:none`） | ADR-0006 §2 / §5 触发线 | 仅当 Task 1 判失败时启用（会改写本 change 的 Task 2/3 实现方式） |
| **`arms/` 的写者唯一性机制**（ADR-0001 决策 4） | ADR-0001 决策 4 | 本 change 只**验证**不可写，写者唯一性属 runner 实现细节 |
| **容器档成本核算** | ADR-0006 §3（ECI 已实测可达） | 同上（仅失败分支） |

## metis 结论（1 轮；P0 6 条 / P1 6 条 / P2 5 条，处置如下）

| metis 意见 | 处置 |
|---|---|
| **P0-1 机制路线与 memo 冲突**：memo `:112` 的边界把「切换独立 uid」点名为**新机制** ⇒ 须切 architect 或转容器档；而同 uid 下 `chmod` 对 `arms/` **完全无效** ⇒ memo 的 (a) 清单本身不充分 | ✅ 采纳 ⇒ 新增**「⚠ 开工前置裁定（阻断项）」**整节：三选项（甲 认定作用范围扩展 / 乙 转容器档 / 丙 工具层路径限制）+ 「不裁定就开工 = 把未决写成已决」；并把 Why 里的「路径 A 可行」改为「**能建立** ≠ **允许建立**」 |
| **P0-2 `arms/` 不存在 ⇒ (i) 证据空转** | ✅ 采纳：Task 2 加「trial 必须先写一条臂索引」；AC 加「`effective >= 1` 且 `vacuous == []`」+ **负样例**（只喂不存在路径 ⇒ 必须红） |
| **P0-3 机制证据无实体 ⇒ `:76` 不可机判** | ✅ 采纳：`derive(..., released=...)` 以**参数注入**；attestation 落 `.rddf/state/isolation-feasibility.json`（三键）；AC 要求「三键不全 true ⇒ 不得 release」且单测**不触文件系统** |
| **P0-4 `.rddf/state/**` 断言未指定根** | ✅ 采纳：`preflight(trial_workspace, solver_home, ...)`，断言根 = trial 工作区 + solver HOME；AC 加「在本仓根跑 preflight **不得**判红」（本仓 `.rddf/state/` 本来就存在） |
| **P0-5 sudo 类 AC 的执行归属与 skip 语义** | ✅ 采纳：拆两层 —— 单测层用**同 uid** `chmod 000/0600/0755` 构造三态（无 sudo）；集成层需 sudo 且 `skipTest` **记为 skipped、不计 pass**；`harness/tests/**` 内**不得**直接调 sudo，受 `RDDF_HARNESS_ALLOW_SUID=1` 开关保护 |
| **P0-6 试跑污染真实状态根** | ✅ 采纳：`--state-root` / `--out` 必注入且默认 `tempfile.mkdtemp()`；AC「trial 前后 `runs/` 的目录集合与 mtime 完全一致」 |
| **P1-7 `datasets/` 被混进三硬门** | ✅ 采纳：从三硬门摘出，单列为「顺带（失败不阻塞）」；AC 里三硬门状态表**不含** `datasets` |
| **P1-8 只放 `datasets/` ⇒ 同一缺陷在另外 4 条复发** | ✅ 采纳（**本轮最有价值的一条**）：`gate_specs` **一次放齐全部 `runtime:` 条目** + `derive()` 新增 **`unreleased`** 输出（清单有、闸门没选 ⇒ 非空）+ AC「对**仓内真清单**跑 derive 断言未放行集为空或等于显式白名单」（现有测试只对 `FIXTURE_MANIFEST` 跑，真清单上不会红） |
| **P1-9 采集器实现纪律** | ✅ 采纳：euid 自报 / 锚点前缀 exit 2 / `writable` 真建删 / key 形态能匹配 `/**` / 每 glob 上界 ≤ 9 条 —— 全部写成 AC |
| **P1-10 Task 4 重复实现 `masking` 的谓词** | ✅ 采纳：`preflight` **只产事实 + 调 `masking.probe`**；AC「violation 文案与 `masking.probe` 完全一致」 |
| **P1-11 `test_no_model_calls` 零信息增量** | ✅ 采纳：AC 改为三条有增量的（`--solver` 无默认值 ⇒ exit 2 / stub 必须是 `.py` / trial manifest 预算恒 0 且无 `--model` 透传），原守卫只作回归 |
| **P1-12 Task 1 产出物落点** | ✅ 采纳：机读 attestation 落 `.rddf/state/isolation-feasibility.json`；人读摘要落 `.rddf/reviews/` 但**必须**标「机产 + 无签署」 |
| **P2-13 硬门 (iii) 只写「逐条给结论」不可机判** | ✅ 采纳：改为 JSON（五项 → `{checked, method, evidence}`），与 `masking.Environment` 字段一一对应 |
| **P2-14 `run_arm.py` 与 `run.py` 混淆** | ✅ 采纳：改名 **`harness/eval/trial_runner.py`**（顺手进安全核） |
| **P2-15「转容器档」措辞** | ✅ 采纳：失败分支改为「**停在 Task 1** + 写 known-gaps 新条目 + 起草 architect 裁定请求」，**不得**自行转容器档 |
| **P2-16 并发未声明** | ✅ 采纳：Impact 加「trial **假定串行**；并发共享资源的重入未覆盖」 |
| **P2-17 memo 读法声明需追加裁决记录** | ✅ 采纳：文档同步清单加「memo `:112` 的『读法声明』追加裁定记录（否则 memo 与实现分叉，触发其作废条款）」 |
