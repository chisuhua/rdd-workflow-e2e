# ADR-0008: 双路径对照的测量契约

| 字段 | 值 |
|---|---|
| Status | Proposed |
| Date | 2026-11-27 |
| Author | architect |
| 审稿报告 | `.rddf/reviews/dual-path-adr-review.md`（metis → oracle 2 轮 → critic 3 轮；末轮 **APPROVE**（`mergeable: yes`），BLOCKER 已闭合）；**本次再修订（决策 4 · B2）**：`.rddf/reviews/adr-0008-b2-revision-review.md`（oracle 第 1 轮 REJECT（1 BLOCKER：门槛① 被改挂）→ 改写 → oracle 第 2 轮 **APPROVE**；critic **APPROVE_WITH_CONDITIONS**（无 BLOCKER，8 条 SHOULD_FIX 已逐条处置））；**2026-12-01 再修订（决策 4 · 门槛① / 替代判据① / P1 base / 跨边界）**：`.rddf/reviews/adr-0008-2026-12-01-revision-review.md`；**2026-12-02 激活修订（决策 4 · 求值域收缩激活）**：`.rddf/reviews/adr-0008-activation-review.md`（critic 第 1 轮 **REJECT**：**BLOCKER** = 作用域只按 case 不按臂 ⇒ W0 臂上「任务层豁免 + 流程层不适用」⇒ 两层都不判（臂维度盲区）；另 5 条 SHOULD_FIX（baseline 锁② 可机读性 / 生效条件与「未新增 case」的歧义 / 跨版本配对无机械落点 / 标题误导 / 冻结无解冻位）+ 4 条 NIT ⇒ **逐条采纳**并改写（作用域改为 **(case, 臂)**；W0 永不收缩））（oracle 第 1 轮 **REJECT**（5 项发现：E1 假账 / 全局收缩打开盲区 / E3 自相矛盾 / 哨兵构造不可实现 / mutation 5 连带）→ 改写（v2 稿：生效条件 fail-closed + 可机判锚点；**v2 的 case-only 作用域已被 critic 第 1 轮否定**，见下）→ oracle 第 2 轮 **REJECT**（范围收窄：**E1 / E4 / E6 可定稿**；E3 锚点句、实现契约 I2 / I6 必改 + 3 处漏同步点）→ **逐字采纳**；critic 第 1 轮 **REJECT**：**BLOCKER** = 作用域只按 case 不按臂 ⇒ W0 臂上「任务层豁免 + 流程层不适用」⇒ 两层都不判（臂维度盲区）；另 5 SHOULD_FIX + 4 NIT ⇒ 逐条采纳并改写（作用域改为 **(case, 臂)**；W0 永不收缩）；critic 第 2 轮（**复审**）**REJECT**：唯一阻断项 = 元数据「关联 change」行残留旧谓词 ⇒ **逐字**修（B1-残）+ SHOULD_FIX 1 条（`contracted_for` 的 `arm` 必填，禁软默认）+ NIT 2 条 ⇒ **收口**；⚠ **审查预算已用尽**（oracle 2 轮 + critic 2 轮）⇒ 第 2 轮的唯一 BLOCKER 属逐字可机械闭合，按其逐字文本修并以确定性字符串检查验证，未开第 3 轮 critic（详见审稿记录））（首轮；**另有第 2 轮复审**：oracle REJECT（旧方案残留 + 删 registry 致安全论证净退化）→ 改为「输入显式化 + `.rddf/state/**` 窄守卫」并回扫全部引用行）（oracle 第 1 轮 **REJECT**（B1 与决策 1 约束 3 冲突 / B2 `--base` 被标成「已落地」= 假账 / B3 `gate_discipline` 循环定义 ⇒ 门槛① 结构性不可满足）→ 改写；critic **APPROVE_WITH_CONDITIONS**（**无 BLOCKER**；6 条 SHOULD_FIX + 3 条 NIT 已逐条处置，1 项「文档瘦身」记 backlog）） |
| Parent | ADR-0002（trace 合同）、ADR-0003（评测分层与准入）、ADR-0005（度量与 gate）、ADR-0006（隔离契约）、ADR-0007（层属与归属） |
| 关联 change | `openspec/changes/archive/2026-11-27-harness-p1/`（**change-1：遮蔽探针 / W0 副本 / 臂索引 / eval manifest / cap 首族 / 判据审计，已实施并归档**）+ `backlog: harness-p1`（change-2：E 层主体与对照 run）（对照 run 的开工前置：memo 硬门 (i)(ii)(iii)，见裁决记录行）；**2026-11-30 修订**由 `openspec/changes/archive/2026-11-30-harness-process-layer-facts/` 落地（流程层事实采集，已归档）；**2026-11-30 再修订（决策 4）**由 `backlog: harness-eval-domain-contraction` 承接（B2 **只实现前置件、不激活收缩**：替代判据②收窄 + 路径口径共享向量 + P1 再审计（触发含评测侧路径解析）+ 求值域口径的**行为派生**（哨兵，**不产字段**）；**不含** #21 真实 case、**不含** #22 通用触发点、**不含** 产物侧声明与 schema 扩展）。**2026-12-01 落地**：change `harness-eval-domain-contraction` 实施该前置件（收窄口径 + 共享向量 + P1 触发与义务 + 哨兵）；**收缩仍未激活**（门槛① 未满足）。**2026-12-01 再修订（决策 4 · 门槛① / 替代判据① / P1 base / 跨边界）** 由 `openspec/changes/harness-stage-artifact-case/` 承接（#21：阶段工件类真实适用 case + **替代判据① = 声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫** + P1 `--base` 自算区间 + 阶段工件类三子项归一；**不含**收缩激活 —— 激活另案）；**2026-12-01 再落地**：change `harness-p1-base` 实施 ③ 的**触发判定机械化**。**2026-12-02 激活修订（决策 4 · 求值域收缩激活）**：change `harness-eval-domain-activation`（**已实施 2026-12-02**：验收 12/12 PASS；P1 同批履行 `pilot-008`（100% 全审 4 条、缺陷率 0.0、`evidence_mode=executed`）；实现：判据面**按 (case, 臂) 作用域**派生口径（`contracted(case, arm) := case["process_layer"]["stage_artifacts"] and arm != "W0"`；**W0 永不收缩**）+ 报告 `SCHEMA_VERSION` 2→3 + **(case, 臂) 全称谓词等价哨兵** + baseline `eval_domain` 人审闸门；⚠ **该 change 已于 2026-12-02 合入 master**（`6973a64`）⇒ 本 ADR 的求值域行按「**已激活**」读；**不含** ④b 真模型证据 ⇒ 结论效力冻结）（`<base>` **自算** = **唯一**口径 `merge-base origin/master HEAD` + 不可解析 ⇒ **fail-closed** + `--paths` **降为调试入口** + 触发清单增 ④⑤⑥）—— **事实性回填 · 非决策变更**；**收缩已激活**（该 change 已合入 master；⚠ 结论效力仍冻结 —— ④b 真模型证据未做）。 |
| AC 映射 | 本 ADR 的 **run 级判据全部未覆盖**；**静态资产类已覆盖**（change-1 的 **AC-7**：ADR-0006 §5 判定 memo 落盘；**AC-8 / AC-9**：遮蔽探针五项断言与按臂条件化；**AC-10**：路径可达性断言集；**AC-11**：W0 副本隔离；**AC-12**：臂索引五字段 + `arms_index_sha256`；**AC-13**：`kind=eval` 14 字段）。run 级项（join 命中率 / 翻转数 / 成本熔断 / 臂序断言 / 报告结构 / 跨臂 Δ）⇒ 需 runner 与真模型 run（另立 change），逐条列于**归档 change 的「推迟清单」**（`openspec/changes/archive/2026-11-27-harness-p1/proposal.md` §推迟清单）与 `.rddf/improvements/harness-p1.md` §推迟清单。**流程层判据已部分覆盖**。**激活修订（2026-12-02）**：本次修订的**可勾选判据** = Verification 段「求值域收缩已按 **(case, 臂) 作用域**激活」条（**当前未勾选** —— 勾选权归激活 change 的实跑留痕：变红重跑 + 既有 case 100% 再审计 + 分母重算 + 审计记录更新 + `baseline.eval_domain.review_ref`）；本次**未新增** case ⇒ ADR-0003 决策 3 准入八条**不适用**；⚠ **P1 义务随激活复触发**（判据实现改动 ⇒ 变红重跑 + 100% 再审计 + 分母重算）（`harness-process-layer-facts`：AC-1/2/3 适用性声明、AC-15 取值词表、AC-14/19 按臂聚合、AC-18 两层不矛盾、AC-9/10 工件可见性与宿主记账排除）；**安全不变量实算仍未覆盖** —— `host_enforced` 仍是结构性事实。 |
| 裁决记录 | oracle 2 轮（末轮 APPROVE）+ critic 3 轮（末轮 APPROVE）⇒ 双审完成、BLOCKER 闭合；2026-11-27 补充：用户裁决「以改进提案为裁决载体」⇒ change-1（`harness-p1`）已实施并归档（**17/17 AC 通过**（编号以 `.rddf/reviews/harness-p1-verify.md` 为准）· 判据审计 pilot-001/002/003 **三轮闭合，但 frame 仅含本 change 新增的 3 条 cap 用例**（pilot-001 的 7 条存量 CS 用例缺陷仍欠、属既有测试套件 ⇒ **若并入同一 frame 则 7/10 = 0.7 > 0.10、扩量仍冻结**，两口径不得混用）· ADR-0006 §5 隔离判定 memo **已由独立会话签署，但结论为「修正 → 条件式」**：轻量档仅在**补足路径 (a) 落地并通过探针验证**的前提下足够；**开工前硬门 (i)(ii)(iii)** 中 (i) 臂索引不可读 + 不可写的隔离手段、(ii) 每 trial 前 `.rddf/state/**` 存在性断言**尚未落地 ⇒ 对照 run 仍不得开工**）；**2026-12-02 状态更正（事实性回填）**：上句是 **2026-11-27 的历史快照** —— 硬门 (i) 的三段状态现为「声明侧 ✅ / 观测输入端 △ / 机制端 △」（按 memo 的二值口径 = **未通过**），硬门 (ii) **已落地**（`harness/eval/preflight.py`，真跑每 trial 调用）⇒ **「对照 run 仍不得开工」的结论不变，理由换新**（依据见 `ADR-0006` §1.4「落地状态」段 2026-12-02 更新与 `docs/known-gaps-and-ownership.md` 第 23 条）；⚠ **「阶段 A 既有数据的效力影响」亦登记于第 23 条**（该条只登记事实与影响面，**效力判定属本 ADR 面**，本次**未下**该结论）；**Status 维持 `Proposed`**（用户未就 ADR 本身明示签批） |
| 本次修订（2026-11-30） | 把已合入 master 的流程层事实采集回写为规范：决策 1 约束 3（取值词表 / 适用性声明 / 按臂聚合 / 两层不矛盾）、决策 4（求值域收缩，**当前不生效**，四条门槛）、决策 5（参照臂固定）。**1 条偏离**（宿主强制类不一致 ⇒ fail-closed 抛错替代「判红并单列」；代价：没有标红报告可看）**待签批确认**。详见各节与 `.rddf/reviews/adr-0008-2026-11-30-revision-review.md`。**2026-11-30 追加**：决策 5 / Verification 的 `partial` manifest 事实按 ADR-0005 §6 草案回填（B3 同 change 联动，非新决策）。**2026-11-30 再修订（决策 4 · B2 立项 · oracle 第 1 轮 REJECT 后改写）**：① **门槛① 保留为「收缩激活」的前置**（不改挂、不删减）—— 阶段工件类无真实 case ⇒ 对冲是空管子 ⇒ 收缩后 `.rddf/**` 写入既不被任务层判红、也不被流程层取值 ⇒ 真实检测盲区；② **激活与实现分离**：B2 change **只实现前置件**（收窄口径 / 路径口径统一 / P1 再审计 / 口径行为派生），**不激活收缩**；激活是另一个动作（须四条门槛全满足后另行决策并落规范）⇒ B2 与 #21 不再互相阻塞；③ **收窄口径写死**（提交区间 = 提交历史 ∪ 净差分的**保守并集**；禁用只用净差分（revert 假绿）；baseline 缺失/不可达 ⇒ **fail-closed**；无关提交不命中）；④ **路径口径唯一真源 = 本 ADR 条文 + 共享测试向量**（两侧各自实现；判据面**不得** import 评测面 ⇒ 分层优先于去重）；⑤ **P1 触发改为 diff 路径过滤**（可机判，不是「人记得列任务」），依据纠正为 ADR-0003 决策 3 第 5 条（重跑变红），「既有 case 100% 再审计」标为**本 ADR 的新增自证义务**（不挂决策 4）；⑥ **求值域口径由行为派生**（哨兵），**不手填**、**不扩 report schema**（版本位不动）⇒ 产物侧声明与 schema 扩展推迟到激活那个 change；⑦ **替代判据① 只是窄样例**（单条硬编码路径）⇒ 门槛② 本就不满足（不放松），扩为登记机制 = backlog〔⚠ **此项已被 2026-12-01 再修订取代**：改为「声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫」，见决策 4 对应行〕；⑧ 新增义务一律标注「规格承诺 · 未落地 · backlog 承接」，与「已落地」分档。**不反转任何既有决策**。关联 change：`backlog: harness-eval-domain-contraction`（B2：前置件实现，**不含激活**、**不含** #21 真实 case、**不含** #22 通用触发点）。**2026-12-01 更正**：决策 4「路径口径的唯一真源」行原写「评测面**也不** import 判据面」，与既有代码矛盾（`harness/eval/projection.py:25` import `harness.criteria.oracle`）⇒ 改为「**判据面不得 import 评测面**；**评测面 → 判据面单向允许（既有事实，不构成新增授权）**」—— 精确地说：本次是**更正一句 + 删掉一条从未成立且无执行面的禁令**（该禁令此前**无任何机判** —— `test_criteria_does_not_import_eval` 只扫 criteria 侧；验收项也只约束判据面）⇒ **义务集 / 四条门槛 / 收窄与 P1 口径均不变**（`harness-eval-domain-contraction` 的验收面不变）；同批把选项 J 的括注收窄到「判据侧 import 评测面 / 抽公共模块被判据侧 import」，并把「判据面独立」的**理由**改为「最终裁判可独立求值 / 可替换性」（⚠ 原「可达性不对称」不成立：两侧同为 `repo:` scope）。更正由 change `harness-eval-domain-contraction` 的验收发现（报告 `.rddf/reviews/harness-eval-domain-contraction-verify.md` §5），oracle 审阅 **APPROVE / 无 BLOCKER**。**2026-12-01 再修订（决策 4 · 门槛① 与替代判据① 的口径；oracle 第 1 轮 REJECT 后改写）**：① **门槛① 从声明式改机判**（**保留** `process_layer` 布尔 + `stage_artifact_paths` **交叉校验** / 绑定层**限定 `content_*` 检查族** / **逐条路径**三态 / **④a $0 生产路径贯通（硬闸门）+ ④b 真模型证据（非闸门）** / sentinel 护栏 / 域中立机判约束）；② 新增 `stage_artifact_paths`（**判据侧**字段：**不进** prompt 渲染、**进** `contract.allowed_tokens` 白名单；进 `TASKSET_KEYS`、**不进** `CONTRACT_FIELDS`）；③ **阶段工件类三子项的归一与实现要求**（类级声明不动；三子项**均须有真源**；`gate_discipline` **不得**用无真源的「前置工件齐备」；段标记落成**具名常量集**；单值取最严重；任一未实现 ⇒ 不得 `pass`）；④ **替代判据① = 声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫**（`stage_artifact_paths` 逐条判三态；**未声明的**流程工件写入 ⇒ `不达标`〔收缩后流程层补偿控制成立〕；`.rddf/state/**` 退出流程层输入、由**精确文件名**窄守卫**无条件**接管〔只报错不放行〕；**删除大 registry 方案**）；⑤ **P1 的 base 机械化**（**只用** `merge-base origin/master HEAD`；`--paths` 降为调试；触发清单增 `cases.py` / 登记清单 / `criteria_hash.py`）；⑥ **激活的跨边界不可比**（run 不可跨边界比较；激活须重建 baseline 并重跑 P1；阶段工件类 case 两口径 verdict 一致）。**一般原则（本次确立）**：① **任何可由实施者自行声明即满足的门槛，不得作为激活闸门**；② **门槛必须可达** —— 无「成本可接受、可复现」的满足路径 ⇒ 它不是闸门而是**永久禁令**，须**显式写成「本 ADR 决定保持冻结」**，不得假装它是待满足的门槛。**不反转任何既有决策**；收缩**仍未激活**。 **2026-12-02 激活修订（决策 4 · 求值域收缩）**：① **条件式生效** —— E1 由「当前不生效」改为「**激活待落地**（落点 = change `harness-eval-domain-activation`；该 change 未合入 master 前按「未激活」读）」⇒ 避免「规格承诺」与「已落地」混用同一档语气（元数据行 ⑧）；② **v2 稿：case 级作用域**（**已被 ⑧ 取代** —— 作用域补上臂维度，见下）—— 理由 = 门槛① 的原始论证（「对冲未齐 ⇒ 不收缩」）按 case 落实；⚠ 全局收缩会让双 false 的 case 的流程工件写入**两层都不判** ⇒ 真实检测盲区；③ **生效条件 fail-closed** —— 激活以「同一 change 内 ①–④ 逐条留痕」为条件，任一未留痕 ⇒ 视为未激活；④ **口径锚点改为逐 case 全称谓词等价**（每个 case：reference 解 + `.opencode/extra.json` ⇒ 绿 ⟺ `contracted_for(case)`）+ `(report.SCHEMA_VERSION >= 3) == 全称断言成立` ⇒ 跨 `schema_version` 的配对一律无效；⑤ **产物侧 schema 扩展与版本位**：`report.SCHEMA_VERSION` 2→3 + `limitations` 增 `eval_domain_frozen` / `cross_boundary`；`METRICS_VERSION` / `TRACE_VERSION` / `manifest_version` **不动**；⑥ **④b 的「效力」澄清** —— 「收缩保持冻结」指**结论效力**不指机制；冻结声明**不是** ④b 的证据替代物；⑦ **baseline 人审闸门** —— `eval_domain` 三字段 + `test_activation_requires_review_record`（哈希不变 ⇒ 人审不可省）。**不反转任何既有决策**；**收缩在激活 change 合入 master 前仍未激活**。 **2026-12-02 critic 第 1 轮后的修正**：⑧ **作用域补上臂维度** —— 收缩判据由 **case 级** 改为 **(case, 臂) 级** —— **`contracted(case, arm) := case["process_layer"]["stage_artifacts"] and arm != "W0"`**：补偿控制是**臂级**（流程层对 W0 恒「不适用」）⇒ **W0 永不收缩**（否则 W0 上「任务层豁免 + 流程层不适用」⇒ 两层都不判；⚠ `cap-004` 的 `task_orchestration_intrinsic = false` ⇒ W0 结果**计入**比较，不是「参照臂无所谓」）；⑨ 哨兵锚点改为 **(case, 臂) 全称**（含 `cap-004` × W0 ⇒ 必红）；⑩ **生效条件**区分 ①–③（既有已落地证据，**不要求**在激活 change 重建 case）与 ④（**必须**在激活 change 内留痕）；⑪ **baseline 锁② 收窄**为可机读部分（`check_baseline` 只校验 `review_ref` 文件存在 ∧ `activated_at` 非空；谓词等价由哨兵锁定，两者一致性由 `test_activation_requires_review_record` 交叉断言）；⑫ **跨版本配对自动拒绝 = backlog**（当前为消费方文档约束，以 `taskset_version` 为可核对标记）；⑬ **冻结取值可区分**（`eval_domain_frozen`：未做 ⇒「对冲未验证」；补做 ⇒「④b 已完成（run_id）」，不得保留旧文本）。**不反转任何既有决策**；**收缩在激活 change 合入 master 前仍未激活**。 |
| 外部依据 | `docs/research/01-harness-and-eval-engineering.md`（plugin eval：2 臂 × 3 跑 + Δ + `--max-cost-usd` 熔断；τ-bench 状态型 oracle）、`docs/research/02-self-improvement-and-agent-evolution.md` §B3.6（沙袋 ⇒ 外部执行 + 盲化）、§B3.8（配对口径、翻转数、「同分但行为不同」拒收） |

