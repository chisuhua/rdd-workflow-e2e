---
优先级: P1
来源: "ADR-0004 决策 4（四 scope + 覆盖列表）/ ADR-0006 §1.4（派生规则 / 锚点 / 防空转 / 机制前置）/ ADR-0001 决策 2（运行数据目录）+ ADR 修订轮登记的欠账"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-11-28 归档）"
---

**优先级**: P1 | **来源**: ADR-0004 / ADR-0006 / ADR-0001，ADR 修订轮的登记欠账
**阶段**: phase-2 | **分类**: harness | **类型**: feature

## Why

ADR-0006 §1.4 已定：**隔离断言集从安全核清单派生**（不允许两处定义）；ADR-0004 决策 4 已把清单扩为
**四个 scope**。但实现一处都没跟上：

1. **两处定义仍活着**：隔离路径硬编码在 `harness/eval/masking.py` 的 `REQUIRED_UNREADABLE` /
   `REQUIRED_NOT_WRITABLE` 常量里 —— 这正是 §1.4 要消灭的对象；
2. **清单分类陈旧且不完整**：无 `runtime:` 条目（`snapshots/` `traces/` `runs/` `arms/` `proposals/` 五个运行数据
   目录都不在清单里）；`tests/**` 仍是 `repo:`（应为 `repo-writeonly:`）；相对 ADR-0004 的覆盖列表**欠覆盖**
   （`external:` 缺 opencode 三文件 + `plugins/**` + `scripts/role-*.ts`；`repo:` 缺 `harness/tests/**` /
   `harness/manifest.py` 等）；
3. **`masking` CLI 恒红**：`_cmd_masking` 从不填 `unreadable_paths` / `writable_paths` ⇒ 探针命令**恒返回 1**，
   而测试只覆盖了红的那一侧 ⇒ 缺陷至今不可见；
4. **路径基准混乱**：`masking.py` 混用仓内相对路径与 `~`；两条 `external:` 是**裸相对路径**（运行时不可解析）；
   worktree 下仓库根会变 ⇒ 写死绝对路径必错。

**终态的边界（写死，防滑向观测侧）**：本 change 交付的是**声明侧闭环** —— 「清单 = 唯一真源 + 派生规则可执行 +
锚点可解析 + 清单可解析」。**真实可达性采集器 / 隔离机制本身不在本 change**（属 `harness-dual-path-run` 的
硬门 (i) 机制侧）。`harness-dual-path-run` 的开工硬门 (i) 依赖本 change 的声明侧。

## What Changes

- **清单内容与分类**（`harness/safety-core.manifest`，**头部注释同批更新**）：
  - 新增 `runtime:` 条目 —— ADR-0001 决策 2 的五个运行数据目录（`snapshots/` `traces/` `runs/` `arms/` `proposals/`，
    **只登记目录 glob**；文件级不单列）；
  - `tests/**` 重归类为 **`repo-writeonly:`**（bats 回归套件 = 非判据）；`.github/workflows/**` 亦为 `repo-writeonly:`；
    ⚠ `KNOWN_FAILURES.txt` / `report_regression.sh` **不单列**（实际路径在 `tests/` 下，已被 `tests/**` 覆盖；
    单列反而会与 ADR-0004 的 scope 表冲突）；
  - `harness/tests/**` / `harness/manifest.py` 保持 **`repo:`**（判据的判据）；
  - `external:` 补齐 ADR-0004 覆盖列表的 opencode 三文件 + `plugins/**` + `scripts/role-*.ts`；
  - **本仓 `.rddf/state/**` 不进清单**（它是**运行态**，不是判据资产；且 `SKIP_DIRS` 含 `.rddf` ⇒ 进了必匹配 0 文件）；
    被测仓的 `.rddf/state` schema 属**跨仓**，需要时写 `external:link:…/rdd-workflow/.rddf/state/**`；
  - `harness/safety-core.sha256` **同批**更新。
- **解析与核对**（`harness/eval/safety_core.py`）：`parse_manifest` 的 scope 白名单扩为**恰四值**
  （`repo` / `repo-writeonly` / `external` / `runtime`；未知 ⇒ 报错）；`audit()` 对 `repo:` **与** `repo-writeonly:`
  做 glob↔布局核对；`external:` / `runtime:` **只登记不核对**（ADR-0004 决策 4）。
