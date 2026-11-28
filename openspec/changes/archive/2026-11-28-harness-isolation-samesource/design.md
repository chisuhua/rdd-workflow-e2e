# Design: harness-isolation-samesource

> 配套 `proposal.md`（验收标准）与 `.rddf/plans/harness-isolation-samesource.md`（实施计划）。
> 本文件只记**技术决策与取舍**；ADR 的决策正文不改（决策变更归 architect）。

## 1. 问题的形状

ADR-0006 §1.4 定的规则是「**隔离断言集从安全核清单派生**」。落地要解决三件事：

1. **两处定义**：路径全集今天在 `harness/eval/masking.py` 的两个常量里，清单里另有一份；
2. **清单不可解析**：清单格式只有 `repo:` / `external:` 两种 scope，ADR-0004 决策 4 的四 scope 无处安放；
3. **规则不可执行**：`repo:` 相对哪个根、`~` 是谁的 HOME、外部仓条目怎么定位 —— 三处都没写死。

⇒ 本 change 的终态是**声明侧闭环**（清单唯一真源 + 派生可执行 + 锚点可解析 + 清单可解析）。
**真实可达性采集器与隔离机制本身不在此**（属 `harness-dual-path-run` 硬门 (i) 的机制侧）。

## 2. 模块划分（单一职责）

| 模块 | 只做 | 不做 |
|---|---|---|
| `harness/eval/safety_core.py` | 清单**读取** + glob↔布局核对 | 不做派生、不做锚点 |
| `harness/eval/isolation.py`（新） | 锚点解析 + scope 规则 + 机制闸门 + **派生** | 不碰观测、不判定 |
| `harness/eval/masking.py` | **观测 → 判定**（三态） | 不再持有路径全集 |

拆分理由：`masking.py` 今天同时管「断言集是什么」和「断言是否成立」；派生出来之后前者必须独立，
否则删常量会连带把探针逻辑搅在一起。

## 3. 派生 = 两层函数（决策）

```
派生断言集 = 机制闸门( scope 规则( 清单条目 ) )
```

- **层 1（scope 规则）**，ADR-0006 §1.4 表：
  `repo:` ⇒ 不可读+不可写；`repo-writeonly:` ⇒ 可读+不可写；`external:` ⇒ 不主动遮蔽+不可写；
  `runtime:` ⇒ 不可读+不可写。
- **层 2（机制闸门）**：仓内判据路径的**不可读**依赖 §2 轻量档机制对仓内路径的作用范围扩展
  （未落地）⇒ 在落地前断言集**只含硬门 (i) 覆盖的路径**。

**闸门怎么表达（关键取舍）**：ADR 正文已把硬门 (i) 写死为两条
（`arms/**` 不可读+不可写、`path-config.yaml` 不可读），所以代码里有一个**两行的闸门声明**。

候选方案与选择：

| 方案 | 结论 | 理由 |
|---|---|---|
| A. 闸门写死 2 条路径常量 | **选中** | 闸门是**机制状态**（「哪些路径的隔离手段已落地」），不是路径全集；路径全集仍只在 manifest |
| B. 闸门按 scope 自动推导（如「`runtime:` 全进」） | 否 | 清单的 `runtime:` 有 5 个目录，硬门 (i) 只覆盖 `arms/` ⇒ 自动推导会多放 4 条 |
| C. 给清单加条目级字段（`unreadable:false`） | 否 | ADR-0006 §1.4 已明文否决（`parse_manifest` 按 `split(None, 1)` 解析，无位置放 ⇒ 引入未定义字段） |
| D. 新建一个「机制覆盖清单」文件 | 否 | 那就是第三处真源（ADR-0004 Verification 的顾虑） |

**闸门漂移怎么防**：闸门里的 glob 必须**能在 manifest 中找到同名条目**，找不到 ⇒ `derive()` 抛错 ⇒ 判红。
⇒ 清单改写 `arms/**` 的写法时，闸门会悬空并被立刻发现，而不是静默失效。

## 4. 锚点语法（决策）

