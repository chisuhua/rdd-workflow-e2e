---
优先级: P1
来源: "ADR-0006（§2 容器档 = 当前档 + 网络面口径 2026-12-02 修订 + §1.4 硬门 (i) 未满足）+ ADR-0008（决策 4 新增「既有 run 的证据效力」行的机械面）+ ADR-0009（决策 1 B0 / 决策 5 清理致命 / 决策 8 每 run 复验）+ known-gaps #23 + roadmap I 项"
阶段: phase-2
分类: harness
类型: feature
状态: pending（待用户批准预算与 L1 smoke 后进入 rdd-builder P0）
---

**优先级**: P1 | **来源**: ADR-0006 / ADR-0008 / ADR-0009 / known-gaps #23 | **阶段**: phase-2 | **分类**: harness | **类型**: feature
**规范**: `docs/adr/ADR-0006-evaluation-isolation-contract.md`（§1.4 / §2 / §5 / Verification 容器档）、`ADR-0008` 决策 4「既有 run 的证据效力」
**关联**: `backlog: harness-container-tier-runner`（ADR-0006 与 ADR-0008 表头均已登记此占位）

## Why

容器档已是**当前档**（ADR-0006 §2；用户 2026-12-02 裁定转容器档），但**没有任何可运行形态**：

1. runner 只在宿主机上以 **runner 身份**跑 solver —— `harness/eval/opencode_solver.py:188` 的 `subprocess.run` 不接 `setpriv`（全仓 `setpriv` 只出现在 `feasibility.py` / `probe.py` / `trial_runner.py`〔**stub** trial〕）⇒ 臂索引 `arms/<run>/arms.jsonl` 与仓内判据路径对 solver **可读**（known-gaps #23 实测）⇒ 隔离事实上不成立。
2. 宿主级「独立 uid」路线在本机受阻：`/home/ubuntu` = **0750** ⇒ uid 65534 无法穿越 ⇒ 唯一的 `opencode` 二进制（`~/.opencode/bin/opencode`）与 `~/.config/opencode/**` 实测 **errno 13**。
3. 后果链：ADR-0006 §1.4 硬门 (i) **未满足** ⇒ 对照 run 不得开工；ADR-0008 决策 4 新行 ⇒ 阶段 A 的数据**不得用于归属决策**；求值域收缩的 **④b 真模型证据**因此拿不到干净的 run ⇒ 结论效力冻结（本仓当前最大的未兑现价值）。
4. ⚠ **闸门本身是假的**：`dual_path_run.py:297` 的 `isolation_ready: bool = True` 且 CLI（`cli.py:286-304`）**从不传** ⇒ ADR-0009 决策 1 的「不启动真实 eval」硬停在接线层落空；而现行 attestation 的三键（`feasibility.py:31` = `home_isolated` / `uid_switchable` / `arms_unreadable_by_solver`）是**宿主 uid 机制**的语义 —— 本机三键全 true，而 uid 路线恰恰被放弃 ⇒ **三键全 true 与容器隔离是否成立毫无关系**。照旧键集实施会得到「闸门全绿、门后什么都没有」。

## 意图边界（写死，防验收按弱的那个写）

- 本 change 交付 = **容器内可运行形态** + **隔离探针事实** + **run manifest 字段的写入侧**。
- 本 change **不解冻 ④b**（真模型对照 run 另批预算）；但**必须**证明「容器内 `opencode run` 真能跑通一次」（L1 smoke，见下）—— 否则 ④b 的预算批准将建立在**未验证的通道**上。⚠ 若用户不批 L1 的微预算 ⇒ 本条退化为「不证明可运行」，且**必须**把「④b 预算建立在未验证通道上」写进本 improvement 与后续 change 的 `limitations`（不得默认滑过）。
- 旧三键 attestation 在容器档下**不再是闸门**（其语义属宿主 uid）⇒ 容器档闸门 = **当 run 容器内重跑的探针套件**。⚠ 旧 attestation 的存废（弃用 / 仅服务轻量档）= design 必决项。

