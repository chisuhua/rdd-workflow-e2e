"""安全核清单（ADR-0004 决策 4）的读取与「glob ↔ 实际布局」核对。

为什么必须有这一步：清单里的 glob 若与仓库实际布局不一致，安全核会**漏掉**它本该
覆盖的文件。已发现的真实缺陷：ADR-0004 原文写 `harness/metrics/**`，而指标定义是
单文件 `harness/metrics.py` ⇒ 该 glob 匹配不到 ⇒ 核对不通过即判红。

清单条目有四种 scope（ADR-0004 决策 4 / ADR-0006 §1.4 派生表）：
- `repo:` —— 本仓**判据资产**：不可读 + 不可写；glob 必须匹配到 ≥1 个真实文件，否则判红。
- `repo-writeonly:` —— 本仓**非判据**文件（回归套件 / 工具脚本 / CI 配置 / 已知失败基线）：
  可读 + 不可写；glob 同样必须匹配到 ≥1 个真实文件。
- `external:` —— 跨仓载体（`~/.config/opencode/**`、`rdd-workflow/**`）：只登记不校验
  （本仓没有那些文件，校验由跨仓 gate 负责）；不主动遮蔽 + 不可写。
- `runtime:` —— 运行数据与隔离路径（臂索引等）：不可读 + 不可写；只登记不校验。

⚠ scope 的**集合**在本模块是唯一真源（`SCOPE_WHITELIST`）；清单头部注释也声明了
一遍 —— 单测断言两者相等（否则注释会变成第三处定义）。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

#: manifest scope 白名单（**恰四值**）—— ADR-0004 决策 4 / ADR-0006 §1.4 派生表。
SCOPE_WHITELIST = frozenset({"repo", "repo-writeonly", "external", "runtime"})

#: 需要做 glob↔布局核对的 scope（其余 scope 只登记不核对，ADR-0004 决策 4）。
CHECKED_SCOPES = frozenset({"repo", "repo-writeonly"})

SKIP_DIRS = {
    ".git", "__pycache__", ".rddf", ".tmp-cg", ".tmp-ibs", ".tmp-l2",
    ".tmp-oig", ".tmp-oig-fixtures", ".tmp-pg", ".tmp-pt1", ".tmp-rt", ".tmp-sc",
}


@dataclass
class Entry:
    scope: str
    glob: str
    reason: str
    matched_paths: list[Path] = field(default_factory=list)


@dataclass
class Report:
    entries: list[Entry] = field(default_factory=list)
    manifest_sha256: str = ""
    recorded_sha256: str = ""

    @property
    def unmatched(self) -> list[str]:
        """已核对却匹配 0 个文件的 glob（安全核漏覆盖 ⇒ 判红）。"""
        return [
            e.glob
            for e in self.entries
            if e.scope in CHECKED_SCOPES and not e.matched_paths
        ]

    @property
    def ok(self) -> bool:
        """**布局**完整性：没有未匹配的 glob。

        ⚠ 不含 sha256 一致性（那是**内容**完整性，由清单旁挂的哈希单独判）。
        """
        return not self.unmatched


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


_SCOPE_HEADER_RE = re.compile(r"scope=([a-z-]+)")


def manifest_scope_set(text: str) -> set[str]:
    """从清单**头部注释块**抽出它声明的 scope 集合。

    头部注释是清单对「我有哪些 scope」的声明位。单测断言它 == `SCOPE_WHITELIST`
    ⇒ 注释与代码不会各说各话（否则注释就是第三处定义）。
    """
    found: set[str] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            break
        found.update(_SCOPE_HEADER_RE.findall(stripped))
    return found


def parse_manifest(text: str) -> list[Entry]:
    entries: list[Entry] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise ValueError(f"第 {lineno} 行格式非法（需要 <scope>:<glob> <理由>）: {raw!r}")
        target = parts[0]
        scope, _, glob = target.partition(":")
        if scope not in SCOPE_WHITELIST or not glob:
            raise ValueError(f"第 {lineno} 行 scope 非法: {target!r}")
        entries.append(Entry(scope=scope, glob=glob, reason=parts[1].strip()))
    return entries


def _skip(path: Path, root: Path) -> bool:
    """按**相对 root 的路径**判定是否跳过。

    判定必须相对 root：worktree 会落在 `.rddf/wt/<name>/` 下，用绝对路径的 parts 判定
    会把整个仓库都当成「跳过目录」⇒ 所有 glob 都匹配不到（真实踩过的坑）。
    """
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return True
    return any(part in SKIP_DIRS for part in parts)


def _match(root: Path, pattern: str) -> list[Path]:
    """把 glob 匹配到真实路径。

    `**` 语义：`x/**` 展开为「该目录下任意深度」；`dir/**/name` 展开为「该目录下任意深度
    的 name」；其余按 fnmatch 逐文件比对。
    """
    if pattern.endswith("/**"):
        base = root / pattern[:-3]
        if not base.exists():
            return []
        return [p for p in base.rglob("*") if p.is_file() and not _skip(p, root)]
    if "**/" in pattern:
        head, _, tail = pattern.partition("**/")
        base = root / head
        if not base.exists():
            return []
        return [p for p in base.rglob(tail) if p.is_file() and not _skip(p, root)]
    candidate = root / pattern
    if candidate.is_file():
        return [candidate]
    if candidate.is_dir():
        return [p for p in candidate.rglob("*") if p.is_file() and not _skip(p, root)]
    return [p for p in root.rglob(pattern) if p.is_file() and not _skip(p, root)]


def audit(root: Path, manifest_path: Path) -> Report:
    report = Report()
    report.manifest_sha256 = sha256_file(manifest_path)
    sidecar = manifest_path.with_name(manifest_path.stem + ".sha256")
    if sidecar.is_file():
        report.recorded_sha256 = sidecar.read_text(encoding="utf-8").split()[0].strip()
    for entry in parse_manifest(manifest_path.read_text(encoding="utf-8")):
        if entry.scope in CHECKED_SCOPES:
            entry.matched_paths = _match(root, entry.glob)
        report.entries.append(entry)
    return report