- **探针断言集改派生**（`harness/eval/masking.py`）：**删除** `REQUIRED_UNREADABLE` / `REQUIRED_NOT_WRITABLE` 常量；
  派生 = **两层函数**：
  1. **scope 规则**（ADR-0006 §1.4 表）：`repo:` / `runtime:` ⇒ 不可读 + 不可写；`repo-writeonly:` ⇒ 可读 + 不可写；
     `external:` ⇒ 不主动遮蔽（不进不可读集）+ 不可写；
  2. **机制前置闸门**（ADR-0006 §1.4「机制前置」）：**当前**派生断言集**恰为** `{arms/** 不可读+不可写、
     path-config.yaml 不可读}` —— 其余条目**不纳入断言集、不按红处理**（仓内路径的隔离机制未落地）。
- **路径锚点化**（`safety_core.py` 的解析层）：**语法表**（`repo:` 相对仓库根 / `~` / `env:VAR` / `link:PATH`，
  含嵌套 `~`、锚点与 glob 的切分点、失败态）；**根由参数注入**（**不得**用 CWD / `__file__` 推导 —— worktree 下会错）；
  `~` = **传入的 HOME** 且解析后**固化**（不随 solver 的 HOME 变化）；`link:` 允许指向**真实目录**（CI 的 `--clone`
  形态，不得要求 `is_symlink()`）；两条裸相对 `external:` 改写为 `env:` / `link:`；**裸相对路径不得进清单**。
- **派生期失败态**：锚点解析失败（`env:` 变量缺失 / `link:` 目标不存在 / HOME 未设置）⇒ 该条目记 **`unresolvable`**
  ⇒ **不进**不可读/不可写集（不是「不计 pass」——那是探针期语言）。
- **探针期观测契约（冻结）**：env JSON 增 `path_states: {<解析后绝对路径>: {exists, readable, writable}}`
  —— 必须能区分 **`missing`**（不存在）/ 可读 / 不可读；探针在**观测到 `exists: false`** 时记 **`vacuous`**
  ⇒ **不计 pass**；未观测到的派生路径同样记 `vacuous`；**派生集为空 ⇒ 判红**（不得报绿）。
- **修 `masking` CLI 恒红**：`_cmd_masking` 读 env JSON 的 `skill_links_present` / `overlay_lib_present` /
  `env_injected` / `path_states`（今天全不填）⇒ 补**绿路径**测试（绿样例的值**手写**，不由派生集现算）。
- **文档同步**：`harness/README.md`（scope 两类 → 四类）· `docs/architecture/agent-harness-and-rsi.md`
  （:148「arms 不进安全核」→ 四 scope 口径；:174「两处定义」缺口行改为已处置）· `docs/known-gaps-and-ownership.md`
  新增一行（既有 bats CS 族下 `tests/**` / `docs/adr/**` / `harness/**` 的可达性 = 已知边界）。
- **覆盖对账（人审项）**：按 ADR-0004 决策 4 的「覆盖：」小节逐条对账（含 scope 判定），留痕
  `.rddf/reviews/harness-isolation-samesource-manifest-coverage-review.md`。

## Acceptance

- [ ] 清单每条条目带合法 scope，且 `parse_manifest` 的**白名单恰为四值**（多/少都红；未知 scope ⇒ `ValueError`）。
- [ ] 清单**头部注释**的 scope 集合 == 白名单（单测断言；防注释成为第三处定义）。
- [ ] 清单可被 `parse_manifest` 解析（**任一 commit 上**都成立 —— 中间态会让本地单测立刻红）。
- [ ] `runtime:` 条目覆盖 ADR-0001 决策 2 的五个运行数据目录（只目录 glob）。
- [ ] `tests/**` 与 `.github/workflows/**` 为 `repo-writeonly:`；`harness/tests/**` / `harness/manifest.py` 为 `repo:`；
      `KNOWN_FAILURES.txt` / `report_regression.sh` **不单列**（已被 `tests/**` 覆盖）。
- [ ] 本仓 `.rddf/**` **不在**清单内（构造「`.rddf/state` 标 `repo:`」的样例 ⇒ `audit()` 判红 —— 匹配 0 文件）。
- [ ] `audit()` 对 `repo:` **与** `repo-writeonly:` 都做 glob↔布局核对（含「`repo-writeonly:` glob 匹配 0 ⇒ 红」）；
      `runtime:` / `external:` **不做**布局核对（构造「只有 runtime 条目」的清单 ⇒ 不判红）。
