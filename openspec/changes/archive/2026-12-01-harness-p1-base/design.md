# 设计说明 —— `harness-p1-base`

> 规范来源 = ADR-0008 决策 4「P1 再审计的触发与范围」（2026-12-01 再修订 ⑤）
> + 「本 ADR 新增义务的落地状态」行 ③。**本 change 不改 ADR 决策**；
> 若实现与 ADR 冲突 ⇒ `design_drift` 交回 architect。
> 拆案依据 = `openspec/changes/archive/2026-12-01-harness-stage-artifact-case/proposal.md:36`。

## 1. 做什么 / 不做什么

**做**（P1 触发判定的**机械化**）：

- `<base>` 的**唯一**口径 = `merge-base origin/master HEAD`，**自算**、**不可注入**；
- base 不可解析 ⇒ **fail-closed**（退出码 2，绝不落到「未触发」）；
- `--paths` 保留但**降为调试入口**（输出显式标注）；
- 触发清单补齐 ADR 明文的**六项**。

**不做**：收缩激活；P1 义务本体（变红重跑 / 100% 再审计 / 分母重算）；判据语义；
报告 schema 与版本位；#22 的哈希方案；**扩触发清单**（含机制自身）。

## 2. 口径与失败模式

### 2.1 为什么 `<base>` 必须自算

ADR 元数据行一般原则①：**任何可由实施者自行声明即满足的门槛，不得作为闸门**。
`--paths` 入口把「区间」完全交给人 ⇒ 实施者可以：

| 绕过手法 | 后果 |
|---|---|
| 漏列判据文件 | 区间为空 ⇒ 不触发 ⇒ P1 义务凭空消失 |
| 喂「无关」路径集 | 同上（且看起来是「跑过工具」） |
| 喂一个**晚于**判据改动的 base | 同上（ADR 已点名） |

⇒ 义务入口必须由**仓库事实**（git 历史）自算。

### 2.2 为什么只用 `merge-base origin/master HEAD`

- `merge-base` 取**分叉点** ⇒ 区间 = 「本仓自上次与上游同步以来的全部改动」；
- 只用 `origin/master` ⇒ **不接受**「change 记录里的快照」⇒ 实施者挑不了 base；
- 不接受 `HEAD~N` / 人喂 SHA ⇒ 同上。

⚠ **代价（如实登记）**：`<base>` 依赖 `origin/master` 存在且可达：

| 环境 | 行为 |
|---|---|
| 正常开发仓（有 origin/master） | 自算成功 |
| 无远端的检出 / 浅克隆无 `origin/master` | **fail-closed**（退出码 2）⇒ 触发判定**不可得** |
| 本仓 master 已推 4 个提交（ahead） | `merge-base` = 上次同步点 ⇒ 区间含全部未推提交（正确） |

⇒ fail-closed 是**有意的**：宁可「触发判定不可得」也不可「看起来判过了」。

### 2.3 两种模式与输出契约

| 模式 | 入口 | 输出 | 效力 |
|---|---|---|---|
| **义务** | `p1-trigger`（无参）/ `--base` | `mode: base` + `base: <sha>` + `interval_paths: N` + 命中路径 + `TRIGGERED` / `NOT TRIGGERED` | **是** P1 义务的判定依据 |
| **调试** | `--paths a,b` | `mode: paths` + 「不作义务判定」警告 + 命中路径 + 判定 | **否**（只作调试/复算） |

⚠ **默认 = 义务模式**（不给参数即自算）⇒ 忘记传参不会静默降级成「什么都没查」。
⚠ `--base` 与 `--paths` 互斥（同时给 ⇒ 用法错 ⇒ 退出码 2）⇒ 两种模式不会混在一句话里。

### 2.4 失败模式的处置（逐条）

| 失败 | 处置 | 依据 |
|---|---|---|
| `origin/master` 不存在 / merge-base 失败 | `BaseResolutionError` ⇒ CLI 退出码 2 | fail-closed |
| 区间为空（HEAD == base） | `NOT TRIGGERED`（真实事实：确实没有新提交） | — |
| 区间只含无关文件 | `NOT TRIGGERED`（不因「HEAD 移动」假红） | 替代判据② 的收窄口径 |
| 判据文件被 commit 后又 revert | **仍 `TRIGGERED`**（提交历史 ∪ 净差分） | 收窄口径行 |
| git 不可用 | `OSError` ⇒ 退出码 2 | 同 fail-closed |

## 3. 单一真源与分层

- `<base>` 口径**只**在 `commit_paths.resolve_p1_base` 一处；CLI 只调它 ⇒ 不引第二套定义。
- 触发清单**只**在 `commit_paths.P1_TRIGGER_PREFIXES` 一处；CLI 只调 `p1_trigger_hits`。
- 本 change **不改** `harness/criteria/**` ⇒ 判据面与评测面的分层不变（eval → criteria 单向）。

## 4. 残余风险登记

| # | 风险 | 处置 |
|---|---|---|
| R1 | **P1 机制自身**（`commit_paths.py` / `cli.py`）不在触发清单 ⇒ 改机制本身不触发 P1 | 登记 known-gaps #22 开放项；**不在本 change 擅自扩清单**（清单是 ADR 决策 4 明文列举的六项）⇒ AC-13 |
| R2 | 无远端的检出 ⇒ 触发判定不可得 | fail-closed（退出码 2）；调用方须显式处理，不得按「未触发」放行 |
| R3 | 触发清单用**前缀**匹配（`harness/eval/cases.py` 也会匹配 `harness/eval/cases.py.bak`） | 保守方向（**过触发**而非漏触发），与 ADR「刻意粗糙（保守方向）」一致 ⇒ 本 change 不改匹配语义 |
