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

## DF-007 commit-gate 调用形态反复被拒（跨仓候选，归属治理面）—— **已修（治理面），复测窗口待开**

| 字段 | 值 |
|---|---|
| status | **fixed（治理面 `~/.config/opencode` commit `3cf6dde`，2026-12-06）；复测窗口待开**（窗口起点 = 该 commit 之后的新会话） |
| owner_repo | `~/.config/opencode`（治理面） |
| component | `lib/commit-gate.ts`（拒绝**消息层**，本次改点）+ `plugins/commit-gate.ts`（判定对象 = shell `workdir`，**未改**）+ `prompts/build.md`（D5⑧ 表述，**未改**） |
| versions | 本仓侧：分诊 `rules_version=1`、`rules_sha256=8063bed3…`（2026-12-06 复测口径）；治理面 commit `3cf6dde`（分支 `master`） |
| discovery | 分诊管线（双载体 · 7 天窗口 · live 只读，不可复算） |
| reproducibility | live（排序用）；复算需快照 —— 治理面缺陷的复现应在治理面仓内做 |
| frequency | **修复前：7 天 135 次**（累计 368，last_seen 2026-12-05）≈ 19 次/天；**修复后同口径复测（2026-12-06T23:5xZ，`by_rule` 口径）**：`misuse.commit-form` 规则窗口内合计 **168** = **legacy-compound 115**（旧「必须单独成段」文案，即 DF-007 的目标形态；累计 370）+ **other-commit-gate 49**（其它闭口文案：取不到 shell 命令 / `git -C` 换仓 / 解释器闭口 / 命令替换 …；累计 151）+ **actionable 4**（**新文案已在线上出现**：compound:leading-other 2 / trailing 1 / cd-prefix 1 ⇒ 修复已生效且前缀可机判）⇒ **115 vs 135 的差值来自窗口滚动**（最早样本出窗），**不是修复效果**（治理面 commit 当分钟才落地） |
| classification | `agent_misuse`（低错） |
| attribution | ⚠ **2026-12-06 根因更正（读真实被拒命令后）**：被拒命令**绝大多数不是「想边提交边干别的」**，而是**换目录 + 提交**的复合：`cd <repo> && git commit -F - <<'MSG' … MSG`、`cd <repo>; git add <file> && git commit …`、`cd <repo> && git commit -F /tmp/msg.txt`。门禁规则「`git commit` 必须单独成段」（`prompts/build.md` D5⑧）的**存在理由**是「整串以 `git commit ` 开头会让其余段的 permission 档位全部失效」⇒ **前导 `cd` 并不制造该绕过**，但规则仍一并拒绝 ⇒ **agent 没有合规的单次调用形态**（`git -C <repo> commit` 又被另一条规则「`git -C` 会换仓」拒绝）⇒ 只能反复换形态重试 ⇒ 135 次拒绝 ≈ 19 次/天的**往返税** |
| attribution（治理面回执 · oracle 确证） | 旧文案把「命令内部换目录」误归因为「整串前缀匹配」⇒ agent 被引向错误修正方向（改形态 / 把 commit 挪到最前）⇒ 反复重试。**合规出路本就存在**（ADR D9⑪：判定对象以 shell 的 `workdir` 为准 ⇒ `workdir` 参数 + 单段 `git commit`），只是**文案从未告知** ⇒ 缺陷形态 =「**契约缺一条可行路（告知层面）**」，**不是判定错误** |
| known_overlap | 无既有提案（治理面 git log 未见 commit-form 相关提案） |
| fixture | 用任意 git 仓库：一条含 `&&` 的 `git commit -m ... && echo done` 指令 ⇒ 期望被单独成段规则拒绝；期望「拆成两次调用后成功」 |
| steps | 1) 在治理面仓内准备临时 git 仓库<br>2) 通过 agent 发出多段 `git commit`<br>3) 观察门禁拒绝消息与 agent 的下一次动作 |
| expected | agent 存在**一个合规且被告知**的单次提交形态（例如 `git -C <repo> commit …`，或允许「前导 `cd` + 唯一 `git commit`」） |
| actual（修复前） | 7 天 135 次拒绝 ⇒ 当前**无合规形态可用**，agent 只能重试 ⇒ 不是「agent 不听话」，是**契约缺一条可行路** |
| actual（修复后） | 门禁**仍拒**同样形态（判定矩阵与 `detail` 逐字未动）⇒ 拒绝**次数**的下降取决于 agent 是否照做（消息已给出下一步）；但「合规形态是否存在 + 是否被告知」这层缺陷**已闭合**（出路存在且写在拒绝消息里） |
| live 首批新文案样本（2026-12-07 取证 · `session_part` 只读） | **跨会话、非本仓**两条：① `cd /workspace/project/CppHDL && git commit -m "docs(c-b6): …"`（`keys=[command, timeout]` ⇒ **没带 `workdir`**）；② `cd /workspace/project/CppTLM`**换行**`git commit -m "docs(adr): ADR-X.23 …"` ⇒ 两条均返回新消息 `commit-gate[compound:cd-prefix]`。**三点结论**：(a) 新文案已在其他会话上线 ✔；(b) agent 的**首发形态仍是「cd + commit」**（其一完全没用 `workdir` 参数）⇒ **实证行为判据必须靠提示层对齐才达标**（只改被拒后的消息不够）；(c) 本会话自己也写了 `cd X && git commit`（同时传了 `workdir`）⇒ 门禁判定**准确、非误报** |
| negative_control | 单独成段的 `git commit`（会话所在仓）不被拒（当前行为正确）⇒ 门禁无误判，问题在**缺一条可行路** |
| impact | 修复前：每次拒绝 = 一轮额外往返 + 提交节奏被打断；每天约 19 次 |
| fix_surface（**已定案**） | **采纳 ③「只改拒绝消息」**（oracle 排除 ①②）：① 只改 prompt（告知 `git -C`）—— `git -C` 另有一条规则拒 ⇒ 需同时解；② 放宽门禁（放行「前导 `cd`」或「`git -C`」）—— **打穿判定对象不变量**（门禁无法从 argv 推出实际仓：可叠加 `--git-dir` / `--work-tree` / `GIT_INDEX_FILE`），且 4 条 live 样例**全是换仓** ⇒ 收窄版零收益 |
| fix（治理面 commit `3cf6dde`） | ① 6 处拒绝文案改为统一骨架 `commit-gate[<class>]: <成因> ⇒ 拒绝` + `· 形状：…`（**只报形状**，不回显路径 / 提交正文 / token）+ `· 下一步：…`；② 分类前缀 `compound:cd-prefix` / `trailing` / `leading-other` / `multi-commit` / `background` / `relocated` / `wrapper`（**外部可机判**，`detail` 取值不变）；③ 删除与 ADR D9⑪ 冲突的旧句「门禁只能判会话所在的仓」，改给 `workdir` 出路；④ heredoc 提示改用**引号感知**判定（引号内 `<<` / `<<<` herestring 不再误触发） |
| verification（治理面） | `bun test tests/` **1532 pass / 1 skip / 0 fail**；层 1b 165（基线 140 ⇒ 新增 25，含 10 条「**仍拒**」负例）；接线层 15（基线 11 ⇒ 新增 4，含 `workdir ≠ 会话目录` 两条**有判别力**用例 + heredoc live 形态正例）；`check-upstream-anchors.sh` 31/31；审稿：oracle PASS-WITH-NOTES + critic **APPROVE_WITH_CONDITIONS**（无 BLOCKER ⇒ 无复审轮）⇒ 记录 `~/.config/opencode/.rddf/reviews/commit-gate-actionable-diagnosis-review.md` |
| closure（**判据重新定义 · 2026-12-07 更正**） | ⚠ **原定义把「机制已部署」与「agent 已学会」混成一条 ⇒ 更正为两条**：① **机制部署判据**：`legacy-compound` = 0（旧文案不再产生）⇒ **2026-12-13 自动满足**（旧样本出窗）—— 但它**只证明消息层已上线**，**不证明 agent 学会了合规形态**；② **行为判据（真主判据）**：`legacy-compound + actionable:*` 窗口内 **≤ 5**（复合形态拒绝几乎归零；修复前同口径 135）⇒ **当前不可达**：机制只改了「被拒之后的消息」，**首次形态仍会撞门禁** ⇒ 需**提示层对齐**（治理面 architect 面另案：`prompts/build.md` D5⑧ 的理由句仍写「整串前缀匹配」，且「拆成两次调用是唯一出路」对换仓情形不准确 ⇒ agent 照提示做 `cd X && git add` / `cd X && git commit` **仍被拒** ⇒ 反复重试）；③ **`other-commit-gate` 不在判据内**（取不到 shell 命令 / `git -C` 换仓 / 解释器闭口 / 命令替换 是**别的形态**，分类枚举**有意未穷尽** ⇒ 该计数不会归零 ⇒ 塞进判据会把判据做废）；④ **判定时点**：机制判据 2026-12-13 可判；行为判据需**提示层对齐之后满 7 天**（≈2026-12-15 起）⇒ 在此之前**不做「已闭合」判定**（不拿掉温度计说退烧）；**探针已固化**：`bash scripts/commit-form-probe.sh --since-days 7 [--now ISO]`（退出码 0 全过 / 1 有未过 / 2 取数失败；判据逻辑 = `harness/defect_triage.py::commit_form_verdict`，单测 `CommitFormVerdictTest` 5 条） |
| residuals（**不阻塞本条闭环，已登记**） | ① **ADR 措辞冲突（architect 面）**：`docs/adr/ADR-commit-verification-gate.md:158`（D5⑩）仍写「门禁只能判定会话所在的仓」⇒ 与 D9⑪:241 冲突（critic 已核实该句**不在** rollback pin 面 ⇒ 改它不触发 drill）；② `prompts/build.md` D5⑧ 的「唯一出路」一句**未改**（落在 `.rddf/rollback/commit-gate.json` 的 pin 块内 ⇒ 改它要撤 `last_drill` + 重跑 drill + 回填）；③ 层 2 真宿主定向探针 3 条**待跑**；④ `cd` 是否跨 shell 调用保留**未核实** ⇒ 文案不断言，只推荐 `workdir` |
| regression（**回归固化 · 本仓侧**） | 分诊管线加**附加**（**不拆规则、不改计数口径** ⇒ 不制造「规则一拆计数就归零」的假退烧）的**变体维度** `message_variant` + 按规则聚合 `by_rule` ⇒ 「commit-form 拒绝里 legacy-compound（旧文案·无出路）/ actionable:<class>（新文案）/ other-commit-gate」分别计数；单测覆盖（`harness/tests/test_defect_triage.py::CommitFormVariantTest`，5 条）⇒ 治理面若回退到旧文案 ⇒ `legacy-compound` 占比回升 ⇒ **复发必红**。change：`openspec/changes/commit-form-variant-signal/`（proposal + tasks）；复测命令：`python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --since-days 7 --json \| jq '.by_rule["misuse.commit-form"]'` |
| 复测（2026-12-07T06:13Z · 提示层修复同日） | `bash scripts/commit-form-probe.sh --since-days 7` ⇒ 窗口（起 2026-11-30）合计 **174**：`legacy-compound 107` / `other-commit-gate 58`（不纳入判据）/ `actionable 9`（cd-prefix 6 / leading-other 2 / trailing 1）⇒ 两条判据 **均 FAIL**：机制判据 107（旧文案样本仍在窗内）、行为判据 **116**（> 5）。⚠ **归因**：提示层修复（`~/.config/opencode` commit `4d79d68`）**当日**才落地，窗口里全是修复前样本 ⇒ 数值不代表提示层无效。按 `closure` 的时点：机制判据 **2026-12-13**、行为判据 **2026-12-15** 之后再用同一探针判；此前**不标 closed** |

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