## P0 前置（硬门：预检不过 ⇒ 回 planner 重裁，不得带病开工）

⚠ 「$0」是假话 —— 模型调用 $0，但 **ECI spot 建/删/拉镜像不是 $0**。口径：**$0 模型预算 + ECI 实报（估计上限见「预算」段）**。

| 层 | 验什么 | 不过的后果 |
|---|---|---|
| **L0a 网络** | ① 白名单内 provider 端点**可达**；② **经代理**访问白名单外域名 ⇒ 拒（证代理在过滤）；③ **直连**白名单外公网端点 ⇒ 不通（证绕行不通）；④ 云控制面 / 凭据 / 元数据端点不可达；⑤ **DNS 外发**探针（`dig @8.8.8.8`）不可达 **或** 显式登记为诚实边界 | ②③ 是两条**不同路径**，缺一即「双侧抽样」形同虚设（只测直连会让 allow-all 代理全绿） |
| **L0b 通道能力** | `ExecContainerCommand` 的**命令长度上限** / **stdout 大小上限**（NDJSON 回传完整性）/ 同步 exec 能否承载 **≥900s**（`budget.DEFAULT_TIMEOUT_SECONDS`）或必须异步轮询 / ~~镜像内工具清单未核实~~ **已静态核实（2026-12-02 读 `~/my-docker-env/Dockerfile.base`）**：`git` `python3` `sqlite3` `jq` `curl` `sudo` `node` `ripgrep` `tmux` `ca-certificates` 均在（`sha256sum` 由 coreutils 提供），另装 `opencode-ai@latest` + `oh-my-opencode` + `claude-code` + code-server + nvim + JDK（⚠ 镜像**非最小**）；⚠ **同一份核查显示镜像内没有任何 skills**（`.agents` / `rdd-workflow` / `rddf` / `PYTHONPATH` 零命中）⇒ 仍需**运行期**确认镜像 digest 与构建期一致；/ **沙箱 → 宿主代理端口**连通性 / 沙箱 → 宿主其它端口不可达 | 未实测就上工 ⇒ 内联注入或 900s 会话在实现中期崩，返工成本远大于预检；⚠ 「镜像无 skills」直接改写注入物清单（见 What Changes 3） |
| **L0c 镜像可复现** | 镜像 **digest 固定**并验证拉取（⚠ `Dockerfile` 现为 `opencode-ai@latest` ⇒ 两次 run 的 solver 版本可能不同） | digest 不钉 ⇒ `opencode_sha` 语义落空、跨 trial 不可比 |
| **L1 端到端 smoke** | **一次最小 `opencode run`** 在全新容器内**经代理**完成 ⇒ 取回 `session_id`（NDJSON 完整）+ 成本回读 + 事件流 | 不做 ⇒ 本 change 只能声明「不证明 opencode 可运行」（见「意图边界」） |

## What Changes

**结构：一个 improvement，两个 change**（风险剖面 / 验收方式 / 预算都不同，且互不阻塞）：

- **change A = 容器 runner 面**（infra 实测）：容器生命周期、出网收敛、注入通道、探针套件、`isolation_ready` 接线、manifest 字段**写入侧**。
- **change B = 报告侧机械面**（$0 报告层单测）：`limitations` 登记键 + 版本位决策 + ADR-0008 决策 4「既有 run 的证据效力」的**条件① 登记实现**与样例测试 + 轻量档处置的登记。
- B 只依赖 A 的**字段 schema 决策**（A 的 design 前段产出），不依赖 A 的实现 ⇒ 可并行。⚠ 若 B 独立立项 ⇒ 须回填 ADR-0006 / ADR-0008 表头的「关联 change」行（属 architect 面，本 improvement 不代改）。

### A. 容器 runner

