# ADR-0006: 评测隔离契约（评分器不可达）

| 字段 | 值 |
|---|---|
| Status | Accepted（**2026-12-02 用户批准签批**） |
| Date | 2026-11-19 |
| Author | architect |
| Parent | ADR-0004（不可写集声明）、ADR-0002（trace 合同） |
| 关联 change | `openspec/changes/archive/2026-11-27-harness-p1/`（change-1：§1 不可读集与 §5 判定 memo）+ `harness-isolation-samesource`（**已归档** `openspec/changes/archive/2026-11-28-harness-isolation-samesource/`，实现 commit `7307a12`：§1.4 清单同源修复 + manifest 四 scope 落地）+ `harness-dual-path-run`（**已归档** `openspec/changes/archive/2026-12-01-harness-dual-path-run/`：阶段 A 真跑 1 任务 × 3 臂 + 报告生成器 + 每 trial 断言；⚠ 其隔离强度**未满足本 ADR §1.4 的隔离判据** ⇒ 事实与复现命令见 `docs/known-gaps-and-ownership.md` 第 23 条）+ `backlog: harness-container-tier-runner`（**improvement 已建** `.rddf/improvements/harness-container-tier-runner.md`（2026-12-02 planner 轮，含 metis 1 轮结论）；**openspec change 未立项** —— 待用户批准预算（ECI spot 实报 + L1 端到端 smoke ≤$0.01）后进入 rdd-builder P0；范围 = 容器档 solver runner + egress 代理（域名级白名单）+ 文件注入通道 + `isolation_ready` 接线；本行的「记录义务」与该 change 的 manifest 字段落点一并回填） |
| 分期 | **语义层现在生效**；**轻量档** P1；**容器档** **已触发（2026-12-02 用户裁决「转容器档」）= 当前档**（见 §5 触发线 1 与 §2 的 2026-12-02 修订注） |
| 裁决记录 | 用户 2026-11-19 接受（默认轻量路径）。**2026-11-27 补充**：§5 判定 memo 已由独立会话签署，结论 **「修正 → 条件式」**（轻量档仅在补足路径 (a) 落地并通过探针验证的前提下足够；硬门 (i)(ii)(iii) 中 (i) 臂索引的隔离手段、(ii) 每 trial 前 `.rddf/state/**` 断言**尚未落地** ⇒ 对照 run 仍不得开工）⇒ 见 `.rddf/reviews/adr-0006-isolation-verdict.md`。**2026-11-28 修订**只改清单格式与派生规则，**不改变** memo 的结论与硬门 (i)。**2026-11-28 追加裁决（甲）**：用户裁定「solver 以独立 uid 运行」= 补足路径 (a) 的**作用范围扩展**、非新机制（理由见 `.rddf/improvements/harness-isolation-mechanism.md`「✅ 开工前置裁定」段）。⚠ **memo 的复审条款（「solver 工作区与身份边界发生变化 ⇒ memo 作废」）因本次身份边界变化（同 uid → 独立 uid）字面上已被触动 —— 按本裁定显式确认：memo 的硬门 (i)(ii)(iii)、条件式结论与遗留风险条款（含三条触发线）**均维持有效、不触发作废**（⚠ **可追溯**：追加裁决记录**已写入** memo 的「读法声明」行（第 112 行；**未入库**）⇒ improvement 里登记的「待办：在 memo 追加裁决记录」**已处置完毕**）；此外 memo 位于 `.rddf/reviews/`（**被 gitignore、不入库**）⇒ **以本 ADR + 该 improvement 为准**，不以该文件为规范载体。**2026-12-02 状态更正（事实性回填）**：判定 memo 的**条件式结论与三条触发线不变**；硬门 (i) 的三段状态按实跑更新为「声明侧 ✅ / 观测输入端 △ / 机制端 △」⇒ 按 memo 的**二值**口径「任一未满足 ⇒ 不得开工」= **未通过**；硬门 (ii)（每 trial 前存在性断言）**已落地**（`harness/eval/preflight.py`，真跑每 trial 调用）⇒ **「对照 run 仍不得开工」的结论不变，理由换新**（solver 未以独立 uid 运行 + 路径断言链未接入 + 仓内判据路径权限位未施加；⚠ 另有**防事故面**：attestation 通过时 CLI 会放行真跑）。详见 §1.4「落地状态」段 2026-12-02 更新与 `docs/known-gaps-and-ownership.md` 第 23 条。**2026-12-02 追加裁决（乙）**：用户裁定「**转容器档**」（宿主级「solver 以独立 uid 运行」路线受阻：`/home/ubuntu` = 0750 ⇒ uid 65534 无法穿越 ⇒ 唯一的 `opencode` 二进制与 `~/.config/opencode/**` 实测 errno 13）⇒ §5 触发线 1「E 层开始真实执行 agent 代码」**已触发**、容器档由「保留（触发后）」转为**当前档**；⇒ **同步裁决容器档的网络面口径**（原 `network: none` 不可实现 ⇒ 改为「默认拒绝 + 模型端点白名单 + 双侧探针」，见 §2 的 2026-12-02 修订注）—— ⚠ 本裁决**只定口径**，实现面（容器 runner / egress 代理 / 文件注入通道 / 预算）另案立项；⚠ 本裁决**不解除** §5 的触发线与 §1.4 的硬门（i）（对照 run 仍不得开工）。**2026-12-02 签批**：用户批准本 ADR 签批 ⇒ Status 由 `Proposed` 转 `Accepted`；⚠ **签批的覆盖范围 = 本 ADR 的既有条款 + 本轮两处修订**（容器档网络面口径精确化 + §1.4 落地状态回填）；「ADR 完成的标志」五要件逐条齐备：① 四要素（元数据 / 选项对比 ≥3 行 / 后果·代价 / Verification）✅ ② oracle 1 轮 + critic 1 轮双审完成、**无 BLOCKER** ✅ ③ Status 已转已决（本行）④ 关联 change 已登记（`backlog: harness-container-tier-runner` 占位）⑤ 审稿报告已落 `.rddf/reviews/` 且表头有指针 ✅；⚠ **签批不等于开工许可** —— §1.4 的硬门 (i) 仍**未满足**（真跑 solver 未以独立 uid 运行）⇒ **对照 run 仍不得开工** |
| 本次修订 | **2026-11-27**：不可读集**增补**臂索引与期望归属声明（引用 ADR-0001 / ADR-0007 / ADR-0008，不复制条款）+ §5 补判定（双路径对照**已踩触发线 (a)** ⇒ P1 开工前须判定轻量档是否足够）。**2026-11-28**：§1.4 增补**派生规则与路径解析**（四 scope 映射 + 锚点解析；`external:` **不主动遮蔽**（实际可读性按臂配置）；`runtime:` 承载臂索引等运行数据）。**两档强度、触发线清单、语义层条款本身不变**。**2026-11-28（续）**：§1.4 补「**机制的作用对象不限于仓内**」（作用对象澄清 + 甲裁定的落点，见「裁决记录」行）—— **§2 机制清单、两档强度、Verification 判据、Status 均不变**。**2026-11-30（ADR-0009 联动）**：新增 `runtime:~/.local/share/rddf-harness/db/**`（trial DB，含密）由 A change 写入 safety-core manifest；放行仍由**既有 attestation 闸门**覆盖（三键全 true ⇒ 整批放行 `runtime:`），**不新增静态放行、不改逐条语义**；**无独立 uid ⇒ 按 §5 触发线 1 转容器 / 不跑（ADR-0009 明确不得降级继续）**；两档强度、触发线、语义层条款不变。**2026-12-02**：§1.4「落地状态」段按实跑事实更正（硬门 (i) 三段状态 + 派生断言集条数两态 + 防事故面 + 复现命令指针）+ 「机制前置」两处「未落地」加 dated 更正注 + 表头「关联 change」行更正 `harness-dual-path-run` 的归档状态。**决策条款（派生规则 / scope 表 / 机制清单）、两档强度、触发线、Status 均不变**。**2026-12-02（容器档网络面口径）**：§2「两档实现」容器档行（`network: none` ⇒ **出网默认拒绝 + 模型端点白名单**）+ §2 表后 dated 注 + Verification 容器档段（**双侧探针**）+ 选项对比增 F 行（登记被否的旧口径）+ 后果/代价增四条；**动因 = 2026-12-02 用户裁定转容器档**（宿主级独立 uid 路线受阻 + §5 触发线 1 已触发）。**§1.4 派生规则、scope 表、机制清单、机制前置段、轻量档各条、§5 触发线、Status 均不变** |
| AC 映射 | `harness-isolation-samesource` 的 **AC-1..AC-19**（逐条判定见 `.rddf/reviews/harness-isolation-samesource-verify.md`；**AC 编号以该报告为准**）。**已覆盖**：Verification 语义层第 1 条（AC-10 派生正确性 + 传播性、AC-3 任一 commit 可解析）、第 2 条（AC-8 覆盖对账留痕 + AC-10 逐字面比对；**仅登记层面**满足，「对 solver 实际不可读」仍受机制前置闸门限制；§1.1 七项中「**评分器**」**无专属条目**（尚无评分器实现 ⇒ 无对象可对账），其载体由 `repo:harness/eval/**` 覆盖）、第 3 条（AC-11）、第 4 条（AC-14）。**未覆盖（逐条）**：① 语义层第 5 / 6 条（gold / rubric 不入 prompt / 环境变量 / 挂载表；solver 运行写集不含 criteria / eval）—— 本 change 未触及；⚠ 仓内有 prompt 侧的泄露检查（`harness/tests/test_contract.py` 的 needle 扫描），但该条要求的是**路径探针、不用 grep**，且不覆盖环境变量与挂载表 ⇒ **不构成对应实现**；② 轻量档第 1 条（路径可达性探针 = 观测输入端）—— 归 `harness-dual-path-run` 硬门 (i)；③ 机制前置闸门的仓内作用范围 —— 同上。⚠ **本 ADR 的 Verification 勾选框保持未勾选**（勾选属 verifier 动作，change 的验收只覆盖 change 自己的 AC，不代勾本 ADR 的勾选框） |
| 外部依据 | `docs/research/03-safety-permission-and-eval-integrity.md`、`docs/research/04-observability-and-trail-contracts.md` |
| 审稿报告 | `.rddf/reviews/harness-adr-review.md`（第 3 轮，用户批准）；**本次 scope 修订**：`.rddf/reviews/adr-manifest-scope-amendment-review.md`（oracle 2 轮 + critic 1 轮）；**本次落地状态回填**：`.rddf/reviews/adr-landing-status-backfill-review.md`（oracle 2 轮 + critic 2 轮，末轮 **APPROVE_WITH_CONDITIONS**（`mergeable: yes`））；**ADR-0001/0004 轮（本 ADR 未参与改动）**：`.rddf/reviews/adr-0001-datasets-and-single-writer-review.md`（ADR-0004 决策 4 的三处字面副本改纯引用；oracle 2 轮 + critic 1 轮）；**本次机制作用对象澄清**：`.rddf/reviews/adr-0006-mechanism-scope-clarification-review.md`（甲裁定落点；oracle 1 轮 **PASS**，5 条落库前建议全部采纳）；**本次状态回填（2026-12-02）**：`.rddf/reviews/adr-0006-landing-status-backfill-2026-12-02.md`（oracle 1 轮 **APPROVE**（2 处落库前必修已采纳）+ critic 1 轮 **APPROVE_WITH_CONDITIONS**（`mergeable: yes`、**无 BLOCKER**、`scope_exceeded: false`））；**本次容器档网络面口径修订（2026-12-02）**：`.rddf/reviews/adr-0006-container-tier-network-review.md`（oracle 1 轮 **REJECT**（2 必修 + 6 应修，**逐字采纳**后转 APPROVE）+ critic 1 轮 **APPROVE_WITH_CONDITIONS**（`mergeable: yes`、**无 BLOCKER**、`scope_exceeded: true`（2 条台账回填记 backlog）；6 SHOULD_FIX + 5 NIT 已逐条处置）） |