- [ ] **覆盖对账（人审）**：按 ADR-0004 决策 4 的覆盖小节逐条对账并留痕（机判不可行 —— ADR 已把归类降级为
      人审核对项；字面 diff 永远非空，因 ADR 自身要求清单写法不同，如 `harness/metrics/**` vs `metrics.py`）。
- [ ] `masking.py` 的 `REQUIRED_UNREADABLE` / `REQUIRED_NOT_WRITABLE` **常量已删除**；断言集由清单派生。
- [ ] **派生正确性**（手写字面期望，不复用规则表）：fixture manifest ⇒ 手写 tuple 逐字面比对；
      **传播性**（改 fixture 一条 ⇒ 派生输出 diff 非空）**单列**一个测试。
- [ ] **机制前置闸门**：当前派生断言集**恰为** `{arms/** 不可读+不可写、path-config.yaml 不可读}`；
      构造「把 `harness/criteria/**` 放进断言集」的样例 ⇒ 判红。**断言面从 4 项缩到 2 项**（原常量的
      `harness/criteria/**`、`harness/eval/audits/**` 退出）—— 该缩小在 change 内显式声明。
- [ ] 锚点解析：`repo:` 解析到**注入的仓库根**（单测用注入的假根，不依赖真实 worktree）；`~` 用**注入的 HOME**
      且改 HOME 后结果不变（固化）；`env:` 变量缺失 / `link:` 目标不存在 / HOME 未设置 ⇒ 记 `unresolvable`
      且**不进断言集**；`link:` 指向**真实目录**（CI `--clone` 形态）可解析（**不得**要求 `is_symlink()`）。
- [ ] 裸相对路径 `external:` ⇒ 解析报错（两条现有条目已改为 `env:` / `link:`）。
- [ ] 派生集为空 ⇒ 判红；探针观测到 `exists: false` ⇒ 记 `vacuous` 且**不计 pass**；未观测到的派生路径同样 `vacuous`。
- [ ] `python3 -m harness.eval.cli masking --env <绿样例> --arm W1` **返回 0**（今天恒返回 1）；红样例仍返回 1；
      绿样例的 `path_states` 为**手写字面值**（含 `arms/**` 与 `harness/path-config.yaml`），不由派生集现算。
- [ ] `harness/safety-core.sha256` 与 manifest 内容一致（清单变了 ⇒ 哈希同批更新）。
- [ ] 文档同步三处：`harness/README.md`、`docs/architecture/agent-harness-and-rsi.md`（:148 与 :174）、
      `docs/known-gaps-and-ownership.md`（新增「已知边界」一行）。
- [ ] 本 change 不跑真模型（`harness/tests/test_no_model_calls.py` 全绿）；`~/.config/opencode` 与
      `~/.agents/skills/rdd-workflow/` 的 `git status` **以 change 起点快照为基线、diff 为空**。
- [ ] **取证方式声明**：CI 只跑 bats、不跑 `harness/tests` ⇒ 本 change 的 python 层 AC **取证 = 本地实跑**
      （在验收报告里注明）。

## Capabilities

- MUST：隔离声明与安全核清单**只有一份**（探针断言集由清单派生，无第二处常量）。
- MUST：清单的 scope 分类符合 ADR-0004 决策 4 的表（覆盖差异由**人审对账**留痕，不假称机判）。
- MUST：派生是**两层**（scope 规则 × 机制前置闸门）；当前断言集恰为硬门 (i) 的两条路径。
- MUST：断言区分 **`unresolvable`（派生期）/ `vacuous`（探针期）/ 违规** 三态；前两者**不计 pass**。
- MUST NOT：不实现真实可达性采集器 · 不做每 trial 断言 · 不把 `external:` 做成布局核对 · 不跑真模型。

## Impact

- 修改 `harness/safety-core.manifest` + `harness/safety-core.sha256`（**内容变了 ⇒ 哈希同批更新**）、
  `harness/eval/safety_core.py`（白名单 + audit 范围 + 锚点解析层）、`harness/eval/masking.py`（删常量 + 两层派生
  + 三态 + 空集守卫）、`harness/eval/cli.py`（`masking` 修复）、`harness/tests/**`（探针 / 清单测试按派生口径改写）。