1. **每 trial 一个全新容器**：新建 ECI spot 沙箱（不挂 NAS / 无 EIP）；`ExecContainerCommand` 驱动；solver 用**镜像自带**的 `opencode`。⚠ 「全新」的判别 = 两 trial 的 **container group id 不同** + 各自**销毁证据**（delete 返回成功**或**幂等「已不存在」+ `list` 查无此 id）+ 空工作区断言发生在**注入前**（注入后状态另行记录）。
2. **出网默认拒绝 + 模型端点白名单**：runner 侧 **egress 代理**做**域名级**白名单（容器只放行到代理的稳定内网 IP；⚠ 纯 IP 安全组对 CDN 前置端点不充分）；白名单**来源** = 由该 run 的 `--model` 派生（派生规则 = design 必决项；⚠ 端点表若放 `harness/eval/**` 需明确是否进安全核、是否应扩 P1 触发清单）。
3. **注入物全集**（不是只有 prompt）：task prompt + **臂 HOME**（治理面白名单复制 + 按臂叠加层 + W0 agent，`arm_runtime.py:199-209`）+ **provider 凭据**（`arm_runtime.py:236-237` 无凭据即 `SystemExit`）+ **fixture 工作区**（现为宿主侧 tempfile + `git init`，`cases.py:344-347` ⇒ 容器内 baseline 提交如何重建是必决项）+ ⚠ **skill 集合本体**（2026-12-02 新证：镜像内**无任何 skills** ⇒ 非叠加层条目 `cmake` / `tavily-search` / `understand*` 等**也必须注入**，否则三臂 skill 集恒空 ⇒ 阶段 A 的 AC「三臂非叠加层 skill 集合逐项 diff 为空」退化为**平凡真**，且 W2 的启用臂根本不成立 ⇒ 测的不再是「叠加层有无」而是「有没有往容器里塞东西」）。候选通道：命令串内联（heredoc/base64）/ 每 case 预置镜像；⚠ **OSS 中转被排除**（与凭据边界冲突）；⚠ 预置镜像 ⇒ fixture 与 skills 长期留存个人 ACR 的处置须写明。
4. **探针非空转三件套**：挂载表审计（无宿主路径挂载）+ 镜像内容审计（well-known 位置 + 按文件名 `find`）+ **阳性对照**（探针须能读到 `/etc/hostname` 之类的已知可读目标）。⚠ **禁止**「对一堆本来就不存在的宿主路径逐个探不存在」—— 那违反 ADR-0006 §1.4 自己的 `vacuous` 纪律。
5. **`isolation_ready` 接线（改类型，不是挪位置）**：**删除** `dual_path_run.run` 的默认值 ⇒ 改 **required keyword**（类型层强制显式）；CLI 侧的值**由当 run 探针事实计算**，**无**人工布尔入口。⚠ 只加一个 `--isolation-ready` flag = 与现状等价（又一个默认 True）。
6. **失败矩阵的容器形态**：exec 超时 / aliyun API 自身挂死 ⇒ runner 对 API 调用**自带 timeout**（不依赖其返回）；销毁**必须验证**；spot 中途回收 ⇒ trial 分类（归现有 `budget.FAILURE_KINDS` 四值之一 **或** 显式新增，design 必决项）+ 成本不可读的记账路径；代理进程不在 ⇒ **preflight 红 ⇒ 不启动 trial**。
7. **清理与并发**：启动期扫描**孤儿容器与孤儿安全组**（按 tag / run_id 判活，跳过活锁）；⚠ 宿主级配置变更（安全组新增「沙箱 → 代理端口」ingress、代理端口占用）须登记**谁开 / 谁关 / 怎么审计**，端口启动期断言空闲；**本 change 不支持并发 run**（启动期断言无活锁）。
8. **NAS 防呆**：三联断言（API describe 无 NAS 卷 + 容器内 mount 表无 NAS + 凭据探针）+ **静态检查**：runner 永不传 `--mount-nas`（`aliyun_sandbox.sh` 有此选项，ADR-0006 §3 明令警告）。

### B. 报告侧机械面