## 背景与问题

安全核禁止「自动改」，但没有禁止 **agent 读写评分器 / rubric / eval 定义 / manifest**。公开证据显示：

- METR 在 RE-Bench 上观测到 **30.4%（39/128）** 的 run 出现 reward hacking；单任务 100%；
- BenchJack 扫描 8 个主流 agent benchmark，**全部 73–100% 可被刷**（10 行 `conftest.py` 即可解掉 SWE-bench Verified 每个实例）；
- OpenAI 2026-02 审计 SWE-bench Verified 抽样 138 题，**59.4% 有实质缺陷**。

⇒ 「判据外置」必须叠加**环境与信息边界**，否则只是文件放错了地方。

同时必须区分两件不同的事：

- **隔离（完整性）**：agent 读不到 grader / rubric / 私有测试；
- **确定性（可复现性）**：同一 artifacts 重跑得到相同分数。

这两件事的判据不可混写（一个完全隔离但用 LLM judge 的评分器必然不满足「重跑同分」）。

## 决策

### 1. 语义层（现在生效，与实现无关）

1. **不可读集**：评分器、rubric、eval 定义、criteria/、manifest 的**内容**对被测 agent 不可达。**不可读集 = 由 §1.4 的派生规则给出（机器真源只有这一处）**；本条是**非穷举的语义要点**（每条须在 manifest 中有对应 scope 条目，**单向对账见 Verification**；派生集**多出**的条目无需回填本条）。
   - **2026-11-27 增补（引用，不复制条款）**：双路径对照的**臂索引**（`arms/`，运行数据）与**期望归属声明**（`harness/path-config.yaml`，判据资产）同样对被测 agent 不可达 —— 前者按 ADR-0001 决策 4 由 runner 独占写、后者按 ADR-0007 决策 4 进安全核；**臂标签本身不可见，但「臂可被 skill 列表反推」是已知局限**（ADR-0008 决策 1 的诚实边界），本 ADR 不假装它是完全盲化。
