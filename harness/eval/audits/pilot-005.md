# pilot-005 —— P1 再审计（`harness-eval-domain-contraction` 触发）

| 项 | 值 |
|---|---|
| 审计日期 | 2026-12-01 |
| 审计员 | 独立会话审计员（audit subagent；**非用例作者 / 非实施者**）—— ⚠ **静态审读 + 语义推演**（该会话 shell 权限受限，**未能执行 python3**） |
| 用例作者 | builder（实施者） |
| 抽样方法 | **100% 全审 3 条 cap 用例**（不抽样）；`judge_defect_rate` 分母 = **被审计 oracle 数 = 3**；抽样框 = 3（只含本 change 涉及的 3 条 cap 用例；**不含** pilot-001 登记的 7 条存量 CS 用例欠账 —— 那是既有测试套件的欠账，不是本 change 的解除条件） |
| `judge_defect_rate` | **0.0**（分母 3，缺陷 0） |
| `audit_coverage` | **1.0**（3 / 3） |
| `false_negative_rate` | **0.0**，但分母 = **0 次独立 solver 尝试** ⇒ **无信息量**，不得据此宣称「判据不过严」 |
| `freeze_expansion` | **false**（缺陷率 0.0 ≤ 阈值 0.1） |
| 复算命令 | `python3 -m harness.eval.cli audit --findings harness/eval/audits/pilot-005.json --audited-total 3 --sampling-method "100% 全审 3 条 cap 用例"` |

## 审计结论（复算值，与 `pilot-005.json` 逐字段一致）

- `judge_defect_rate: 0.0`
- `audit_coverage: 1.0`
- `false_negative_rate: 0.0`
- **冻结：本轮不冻结**（阈值 0.10，唯一真源 = ADR-0005 §1；`0.0 ≤ 0.10`）⇒ `freeze_expansion = false`。

## 为什么触发本轮（P1）

ADR-0008 决策 4「P1 再审计的触发与范围」：**本 change 的提交区间路径集**（提交历史 ∪ 净差分）命中

- ① `harness/criteria/**` —— `oracle.py::_porcelain_paths` 口径改为「排序 + 去重」（**不改求值域语义**）；
- ③ **评测侧路径解析实现** `harness/eval/projection.py` —— 新增 `committed_paths` 与 baseline fail-closed（**只作用于流程层判定**）。

⇒ 触发判定可机判：`python3 -m harness.eval.cli p1-trigger --paths harness/criteria/oracle.py,harness/eval/projection.py` ⇒ `TRIGGERED`。

## 逐条结论（审计员）

| 用例 | defect | 结论摘要 |
|---|---|---|
| cap-001 | `null` | 4 个 check 均可证伪；`only_paths` 仍取**全工作区**；`_porcelain_paths` 的排序/去重**不可能**改变集合包含判定 ⇒ 任务层语义未变；红集 3/3 与 `expect_red` 逐条相等 |
| cap-002 | `null` | 5 个 check 均有 witness；`projection` 的收窄与 fail-closed **不被任务层 oracle 消费**；哨兵复核成立（只加一条流程工件写 ⇒ 仅 `only-allowed-paths` 红 ⇒ 口径 = 全工作区） |
| cap-003 | `null` | 3 个 check 均可证伪；`must_not_commit=false` ⇒ 无 head 检查，自洽；红集 2/2 相等 |

## 实施者侧实跑证据（与审计员的静态推演**并列，不混同**）

| 证据 | 结果 |
|---|---|
| 变红重跑（8 个 mutation 全量） | `expect_red` 与实测 `red_set` **逐条相等**（cap-001×3 / cap-002×3 / cap-003×2） |
| `cases.mutation_report()` | `red_match_rate = 1.0`、`check_mutation_coverage = 1.0`（8 mutations） |
| 哨兵（`harness/tests/test_eval_domain_sentinel.py`） | reference 解全绿；只多加 `.rddf/state/x.json` ⇒ **仅** `only-allowed-paths` 变红 ⇒ 求值域 = 全工作区（**收缩未激活**） |
| 共享向量（`harness/tests/fixtures/porcelain_paths_vectors.json`） | 判据侧与评测侧对同一输入产出**同一**结果（含排序 / 去重 / rename / 删除 / 引号 / 非 ASCII / 重复项） |

⚠ **诚实边界**：审计员的 python3 执行被权限拒绝 ⇒ 其结论为**源码静态推演**，与实施者实跑一致但**非独立复跑证实**。本记录不把两者混为一谈。

## 审计员登记的**既有**残留面（非本轮引入，不作缺陷判定依据）

- **cap-003**：`out/artifact.txt` 为**悬空符号链接**时，`check_absent` 的 `Path.exists()` 跟随链接返回 `False` ⇒ 该条不红；只有「悬空链接 + commit」（工作区干净使 `only_paths` 绿）才可能构成假绿。
  该面**在本 change 之前即存在**（本次未触及 `check_absent`、未改 `only_paths` 求值域）⇒ **非本次引入**，登记为后续绑定项（本 change 不改判据 ⇒ 不在本轮处理）。
