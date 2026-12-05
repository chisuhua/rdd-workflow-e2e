# 缺陷记录（2026-12-06 首批）

> 按 `.rddf/roadmap/cross-repo-closure-sop.md` 的记录模板；每条自包含（可只看本文件复现）。
> 采集口径：live DB 只读（`reproducible: false`，无快照哈希、并发写）**只作排序**；
> 复算证据用快照口径（`~/.local/share/rddf-harness/snapshots/c4f1e85c….db`，窗口 2026-10-12 -> 2026-11-19）。

---

## DF-001 role-gate「无法从 edit 的参数解析目标路径」33 次

| 字段 | 值 |
|---|---|
| status | **closed（已在上游闭合，不另立）** |
| owner_repo | `~/.config/opencode`（治理面机制） |
| component | `plugins/role-gate.ts` |
| versions | 上游 commit `e07024c` / `57e7223` / `e2eb59f` / `6b7e1e9` / `4a9f2a9`（v2.96） |
| discovery | 分诊管线 `harness/defect_triage.py`（exit 面 + error 面），live DB |
| reproducibility | live（只作排序）；归因靠上游 git 历史与日期分布（可复跑，见 steps） |
| frequency | 33 次（错误面）；同族 role-gate 拒绝合计 73 次 |
| classification | `product_defect`（管线初判）-> **上游判为模型侧空参数 + 门控 fail-closed（正确行为）** |
| attribution | 根因：**Provider 发出的工具调用没有参数载荷**（宿主把空串归一为 `{}`）=> 工具带空参数被执行 => 门控 fail-closed 拒绝。上游另有「宿主 repair 按 `additionalProperties=false` 删路径别名键」的次生根因 |
| known_overlap | 上游改进提案 `role-gate-edit-tool-contract-drift`（`e07024c` 立项 -> `57e7223` 改根因 -> `e2eb59f` **已批准·待实施**）；`6b7e1e9` 已把拒绝改为可行动诊断 |
| steps（复跑） | 1) `python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --json`（看 error_face 的 `product.role-gate-parse`）<br>2) 按会话创建日展开：读 `session_v2.time_created` + `session_message` 中含 `role-gate` 的 tool part |
| expected | 归因到治理面机制/模型侧，且上游有对应提案 |
| actual | 一致：全部 73 次发生在 **2026-11-13 ~ 2026-11-23**，之后零发生；上游提案已存在且已批准 |
| negative_control | 现行 `plugins/role-gate.ts` 的拒绝消息已改为 `role-gate[contract]:` + path 键诊断（`6b7e1e9`）=> 旧消息仅存于历史 |
| impact | 33 次合法写被拒（用户侧损失）；**无未修缺陷** |
| fix_surface | 已在上游处置；本仓只回写状态 |
| closure | 复测口径 = 上游 `role-gate-edit-tool-contract-drift` 落地后，重跑分诊并确认 `product.role-gate-parse` 计数不再增长（当前窗口已零增长） |

---

## DF-002 五类低错税：2026-11-24 起归零

| 字段 | 值 |
|---|---|
| status | **closed（历史存量，非当前债）** |
| owner_repo | `~/.config/opencode`（prompt / 工具层） |
| classification | `agent_misuse`（模型侧低错） |
| frequency（live 全窗口累计 / 最后发生日） | `No tool named "bash"` 132 / **2026-11-06**；`Invalid arguments for tool`（edit·shell 缺 key）249 / **2026-11-23**；`tool input 不可解析为 JSON` 274 / **2026-11-24**；`commit-gate 必须单独成段` 196 / **2026-11-24**；`role-gate 解析失败` 73 / **2026-11-23** |
| attribution | 同 DF-001 的模型侧根因族（provider 工具调用参数漂移）=> 由上游模型配置/降级链与门控诊断升级（`4a9f2a9`、`6b7e1e9`）收敛 |
| expected | 近 14 天内这些类计数为 0 |
| actual | **2026-11-24 至今（13 天）五类全部零发生** |
| steps（复跑） | 同 DF-001 的日期展开；或 `python3 -m harness.defect_triage --db <live> --since-days 14`（**待 DF-003 落地**） |
| impact | 低错税已不再发生；**聚合口径会把历史存量误当当前债** |
| closure | 已闭合（现象消失）；但报告口径需补时间维度（见 DF-003） |

---

## DF-003 分诊管线缺「近期窗口」维度（本仓缺陷）

| 字段 | 值 |
|---|---|
| status | **open（本仓，待修）** |
| owner_repo | 本仓（`rdd-workflow-e2e`） |
| component | `harness/defect_triage.py` |
| classification | `implementation_gap`（本仓） |
| discovery | DF-002 复盘时发现：报告只有全窗口聚合，无法回答「最近还犯吗」 |
| expected | 报告给出「近期窗口（默认 14 天）」的低错清单 + 每个低错类的「最后发生日」 |
| actual | 缺；`--since-days` 未实现；无「最后发生日」字段 |
| steps（复跑） | `python3 -m harness.defect_triage --db <live> --since-days 14 --json`（当前报 unrecognized argument） |
| impact | 排序会把 11 月存量当今天的问题（本次差点据此开跨仓修复） |
| fix_surface | 本仓 `harness/defect_triage.py` + 规则表（新增 `recent_window_days`） |
| closure | 新增 `--since-days` + `last_seen` 字段 + 单测；分诊报告给「本窗口是否仍有低错」结论位 |

---

## DF-004 exit 面在「分段数组」形态下漏排除代理脚本（本仓缺陷，已修）

| 字段 | 值 |
|---|---|
| status | **closed（已修，2026-12-06）** |
| owner_repo | 本仓 |
| component | `harness/defect_triage.py::collect_exit_face` |
| classification | `implementation_gap`（本仓） |
| discovery | 真库实跑：live 报 `product.exit-traceback` **27** 条（另一口径 31），逐条看含 `File "<stdin>"` 的代理 inline 脚本 |
| expected | 代理 inline/scratch 脚本（`File "<stdin>"` / `File "<string>"` / `/tmp/opencode/*.py`）一律排除 |
| actual | `state.content` 在本库是**分段数组** `[{"type":"text","text":...}]`；旧实现用 `json.dumps` 兜底 => 引号被转义成 `\"<stdin>\"` => 正则匹配不到 => 漏排除 |
| steps（复跑） | 单测 `harness.tests.test_defect_triage.FacesTest.test_exit_face_skips_list_shaped_inline_script`；真库：`python3 -m harness.defect_triage --db <live> --json` |
| **修复前后（live 实测）** | 修前：`rdd_nonzero=115`、`product.exit-traceback=27`；修后：`rdd_nonzero=88`、**`product.exit-traceback=0`**（27 条全是代理 inline 脚本被误报） |
| fix_surface | 新增 `_tool_output_text()`：数组形态按 `type=="text"` 拼接；保留字符串/兜底分支 |
| impact | 误把代理脚本失败报成产品缺陷（= 冤枉上游） |
| closure | 已修 + 单测覆盖（21 tests OK；全量 757/757 OK）；live 复跑确认误报清零 |