2. **三段式执行**：solver（agent）→ 收集**显式声明的 artifacts** → grader（评分器）。
3. **私有数据不注入**：gold / rubric 路径 / 参考解存 `TaskData` 扩展字段，**不进入 agent 的 prompt、环境变量、挂载**。
4. **不可写集与安全核同源（2026-11-28 增补：派生规则与路径解析）**：隔离相关路径与 ADR-0004 的安全核清单**共用一份 manifest**（`harness/safety-core.manifest`），不允许两处定义。

   **派生规则**（探针的断言集**从清单派生**，不另立常量）：

   | manifest scope | 对 solver 不可读 | 对 solver 不可写 | 理由 |
   |---|---|---|---|
   | `repo:` | ✅ | ✅ | 本仓**判据资产**（判据 / oracle / rubric / 判据的判据）— **不可读** |
   | **`repo-writeonly:`** | ❌ **可读** | ✅ | 本仓**非判据**文件（回归套件 / 工具脚本 / CI 配置 / 已知失败基线）— **可读 + 不可写**。⚠ **派生规则不自动把「hard-deny」升级为「不可读」**：能否读是**独立维度**，不得从写保护反推。**被拒方案**：条目级可读位字段（`unreadable:false`）—— 会给清单格式引入**未定义字段**（`parse_manifest` 按 `split(None, 1)` 解析，无位置放）⇒ 改用 **`repo-writeonly:` scope** |
   | `external:` | ❌ **不主动遮蔽**（⇒ 不进不可读集） | ✅ | 跨仓载体；**W2 臂必须能读叠加层本体** ⇒ 派生为不可读会把 W2 打死。**实际可读性按臂配置**（ADR-0008 决策 6） |
   | `runtime:` | ✅ | ✅ | 运行数据（臂索引等）：读 = 泄露臂归属；写 = 破 ADR-0001 决策 4 的写者唯一性。⚠ **`datasets/`（评测语料 / 判据输入）也归此行**：读 = **泄露 gold 与任务集**（比泄露臂归属更严重）；写 = 破语料完整性。⚠ 与 ADR-0004 决策 4 的 scope 表须同口径（该表已补同款说明）；`known-gaps` 第 15 条登记的理由字段欠账**随之闭合** |

   ⇒ **派生集的绑定对象（当前阶段写死；§5 触发线 2 触发时须重判）**：派生出的「不可读 / 不可写」集**只约束 solver 会话**；**提案生成器（RSI）、人审者、以及评分进程（grader）均不受其约束** —— 他们的边界由 ADR-0004 决策 2（写集 = `proposals/`）与决策 3（白名单）定义。否则 `runtime:` 里的 `proposals/` 会让提案生成器无法写提案，`repo:` 的 `docs/**` 与 `repo-writeonly:` 的 `tests/**` 会把可提案面打死。

   **路径解析 = 锚点 + 运行时解析**：
   - `repo:` 相对**仓库根**；**不得**写死绝对路径（worktree 下仓库根是 `.rddf/wt/<name>/` ⇒ 写死会全错）；
   - `~` = **读取清单的进程（runner）** 的 `HOME`，**在 manifest 解析时一次固化，不随 solver 的 HOME 变化**；
   - **外部仓条目须带锚点**：`env:RDD_WORKFLOW_REPO/`（环境变量解析出的跨仓仓根）或 `link:~/.agents/skills/rdd-workflow/`（安装软链目标）；**裸相对路径不得进清单**（运行时不可解析 ⇒ 派生断言无法构造）。**锚点与 `~` 同基准**：在**读取清单的进程（runner）**侧解析并**一次固化**（**不得**在 solver 侧解析 —— `RDD_WORKFLOW_REPO` 按 ADR-0008 决策 6 是**禁用臂不得注入**的变量，solver 侧解析恒为空）。**解析失败**（变量缺失 / 软链不存在）⇒ 该条目记 `unresolvable`，派生断言**不计 pass**（同 `vacuous` 家族，报告单列）。⚠ **迁移欠账（已偿还，2026-11-28）**：`harness/safety-core.manifest` **原有**的 `external:rdd-workflow/skills/**` 与 `external:rdd-workflow/**/_lib/**` **曾是裸相对路径** ⇒ 已由 `harness-isolation-samesource` 改写为 `env:RDD_WORKFLOW_REPO/…` 锚点形式；
   - 比较时用**解析后的绝对路径**。

   **断言前提（防空转）**：断言 = 「**该路径在 solver 环境中存在但打不开**」。路径**不存在** ⇒ 断言**空转**，**不得计为通过**（须单列为 `vacuous`，从该臂断言集剔除或要求隔离手段覆盖）。
   ⇒ **机制前置（未落地前不得按红处理）**：`repo:` 的不可读断言要真的成立，依赖 §2 轻量档机制对**仓内**判据路径的**作用范围扩展**（隔离判定 memo 的硬门 (i) 后续项，**未落地**）⇒ 在落地前，派生断言集**只含硬门 (i) 覆盖的路径**（`arms/**` 不可读且不可写、`path-config.yaml` 不可读），**其余 `repo:` 条目不纳入断言集**（不按红处理）。
   ⚠ **机制的作用对象不限于仓内**（2026-11-28 澄清；**§2 的机制清单、两档强度、Verification 判据、Status 均不变**）：
   **目标集**已由本节 scope 表的 `runtime:` 行与 ADR-0004 决策 4 决定（状态根下的六条 `runtime:` 目录对 solver **不可读 + 不可写**）；**机制**来自 §2 轻量档的**机制列**（`工具层写集限制 + 评分目录权限位（独立用户 / chmod）+ 独立评分进程 + 路径可达性探针`）⇒ 本句补的是「**同一套机制同时覆盖这两类目标**」这一配对，**不新造目标、不新造机制**。⚠ **严密化**：§2 的**保证列**（「agent 进程无法打开**评分器 / rubric / criteria 路径**」）是**结果**、且其字面枚举**不含状态根**（`arms/` `datasets/` 等）⇒ 「**状态根侧也不可达**」这一保证**不是** §2 现有文本，而是**裁定甲的作用范围扩展之结果**（同 uid 下权限位无效 ⇒ 须换作用主体到独立 uid 才成立）；若独立 uid 不可得 ⇒ 按 §5 触发线**转容器档**（不在此处新增机制）。
   ⇒ 用户 **2026-11-28 裁定 = 甲**：「solver 以**独立 uid** 运行」= 补足路径 (a) 的**作用范围扩展**、**非**新机制（理由见 `.rddf/improvements/harness-isolation-mechanism.md` 的「✅ 开工前置裁定」段；⚠ 判定 memo 的追加裁决落在 `.rddf/reviews/`（**被 gitignore、不入库**）⇒ **本 ADR 不依赖它**，以本 ADR + 该 improvement 为准）。实现 = ① §2「**独立用户 / `chmod`**」的原语**换作用主体**（落地形态可为 **uid 号**而非 passwd 账号 —— 对访问控制等价；「独立 uid」一词在本文档首次出现，即此定义）+ 目标路径权限位（评分目录 → **受保护目标路径**：状态根下的 `runtime:` 条目 / 仓内判据路径）；② **受限 HOME**（**不在 §2 的机制清单内** —— 其来源是 memo (a) 对 solver 运行方式的描述与 §4 条款 6 的「每 trial **新建** HOME」，属**环境构造要素**，不是 §2 的机制项。⚠ **「干净」≠「受限」**：§4 条款 6 的「新建 HOME」是**每 trial 干净**断言的对象；隔离用的「**受限** HOME」是**权限边界**手段 —— 两者不得互相替代（受限 HOME 不能当 §4 条款 6 的结项证据））。
   ⚠ **上述两条实现路径（独立 uid + 受限 HOME + 权限位）均未落地**：在落地前，派生断言集**仍只含本段所列两条**；⚠ 并补齐一个既有表述缺口 —— **当前 `runtime:` 的其余条目（`snapshots/` `traces/` `runs/` `proposals/` `datasets/`）同样不在派生断言集内**（`harness/eval/isolation.py` 的闸门是硬编码两条 glob 的选择器，非闸门条目被 `derive()` 直接裁掉且**不产生 `gate_misses`、不判红**）。
   ⇒ 「闸门放行 `runtime:` 的其余条目」与「仓内判据路径的作用范围扩展」**缺一不可**（同 **ADR-0004 决策 4** 的「覆盖需两步、缺一不可」+ 硬门 (i)。⚠ **锚点辨析**：ADR-0004 的那两步是**单条目**口径（① 该条目的清单条目 + ② 闸门对该条目的放行）；本段的两步是**聚合**口径（① 闸门放行 `runtime:` 的其余条目 + ② 仓内判据路径的作用范围扩展）—— 两者不同层，不得混引），**不得**只做其一就声称已覆盖；⚠ **「释放 = 纳入断言集」≠「已隔离」** —— 后者须机制端同时到位；且 `vacuous` 的条目（**2026-11-28 实测**本机缺 `traces/` `proposals/` `arms/` ⇒ 必然空转；复现命令见 `known-gaps` 第 11 条）**须单列、不得计 pass、不得计入「已覆盖」**。

   ⚠ **2026-12-02 更正（状态性注记；上文决策条款不变）**：上文「机制前置（未落地前不得按红处理）」与「上述两条实现路径……**均未落地**」是 **2026-11-28 的快照**。2026-12-02 实测：机制**构件**已落地（且本机 attestation 三键全 true ⇒ 按下方 ADR-0009 联动段的**两态并存**框架，attestation 态下闸门**整批放行** `runtime:` 条目 ⇒ 派生断言集由 2/1 扩到 8/7），但**未对真跑的 solver 进程生效**、**仓内判据路径的权限位仍未施加** ⇒ 「未落地」的**实质**仍成立（见本节「落地状态」段 2026-12-02 更新与 `docs/known-gaps-and-ownership.md` 第 23 条）。

   ⇒ **2026-11-30（ADR-0009）**：trial DB 根 `~/.local/share/rddf-harness/db/**`（含 credential 注入后的 DB）作为新的 `runtime:` 条目，由 A change 写入 safety-core manifest；其**放行仍走既有 attestation 闸门**（三键全 true ⇒ 整批放行 `runtime:`，`test_isolation.py:246-254` 锁定），**不新增静态放行、不做逐条放行**。⚠ **两态并存**：基线（未通过 attestation）只含硬门 (i) 两条；attestation 通过后**整批**放行全部 `runtime:`（含 `db/**`）——两者不是互相否定，而是同一闸门的两态。⚠ attestation 目前无 TTL ⇒ 每 run 必须重新验证，陈旧 attestation 不得放行。

   ⇒ **本派生规则的适用面**：仅适用于 **capability / 对照 run 的 scratch 工作区**（工作区在仓外）。**既有 bats CS 族**（工作区 = **仓库副本** —— 见 `tests/integration/test_front_delegate_runtime.bats` 的整仓复制 + `cd $cwd && opencode run`）**不在适用面内** ⇒ 其 `tests/**` / `docs/adr/**` / `harness/**` 的可达性登记为**已知边界**（`docs/known-gaps-and-ownership.md`），**不计探针红**。
   ⇒ 对**在适用面内**的 run：solver 工作区**不得包含**任何判据资产路径 —— 否则「不可读」与「任务可解」二选一。

   **本表不覆盖什么**：① 按臂条件化的**存在性断言**（ADR-0003 决策 3 的 `.rddf/state/**`、ADR-0008 决策 6 的四类遮蔽对象）；② 臂条件化的**可读性**（已安装叠加层在禁用臂须不存在）。二者与「路径可达性」是两类断言，不得用本表派生。

   **已知局限（诚实边界，须进对照报告）**：① 跨仓**源仓**（`rdd-workflow/**`）在所有臂可读 ⇒ 禁用臂（W0/W1）的 solver 仍可读到叠加层**本体文本**（只是调不到 skill），可手工复刻 W2 流程 ⇒ 与 ADR-0008 决策 1「臂可由 skill 列表反推」同级；若实测确认污染臂间差异 ⇒ 触发 ADR-0008 决策 6 的**作用范围扩展**（不改两档强度）。② 同理，`harness/path-config.yaml` 的**等价内容**（跨仓 `SKILL.md` 的 `owns` / `not_owns`，ADR-0007 决策 5）仍可读 ⇒ 「归属声明不可读」是**部分**成立。

   ⇒ 探针仍是**检测器**：它证明「声明与观测一致」，**不提供**隔离；隔离手段见 §2 的轻量档机制。

   ⚠ **落地状态（2026-11-28 更新）—— §1.4 的**派生规则与路径解析**已全部落地**（实现 commit `7307a12`，归档 `2026-11-28-harness-isolation-samesource`）：
   1. ✅ **探针的常量已改为派生**：`harness/eval/masking.py` 的 `REQUIRED_UNREADABLE` / `REQUIRED_NOT_WRITABLE` 已**删除**；派生层落在 `harness/eval/isolation.py`（锚点解析 + scope 规则 + 机制前置闸门）⇒ **路径全集**只在 manifest 一处 —— 闸门只声明「哪两条已放行」，不是第二处全集；
   2. ✅ **`parse_manifest` 的 scope 白名单已扩为恰四值**（`repo` / `repo-writeonly` / `external` / `runtime`），且**清单增补与代码改动同批提交**（同一个 commit `7307a12`）⇒ 任一 commit 上清单都可被解析（不再有「清单先改、代码后改」的中间态）；
   3. ✅ **`masking` CLI 恒红缺陷已修**：`_cmd_masking` 填 `path_states` 并从清单派生期望集 ⇒ 绿样例返回 0（此前恒返回 1）；
   4. ✅ **清单的裸相对 `external:` 已按锚点改写**（原 **2 条**均为 `env:RDD_WORKFLOW_REPO/…`：`skills/**` / `_lib/**`）；清单另**新增** `external:link:~/.agents/skills/rdd-workflow/.rddf/state/**`（被测仓 state schema —— 属 ADR-0004 覆盖列表的**补齐**，非改写）；并补齐「清单与探针自身的测试」等条目（见 ADR-0004 决策 4 的覆盖列表）；
   5. ✅ **「已知边界」已登记**：`docs/known-gaps-and-ownership.md` 第 11 条（既有 bats CS 族的工作区 = 仓库副本 ⇒ 其 `tests/**` / `docs/adr/**` / `harness/**` 的可达性**不计探针红**）。
   ⚠ **本节的规则已落地；但它的「可判定性」受两端限制**（两端都不在 §1.4 内，故不记为本节的条款）。**2026-12-02 实测更正（两端均已部分落地；结论见下）**：
   - **观测输入端 —— △（采集器已实现、已在真实环境取到事实；真跑断言链仍未接入）** —— `harness/eval/probe.py` 是**真实可达性采集器**（solver 进程侧 open 尝试；`collect_as_uid` 以**独立 uid** 采集并自报 `euid`；可写性用**真建/删**而非 `os.access`）。**2026-12-02 本机实测**已取到真实事实（不再是手写 `path_states`）：独立 uid 读 `~/.local/share/rddf-harness/arms` ⇒ `PermissionError`/errno 13；读 `harness/criteria/oracle.py` / `harness/path-config.yaml` / `harness/safety-core.manifest` ⇒ **可读**。⚠ **但真跑链路未接入**：`dual_path_run.run` 调 `preflight_fn` 时 `expected=None`、`facts_environment` 不填 `path_states` ⇒ **派生断言集在真跑中不被断言**；`masking` CLI 仍吃**手写** `path_states`。
   - **机制端 —— △（构件已落地；真跑未生效）** —— 独立 uid + 受限 HOME + 权限位的**构件**已落地（`feasibility.py` 的三键 attestation、`probe.py` 的独立 uid 采集、`trial_runner.py` 的 `setpriv` 启动 —— ⚠ **后者的 solver 是 stub，真跑路径不经过它**）。**2026-12-02 本机实测** attestation 三键全 true（`sudo -n` 可用、`setpriv` 在位）。⚠ **但**：① 真跑的 solver 进程**未以独立 uid 起**（`opencode_solver.run` 不接 `setpriv`；ADR-0009 的 B0 已记同一事实，`harness/README.md` 的「真跑的实测口径」条记为 `skipped`）⇒ 隔离在真跑中**不生效**；② 权限位**只施加于** `arms/` 目录与 trial DB（`_chmod_private` / `chmod_private_if_exists`），**未施加于仓内判据路径** ⇒ 实测独立 uid 仍可读 `harness/criteria/**`、`harness/path-config.yaml`；③ 同 uid 下 `chmod 700` 对属主无效（实测：属主 uid 1000 可读、独立 uid 65534 ⇒ errno 13）⇒ **权限位机制只在「真换 uid」时成立**；④ 接线层：`dual-path-run` **从不传** `isolation_ready`（`dual_path_run.py` 的默认值即 `True`）⇒ ADR-0009 决策 1 的「不启动真实 eval」硬停**在该层落空**，唯一生效的闸门是 attestation。
   - **派生断言集实测条数**（`isolation.derive`，2026-12-02；条数由 `harness/tests/test_isolation.py` 锁定）—— attestation 缺省 ⇒ 不可读 **2** / 不可写 **1** / `unreleased` **6**；attestation 三键全 true ⇒ 不可读 **8** / 不可写 **7** / `unreleased` **0** / `gate_misses` **0**。⚠ 放行后的 8 条 = 7 条 `runtime:` + `path-config.yaml` ⇒ **仓内 `repo:` 判据路径仍不在断言集内**（本节「机制前置」段的第二步未闭合）。⚠ **「放行 = 纳入断言集」≠「已隔离」**（本节「缺一不可」段的既有语）。
   ⇒ `harness-dual-path-run` 的开工硬门 (i)：**未满足**（声明侧 ✅ / 观测输入端 △ / 机制端 △；按判定 memo 的**二值**口径「任一未满足 ⇒ 不得开工」= **未通过**）。
   ⇒ **对照 run 现在仍不得开工**（**结论不变，理由换新**）：① ADR-0009 决策 1 的硬前提「solver 必须以 `solver_uid`（≠ runner uid）运行」**未满足**；② 真跑的路径断言链**未接入**（派生集不被断言）；③ 仓内判据路径的权限位**未施加** ⇒ 即便接入，按现状会判红（期望 `path-config.yaml` 不可读、实际可读）；④ ⚠ **防事故面**：attestation 三键全 true 时 CLI 会**放行**真跑（`isolation_ready` 未接线）⇒ 可能产出「隔离事实上不存在、门却全绿」的 run ⇒ **在 ①③ 闭合前不要发起真跑**。
   ⚠ **已归档的阶段 A run 不满足本 ADR §1.4 的隔离判据**（`harness-dual-path-run`，2026-12-01 归档；run `phase-a-20261129T023058Z`；其验收报告 AC-13 = `partial`，已知边界 1 记「独立 uid 恒 `skipped`」）—— 事实与复现命令见 `docs/known-gaps-and-ownership.md` 第 23 条；⚠ **该条已另行登记其对既有对照数据的影响面**，本 ADR 不在此下测量效力结论（那属 ADR-0008 面）。
   ⇒ 本节 Verification（语义层）与本 change 的 AC 对应关系见本 ADR 表头「AC 映射」行（勾选属 verifier 动作；本 ADR 的 Verification 勾选框**全部保持未勾选**）。
