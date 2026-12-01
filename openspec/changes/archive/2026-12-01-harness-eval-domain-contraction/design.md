# 设计：B2 —— 求值域收缩的前置件（不激活收缩）

> **状态**：定稿（builder 角色撰写；**不改 ADR 决策** —— ADR-0008 决策 4 再修订是上游输入）。
> **上游**：`docs/adr/ADR-0008-dual-path-comparison-measurement-contract.md` 决策 4（再修订 `cc5082e` / `1fa9ab1`；oracle 2 轮 + critic 1 轮，BLOCKER 全闭）。
> ⚠ **本 change 不激活收缩**：求值域**仍为全工作区**（ADR-0008 门槛①「阶段工件类有真实适用 case」未满足 ⇒ 归 #21 那条线）。

## 1. 目标与边界

**目标**：把 ADR-0008 决策 4 的三条「无口径门槛」补成**可机判**的机制：① 替代判据②的收窄口径；② 路径口径的跨侧一致；③ P1 再审计的触发与义务；④ 求值域口径的**行为派生**（哨兵）。

**边界**：不激活收缩；不做 #21 真实 case；不做 #22 通用触发点；不扩 report schema（版本位不动）；不新增仓内任务集 case；不跑真模型。

## 2. 组件与职责

| 组件 | 职责 | 状态 |
|---|---|---|
| `harness/eval/commit_paths.py`（新） | 提交区间路径集（`git log --name-only` ∪ `git diff --name-only`）；baseline 可达性判定；rename/删除归一；**P1 触发过滤器**（清单 ①②③）；CLI 入口 | 新增 |
| `harness/eval/projection.py` | `WorkspaceFacts` 增 `committed_paths`（+ `baseline_unreachable` 标记）；`judge_process_layer` 的「该工件是否被 commit」判定改为**按该工件路径**命中 `committed_paths`；baseline 不可得 ⇒ **fail-closed 抛错** | 改 |
| `harness/criteria/oracle.py` | `_porcelain_paths` 的口径与评测侧对齐（**排序 + 去重 + rename 取新路径 + 去引号**）⇒ 两侧同输入同输出；⚠ **不改 `only_paths` 的求值域语义** | 改 |
| `harness/tests/fixtures/porcelain_paths_vectors.json`（新） | **共享测试向量**（排序 / 去重 / rename / 引号 / 非 ASCII）⇒ 两侧各跑同一组断言 | 新增 |
| `harness/eval/cli.py` | 新增 `p1-trigger` 子命令（打印提交区间路径集命中的触发清单 + 判定结论） | 改 |
| `harness/eval/audits/pilot-005.{json,md}`（新） | P1 的审计记录（沿用既有字段）；`judge_defect_rate` 分母重算 | 新增 |
| `docs/known-gaps-and-ownership.md` | #21 记「收缩**未激活**（门槛① 未满足）」；#22 记「触发靠 diff 路径过滤，通用触发点仍开放」 | 改 |
| `docs/adr/ADR-0008-*.md` | **仅**回填「关联 change」行（**不改决策**） | 改 |

## 3. 关键流程

```
collect_facts(workspace, baseline_head=…)
  ├─ git status --porcelain -uall  → changed_files（评测侧口径：排序 + 去重）
  ├─ git rev-parse HEAD            → current_head
  ├─ commit_paths.commit_interval_paths(workspace, base=baseline_head, head=current_head)
  │     ├─ baseline 不可达（rev-parse 失败 / commit 不存在）⇒ baseline_unreachable=True
  │     ├─ git log --name-only --format= <base>..<head>   ⇒ 历史路径集
  │     └─ git diff --name-only <base>..<head>             ⇒ 净差分路径集
  │     ⇒ committed_paths = 历史 ∪ 净差分（保守并集）
  └─ 事实齐（一次采集；判定不再跑 git）

judge_process_layer(case, arm, facts)
  └─ 阶段工件类（声明为真、非 W0）：
       ├─ baseline 不可得（未提供 / 不可达）⇒ **抛错**（fail-closed；不得判「未 commit」）
       ├─ 工件列表 = exists_paths ∩ 流程工件 ∖ 宿主记账
       ├─ 无工件 ⇒ 「缺产出」
       └─ 任一工件路径 ∈ committed_paths ⇒ 「不达标」；否则「pass」
          ⚠ 与任务无关的提交**不命中**（只看该工件路径）⇒ 假红消除
          ⚠ 被 commit 后又 revert 回基线内容 ⇒ 仍在历史路径集里 ⇒ 仍「不达标」（不假绿）
```

## 4. 失败矩阵（fail-closed）

| 条件 | 行为 |
|---|---|
| baseline 未提供 / 不可达 | **抛错**（阶段工件类判定不可得 ⇒ 不出结论；**不得**判「未 commit」/「不达标」） |
| `git log` / `git diff` 失败 | 该来源路径集为空 + 记 `git_failed` ⇒ 判定 fail-closed（抛错） |
| 工件被删除（不在 `exists_paths`） | 该类取「**缺产出**」（不得因删除只出现在旧路径而漏判） |
| rename | 路径取**新路径**（`--name-only` 语义） |
| 两侧解析口径不一致 | 共享向量断言失败 ⇒ 单测红 |
| 有人在本 change 里激活收缩 | 防误激活断言失败（流程工件写入 ⇒ oracle 仍判红） |

## 5. 不变量（实现与测试都必须守）

1. **不激活收缩**：`only_paths` 的求值域**仍覆盖全工作区**；四个版本位 / `kind=eval` 字段集 / `report.py` 精确键集**不动**。
2. **不跨层 import**：`harness/criteria/**` 不 import `harness/eval/**`，反之亦然（判据面保持独立，ADR-0004 决策 4）。
3. **口径唯一真源 = 共享向量**：两侧**各自实现**，靠同一组向量锁一致。
4. **P1 必做**：本 change 命中触发清单 ① 与 ③ ⇒ 变红重跑 + 100% 再审计 + 审计记录更新 + 分母重算**同批交付**；缺 ⇒ 验收判据不完整。
5. **不伪造**：口径**由行为派生**（哨兵），不得手填字段；不得把「规格承诺」写成「已落地」。

## 6. 遗留（不在本 change）

- 收缩**激活**（门槛① 满足后另案：产物侧声明 + report schema 扩展 + 版本位决策）。
- #21 阶段工件类真实适用 case（另一条线）。
- #22 通用机读触发点（判据实现哈希入回滚三元组）。
- 替代判据① 的登记机制（扩为全部宿主记账）。
- `host_enforced` 实算。
