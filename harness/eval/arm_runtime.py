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

**`OPENCODE_DB` 指向哪个 DB，那个 DB 就是 session 落点**（2026-11-28 实测 + ADR-0009）：
真实 DB ⇒ 成本可读但**无隔离**；trial DB（状态根 `db/<run_id>/`）⇒ **真隔离**，成本需注入
`credential` 行才可读（实测 0.0 → 7.9302e-05）。
⚠ 真正会毒化的是 `OPENCODE_SERVER_URL` / `OPENCODE_SESSION_ID` / `OPENCODE_TERMINAL`（会连到本会话的服务）。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

#: 真实 skills 根。
SKILLS_ROOT = Path.home() / ".agents" / "skills"

#: rdd-workflow 仓（叠加层的真实源）。
#: ⚠ **可由环境变量覆盖**（默认不变）：CI 里 rdd-workflow 装在**临时克隆路径**
#: （`install_testbed.sh --clone` ⇒ `/tmp/rdd-workflow-*`）⇒ 写死本机路径会让
#: 叠加层判定（`is_overlay`）**全部失效**（软链目标不在仓根下）⇒ 遮蔽断言假红。
#: ⇒ 取值口径与 bats 工作流一致：`RDD_WORKFLOW_REPO=$(readlink -f ~/.agents/skills/rdd-workflow)`。
#: ⚠ **默认值逐字不变** ⇒ 本机行为零变化（未设该变量时）。
RDD_WORKFLOW_REPO = Path(os.environ.get("RDD_WORKFLOW_REPO", "/workspace/main/rdd-workflow"))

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

#: ⚠ **插件级排除**：`model-fallback.ts` 在**三臂都摘掉**（不是只摘两臂）。
#:
#: 为什么必须摘（ADR-0008 决策 5 + improvement §D）：该插件的 chain 首选
#: `commandcode/deepseek/deepseek-v4.1-flash`，`maxSameModelRetries: 2` ⇒ provider 一报错就
#: **静默切模型** ⇒ 破坏「三臂同一模型」。⚠ 而**只靠 agent 映射并不能关掉它**：
#: `lib/model-fallback-core.ts::DEFAULT_FALLBACKS` 只登记了 `build` 一条链 ⇒ `build` 臂
#: （W1/W2）**能**切、`w0` 臂（W0）**不能**切 ⇒ **臂间待遇不对称**（provider 故障时
#: W1/W2 换模型继续跑、W0 直接失败 ⇒ 差异来自工具链而非任务质量）。
#: ⇒ 三臂一律**不装**该插件 ⇒ 待遇一致 + 不可能静默切模型。
#: ⚠ 它**不属**「宿主强制层」（角色写门 / commit 门 / push 门 / 委派契约）⇒ 摘掉不违反
#: ADR-0008:55 的「W0 仍保留宿主强制层」。
PLUGIN_EXCLUDES = ("model-fallback.ts",)

#: solver 子进程的环境变量白名单（**不继承** `os.environ`）。
SOLVER_ENV_WHITELIST = ("PATH", "LANG", "LC_ALL", "TZ", "TERM")

#: 禁用臂必须显式置空 / 剥离的变量。
DISABLED_ARM_BLANK = ("RDD_WORKFLOW_REPO", "PYTHONPATH")

#: 会连到「本会话服务」的变量 —— 继承它们会让子进程用**本会话的**配置与服务（实测踩到）。
#: ⚠ `OPENCODE_DB` **不在**此列：它指向哪个 DB，session 就落哪个 DB（ADR-0009 决策 2）。
SESSION_POISON = ("OPENCODE", "OPENCODE_SERVER_URL", "OPENCODE_SESSION_ID",
                  "OPENCODE_TERMINAL")

#: 每个臂 HOME 的 service 端口基址（臂 i 用 base+i）。⚠ 默认端口 49375 被本会话的服务占用 ⇒ 必须错开。
SERVICE_PORT_BASE = 51310


