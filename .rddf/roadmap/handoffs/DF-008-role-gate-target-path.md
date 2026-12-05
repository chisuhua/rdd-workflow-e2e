# Handoff Brief — DF-008 role-gate 目标路径解析失败（合法写被拒）

> 面向**在 `~/.config/opencode` 仓新建会话**执行；本仓（评测面）只提供证据，不代改。
> 记录全文：`.rddf/roadmap/defect-findings-2026-12-06.md` §DF-008。
> ⚠ 本条**不是新缺陷**：上游已有提案 `role-gate-edit-tool-contract-drift`（`e07024c` 立项 → `57e7223` 改根因 → `e2eb59f` **已批准·待实施**）。本 brief 是它的**独立复现 + 量化**。

## 1. defect_id / owner_repo

- `defect_id`: **DF-008**
- `owner_repo`: `~/.config/opencode`（治理面**机制面** ⇒ builder 角色；若改 prompt 面则 architect）
- `component`: `plugins/role-gate.ts::extractWriteTarget`（+ 宿主 tool-input-repair）
- 严重度: 7 天 **50 次**（edit 19 + write 9 + 旧消息 22），last_seen **2026-12-05**

## 2. repro（命令 + 期望/实际 + 版本 pin）

- 现象（**两种消息形态并存**，说明诊断已升级但问题未解）:
  - 旧: `role-gate: 无法从 edit 的参数解析目标路径（工具契约变更？）⇒ 拒绝写类调用（fail-closed）`
  - 新: `role-gate[contract]: 无法从 edit 的参数解析目标路径 ⇒ 拒绝写类调用（fail-closed）`（带 `input 类型` / `path 键` 诊断行）
- 期望: **带 `path` 的合法 `edit`/`write` 正常放行**；空参数调用给出**可行动**诊断且不阻断合法写
- 实际: 7 天 50 次被拒；**「合法写是否被误拒」本仓无法区分**（缺字段级归因）⇒ 需治理面侧确认
- 复现（治理面仓内）:
  1. 用**带 `path`** 的 `edit`/`write` 调用 ⇒ 观察是否放行（阴性对照）
  2. 用**空参数**（`{}`）调用 ⇒ 观察 `role-gate[contract]:` 诊断
  3. 读诊断里的 `path 键` 行 ⇒ 确认别名键（`file_path` / `filePath` / `file`）是否被宿主 repair 删掉
- 版本 pin: `git -C ~/.config/opencode rev-parse HEAD` + 提案 `role-gate-edit-tool-contract-drift` 的当前状态

## 3. scope（允许改什么）

- 落地 `role-gate-edit-tool-contract-drift` 提案（该提案已批准 ⇒ 实施动作）
- `~/.config/opencode/plugins/role-gate.ts`（目标路径解析 / 空参数形态的处置）
- 必要时 `~/.config/opencode/lib/role-policy.ts`（写集解析路径一致性）

## 4. non_goals（不要做什么）

- 不要**放宽 fail-closed**（判据资产不可读不可写是硬要求）
- 不要改 `rdd-workflow-e2e` 仓
- 不要在本仓用「排除该错误」的方式让它消失（那是拿掉温度计说退烧）
- 不要顺手动 `commit-gate`（那是 DF-007，另案）

## 5. acceptance（修复 + 测试 + commit + 复测方法）

- 修复: 带 `path` 的 `edit`/`write` **零误拒**；空参数形态的拒绝消息可行动（给出下一步写法）
- 测试: 回归用例（带 path 放行 / 空参数拒绝且消息可操作）
- commit: 单一 commit，并回填提案的落地状态与 AC 映射
- 复测方法: 本仓跑 `python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --since-days 7 --json` ⇒ 看 `product.role-gate-parse` / `product.role-gate-contract` 的 `count_in_window` **不再增长**（判据：7 天窗口内 ≤ 2 次）

## 6. return（请回什么）

- commit sha + 落地了提案的哪几项
- 回归证据 + 「合法写是否被误拒」的结论（这是本仓最需要的未知量）
- **归因修正**（若根因与上游记录的「宿主 repair 删别名键」不同 ⇒ 直接说，给证据）
- 是否与 DF-007 耦合（agent 换写工具 / 改多段命令的连锁反应）
