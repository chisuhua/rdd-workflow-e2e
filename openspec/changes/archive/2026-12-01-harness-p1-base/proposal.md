# harness-p1-base

**优先级**: P1

## Why

ADR-0008 决策 4「P1 再审计的触发与范围」（2026-12-01 再修订 ⑤）要求：P1 触发的判定**必须**用
`p1-trigger --base` **自算**提交区间，`<base>` **只用** `merge-base origin/master HEAD`，
且 **不接受**「change 记录里的快照」。

**现状（实测）**：`harness/eval/cli.py` 的 `p1-trigger` 只有 `--paths` 且**必填**；
`harness/eval/commit_paths.py:20` 的 `P1_TRIGGER_PREFIXES` 只有 2 项
（① `harness/criteria/` ③ `harness/eval/projection.py`），**缺** ADR 要求的
④ `harness/eval/cases.py` ⑤ 宿主写面清单 ⑥ `harness/eval/criteria_hash.py`。

⇒ **P1 义务当前只能靠「人记得列任务」履行**，而 ADR 自己点名了这个失败模式：

> 「实施者可挑一个**晚于**判据改动的 SHA ⇒ 完全不触发 ⇒ 恰好违反元数据行一般原则①」

现状下 `--paths` 是**唯一**入口 ⇒ 实施者既可以漏列路径、也可以喂一个不相关的路径集
⇒ 「case 或其 oracle 变更后必须重跑变红」（ADR-0003 决策 3 第 5 条）**没有机读触发点**。

**归属**：规范来源 = ADR-0008 决策 4（**已定案的规格承诺 · 未落地**）⇒ 本 change 是
**实现缺口**，**不改任何 ADR 决策**。拆案依据 =
`openspec/changes/archive/2026-12-01-harness-stage-artifact-case/proposal.md:36`
（「`p1-trigger --base` ⇒ 独立小 change」）+ `known-gaps #22`。

## What Changes

**In Scope**:

- `harness/eval/commit_paths.py`
  - 新增 `resolve_p1_base(workspace)`：`<base>` = **唯一**口径 `git merge-base origin/master HEAD`；
    **函数不接受 base 入参** ⇒ 调用方无处塞「人挑的快照」；
  - 新增 `BaseResolutionError`（`<base>` 不可解析 ⇒ **fail-closed**，不按「未触发」处理）；
  - `P1_TRIGGER_PREFIXES` 增三项：④ `harness/eval/cases.py` ⑤ `harness/eval/host_state_allowlist.json`
    ⑥ `harness/eval/criteria_hash.py`。
- `harness/eval/cli.py`
  - `p1-trigger` 的**义务入口** = 自算区间（无参数或 `--base`）；
  - `--paths` **降为调试入口**（输出 `mode: paths` + 显式「不作义务判定」警告）；
    与 `--base` 互斥（同时给 ⇒ 用法错 ⇒ 退出码 2）；
  - base 不可解析 ⇒ 退出码 2 且**不输出** `NOT TRIGGERED`。
- 测试 `harness/tests/test_commit_paths.py`：新增 base 解析 / fail-closed / revert-only /
  无关提交 / 清单三项 / CLI 两模式。
- 文档台账：`docs/known-gaps-and-ownership.md` #22；ADR-0008「本 ADR 新增义务的落地状态」行
  +「关联 change」行（**事实性回填 · 非决策变更**）。

**Out of Scope**:

- **不激活**求值域收缩（ADR-0008 决策 4 激活 = 另一个 change）；
- **不改** P1 义务的**内容**（变红重跑 + 100% 再审计 + 分母重算）—— 本 change 只做**触发判定**；
- **不把** `harness/eval/commit_paths.py`（P1 机制自身）加入触发清单 —— 触发清单是 ADR 决策 4
  明文列举的六项，扩清单属 architect 决策 ⇒ 登记为 backlog（见 AC-13）；
- **不做** #22 的「判据实现哈希纳入回滚三元组」—— 那是**另一族**（哈希方案），与本 change 同族但不同项；
- **不改**任何判据语义 / 报告 schema / 版本位。

## Acceptance

- [ ] **AC-1 `<base>` 唯一口径**：`resolve_p1_base(workspace)` **只**跑 `git merge-base origin/master HEAD`；
      函数签名**不接受** base / ref 入参（调用方无处塞快照）；常量 `P1_BASE_REMOTE="origin"` /
      `P1_BASE_BRANCH="master"` 写死在模块内，**不暴露** CLI 覆盖开关。
