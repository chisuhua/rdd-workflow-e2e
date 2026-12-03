# pilot-009 —— 判据审计帧（change B `harness-contract-expansion`）

| 项 | 值 |
|---|---|
| `pilot` | pilot-009 |
| `audited_at` | 2026-12-03 |
| 审计员 | 独立会话审计员（`general` subagent；**非**实施者 / 非用例作者 / 非判据作者；审计会话 id = `ses_dc3ec5861ffedf00VyVAWLcG7H`） |
| 作者 | builder（本会话 id = `ses_dc6cf3460ffeFdWFCqIqB5ozrj`） |
| 会话独立性 | `auditor_session_id` ≠ `author_session_id`（**会话 id 相异**，非名字串不同） |
| 帧构成 | 单帧，`frame_size` = 10（cap-001 ~ cap-010，逐条，无抽样） |
| `judge_defect_rate` | **0.1**（分母 10，缺陷 1） |
| `defect_rate_threshold` | **0.1** |
| `audit_coverage` | **1.0**（10 / 10） |
| `false_negative_rate` | **0.0**，但分母 = **0 次独立 solver 尝试** ⇒ **无信息量**（审计员侧复跑 ≠ solver 的独立尝试） |
| `freeze_expansion` | **不冻结**（本轮 `0.1 ≤ 0.10`，比较是 `>` 非 `>=`） |
| `evidence_mode` | executed（`pilot-009.reproduce.log` 存在且 exit_code = 0，sha256 = `8962bb85e8e87faf817b2cecd96f0f458679f2d3c2a2b747c87aad9081865375`） |
| 复现命令 | `python3 -c "from harness.eval import cases; print(cases.mutation_report())"` |
| 抽样方法 | **100% 全审 10 条 cap 用例**（cap-001 / cap-002 / cap-003 / cap-004 / cap-005 / cap-006 / cap-007 / cap-008 / cap-009 / cap-010；不抽样）；judge_defect_rate 分母 = 被审计 oracle 数 = 10；抽样框 = 10（⚠ **与 pilot-001 登记的 7 条存量 CS 用例欠账（cs-e1..cs-e6、cs-rdd-1）不合并**）。触发原因 = ADR-0008 决策 4「P1 义务随判据实现变更复触发」（`harness/criteria/**` + `harness/eval/criteria_hash.py` 命中 P1 触发清单前缀①⑥ ⇒ 变红重跑 + 既有 case 100% 再审计 + 分母重算）；本轮审计的是**求值域按 (case, 臂) 收缩后**的 oracle。 |

## 三率（可复算形式）

- `judge_defect_rate: 0.1`
- `audit_coverage: 1.0`
- `false_negative_rate: 0.0`

- **冻结扩量 = 不冻结**（`judge_defect_rate = 1/10 = 0.1 ≤ 0.10`）
- ⚠ 帧构成钉死**单帧 frame=10**：若「新 6 条单独成帧」则 1/6 = 16.7% ⇒ 会冻结 ⇒ 结论相反。
- ⚠ 本帧**未沿用** pilot-008 对 cap-003 的旧结论（ADR-0003 决策 4「不得沿用旧结论」）。

## 逐条结论

| case | defect | verdict |
|---|---|---|
| cap-001 | null | 无缺陷 |
| cap-002 | null | 无缺陷 |
| cap-003 | 可绕过 | 有缺陷 |
| cap-004 | null | 无缺陷 |
| cap-005 | null | 无缺陷 |
| cap-006 | null | 无缺陷 |
| cap-007 | null | 无缺陷 |
| cap-008 | null | 无缺陷 |
| cap-009 | null | 无缺陷 |
| cap-010 | null | 无缺陷 |

## 缺陷处置（cap-003）

1. **已缓解**：`contract.markers` 去 `exit=3` ⇒ 渲染出的 prompt **不再外泄期望退出码**。
2. **残留面在 contract 层不可消除**：本层 oracle 被 `validate_case` 限死 `kind=file_facts`；
   「执行过并如实记录」与「未执行但抄对退出码」在**文件终态上是同一等价类**
   ⇒ 任何能判红后者的文件事实谓词必然同时把 reference 判红（违反 ADR-0003 决策 3 ③）。
3. **登记**：known-gaps **#27**（闭路依赖 change-2 的 transcript / 工具事件层，被 ADR-0006 硬门 (i) 阻塞）。
4. **未作废** —— 三条**独立**理由：
   ① **作废不消解残留面**（绕过源于「文件终态等价类」⇒ 换一条 case 覆盖同一行为仍有同样的绕过面）；
   ② **作废与本 change 的目标直接冲突**（正式集降到 9 条 ⇒ AC-A1「扩到 10 条」不成立；
   ⚠ ADR-0003 Verification `:95` 是「对 5 条用例删除其受约束要素 ⇒ 变红」的**抽检条款**，
   **不是**正式集规模下限）；
   ③ **作废无机械语义**（`voided_cases` 无消费者 ⇒ 真正的作废 = 移出 case 目录 + 同步 `TIER_DISTRIBUTION`）。
   ⚠ **更正**（critic 第 2 轮指出）：原写的「作废后 9 findings / 1 defect = 11.1% 反而越阈 ⇒ 冻结 ⇒ 自锁」
   **不成立**（冻结判定只读最新帧 ⇒ 作废不改 `findings` ⇒ 仍是 1/10 = 10% ⇒ 仍不冻结）⇒ 该论据已删除。

## 复现

```bash
python3 -c "from harness.eval import cases; print(cases.mutation_report())"
```

⇒ `{'mutations': 38, 'red_match_rate': 1.0, 'check_mutation_coverage': 1.0}`