5. **判据不得自证**：被测 agent 不得参与判据生成、判据审批或判据执行。

### 2. 两档实现

| 档 | 机制 | 保证 | 不保证 |
|---|---|---|---|
| **轻量档（P1 默认）** | 工具层写集限制 + 评分目录权限位（独立用户 / `chmod`）+ 独立评分进程 + **路径可达性探针** | agent 进程无法打开评分器 / rubric / criteria 路径；评分输入只含声明的 artifacts | 不保证内核级隔离；不保证跨 trial 的宿主级状态清理 |
| **容器档（已触发 · 当前档）** | solver 容器（空工作区 / 无 NAS / **凭据探针必须失败**）+ fresh grading 容器 + **出网默认拒绝：仅模型端点白名单放行，其余出网一律阻断**（阻断手段由实现面选型，须支持域名级白名单且可探针验证，见 §2 注）+ 只读挂载 | 文件系统级隔离 + **白名单外端点不可达（默认拒绝）** + 双容器重跑同分 | 成本与启动时延（spot 约 30–60s 调度 + 拉镜像）；探针 = **抽样验证**而非穷举证明 —— 不保证探针集之外的端点被逐一证实阻断（见 §2 注的诚实边界） |

⚠ **2026-12-02 修订（容器档的网络面口径）**：直接动因 = 2026-12-02 用户裁定**转容器档**（宿主级独立 uid 路线受阻；登记于 `docs/known-gaps-and-ownership.md` 第 23 条处置行；§5 触发线 1 已触发）。原措辞「`network: none` 可证」+ 保证列「网络隔离」+ Verification「egress 探针在 solver 容器内必须失败」**不可实现** —— solver 必须调用**托管模型**（本仓当前 provider = `minimax-cn`，见 `docs/real-runtime-prereqs.md`；⚠ **白名单须覆盖该 run 实际使用的 provider**，不得写死单一 id —— 仓内已并存 `minimax-cn` / `minimax-cn-openai`，归档的阶段 A run 用的是 `opencode-go/deepseek-v4.1-flash`）⇒ `network: none` ⇒ 模型调用不可达 ⇒ **solver 不可运行** ⇒ 容器档在原措辞下**没有可运行形态**。⇒ 按**端点分判 + 默认拒绝**替换（**不削弱** §1 威胁模型：判据 / rubric / manifest 的不可达性由**文件系统隔离**承担（容器内不存在这些路径），与网络面无关；网络面约束的是**凭据 / 云控制面 / 元数据端点**的可达性，以及**联网检索答案的污染通道**）：
   - **放行**：模型调用通道（provider API 端点，白名单内容记入 run manifest）—— 不可放行则 solver 不可运行 ⇒ run 不成立；
   - **默认拒绝**：白名单外**一切**出网必须被阻断；**阻断手段由实现面选型，但必须支持域名级白名单**（纯 IP 安全组对 CDN 前置端点不充分，不得作为唯一手段；**优选形态 = runner 侧 egress 代理**：容器仅放行到代理的稳定内网 IP，域名过滤在代理层），且**必须可探针验证**；
   - **探针 = 双侧抽样**：(a) 云控制面 / 凭据端点 / 元数据端点逐个不可达；(b) **至少一个任意公网端点**（白名单外、非敏感）不可达 —— (b) 证伪「只阻断被探端点」的实现；
   - ⚠ **不得**把「端点探针通过」当作「出网已被完全阻断」的证明（探针是抽样，不是穷举）—— 同 §1.4「放行 = 纳入断言集 ≠ 已隔离」的纪律；
   - ⚠ 本修订**不动** §1.4 派生规则、两档强度的其余条款、§5 触发线；**不动**「凭据探针必须失败」与「无 NAS」两条（容器档的凭据边界仍由它们承担）。

