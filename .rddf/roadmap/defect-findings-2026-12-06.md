# 缺陷记录（2026-12-06 首批）

> 按 `.rddf/roadmap/cross-repo-closure-sop.md` 的记录模板；每条自包含（可只看本文件复现）。
> 采集口径：live DB 只读（`reproducible: false`，无快照哈希、并发写）**只作排序**；
> 复算证据用快照口径（`~/.local/share/rddf-harness/snapshots/c4f1e85c….db`，窗口 2026-10-12 -> 2026-11-19）。

---

## DF-001 role-gate「无法从 edit 的参数解析目标路径」33 次

| 字段 | 值 |
|---|---|
| status | **reopened（2026-12-06 修正：仍在发生）** —— 上游提案已批准**待实施** |
| owner_repo | `~/.config/opencode`（治理面机制） |
| component | `plugins/role-gate.ts` |
| versions | 上游 commit `e07024c` / `57e7223` / `e2eb59f` / `6b7e1e9` / `4a9f2a9`（v2.96） |
| discovery | 分诊管线 `harness/defect_triage.py`（exit 面 + error 面），live DB |
| reproducibility | live（只作排序）；归因靠上游 git 历史与日期分布（可复跑，见 steps） |
| frequency | 历史 33 次（仅旧载体）；**双载体 7 天窗口 50 次**（旧消息 22 + 新诊断 edit 19 + write 9），last_seen **2026-12-05** |
| classification | `product_defect`（管线初判）-> **上游判为模型侧空参数 + 门控 fail-closed（正确行为）** |
| attribution | 根因（上游已定位）：**Provider 发出的工具调用没有参数载荷**（宿主把空串归一为 `{}`）=> 工具带空参数被执行 => 门控 fail-closed 拒绝；另有「宿主 repair 按 `additionalProperties=false` 删路径别名键」的次生根因。⚠ 2026-12-06 实测：**新诊断消息（`role-gate[contract]:`）已上线且仍在拒绝**（12-05 仍 19 次）⇒ 现象**未闭合** |
| known_overlap | 上游改进提案 `role-gate-edit-tool-contract-drift`（`e07024c` 立项 -> `57e7223` 改根因 -> `e2eb59f` **已批准·待实施**）；`6b7e1e9` 已把拒绝改为可行动诊断 |
| steps（复跑） | 1) `python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --json`（看 error_face 的 `product.role-gate-parse`）<br>2) 按会话创建日展开：读 `session_v2.time_created` + `session_message` 中含 `role-gate` 的 tool part |
| expected | 归因到治理面机制/模型侧，且上游有对应提案 |
| actual | 一致：全部 73 次发生在 **2026-11-13 ~ 2026-11-23**，之后零发生；上游提案已存在且已批准 |
| negative_control | 现行 `plugins/role-gate.ts` 的拒绝消息已改为 `role-gate[contract]:` + path 键诊断（`6b7e1e9`）=> 旧消息仅存于历史 |
| impact | 7 天 50 次合法写被拒（用户侧损失）；**缺陷未闭合** |
| fix_surface | 已在上游处置；本仓只回写状态 |
| closure | 上游 `role-gate-edit-tool-contract-drift` 落地后，重跑分诊并确认 `product.role-gate-parse` / `product.role-gate-contract` 在 7 天窗口内**不再增长** |

---

## DF-002 五类低错税：**仍在发生**（2026-12-06 更正）

| 字段 | 值 |
|---|---|
| status | **reopened（原判「归零」是载体重象）** |
| owner_repo | `~/.config/opencode`（prompt / 工具层） |
| classification | `agent_misuse`（模型侧低错） |
| frequency（live 全窗口累计 / 最后发生日） | `No tool named "bash"` 132 / **2026-11-06**；`Invalid arguments for tool`（edit·shell 缺 key）249 / **2026-11-23**；`tool input 不可解析为 JSON` 274 / **2026-11-24**；`commit-gate 必须单独成段` 196 / **2026-11-24**；`role-gate 解析失败` 73 / **2026-11-23** |
| attribution | 部分同上（模型侧根因族）；但 `commit-gate` 类**与模型无关** —— 是 agent 反复用多段命令提交，被门禁按既定规则拒绝（治理面 prompt/工具层可修） |
| expected | 近 7 天内这些类计数为 0 |
| actual | **双载体 7 天窗口：低错 188 次（verdict=present）**。头号 `commit-gate 必须单独成段` **135 次**（累计 368，last_seen 2026-12-05）；`Found 2 matches for oldString` 13；`commit-gate 取不到 shell 命令` 13；`git -C 会换仓` 8；`oldString 相同` 7；`Could not find oldString` 7；`Invalid arguments` 5 |
| steps（复跑） | 同 DF-001 的日期展开；或 `python3 -m harness.defect_triage --db <live> --since-days 14`（**待 DF-003 落地**） |
| impact | 低错税**仍在发生**（7 天 188 次，约 27 次/天）；双载体 + 窗口口径才看得到 |
| closure | open：先修 commit-gate 形态（DF-007），再看其余；报告口径已补（DF-003 已落地） |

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