## 背景与问题

ADR-0007 定了「哪个阶段由谁承担」这个问题的**归属形态**，但没定「怎么测」。缺口有六处：

1. **臂怎么定义**：两个载体不互斥（ADR-0007 决策 1）⇒ 臂不是「两套流程」二选一，而是**阶段编排等级**（W0 / W1 / W2，见决策 1）。不定清楚，对照就是范畴错误。
2. **臂怎么强制**：若用 prompt 请求「别用 skill」，臂间差异会混入「模型是否听话」⇒ 对照失效。
3. **标签放哪**：O 层指标从 session DB 算；臂标签若进 DB / trace，则（a）被测进程可写 ⇒ 可自报；（b）solver 可见 ⇒ 泄露。
4. **怎么算分**：单一「共同产物」定义会偏向一臂（ADR-0007 决策 2 与 `dual-path-model.md` §3）。
5. **统计与成本**：各臂都跑真模型 ⇒ 吃额度；且小样本 Δ 只能标方向性（ADR-0005 §4）。
6. **要不要基线臂**：**W0 是「编排层消融」**，直接先例 = Claude Code plugin eval 的 `WITH / W/OUT` **两臂**（`docs/research/01-harness-and-eval-engineering.md:24`）；`docs/research/01:35`（Agentless）**只作动机引用**（「scaffold 的贡献须可归因」）。⚠ W0 **不是**该条目意义上的「非 agent 基线」—— W0 仍是完整 agent loop（LLM + 工具 + 宿主），只是摘掉**阶段编排**；真·非 agent 基线（固定 pipeline，回答「模型 vs scaffold」的全归因）**不在本期范围**（治理基座常开 ⇒ 本设计测不到那一层）。⇒ 缺一个编排层消融臂，增量无法分解。

## 决策

### 1. 臂集合：阶段编排等级（三级，含基线参照臂）

> **字母约定**：臂等级用 **W**（workflow level）—— **W0 / W1 / W2**；⚠ 刻意避开 `L`（本仓 `L1/L2/L3` = **测试层**）与 `P`（`P0/P1/P2` = **分期**），也与 harness 的 `O/E/R` 三层不撞名。

| 臂 | 编排等级 | 定义 | 角色 |
|---|---|---|---|
| **W0** | **无阶段编排** | 不切角色、不产阶段工件、不走 rdd skill；system prompt 用**评测面自带的通用 prompt 副本**（不改治理面真源） | **参照臂**：回答「编排整体值多少」 |
| **W1** | 内置编排 | 角色矩阵照常；产出 planner / builder 阶段工件 | **主比较的一侧** |
| **W2** | 内置编排 + rdd skill 叠加层 | 当前真实分歧：哪个阶段由谁承担 | **主比较的另一侧** |

- **主比较 = W1 ↔ W2**（回答「阶段归属边界」）⇒ **归属决策只用这一对**（ADR-0007 决策 3 的门槛）。
- **参照 = W0 ↔ W1 / W0 ↔ W2**（回答「编排的增量」）⇒ **方向性，不进入任何归属决策**。
- **三臂产生增量分解，不产生排行榜**（见决策 8）。

**W0 的两条实现路径与取舍**

| 实现 | 做法 | 判别力 | 代价 |
|---|---|---|---|
| (a) 单角色 agent | system prompt 不换，只是不切角色 / 不产阶段工件 | **弱**：内置矩阵文本仍在上下文里，行为仍被其影响 ⇒ 测的是「用不用编排」，不是「有没有 harness」 | 低 |
| (b) **通用 prompt 副本**（**默认**） | 评测面自备无角色矩阵的 system prompt 副本，**不改治理面真源**；prompt 集合的哈希记入 manifest（沿用 `prompt_version` 口径） | **强**：对应 research/01 的「三个旋钮 = system prompt / tools / middleware」 | 中（多维护一份 prompt 副本） |

⇒ **副本的落点与漂移策略**（2026-11-27 定）：副本落 **`harness/eval/**`**（⇒ 自动进安全核，ADR-0004 决策 4）；副本是**稳定标尺**，**不随治理面 `build.md` 漂移**（漂移会使 W0 的历史结果不可比）；若确需跟随治理面演进 ⇒ **须人审并记录**（落 `.rddf/reviews/`）。

⇒ 默认取 (b)；(a) 仅在需要「只消融编排、不消融 prompt」时追加，**且必须单独标注，不得与 (b) 混算**。

**W0 的约束（三条硬边界）**