- [ ] **AC-2 base 不可解析 ⇒ fail-closed**：无 `origin/master`（或 merge-base 失败）⇒
      抛 `BaseResolutionError`；CLI ⇒ **退出码 2** 且输出**不含** `NOT TRIGGERED`
      （不得看起来像「无需 P1」）。
- [ ] **AC-3 义务入口自算区间**：`p1-trigger`（无参数）⇒ 自算 base + 提交区间路径集
      （提交历史 ∪ 净差分）⇒ 输出 `mode: base` + `base: <sha>` + 命中路径 + `TRIGGERED` / `NOT TRIGGERED`。
- [ ] **AC-4 `--paths` 降为调试入口**：`--paths` 模式 ⇒ 输出含 `mode: paths` 与
      「不作义务判定」字样；`--base` 与 `--paths` 同时给 ⇒ **用法错 ⇒ 退出码 2**。
- [ ] **AC-5 触发清单增三项**：④ `harness/eval/cases.py` ⑤ `harness/eval/host_state_allowlist.json`
      ⑥ `harness/eval/criteria_hash.py` 各自命中；清单外路径（如 `harness/eval/cli.py`）仍**不**命中。
- [ ] **AC-6 revert-only 仍触发**（base 模式）：构造「提交判据文件后 revert」⇒ 区间路径集仍含该路径
      ⇒ `TRIGGERED`（证明用的是提交历史 ∪ 净差分，不是纯净差分）。
- [ ] **AC-7 无关提交不触发**：区间只含无关文件 ⇒ `NOT TRIGGERED`（不因「HEAD 移动」而假红）。
- [ ] **AC-8 单测覆盖**：新增用例覆盖 AC-1…AC-7（含 CLI 端到端，两种模式 + fail-closed 退出码）。
- [ ] **AC-9 文档台账**：`known-gaps #22` 补「`--base` 自算已落地」+「触发清单增三项已落地」；
      ADR-0008「本 ADR 新增义务的落地状态」行把 ③ 移入「已落地」（并更正 ⑥⑦⑧ 的落地状态，
      引 `harness-stage-artifact-case`）+「关联 change」行回填本 change —— 全部标注
      「**事实性回填 · 非决策变更**」。
- [ ] **AC-10 版本位不动**：`METRICS_VERSION` / `report.SCHEMA_VERSION` / `TRACE_VERSION` /
      `manifest_version` 四处**逐字不变**（本 change 不碰判据语义与报告 schema）。
- [ ] **AC-11 全量回归**：`python3 -m unittest discover -s harness/tests -t .` ⇒ **0 失败**
      （用例数 ≥ 616 + 本 change 新增数）。
- [ ] **AC-12 遗留清扫**：本 change 触及的文件内 **TODO / FIXME / XXX / HACK = 0**、
      注释掉的代码 = 0、临时调试日志 = 0、被 skip 的测试 = 0。
- [ ] **AC-13 自身触发判定留痕**：本 change **不命中**触发清单（改了 `commit_paths.py` / `cli.py`，
      二者不在 ADR 明文的六项内）⇒ 记录该事实，并把「**P1 机制自身不在触发清单内 ⇒
      改机制不触发 P1**」登记为 known-gaps #22 的开放项（**不得**在本 change 擅自扩清单）。

## Capabilities

- P1 义务的触发判定从「人喂路径」变为**自算提交区间**（`merge-base only` + fail-closed）⇒
  实施者无法通过挑 base 绕过 P1。
- 触发清单覆盖 ADR-0008 决策 4 明文的**六项**（① 判据实现 ③ 路径解析 ④ case 语义
  ⑤ 宿主写面清单 ⑥ 哈希口径）。

## Impact

- **不影响**判据语义、报告 schema、版本位、既有 run 的可比性（本 change 只动**判定触发器**）。
- **行为变化**：P1 触发的判定入口从 `--paths` 迁到**自算**；既有以 `--paths` 记录的调用
  （如 `harness/eval/audits/pilot-005.md`）**保留可用**，但输出多一行 `mode: paths` 警告 ⇒
  历史审计记录**不回改**（历史快照不改写）。
- **已知边界**：`<base>` 依赖 `origin/master` 存在 ⇒ 无远端的检出（如 CI 的 PR 浅克隆）
  ⇒ **fail-closed**（退出码 2）⇒ 触发判定**不可得**，须显式处理，不得按「未触发」放行。