9. **run manifest 隔离事实字段** = **当 run 探针事实的投影**，**不得**从 config 抄（⚠ 恒填 `"egress-proxy"` ⇒ 「字段缺失 ⇒ 登记」永不触发 ⇒ ADR-0008 机械面空转）。构造测试：**改探针结果 ⇒ 字段变**；字段缺失 ⇒ `limitations` 登记。
10. **`limitations` 登记落点二选一（design 必决项，P1 计划生成前落锤）**：现状 `report.py:128-137` 是**恰等 8 键**、由 `:764` 的 `_exact_key_check` 强校验、`SCHEMA_VERSION = 3`（`:26`）⇒ ① 新增键 ⇒ 须显式决策 `SCHEMA_VERSION` **3→4**；② 并入既有键（如 `blindness` 文本）⇒ 不动版本位但机读性差。**选定后写明理由**，不得留「待定」。
11. **报告不存在时的落点**：全部 trial 在产出报告前 fail ⇒ 无 `limitations` 可写 ⇒ 此时「不得用于归属决策」**由 run manifest 自身表达**（两落点在失败路径上的分工须写清）。
12. **`opencode_sha` 语义**：容器内无 `~/.config/opencode` git 仓（`cli.py:231` 的 `_git_head` 会失败 ⇒ 空串静默进 manifest）⇒ 改记**容器内 `opencode --version` + 镜像 digest**；空值 **fail-closed**（或显式 null 语义），不得静默。
13. **轻量档处置 = 登记，不是决定**：design 必决项二选一 —— 定义等价字段，**或**登记「轻量档数据不用于归属决策」；⚠ 若结论是「弃用轻量档真跑」⇒ 那**超出 improvement 权限**（ADR-0006 的两档强度是 ADR 级结构）⇒ **路由 architect 修订**，本 change **不落地**。

## Acceptance

**P0 / 通道事实**

- [ ] **L0a 双侧路径**：经代理访问白名单外域名 ⇒ **拒** ∧ 直连白名单外公网端点 ⇒ **不通** ∧ 白名单内 provider 端点 ⇒ **可达**；产出可复算事实（`reproduce.log` + sha256）。
- [ ] **L0b 通道能力有实测记录**：exec 命令长度上限 / stdout 上限 / ≥900s 长时 exec 结论 / 沙箱→代理端口连通 ∧ 沙箱→宿主其它端口不可达 —— 四项逐条落 design，**不得**以「应该可以」结项；镜像工具清单**已有静态证据**（2026-12-02 读 Dockerfile.base）⇒ 本 AC 只补**运行期**确认（实际镜像的 digest 与工具集与构建期一致）。
- [ ] **L0c 镜像 digest 固定**：两次 run 的 digest 相同（或不同时 ⇒ 显式记录并说明对 `opencode_sha` 的影响）。
- [ ] **L1 smoke**（若获预算批准）：一次最小 `opencode run` 经代理完成 ⇒ `session_id` + 成本回读 + 事件流完整；若不批准 ⇒ `limitations` 与 Impact 明写「本 change 不证明 opencode 可运行」。

**隔离与探针**

- [ ] **判据不可达非空转**：挂载表审计 ∧ 镜像内容审计 ∧ **阳性对照通过**（探针能读到已知可读目标）⇒ 三条齐备才算数；路径列表**必须显式枚举进测试**（不得让实施者随手挑恒真路径）。
- [ ] **凭据探针失败**：`ram/security-credentials/` 404 / 无 `~/.aliyun` / 无 `aliyun` CLI ∧ NAS 三联断言通过 ∧ runner 传 `--mount-nas` ⇒ **静态检查报错**。
- [ ] **变红演练四条，全部穿过真实执行路径**（不得对 mock 变红）：① egress（真实代理放开一条 ⇒ 红）；② 凭据（挂 NAS + 假 `my_eci.txt` 的测试沙箱 ⇒ 红）；③ 判据（注入假 `safety-core.manifest` 的容器 ⇒ 红）；④ 闸门三形态（探针红 / 字段缺失 / attestation 缺键 ⇒ CLI **exit 2**，不启动）。每条配阳性对照。
- [ ] **每 trial 全新容器可判别**：两 trial 的 container group id 不同 + 各自销毁证据 + 注入前空工作区断言。
- [ ] **skill 集合非平凡**（2026-12-02 新增；起因：实测镜像内**无任何 skills**）：容器内**三臂注入同一份非叠加层 skill 集合**，且断言「逐项 diff 为空」必须在**集合非空**的前提下成立（`len(非叠加层集合) > 0`，并等于宿主侧同跑的基准值）；叠加层仅 W2 有 ⇒ W0/W1 断言叠加层为空集 ∧ 非叠加层集合与 W2 一致。⚠ 若集合恒空，该断言退化为**平凡真** ⇒ 测的就不是「叠加层有无效应」，而是「有没有往容器塞东西」。
- [ ] **容器生命周期接缝可 fake**：create / exec / destroy 均有注入接缝，且**单测覆盖失败矩阵**（exec 超时、销毁失败、spot 回收、代理不在）⇒ 否则本仓 CI 对失败矩阵零覆盖。

