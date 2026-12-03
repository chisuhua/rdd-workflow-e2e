"""ADR-0005 §3 的**双哈希**与基线 gate。

两个哈希**分开**（混成一个会让「回滚三元组」退化成两项）：

- `criteria_version` = **oracle 集 + 判据实现**的内容哈希（每个 case 的 `oracle` 块，含 check `id`；
  **外加** `harness/criteria/*.py` 与 `stage_gate_map.json` —— known-gaps #22：改判据实现
  一字节也必须跳版本，否则「判据改了但基线仍绿」）；
- `taskset_version` = **用例 + fixture 集**的内容哈希（`id` / `fixture` / `contract` /
  `task_statement` / `tier` / `mutations`，**不含** `oracle`）。

口径（ADR-0005 §3）：**排序后拼接再哈希**（路径/名字排序 → 逐个 update → sha256）。

**基线 gate**：`baseline.json` 存基线双哈希 + 上次重跑记录（每条 mutation 的实际红集）；
当前指纹 ≠ 基线 ⇒ 判红 —— 除非基线已随重跑更新。**基线更新属人审动作**
（文件在 `harness/criteria/**` ⇒ 已在安全核 manifest 覆盖内）。
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

CRITERIA_KEYS: tuple[str, ...] = ("oracle",)
TASKSET_KEYS: tuple[str, ...] = ("id", "fixture", "contract", "task_statement", "tier", "mutations",
                                 "process_layer", "stage_artifact_paths")

#: 基线 `rerun` 段的**必填字段集**（AC-21）—— 变红重跑的**可复算等价物**：
#: 有了它，「先改基线后补审计/重跑」会因计数或红集不符直接红。
RERUN_FIELDS: tuple[str, ...] = ("mutations", "red_match_rate", "check_mutation_coverage")

#: 基线 `eval_domain` 段的**必填字段集**（激活的人审闸门；ADR-0008 决策 4「激活的跨边界不可比」）。
#: ⚠ `mode` = 求值域口径（`full` = 未收缩 / `contracted` = 已按 (case, 臂) 作用域收缩）。
EVAL_DOMAIN_FIELDS: tuple[str, ...] = ("mode", "review_ref", "activated_at")

#: `eval_domain.mode` 的合法取值。
EVAL_DOMAIN_MODES: tuple[str, ...] = ("full", "contracted")

#: 判据 case 目录的**默认位置**（`harness/criteria/cases`）。
DEFAULT_CASES: Path = Path(__file__).resolve().parents[1] / "criteria" / "cases"

#: **判据实现文件**的收集规则（known-gaps #22）—— `criteria_version` 除了 case JSON 的
#: `oracle` 块，还要覆盖**判据实现本身**（否则改 `.py` 一字节不会跳版本 ⇒ 判据改了但
#: 基线仍绿 ⇒ 变更不可见）。
#:
#: ⚠ **排除 `baseline.json`**（**自引用**：它存的就是 `criteria_version` 本身 ⇒ 纳入即悖论）。
#: ⚠ 收集键用**文件名**（不是绝对路径）⇒ 哈希**与机器无关**（换台机器重算得同一值）。
IMPL_SUFFIXES: tuple[str, ...] = (".py",)
IMPL_EXCLUDE: tuple[str, ...] = ("baseline.json",)
IMPL_EXTRA_FILES: tuple[str, ...] = ("stage_gate_map.json",)

#: `eval_domain` 的**缺省值**（未激活时；`write_baseline` 必写 ⇒ 否则下一次写基线
#: 产出的文件过不了自己的校验）。
EVAL_DOMAIN_DEFAULT: dict = {"mode": "full", "review_ref": None, "activated_at": None}


def _hash(pairs: list[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for name, payload in sorted(pairs):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(payload.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _impl_files(criteria_dir: Path) -> list[Path]:
    """判据**实现文件**集（`harness/criteria/` 下的 `.py` + `stage_gate_map.json`）。

    ⚠ **排除** `baseline.json`（自引用）与**子目录**（`cases/` / `task-prompts/` /
    `__pycache__/` —— case JSON 由 `_collect` 覆盖，prompt 产物属 `prompt_version` 口径）。
    """
    out: list[Path] = []
    for path in sorted(criteria_dir.glob("*")):
        if not path.is_file() or path.name in IMPL_EXCLUDE:
            continue
        if path.suffix in IMPL_SUFFIXES or path.name in IMPL_EXTRA_FILES:
            out.append(path)
    return out


def _collect(cases_dir: Path, keys: tuple[str, ...],
             impl_paths: list[Path] | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for path in sorted(cases_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        subset = {key: data.get(key) for key in keys}
        out.append((path.stem, json.dumps(subset, ensure_ascii=False, sort_keys=True)))
    for path in (impl_paths or []):
        out.append((f"impl:{path.name}", path.read_text(encoding="utf-8")))
    return out


def criteria_version(cases_dir, *, impl_paths=None) -> str:
    """**oracle 集 + 判据实现**的内容哈希（known-gaps #22）。

    ⚠ 收集口径 = case JSON 的 `oracle` 块（`CRITERIA_KEYS`）**+ 判据实现文件**。
    ⚠ `impl_paths=None` ⇒ 从 `cases_dir.parent` **派生**（= `harness/criteria/`）
    ⇒ 判据实现集与用例集**同根、单一真源**；显式给出 ⇒ 用给定文件集（测试用）。
    ⚠ 口径变更 ⇒ **跨该变更点的 `criteria_version` 不可比**（ADR-0008 决策 4 同类适用）。
    """
    base = Path(cases_dir)
    files = list(impl_paths) if impl_paths is not None else _impl_files(base.parent)
    return _hash(_collect(base, CRITERIA_KEYS, files))


def taskset_version(cases_dir) -> str:
    """**用例 + fixture 集**的内容哈希。

    ⚠ **不含**判据实现文件（`oracle` 块归 `criteria_version`）⇒ 改判据实现不动 taskset。
    """
    return _hash(_collect(Path(cases_dir), TASKSET_KEYS))


def oracle_sha(case_path) -> str:
    """单个 case 的 `oracle` 块哈希（审计记录用它锚定「审计的是哪一版 oracle」）。"""
    data = json.loads(Path(case_path).read_text(encoding="utf-8"))
    payload = json.dumps(data.get("oracle"), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def rerun_snapshot(cases_dir=None) -> dict:
    """变红重跑的**可复算快照**（AC-21）：`{mutations, red_match_rate, check_mutation_coverage}`。

    ⚠ 这是**现场重算**（真跑每条 mutation 并比对红集），不是抄基线里的旧值 ⇒
    「基线说 1.0 但现在跑出 0.9」会当场暴露。
    """
    from harness.eval import cases  # 局部导入：避免评测面模块级互相依赖
    report = cases.mutation_report(cases_dir)
    return {field: report[field] for field in RERUN_FIELDS}


def write_baseline(cases_dir, path, *, rerun: dict | None = None,
                  eval_domain: dict | None = None) -> Path:
    """写基线（双哈希 + 重跑记录 + 激活口径）；**临时文件 + 原子替换**，并发安全。

    ⚠ `rerun` 缺省 = **现场重算**的 `rerun_snapshot()`（AC-21）⇒ 基线里的重跑记录
    永远与当前判据自洽；显式传入时必须含全部 `RERUN_FIELDS`（否则 `ValueError`）。
    ⚠ `eval_domain` **必写**（缺省 = `EVAL_DOMAIN_DEFAULT`）—— 否则下一次写基线
    产出的文件**过不了自己的校验**（`check_baseline` 要求三字段齐备）。
    """
    snapshot = rerun_snapshot(cases_dir) if rerun is None else dict(rerun)
    record = snapshot
    missing = [field for field in RERUN_FIELDS if field not in record]
    if missing:
        raise ValueError(f"rerun 记录缺字段: {missing}（须含 {list(RERUN_FIELDS)}）")
    domain = dict(EVAL_DOMAIN_DEFAULT) if eval_domain is None else dict(eval_domain)
    missing = [field for field in EVAL_DOMAIN_FIELDS if field not in domain]
    if missing:
        raise ValueError(f"eval_domain 缺字段: {missing}（须含 {list(EVAL_DOMAIN_FIELDS)}）")
    if domain["mode"] not in EVAL_DOMAIN_MODES:
        raise ValueError(f"eval_domain.mode 非法: {domain['mode']!r}"
                         f"（须 ∈ {list(EVAL_DOMAIN_MODES)}）")
    out = Path(path)
    doc = {
        "criteria_version": criteria_version(cases_dir),
        "taskset_version": taskset_version(cases_dir),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "rerun": {field: record[field] for field in RERUN_FIELDS},
        "eval_domain": {field: domain[field] for field in EVAL_DOMAIN_FIELDS},
    }
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, out)
    return out


def check_baseline(cases_dir, path) -> list[str]:
    """gate：当前指纹 ≠ 基线 ⇒ 判红（须重跑并附重跑记录后更新基线）。

    ⚠ 另含 **AC-21** 的可复算校验：基线的 `rerun` 记录必须含全部 `RERUN_FIELDS`，
    且与**现场重算**逐字段相等（⇒ 「先改基线后补重跑」直接红）。
    """
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    problems: list[str] = []
    current_criteria = criteria_version(cases_dir)
    current_taskset = taskset_version(cases_dir)
    if doc.get("criteria_version") != current_criteria:
        problems.append("stale: criteria_version 已变但基线未更新（须重跑并附重跑记录）")
    if doc.get("taskset_version") != current_taskset:
        problems.append("stale: taskset_version 已变但基线未更新（须重跑并附重跑记录）")
    rerun = doc.get("rerun") or {}
    missing = [field for field in RERUN_FIELDS if field not in rerun]
    if missing:
        problems.append(f"基线 rerun 记录缺字段: {missing}（须含 {list(RERUN_FIELDS)}）")
    else:
        snapshot = rerun_snapshot(cases_dir)
        for field in RERUN_FIELDS:
            if rerun[field] != snapshot[field]:
                problems.append(
                    f"stale: rerun.{field} = {rerun[field]!r} 但现场重算 = {snapshot[field]!r}"
                    "（基线未随重跑更新）")
    # ⚠ **激活口径的人审闸门**（ADR-0008 决策 4「激活的跨边界不可比」锁②）：
    # 只校验**可机读、无需重跑**的部分 —— ⚠ **不**跑 case 套件、**不** import 评测面
    # ⇒ 谓词等价由哨兵锁定，两者的一致性由 `test_activation_review.py` 交叉断言。
    domain = doc.get("eval_domain")
    if not isinstance(domain, dict):
        problems.append("缺 eval_domain 段（激活口径的人审闸门）")
    else:
        missing = [field for field in EVAL_DOMAIN_FIELDS if field not in domain]
        if missing:
            problems.append(f"eval_domain 缺字段: {missing}（须含 {list(EVAL_DOMAIN_FIELDS)}）")
        elif domain["mode"] not in EVAL_DOMAIN_MODES:
            problems.append(f"eval_domain.mode 非法: {domain['mode']!r}"
                            f"（须 ∈ {list(EVAL_DOMAIN_MODES)}）")
        elif domain["mode"] == "contracted":
            ref = domain["review_ref"]
            if not ref:
                problems.append("eval_domain.review_ref 为空（激活缺人审记录 ⇒ 视为未激活）")
            elif not _review_ref_exists(ref, cases_dir):
                problems.append(f"eval_domain.review_ref 指向的文件不存在: {ref!r}"
                                "（激活缺人审记录 ⇒ 视为未激活）")
            if not domain["activated_at"]:
                problems.append("eval_domain.activated_at 为空（激活缺时间戳）")
    return problems


def _review_ref_exists(ref: str, cases_dir: Path) -> bool:
    """人审记录指针是否存在。

    ⚠ `review_ref` 是**仓根相对**路径 ⇒ 以 `cases_dir` 推出的仓根解析
    （⇒ 与 CWD 无关）；绝对路径按原样判定。
    """
    path = Path(ref)
    if path.is_absolute():
        return path.is_file()
    root = Path(cases_dir).resolve().parents[2]   # <root>/harness/criteria/cases ⇒ <root>
    return (root / path).is_file()