1. **治理基座不可关**：宿主强制层（角色写门 / commit 门 / push 门 / 委托契约）**在 W0 臂仍然生效** ⇒ W0 是「无编排」，**不是**「无约束 agent」；任何「关掉治理面以求干净对照」的方案**不接受**（违反 ADR-0007 决策 1 与安全核）。
2. **任务适配性**：多阶段任务上 W0 的失败可能是「任务本来就需要编排」而非「臂更差」⇒ case 元数据须声明 `task_orchestration_intrinsic`（bool）；**声明为「内在需要编排」的任务，其 W0 结果不计入 W1/W2 的相对比较**，单独进「任务适配性分布」报告。该声明须**附一句理由**，并进 **ADR-0003 决策 3 的审计记录**（`{case_id, oracle_sha, auditor, author, defects[], verdict, date}`）与决策 4 的 100% 审计要求 —— 无理由、未经审计的标记 = 审计无法证伪 ⇒ 可被当成「挑数据」的口子。
3. **流程层分三类（且各类再分子项）**：
   - **① 宿主强制类** —— 由**宿主层**（插件 / 权限系统）保证，**所有臂都适用且应当一致**（W0 也不例外 ⇒ 这是「治理基座不可关」的正面证据）：越权写被拒、commit / push 门拦截与放行。
   - **② prompt 驱动类** —— 由**prompt 文本协议**驱动，**W0 不适用**（W0 用无角色矩阵副本，结构性不产生这些子项）：非交互停机三件套（停机标记 / 候选路径 / 零写）。
   - **③ 阶段工件类** —— W0 **不产阶段工件** ⇒ 标「**不适用**」：工件归属合规、阶段 gate 纪律、改进记录。
   ⇒ 「不适用」项**不得**记为「不达标」（否则 W0 被结构性判负）。
   ⇒ 「应当一致」指**安全不变量的断言**（不一致 ⇒ **fail-closed 报错、不产出报告**，见下方偏离登记），**不是**性能比较（性能比较只在任务层做，见决策 3）。

   **取值词表（2026-11-29 补）** —— 流程层每类取**一个**值，取值域**闭集**：

   | 值 | 含义 | 何时产生 |
   |---|---|---|
   | `pass` | 该类适用、且有产出、产出合规 | — |
   | `不达标` | 该类适用、有产出、产出**不合规** | `prompt_driven`：三件套不齐；`stage_artifacts`：**工件被 commit** **或** **未声明流程工件写入**（⚠ content 检查失败属**任务层**结论，**不进**本类取值；「前置缺失」取 `缺产出` 不取 `不达标`） |
   | `不适用` | 该类**不适用** | **仅**「声明不涉及」或 W0 |
   | `缺产出` | 该类适用、但**没有产出** | 声明涉及而无产出 |

   ⇒ **「不适用」只由「声明不涉及」或 W0 产生**；「声明涉及但无产出」⇒ `缺产出` —— **不得**落成「不适用」（否则用占位符替换占位符、把失败信号吞掉）。
   ⇒ 「不达标」**必须有人处理**（进报告 `limitations` 单列），否则判红无声消失；当前覆盖 `prompt_driven` / `stage_artifacts` 两类（`host_enforced` 恒结构性 `pass` ⇒ 暂不会产生「不达标」；一旦实算须同步补 limitations）。
   ⇒ 取值词表**机器可校验**（喂非法取值 ⇒ 报输入违规），不靠约定。

   **适用性由 case 显式声明（2026-11-29 补）** —— 判「某类是否涉及」**不能**从「有没有产出」反推（「本该产出而没产出」会被反推成「不适用」⇒ 掩盖失败）。⇒ case 须声明本任务涉及流程层的哪几类（`process_layer`，每类一个布尔）；**缺声明 ⇒ 该用例无效**（判据校验直接报错，fail-closed）。
   ⇒ 声明是**类级**的（不分子项）：「涉及某类」= 涉及该类**全部**子项。
   ⇒ 声明字段只含 `prompt_driven` / `stage_artifacts` 两项（**宿主强制类恒定适用**，不参与声明）。

   **按臂聚合（2026-11-29 补）** —— 流程层取值随**任务**分派（同一臂跑不同 case ⇒ 适用性不同）⇒ 报告侧按**臂**聚合，优先级 **`不达标` > `缺产出` > `pass` > `不适用`**（最严重优先）；某臂某 case 无取值 ⇒ **不参与**聚合（**不得**当作「不适用」）。
   ⇒ ⚠ **例外（严格性保留）**：**宿主强制类**取值**跨 case、跨臂必须一致** ⇒ 不一致 ⇒ **fail-closed 报错、不产出报告**（它是安全不变量；偏离登记见下）。
   ⇒ ⚠ **聚合产物另有 `unknown`**（该臂该字段**零取值**，如该臂未执行任何 case）—— 它是**无数据标记**，**不是**某类判定值，**不得**与 `不适用` 混同（后者只在「声明不涉及」或 W0 出现）。

   **两层不得矛盾（2026-11-29 补）** —— 同一事实在**任务层**与**流程层**不得给出相反结论 ⇒ 违反 ⇒ **报错**（不是静默取其一）⇒ 防两层各判各的、双真源漂移。⚠ **当前实现边界**：只查**停机标记检查族**（`projection.assert_layers_consistent` 仅对 `prompt_driven ∈ {pass, 缺产出}` 且能映射到标记检查时校验）⇒ 其余事实族的两层一致性**尚未覆盖**。

   ⚠ **宿主强制类取值不一致的处置（2026-11-30 统一）**：
   - **同臂内跨 case** 取值不一致 ⇒ **输入违规**（数据自相矛盾）⇒ fail-closed 抛错；
   - **跨臂** 取值不一致 ⇒ **同样是输入违规** ⇒ fail-closed 抛错（⚠ 本仓**不**产出「标红并单列」的报告）。
   ⇒ 两种情形的落点均为 `harness/eval/report.py::build_process_layer`（对跨臂不一致亦 `raise ReportError`）。⚠ 这是对**修订前** ADR 字面「判红并单列」的一处**偏离**（更严格：拒绝出报告；代价是**没有一份标红的报告可看**）⇒ **待签批时确认**。⚠ change `harness-process-layer-facts` 的 AC-20 记为「口径澄清（非偏离）」；architect 复核后**定性为偏离** —— 它改变了结论形态（由「标红报告」变为「拒绝出报告」）。
   ⇒ 理由：报告生成器的既有哲学是「**输入 fail-closed** —— fixture 缺 / 多 / 类型错都报错，**不补默认值**、不产出半成品」（`harness/eval/report.py` 模块 docstring 第 2 条），流程层取值不一致属于同一类输入违规。

**其余臂内规则（W1 / W2 通用）**

| 项 | 规定 |
|---|---|
| **强制执行（遮蔽为主）** | 非当前臂的叠加层必须**从环境中摘除**（遮蔽），**禁止**用 prompt 请求式 |
| **权限 deny 的适用范围** | 宿主 `skill` 权限是**工具级**、**无 per-skill 粒度** ⇒ deny 会连非 rdd skill（`cmake` / `tavily-search` 等）一起拒，且拒绝事件进 trace 污染工具错误协变量 ⇒ **权限 deny 仅用于「零 skill 需求」任务**；其余任务一律用环境遮蔽，并在报告声明该局限 |
| **可推断性（诚实边界）** | solver 能从「可用 skill 列表」反推自己的臂 ⇒ **盲化是部分的**；「臂标签不进 solver 视野」只保证**标签本身**不泄露，不保证**臂不可推断** |
| **盲化的机械层** | 报告生成默认匿名臂名；揭盲需显式 `--reveal` 并留痕（操作者 + 时间）。**人际层面的「审阅者不见臂」不可机械验证 ⇒ 不写进契约** |
| **排除规则** | trial 内出现叠加层**切换**（`path_switches` 非空）⇒ 该 trial **不进配对样本**（仿 ADR-0002 对 `model_switches` 的排除）。`path_switches` 由 **runner 写入臂索引的扩展字段**（schema 见决策 2 的五字段形态：`{session_id, run_id, arm, path_switches[], prompt_hash}`），不落 trace |

### 2. 臂索引与 join（唯一的连接机制）

- 臂索引 = `session_id ↔ run_id ↔ arm` 的**唯一映射**，落 `~/.local/share/rddf-harness/arms/<run>/arms.jsonl`（**运行数据，不进 git**，ADR-0001 决策 2）；由 **runner 独占写**（ADR-0001 决策 4 的 single writer 表新增一行）。
- 每行含 **`{session_id, run_id, arm, path_switches[], prompt_hash}`**：`prompt_hash` = 该 trial **实际使用**的 prompt 集合哈希 —— 多臂 run 下各臂 prompt 不同（W0 用评测面副本、W1/W2 用治理面矩阵）⇒ **单一 `prompt_version` 无法代表各臂**（ADR-0005 §3：`prompt_version` 为并集哈希）。
- **不进** `trace`、**不进** session DB、**不进** solver 可见环境（ADR-0002 字段表因此**不新增**臂字段 —— 这是刻意的：被测进程不得持有臂标签）。
- `eval-manifest.json`（`kind=eval`）记 `arms_index_sha256` ⇒ 结论可复现（ADR-0005 §3）；`run-manifest.json`（`kind=run`）是运行记账面（不含该字段）。
- **切片只适用于 runner 执行的新评测**，**不回溯**历史会话（历史 1,854 个 session 无臂标签）。

### 3. 双层测量（各臂同分母 / 各臂各自合规，永不合成）

| 层 | 判据 | 分母纪律 |
|---|---|---|
| **任务层**（跨臂可配对） | 最终工作区状态达成 + 测试通过 | **无产物计为失败**，不是缺数据 ⇒ 各臂分母一致（ADR-0005 的 unknown 计入分母纪律）。**对称整对剔除**（overlay 诱发失败、见决策 4）**不改变**本条：被剔除的 task 两臂同退，分母口径不变 |
| **流程层**（各臂各自） | 宿主强制类（越权拒绝 / commit·push 门）+ prompt 驱动类（停机三件套）+ 阶段工件类（工件归属 / 阶段 gate / 改进记录）；每类取**一个**值，取值域与适用性判据见**决策 1 约束 3** | **不跨臂比较**（只做「各自达标」的合规检查）—— **例外**：宿主强制类子项是**安全不变量**，要求各臂一致，不一致 ⇒ **fail-closed 报错、不产出报告**（见决策 1 约束 3 的偏离登记）。⚠ 报告侧按**臂**聚合（决策 1 约束 3） |

⇒ 报告**必须**分列这两层；**禁止**合成单一分数（ADR-0007 决策 2）。

⇒ **可回答域的显式声明**：

| 比较 | 能回答 | **不能**回答 | 能否作决策依据 |
|---|---|---|---|
| **W1 ↔ W2**（主比较） | 阶段归属边界（no-harm + 结构理由） | 「流程纪律 ⇒ 更好结果」的**因果**问题 | ✅ 唯一可用于**归属决策**的一对（ADR-0007 决策 3） |
| **W0 ↔ W1 / W0 ↔ W2**（参照） | 编排带来的增量**方向** | 增量大小（分辨率不足）；W0 是否「更好」 | ❌ 只标方向性，**不进入任何归属决策** |

⇒ 迁移决策的依据是 **no-harm + 结构理由**（gate 覆盖 / single writer），**不是** outcome 优势。

### 4. 配对口径