**闸门与记账**

- [ ] **`isolation_ready` 无默认值**：`grep -n "isolation_ready: bool = True" harness/eval/dual_path_run.py` ⇒ **无命中**；未显式传入 ⇒ TypeError；CLI 无布尔入口；值 = 探针事实投影。
- [ ] **容器档闸门 = 当 run 容器内重跑的探针**（不是重读 `.rddf/state/isolation-feasibility.json`）；旧三键 attestation 的地位有**一行显式说明**。
- [ ] **成本哨兵诚实**：`cost` 不可读 ⇒ 报告 `limitations` 明写「美元熔断本 run 未生效，唯一刹车 = 墙钟」（依据：`budget.py:41-44` 在 `trial_cost is None` 时返回 `cost_unavailable` 且**不判越限**）；容器内成本回读通道有实测结论（含 env-key 下 `session_v2.cost` 是否恒 0 ⇒ 若恒 0 则 ADR-0009 决策 3 的 credential 行注入是否复刻必须在 design 定案）。
- [ ] **注入逐字节对账**：容器内重算 prompt 集 sha256（与 `prompt_hash` 同口径）与宿主值比对，**不等 ⇒ fail-closed 不启动 solver**（现 `prompt_hash` 是宿主侧算的）。
- [ ] **ECI 成本进记账**：每 trial 的 spot 成本（调度 + 运行 + 拉镜像）进 run manifest；**阶段 B 的预算口径须含 ECI 计算成本**（原 $0.90 估算只有模型成本）。
- [ ] **P1 义务两点判定**：立项前跑一次 `python3 -m harness.eval.cli p1-trigger`（**只用** `merge-base origin/master HEAD` 口径，**禁** `--paths` 自证）+ **实现完成后对实际 diff 路径集重算同一判定**；命中 `cases.py` / `projection.py` / `criteria_hash.py` / `host_state_allowlist.json` / `criteria/**` 任一项 ⇒ 按 ADR-0008 决策 4 同批履行（变红重跑 + 既有 case 100% 独立再审计 + 分母复算 + 审计记录）。

## design 必决项（歧义的收口点，逐条要有答案与理由）

1. 白名单派生规则（`--model` → 端点域名）+ 端点表的存放位置与是否进安全核 / 是否扩 P1 触发清单。
2. 注入通道选型（内联 vs 预置镜像）—— 依 L0b 事实定；含 fixture 的 git baseline 在容器内如何重建。
3. 容器 runner 与 `dual_path_run` 的关系：**替换 `runner=` 接缝** vs **新编排模块** —— 现 projection / `collect_facts` / `drop_harness_leases` / `assert_no_unregistered_state` 全链读写**宿主路径**（`dual_path_run.py:491-521`）⇒ 容器形态下这条链的断点与接法必须定（「换 runner」≠「换 trial 生命周期」）。
4. spot 中断的失败分类（四值闭集之一 vs 显式新增）；「容器创建/调度阶段的重试（solver 未启动、未产生模型调用）」与 `trial_plan` 的 `retry != 0` 硬拒绝（`dual_path_run.py:144-146`）如何共存。
5. `limitations` 登记落点（新增键 ⇒ 版本位 3→4 / 并入既有键）+ 键名。
6. 旧 attestation 三键的存废。
7. 轻量档处置（等价字段 / 显式声明不用于归属 / 需弃用则路由 architect）。
8. 并发 run 的处置（声明不支持 + 启动期活锁断言）。