def is_overlay_in(home: Path, name: str) -> bool:
    """**指定 HOME** 下该 skill 条目是否为**可用的**叠加层条目。

    ⚠ **锚点可注入**（2026-11-29）：观测侧要判的是**臂 HOME** 下的条目，而
    `SKILLS_ROOT` 是模块级常量（锚**真实** `~/.agents/skills`）⇒ 臂 HOME 独有的
    条目名在真实根里不存在 ⇒ 用 `is_overlay` 会漏判（假绿面换位）。
    ⇒ 构造侧（`_link_skills` 从真实根选条目）继续用锚真实根的 `is_overlay`。

    ⚠ 判定用 `Path.is_relative_to` 而**不是** `str.startswith`：`RDD_WORKFLOW_REPO`
    是 `/workspace/main/rdd-workflow`，而本仓工作区是 `/workspace/main/rdd-workflow-e2e`
    ⇒ `startswith` 会把后者误判为在 repo 下。

    ⚠ 悬空软链（目标不存在）**不算**叠加层：它不可调用 ⇒ 对禁用臂不构成泄漏
    （判红是假红）。
    """
    entry = Path(home) / ".agents" / "skills" / name
    if not entry.is_symlink():
        return False
    if not entry.exists():          # 悬空 ⇒ 不可用
        return False
    return Path(entry).resolve().is_relative_to(RDD_WORKFLOW_REPO)


def overlay_names_in(home: Path) -> set[str]:
    """**指定 HOME** 下全部叠加层条目名（空集 = 该根下没有叠加层）。"""
    root = Path(home) / ".agents" / "skills"
    if not root.is_dir():
        return set()
    return {p.name for p in root.iterdir() if is_overlay_in(home, p.name)}


def is_overlay(name: str) -> bool:
    """该 skill 条目是否属**叠加层** —— 按**软链目标**判定，不按名字前缀。

    ⚠ 锚点是**真实** `~/.agents/skills`（`SKILLS_ROOT`）：本函数服务于**构造侧**
    （`_link_skills` 从真实根选条目）⇒ 锚真实根是对的。观测侧请用
    `is_overlay_in(home, name)`。

    ⚠ `home` 是 **HOME 根**（其下有 `.agents/skills/`）⇒ 这里传 `Path.home()`，
    **不是** `SKILLS_ROOT`（那已经是 skills 根，会拼成 `.agents/skills/.agents/skills/…`）。
    """
    return is_overlay_in(Path.home(), name)


def overlay_skills() -> set[str]:
    return {p.name for p in SKILLS_ROOT.iterdir() if is_overlay(p.name)}


def non_overlay_skills() -> set[str]:
    return {p.name for p in SKILLS_ROOT.iterdir() if not is_overlay(p.name)}


def _copy_governance(home: Path) -> Path:
    """按**白名单**复制真实配置到臂 HOME；返回臂的配置目录。

    ⚠ **插件级排除**：`PLUGIN_EXCLUDES`（当前 = `model-fallback.ts`）在**三臂都摘掉**
    ⇒ ① 不会静默切模型（ADR-0008 决策 5）；② 三臂**待遇一致**（只靠 agent 映射关不掉它 ——
    `DEFAULT_FALLBACKS` 只登记了 `build` 一条链 ⇒ `w0` 臂本来就没有链可切 ⇒ 不对称）。
    """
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
                            ignore=shutil.ignore_patterns(*CONFIG_EXCLUDES, *PLUGIN_EXCLUDES))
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


def solver_env(*, arm: str, home: Path, base_env: dict | None = None,
               db_path: Path | None = None) -> dict:
    """solver 子进程的 env（**白名单**，不继承 `os.environ`）。

    ⚠ `base_env` 只用于**取凭据**（`MINIMAX_API_KEY` / `OPENCODE_GO_KEY` 等），
    且必须是显式列出的键 —— 绝不整份继承。

    ⚠ `db_path` 给了就**显式**写入 `OPENCODE_DB`：session 落该 DB（trial DB ⇒ 真隔离；
    成本需注入 `credential` 行才可读 —— ADR-0009 决策 2/3）。
    """
    src = dict(base_env if base_env is not None else os.environ)
    env: dict[str, str] = {}
    for key in SOLVER_ENV_WHITELIST:
        if key in src:
            env[key] = src[key]
    env["HOME"] = str(home)
    if db_path is not None:
        env["OPENCODE_DB"] = str(db_path)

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
    else:
        # 启用臂 = 叠加层的**声明环境**（`masking.py` 的启用臂断言要求这两项在场）
        env.setdefault("RDD_WORKFLOW_REPO", str(RDD_WORKFLOW_REPO))
        env.setdefault("PYTHONPATH", str(RDD_WORKFLOW_REPO))
    return env


