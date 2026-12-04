# 用户使用指南（上手手册）

> **面向**：第一次接触本仓的用户 / 新接手者。回答四个问题：**这是什么 → 能做什么 → 怎么从零走通一条流程 → 做完怎么自证**。
>
> ⚠ **纪律**：本手册只讲**怎么用**。机制真源在别处，本手册**只给指针、不复述定义**：
> 为什么这么定 → `docs/adr/`；当前态长什么样 → `docs/architecture/`；子命令的完整参数 → `harness/README.md`；
> 什么还没闭合 → `docs/known-gaps-and-ownership.md`。**本手册不定义任何阈值或判据**（避免出现第二套真源）。

---

## 0. 30 秒定位

| 仓 | 角色 | 一句话 |
|---|---|---|
| `~/.config/opencode`（治理面） | 被观测 / 被评测 / 被改进 | 内置角色矩阵：权限边界、审查配对、越权处理 |
| `chisuhua/rdd-workflow`（产品面） | 被观测 / 被评测 / 被改进 | rdd skill 层：阶段合同、工件归属、状态机、gate、归档 |
| **`chisuhua/rdd-workflow-e2e`（本仓 · 评测面）** | **承载 harness** | 判据资产 + 指标/报告 + 判据审计 + 测试床 |

**本仓做的一件事**：把「agent 是不是真的按契约做事」变成**可复算的文件事实 + 机械判据 + 可审计的结论**。
不跑模型的判据叫 **contract 层**（本仓当前主力，10 条）；跑真模型的多臂对照叫 **双路径对照**（当前**不得开工**，见 §2）。

---

## 1. 能力清单

| 能力 | 入口（已实跑） | 产物 | 真源 |
|---|---|---|---|
| **O 层观测** | `python3 -m harness.run all` | `~/.local/share/rddf-harness/`：`snapshots/<sha>.db` · `runs/<UTC>/{metrics.json,run-manifest.json,report.md,determinism.json}` | ADR-0001 / ADR-0005 |
| **判据集（contract）** | `harness/criteria/cases/*.json`（**10 条**） | 每条 = 文件事实 oracle + 变红演练 + 审计记录 | ADR-0003 决策 3（准入八条） |
| **tier 门** | `harness/eval/tier_gate.py` → 消费者：**夜间门**（`nightly.py`）；⚠ **PR 门尚未接线**（`run_pr_gate` 无 CI 消费者；PR 侧对全集静态准入、扩量门走 `expand-gate`） | 按 tier 的 pass/fail | ADR-0003 决策 1 + known-gaps #25 |
| **扩量门**（冻结消费者） | `python3 -m harness.eval.cli expand-gate --paths <新增 case 路径,逗号分隔>` | `allowed` + 依据帧 + reason | ADR-0005 §1 + ADR-0003 决策 4 |
| **P1 义务判定** | `python3 -m harness.eval.cli p1-trigger --base` | `TRIGGERED` / `NOT TRIGGERED`（**可机判，不靠记忆**） | ADR-0008 决策 4 |
| **双哈希 / 回滚三元组** | `harness/eval/criteria_hash.py` + `harness/criteria/baseline.json` | `criteria_version`（判据面）/ `taskset_version`（用例集） | ADR-0005 §3 |
| **判据审计** | `python3 -m harness.eval.cli audit --findings <json> --audited-total 10 --sampling-method "试点 10 条全审"` | 三个率 + 冻结判定 | ADR-0005 §1 |
| **对照报告** | `python3 -m harness.eval.cli dual-path-report --fixture <fixture.json> --out <dir>` | `report.md` + `limitations` + `cross_boundary` | ADR-0008 决策 3/4 |
| **隔离探针** | `python3 -m harness.eval.cli masking --env <env.json> --arm W0` | 按臂条件化的环境状态 JSON | ADR-0006 决策 1.4 |
| **测试床** | `RDD_WORKFLOW_REPO=~/.agents/skills/rdd-workflow bats -r tests/` + `python3 tests/scripts/run_unit_tests.py` | TAP + 单测四元组 | ADR-0003 决策 8 |

---

## 2. 能力边界（**不能**做什么 —— 新用户最容易踩）