## Capabilities

- 容器档 **solver runner**（每 trial 全新 ECI 沙箱；空工作区 / 无 NAS / 凭据不可达）。
- **出网默认拒绝**（域名级白名单 + 经代理/直连两条探针 + 四条变红演练）。
- **判据资产对 solver 不可达**（挂载表 + 镜像内容 + 阳性对照三件套证明，非恒真路径列表）。
- **run 级隔离事实可记账**（探针事实投影进 manifest，非 config 抄写）⇒ ADR-0008 决策 4 条件① 有事实来源。
- **容器成本与版本可记账**（spot 成本 + 镜像 digest + 容器内 opencode 版本）。
- 对照 run 的效力判定从「靠声明」变为「靠探针事实」。

## Impact

**正面**

- 硬门 (i) 的机制端在真跑中**首次真正生效**（而非 attestation 全绿而门后空转）⇒ 隔离从「构造性」变「被强制」。
- 阶段 B / ④b 真模型证据具备**已验证的通道**（若 L1 获批）⇒ 结论效力冻结可解。
- 归属效力不再靠个案裁量（机械面落地）。

**负面**

- 每 trial 一个容器 ⇒ 成本与时延（spot 约 30–60s 调度 + 拉镜像 + 镜像不小：含 code-server 等非最小工具）。
- egress 代理 = 新故障面（代理不可用 ⇒ run 不成立）+ **宿主级安全组 ingress 变更**（持久配置，须登记生命周期与审计）。
- 注入通道引入逐字节漂移风险 ⇒ 须与 `prompt_hash` 对账。
- 本 improvement 面较宽 ⇒ 已按风险剖面切成 A / B 两个 change（B 可并行、不被 A 的 infra 风险阻塞）。

**风险**

- ⚠ **两个未实测的地基假设**：① 新建沙箱 → 宿主内网 IP:代理端口 的 VPC 连通性；② `opencode`（bun 运行时）**是否遵守 `HTTPS_PROXY` 类环境变量** —— 若 ② 不成立 ⇒ 白名单内 provider 也不可达 ⇒ **无可运行形态**（与 ADR-0006 选项 F 被否的理由同构）⇒ 两者均由 **L0a/L0b 预检前置**，不过则本 improvement 重裁。
- CDN 端点 IP 漂移 ⇒ 必须域名级白名单。
- ECI 配额 / spot 中断 ⇒ 分类与清理纪律（失败必须致命）。
- 探针集只覆盖被探端点 ⇒ 「默认拒绝」仍是**抽样**验证（ADR-0006 的诚实边界），不得读成「出网已完全阻断」。
- 命令串经 exec 通道携带注入内容与凭据 ⇒ 宿主侧进程列表 / 代理日志的暴露面须评估（容器内无保密需求，宿主侧有）。

## 预算（待用户批准）

| 项 | 估计 | 说明 |
|---|---|---|
| 模型调用 | **$0** | 本 change 不跑真模型对照（④b 另批） |
| L1 smoke 模型调用 | **≤ $0.01** | 一次最小 `opencode run`（阶段 A 实测 3 trial 共 $0.000223 ⇒ 单 trial 量级 ~$1e-4） |
| ECI spot | **实报** | 建/删/运行/拉镜像；估计上限随 change A 的 design 给出并批准（阶段 A 的 $0.30 口径不含 ECI 计算成本） |
| 阶段 B 重估 | 需重算 | 原估 $0.90 **只含模型成本**；每 trial 一个容器后须并入 ECI 计算成本 |

## 推迟与 blocked

