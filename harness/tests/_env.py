"""单测用的**自足 solver env**（凭据不依赖本机）。

⚠ `arm_runtime.solver_env` 在**凭据全空**时抛 `SystemExit` ⇒ 若单测靠环境里的
真实凭据（`~/.config/opencode/.env` 或 shell 变量），则 **CI（无凭据）不是「一条红」，
而是整个测试进程退出**（`SystemExit` 不被 unittest 捕获）⇒ 回归网在 CI 上直接**全灭**。

⇒ 单测一律传**哑值**凭据：凭据在此只作「非空」检查用（真跑的凭据由真跑提供）。
"""

from __future__ import annotations

import os

#: `solver_env` 白名单里、且与本机无关的键（默认值兜底 ⇒ 换环境也不炸）。
_BASELINE = {
    "PATH": "/usr/bin:/bin",
    "LANG": "C.UTF-8",
    "LC_ALL": "",
    "TZ": "UTC",
    "TERM": "dumb",
}


def dummy_base_env() -> dict:
    """自足的 `base_env`：白名单键 + **哑值**凭据（**不依赖**本机环境/密钥）。"""
    env = {key: os.environ.get(key, default) for key, default in _BASELINE.items()}
    env["MINIMAX_API_KEY"] = "unit-test-dummy-key"
    return env
