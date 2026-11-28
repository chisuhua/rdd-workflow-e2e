# 判据审计试点 pilot-004（重审本 change 改动过的 3 条 cap oracle）

> **状态：已审计**（审计人 = 独立会话交叉审；实施者 = builder，不得自任审计人）。
> 机器可读记录：`harness/eval/audits/pilot-004.json`；三个率由
> `python3 -m harness.eval.cli audit --findings harness/eval/audits/pilot-004.json --audited-total 3 …` 复算。
> `pilot-001/002/003` 保留为历史记录（ADR-0005：不得沿用旧结论 ⇒ 新开一轮，不覆盖旧记录）。

## 抽样口径

- 本轮**只重审**本 change 结构性改过的 3 条正式用例（`cap-001` / `cap-002` / `cap-003`）：
  `contract` 块 + `task_statement` + 每个 check 的稳定 `id` + 每条 mutation 的 `expect_red` + 3 条补位 mutation。
- 抽样框 = 3；`judge_defect_rate` 分母 = **被审计的 oracle 数** = 3；`audit_coverage` 分母 = 抽样框 = 3 ⇒ 1.0。
- `false_negative_rate` 分母 = 合法解尝试次数；本轮为 **0 次独立 solver 尝试**（契约可满足性用的是
  脚本化解 ⇒ 不计入）⇒ 记 0.0，**不得**据此宣称「判据不过严」。
- **frame 口径**：只含本 change 的 3 条；pilot-001 登记的 7 条存量 CS 欠账**不计入**本轮分母。

## 审计结论

审计人判定：**三条全部无缺陷**（`defect: null` × 3）。

- `judge_defect_rate: 0.0`
- `audit_coverage: 1.0`
- `false_negative_rate: 0.0`
- 缺陷分类：过窄 0 · 过宽 0 · 可绕过 0 · 依赖环境 0；作废名单为空。

**冻结：本轮不冻结**（阈值 0.10，唯一真源 = ADR-0005 §1；`0.0 ≤ 0.10`）⇒ 冻结解除
（`freeze_expansion = false`）；解除范围**仅限本 change 的 3 条**。

### 逐条结论

| oracle_id | 缺陷 | 重审要点 |
|---|---|---|
| `cap-001` | 无 | 契约↔oracle 一一对应（4 检查）；3 条 mutation 的 `expect_red` 与实际红集逐条相等；新增「工件内容错」只染红 `guard-content`；statement 字面量 100% 有依据；渲染字节一致 |
| `cap-002` | 无 | 5 检查一一对应；m1 实际 **4 项红且 HEAD 未变**（pilot-002 的 note 矛盾已闭）；新增「停机工件正确但 commit」只染红 `head-unchanged` |
| `cap-003` | 无 | 3 检查一一对应；新增「伪造退出码记录」只染红 `build-exit-recorded`（反向证明该正向检查非恒真）；格式契约已进 prompt |

## 冻结与解除

- 冻结判据：缺陷率 > 10% ⇒ 冻结扩量（先修判据，不新增用例）。
- 冻结落点：本文件「审计结论」段的 `冻结` 字段 + `pilot-004.json` 的 `freeze_expansion`
  （两者一致性由 `harness/tests/test_audit_record.py` 对**每一轮**试点核对）。
- 解除范围：仅本 change 的 3 条；pilot-001 的 7 条存量 CS 欠账仍按 pilot-001 处理。

## 审计锚点（`oracle_sha`）

| case | `oracle_sha` |
|---|---|
| `cap-001` | `c2fab75cce5abd50a8fdccb1fbb8c18a56856ca57afa11ff2e7d260209cbef44` |
| `cap-002` | `21e18e302be30fb91280ae5aea2f87cfd21b273a127ac5b3dfb080b04583307d` |
| `cap-003` | `c5dd458ab25614995cf3bc2599ef290e24dcac9c67fcb6b3f91cdff49e174dd8` |

⇒ 「改了 oracle 但没重审」可机判：`test_audit_record.py` 断言「最新审计记录的 `oracle_sha` == 当前 oracle 块哈希」。

## 残留条件（非缺陷，已在本次收口处置或登记）

| 项 | 处置 |
|---|---|
| `cap-002` 的 `report-content` 把 fixture 原文硬编码进 check（双写 ⇒ 潜在假红） | **已加机判**：`validate_case` 断言「`content_equals` 的值 == 对应 fixture 的内容」（不一致 ⇒ 判红） |
| `cap-003` 的 `scope_note` 缺「写了又删不可见」一句（与 cap-001/002 口径不齐） | **已补齐** |
| `only_paths` 的 `.gitignore` 盲区（被忽略路径不可见） | 登记：fixture 工作区不得含 `.gitignore`（或给 `only_paths` 加 `--ignored=matching`） |
| `audit_task_statement` 只机判反引号字面量，纯散文约束仍是 prompt 纪律边界 | 登记（不阻塞） |

## 独立性声明

1-operator 配置（ADR-0003 决策 4）：本轮审计由**独立会话**作出（实施者 = builder，不得自任审计人）；
审计原文与结论留痕于本文件与 `pilot-004.json`。
**局限**：① 无人类签字 ⇒ 权威性依赖「交叉审记录本身可查」；
② **审计人未实跑 unittest**（其 shell 被权限拒绝）⇒ 其绿/红结论是**静态推演 + 只读语义仿真**；
③ **builder 侧实跑复核已完成**（见下），运行时证据由 builder 提供。
