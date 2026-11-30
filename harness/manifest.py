"""run-manifest（kind=metrics）：让一次运行可复算。

字段定义见 ADR-0005 §3。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import METRICS_VERSION, TOOL_VERSION


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build(
    *,
    snapshot_sha256: str,
    metrics_path: str | Path,
    generated_at: str | None = None,
) -> dict[str, Any]:
    metrics_file = Path(metrics_path)
    return {
        "kind": "metrics",
        "snapshot_sha256": snapshot_sha256,
        "metrics_version": METRICS_VERSION,
        "metrics_sha": _sha256_file(metrics_file),
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
        "tool_version": TOOL_VERSION,
        "granularity": "session",
    }


def write(path: str | Path, manifest: dict[str, Any]) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def build_eval(
    *,
    opencode_sha: str,
    product_sha: str,
    model_id: str,
    prompt_version: str,
    criteria_version: str,
    taskset_version: str,
    snapshot_sha: str,
    path_config_version: str,
    arms_index_sha256: str,
    budget_usd: float,
    cost_usd_actual: float | None,
    cost_coverage: float,
    cost_source: str,
    planned_trials: int,
    trials_executed: int,
    max_trials: int | None,
    wall_clock_cap_s: float | None,
    wall_clock_s: float,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """`kind=eval` manifest（ADR-0005 §3；生效时 21 声明字段 + `generated_at`）。

    - `prompt_version` 是**本次 run 涉及的全部臂的 prompt 集合的并集哈希**；逐臂的实际
      prompt 哈希记在臂索引的 `prompt_hash` 字段（ADR-0008 决策 2）。
    - `path_config_version` = 期望归属声明的内容哈希（ADR-0007 决策 4）。
    - `arms_index_sha256` = 本次 run 所用臂索引文件的内容哈希（不含臂标签本身）。
    - `cost_usd_actual` 类型为 `number | null`：`coverage=0 ⇔ null`（不可得**不得**写 0）；
      `coverage<1` 时它只是**已观测下界**（ADR-0005 §6.2(3)）。
    """
    from harness.eval.report import COST_SOURCES

    if not isinstance(cost_coverage, (int, float)) or isinstance(cost_coverage, bool) \
            or not 0 <= cost_coverage <= 1:
        raise ValueError("cost_coverage 必须是 [0,1] 内的数值")
    if cost_source not in COST_SOURCES:
        raise ValueError(f"cost_source 非法: {cost_source!r}（合法值: {sorted(COST_SOURCES)}）")
    if cost_usd_actual is not None and (
        not isinstance(cost_usd_actual, (int, float)) or isinstance(cost_usd_actual, bool)
    ):
        raise ValueError("cost_usd_actual 必须是 null 或数值")
    if (cost_coverage == 0) != (cost_usd_actual is None):
        raise ValueError("coverage=0 与 cost_usd_actual=null 必须双向等价")
    if cost_coverage == 0 and cost_source != "none":
        raise ValueError("observed==0 ⇒ cost_source 必须是 'none'")
    if cost_coverage > 0 and cost_source == "none":
        raise ValueError("observed>0 时 cost_source 不得为 'none'")
    for name, value in (("planned_trials", planned_trials),
                        ("trials_executed", trials_executed)):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{name} 必须是 >=0 的整数")
    if trials_executed > planned_trials:
        raise ValueError("trials_executed 不得大于 planned_trials")
    if max_trials is not None and (
        not isinstance(max_trials, int) or isinstance(max_trials, bool) or max_trials < 0
    ):
        raise ValueError("max_trials 必须是 null 或 >=0 的整数")
    if max_trials is not None and trials_executed > max_trials:
        raise ValueError("trials_executed 不得大于 max_trials（安全帽）")
    if wall_clock_cap_s is not None and (
        not isinstance(wall_clock_cap_s, (int, float))
        or isinstance(wall_clock_cap_s, bool) or wall_clock_cap_s < 0
    ):
        raise ValueError("wall_clock_cap_s 必须是 null 或 >=0 的数值")
    if not isinstance(wall_clock_s, (int, float)) or isinstance(wall_clock_s, bool) \
            or wall_clock_s < 0:
        raise ValueError("wall_clock_s 必须是 >=0 的数值")

    return {
        "kind": "eval",
        "manifest_version": 2,
        "opencode_sha": opencode_sha,
        "product_sha": product_sha,
        "model_id": model_id,
        "prompt_version": prompt_version,
        "criteria_version": criteria_version,
        "taskset_version": taskset_version,
        "snapshot_sha": snapshot_sha,
        "granularity": "unit",
        "path_config_version": path_config_version,
        "arms_index_sha256": arms_index_sha256,
        "budget_usd": budget_usd,
        "cost_usd_actual": cost_usd_actual,
        "cost_coverage": cost_coverage,
        "cost_source": cost_source,
        "planned_trials": planned_trials,
        "trials_executed": trials_executed,
        "max_trials": max_trials,
        "wall_clock_cap_s": wall_clock_cap_s,
        "wall_clock_s": wall_clock_s,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
    }