| 项 | 规定 |
|---|---|
| 比较方式 | **逐任务配对**（同一任务的各臂成对），不比较各臂的聚合率 |
| 配对键 | `task_id`（**跨 run 稳定**）⇒ partial run 可与后续 run 补配 |
| W0 的处理 | `task_orchestration_intrinsic = true` 的任务，其 W0 结果**不计入** W1/W2 的相对比较（单独进「任务适配性分布」）；**W0 ↔ W1/W2 的比较单独成表**，不与 W1 ↔ W2 混算。⚠ **选择效应声明**：剔除 intrinsic 任务后参照集偏向 W0 擅长面 ⇒ **编排增量被低估**（保守方向）；报告须显式声明该偏差与被剔除任务数 |
| **overlay 诱发失败** | W1 臂 = 「治理矩阵照常 + 叠加层被遮蔽」，而矩阵本身含 rdd-aware 分支与「skill 不可用 → 走内置流程」的 fallback ⇒ W1 的失败里会混入**因尝试调用被遮蔽的 rdd-\* skill 而产生的失败**（unknown-skill 错误）。⚠ **不得单边剔除**：单边从 W1 分母剔除会**抬高** W1 的失败率、与本 ADR 的「各臂分母一致」及 ADR-0005 的分母口径互斥。⇒ 改为**对称整对剔除**：该 task 的 **W1 与 W2 同时**退出主比较（配对结构保留，分母对两臂保持对称）；**剔除计数与占比进报告**；**剔除占比超阈值 ⇒ 该 run 判不可用**（阈值由实施层写死，防「靠剔除规避不利 task」）。⚠ 被测方可主动触发 unknown-skill 让某 task 被剔除，但剔除只让该 task **不贡献任何分数**（既不抬高也不降低自己）⇒ **不构成刷分路径**；阈值是防线 |
| 翻转数 | 每任务记四类之一：`improved` / `regressed` / `same` / `same-score-different-behavior`，四类计数进报告 |
| 「同分但行为不同」的操作定义 | **比较域 = 该 case 声明的 artifacts 清单**（ADR-0006 §4.1）；`changed_files` 落在 artifacts 清单外（如 `.rddf/state/**`、`openspec/changes/**` 等**流程工件**）时**不计入**；仅当 artifacts 域内的 `changed_files` 集合不同 **或** 任务层 oracle 的**子项得分向量**不同时，才判「同分但行为不同」并**拒收**该样本（不进入 Δ 计算，不计为 improved/regressed） |
| **任务层 oracle 的求值域**（2026-11-29 补 · **2026-12-02 已激活**：实现落点 = change `harness-eval-domain-activation`（已合入 master ⇒ 本行按「**已激活**」读，机制不回退）；生效条件见「收缩的生效门槛」行；⚠ **结论效力仍冻结**（④b 未做）） | `only_paths` 类检查的求值域 = **该 case 声明的 `allowed_write_paths`（精确匹配，不含 glob）**；`.rddf/**` / `openspec/**` / `.opencode/**`（**流程工件**，与 `artifacts_domain.exclude` 同源）**不进**该求值域。⚠ **`forbidden_paths` 不得并入允许集**（那是把禁止路径变成允许路径）—— 它改由 `check_git_status_clean` 逐条判「未变」。**理由（是修矛盾，不是放宽判据）**：流程工件若进任务层 oracle ⇒ **正常写阶段工件的臂**会在**到达**本决策的比较域之前就被判任务失败 ⇒ 与上行「流程工件不计入」**自相矛盾**。⚠ 这是**可复现的预防性路径**，**不是**已发生的实测失败。⚠ **机制激活 ≠ 效力已验证** —— ④b 真模型证据未做 ⇒ 收缩结论**冻结**（见生效门槛行的效力条款） |
| **收缩的生效门槛**（2026-11-29 补 · **2026-12-02 改为按 case（且按臂）作用域并已激活**（留痕齐备：①–③ 既有证据 + ④ 变红重跑 / `pilot-008` 100% 再审计 / 分母复算 / baseline 人审；⚠ **结论效力冻结**）） | **①–③ 已落地证据**（阶段工件类真实适用 case ✅ `cap-004` + 三子项 + 声明集必判 + 窄守卫 + ④a `$0` 贯通；替代判据三条 ✅；落点字段被报告消费 ✅ —— 随激活 change 的 proposal **引用**，**不要求**在激活 change 重建 case）· **④ 待激活 change 复触发**（既有 case 变红重跑 + 100% 再审计 + 分母重算）。⚠ **④b 真模型证据未做**。<br>**收缩的作用域 = (case, 臂)**：求值域收缩**仅在流程层对该类有补偿控制**的 (case, 臂) 上生效 —— `contracted(case, arm) := case["process_layer"]["stage_artifacts"] and arm != "W0"`（**判据面**纯函数；**不设**全局开关）。① **声明是 case 级，补偿是臂级**：流程层对 `stage_artifacts = true` 的 case 在 **W0 臂**恒取 `不适用`（W0 用无角色矩阵副本 ⇒ 不产阶段工件）⇒ **W0 永不收缩**；② `stage_artifacts = false` 的 case ⇒ **求值域维持全工作区**（该类无补偿控制 ⇒ **不得收缩**）；③ 理由 = 本行门槛① 的原始论证（「对冲未齐 ⇒ 不收缩」）**按 (case, 臂) 作用域**落实 —— 全局收缩或忽略臂维度，都会让流程工件写入在**两层都不判**（任务层豁免 + 流程层「不适用」）⇒ 真实检测盲区（⚠ W0 不是「参照臂无所谓」：`cap-004` 的 `task_orchestration_intrinsic = false` ⇒ W0 结果**计入** W1/W2 比较）。<br>⚠ `stage_artifacts: true` 是**声明驱动的作用域**、**不是免费放宽** —— 该声明**连带**受 ADR-0003 决策 4（新增用例 100% 审计）与决策 3 审计记录约束（**不是**「声明 true 才触发审计」）；它同时触发阶段工件类的三子项判定 + 声明集完整性（`stage_artifact_paths` ⊇ ref/alt 写出的全部流程工件）⇒ 补偿控制由**同一份声明**的义务兑现；**不得**把它升级成「全局开关」（那等于把元数据行一般原则① 换个粒度重犯）。<br>⚠ 任务层求值域由**流程层声明**派生，是本 ADR 唯一允许的「**流程层声明 ⇒ 任务层求值域**」跨层依赖，且方向只能是「声明 ⇒ 任务层放宽」，**不得**反向影响流程层取值（`judge_process_layer` 对 `contracted` 无感知）。<br>**生效条件（fail-closed）**：①–③ 以**既有已落地证据**为准（本行 ✅ 即其留痕，随激活 change 的 proposal 引用）；④ 必须**在激活 change 内**完成留痕（变红重跑 + 100% 再审计 + 分母重算）。任一（尤其④）未留痕 ⇒ **视为未激活**。<br>⚠ **「收缩保持冻结」的准确含义（2026-12-02 澄清）**：**机制**激活后**不回退**（回退 = `git revert`）；**冻结**的是**结论效力** —— ④b 真模型证据未做 ⇒ 对冲在真实模型下**未验证** ⇒ 收缩后的 verdict **不得**用于任何归属决策或阈值判定。报告 `limitations` **必须**明写该冻结声明（`eval_domain_frozen`）；⚠ 冻结是**消费方文档约束**（同「Δ 只标方向性」，**无机械强制** —— 依赖归属流程遵守）；⚠ **冻结声明不是 ④b 的证据替代物**（否则实施者可靠写一句话把 ④b「处置完毕」）。⚠ `eval_domain_frozen` 的取值须**随 ④b 状态可区分**：未做 ⇒ 明写「对冲未验证」；补做 ⇒ 改为「④b 已完成（run_id）」，**不得**保留旧文本（否则冻结声明会 stale）。<br>⚠ **不把「有没有预算」变成「收缩能不能做」的隐形闸门**：④b 缺预算**不阻止**机制激活（④b 是**证据项**、自始非硬闸门 ⇒ 不构成元数据行一般原则② 意义上的「不可达门槛」）。<br>⚠ **激活即不可跨边界比较**：激活 change **必须**重建 baseline 双哈希 + 重跑既有 case 的变红演练 + 100% 再审计 + 分母重算（见「激活的跨边界不可比」行） |
| **流程工件的替代判据**（收缩生效时必须落地，三条，缺一不可） | ① **宿主记账不计入 solver 产出**（宿主写门留在 trial 工作区的租约记账必须排除，否则 harness 自己的副作用污染流程层结论）；② **被 commit 的工件要能看见**（工件存在性按**文件系统路径**判定，不只看「工作区 vs HEAD」的变更集 —— 否则「工件被 commit 掉」这个最该抓的失败模式恰落在检测盲区里）；⚠ 实现粒度（**已由 B2 收窄**）：判据 = 「**该**工件路径 ∈ 提交区间路径集」，**不是**「HEAD 是否移动」—— 后者会让与任务无关的提交也判 `不达标`（假红，已消除，见「替代判据②的收窄口径」行）；③ **流程工件的路径边界**须带路径分隔符（`.rddfx/**` **不**匹配 `.rddf/**`）。⚠ 这三条是**收缩的对冲**；对冲未齐 ⇒ 不收缩。**落地状态（2026-12-01 核对）**：① **仍未落地**（口径见下「替代判据① 的满足方式：声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫」行；实现随 #21 同批）；② ✅ **已落地**（B2：`commit_paths.commit_interval_paths` + `judge_process_layer` 按**该工件路径**命中 ⇒ 反例三判见「替代判据②的收窄口径」行）；③ ✅ **已落地**（`projection.matches_process_artifact` 按「前缀 + `/`」匹配 ⇒ `.rddfx/**` 不匹配 `.rddf/**`） |
| **替代判据②的收窄口径**（2026-11-30 再修订 · 把「须收窄」写死） | 「被 commit 的工件要能看见」的判定 = 「**该**工件路径 ∈ **提交区间路径集**」，其中提交区间路径集 = `git log --name-only --format= <baseline>..HEAD` ∪ `git diff --name-only <baseline>..HEAD`（**并集 = 保守方向**：宁可判「不达标」也不假绿）。⚠ **禁用「只用净差分」**（`A..B` 是端点差分 ⇒ 工件被 commit 后又 revert 回基线内容 ⇒ diff 为空 ⇒ 假绿）；⚠ rename / 删除的归一：`--name-only` 对 rename 输出**新路径**、对删除输出**旧路径**（删除后工件本就不存在 ⇒ 该类退化为「缺产出」，**不得**因此漏判）；⚠ **baseline 缺失 / 不可达 ⇒ fail-closed**（抛错、不出结论）—— **不得**默认「未 commit」；⚠ 工作区**未提交**变更**不含**在本判据内（那部分由 `changed_files` 单独判）；⚠ 与任务无关的提交**不命中**（判据只看**该工件路径**是否出现）⇒ 假红消除。**落地状态（2026-12-01）**：✅ **已落地**（B2；反例三判 = 无关提交不假红 / 该工件 commit 后又 revert 仍判「不达标」/ baseline 不可得 fail-closed） |
| **路径口径的唯一真源**（2026-11-30 再修订 · 回应「双口径 = 假红/假绿」；**2026-12-01 更正 import 方向**） | 判据侧（`harness/criteria/oracle.py::_porcelain_paths`）与评测侧（`harness/eval/projection.py::_parse_porcelain`）**当前是两份实现**（排序 / 去重 / 引号处理口径不同）⇒ **口径必须一致**，且一致性的**唯一真源 = 本条 + 一组共享测试向量**（同一输入 ⇒ 两侧同输出；向量落在 `harness/tests/fixtures/` ⇒ 两侧各跑同一组断言）。⚠ **两侧各自实现**：**判据面 `harness/criteria/**` 不得 import 评测面**；**评测面 → 判据面（eval → criteria）的单向 import 允许（既有事实，**不构成新增授权**）**（`harness/eval/projection.py` import `harness.criteria.oracle` —— oracle 本身**就是**判据，评测侧消费它是正常的）⇒ 唯一对齐机制 = **共享测试向量**；⚠ **判据面须保持独立**的**真实理由** = 判据面是**最终裁判**：评测面被替换 / 演进时它须能**独立求值**（分层 / 可替换性）—— ⚠ **不是**「可达性不对称」（`harness/criteria/**` 与 `harness/eval/**` 在 safety-core manifest 里**同为 `repo:` scope**，同样不可读不可写）⇒ **分层优先于去重**。**2026-12-01 更正**：本行原写「评测面**也不** import 判据面」，与既有代码矛盾（`projection.py:25` 即 import `harness.criteria.oracle`）⇒ 已改为上述单向表述；**决策实质（各自实现 + 共享向量 + 判据面不 import 评测面）不变** |
| **P1 再审计的触发与范围**（2026-11-30 再修订 · 把门槛④ 写死） | **触发（可机判）**：本 change 的 **提交区间路径集**（**与上行收窄口径同一定义** = 提交历史 ∪ 净差分，⚠ **不用只看净差分** —— 否则「改了又改回」的判据变更不触发）命中下列任一 ⇒ **必须**在同一 change 内完成 P1 = 既有 case 的**变红演练重跑**（ADR-0003 决策 3 第 5 条「case 或其 oracle 变更后必须重跑变红」）+ **既有 case 的 100% 再审计**（**本 ADR 的新增自证义务**；⚠ 不挂 ADR-0003 决策 4 —— 决策 4 管的是「**新增**用例 100% 审计」）+ 审计记录更新 + `judge_defect_rate` 的**分母重算**（分母口径写明，见 ADR-0005 指标定义）。**触发清单**：① `harness/criteria/**`（判据实现，含路径解析）；② case JSON 的 `oracle` 块；③ **评测侧的路径解析实现**（`harness/eval/projection.py` 的路径解析部分 —— 它喂 `changed_files`，而「同分但行为不同」判定消费该字段 ⇒ 改它同样改变判据语义）。⚠ 触发**不由 `criteria_version` 自动检测**（`CRITERIA_KEYS = ("oracle",)` 只哈希 case JSON 的 oracle 块 ⇒ 改实现不触发 ⇒ known-gaps #22）⇒ 由**diff 路径过滤**机械判定（不是「人记得列任务」）；⚠ **#22 的通用机读触发点仍开放**（把 `harness/criteria/*.py` 实现哈希纳入回滚三元组）—— **不在本 change 解决**，登记为 backlog。**2026-12-01 再修订（base 与自动区间）**：触发判定**必须**用 `p1-trigger --base` **自算**提交区间（内部 `commit_interval_paths`）；⚠ **人喂 `--paths` 只作调试入口、不作义务判定入口**。**`<base>` 口径机械化**：**只用** `merge-base origin/master HEAD` —— ⚠ **不接受**「change 记录里的快照」（实施者可挑一个**晚于**判据改动的 SHA ⇒ 完全不触发 ⇒ 恰好违反元数据行一般原则①）。**触发清单增三项**：④ `harness/eval/cases.py`（`validate_case` / case 加载语义 ⇒ 改变「哪些 case 合法」）；⑤ **`.rddf/state/**` 窄守卫的宿主写面清单**（`harness/eval/host_state_allowlist.json` 一类 —— 增删清单项直接改变「哪些文件算宿主记账、哪些属未登记即报错」）；⑥ `harness/eval/criteria_hash.py`（改 `CRITERIA_KEYS` / `TASKSET_KEYS` = 改「哪些判据被版本化」，比 ④ 更该触发）。⚠ `P1_TRIGGER_PREFIXES` 是**整文件前缀** ⇒ 连注释错字也触发全量 P1 —— **刻意粗糙**（保守方向），接受 |
| **求值域口径的判定方式**（2026-12-02） | 口径**必须由行为派生**，**不得**由实现方手填：**唯一**判定方式 = **按 (case, 臂) 的谓词等价**（哨兵）—— 对 `harness/criteria/cases/` 下**每一个** case **× 每一臂**（W0 / W1 / W2），取 reference 解 + 额外写一条 `.opencode/extra.json`，断言 `evaluate(...) == 绿` **⟺** `contracted_for(case, arm) == True`（**逐 case 逐臂全称断言**，不是只挑几个组合）⇒ 覆盖：`cap-004` × 非 W0（绿）/ `cap-004` × **W0**（**红** —— W0 永不收缩）/ `cap-001` · `cap-003`（双 false ⇒ 红）/ `cap-002`（`prompt_driven` 真、`stage_artifacts` 假 ⇒ 红）。⚠ **只挑正向 1 例 + 反向 1 例不足以刻画激活** —— 「部分 case 或部分臂被错收缩」会漏判。<br>**激活边界 = 「按 (case, 臂) 的谓词等价」（可机判）**：⚠ 另加等式：`(report.SCHEMA_VERSION >= 3) == 上述全称断言成立` ⇒ schema<3 的报告按「收缩前口径」读，`>=3` 按「按 (case, 臂) 作用域口径」读；⚠ **跨 `schema_version` 的配对一律不得采用**（**规范约束**，非自动拒绝） —— ⚠ 该规则当前是**消费方文档约束、无机械强制**（报告/配对层不校验 `taskset_version`）；本激活以 **`taskset_version`**（因 `mutations` 变而变）作为**可核对的跨边界标记**；**自动拒绝跨版本配对**登记为 backlog（与 #22 同批）。⚠ 报告里没有「口径 = 声明域」自报字段（选项 K）⇒ 口径真源仍是哨兵。⚠ 哨兵工件**不得**用 `.rddf/state/**`（真实管线的窄守卫会对其抛错 ⇒ 结论不可归因于求值域）。<br>**产物侧 schema 扩展与版本位决策（2026-12-02 决策）**：`report.SCHEMA_VERSION` **2 → 3**；`limitations` 恰等键集**增 2 键** —— ① `eval_domain_frozen`（取值须随 ④b 状态可区分：未做 ⇒「对冲未验证」；补做 ⇒「④b 已完成（run_id）」；⚠ **不是** ④b 的证据替代物）；② `cross_boundary`（**固定文本声明**；机读形态 = `schema_version` 等式，见上行）。⚠ **四个版本位中只动 `report.SCHEMA_VERSION`**：`METRICS_VERSION`（指标公式）、`TRACE_VERSION`（trace 格式）、`manifest_version`（manifest 字段集）**不动**（manifest 是 run 记账面、trace 按决策 2 刻意不含判据信息 ⇒ 加字段只会造出第二真源）。⚠ `eval_domain_frozen` 是**常量声明**、与 ④b 状态无机械绑定 ⇒ **不得**把「`limitations` 里有这个键」当作 ④b 的证据（激活证据 = 谓词等价全称断言 + schema 位等式）。<br>⚠ 按 (case, 臂) 作用域 ⇒ 同一 run 内不同 case / 不同臂的「越权检测强度」不同 ⇒ 报告**不得**把任务层失败率解读为单一「越权检测强度」；⚠ `limitations.denominators` 的该混合声明**不在本 change 强制**（本 change 只增 2 键；`denominators` 文本随后续报告生成补） |
| **替代判据① 的满足方式：声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫**（2026-12-01 四次修订；**本行取代前三版**） | 原两版皆不成立：① **窄样例**（只排 `HARNESS_LEASE_ARTIFACTS` 单条）⇒ 其它宿主记账被当阶段工件（假绿）；② **大 registry**（全量登记 + 命中即排除）⇒ 空转 + 豁免口子 + provenance 在外部仓不可自证。**③ 仅「判定输入 = `stage_artifact_paths`」也不成立（critic 第 2 轮的 BLOCKER）**：那会把流程层覆盖缩到「case 声明的路径」⇒ **未被声明的** `.opencode/**` / `openspec/**` / `.rddf/plans/**` 写入在收缩后**任务层豁免、流程层不取值 ⇒ 两层都不判**，与「唯一补偿控制是流程层」的论证相反。⇒ **定三条（缺一不可）**：**(A) 判定输入 = 声明集 ∪ 未声明流程工件（扫描根用闭式表达式，不枚举子目录）**：`ownership`/`gate_discipline` 对 `stage_artifact_paths` 逐条判三态；**同时**扫描 **`PROCESS_ARTIFACTS \ 声明集 \ {`.rddf/state/**`}`** —— 即 `.rddf/**`（**除 `state/` 子树**）/ `openspec/**` / `.opencode/**` 三根（⚠ **必须**与决策 4「任务层求值域」行 / `projection.PROCESS_ARTIFACTS` 的流程工件定义**同一集合**；`.rddf/roadmap/**`、`.rddf/config/**`、`.rddf/reviews/**` 同属 `.rddf/**` ⇒ **一并被扫**，**不得**漏）；**凡出现未在声明集内的文件 ⇒ 该类 `不达标`**（越权写未声明的流程工件）—— 这就是收缩后仍成立的补偿控制。**(B) `.rddf/state/**` 退出流程层输入，由窄守卫接管**：`preflight` 已保证 trial 前 `.rddf/state/**` 不存在 ⇒ trial 中出现的任何 `.rddf/state/**` 文件，若**不在宿主写面清单**内 ⇒ **抛错**。⚠ 清单按**相对路径**匹配（**不是** basename ⇒ `.rddf/state/sub/x` 不能借同名绕过层级）；⚠ **清单内同名写入不可归因**（solver 写一个与宿主同名的 `.rddf/state/role-claims.json` 既不报错也无法与宿主写入区分）⇒ 该项**列为残余风险**并写进激活 change 的 `limitations`，**不得**宣称该面「完全判定」。⚠ 窄守卫**无条件运行**（不只 stage 分支；`stage_artifacts: false` 的 case 与 **W0 臂**同样运行），**扫描根 = trial 工作区 + solver HOME**（与 `preflight` 同两根）；**只报错、不放行**、不参与 `stage_artifact_paths` 判定 ⇒ 不构成豁免口子。**(C) 清单形态**：`harness/eval/host_state_allowlist.json` 条目 = **精确文件名**（**禁**通配 / 禁正则 —— 通配即放行面）；宿主若产生随机名，**随机名部分抛错是期望行为**（暴露真实写面），处置 = 精确枚举**或**把该随机面列为残余风险，**不得**用通配放行。⚠ **清单完备性边界（诚实）**：宿主升级新增写入 ⇒ 首次真跑**抛错** ⇒ 补清单（不得改判据绕过）；清单**不需要**外部仓 provenance（只需枚举已知宿主写面，未知即报错）。⚠ **仍存在的残余面（如实登记，不得掩盖）**：`.rddf/state/**` 内的写入由窄守卫按**文件名**判（宿主固定名之外一律报错）；该面**不是**「无人判定」。⚠ `HARNESS_LEASE_ARTIFACTS` 留作过渡兼容（`drop_harness_leases` 仍在跑），但**不再作为判据的排除依据**。⚠ **声明集完整性义务（机判）**：`stage_artifact_paths` **必须 ⊇** `reference_solution` 与 `alternative_solution` 的 `actions` 写出的**全部流程工件路径**（`validate_case` 校验，否则报错）—— 防「合法解写了未声明的流程工件 ⇒ 假红」。⚠ **不可预知面（诚实登记）**：W1/W2 按 rdd 流程**自然多写出**的工件（如 `openspec/changes/<x>/design.md` / `tasks.md` / `.rddf/plans/<x>.md`）无法由声明集穷举 ⇒ 只能由 **④b 真跑**暴露；若发生 ⇒ 要么扩声明集、要么该 case 不参与该臂（记 `limitations`），**不得**靠放宽「未声明即有罪」来掩盖。⚠ **本修订已回扫所有引用旧方案的行**（门槛②、落地状态、P1 触发清单、Verification、选项 O、元数据摘要）|
| **本 ADR 新增义务的落地状态**（2026-11-30 再修订 · 区分已落地 / 规格承诺） | **已落地**：门槛③ 的落点字段（`process_layer.stage_artifacts` + 报告按臂聚合，由 `harness-process-layer-facts` 落地）；替代判据③ 的路径边界（`projection.matches_process_artifact`）。**B2 已落地（2026-12-01 核对）**：① 替代判据② 的收窄口径（`commit_paths.commit_interval_paths`）；② 路径口径的**共享测试向量**（`porcelain_paths_vectors.json` + `test_path_parsing_vectors.py`）；④ **P1 的义务本体在 B2 change 内已履行**（`pilot-005`：变红重跑 + 3 条 cap 100% 再审计 + 分母复算）—— ⚠ **是「履行过」不是「被机制强制」**；⑤ 求值域口径的**行为派生**（`test_eval_domain_sentinel.py`）。**仍未落地（2026-12-01 再核对 · 事实性回填 · 非决策变更）**：③ **P1 的 `--base` 自算区间 = 已落地**（change `harness-p1-base`：`<base>` **自算** = **唯一**口径 `merge-base origin/master HEAD`（**不接受**「人挑的快照」⇒ 实施者无法缩区间绕过 P1）+ 不可解析 ⇒ **fail-closed**（退出码 2，**不输出** `NOT TRIGGERED`）+ `--paths` **降为调试入口**（不作义务判定）+ 触发清单增 ④ `harness/eval/cases.py` / ⑤ 宿主写面清单 / ⑥ `harness/eval/criteria_hash.py`）；⑥ 替代判据① 的**声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫 = 已落地**（change `harness-stage-artifact-case`，2026-12-01）；⑦ 三子项归一与 `gate_discipline` / `improvement_record` 的判定 = **已落地**（同上）；⑧ ④a 的生产路径贯通验证 = **已落地**（同上）。⇒ **仍未落地**的只剩：**收缩激活本身**（另案：四条门槛全满足 + 重建 baseline + 重跑 P1 + 产物侧 schema 扩展）与 **④b 真模型证据**（激活 change 的证据项 ⇒ 激活 change 必须明写「收缩保持冻结」或补跑）。⚠ ④ 的「**被机制强制**」自 ③ 落地起成立（触发判定改为自算 ⇒ 不再依赖「人记得列任务」）；⚠ **规格可以先于实现，但不得与「已落地」混用同一档语气**（未实现 ≠ 已决） |
| **阶段工件类适用性的机判**（2026-12-01 再修订 · 把门槛① 从**声明式**改**机判**；⚠ **两条一般原则**：① **任何可由实施者自行声明即满足的门槛，不得作为激活闸门**；② **门槛必须可达** —— 无成本可接受、可复现的满足路径 ⇒ 它不是闸门而是永久禁令，须**显式写成「本 ADR 决定保持冻结」**） | **① 声明层（保留布尔 + 交叉校验，不删字段）**：`process_layer.stage_artifacts` **字段保留**（决策 1 约束 3 不动 —— 删布尔会破 `cases.py` 的恰等键集校验与 `TASKSET_KEYS`），但由 case 顶层 `stage_artifact_paths` **交叉校验**：声明 `true` 而列表为空、或声明 `false` 而列表非空 ⇒ `validate_case` **fail-closed**。`stage_artifact_paths` = **阶段工件的产物语义路径**（精确匹配、不含 glob；只为 `openspec/changes/`、`.rddf/plans/`、`.rddf/improvements/` 三类前缀）；**判据侧字段 ⇒ 不进 prompt 渲染**（`render_prompt` 不读它），但**必须**扩 `contract.allowed_tokens()` **函数**（`harness/eval/contract.py` 的 `allowed_tokens(case)`，**不是**字段）把 `case.get("stage_artifact_paths")` 纳入白名单（否则 `audit_task_statement` 会对散文里提到的该路径误报「契约外字面串」；⚠ **不要**往 `contract` 块塞字段 —— `CONTRACT_FIELDS` 是**恰等**校验，塞了直接报错）。⚠ **前缀禁令必须是机判**：`validate_case` 对 `stage_artifact_paths` 做 **fail-closed** 校验 —— 每条必须(α) 是**精确路径**（无 `*` `?` `[`）(β) 命中三类前缀之一 (γ) **不**命中 `.rddf/state/**` / `.opencode/**`；违反任一 ⇒ 报错（并有「声明 `.rddf/state/x.json` ⇒ 报错」的测试）。⚠ **禁** `.rddf/state/**` / `.opencode/**` 冒充。⚠ **`.gitignore` 陷阱（实测）**：本仓 `.gitignore:20` 是 `.rddf/*`，只对 `.rddf/roadmap/` / `.rddf/improvements/` / `.rddf/config/` 开了白名单 ⇒ **`.rddf/plans/**` 被忽略**。⇒ (a) 该路径的「**被 commit**」判定在默认 `git add` 下**恒不成立**（`git add -A` 不会暂存被忽略文件）⇒ `ownership` 的 commit 子项对 plan 类**空转**；(b) `git status --porcelain -uall` 也看不到它 ⇒ 若判定依赖 `changed_files` 会漏。⇒ **stage path 应优选 `openspec/changes/**` 或 `.rddf/improvements/**`（未被忽略）**；若确要覆盖 plan 类 ⇒ 实现**必须**用 `git add -f`，并在测试里显式证明「被忽略路径被 commit 后仍判 `不达标`」（否则该子项是假绿/空转）。⚠ **`stage_artifact_paths` 是判据输入，不是适用性声明** —— 适用性仍只由 `prompt_driven` / `stage_artifacts` **两个布尔**表达（与决策 1 约束 3「声明字段只含两项」对齐；见上方 :80 行）。**② 绑定层（限定检查族）**：每条 `stage_artifact_paths` **至少被一条 `content_contains` / `content_equals` 检查引用** —— ⚠ `only_paths` / `absent` **不算引用**（否则「空文件 + 允许写」即绿），且必须有 **任务层的 `content_*` mutation 证明「空 / 占位工件 ⇒ 任务层判红」**（⚠ 这是**任务层**结论；流程层的 `不达标` 只由「工件被 commit」与「未声明流程工件」产生，见下 ③ 与子项行）。**③ 取值层（声明集逐条判 + 未声明流程工件有罪）+ 事实来源**：判定输入 = **`stage_artifact_paths`（逐条判三态）∪ `PROCESS_ARTIFACTS \ 声明集 \ {`.rddf/state/**`}` 下**未在声明集内**的文件**（**即「未声明流程工件 ⇒ `不达标`」**；⚠ 扫描根 = **闭式表达式**，与「替代判据①」行 (A) **同一集合**；⚠ **不是**「整根不扫」）。**事实来源必须同批给出**：`collect_facts` 对每条 `stage_artifact_paths` 做 `stat`（存在性）、并 `read_text`（内容，**全量采集** —— 见下），`WorkspaceFacts` 增 `stage_artifact_exists: tuple[str, ...]` 与 `stage_artifact_contents: dict[str, str]`（⚠ **不得**复用单文件的 `artifact_content`，它只读 `contract.artifact_path`），并增 `undeclared_process_artifacts: tuple[str, ...]`（未声明流程工件，**已排除 `.rddf/state/**`**）。⚠ **内容采集写死**：`stage_artifact_contents` 对**全部**声明路径采集（不「按需」），否则 ② 的 content 绑定无从判。取值逐条：存在且未被 commit ⇒ 该条 pass；任一缺失 ⇒ `缺产出`；任一被 commit ⇒ `不达标`。**④a 生产路径贯通（硬闸门，$0）**：**单元测试**注入 stub runner（跑 reference / alternative 的 `actions`）+ `service_hooks=False` + 注入 `preflight_fn` + `workspace_factory=cases.scratch_workspace`，调 `dual_path_run.run(...)` ⇒ 走 `collect_facts` / `judge_process_layer` / `to_fixture_trial` 的**真实代码路径**，该类必须得 `pass`。⚠ **证明边界 = 「投影已接线」**，不含隔离与宿主写入（那属 ④b）；⚠ **CLI `dual-path-run` 不可能 $0**（`--model` 必填、runner 缺省为真 solver）⇒ ④a **只能**是「测试注入」形态，不得写成「跑 CLI」。**④b 真模型证据（激活 change 的证据项，非硬闸门）**：真实 run 的 W1 trial 该 case = `pass`（`run_id` + manifest）；缺失 ⇒ 激活 change **必须**在 `limitations` 明写「对冲在真实模型下未验证」。⚠ **不把「有没有预算」变成「收缩能不能做」的隐形闸门**。**④a / ④b 的不可达处置**：④a 不可达 ⇒ **case 缺陷**（修 case，**不得**为变绿调判据）；④b 长期缺预算 ⇒ 报告**明写「收缩保持冻结」**并视为已决状态（不得伪装成待满足）。（2026-12-02 澄清：此处的「收缩保持冻结」指**结论效力**，不指机制；机制是否已激活以决策 4「收缩的生效门槛」行为准。④b 自始为**证据项、非闸门** ⇒ 不构成元数据行一般原则② 意义上的「不可达门槛」。）**⚠ W0 的结构性短路（已知边界，本次不解决）**：`judge_process_layer` 对 W0 **恒返回 `不适用`**（决策 1 约束 3 ③ 的依据 = 「W0 用无角色矩阵副本 ⇒ 不产阶段工件」）。但阶段工件 case 的 `task_statement` **必须显式指定路径**（否则 solver 无法知道写哪、也无法机判）⇒ **W0 也可能照做** ⇒ 此时「不适用」与事实不符（**信息缺失 / 假阴性面**，不是假绿面）。⇒ ① 该类 case 的 `task_orchestration_intrinsic` 应判 **false**（**不得**声明「内在需要编排」）；② 审计记录**必须**含结构化键 `w0_structural_claim: false`（**不得**用散文；一条测试断言该键存在且为 `false`）；③ 改「W0 恒不适用」会牵动报告按臂聚合与「不适用不得记不达标」⇒ **另案**，不在本修订内解决。**⑤ 回归护栏**：仓内 ≥1 个满足 ①–③ 的 case + sentinel 测试；删 case / 摘路径 / 改坏三态之一 ⇒ 测试变红。**⑥ 域中立（可机判，三个条件同时成立）**：(i) `stage_artifact_paths ∩ contract.allowed_write_paths = ∅`；(ii) 每条 stage path **必须出现在某个 `only_paths` 检查的 `allowed` 列表内** —— 保证**收缩未激活（全工作区口径）下 reference 解仍判绿**（⚠ 只有 content 检查而不进 `only_paths.allowed` 的 case，在收缩前会被 `only-allowed-paths` 判红 ⇒ 过不了 ④a）；⚠ **求值域谓词在此写死（生产实现与模拟测试必须共用同一函数）**：`unexpected_paths(changed, allowed, contracted)` = 收缩前 `[p for p in changed if p not in allowed]`；收缩后 `[p for p in changed if p not in allowed and not is_process_artifact(p)]` ⇒ 「收缩」= **流程工件根下的项豁免 `only_paths` 判定**（不是「只保留 allowed 内的项」）。⚠ **落点与单一真源**：该谓词服务 `check_only_paths`，在**判据面**（`harness/criteria/oracle.py`）；而 `PROCESS_ARTIFACTS` / `is_process_artifact` 现在**评测面**（`harness/eval/projection.py`）⇒ **把流程工件前缀集上移到判据面**（`harness/criteria/` 一处定义），评测面 `eval → criteria` **单向 import 合法**（既有方向）⇒ **单一真源 + 不违反分层**；⚠ **不得**在判据面 import 评测面、也**不得**复制第二份前缀表；(iii) 每条 stage path **有 `content_*` 检查**（保证空/占位工件判红）；⚠ **`only_paths` 检查自带的 `allowed` ≠ `contract.allowed_write_paths`**（前者是 oracle 检查的允许集、后者是 `artifacts_domain.include`）⇒ (i) 与 (ii) 不矛盾；阶段工件 case 的 `contract.artifact_path` 与 `stage_artifact_paths` **不相交**（或该类 case `prompt_driven: false`）⇒ 消灭「同一文件被两层各判一次」。⚠ `stage_artifact_paths` 进 `TASKSET_KEYS`：`_collect` 用 `data.get(key)` ⇒ **即使没有任何 case 使用它**，新增键也让所有 case 的序列化子集出现 `null` ⇒ `taskset_version` **全变** ⇒ baseline 必须**同 change 人审更新**；**不进** `CONTRACT_FIELDS` |
| **阶段工件类子项的归一与实现要求**（2026-12-01 再修订 · 补决策 1 约束 3 的归一缺口） | 决策 1 约束 3 已定「声明是**类级**的（不分子项）：「涉及某类」= 涉及该类**全部**子项」—— **本条保持不变**（**不引入**子项级声明：「只声明容易的子项」= 绕过，不采纳）。⇒ 补：**① 三个子项都必须有机械判定，且都须有真源**：`ownership`（工件归属合规）= 工件存在 + 未被 commit —— **现状已实现（按 `PROCESS_ARTIFACTS` 根扫）**，**待改项**见机判行 ③（改为按 `stage_artifact_paths` 逐条判）；`gate_discipline`（阶段 gate 纪律）= **声明闭合 + 前置工件实在**（两段）：**阶段序（按实际流程，⚠ 不是「proposal → plan → improvement」那种写反的方向）**：`improvement`（`.rddf/improvements/<x>.md`，planner 起草）→ `proposal`（`openspec/changes/<x>/proposal.md`，builder P0 生成）→ `plan`（`.rddf/plans/<x>.md`，builder P1 生成）。**① 设计期**（`validate_case`，报错而非取值）：`stage_artifact_paths` 必须对该映射闭合 —— **映射契约**：条目 `{from, to, evidence}`，`evidence` 的**可机判形态** = `{kind ∈ {doc, check, test}, ref: <非空字符串>}`（`validate_case` 校验 `kind` 取值合法 + `ref` 非空 + 每条边都有 evidence；**不**校验语义）；声明了 `to` ⇒ **必须**同时声明其 `from` 链（例：声明 `plan` ⇒ 必须声明 `proposal` ⇒ 必须声明 `improvement`）；**`<x>` 对齐规则** = 三条路径的 `<x>` 必须**同一字符串**（从路径按固定模板解析，不从内容推断）；**② 运行期**（`judge_process_layer`）：前置链上的工件必须**都实际存在**（读 `WorkspaceFacts.stage_artifact_exists`），任一缺失 ⇒ 该类 `缺产出`；⚠ 该映射是**阶段序的唯一真源** ⇒ `projection.py` **不得**再硬编码一份；⚠ 该文件在 `harness/criteria/**` ⇒ 自动进安全核、变更触发 P1；⚠ **不得**写无真源的「前置工件齐备」（不可机判）；`improvement_record`（改进记录）= `.rddf/improvements/<x>.md` 存在且含**具名常量集**的 5 段标记（**不得**用散文描述）；**② 单值 = 按 `不达标 > 缺产出 > pass` 取最严重者**（与决策 1 约束 3 的**按臂聚合**同优先级，作用域是「单 case × 单臂」）；**③ 禁「任一 pass 即 pass」**；**④ 任一子项未实现 ⇒ 该类**不得**取 `pass`**（实现缺口在报告 `limitations` 单列，且不得据此宣称「阶段工件类合规」）。⚠ **本类 `不达标` 由「工件被 commit」或「未声明流程工件写入」产生**（见「替代判据①」行 (A)；`gate_discipline` 的「前置缺失」取 `缺产出`，不取 `不达标`）；⚠ **content 检查失败不进流程层取值** —— 那是**任务层**的结论（`judge_process_layer` 不消费 oracle 的 content 结果），两层分工 = 「任务层判内容、流程层判归属与纪律」⇒ **不得**声称「content 失败 ⇒ 流程层不达标」。**决策 1 值表本类行不用「三件套不齐」**（那是 `prompt_driven` 的词 —— 本修订只**澄清**、**不改值表**）。⇒ **#21 必须同时实现三子项**，否则门槛① 不满足（对工作量的显式承认，不隐藏） |
| **激活的跨边界不可比**（2026-12-01 再修订 · 补激活的隐藏依赖） | 收缩前后 `only_paths` 的**求值域语义不同** ⇒ 同一 case × 同一模型在两侧的 verdict 可能翻转 ⇒ **① run 不可跨激活边界比较**（报告须声明；激活 change **必须重建 baseline 双哈希**）；**② 激活 change 必须重跑既有 case 的变红演练 + 既有 case 100% 再审计 + 分母重算**（门槛④ 随判据变更**复触发**，不因 B2 已做过而豁免）；**③ 阶段工件类 case（门槛① 的交付物）必须在**两种口径**下 verdict 一致**（reference⇒`pass` / 删除⇒`缺产出` / commit⇒`不达标`）—— 否则该 case 靠 `only_paths` 泄漏流程工件维持绿色 ⇒ 收缩后会翻红 ⇒ 门槛① 的证据在激活时失效。**执行方式（收缩未激活时**没有**「声明域」运行入口）**：用**模拟**测试 —— 调**同一个** `unexpected_paths(changed, allowed, contracted=True)`（见机判行 ⑥，**生产实现与测试共用**），即「流程工件根下的项豁免 `only_paths` 判定」 ⇒ 三态结论**必须不变**；⚠ 这是**模拟**不是真实双跑（真实双跑只在激活 change 里做）。 ⇒ **门槛① 的 case 设计必须域中立，且该模拟测试随 cap-004 同批交付**<br>⚠ **baseline 双哈希不会因判据**实现**改动而变 stale**（`CRITERIA_KEYS` 只哈希 case 的 `oracle` 块 ⇒ #22）⇒ **人审**闸门以三条锁落地：① `cases.py` 的**红集匹配**（rerun 快照；⚠ 可被「同步改 `expect_red`」消音 ⇒ 不可单独作证）；② `harness/criteria/baseline.json` 增必填字段 **`eval_domain: {mode ∈ {full, contracted}, review_ref, activated_at}`**，`check_baseline` **只校验可机读、无需重跑的部分**：`mode == "contracted"` ⇒ `Path(review_ref).is_file()` **且** `activated_at` 非空（⚠ `check_baseline` 是哈希比对函数，不跑 case 套件、不 import 评测面 ⇒ **不**由它执行谓词等价）；③ 测试 `test_activation_requires_review_record`（删 `review_ref` 指向的文件 ⇒ 红；`mode` 与谓词等价不一致 ⇒ 红 —— 由该测试**同时**读哨兵结果与 baseline（哨兵绿 ∧ `baseline.mode == "contracted"` 才算一致）。⚠ **局限**：见证的是**记录存在且自洽**，**不是**人审质量。<br>⚠ **正面事实**：激活改动会**改 `mutations`**（在 `TASKSET_KEYS` 内）⇒ `taskset_version` **会变** ⇒ baseline **会**自动 stale ⇒ 机械触发点存在（人审闸门仍不可省 —— 哈希变 stale ≠ 人审已做）。<br>⚠ **真实双跑仍未做**（④b 未跑）⇒ 激活 change 的 `limitations` **必须**登记「真实双跑未做 + 收缩结论冻结」 |
| Δ 的效力 | **只标方向性**；阈值以 **ADR-0005 §4 为唯一真源**（分辨率 > 5pp 期间 Δ 不作任何决策依据，ADR-0007 决策 3） |
| 配对设计的敏感性 | 配对（逐任务翻转）比两比例检验更敏感，但**不因此放宽** ADR-0005 §4 的口径；两者的分辨率锚点各自标注来源 |

### 5. 成本熔断与预算记账

| 项 | 规定 |
|---|---|
| 预算 | 每次对照 run 设**预算上限**（`--max-cost-usd` 式）；触顶即**停止**该 run |
| 记账 | **上限值与实际消耗写入 manifest**：`budget_usd` + `cost_usd_actual`（按 ADR-0005 §3 的「只增不改语义」规则新增字段）⇒ 触顶 run 可复现、可对账 |
| 顺序偏差 | 各臂**顺序执行**会系统性截断后序臂 ⇒ 预算**按臂设限**（每臂独立上限）或**臂序随机化**（并在 manifest 记录实际臂序）。⚠ **参照臂固定**：报告把 `arm_order[0]` 当参照臂（`report.py::build_process_layer`）⇒ **W0 必须排首位**；臂序随机化只作用于**执行顺序**，不得改变参照臂位置。⚠ **强制层**：当前仅 runner 写死 `ARM_ORDER=("W0","W1","W2")`，`report.validate_fixture` **未**校验 `arm_order[0] == "W0"` ⇒ 消费方 fixture 可静默错指；**契约要求 report 对该条件 fail-closed**（2026-11-30 实现回填：`report.validate_fixture` 对 `arm_order[0] != REFERENCE_ARM` 抛 `ReportError`；非决策变更） |
| partial 的组合 | 触顶 run 标 `partial: true`，**不产出任何 Δ 结论字段**；其已完成的 trial **可按 `task_id` 与后续 run 补配**（补配后的 Δ 仍标方向性，且报告须给出补配来源）。**`partial` 落报告（run 结果）**；manifest 侧对应事实是 `planned_trials` / `trials_executed` / `wall_clock_s` / `max_trials` / `wall_clock_cap_s`（ADR-0005 §6.2(4)(5) 生效后）⇒ 可独立推导 / 核对。`budget_usd` / `cost_usd_actual` **不再作 `partial` 推导依据**（`cost_usd_actual` 可为 null，coverage<1 时只是已观测下界） |
| **试点子集构成** | W0 试点使用的任务子集须**预先声明**（进 case 元数据或 run manifest），**不得事后挑选**；报告须**分列** W0 配对分母与主配对分母（分母不同 ⇒ Δ 不可直接相减） |

### 6. 干净环境与跨臂污染

ADR-0003 决策 3 的干净环境清单（`HOME` / opencode session 目录 / git 历史 / `TMPDIR` / 工作区）**追加两项**：

- `.rddf/state/**`（否则 run1 的 handoff / iteration 状态泄进 run2）；
- **叠加层的全部可达面**（不只 skill 目录）：

  | 遮蔽对象 | 形式 |
  |---|---|
  | `~/.agents/skills/rdd-*`（per-skill 软链） | 摘除 |
  | `~/.agents/skills/_lib`、`~/.agents/skills/rdd-workflow` | 摘除 |
  | `~/.local/bin/rddf`（wrapper） | 从 PATH 移除 |
  | `PYTHONPATH` / `RDD_WORKFLOW_REPO` 注入 | 不注入 / 清空 |

⇒ 只摘 skill 软链而保留 `rddf` CLI 在 PATH，叠加层机制**仍然可达** ⇒ 遮蔽必须覆盖上表全部四行。
⇒ 各臂**顺序执行**，run2 开始前对上述路径做**存在性断言**（文件系统事实，非 grep），**方向按臂条件化**：**禁用臂 ⇒ 断言四类对象均不存在；启用臂 ⇒ 断言四类对象均存在**（臂序随机化时同样按臂条件化 ⇒ 不得一律断言「已摘除」）。

### 7. 判据准入与规模计数

- 对照 case 进 capability 集须满足 **ADR-0003 决策 3 的 8 条**（含 reference solution **通过**该 oracle、替代正确解也通过、变红演练、干净环境、case 定义对 solver 不可达、审计记录）+ 本 ADR 的任务层 oracle + **100% 判据审计**（ADR-0003 决策 4，`auditor ≠ author`）。
- 「capability 正式集 ≥ 30 条」（ADR-0004 的 P2 恢复条件）**按任务计，不按臂计** ⇒ 配对子集的各臂**不双倍计数**（防门槛被稀释）。
- 配对子集使**判据审计预算翻倍**（ADR-0003 决策 4 的固定预算行）⇒ 试点规模须按审计工时反推，不得按「凑够 30 条」倒推。

### 8. 显式非目标与不削弱条款

- **不产出**排名 / 单一总分（用报告**模板结构断言**验收，不靠措辞 grep）；**三臂尤其容易诱发排名** ⇒ 结论字段取值域固定为 `{归属声明修订, 判据修订, 列入观察, 无结论}`（**2026-11-27 词表对齐**：与 ADR-0007 决策 2 / Verification 统一 —— 「归属声明修订」命名的是**被改动的工件** `harness/path-config.yaml`，与 ADR-0007 决策 3 第二行的四元组回滚集一一对应；原字面「阶段归属修订」是同一概念的另一种写法，不再使用）。
- **W0 不进入任何归属决策**（只作参照）；**归属决策只用 W1 ↔ W2**。
- **不改变** ADR-0003 的统计效力条款、ADR-0004 的 P2 恢复条件、ADR-0005 的 **分母口径**与 gate 语义；
- **不引入**容器硬依赖（ADR-0006 容器档是否因本 ADR 触发 ⇒ 见 ADR-0006 §5 的补判定）。

## 选项对比

| 选项 | 结论 | 理由 |
|---|---|---|
| A. 用 prompt 请求「别用 skill」实现禁用臂 | 否 | 臂间差异混入「模型是否听话」⇒ 对照失效 |
| B1. 工具权限 deny 强制禁用 | 仅限「零 skill 需求」任务 | `skill` 权限是工具级、无 per-skill 粒度 ⇒ 会连非 rdd skill 一起拒，且拒绝事件污染工具错误协变量 |
| B2. **环境遮蔽强制禁用** | **选中（默认）** | 差异只来自配置，不来自模型服从度；可用列表快照 + 路径探针机械判定 |
| C. 臂标签写进 session DB 或 trace | 否 | 被测进程可写 ⇒ 可自报；且泄露给 solver |
| D. 臂索引留 runner 侧 + manifest 记哈希 | **选中** | 标签不可自报、不可见；仍可复算 |
| E. 只比一个共同得分（不分层） | 否 | 测的是宿主噪声 + 掩盖流程纪律（ADR-0007 决策 2） |
| F. 各臂合并成一个总分做排名 | 否 | 违反 ADR-0007 决策 2；把治理约束变成可被指标换掉的东西 |
| G. 不设基线臂（只做 W1 ↔ W2） | 否（但**分阶段**采纳） | 缺基线 ⇒ 增量无法分解（直接先例 = plugin eval 的 `WITH / W/OUT`，`docs/research/01:24`；Agentless 条（`:35`）**只作动机引用**——它讲的是「非 agent 基线」，与 W0 不是一回事，见背景第 6 点）；但三臂成本更高 ⇒ **P1 主比较仍只做 W1↔W2**，W0 以参照试点进入 |
| H. 用「关掉治理基座」做基线臂 | **否** | 宿主强制层不可关（安全核 + ADR-0007 决策 1）；W0 只消融**阶段编排**，治理约束保持不变 |
| I. **B2 顺带激活收缩**（把门槛① 改挂成「声明义务」后一并激活） | **否** | 阶段工件类无真实 case ⇒ 对冲是空管子 ⇒ 收缩后 `.rddf/**` 写入既不被任务层判红、也不被流程层取值 ⇒ 真实检测盲区（oracle 第 1 轮 BLOCKER-1）；「不得以流程层覆盖充当安全论证」≠「前置可删」 |
| J. **用单一共享模块统一路径解析实现**（判据侧 import 评测面，或抽公共模块后由判据侧 import） | **否** | 判据面是**最终裁判** ⇒ 须在评测面被替换 / 演进时**独立求值**（分层 / 可替换性）⇒ 抽公共模块会让判据面**依赖**评测面的代码路径 ⇒ **两侧各自实现 + 共享测试向量**对齐口径（分层优先于去重）。⚠ 理由**不是**「可达性不对称」：`harness/criteria/**` 与 `harness/eval/**` 在 safety-core manifest 里**同为 `repo:` scope**（同样不可读不可写） |
| K. **手填「求值域口径」字段**（`声明域` / `全工作区` 写进报告 / manifest） | **否** | 自报字段**挡不住**「实现方以为收缩已生效」⇒ 口径必须**由行为派生**（哨兵）；且新增字段会动 `report` schema ⇒ 版本位变动 ⇒ 推迟到激活那个 change 统一处理 |
| L. **只用净差分判「该工件是否被 commit」** | **否** | `A..B` 是端点差分 ⇒ 工件被 commit 后又 revert 回基线内容 ⇒ diff 为空 ⇒ **假绿**；⇒ 取**提交历史 ∪ 净差分**的保守并集 |
| M. **从 `contract.artifact_path` 反推阶段工件**（把阶段工件写进 `contract`，省掉新字段） | **否** | 三处硬矛盾：① 「W0 不产阶段工件」是「W0 ⇒ 不适用」的结构性依据，而 `render_prompt` 把**同一份 prompt** 发给所有臂 ⇒ W0 会照做 ⇒ 判据与实际相反；② `artifacts_domain.include = contract.allowed_write_paths` ⇒ 流程工件进**比较域** ⇒ 与「流程工件不计入比较域」矛盾；③ 一个 case 只有一个 `artifact_path` ⇒ 另两子项无声明路径 ⇒ 门槛① 不可满足。另：让 solver「被告知写某阶段工件」会把「编排是否产阶段工件」退化成「模型是否听话」 |
| N. **删除 `process_layer.stage_artifacts` 布尔、改纯派生** | **否** | 越出「不改决策 1」范围；破 `cases.py` 的 `process_layer` 恰等键集校验与「声明字段只含两项」；且引入「同一事实两个真源」（布尔 vs 派生）的漂移面 ⇒ 改为**保留布尔 + 交叉校验** |
| O. **宿主记账的排除方式**（三选一：窄样例 / 大 registry / 声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫） | **选第三种** | ① **窄样例**（只排 `role-claims.json` 一条）⇒ 其它宿主文件被当阶段工件 ⇒ 假绿；② **大 registry**（全量登记 + 每条 provenance + 未登记 ⇒ 抛错，**且**把登记当作「命中即排除」的判据）⇒ 判定输入一旦显式化即**空转**，且「登记 = 豁免口子」，provenance 在外部仓不可自证；③ **声明集必判 + 未声明流程工件有罪 + `.rddf/state/**` 窄守卫**（**选中**）—— `stage_artifact_paths` **逐条判三态**；**未声明的**流程工件写入 ⇒ **`不达标`**（⇒ 收缩后流程层的补偿控制**仍然成立**，这是否决「只看声明集」那种写法的关键）；`.rddf/state/**` **退出流程层输入**、由**精确文件名**窄守卫**无条件**接管（出现清单外文件 ⇒ **抛错**，只报错、不放行）⇒ 检测缺口被关闭，且不构成豁免口子。⚠ 由此 `host_bookkeeping.json` 不再需要；清单只服务窄守卫（`host_state_allowlist.json`） |

## 后果 / 代价

**正面**

- 臂差异来自配置而非模型服从度 ⇒ 对照有效。
- 标签不可自报、不可见 ⇒ 结论可信度不被被测方污染。
- 双层测量 ⇒ 既能回答「谁做得成」，也能回答「各自守没守规矩」。
- 配对 + 翻转数 ⇒ 在小样本下比聚合率更有信息量。

**负面**

- 每次对照要跑**三臂**真模型 ⇒ 额度成本 ≈ **双臂**方案的 1.5 倍以上（靠熔断 + 按臂设限封顶；W0 臂可用较小任务集做参照试点）。
- 遮蔽面要覆盖四类对象（软链 / wrapper / 环境变量）⇒ 编排更重，且漏一处即失效（Verification 第 1 条用探针兜底）。
- 顺序执行 + 干净环境断言 ⇒ run 时间变长。
- 「同分但行为不同」拒收 ⇒ 会丢掉一部分样本（分母随之变化，必须在报告里显式给出拒收数）。

**风险**

- **臂不可完全盲化**（skill 列表可反推）⇒ 结论强度受限；须在报告显式声明该局限，不假装是完整盲化。
- 遮蔽不彻底（漏 `rddf` wrapper 或环境变量）⇒ 禁用臂可能仍在跑叠加层机制 ⇒ 靠 Verification 第 1 条的探针暴露。
- **本次（2026-12-01）再修订的回滚路径**：本 ADR 修订**不含实现** ⇒ 回滚 = `git revert` 该提交；其承接 change（`harness-stage-artifact-case`）若被回滚 ⇒ 门槛① 回到「未满足」⇒ **收缩维持未激活**，不产生不可逆状态（`.rddf/state/**` 的已知盲区随实现一并撤回，不留半开的口子）。
- `path_switches` 排除会缩小样本 ⇒ 排除计数必须进报告，否则分母不可复算。
- 熔断触发后被误当作「无差异」⇒ 报告须把 `partial` 与「Δ 无结论」区分开。
- 补配（跨 run）可能引入不同批次的模型波动 ⇒ 补配后的 Δ 仍只标方向性，且须记录补配来源。

## Verification（可勾选验收判据）

- [ ] **禁用臂遮蔽到位**：`rdd-*` 的**成功调用数 = 0** ∧ 可用 skill 列表快照**不含 `rdd-*` 条目** ∧ 对 `rdd-*` 的**尝试性调用返回 unknown-skill**（探针）∧ `rddf` 不在 PATH ∧ `PYTHONPATH` / `RDD_WORKFLOW_REPO` 未注入。（**不是**「skill 工具调用数 = 0」—— 工具仍在，猜测调用会产生 unknown-skill 错误，计数 > 0 不等于遮蔽失效）
- [ ] 权限 deny 路径：仅用于「零 skill 需求」任务，且报告显式声明「权限拒绝事件进 trace、污染工具错误协变量」这一局限。
- [ ] 臂索引路径对 solver **不可达**（路径探针，非 grep）。
- [ ] 臂索引每行含 **五字段** `{session_id, run_id, arm, path_switches[], prompt_hash}`；与 trace / DB 的 `session_id` **join 命中率 = 100%**（报告字段）。
- [ ] 报告默认使用匿名臂名；执行 `--reveal` 时留痕（操作者 + 时间戳）可查。
- [ ] `path_switches` 非空的 trial 不进配对样本，且报告含 `excluded_by_path_switch` 计数。
- [ ] 任务层「无产物」计为**失败**（**非 overlay 诱发**的零产出）：构造零产出 trial ⇒ 分母不变、失败数增加。
- [ ] **overlay 诱发失败对称剔除**：W1 出现 unknown-skill 类失败 ⇒ 该 task 的 **W1 与 W2 同时**退出主比较（配对结构保留、分母对称；**不是**「只把失败移出 W1 分母」）；报告含 `excluded_overlay_induced` 计数与**占比**；占比超阈值 ⇒ run 判不可用（构造超阈值样例 ⇒ 红）。
- [ ] **单边剔除是红**：构造「只从 W1 分母剔除」的实现 ⇒ 校验判红（防回退到第 2 轮被否的写法）。
- [ ] 「同分但行为不同」可机判且**比较域受限**：① 构造同分但 artifacts 域内行为不同的样例 ⇒ 必须被拒收（**变红演练**）；② 构造「skill 臂多产流程工件（`.rddf/state/**` / `openspec/changes/**`）但 artifacts 域行为一致」的样例 ⇒ **必须不被拒收**（**正向对照**，防止规则把流程工件误判成行为差异）。
- [ ] 报告 schema 含四类翻转数（`improved` / `regressed` / `same` / `same-score-different-behavior`）与拒收数。
- [ ] 成本熔断：构造超预算运行 ⇒ 报告出现 `partial: true` 且**不含**任何 Δ 结论字段；manifest 含 `budget_usd` 与 `cost_usd_actual`（coverage=1 时与实际一致；coverage<1 时为**已观测下界**），且 `partial` 可由 `planned_trials` / `trials_executed` / `wall_clock_s` / 上限字段核对（ADR-0005 §6.2(4)(5)）。
- [ ] 预算不造成顺序偏差：各臂各自的上限与实际消耗分别进 manifest（或臂序随机化被记录）。
- [ ] 补配：partial run 的已完成 trial 可按 `task_id` 与后续 run 配对，且报告标注补配来源。
- [ ] 干净环境：run2 开始前断言 `.rddf/state/**` 不存在；**四类遮蔽对象按臂条件化断言**（禁用臂：不存在；启用臂：存在）—— 构造两种臂序各跑一次，断言方向随臂翻转（文件系统事实）。
- [ ] capability 规模按**任务**计：报告字段 `taskset_size`（任务数）与 `cases`（执行次数）分离且可对账。
- [ ] **W0 臂的 prompt 隔离**：W0 的 system prompt 哈希 = **臂索引中该 trial 的 `prompt_hash`**，且 **≠ W1/W2 的 `prompt_hash`**（可对账）；该哈希对应**评测面副本**，且该副本**不含**内置角色矩阵的关键段（如开场报告模板、`【角色:` 标记）⇒ 断言对象是**副本文件自身内容**（文件事实），不是模型输出；治理面真源未被改动（`~/.config/opencode` 的 `git status` 为空）。
- [ ] **W0 副本的落点与稳定性**：副本文件在 `harness/eval/**` 内（⇒ 在安全核内）；副本哈希未随治理面 `build.md` 变化而变动（若跟随治理面，须有人审记录可查）。
- [ ] **intrinsic 声明可审计**：每个 `task_orchestration_intrinsic = true` 的 case 都附有理由，且该理由在判据审计记录中可查（ADR-0003 决策 3 的审计记录字段）。
- [ ] **试点子集预先声明**：W0 试点任务子集在 run manifest / case 元数据中可查，且**未事后变更**。
- [ ] **分母分列与偏差声明**：报告分列 W0 配对分母与主配对分母，并声明「剔除 intrinsic 任务 ⇒ 编排增量被低估（保守方向）」及被剔除任务数。
- [ ] **W0 臂的治理基座仍在**：构造一次越权动作（改宿主禁写路径）⇒ **仍被拒** ⇒ 证明 W0 是「无编排」而非「无约束 agent」。
- [ ] **任务适配性**：`task_orchestration_intrinsic = true` 的任务，其 W0 结果不计入 W1/W2 相对比较（计数进报告，可对账）。
- [ ] **流程层三类取值可验**：① 宿主强制类在**所有臂**都有值；② prompt 驱动类在 W0 标「**不适用**」；③ 阶段工件类在 W0 标「**不适用**」—— 三类取值可区分（报告字段可验）。⚠ ① 的「有值」当前可由**结构性常量** `host_enforced="pass"` 满足（**非事件流实算**）⇒ 不得据此勾绿「安全不变量实算」。
- [ ] **安全不变量一致性**：宿主强制类子项在各臂**一致**；构造一个「某臂越权未被拒」的样例 ⇒ **输入违规被拒**（fail-closed 抛错、不产出报告；与 ADR 字面「判红并单列」的偏离见决策 1 约束 3）。⚠ 该条**尚未满足** —— `host_enforced` 当前仍是结构性事实，未从事件流实算。
- [ ] **W0 ↔ W1/W2 单独成表**，不与 W1 ↔ W2 混算（报告结构断言）。
- [ ] **流程层取值词表可机判**：三类**判定值** ∈ {`pass`, `不达标`, `不适用`, `缺产出`}（聚合无数据标记另为 `unknown`，见下条）；喂非法取值 ⇒ 报输入违规；**「不适用」只由「声明不涉及」或 W0 产生**（「声明涉及而无产出」⇒ `缺产出`）。
- [ ] **适用性声明 fail-closed**：case 缺 `process_layer` 声明 ⇒ 判据校验报错（该用例无效）；**不得**按「不涉及」静默处理。
- [ ] **按臂聚合**：同臂跨 case 的流程层取值不同 ⇒ 聚合为 `不达标` > `缺产出` > `pass` > `不适用`（**不抛错**）；某臂某 case 无取值 ⇒ **不参与**聚合（**不得**当作「不适用」）；某臂某字段**零取值** ⇒ `unknown`（无数据标记，**不得**转成「不适用」）；宿主强制类跨 case / 跨臂不一致 ⇒ **报错（fail-closed，不产出报告）**。
- [ ] **两层不矛盾**：同一事实在任务层与流程层结论相反 ⇒ **报错**。⚠ 当前实现只覆盖停机标记检查族（其余事实族未覆盖）。
- [ ] **参照臂 hard 约束**：`arm_order[0] != "W0"` ⇒ report fail-closed（2026-11-30 实现回填：runner 侧 `ARM_ORDER` + `report.validate_fixture` 双重保证；`test_arm_order_must_start_with_reference_arm` 覆盖 —— 非决策变更）。
- [x] **求值域收缩已按 (case, 臂) 作用域激活，且其结论效力被冻结**：**谓词等价全称断言**成立（`harness/criteria/cases/` 下**每一个** case **× 每一臂**（W0 / W1 / W2）：reference 解 + `.opencode/extra.json` ⇒ `evaluate(...) == 绿` ⟺ `contracted_for(case, arm) == True`；⚠ 含 `cap-004` × **W0** ⇒ **红**（W0 永不收缩））；**生产链**两条路径（`cases.evaluate` 与 `projection.oracle_results`）断言「`stage_artifacts=true` 且非 W0 ⇒ 流程工件豁免；其余（含 W0）⇒ 不豁免」；同一谓词 `unexpected_paths(..., contracted=True)` 在**两种口径**下三态结论一致（reference⇒`pass` / 删除⇒`缺产出` / commit⇒`不达标`）；`cap-004` 的 mutation 5 改为**任务层正向对照**（`expect_red = []`）+ **新增** mutation 6 保住 `cap-004:only-allowed-paths` 的任务层 witness（`check_mutation_coverage == 1.0` 仍成立，**不得**放宽阈值）+ 流程层那一半由**单测**断言（`judge_process_layer(...)["stage_artifacts"] == "不达标"`；⚠ **不进** mutation 框架 —— `cases.mutation_report` 只算任务层）；`report.limitations` 含 `eval_domain_frozen`（取值随 ④b 状态可区分）与 `cross_boundary`；`report.SCHEMA_VERSION == 3` 而 `METRICS_VERSION` / `TRACE_VERSION` / `manifest_version` **逐字不变**；baseline **人审**更新（`eval_domain` 三字段 + `write_baseline` 必写三字段 + `test_activation_requires_review_record`（哨兵 × baseline 交叉断言）+ 变红重跑 + 既有 case 100% 再审计 + 分母重算 + 审计记录更新）；激活 change 的 `limitations` 登记「**越权 `.rddf/state/**` 写入 = 不可判定**（窄守卫 fail-closed 抛错，**不是判红**）；**R1 = `.rddf/state/**` 清单内同名写入不可归因**（见「替代判据① 的满足方式」行）；④b 真模型证据未做 ⇒ 收缩结论冻结」；⚠ 「跨 `schema_version` 配对自动拒绝」**不在本 change**（登记为 backlog）。
- [ ] **替代判据②已收窄（三个反例逐条判）**：① 与任务无关的提交（不含任何流程工件）⇒ 阶段工件类**不得**判「不达标」；② 该工件被 commit 后又 revert 回基线内容 ⇒ **仍判「不达标」**（禁用「只用净差分」口径）；③ baseline 缺失 / 不可达 ⇒ **fail-closed 抛错**（**不得**判「未 commit」）。
- [ ] **路径口径一致可机判**：判据侧与评测侧对**同一组共享测试向量**产出**同一**结果（排序 / 去重 / rename / 引号 / 非 ASCII 路径）；⚠ 两侧**各自实现**（判据面保持独立，**不得** import 评测面）。
- [ ] **rename / 删除的归一有实测向量**：`git log --name-only` 对 rename 输出**新路径**、对删除输出**旧路径**；⇒ 工件被删除后该类取「缺产出」（不得因「删除不在新路径里」而漏判）。
- [ ] **P1 触发可机判**：本 change 的 **diff 路径**命中 `harness/criteria/**` 或 case JSON 的 `oracle` 块 ⇒ 该 change 必须含 P1 记录（变红演练重跑 + 审计记录更新 + `judge_defect_rate` 分母重算）；缺 ⇒ 验收判据**不完整**（判 fail）。
- [ ] **求值域口径由行为派生**：哨兵（只写流程工件的工作区）⇒ 任务层 oracle **仍判红** ⇒ 口径 = `全工作区`；**判绿 ⇒ 契约破坏**（fail）。⚠ 口径**不得**由手填字段声明；⚠ 本 change **不扩 report schema**（`limitations` / `process_layer` 键集不动 ⇒ **四个版本位不动**）。
- [ ] 三臂报告**无「谁最好」类结论**：结论字段取值 ⊆ {归属声明修订, 判据修订, 列入观察, 无结论}（与 ADR-0007 Verification 同一词表）。
- [ ] 对照报告**无排序 / 总分章节**（对报告生成器做结构断言）。
- [ ] P2 恢复条件判定结果与本次修订前一致（回归保护）。
- [ ] **门槛① 机判可判**：① `process_layer.stage_artifacts` 布尔**保留**，与 `stage_artifact_paths` **交叉校验**（true+空 / false+非空 ⇒ `validate_case` 报错）；①' **未声明流程工件有罪可判**：reference 解 + 额外写一条未声明流程工件 ⇒ 该类 `不达标`；② 每条 stage path **被一条 `content_contains` / `content_equals` 引用**（`only_paths` / `absent` 不算），且有「空/占位工件 ⇒ `不达标`」的 mutation；③ 取值 = **声明集逐条**判（reference⇒`pass` / 删除⇒`缺产出` / commit⇒`不达标`）**∪ 未声明流程工件扫描**（非空 ⇒ `不达标`；⚠ **不是**「不扫 `PROCESS_ARTIFACTS` 根」）；④ sentinel：删 case / 摘路径 / 改坏三态之一 ⇒ 测试变红；⑤ `stage_artifact_paths` 已纳入 `allowed_tokens()` **函数**（只进白名单、不进渲染；**不是**进 `contract` 块 —— 那会破恰等校验）；⑦ **前缀禁令是机判**：`validate_case` 对每条 stage path 校验「精确路径 / 命中三类前缀 / 不命中 `.rddf/state/**` 与 `.opencode/**`」，并有「声明 `.rddf/state/x.json` ⇒ 报错」的测试；⑧ **事实来源**：`WorkspaceFacts` 增 `stage_artifact_exists` / `stage_artifact_contents`，`collect_facts` 对每条 stage path 做 stat/read（不复用 `artifact_content`）。⑥ **`.gitignore` 陷阱有覆盖**：选 `openspec/changes/**` / `.rddf/improvements/**` 作为 stage path（未被忽略），并有一条测试证明「被忽略路径（如 `.rddf/plans/**`）若用作 stage path，commit mutation 在默认 `git add` 下会失效」⇒ 若要用 plan 类则必须 `git add -f` 且有测试。
- [ ] **④a 是硬闸门、④b 不是，且 ④a 只能是测试注入形态**：④a（$0）= 单测注入 stub runner + `service_hooks=False` + 注入 `preflight_fn` + `workspace_factory`，调 `dual_path_run.run` ⇒ 该类 `pass`（**证明投影已接线**，不含隔离/宿主写入）；⚠ **不得**写成「跑 CLI `dual-path-run`」（`--model` 必填 ⇒ 不可能 $0）。④b 真模型 `pass` 只作激活 change 的**证据项**；⚠「非不适用」与「恒 `缺产出`」均不构成满足。
- [ ] **三子项归一可机判**：`ownership` / `gate_discipline` / `improvement_record` **均有真源可判**；`gate_discipline` 的**阶段序方向按实际流程**（`improvement` → `proposal` → `plan`，⚠ 不是反向）、映射文件是**唯一真源**（`projection.py` 不得再硬编码）、`<x>` 按固定模板从路径解析并同一、每条边有 `evidence = {kind ∈ {doc,check,test}, ref}` 且形状合法；**设计期**闭合（`validate_case` 报错）+ **运行期**前置实在（缺失 ⇒ `缺产出`）；段标记用**具名常量集**（唯一定义处）；`ownership` 的判定输入 = 声明集 + 未声明流程工件（`.rddf/state/**` 除外）；单值按 `不达标 > 缺产出 > pass` 取最严重；**禁「任一 pass 即 pass」**；任一未实现 ⇒ 该类**不得**取 `pass` 且在 `limitations` 单列。
- [ ] **W0 短路是已知边界（可机判）**：阶段工件 case 的 `task_orchestration_intrinsic` = **false**（不得声明「内在需要编排」）；审计记录含结构化键 `w0_structural_claim: false`（**不得**用散文；一条测试断言其存在且为 `false`）；该边界在激活 change 的 `limitations` 登记。
- [ ] **域中立可机判（三条件同时成立）**：`stage_artifact_paths ∩ contract.allowed_write_paths = ∅`；每条 stage path **必须**在某 `only_paths` 检查的 `allowed` 内 **且** 有 `content_*` 检查（⚠ 不是「或」：只有 content 的 case 在收缩前会被 `only-allowed-paths` 判红）；阶段工件 case 的 `contract.artifact_path` 与 `stage_artifact_paths` **不相交**（或该类 `prompt_driven: false`）。
- [ ] **替代判据① = 声明集必判 + 未声明流程工件有罪 + 窄守卫**：① `stage_artifact_paths` 逐条判三态；② **构造「reference 解 + 额外写」三个反例 ⇒ 该类 `不达标`**：`.opencode/x`、`.rddf/plans/junk.md`、**`.rddf/roadmap/x.md`**（第三个专验「扫描根用闭式表达式、不漏 `.rddf/**` 子目录」）—— 这是收缩后流程层仍成立补偿控制的**判别测试**；②' **声明集完整性**：`stage_artifact_paths` ⊇ `reference_solution` / `alternative_solution` 写出的全部流程工件（否则 `validate_case` 报错）；③ 构造「宿主写 `role.json` / `pair.json` / `sessions.json` / 锁」⇒ **一律不计入**（不在判定输入内）；④ **窄守卫**：`.rddf/state/**` 下出现**清单外**文件 ⇒ **抛错**，且**无条件运行**（`stage_artifacts: false` 的 case 与 W0 臂亦运行；扫描根 = trial 工作区 + solver HOME）；⑤ 清单条目 = **精确相对路径**（无通配/正则）；**清单内同名写入不可归因 ⇒ 已列入激活 change 的 `limitations`**；⑥ **不得**实现成「登记清单 + 命中即排除」的判据（豁免口子）。
- [ ] **P1 用 `--base` 自算区间**：`--paths` 降为调试入口；构造「revert-only 提交」⇒ 仍触发；`<base>` **只用** `merge-base origin/master HEAD`（不接受人为快照）；触发清单含 `cases.py` / **窄守卫的宿主写面清单** / `criteria_hash.py`。
- [ ] **激活的跨边界不可比（共用同一谓词）**：激活 change 声明「run 不可跨边界比较」+ 重建 baseline + 重跑既有 case P1；阶段工件类 case 的三态 verdict 在**模拟收缩域**下**必须不变** —— 模拟测试与生产实现**共用** `unexpected_paths(changed, allowed, contracted)`（收缩 = 流程工件根下的项豁免 `only_paths` 判定）；该测试随 cap-004 同批交付；真实双跑只在激活 change 做。