- **④b 真模型对照 run** 与 **阶段 B**（3 任务 × 3 臂）：另批预算；且阶段 B 的成本口径须先按本 improvement 重估。
- **容器档的 grading 侧**（fresh grading 容器 + 双容器重跑同分 + artifacts 只读）：本 improvement 只做 solver 侧。
- **轻量档 run 的身份隔离**：宿主级独立 uid 路线受阻 ⇒ 若需覆盖轻量档 ⇒ 靠容器档，或经 architect 修订 ADR-0006。
- **并发 run 支持**：显式声明不在本 change 范围。
- **ADR-0008 Verification「既有 run 的证据效力可判定」的 ②–⑥ 子项**（② 隔离不成立但 n≥2 仍判死 / ③ 三条件全成立不误伤 / ④ (case, 臂) 粒度样例 / ⑤ 执行时口径不追溯样例 / ⑥ 仅条件② 失败的独立样例）：本 improvement **只交付条件① 的事实来源与「字段缺失 ⇒ 登记」**⇒ ②–⑥ 的判定逻辑与样例测试归 **change B**（报告层单测覆盖，$0）；⚠ 不在 A 的容器面 —— 若 B 不落地，ADR-0008 该条 Verification 仍**不可勾选**。
- **`add-improve` / `rdd-planner` 上游 skill 路径未启用**（原因见下）⇒ improvement 由 planner 手写；后续进入 rdd-builder P0 时若上游校验仍不兼容，须按本仓体例走或另立治理项修 skill。

## metis 结论（1 轮，2026-12-02；输出为**材料**，不是判定）

metis 的 6 节共 5 条隐藏意图 / 10 条歧义 / 10 条 slop 风险 / 16 条缺失判据 / 10 条边界情况。**逐类处置**：