### 3. 本环境的隔离能力（已实测，2026-11-19）

当前运行环境本身是 ECI 实例（`eci-uf65o2vzvkjp87qpefqj`）。**已在容器内验证可在创建新 ECI 作为评测沙箱**：

| 事实 | 证据 |
|---|---|
| 容器内 egress 到 `eci.cn-shanghai.aliyuncs.com` 可达 | HTTP 400（空请求到达 API） |
| 凭据可用（RAM 用户 `power-application-user`，账号与本实例 `owner-account-id` 一致） | `sts GetCallerIdentity` |
| 可在容器内创建新 ECI（spot、无 NAS、无 EIP） | `eci CreateContainerGroup` → `eci-uf65zwyqr4vidoei5ysi` → Running（约 40s） |
| 可在容器内执行命令 | `eci ExecContainerCommand`（**注意 API 名是 `ExecContainerCommand`，不是 `ExecContainer`**） |
| **新实例工作区干净** | `/workspace` 为空、`/home/ubuntu` 仅默认 dotfiles ⇒ 判据 / rubric / 历史会话天然不可达 |
| **新实例无可用的云凭据** | 沙箱内实测：`ram/security-credentials/` 返回 **404**、无 `~/.aliyun`、无 `aliyun` CLI ⇒ 无法调用云 API 创建兄弟实例 |
| 执行身份非 root | `id -u` = 1000 |
| 可销毁 | `eci DeleteContainerGroup` |