---

## DF-005 采集面只覆盖一个 parts 载体 ⇒ 结论是「载体重象」（本仓，已修）

| 字段 | 值 |
|---|---|
| status | **closed（已修）** |
| owner_repo | 本仓 |
| component | `harness/defect_triage.py::collect_parts`（原实现只读 `session_message.data` 内嵌 parts） |
| classification | `implementation_gap`（本仓） |
| discovery | DF-002 复盘时发现：本库有两个 parts 载体 —— `session_message.data` 内嵌（老 schema，231,309 行，止于 2026-11-24）与 **`session_part` 表**（新 schema，131,367 行，2026-11-12 → **2026-12-05**）。只读前者 ⇒ 「11-24 起低错归零」是**载体重象**，实际 11-26 / 12-02 / 12-05 每天仍在发生 |
| expected | 采集覆盖**全部载体**并给出覆盖度自检 |
| actual | 已修：双载体合并（按 `(session_id, part.id)` 去重，两载体 part id 同为 `call_*`）+ 报告 `coverage = {session_message, session_part, duplicated, part_table_present, complete}`；无 `session_part` 表时 `complete=false` |
| steps（复跑） | `python3 -m harness.defect_triage --db <live> --since-days 7 --json` ⇒ 看 `coverage`；单测 `CarrierTest` |
| impact | 直接导致 DF-002 的误判（把「看不见」当「已修复」） |
| closure | 已修 + 单测（35 tests）+ 真库复跑（live 7 天窗口低错 188，verdict=present） |

---

## DF-006 规则表漏 `role-gate[contract]:` 新消息形态 ⇒ 分类漏到 unknown（本仓，已修）

| 字段 | 值 |
|---|---|
| status | **closed（已修）** |
| owner_repo | 本仓 |
| component | `harness/defect_triage_rules.json` |
| classification | `implementation_gap`（本仓） |
| discovery | 上游 `6b7e1e9` 把拒绝消息改成 `role-gate[contract]: …`；本仓规则只匹配 `role-gate: 无法` ⇒ 新形态落 `fallback.unknown.error`（7 天窗口 edit 19 + write 9 次） |
| expected | 新形态判为 `product_defect`（owner=opencode / fix_surface=rule） |
| actual | 已修：新增规则 `product.role-gate-contract`（`message_contains: ["role-gate[contract]"]`）+ 单测 |
| closure | 已修（单测 `test_role_gate_contract_message`） |

---

## DF-007 commit-gate 调用形态反复被拒（跨仓候选，归属治理面）

| 字段 | 值 |
|---|---|
| status | **open（跨仓候选，等你决定是否新建会话）** |
| owner_repo | `~/.config/opencode`（治理面） |
| component | `plugins/commit-gate.ts` + `prompts/build.md`（`git commit` 必须单独成段的规则表述） |
| versions | 本仓侧：分诊 `rules_version=2`；治理面 commit 见 `~/.config/opencode` git log |
| discovery | 分诊管线（双载体 · 7 天窗口 · live 只读，不可复算） |
| reproducibility | live（排序用）；复算需快照 —— 治理面缺陷的复现应在治理面仓内做 |
| frequency | **7 天 135 次**（累计 368，last_seen 2026-12-05）≈ 19 次/天；另有形态「取不到 shell 命令」13、「`git -C` 会换仓」8 |
| classification | `agent_misuse`（低错） |
| attribution | ⚠ **2026-12-06 根因更正（读真实被拒命令后）**：被拒命令**绝大多数不是「想边提交边干别的」**，而是**换目录 + 提交**的复合：`cd <repo> && git commit -F - <<'MSG' … MSG`、`cd <repo>; git add <file> && git commit …`、`cd <repo> && git commit -F /tmp/msg.txt`。门禁规则「`git commit` 必须单独成段」（`prompts/build.md` D5⑧）的**存在理由**是「整串以 `git commit ` 开头会让其余段的 permission 档位全部失效」⇒ **前导 `cd` 并不制造该绕过**，但规则仍一并拒绝 ⇒ **agent 没有合规的单次调用形态**（`git -C <repo> commit` 又被另一条规则「`git -C` 会换仓」拒绝）⇒ 只能反复换形态重试 ⇒ 135 次拒绝 ≈ 19 次/天的**往返税** |
| known_overlap | 无既有提案（治理面 git log 未见 commit-form 相关提案） |
| fixture | 用任意 git 仓库：一条含 `&&` 的 `git commit -m ... && echo done` 指令 ⇒ 期望被单独成段规则拒绝；期望「拆成两次调用后成功」 |
| steps | 1) 在治理面仓内准备临时 git 仓库<br>2) 通过 agent 发出多段 `git commit`<br>3) 观察门禁拒绝消息与 agent 的下一次动作 |
| expected | agent 存在**一个合规且被告知**的单次提交形态（例如 `git -C <repo> commit …`，或允许「前导 `cd` + 唯一 `git commit`」） |
| actual | 7 天 135 次拒绝 ⇒ 当前**无合规形态可用**，agent 只能重试 ⇒ 不是「agent 不听话」，是**契约缺一条可行路** |
| negative_control | 单独成段的 `git commit`（会话所在仓）不被拒（当前行为正确）⇒ 门禁无误判，问题在**缺一条可行路** |
| impact | 每次拒绝 = 一轮额外往返 + 提交节奏被打断；每天约 19 次 |
| fix_surface | **三个候选面（需 architect 裁决）**：① **只改 prompt**：告知「换仓用 `git -C`」—— 但 `git -C` 当前被另一规则拒 ⇒ 需同时解该规则；② **放宽门禁规则**：允许「前导单个 `cd <dir>` + 唯一 `git commit`」（不制造前缀绕过）或允许 `git -C <dir> commit`（需评估「换仓」安全意图）；③ **只改拒绝消息**：给出可行动的下一步（沿用 `6b7e1e9` 的可行动诊断先例）—— 治标，不解决「无合规形态」 |
| closure | 治理面改动后，本仓重跑 `--since-days 7` ⇒ `misuse.commit-form` 的 `count_in_window` 显著下降（判据：7 天窗口内 ≤ 5 次；当前 135） |