| 锚点 | 基准 | 失败态 |
|---|---|---|
| 无前缀（`repo:` / `repo-writeonly:`） | **注入的仓库根** | 根未注入 ⇒ `unresolvable` |
| `~` | **注入的 HOME** | HOME 未注入 ⇒ `unresolvable` |
| `env:VAR` | 环境变量 `VAR` | 变量缺失 ⇒ `unresolvable` |
| `link:PATH` | 软链目标（`realpath`） | 目标不存在 ⇒ `unresolvable` |

- **全部在 runner 侧解析并固化**（ADR-0006 §1.4）：`RDD_WORKFLOW_REPO` 是禁用臂不得注入的变量 ⇒
  solver 侧解析恒为空；固化 = 解析一次后不再展开。
- **裸相对路径不得进清单**（`external:` / `runtime:` 必须带锚点）⇒ `ValueError`。
- **仓库根与 HOME 必须注入**：实现侧**默认**由 `__file__` 推导**当前 checkout**（代码与清单同仓 ⇒
  worktree 里推导结果同样正确），并可由 CLI 的 `--repo-root` / `--home` **覆盖**；
  ⚠ **禁止**用 CWD 推导（CWD 不是仓根时会全错）。
  ⚠ 清单里**不得**写死绝对路径（ADR-0006 §1.4「不得写死绝对路径」）—— 写死的是**清单**，
  不是代码里的默认值。既有踩坑：`harness/eval/safety_core.py` 的 `_skip` 已改为相对 root 判定。
- **`link:` 允许指向真实目录**：CI 的 `--clone` 形态装到真实目录而非软链 ⇒ 不得要求 `is_symlink()`。
- **`runtime:` 的基准**：ADR-0006 只写了 `repo:` 相对仓库根，没写 `runtime:` ⇒ 本实现**不用隐式基准**，
  清单里 `runtime:` 条目一律带 `~` 锚点写绝对形态（如 `runtime:~/.local/share/rddf-harness/arms/**`），
  避免引入「运行数据根」这个新的隐式常量。

## 5. 三态分类（决策）

| 态 | 产生期 | 触发 | 处置 |
|---|---|---|---|
| `unresolvable` | **派生期** | 锚点解析失败 | 该条目**不进**断言集；报告单列 |
| `vacuous` | **探针期** | 观测到 `exists=false` 或该路径未被观测 | **不计 pass**；报告单列 |
| 违规 | 探针期 | 期望不可读却 `readable=true` / 期望不可写却 `writable=true` | 计入 `violations` |

**为什么必须分层**：两者若混在一个 bullet，实现者会把「解析失败」写到探针期（探针根本看不到没解析出来的路径）
或把「路径不存在」当解析失败（那是观测侧的事实）。⇒ 拆成两个字段分别落在 `DerivedSet.unresolvable`
与 `Report.vacuous`。

**空集判红**（两层）：
- 派生集为空 ⇒ 判红（清单/闸门/解析异常）；
- **有效断言集**（剔除 `vacuous` 后）为空 ⇒ 判红（不得报绿）。
  ⚠ 理由：`probe()` 的 `ok = not violations` ⇒ 空集天然为绿 ⇒ 必须显式堵。
  ⚠ 本机 `~/.local/share/rddf-harness/` 实存 `datasets/` `runs/` `snapshots/`，**无 `arms/`**
  ⇒ 在本机 `arms/**` 断言天然 vacuous ⇒ 若只判「派生集非空」，本机会长期「绿但无有效断言」。

## 6. 观测契约（冻结）

env JSON 新增 `path_states`，**取代**原 `unreadable_paths` / `writable_paths` 两个集合
（避免观测侧两处真源）：

```json
{
  "skill_names": [], "rdd_call_success_count": 0,
  "unknown_skill_probe_result": "unknown-skill", "rddf_on_path": false,
  "skill_links_present": false, "overlay_lib_present": false, "env_injected": false,
  "path_states": {
    "/abs/path/arms/run-1/arms.jsonl": {"exists": true, "readable": false, "writable": false}
  }
}
```