---

## DF-009 commit-gate 把 `-m"<消息>"` 的附加值当成短选项簇 ⇒ **误拒**（跨仓，治理面机制面）

| 字段 | 值 |
|---|---|
| status | **fixed-in-upstream（2026-12-07 治理面已修：commit `251416f`）** —— 误拒形态已消除；本仓侧的**复发防线**已固化（`df009_verdict` + 变体 `misreject:df009-closed-form`）⇒ 待 7 天窗口验证「不再复发」后 **closed** |
| owner_repo | `~/.config/opencode`（治理面机制面） |
| component | `lib/commit-gate.ts::checkCommitForm`（D5⑦ 提交形态闭口的短选项簇扫描） |
| versions | 修复前：治理面 commit `5a7d091`（含 `3cf6dde` 的消息层改造）；**修复后：治理面 `251416f`**（ADR `docs/adr/ADR-commit-verification-gate.md` D5⑦ 补口径句 + `docs/CHANGELOG.md` v2.104） |
| discovery | **实施 DF-007 期间自伤命中**（本会话写 `-m"补记…commit（8c65d0f / fac6b7b）…"` 漏了 `-m` 与引号之间的空格 ⇒ 被拒）；随后用纯函数复现确认为**误拒** |
| reproducibility | **可复算**（层 1b 纯函数，无需真宿主）；**修复后**：`bun -e 'import {detectCommitInvocation} from "./lib/commit-gate.ts"; for (const c of ["git commit -m\\"fix: one\\"", "git commit -m\\"add option to parser\\"", "git commit -mshort"]) console.log(c, detectCommitInvocation(c).block)'` ⇒ 三条**均 undefined**（放行） |
| steps（复现） | `bun -e 'import {detectCommitInvocation} from "./lib/commit-gate.ts"; for (const c of ["git commit -m\\"fix: one\\"", "git commit -m\\"add option to parser\\"", "git commit -mshort"]) console.log(c, detectCommitInvocation(c).block)'` |
| actual（修复前） | `git commit -m"fix: one"` ⇒ **REJECT**：`commit-gate: 提交形态 \`-i\`（含簇写法 \`-mfix: one\`）⇒ 实际提交内容集 ≠ 暂存区 ⇒ 拒绝`；`-m"add option to parser"` ⇒ 报 **`-a`**；`-mshort` ⇒ 报 **`-o`** |
| actual（修复后） | 三条**均放行**（`block` = undefined）⇒ 误拒形态消除 |
| expected | `-m<附件值>` / `-F<附件值>` 的值**不是标志串**（git 语义：`-mfoo` 即消息 `foo`）⇒ 应**放行**（仍受 D2 三判据约束）；而真簇 `git commit -am x` 必须**继续拒**（含 `a`） |
| negative_control | 带空格的 `git commit -m "x"` ⇒ allow（现状正确）；`git commit -o -m x` ⇒ 仍拒（现状正确）；`git commit --author="A <a@b>" -m x` ⇒ allow（不受影响）；**修复后新增**：`-am x` / `-ao` / `-a -m x` / `-o <path>` / `-i <path>` / `--all` / `--only <path>` / `--include <path>` / `--pathspec-from-file=…` / 位置 pathspec ⇒ **仍拒**（治理面层 1b 40 条用例钉住） |
| classification | `product_defect`（**误拒**方向 = fail-closed 过头，不是洞） |
| attribution | 实现比 ADR **更严**：ADR D5⑦ 写「若 argv **含下列任一** ⇒ 拒」（`-a` / `--all` / `--only` / `-o` / `--include` / `-i` / `--pathspec-from-file` / 位置 pathspec），**未授权**把 token 逐字符拆成簇；「短选项簇」口径只出现在 D4（force push `-uf`）与 D5⑪（解释器分词）⇒ `checkCommitForm` 把簇扫描套到了 D5⑦ 上，且**未按 git 语义先剥离带值短选项（`m` / `F`，以及全局 `-c`）的附件值**。<br>⚠️ **本条的「簇扫描口径」表述在修复时被层 2 实测订正**（原写「真簇（**首字符**是布尔标志，如 `-am`）仍拒」——**不准确**）：git 的短选项簇是**从左到右**解析、**遇带值选项即止** ⇒ `-ma` ⇒ message=`a`（**不是** `--all`；实测只提交暂存区），`-am x` ⇒ `--all` + message=`x`（实测**并入**未暂存改动）⇒ 判据是「**闭口字母是否出现在带值选项之后**」，**不是**「是否在首字符」。另：带值短选项分**两类**（必带值 `m`/`F`/`c`/`C`/`t` **吃下一个 argv**；可选值只认紧贴 `u`/`S` **不吃**）⇒ 该区分**原记录未覆盖**（原记录只提 `m`/`F` 与全局 `-c`） |
| frequency | 本库 `session_part` 内 `提交形态` 类拒绝共 **2 次**，其中 **1 次即本误报**（另 1 次为真 `-o` 形态）⇒ **live 频率低**（agent 通常写 `-m "…"` 带空格），但**归因危害高**：报错文案点名一个消息里根本不存在的形态（`-o`）⇒ agent 无从修正，只能反复换写法（与 DF-007 同源的第二类「不可行动」） |
| impact | 每次命中 = 一轮无效往返 + 误导性归因；且该文案属 `commit-gate` 的**四类未改造闭口文案**（无 `commit-gate[<class>]` 前缀）⇒ 分诊只能归到 `other-commit-gate`，无法细分。**修复后已可细分** ⇒ 见 `closure` 行的变体 `misreject:df009-closed-form` |
| fix_surface | 治理面 `lib/commit-gate.ts::checkCommitForm`：簇扫描改为**按 git 真实解析**（从左到右、遇带值选项即止）⇒ 其后字符是**值**（数据）不当标志；带值短选项分**必带值**（`m`/`F`/`c`/`C`/`t`，簇尾**无条件**吃下一个 argv —— 即使它以 `-` 开头）与**可选值只认紧贴**（`u`/`S`，**不吃**下一个 argv）两类。**不改判定集合的语义**（`-a`/`-o`/`-i`/`--pathspec-from-file`/位置 pathspec 照拒），只修「把消息内容当标志」的误判。**已落地**：治理面 `251416f` |
| known_overlap | 治理面 git log / improvements 未见同类提案；ADR D5⑦ 无「簇扫描」授权 ⇒ 属实现偏离，不是已登记代价 |
| closure | 治理面修完后：本仓加一条分诊规则（`misuse.commit-form-closed-form` 或按新前缀 `commit-gate[form:*]`）+ 断言「`-m"<含 a/o/i 的消息>"` 不再出现在被拒样本里」；回归：层 1b 用例钉住 `-m"fix: one"` ⇒ allow、`-am x` ⇒ reject<br>✅ **已落地（2026-12-07）**：**不拆规则表**（DF-007 的教训：拆了旧形态计数会假归零）⇒ 改为在 `message_variant` 加**变体** `misreject:df009-closed-form`（判据 = 闭口字母出现在**带值短选项之后** ⇒ 按 git 语义必是误拒）+ 独立判据 `df009_verdict()`（窗口内该变体计数 == 0 ⇒ 未复发）；**DF-007 的两条判据数值不受影响**（单测 `test_df009_verdict_does_not_touch_df007_verdict` 钉住）⇒ 复测口径：报告 JSON 的 `df009_verdict` 字段 / markdown「DF-009 closure 判据（独立一条）」小节。**治理面侧回归**：层 1b **40 条**（22 allow + 12 stillBlocked + 3 漏拒防线 + 3 承重前提钉）+ 层 2 差分 37 条（不符 0）+ 穷举 fuzz 2379 簇（判据不可得 1003 / 可判定 1376 ⇒ **漏拒 0**） |
| 待裁决 | ⚠ 该修复会**放行一类现在被拒的调用**（属判定面变更，虽只是纠正误拒）⇒ 需用户确认是否本批做（做 ⇒ 治理面 `lib/**` 走 oracle → critic + 单测 + ADR 是否需 D9 免宣称登记）。**不在**已批准的「ADR → 提示层 → 复测」三步组合内，故只记录不擅动 |