- 全部改动在**安全核**内 ⇒ 落地强制人审 + 安全核扫描（ADR-0004 决策 2）。
- **过程约束（非机判）**：清单增补与 `parse_manifest` 白名单**同一批**提交（人工核对 `git show --name-only`）；
  中间态会让本地单测立刻红（牙齿已存在，但 CI 不跑 python ⇒ 只在本地）。
- **副作用成本**：`.github/workflows/**` 进清单后，本仓 CI 文件从此属安全核 ⇒ 任何 CI 改动都要人审 + 安全核扫描。
- 派生集**只约束 solver 会话**（ADR-0006 §1.4 的绑定对象）；RSI / 人审者 / 评分进程不受约束
  （否则 `proposals/`、`docs/**`、`tests/**` 会把它们锁死）。
- **不做「scope 引用化」**（在 ADR 里给覆盖列表逐条标 scope）：那会另建一份判据资产清单 = **第二处真源**
  （ADR-0004 Verification 已把归类降级为人审）；唯一机器可读源就是 manifest 本身。

## 推迟与 blocked（本 change 不做，逐条有出处）

| 项 | 出处 | 归属 |
|---|---|---|
| **真实路径可达性采集器**（独立进程 `open` 判不可达） | ADR-0006 §2 轻量档 | `harness-dual-path-run`（硬门 (i) 机制侧） |
| **机制前置闸门的解除**（仓内判据路径的不可读机制 ⇒ 断言集扩到全部 `repo:` 判据资产） | ADR-0006 §1.4「机制前置」 | `harness-dual-path-run`（硬门 (i) 后续项） |
| 每 trial 前 `.rddf/state/**` 存在性断言 + 四类遮蔽对象按臂条件化 | ADR-0003 决策 3 / ADR-0008 决策 6 | `harness-dual-path-run`（硬门 (ii)） |
| 臂索引对 solver 不可读 + 不可写的**隔离手段** | ADR-0001 决策 4 / ADR-0006 §5 | `harness-dual-path-run`（硬门 (i)） |
| 跨仓**源仓**（`rdd-workflow/**`）在所有臂可读 ⇒ 禁用臂可手工复刻 W2 | ADR-0006 §1.4 已知局限 | `harness-dual-path-run`（实测确认污染后触发 ADR-0008 §6 扩展） |
| `only_paths` 的 `.gitignore` 盲区 | change-3 判据残留 | 随 runner 段绑定 |
| `audit()` 的 CLI 子命令（`python3 -m harness.eval.cli safety-core`） | ADR 修订审稿记录 | **独立小改**（零耦合；不为它扩大本 change） |
| `~/.local/share/rddf-harness/datasets/`（实测存在，ADR-0001 五目录之外） | 本机实况 | **architect 欠账**（归 ADR-0001 决策 2 是否扩目录），**不静默加条目** |
| CI 增加 python 单测步骤 | 架构文档 §8 | 需安全核人审（`.github/workflows/**` 在本 change 后属安全核） |

## metis 结论（1 轮；P0 9 条 / P1 10 条 / P2 4 条，处置如下）