---

## DF-008 role-gate 目标路径解析失败（跨仓候选，归属治理面机制面）

| 字段 | 值 |
|---|---|
| status | **closed-in-repo（2026-12-06 再更正：上游已实施并归档，本仓无可修项）** —— 残余根因属**上游宿主**与**模型侧** |
| owner_repo | `~/.config/opencode`（治理面机制面 = `plugins/role-gate.ts` / `lib/role-policy.ts`） |
| component | `plugins/role-gate.ts::extractWriteTarget` + 宿主 tool-input-repair |
| versions | 上游：improvement `role-gate-edit-tool-contract-drift`（**已实施 2026-12-01**）→ change `openspec/changes/archive/2026-12-05-role-gate-contract-diagnosis/`（**已归档 2026-12-05**，验收 14/14 PASS，审稿 oracle BLOCK→全闭合 + critic APPROVE_WITH_CONDITIONS）；`6b7e1e9` 新诊断 |
| discovery | 分诊管线（双载体 · 7 天窗口） |
| reproducibility | live（排序用） |
| frequency | **7 天 50 次**（旧消息 22 + 新诊断 edit 19 + write 9），last_seen **2026-12-05** |
| classification | `product_defect` |
| attribution | **上游已确证根因**：① 宿主 tool-input-repair 按 `additionalProperties=false` **删掉路径别名键**（`file_path`/`filePath`/`file`）⇒ 到达门控时只剩 `path`；② Provider 发出的工具调用**没有参数载荷**（宿主归一为 `{}`）⇒ 门控取不到任何路径 ⇒ fail-closed 拒绝（**判定正确**：无目标路径不得放行）。上游据此只改**可行动诊断**（`role-gate[contract]:` + 键状态 + 下一步），**判定语义未动** |
| known_overlap | **上游已实施并归档**（`2026-12-05-role-gate-contract-diagnosis`）—— 本条既不是新缺陷，也不是待实施提案，而是**已实施后的残余现象** |
| steps | 1) 用带参数的 `edit`/`write` 调用触发门控路径解析<br>2) 用**空参数**（`{}`）调用 ⇒ 观察 `role-gate[contract]:` 诊断<br>3) 对照 `pathKey` 诊断行确认别名键是否被 repair 删掉 |
| expected | 合法参数可解析；空参数给出**可行动**诊断（上游已达成：诊断含 `input 类型` / `path 键` 状态 / 下一步） |
| actual | 7 天 50 次**全部是「无 path 键」的调用**（⇒ 拒绝是**正确**行为）；诊断已可行动；**无残余可修项在本仓** |
| negative_control | 带 `path` 的 `edit`/`write` 正常放行（当前行为正确） |
| impact | 无 path 键的写调用被拒（每天约 7 次）—— **属 fail-closed 的应有代价**；真正的成本在「agent 换形态重试」⇒ 与 DF-007 同源 |
| fix_surface | **本仓无**；残余依赖 = ① 上游宿主把路径别名**归一**为 `path`（上游 B2，本仓不可控，上游已登记）② 模型侧不发空参数调用（`4a9f2a9` 模型配置/降级链已处理，属另一问题） |
| closure | **已闭合（在本仓可修范围内）**：上游诊断已落地并归档；本仓重跑 `--since-days 7` 仅作**观测**（不再作为缺陷门） |