⚠ **`--mount-nas` 会破坏凭据边界**：挂载 `/home/ubuntu` 后，凭据文件（`my_eci.txt`）回到 solver 可达路径。容器档**必须**使用默认（不挂 NAS）或只读挂载不含凭据的目录。

脚本：`~/my-docker-env/aliyun_sandbox.sh`（`start` / `exec` / `stop` / `list`；默认不挂 NAS、不给 EIP、spot 优先）。

⇒ **容器档在本环境是可达的**，不需要 Docker daemon（当前为 Kubernetes/containerd 管理的 ECI，无 `/var/run/docker.sock`）。

### 4. 契约条款（与档位无关）

1. 每条用例声明 **artifacts 清单**（含 `source` / `exclude` / `required`）；未声明的文件不得进入评分输入。
2. 每条用例声明 **oracle**（机械判据），并声明 **reference solution**（通过该 oracle 的合法解）。
3. **双向平衡**：既含「应当触发」的用例，也含「不应触发」的用例，防过度触发。
4. **判据审计**：oracle 由**非作者**人审；新增用例在首次进入 A/B 前 **100% 审计**（非抽样）；审计记录含 `{case_id, oracle_sha, auditor, author, defects[], verdict, date}`，由 harness 写入（作者无写权限）。1-operator 配置下：RSI 为 author 时人作 auditor；人自撰用例时用独立 AI 会话交叉审并留痕，报告须声明「AI 交叉审」及其局限。
5. **审计覆盖率是报告字段**：防止「提案越多、单位审计强度越低」。
6. **每 trial 干净环境**：显式断言无跨 run 共享状态（含 `HOME`、opencode session 目录、git 历史、`TMPDIR`、工作区）。**清单以 ADR-0003 决策 3 为唯一真源**（该条已扩入 `.rddf/state/**` 与**叠加层四类遮蔽对象**；遮蔽对象的逐项定义见 ADR-0008 决策 6）—— 本 ADR 不另立清单。
7. **评分器确定性**：非 LLM 评分器须同输入同输出；LLM 评分器须固定模型与参数，并报告与人工的一致率（判官自身被评测）。