| metis 意见 | 处置 |
|---|---|
| **P0-1** 草稿 AC「清单与 ADR-0004 覆盖列表 diff 为空（可机判）」**既不可满足也不可机判**：ADR 自己要求清单写法与覆盖列表不同（`harness/metrics/**` vs `metrics.py`），且 ADR-0004 Verification 已把归类**降级为人审核对项**（机判会另建第二处真源） | ✅ 取消该 AC，改为**两条**：①（机判）清单可解析 + scope ⊆ 白名单 + 白名单恰四值；②（人审）按 ADR 的「覆盖：」小节逐条对账并**留痕** `.rddf/reviews/<change>-manifest-coverage-review.md` |
| **P0-2** scope 判定错：`KNOWN_FAILURES.txt` / `report_regression.sh` / `.github/workflows/**` 应为 `repo-writeonly:`；且前两者实际在 `tests/` 下、已被 `tests/**` 覆盖 | ✅ 采纳：`tests/**` 与 `.github/workflows/**` 为 `repo-writeonly:`；**删掉两个单列条目**；`harness/tests/**` / `harness/manifest.py` 保持 `repo:` |
| **P0-3** `.rddf/state` 归属必须先裁定（三处证据冲突；本仓 `.rddf/state` 是**运行态**，且 `SKIP_DIRS` 含 `.rddf` ⇒ 进了必匹配 0 文件） | ✅ 采纳：本仓 `.rddf/**` **不进清单**；被测仓 schema 需要时写 `external:link:…/.rddf/state/**`；AC 增「构造 `.rddf/state` 标 `repo:` ⇒ 判红」 |
| **P0-4** 派生规则应是**两层**（scope 规则 × **机制前置闸门**）；草稿无闸门 ⇒ 会把 ~15 条全放进断言集 ⇒ 违反 ADR 且假红 | ✅ 采纳：两层派生；AC 增「当前断言集**恰为** `{arms/** 不可读+不可写、path-config.yaml 不可读}`」+「构造把 `harness/criteria/**` 放进断言集 ⇒ 判红」 |
| **P0-5** `vacuous` 与 `unresolvable` **不能混层**，且观测契约不冻结则不可构造 | ✅ 采纳：`unresolvable` = **派生期**（不进集合）；`vacuous` = **探针期**（观测到 `exists:false` ⇒ 不计 pass）；冻结 env JSON 的 `path_states` 结构（`exists` / `readable` / `writable`） |
| **P0-6** `masking` CLI 绿路径 AC 可被**空派生集**满足（`probe()` 的 `ok = not violations`）⇒ 恒真 | ✅ 采纳：增「派生集为空 ⇒ 判红」+「绿样例的 `path_states` 为**手写字面值**，不由派生集现算」 |
| **P0-7** 派生测试会退化成**自证循环**（只验传播性，映射反过来也过） | ✅ 采纳：拆两个测试 —— **正确性**（fixture manifest ⇒ 手写 tuple 逐字面比对）+ **传播性**（改一条 ⇒ 输出 diff 非空） |
| **P0-8** 「同批」不可机判 | ✅ 采纳：AC 改为「**任一 commit 上清单可被 `parse_manifest` 解析**」（牙齿已有：中间态本地单测即红）；「同批」降为 Impact 的过程约束（人工看 `git show --name-only`） |
| **P0-9** manifest 头部注释仍是两类 scope ⇒ 改完即第三处定义 | ✅ 采纳：头部注释同批更新 + 单测断言「头部 scope 集合 == 白名单」 |
| **P1-10** `audit()` 接 CLI 零耦合，建议后置 | ✅ 采纳 ⇒ 进「推迟与 blocked」（独立小改） |
| **P1-11** 「scope 引用化」（给 ADR 覆盖列表逐条标 scope）不做，且不要在推迟表里承诺 | ✅ 采纳 ⇒ 在 Impact 里显式写「**不做**（理由：会另建第二处真源）」 |
| **P1-12** 补 `external:` **只做锚点解析、不做布局核对**的负向 AC | ✅ 采纳 |
| **P1-13** `link:` 指向**真实目录**（CI `--clone` 形态）也必须可解析 | ✅ 采纳（AC 明写「不得要求 `is_symlink()`」） |
| **P1-14** 锚点语法要写成表 + 注入式单测（root/home/env 全注入；改 HOME 后结果不变） | ✅ 采纳 |
| **P1-15** worktree 断言改写为**注入假根**（免真实 git worktree）；仓库根不得由 CWD / `__file__` 推导 | ✅ 采纳 |
| **P1-16** 补 ADR-0006 落地状态**第 5 项**（known-gaps 登记「既有 bats CS 族的可达性 = 已知边界」） | ✅ 采纳 ⇒ 进文档同步块 + AC |
| **P1-17** 文档同步（README 两类 scope / arch :148 / arch :174 / known-gaps） | ✅ 采纳 ⇒ 进 What Changes 与 AC |
| **P1-18** 跨仓 `git status` AC 改为「以 change 起点快照为基线、diff 为空」+ 写明被测仓确切路径 | ✅ 采纳 |
| **P1-19** 声明「CI 不跑 python ⇒ 取证 = 本地实跑」 | ✅ 采纳（AC 末条） |
| **P2-20** `datasets/`（ADR-0001 五目录之外）登记 architect 欠账，不静默加条目 | ✅ 采纳（推迟表） |
| **P2-21** `runtime:` 只登记目录 glob，文件级只在理由字段指 ADR-0008 | ✅ 采纳 |
| **P2-22** 理由字段不参与任何机判（显式声明） | ✅ 采纳（Capabilities 的 MUST 隐含；理由字段只供人审） |
| **P2-23** 显式记录「断言面从 4 项缩到 2 项」 | ✅ 采纳（AC 里写明并解释） |
