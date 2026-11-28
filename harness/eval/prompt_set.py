"""`prompt_version` 的哈希集合（ADR-0005 §3：相关 prompt 文件集合的哈希）。

**为什么任务 prompt 必须进这个集合**：否则「任务 prompt」不在复现口径里 ——
同一个 `prompt_version` 可能对应两份不同的任务描述 ⇒ 对照 run 不可复现。

口径：路径排序后拼接再哈希（与 `criteria_hash` 的 `_hash` 同族，但独立实现以免耦合）。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

#: 参与 `prompt_version` 的目录（相对仓库根）。
PROMPT_DIRS: tuple[str, ...] = (
    "harness/eval/prompts",        # 角色矩阵标记清单 + W0 副本
    "harness/criteria/task-prompts",  # 由 contract 渲染的任务 prompt
)


def files(root) -> list[Path]:
    """返回参与哈希的 prompt 文件（排序稳定；只取 .md / .yaml）。"""
    base = Path(root)
    out: list[Path] = []
    for rel in PROMPT_DIRS:
        target = base / rel
        if not target.is_dir():
            continue
        out.extend(p for p in sorted(target.rglob("*")) if p.is_file() and p.suffix in {".md", ".yaml"})
    return out


def prompt_version(root) -> str:
    base = Path(root)
    digest = hashlib.sha256()
    for path in files(base):
        digest.update(str(path.relative_to(base)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()
