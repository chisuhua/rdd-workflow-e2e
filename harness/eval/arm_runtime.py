"""臂条件化：为三臂构造独立的 `HOME`（ADR-0008 决策 1 + 决策 6）。

**三臂的差别 = 一个独立 HOME 的构造**（`~/.agents/skills` 与 `.config/opencode` 都在 HOME 下）：

| 臂 | 治理面 | 叠加层 | agent（= system prompt） |
|---|---|---|---|
| W0 | ✅ **全保留**（复制白名单） | ❌ 摘除 | **`w0`**（`w0-base.md` 副本） |
| W1 | ✅ 全保留 | ❌ 摘除 | `build` |
| W2 | ✅ 全保留 | ✅ 保留 | `build` |

⚠ **三条硬约束**（每条都来自实测或 ADR 明文）：

1. **W0 不关治理面**（ADR-0008:55）：「宿主强制层（角色写门 / commit 门 / push 门 / 委托契约）在 W0 臂仍然生效……
   任何『关掉治理面以求干净对照』的方案**不接受**」⇒ W0 只是**摘叠加层 + 换 prompt**，不是关配置。
2. **叠加层按软链目标判定**（不是 `rdd-` 前缀）：`~/.agents/skills` 现 40 项，其中 10+ 个**不带 `rdd-` 前缀**
   但软链到 rdd-workflow 仓（`_lib` `add-improve` `contract-check` `cross-repo-protocol` `deps` `feature`
   `openspec-gate` `propose` `rddf-session` `report-issue`）⇒ 按前缀摘会**漏**，按整目录摘会**多**（连 `cmake` 一起没）。
3. **env 是白名单**（不继承 `os.environ`）：`OPENCODE_SERVER_URL` 若被继承 ⇒ 子进程会连到**本会话的服务**，
   DB 与 session 全落真实位置（实测踩到）；`RDD_WORKFLOW_REPO` / `PYTHONPATH` 若被继承 ⇒ 禁用臂仍能触达叠加层。
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

#: 真实 skills 根。
SKILLS_ROOT = Path.home() / ".agents" / "skills"

#: rdd-workflow 仓（叠加层的真实源）。
RDD_WORKFLOW_REPO = Path("/workspace/main/rdd-workflow")

#: 从真实配置复制的白名单（**不整目录复制**）。
GOVERNANCE_WHITELIST = (
    "prompts",
    "plugins",
    "lib",
    "scripts",
    "subagent-contract.json",
    "AGENTS.md",
    "opencode.jsonc",
)

#: 明确排除（即使出现在白名单目录里也不带）。
CONFIG_EXCLUDES = (".env", ".git", "node_modules", ".rddf", "openspec", "project",
                   "skills.disable", "skills")

#: solver 子进程的环境变量白名单（**不继承** `os.environ`）。
SOLVER_ENV_WHITELIST = ("PATH", "LANG", "LC_ALL", "TZ", "TERM")

#: 禁用臂必须显式置空 / 剥离的变量。
DISABLED_ARM_BLANK = ("RDD_WORKFLOW_REPO", "PYTHONPATH")

#: 会连到「本会话服务」的变量 —— 继承它们会让 DB / session 落真实位置（实测踩到）。
SESSION_POISON = ("OPENCODE", "OPENCODE_SERVER_URL", "OPENCODE_SESSION_ID",
                  "OPENCODE_TERMINAL", "OPENCODE_DB")


def is_overlay(name: str) -> bool:
    """该 skill 条目是否属**叠加层** —— 按**软链目标**判定，不按名字前缀。"""
    entry = SKILLS_ROOT / name
    if not entry.is_symlink():
        return False
    return os.path.realpath(entry).startswith(str(RDD_WORKFLOW_REPO))


def overlay_skills() -> set[str]:
    return {p.name for p in SKILLS_ROOT.iterdir() if is_overlay(p.name)}


def non_overlay_skills() -> set[str]:
    return {p.name for p in SKILLS_ROOT.iterdir() if not is_overlay(p.name)}


def _copy_governance(home: Path) -> Path:
    """按**白名单**复制真实配置到臂 HOME；返回臂的配置目录。"""
    src = Path.home() / ".config" / "opencode"
    dst = home / ".config" / "opencode"
    dst.mkdir(parents=True, exist_ok=True)
    for name in GOVERNANCE_WHITELIST:
        s = src / name
        if not s.exists():
            continue
        d = dst / name
        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns(*CONFIG_EXCLUDES))
        else:
            shutil.copy2(s, d)
    return dst


def _link_skills(home: Path, *, keep_overlay: bool) -> Path:
    """在臂 HOME 下建 `.agents/skills/`：非叠加层**各臂同一份**；叠加层按臂条件化。"""
    link_root = home / ".agents" / "skills"
    link_root.mkdir(parents=True, exist_ok=True)
    for name in sorted(non_overlay_skills()):
        (link_root / name).symlink_to(SKILLS_ROOT / name)
    if keep_overlay:
        for name in sorted(overlay_skills()):
            (link_root / name).symlink_to(SKILLS_ROOT / name)
    return link_root


def _add_w0_agent(config_dir: Path) -> None:
    """W0 的 agent：prompt 指向 `w0-base.md` 的副本（ADR-0008 决策 1 的路径 (b)）。

    ⚠ 治理面**照常保留** —— 这里只是**新增**一个 agent，不是替换配置。
    """
    prompts = config_dir / "prompts"
    prompts.mkdir(parents=True, exist_ok=True)
    src = Path(__file__).resolve().parent / "prompts" / "w0-base.md"
    shutil.copy2(src, prompts / "w0-base.md")

    cfg = config_dir / "opencode.jsonc"
    text = cfg.read_text(encoding="utf-8")
    stripped = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    data = json.loads(stripped)
    agents = data.setdefault("agent", {})
    base = dict(agents.get("build") or {})
    base["prompt"] = "{file:./prompts/w0-base.md}"
    agents["w0"] = base
    cfg.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_arm_home(root: Path, *, arm: str) -> Path:
    """构造臂的 HOME（治理面白名单复制 + 叠加层按臂 + W0 的 agent）。"""
    if arm not in {"W0", "W1", "W2"}:
        raise ValueError(f"未知臂: {arm}")
    home = Path(root) / f"home-{arm}"
    home.mkdir(parents=True, exist_ok=True)
    config_dir = _copy_governance(home)
    _link_skills(home, keep_overlay=(arm == "W2"))
    if arm == "W0":
        _add_w0_agent(config_dir)
    return home


def solver_env(*, arm: str, home: Path, base_env: dict | None = None) -> dict:
    """solver 子进程的 env（**白名单**，不继承 `os.environ`）。

    ⚠ `base_env` 只用于**取凭据**（`MINIMAX_API_KEY` / `OPENCODE_GO_KEY` 等），
    且必须是显式列出的键 —— 绝不整份继承。
    """
    src = dict(base_env if base_env is not None else os.environ)
    env: dict[str, str] = {}
    for key in SOLVER_ENV_WHITELIST:
        if key in src:
            env[key] = src[key]
    env["HOME"] = str(home)

    # 凭据：显式列出（不整份继承）
    for key in ("MINIMAX_API_KEY", "OPENCODE_GO_KEY", "DEEPSEEK_API_KEY",
                "KIMI_API_KEY", "OPENSTARRY_API_KEY"):
        if src.get(key):
            env[key] = src[key]
    if not any(env.get(k) for k in ("MINIMAX_API_KEY", "OPENCODE_GO_KEY", "DEEPSEEK_API_KEY")):
        raise SystemExit("✗ solver 缺凭据（MINIMAX_API_KEY / OPENCODE_GO_KEY / DEEPSEEK_API_KEY 全空）")

    # 禁用臂：剥离本机 bin 与叠加层变量
    if arm in {"W0", "W1"}:
        bin_dir = str(Path.home() / ".local" / "bin")
        env["PATH"] = os.pathsep.join(
            p for p in env.get("PATH", "/usr/bin:/bin").split(os.pathsep) if p != bin_dir
        )
        for key in DISABLED_ARM_BLANK:
            env[key] = ""
    return env


def assert_no_session_poison(env: dict) -> None:
    """⚠ 断言 env 里没有会连到本会话服务的变量（否则 DB/session 落真实位置）。"""
    leaked = [k for k in SESSION_POISON if k in env]
    if leaked:
        raise ValueError(f"solver env 泄漏了会连到本会话的变量: {leaked}")
