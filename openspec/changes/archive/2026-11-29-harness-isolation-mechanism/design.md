# Design: harness-isolation-mechanism

> 配套 `proposal.md`（24 条验收标准）与 `.rddf/plans/harness-isolation-mechanism.md`（6 个 Task）。
> 只记技术决策与取舍；ADR-0006 的两档强度不改，机制路线已由用户 2026-11-28 裁定为**甲**
>（solver 独立 uid = 补足路径 (a) 的作用范围扩展，非新机制）。

## 1. 交付物的重心

**主交付物是三硬门的证据链，不是「机制能跑」。** 硬门 (i)(ii)(iii) 是 `harness-dual-path-run` 的**开工凭据**
（memo §3 的条件式结论）⇒ 本 change 的验收必须能逐条回答「这一门现在满足了吗、证据是什么」。

⚠ 因此**三组验收分开**：A 组（三硬门，唯一凭据）/ B 组（机制组件自身）/ C 组（闸门与守卫）/ D 组（不烧预算边界）。
⚠ 三硬门的状态表里**不得**出现 `datasets/`（它不是硬门的一部分 —— 属 known-gaps 第 13 条「覆盖需两步」的第二步）。

## 2. 四个关键取舍

| 决策 | 选中 | 被否方案与理由 |
|---|---|---|
| **采集器怎么保证不是假实现** | **采集子进程自报 `euid`**，测试断言 `≠ runner euid` | 只在 runner 身份下 `os.access` ⇒ 恒为「可读」⇒ 采集器永远不会说「不可读」⇒ 废物 |
| **`writable` 怎么判** | **真建/删临时条目** | `os.access(W_OK)` 在只读挂载 / ACL / 容器下会**假阳** |
| **preflight 的谓词从哪来** | **全部走 `masking.probe`**（只产事实） | 自写一份「按臂条件化」的谓词表 ⇒ **两份真源**（且 `masking` 已进安全核、被人审过） |
| **闸门放行怎么防静默失效** | `derive()` 新增 **`unreleased`** 输出（清单有、未被 released 选中） | 只加 `gate_specs` 条目：非闸门条目被 `derive()` **直接裁掉且不产生 `gate_misses`、不判红** ⇒ known-gaps #13 那类静默失效原样复发 |

## 3. 机制路线（裁定甲）的落地形态

| 要素 | 来源 | 说明 |
|---|---|---|
| **独立 uid** | §2 的「独立用户 / `chmod`」**原语换作用主体** | 落地形态可为 uid 号（`setpriv --reuid`）而非 passwd 账号 —— 对访问控制等价 |
| **受限 HOME** | **不在 §2 机制清单内** —— 来源是 memo (a) 对 solver 运行方式的描述 / §4 条款 6 的每 trial 环境构造 | ⚠ **「干净」≠「受限」**：§4 条款 6 的「新建 HOME」是干净断言的对象；「受限 HOME」是权限边界手段 ⇒ 不得互相替代 |
| **状态根权限位** | §2 的「评分目录权限位」泛化到**受保护目标路径** | 一次 `chmod` 覆盖状态根六条 `runtime:` 目录 |

⚠ **同 uid 下 `chmod` 对 `arms/` 完全无效**（solver 与 runner 同为 uid 1000 ⇒ 0700 目录照读）
⇒ 这是「必须独立 uid」的**技术必然性**，也是 memo 的 (a) 清单在非 root + 同 uid 环境下不充分的原因。

## 4. 覆盖需两步（不得只做其一）

① **清单条目**（`runtime:` 的 glob）② **闸门放行**（`released` 参数 + attestation 门）。

⚠ **「释放 = 纳入断言集」≠「已隔离」** —— 后者须机制端同时到位。
⚠ `vacuous` 的条目（本机缺 `traces/` `proposals/` `arms/`）**须单列、不得计 pass、不得计入「已覆盖」**。

## 5. 不烧预算的边界

- **stub solver** 驱动；`--solver` **无默认值**（缺 ⇒ exit 2，防默认回落到 `opencode`）；stub 必须是 `harness/` 下的 `.py`（进 AST 扫描）。
- **`--state-root` / `--out` 必须注入，默认 `tempfile.mkdtemp()`** —— 否则 `harness/run.py` 的 `DEFAULT_OUT` 会在**真实状态根**下造 `runs/<stamp>`（而 `runs/**` 本身是 `runtime:` 条目、也是探针要断言的对象）。
- trial manifest 的 `budget_usd == cost_usd_actual == 0`，runner **无** `--model` 透传。

## 6. 显式不做

- **不跑真模型、不实现 Δ 判定、不实现四元组 gate**（第 6 段后半）。
- **不自行转容器档** —— 失败 ⇒ 停在 Task 1 + 写 known-gaps + 起草 architect 裁定请求。
- **不改 ADR-0006 的两档强度**；**不改 §2 的机制清单**（裁定已认定为「作用范围扩展」）。
- **并发未覆盖**：trial 假定串行；并发共享 `arms/` / `datasets/` / 身份的重入未定义。