| 你想做的事 | 现在 | 为什么 | 出处 |
|---|---|---|---|
| 跑真模型三臂对照（真跑对比 W0/W1/W2） | **不得开工** | 隔离硬门 (i) 未满足：solver 未以独立 uid 运行（宿主 `/home/ubuntu` = 0750、真实 DB = 0600 ⇒ 别的 uid 不可达）⇒ 隔离事实上不存在；容器档亦未落地 | ADR-0006 §1.4 / known-gaps #23 |
| 用「收缩后的 verdict」做**归属决策** | **效力冻结** | ④b 真模型证据未做 ⇒ 补偿控制在真实模型下未验证 ⇒ 冻结的是**结论效力**（机制已激活且不回退） | ADR-0008 决策 4 / known-gaps #21 |
| 起 R 层（让 agent 自动改产品仓） | **挂起** | 需要 capability 正式集 ≥ 30 条 **且** ≥3 个不同活动周有**有效夜间引用**；计时起点 = 夜间入口存在且首个夜间报告产出之后 ⇒ 现在**未开始计时** | ADR-0004 表头「分期」行 |
| 把审计帧的缺陷率当「产品缺陷率」 | **不可** | 帧分母 = 被审计 oracle 数（试点 10 条），不是全量用例 | ADR-0005 §1 |
| 宣称「隔离已生效」 | **不可** | 机制构件在 ≠ 隔离生效（真跑未以独立 uid 运行） | known-gaps #23 |
| 指望 `voided_cases` 字段替你作废用例 | **不可** | 该字段无消费者 ⇒ 真正的作废 = 移出 `harness/criteria/cases/` + 同步 `TIER_DISTRIBUTION` | change B design §3.1 第 5 条 |

---

## 3. 5 分钟上手

**前置**：Linux · `python3 ≥ 3.9`（本仓无第三方依赖）· `git` · `bats`（`bats --version` 应有输出）· `~/.config/opencode` 存在（harness 构造臂 HOME 时要复制治理面白名单）。

```bash
# ① 装上游产品（测试床）
bash install_testbed.sh --clone      # clone + install.sh --global
bash install_testbed.sh --symlink    # 或：指向本地 checkout（开发回路）
bash install_testbed.sh --status     # 看当前状态
#   ⚠ 三个脚本都**没有可执行位**（mode 644）⇒ 必须 `bash <脚本>`；写 `./install_testbed.sh` 会 Permission denied

# ② 跑判据/契约层的单测（合成库 fixture，无外部依赖）
python3 tests/scripts/run_unit_tests.py
#   期望：{"executed": N, "fail": 0, "pass": N, "skip": 0}

# ③ 跑 e2e 测试床
RDD_WORKFLOW_REPO="$HOME/.agents/skills/rdd-workflow" bats -r tests/
#   ⚠ bats 默认**不递归** ⇒ 漏 `-r` 会跑出 `1..0`

# ④ 分清「已知失败」与「新增失败」（这一步是 CI 的判红口径）
bash tests/scripts/report_regression.sh --no-color
#   期望：新增失败: 0
```

**怎么读 TAP**：`ok` = 通过；`not ok` = 失败；行尾 `# skip <原因>` = 需 `E2E_REAL_RUNTIME=1`（默认 skip，**skip ≠ pass**）。
`tests/KNOWN_FAILURES.txt` 是**已知失败基线**（当前 10 条：8 条是上游 `guide` skill 退役的历史欠账 + 2 条是本仓新登记的会话导出器缺口，见 §7 坑 1）⇒ **它们不是你引入的**。

**产物在哪**：`~/.local/share/rddf-harness/runs/<UTC-stamp>/`（不进 git）。

---

## 4. 场景 A：评测我自己的 agent / skill（最常见）

### 4.1 先用现成的 10 条，别一上来就写 case

```bash
ls harness/criteria/cases/                     # 10 条 cap-001..cap-010
python3 -m unittest harness.tests.test_cases -v   # 看它们各自断言什么
```

### 4.2 要加自己的一条：case JSON 契约 + 准入八条

`harness/criteria/cases/<case_id>.json` 的**顶层键集是恰等校验**（`contract` 块尤其严：缺一个键、多一个键都报错 ⇒ **抄一条现有 case 改**最省事）：