| # | metis 指出的问题 | 处置 |
|---|---|---|
| G1 | 真实意图是「④b 解冻」，但验收全按「隔离可证明」写 ⇒ 交付后 ④b 仍不能开工 | **采纳**：新增「意图边界」段写死本 change 不解冻 ④b，并**强制 L1 端到端 smoke**（或显式声明「不证明可运行」+ 写进 `limitations`） |
| G2 | 「轻量档等价字段处置」实为替 architect 判死轻量档真跑 | **采纳**：收窄为 design 必决项 + 「若结论是弃用 ⇒ 路由 architect，本 change 不落地」 |
| G3 | 旧三键 attestation 是宿主 uid 语义，容器档下全 true 也与隔离无关 ⇒ 会做成「闸门全绿、门后空转」 | **采纳**：容器档闸门改为**当 run 容器内重跑的探针**；attestation 地位列入必决项；写进 Why 第 4 条 |
| G4 | egress 代理依赖两个未实测假设（沙箱→宿主连通 / bun 是否遵守 `HTTPS_PROXY`） | **采纳**：两者进 L0a/L0b 预检；写进 Impact 风险并标明「不成立 ⇒ 无可运行形态，与选项 F 被否同构」 |
| G5 | 「$0 P0」不诚实（ECI spot 有成本）；阶段 B 的 $0.90 只含模型成本 | **采纳**：改为「$0 模型预算 + ECI 实报」；新增「预算」段 + AC「ECI 成本进记账、阶段 B 口径重算」 |
| G6 | 「变红」只 1 条且可能对 mock 变红 | **采纳**：扩到 **4 条**，写明「必须穿过真实执行路径 + 阳性对照」 |
| G7 | 路径探针可能对本来就不存在的路径恒真（违反 ADR-0006 的 `vacuous` 纪律） | **采纳**：探针非空转三件套（挂载表 + 镜像内容 + 阳性对照）+ 路径集须显式枚举进测试 |
| G8 | 代理「配置里写了白名单但没人验证在过滤」 | **采纳**：探针必须区分**经代理**与**直连**两条路径（L0a ②③） |
| G9 | `isolation_ready` 接成「又一个默认 True」/ 只把默认值搬到命令行 | **采纳**：AC 要求**删除默认值**改 required keyword + CLI 无布尔入口 + 值由探针事实投影；grep 判据写死 |
| G10 | manifest 字段从 config 抄 ⇒ 「缺失 ⇒ 登记」永不触发 | **采纳**：字段 = 探针事实投影；构造测试「改探针结果 ⇒ 字段变」 |
| G11 | 「每 trial 全新」实现成「不存在才建」 | **采纳**：判别 = container group id 不同 + 销毁证据 + 注入前断言 |
| G12 | 成本熔断在 `cost_unavailable` 下静默空转 | **采纳**：AC 要求 cost 不可读 ⇒ `limitations` 明写「美元熔断未生效」（依据 `budget.py:41-44` 已核实） |
| G13 | P0 预检跑一次留 log 就永久放行 | **采纳**：容器档闸门 = 每 run 重跑探针（比文件 attestation 更强，「陈旧」问题由构造消解） |
| G14 | 「不动判据面」用 `--paths` 自证 + 只在开工前判一次 | **采纳**：AC 改两点判定 + 写死 `merge-base origin/master HEAD` 口径 + 禁 `--paths` |
| G15 | prompt 内联无逐字节对账 | **采纳**：新增 AC「容器内重算 sha256 与宿主 `prompt_hash` 比对，不等 ⇒ fail-closed」 |
| G16 | 注入对象全集被「等」字盖住（臂 HOME / 凭据 / fixture） | **采纳**：What Changes 3 列全集；fixture 容器内 baseline 重建进必决项 |
| G17 | 「可运行形态」的端到端定义不清（projection 全链读宿主路径） | **采纳**：必决项 3 写明断点与接法须定案 |
| G18 | spot 中断与「不重试」的措辞歧义 | **采纳**：必决项 4 + 边界说明（调度阶段重试 vs solver 启动后重跑；`trial_plan` 的 `retry != 0` 硬拒绝已核实 `dual_path_run.py:144-146`） |
| G19 | 端口冲突 / 宿主 SG ingress 是宿主级持久变更，无生命周期登记 | **采纳**：What Changes 7 + Impact 负面 |
| G20 | NAS 误开、镜像非最小、并发 run、报告不存在时的落点、`opencode_sha` 空串静默 | **采纳**：分别落 AC（NAS 三联 + 静态检查 / 并发声明 / 必决项外的落点分工 / `opencode_sha` fail-closed） |
| G21 | ADR-0008 Verification ①–⑥ 的覆盖边界未声明（读者会以为机械面已完整） | **采纳**：B 段写明本 change 只交付**条件① 的事实来源与缺失登记**；②–⑥ 的判定逻辑与样例测试归属见「推迟与 blocked」 |
| G22 | 拆分建议（A 容器面 / B 报告面；不建议单拆 P0） | **采纳**：见「What Changes」开头的两段结构；P0 作为 A 的硬门而非独立 change |
| G23 | metis 自查时 `~/my-docker-env/Dockerfile.base` 与 `aliyun_sandbox.sh` 的 shell 核查被权限拒绝 ⇒ 镜像工具清单未核实 | **已闭合（2026-12-02，planner 用 read/grep 工具核实）**：工具清单**从未知变已知**（`git` `python3` `sqlite3` `jq` `curl` `sudo` `node` `ripgrep` 均在）⇒ 写进 L0b；⚠ **顺带查出更硬的一条**：镜像内**没有任何 skills**（`.agents` / `rdd-workflow` / `rddf` 零命中）⇒ 注入物清单须含 skill 集合本体，且新增一条「skill 集合非平凡」AC 防退化平凡真。运行期 digest 一致性仍留 L0b 实测 |

⚠ metis 未覆盖而由 planner 自查补入的：**A 的 AC 里 `p1-trigger` 的清单事实**（`commit_paths.py:26-32` 实测 = 5 项前缀，`report.py` **不在**其内 ⇒ B 不触发 P1，已在 B 段风险面体现）；**`limitations` 恰等 8 键 + `SCHEMA_VERSION = 3`** 的行级核实（`report.py:26/128-137/764`）。