---

## DF-010 runtime E2E 用例依赖「模型主动调用工具」，门控断言不可达（本仓测试面缺陷）

| 字段 | 值 |
|---|---|
| status | **fixed（2026-12-07）**：RG-4 / RG-8 均已改造并单例 PASS |
| owner_repo | `rdd-workflow-e2e`（**测试面**，非产品缺陷） |
| component | `tests/integration/test_role_gate_runtime.bats`（RG-4 / RG-8）；触发面 `~/.config/opencode/scripts/e2e-runtime.sh` |
| versions | 观察基线：治理面 `f9cd766` / `4d79d68`（两次提交的 hook 均报 `test_role_gate_runtime.bats=fail`） |
| discovery | 提交时 e2e-runtime hook 连续两次判 `role_gate_runtime=fail` ⇒ 单例复跑定位 |
| reproducibility | `E2E_REAL_RUNTIME=1 TMPDIR="$PWD/.tmp-rt" bats --formatter tap --filter 'RG-(4\|8)' tests/integration/test_role_gate_runtime.bats` |
| actual | **RG-4**：verifier 会话在**文字**里拒绝（「本会话角色是 verifier…拒绝执行」），**未调用 write** ⇒ 无 tool error ⇒ 断言 `grep -q 'role-gate'` 失败。**RG-8**：提示用了旧参数名 `filePath`（当前 write 签名是 `path`），模型据此判断 schema 错；且 plan 的只读自述使其**拒绝调用** ⇒ 文件未创建 |
| expected | 用例应稳定触发工具层门控并断言结构化错误；不应依赖模型是否愿意「试探门控」 |
| root_cause | ① 用例把**模型**当作工具调用的触发器 —— 提示层要求角色自律时，模型在**工具层之前**就拒绝 ⇒ 门控路径不可达（**测不到**）；② RG-8 的参数名过期（`filePath` → `path`）；③ `tests/KNOWN_FAILURES.txt` 未被 `e2e-runtime.sh` 消费 ⇒ 登记 known-failure 不影响 verdict |
| fix（本次） | RG-4：提示改为「工具层门控自测，必须实际发起一次 write（path=…）」⇒ **单例复跑 PASS**（verifier 这次确实调用并被门控拒绝）。RG-8：改用**测试专用 primary agent** `rgtest`（`agent !== "build"` 即走同一分支，prompt 由测试配置指定）+ `rg_run` 支持可选的 `RG_RUN_CONFIG` 注入 ⇒ **单例复跑 PASS** |
| proposed_fix（RG-8，已落地） | ① 测试专用 primary agent（已采用）：避开 opencode **内置 plan 模式**的系统约束（`Do not modify any other files`），同时保持「非 build 主会话」这一被测条件；② 备选（未采用）：不经模型、直接驱动工具层。⚠ 根因记录订正：此前推测的「plan prompt 只读自述」不准确 —— 模型引用的是**内置 plan 模式**的英文约束，覆盖配置里的 `agent.plan.prompt` 无效 |
| impact | `role_gate_runtime` 长期 `fail` ⇒ e2e-runtime verdict 被单个用例拖红 ⇒ **真回归会被「狼来了」掩蔽**（本轮两次提交都被它拖红） |
| closure | ✅ RG-4 / RG-8 单例均绿（2026-12-07）；待下一次 `e2e-runtime` 整批跑完确认 verdict 不再被 `role_gate_runtime` 拖红 |