def service_env(*, home: Path, base_env: dict | None = None, db_path: Path | None = None) -> dict:
    """管臂 service 用的 env（**不需要凭据** —— `service set/stop` 不调模型）。"""
    src = dict(base_env if base_env is not None else os.environ)
    env = {k: src[k] for k in SOLVER_ENV_WHITELIST if k in src}
    env["HOME"] = str(home)
    if db_path is not None:
        env["OPENCODE_DB"] = str(db_path)
    return env


def configure_service_port(home: Path, port: int, *, base_env: dict | None = None,
                           db_path: Path | None = None, runner=None) -> None:
    """把该臂 HOME 的 service 端口固定下来（否则三臂都抢默认 49375）。

    ⚠ 实测：`opencode run` 会**自动**为该 HOME 拉起一个 service；端口来自该 HOME 的
    service 配置 ⇒ 先 `service set port`，再跑。
    """
    runner = runner or subprocess.run
    env = service_env(home=home, base_env=base_env, db_path=db_path)
    proc = runner(["opencode", "service", "set", "port", str(port)],
                  env=env, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"设置臂 service 端口失败（{home}, :{port}）: {proc.stderr.strip()}")


def start_service(home: Path, *, base_env: dict | None = None,
                  db_path: Path | None = None, runner=None) -> None:
    """为该臂 HOME 起一个**常驻 daemon**（`opencode service start`）。

    ⚠ 实测（2026-11-28）：**成本只有在「run 连到常驻 daemon」时才被写入** ——
    `--standalone` 的私有 server 与「无 daemon 时自起的进程内 server」都写 `cost = 0`；
    显式 `service start` 后 run 连上去 ⇒ `session_v2.cost` 有值（8.71e-5 … 1.42e-4）。
    """
    runner = runner or subprocess.run
    env = service_env(home=home, base_env=base_env, db_path=db_path)
    proc = runner(["opencode", "service", "start"], env=env,
                  capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"启动臂 service 失败（{home}）: {proc.stderr.strip()}")


def stop_service(home: Path, *, base_env: dict | None = None,
                 db_path: Path | None = None, runner=None,
                 port: int | None = None, port_open_check=None,
                 release_timeout_s: float = 30.0) -> None:
    """停掉该臂 HOME 的 service。⚠ **失败即致命**（ADR-0009 决策 1/5）。

    ⚠ 旧实现吞掉一切异常（`except (OSError, SubprocessError): pass`）⇒ 调用方无法知道
    daemon 是否真的停了 ⇒ 删 DB 会被它重建（WAL 复活）⇒ 凭据仍可读。
    ⚠ 给了 `port` ⇒ 额外校验端口**确实不再监听**（stop 返回 0 不等于进程已退）。
    """
    runner = runner or subprocess.run
    env = service_env(home=home, base_env=base_env, db_path=db_path)
    try:
        proc = runner(["opencode", "service", "stop"], env=env, capture_output=True,
                      text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"停止臂 service 失败（{home}）: {exc}") from exc
    if proc.returncode != 0:
        raise RuntimeError(
            f"停止臂 service 失败（{home}）: rc={proc.returncode} "
            f"{(proc.stderr or '').strip()}")
    if port is None:
        return
    check = port_open_check or _port_open
    deadline = time.monotonic() + release_timeout_s
    while time.monotonic() < deadline:
        if not check(port):
            return
        time.sleep(0.2)
    raise RuntimeError(f"臂 service 端口 :{port} 仍在监听 ⇒ 未真正停止（{home}）")


def _port_open(port: int) -> bool:
    """端口是否仍在监听（stop 后校验用）。"""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", int(port))) == 0


def assert_no_session_poison(env: dict) -> None:
    """⚠ 断言 env 里没有会连到本会话服务的变量（否则 DB/session 落真实位置）。"""
    leaked = [k for k in SESSION_POISON if k in env]
    if leaked:
        raise ValueError(f"solver env 泄漏了会连到本会话的变量: {leaked}")