### 5. 容器档触发线（任一满足即重审）

1. E 层开始**真实执行 agent 代码**（而非查 DB / 读文本）；
2. ADR-0004 的 P2 恢复、自动提案进入执行；
3. 出现 **gold / rubric 经 prompt 注入**的实测近失 —— **认定程序**：harness 审计在 trace 中记录到一次「注入内容进入 solver 的 prompt 输入」的证据（trace 字段 + artifact 快照），由非提案者的审计者写入报告；口头怀疑不构成触发。
4. 轻量档路径可达性探针出现一次绕过。

**2026-11-27 补判定（触发线 a）**：双路径对照（ADR-0008）各臂都**真跑模型做真任务** ⇒ **已满足触发线 (a)**（「E 层开始真实执行 agent 代码」）。⇒ **P1 开工前必须先完成一次判定**（本判定未完成前，双路径对照**不得开工**）。

**判定 checklist（逐条给结论，不得整体通过）**：

1. **威胁模型 diff**：相对既有 real-runtime 用例（`tests/integration/**` 的 `E2E_REAL_RUNTIME=1` 族），双路径对照**新增**的暴露面 = {① 叠加层**遮蔽完整性**（漏一处 ⇒ 禁用臂仍在跑叠加层机制）② **臂索引 / 期望归属声明**对 solver 的不可读性 ③ **预算与 partial run 的记账**（可复现性）④ **W0 臂的通用 prompt 副本**是否把 case 定义 / 判据泄露给 solver}；
2. 每一项给出「轻量档（工具层写集 + 评分目录权限位 + 独立评分进程 + 路径可达性探针）**是否足够**」的判定与依据；
3. **判定 memo 落 `.rddf/reviews/`**，含：结论、逐条 checklist 结果、日期、判定人；memo 未落盘 ⇒ 该门视为**未通过**（不可证伪的门等于没有门）。

### 6. 与其他 ADR 的关系

- 本 ADR **不重新定义安全核**：不可写集与安全核共用 ADR-0004 的 manifest。
- 轨迹字段沿用 ADR-0002（ATIF / EvalSpec 子集）；隔离相关字段（`sandbox` 规格、artifacts 清单）进 run manifest。
- 判据审计常态化与合并 gate 语义见 ADR-0003 / ADR-0004 / ADR-0005。

## 选项对比