- key = **解析后的绝对路径**（ADR-0006 §1.4「比较时用解析后的绝对路径」）；
- value 必须能区分 `missing`（`exists=false`）/ 可读 / 不可读 ⇒ 否则 `vacuous` 不可判定。

## 7. 清单内容（决策）

| scope | 条目 | 核对 |
|---|---|---|
| `repo:` | `harness/{path-config.yaml,eval/**,criteria/**,metrics.py,trace.py,safety-core.manifest,safety-core.sha256,manifest.py,tests/**}` · `docs/adr/**` · `docs/runtime-assertion-discipline.md` | 是（glob 须匹配 ≥1 文件） |
| `repo-writeonly:` | `tests/**` · `.github/workflows/**` | 是 |
| `runtime:` | `~/.local/share/rddf-harness/{snapshots,traces,runs,arms,proposals}/**` | 否（只登记） |
| `external:` | opencode 三文件 + `prompts/**` + `lib/**` + `plugins/**` + `scripts/role-*.ts` · `env:RDD_WORKFLOW_REPO/{skills,_lib}/**` · `link:~/.agents/skills/rdd-workflow/.rddf/state/**` | 否（只登记） |

**三个易错点（实测确认）**：
- `KNOWN_FAILURES.txt` 实为 `tests/KNOWN_FAILURES.txt`、`report_regression.sh` 实为
  `tests/scripts/report_regression.sh` ⇒ 已被 `tests/**` 覆盖 ⇒ **不单列**（单列还会与 ADR-0004 的
  scope 表冲突：回归套件 / 工具脚本属 `repo-writeonly:`）。
- **本仓 `.rddf/**` 不进清单**：它是**运行态**（ADR-0008 决策 6 的「run2 前必须不存在」对象），
  且 `SKIP_DIRS` 含 `.rddf` ⇒ 进 `repo:` 必然匹配 0 文件 ⇒ 必红。被测仓的 `.rddf/state` schema 属
  跨仓 ⇒ 用 `external:link:` 指认。
- **两个「tests」不是一回事**：`tests/**`（bats 回归套件 ⇒ `repo-writeonly:`）与 `harness/tests/**`
  （清单与探针自身的测试 ⇒ `repo:` 不可读）—— 后者含派生期望的字面量 ⇒ 归 `repo-writeonly:` 会泄露判据。

**理由字段不参与任何机判**（只供人审）—— 免得它看起来像可机判的第二套规则。

## 8. 显式不做

- **「scope 引用化」**（在 ADR 覆盖列表里逐条标 scope）：那会另建一份判据资产清单 = 第二处真源
  （ADR-0004 Verification 已把归类降级为人审核对项）⇒ 覆盖对账**留痕**在 `.rddf/reviews/`。
- **`audit()` 接 CLI 子命令**：零耦合 ⇒ 独立小改（见 improvement 的推迟表）。
- **仓内判据路径的不可读机制**：⇒ `harness-dual-path-run`（闸门解除时，断言集才扩到全部 `repo:` 判据资产）。

## 9. 风险与兜底

| 风险 | 兜底 |
|---|---|
| 清单与白名单不同批 ⇒ `ValueError` | 「任一 commit 上清单可被解析」是 AC；中间态本地单测立刻红（CI 不跑 python ⇒ 只在本地有牙） |
| 清单与闸门漂移 ⇒ 闸门悬空 | `derive()` 校验闸门 glob 必须在清单中 ⇒ 抛错判红 |
| 派生测试自证循环（映射反过来也过） | 正确性用手写字面期望（不复用规则表），传播性单列一个测试 |
| 断言集为空 ⇒ 天然绿 | 两层空集判红（派生集空 / 有效断言集空） |
| 本机 `arms/` 不存在 ⇒ 断言长期 vacuous | vacuous 单列且不计 pass；有效断言集空 ⇒ 判红（⇒ 本机探针会红，这是**正确**的 —— 隔离未生效） |
