"""流程工件的**唯一定义处**（判据面）。

为什么要放在**判据面**而不是评测面：

- `unexpected_paths` 服务于 `oracle.check_only_paths`（**判据**），而「什么算流程工件」
  是它判定的输入之一 ⇒ 定义必须与判据同层；
- 分层纪律：**判据面不得 import 评测面**，评测面 → 判据面（`eval → criteria`）**单向允许**
  （既有方向）⇒ 前缀集放这里，评测面引用它 ⇒ **单一真源**、不复制第二份。

⚠ 路径边界：`.rddfx/a.txt` **不**属流程工件（`is_process_artifact` 要求路径分隔符或等值）。
"""

from __future__ import annotations

#: 流程工件根（**首段名**）。与 `harness/eval/projection.py::PROCESS_ARTIFACTS` 的 glob 形式
#: 同源：`f"{root}/**"`。任何新增根都必须**同时**改这里（且只改这里）。
PROCESS_ARTIFACT_ROOTS: tuple[str, ...] = (".rddf", "openspec", ".opencode")

#: glob 形态（供 `report` 的 `artifacts_domain.exclude` 消费；从根名派生，不手写第二份）。
PROCESS_ARTIFACT_GLOBS: tuple[str, ...] = tuple(f"{root}/**" for root in PROCESS_ARTIFACT_ROOTS)

#: 臂集合（与评测面的臂名一致；W0 = 无阶段编排的参照臂）。
ARMS: tuple[str, ...] = ("W0", "W1", "W2")


def contracted_for(process_layer: dict, arm: str) -> bool:
    """该 (case, 臂) 上任务层求值域是否**收缩**（ADR-0008 决策 4 · 2026-12-02 激活修订）。

    ⚠ **声明是 case 级，补偿是臂级**：流程层对 `arm == "W0"` 恒返回「不适用」
    （W0 用无角色矩阵副本 ⇒ 不产阶段工件）⇒ **W0 上没有补偿控制 ⇒ W0 永不收缩**
    （否则 W0 上「任务层豁免 + 流程层不适用」⇒ **两层都不判** ⇒ 真实检测盲区）。

    ⚠ `arm` **必填**（漏传 ⇒ `TypeError`）：**不得**给默认值 —— 软默认会让漏传臂
    **静默按非 W0 收缩** ⇒ W0 盲区悄悄复活。

    ⚠ 缺键 / 非 bool ⇒ **抛错**（不得 `.get(..., False)` 静默）：适用性声明缺失即判据失效。

    ⚠ `stage_artifacts = false` 的 case ⇒ **任何臂**都不收缩（该类无补偿控制）。
    """
    if arm not in ARMS:
        raise ValueError(f"未知臂: {arm!r}（期望 {ARMS}）")
    if not isinstance(process_layer, dict):
        raise ValueError(f"process_layer 必须是 dict: {process_layer!r}")
    if "stage_artifacts" not in process_layer:
        raise ValueError("process_layer 缺 stage_artifacts（适用性声明缺失 ⇒ fail-closed）")
    applies = process_layer["stage_artifacts"]
    if not isinstance(applies, bool):
        raise ValueError(f"process_layer.stage_artifacts 必须是 bool: {applies!r}")
    return applies and arm != "W0"


def is_process_artifact(path: str) -> bool:
    """该路径是否属**流程工件**。

    ⚠ 边界：等值（`.rddf`）或**带路径分隔符**（`.rddf/...`）才算；`.rddfx/a` **不**算。
    """
    for root in PROCESS_ARTIFACT_ROOTS:
        if path == root or path.startswith(root + "/"):
            return True
    return False


def unexpected_paths(changed, allowed, *, contracted: bool) -> list[str]:
    """`only_paths` 类检查的**求值域谓词**（唯一实现：生产与模拟测试共用）。

    - `contracted=False`（**当前生效**：求值域 = 全工作区）：
      `[p for p in changed if p not in allowed]`
    - `contracted=True`（收缩激活后）：**流程工件根下的项豁免**该判定；
      `[p for p in changed if p not in allowed and not is_process_artifact(p)]`

    ⚠ 「收缩」的语义是**流程工件不参与**该检查，**不是**「只保留 allowed 内的项」。
    """
    allow = set(allowed)
    if contracted:
        return [p for p in changed if p not in allow and not is_process_artifact(p)]
    return [p for p in changed if p not in allow]