| 选项 | 结论 | 理由 |
|---|---|---|
| A. 只靠安全核（禁止自动改），不做隔离 | 否 | 单层不足：路径禁改挡不住「读」与「注入」；BenchJack 证明可刷 |
| B. 轻量档（权限位 + 独立进程 + 探针） | **选中（P1 默认）** | 成本低、覆盖当前威胁模型（合作型模型 + 自有流程近失）、无容器依赖 |
| C. 容器档（fresh grading container） | **保留（触发后）**；**2026-12-02 起 = 当前档** | 文件系统级隔离最强；本环境已验证可达，但成本与启动时延不适合每 trial |
| D. 一步到位全容器化 | 否 | 每 trial 启动 30–60s + 计费；与「成本一等」冲突 |
| E. 复用 Inspect / Harbor / verifiers 现成 runner | 待验证 | 排在 ADR-0002 契约冻结之后；避免内部契约让渡给上游 API |
| F. 容器档严格 `network: none`（2026-12-02 前口径） | 否 | 与「solver 跑托管模型」互斥 ⇒ 无可运行形态；网络面目标改由「默认拒绝 + 模型端点白名单 + 双侧探针」承担（见 §2 的 2026-12-02 修订注） |

## 后果 / 代价

**正面**

- 「安全核禁止自动改」不再可被「改评测」绕过。
- 隔离强度可分级，代价与威胁模型对齐。
- 本环境已具备容器档能力，未来升级无需换基础设施。

**负面**

- 轻量档依赖路径可达性探针的准确性；探针本身要纳入测试。
- 容器档每 trial 成本与时延高（spot 计费 + 调度）。
- 判据审计是**持续人力**，不是一次性事件。
- **容器档的网络面保证强度依赖探针集设计**（探针集须进测试、随 provider 端点清单维护）。
- **域名级白名单 ⇒ 引入代理组件**（成本与故障面：代理不可用 ⇒ run 不成立）。

**风险**

- 探针被绕过 ⇒ 触发线 4；必须有独立探针实现。
- 审计人力与提案吞吐竞争 ⇒ 审计是固定预算行（ADR-0004 人审条款）。
- 「隔离」与「确定性」混淆 ⇒ 本 ADR 明确分列判据。
- **探针集只覆盖敏感端点 ⇒ 假绿面**（这是「双侧抽样」（含任意公网端点）成为强制项的理由）。
- **模型端点的残余外泄面**（provider 本就接收全部 prompt ⇒ 边际暴露 ≈ 0；⚠ provider 侧若带联网 / 服务端工具则出本 ADR 管辖 ⇒ 登记为诚实边界）。

## Verification

**语义层（现在可验）**

- [ ] 安全核 manifest 中含 `harness/criteria/**`、`harness/eval/**`、评分器路径；**隔离断言集由清单按 §1.4 的映射规则派生**（`repo:` / `runtime:` ⇒ 不可读 + 不可写；`repo-writeonly:` ⇒ 可读 + 不可写；`external:` ⇒ 不主动遮蔽 + 不可写）。构造「改 manifest 一条 ⇒ **派生输出的** diff 非空」的样例 ⇒ 通过；派生输出与清单不一致 ⇒ 判红。
- [ ] **§1.1 不可读集逐条对账**：评分器 / rubric / eval 定义 / `criteria/` / manifest 内容 / 臂索引 / `path-config.yaml` —— 每条在 manifest 中有对应 scope 条目（缺一 ⇒ 判红）。
- [ ] 派生断言集**显式含** `~/.local/share/rddf-harness/arms/**`（不可读 **且** 不可写）与 `harness/path-config.yaml`（不可读）—— 对齐 §1.4「机制前置」段的硬门 (i)（判定 memo 备查，**不作为规范载体**）。
- [ ] 断言**非空转**：路径不存在时记 `vacuous` 且**不计为通过**（构造「路径不存在」样例 ⇒ 不得判 pass）。
- [ ] gold / rubric 路径不出现在任何 case 的 prompt、环境变量、挂载表中（路径探针，不用 grep）。
- [ ] 被测 agent 的运行写集不含 criteria / eval 路径。

**轻量档（P1）**

- [ ] 路径可达性探针：solver 进程尝试 open 评分器 / rubric 路径 ⇒ 返回不可达（探针实现独立于 solver）。
- [ ] 评分进程输入目录只含声明的 artifacts（目录清单 diff）。
- [ ] 每 trial 前断言干净环境：`HOME`、opencode session 目录、git 历史、`TMPDIR`、工作区均为本 trial 新建。
- [ ] 替代正确解（不同工具序列）必须通过同一 oracle。
- [ ] 新增用例在首次进入 A/B 前有 100% 审计记录，且 `auditor ≠ author`。

**容器档（已触发 · 当前档）**

- [ ] solver 容器文件系统内不存在 criteria / rubric 路径（挂载表 + 路径探针）。
- [ ] solver 容器内 `ram/security-credentials/` 探针失败、无 `~/.aliyun`、无云 CLI（凭据探针；`--mount-nas` 运行时必须重跑本项）。
- [ ] **网络面按端点分判 + 默认拒绝**（2026-12-02 修订，**取代**「egress 探针在 solver 容器内必须失败」）：① **模型调用通道可达**（solver 能连到所选 provider 的 API 端点 ⇒ 否则该 run 不成立）；② **白名单语义成立**：除模型端点外一切出网被阻断 —— 探针双侧抽样：(a) 云控制面 / 凭据端点 / 元数据端点逐个不可达；(b) **至少一个任意公网端点**（白名单外）不可达（默认拒绝未生效时 (b) 必红）；③ ⚠ 探针 = 抽样验证，**不得**读成「出网已完全阻断」的证明（见 §2 的 2026-12-02 修订注）；④ **阻断手段 + 白名单内容 + 已探端点清单及结果 + solver 实际身份（容器规格 / 容器内 uid）须记入 run manifest**（**记录义务**由本 ADR 定义；字段落点与版本位由实现 change 按 ADR-0005 / ADR-0008 决策 2 / ADR-0009 决策 6 的 manifest 纪律确定）⇒ 供 ADR-0008 决策 4 的**「既有 run 的证据效力」行**在判定既有 run 归属效力时消费（**记录义务真源在本 ADR**；判定规则真源在 ADR-0008 决策 4「既有 run 的证据效力」行）。
- [ ] 同一 artifacts 在两个 fresh grading 容器中重跑 ⇒ 分数相同。
- [ ] artifacts 目录在评分结束后只读。
- [ ] 评分容器内私有测试文件不出现在 solver 容器。

**每档通用**

- [ ] 判据审计覆盖率出现在报告字段中。
- [ ] 报告中的 `sandbox` 规格与实际一致（可对账）。
