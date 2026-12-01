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
