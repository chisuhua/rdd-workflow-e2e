"""单测用的**临时根**（单一真源）。

⚠ 默认 `/tmp/opencode`（本机约定的 scratch 根）；**CI 与任何无此目录的环境里它不存在**
⇒ 本模块负责**创建**（`mkdir(parents=True, exist_ok=True)`，幂等）。
⇒ 可用环境变量 `HARNESS_TEST_TMP` 覆盖（CI / 沙箱 / 只读根）。

⚠ 测试代码**不得**再写死 `/tmp/opencode` 字面量 ⇒ 一律走 `tmp_root()`
（否则环境一换就直接炸在 `mkdtemp(dir=…)` 上）。
"""

from __future__ import annotations

import os
from pathlib import Path

#: 临时根（默认 `/tmp/opencode`；可由 `HARNESS_TEST_TMP` 覆盖）。
TMP_ROOT = Path(os.environ.get("HARNESS_TEST_TMP", "/tmp/opencode"))


def tmp_root() -> Path:
    """返回临时根并**确保其存在**（幂等）。"""
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    return TMP_ROOT