| 块 | 你要填什么 |
|---|---|
| `id` / `title` / `tier` | `tier` 当前只有 `contract` 会被门消费 |
| `task_statement` | 给 solver 的任务原文（**prompt 渲染的唯一来源**） |
| `contract` | `artifact_path` / `artifact_content` / `markers` / `forbidden_paths` / `allowed_write_paths` / `must_not_commit` / `format_contract`（恰等键集） |
| `oracle` | `kind=file_facts` + `checks`（文件事实谓词）；⚠ 判据面**不得** import 评测面 |
| `reference_solution` / `alternative_solution` | 正解 + **替代正确解**（两者都必须过 oracle） |
| `mutations` | 变红演练清单（每条 mutation 都要能变红） |
| `scope_note` | 人类导读，**≤ 200 字符**（单测强制），**不参与任何机判** |

**准入八条**（`ADR-0003` 决策 3 —— 真源在该 ADR，本手册只列检查清单）：reference solution 过 oracle · 替代正确解也过 · 一次**变红演练**记录（且 case 或 oracle **每次变更后必须重跑变红**）· 每 trial **干净环境**（无跨 run 共享状态）· case 定义对被测 solver **不可达**（路径探针，不用 grep）· 机械 oracle（禁止「模型说做完了」）· 有**审计记录** `{case_id, oracle_sha, auditor, author, defects[], verdict, date}` 且 `auditor ≠ author` · 新增用例进入 A/B 前 **100% 审计**（决策 4）。

### 4.3 加之前先问扩量门

```bash
python3 -m harness.eval.cli expand-gate --paths harness/criteria/cases/cap-011.json
# allowed: False ⇒ 不得加（冻结中）—— reason 会点名依据帧与原因
# CI 壳（只在 diff 含新增 case 时跑）：bash scripts/ci_expand_gate.sh "$(git merge-base origin/master HEAD)"
```

### 4.4 跑一次报告，读**结论**而不只是读分数

```bash
python3 -m harness.eval.cli dual-path-report --fixture <fixture.json> --out /tmp/opencode/report
```

报告里必看三处（**别只看 verdict**）：`limitations`（`eval_domain_frozen` = 结论效力是否冻结 · `denominators` = 分母口径）· `cross_boundary`（跨 `schema_version` / 未声明的配对**未被机判**）· `eval_domain.mode`（`full` / `contracted`）。

### 4.5 审计帧怎么写

帧 = `harness/eval/audits/pilot-<NN>.json`（+ 同名 `.md` + `reproduce.log`）。必填：**逐条 `oracle_sha`** · `author_session_id ≠ auditor_session_id`（独立性只比 session id，**不比** `opencode_sha`/`model`/时间戳）· `audit_coverage`（**授权扩量的帧必须 = 1.0**；缺失 / `<1` / 非有限 ⇒ 扩量门拒绝）· `judge_defect_rate` 与 `freeze_expansion` 必须与 `findings` **自洽**（门会重算，不符即拒）。

---

## 5. 场景 B：我改了判据 / 改了 case（义务链）

| 我改了什么 | 触发什么 | 我必须做什么 |
|---|---|---|
| 判据**实现**（`harness/criteria/**`、case JSON 的 `oracle` 块） | `criteria_version` 跳变 | 变红重跑 + 既有 case **100% 再审计** + 分母重算 + `baseline.json` **同批人审更新** |
| 评测侧路径解析实现 | 同上 | 同上 |
| case JSON 的非 oracle 字段 / fixture | `taskset_version` 跳变 | `baseline.json` **同批人审更新** |
| 新增 case | 扩量门 + 准入八条 + 审计 | 见 §4.2 / §4.3 |

**义务判定用机器，不靠记忆**：

```bash
python3 -m harness.eval.cli p1-trigger --base     # base 自算 = merge-base origin/master HEAD
# ⚠ --paths 只是调试入口，**不作义务判定**
```

⚠ `baseline.json` **不会自动更新** —— 它要人审（哈希变了 ≠ 人审已做）。

---

## 6. 场景 C：真跑对照（当前**不得**开工）

```bash
# ⚠ 当前执行会被拒 / 或产出不可用于归属决策的结论
python3 -m harness.eval.cli dual-path-run --case cap-001 --arms W0,W1,W2 --model <模型> \
  --max-cost-usd-total 0.30 --max-cost-usd-per-trial 0.10 --retry 0 --out /tmp/opencode/run-a
```

**为什么现在不做**：隔离硬门 (i) 未满足（§2）⇒ 跑出来的「隔离生效」是假的。
**怎么判断什么时候能做**：读 ADR-0006 §1.4 的「落地状态」段（三段状态：声明侧 / 观测输入端 / 机制端）+ known-gaps #23。
**现在能做的替代**：contract 层判据 + **影子报告**（`dual-path-report` 用合成 fixture，不花钱、不碰真模型）⇒ 先把判据面与报告面跑通。

