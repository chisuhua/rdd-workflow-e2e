"""ADR-0005 §3 的**双哈希**与基线 gate。

两个哈希**分开**（混成一个会让「回滚三元组」退化成两项）：

- `criteria_version` = **oracle 集**的内容哈希（每个 case 的 `oracle` 块，含 check `id`）；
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


def _hash(pairs: list[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for name, payload in sorted(pairs):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(payload.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _collect(cases_dir: Path, keys: tuple[str, ...]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for path in sorted(cases_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        subset = {key: data.get(key) for key in keys}
        out.append((path.stem, json.dumps(subset, ensure_ascii=False, sort_keys=True)))
    return out


def criteria_version(cases_dir) -> str:
    return _hash(_collect(Path(cases_dir), CRITERIA_KEYS))


def taskset_version(cases_dir) -> str:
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


def write_baseline(cases_dir, path, *, rerun: dict | None = None) -> Path:
    """写基线（双哈希 + 重跑记录）；**临时文件 + 原子替换**，并发安全。

    ⚠ `rerun` 缺省 = **现场重算**的 `rerun_snapshot()`（AC-21）⇒ 基线里的重跑记录
    永远与当前判据自洽；显式传入时必须含全部 `RERUN_FIELDS`（否则 `ValueError`）。
    """
    snapshot = rerun_snapshot(cases_dir) if rerun is None else dict(rerun)
    record = snapshot
    missing = [field for field in RERUN_FIELDS if field not in record]
    if missing:
        raise ValueError(f"rerun 记录缺字段: {missing}（须含 {list(RERUN_FIELDS)}）")
    out = Path(path)
    doc = {
        "criteria_version": criteria_version(cases_dir),
        "taskset_version": taskset_version(cases_dir),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "rerun": {field: record[field] for field in RERUN_FIELDS},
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
    return problems
