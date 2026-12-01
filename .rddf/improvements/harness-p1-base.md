---
优先级: P1
来源: "ADR-0008 决策 4「P1 再审计的触发与范围」2026-12-01 再修订 ⑤（规格承诺 · 未落地）+ known-gaps #22 + planner-handoff next_sprint_candidates（harness-p1-base）"
阶段: phase-2
分类: harness
类型: feature
状态: "✅ **已完成并归档**（2026-12-01 归档）"
---

**优先级**: P1 | **来源**: ADR-0008 决策 4（2026-12-01 再修订 ⑤）· known-gaps #22 · planner-handoff
**阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/adr/ADR-0008-dual-path-comparison-measurement-contract.md` 决策 4（「本 ADR 新增义务的落地状态」行 ③）
**归档**: ✅ 2026-12-01 —— `openspec/changes/archive/2026-12-01-harness-p1-base/`（13 条 AC 全通过；628 单测全绿）

## Why

ADR-0008 决策 4 要求 P1 触发判定**必须**用 `p1-trigger --base` **自算**提交区间，
`<base>` **只**用 `merge-base origin/master HEAD`，**不接受**「change 记录里的快照」。

**现状**：CLI 只有 `--paths` 且**必填**；触发清单只有 2 项（缺 ADR 明文的 ④⑤⑥）
⇒ 「case 或其 oracle 变更后必须重跑变红」（ADR-0003 决策 3 第 5 条）**没有机读触发点**，
实施者既可漏列路径、也可喂不相关的路径集 ⇒ 义务可被无声跳过。

ADR 自己点名了这个失败模式：「实施者可挑一个**晚于**判据改动的 SHA ⇒ 完全不触发
⇒ 恰好违反元数据行一般原则①」。

## What Changes

- `harness/eval/commit_paths.py`：`resolve_p1_base(workspace)`（**唯一**口径 `merge-base origin/master HEAD`，
  **不接受** base 入参、远端/分支名不暴露覆盖开关）+ `BaseResolutionError`（fail-closed）
  + 触发清单增 ④ `harness/eval/cases.py` / ⑤ 宿主写面清单 / ⑥ `harness/eval/criteria_hash.py`。
- `harness/eval/cli.py`：`p1-trigger` **义务入口**（默认 / `--base`）自算区间；
  `--paths` **降为调试入口**（输出标注「不作义务判定」）；两者互斥；base 不可解析 ⇒ 退出码 2
  且**不输出** `NOT TRIGGERED`。
- 测试 12 条（base 解析 / 不可解析 fail-closed / 清单三项 / revert-only 仍触发 /
  无关提交不触发 / CLI 两模式 / 互斥）。
- 台账：known-gaps #22 + ADR-0008「落地状态」行（**事实性回填 · 非决策变更**）。

## Acceptance

- [x] AC-1…AC-13（13 条）逐条通过 —— 详见 `.rddf/reviews/harness-p1-base-verify.md`
      （验收 13/13 PASS；628 单测全绿；`openspec validate --all` 1 passed）。

## Capabilities

- P1 义务的触发判定从「人喂路径」变为**自算提交区间** ⇒ 实施者无法通过挑 base 绕过 P1。
- 触发清单覆盖 ADR-0008 决策 4 明文的**六项**。

## Impact

- 不影响判据语义 / 报告 schema / 版本位 / 既有 run 的可比性。
- **行为变化**：触发入口从 `--paths` 迁到自算；既有 `--paths` 调用仍可用但多一行调试警告
  ⇒ 历史审计记录**不回改**（历史快照不改写）。
- **已知边界**：`<base>` 依赖 `origin/master` 存在 ⇒ 无远端的检出 ⇒ **fail-closed**（退出码 2）
  ⇒ 触发判定不可得，不得按「未触发」放行。
- **遗留**：P1 机制自身（`commit_paths.py` / `cli.py`）不在触发清单内 ⇒ 改机制不触发 P1
  ⇒ 登记 known-gaps #22 ④（扩清单属 architect 决策）。