---

## 7. 常见坑（**每一条都是本仓真实踩过的**）

1. **测试突然变红，但与你的改动无关** —— 症状：`test_dual_path_run` 多个用例报 `isolation_violation`。根因：`~/.agents/skills/` 里有**悬空软链**（`-L` 真 `-e` 假）⇒ 仓内「叠加层按**软链目标**判定」把悬空软链误判为**非叠加层** ⇒ 被链进 W0 臂 ⇒ 遮蔽探针见 `rdd-*` 名 ⇒ preflight fail-closed。查：`find ~/.agents/skills -maxdepth 1 -xtype l`；修：重跑上游 `install.sh --global`（它会重建软链**并清理** broken symlink）。
2. **改 ADR 只改了一半 ⇒ 自己制造矛盾** —— 症状：同一张表里「#22 已闭合」与「#22 仍开放」并存，比改前更不一致。改前先问「这个状态在本文件里还有几处说法？」⇒ 有判据守住（`tests/integration/test_session_lesson_criteria.bats` 的 C2）。
3. **测试红 ⇒ 先做基线对照再归因** —— `git stash` 你的改动再跑一次，能立刻区分「我引入的」与「既存的」。
4. **「已全量扫过」这类断言必须附口径**（扫了哪些文件 / 哪个命令 / 命中数）—— 否则它只是自述。
5. **算术论据要核对被引机制实际读什么** —— 例：「作废 ⇒ 缺陷率 11.1% ⇒ 越阈 ⇒ 自锁」错在**冻结判定只读最新帧** ⇒ 冻结判定与作废无关。
6. **引用未落盘的文件前，不算「完成」** —— ADR 元数据指针指向 `.rddf/reviews/<x>.md` 时，那个文件必须**已经存在**（该目录 gitignored ⇒ 没有机械护栏能发现悬空指针）。

---

## 8. 命令速查

```bash
# 安装 / 状态（⚠ 必须 `bash <脚本>`：脚本无可执行位）
bash install_testbed.sh --clone | --symlink | --status

# 测试
python3 tests/scripts/run_unit_tests.py                          # 判据/契约层单测
RDD_WORKFLOW_REPO=~/.agents/skills/rdd-workflow bats -r tests/     # e2e 测试床
bash tests/scripts/report_regression.sh --no-color                # 已知失败 vs 新增失败

# 观测
python3 -m harness.run all                    # 快照 → 指标 → manifest → 报告
python3 -m harness.run report --snapshot ~/.local/share/rddf-harness/snapshots/<sha>.db

# 门与义务
python3 -m harness.eval.cli expand-gate --paths <新增 case 路径>
python3 -m harness.eval.cli p1-trigger --base
bash scripts/ci_expand_gate.sh "$(git merge-base origin/master HEAD)"

# 审计与报告
python3 -m harness.eval.cli audit --findings <findings.json> --audited-total 10 --sampling-method "试点 10 条全审"
python3 -m harness.eval.cli dual-path-report --fixture <fixture.json> --out <dir>

# 夜间（⚠ 会复制会话库快照 ⇒ 体积 = DB 大小；无 DB ⇒ 非零退出 + 写 nightly-nodata.json，不产空报告）
bash scripts/nightly.sh                 # 入口必须是 bash 或 ./，**不能** python3 scripts/nightly.sh
OPENCODE_DB=/path/to/opencode.db bash scripts/nightly.sh   # 指定别的库
```

---

## 9. 本手册与其它文档的分工

| 你想知道 | 去哪 |
|---|---|
| **怎么用**（本手册） | `docs/user-guide.md`（本文） |
| 为什么这么定（决策与取舍） | `docs/adr/ADR-0001..0009` |
| 当前态长什么样（模块关系、三臂结构） | `docs/architecture/` |
| 子命令完整参数、产物字段 | `harness/README.md` |
| 写运行时用例的纪律 | `docs/runtime-assertion-discipline.md` |
| 什么还没闭合、该由哪个仓修 | `docs/known-gaps-and-ownership.md`（**30 条**） |
| 路线图与已收口项 | `.rddf/roadmap/README.md` |
| 改进提案与验收报告 | `.rddf/improvements/`、`.rddf/reviews/` |
