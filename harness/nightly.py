"""夜间主体（ADR-0005 §4 ①②③；design D-3）。唯一入口 = `scripts/nightly.sh`（bash）。

退出码契约（必决项 1 的遗留实现细节，此处钉死）：
- 0 = 正常（含空选集的「未武装」——不红不绿）
- 1 = 套件失败 / determinism 判不可复算
- 2 = 无 `opencode.db`（已写 `nightly-nodata.json` 标记 ⇒ 不产出空报告冒充绿）
- 3 = 环境/参数错误（显式打印，不静默）

段：① metrics（`harness.run all --db`，或 `HARNESS_NIGHTLY_SNAPSHOT` 固定快照 ⇒ `report --snapshot`，
同走 `_emit` 产 kind=metrics manifest + determinism.json）；② capability 静态趋势段
（`tier_gate.run_nightly_gate`，真模型采样单列 blocked）；③ 窗口状态更新（`window_state`）。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from .eval import heldout, tier_gate, window_state

REPO = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path.home() / ".local" / "share" / "opencode" / "opencode.db"


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _week_id(now: datetime) -> str:
    y, w, _ = now.isocalendar()
    return f"{y}-W{w:02d}"


def _run_harness(*argv: str) -> int:
    proc = subprocess.run([sys.executable, "-m", "harness.run", *argv],
                          capture_output=True, text=True, cwd=str(REPO), check=False)
    print(proc.stdout, end="")
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr, end="")
    return proc.returncode


def _latest_run_dir(state: Path) -> Path | None:
    runs = sorted((state / "runs").glob("*/run-manifest.json"))
    return runs[-1].parent if runs else None


def main() -> int:
    state = heldout.state_root()
    state.mkdir(parents=True, exist_ok=True)
    try:
        snap = os.environ.get("HARNESS_NIGHTLY_SNAPSHOT", "")
        if snap:
            if not Path(snap).is_file():
                print(f"✗ HARNESS_NIGHTLY_SNAPSHOT 指向不存在的文件: {snap}")
                return 3
            if _run_harness("report", "--snapshot", snap, "--out", str(state)) != 0:
                return 1
        else:
            db = Path(os.environ.get("OPENCODE_DB", str(DEFAULT_DB))).expanduser()
            if not db.exists():
                marker = state / "nightly-nodata.json"
                marker.write_text(json.dumps(
                    {"kind": "nightly-nodata", "at": _iso_now(), "db": str(db)},
                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                print(f"✗ 无 opencode.db（{db}）⇒ 已写 {marker.name}，非零退出（不得空报告冒充绿）")
                return 2
            if _run_harness("all", "--db", str(db), "--out", str(state)) != 0:
                return 1
        run_dir = _latest_run_dir(state)
        if run_dir is None:
            print("✗ 无 run 目录产出（管线异常）")
            return 1
        # ② capability 静态趋势段
        cases_dir = Path(os.environ.get(
            "HARNESS_CASES_DIR", str(REPO / "harness" / "criteria" / "cases")))
        gate = tier_gate.run_nightly_gate(cases_dir)
        cap_payload = {
            "kind": "nightly-capability",
            "at": _iso_now(),
            "capability_set_size": gate["capability_set_size"],
            "armed": gate["armed"],
            "executed": gate["executed"], "pass": gate["pass"],
            "fail": gate["fail"], "skip": gate["skip"],
            "failed_ids": gate["failed_ids"],
            "judge_defect_rate_denominator": gate["judge_defect_rate_denominator"],
            "real_sampling": ("blocked: 依赖容器档（harness-container-tier-runner）"
                              "——本 change 不跑真模型，不得用「门存在」冒充「门会跑真跑」"),
        }
        (run_dir / "nightly-capability.json").write_text(
            json.dumps(cap_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        # ③ 窗口状态
        metrics_path = run_dir / "metrics.json"
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        metrics_sha = hashlib.sha256(metrics_path.read_bytes()).hexdigest()
        now = datetime.now(timezone.utc)
        window_state.update(state / "runs" / "window-state.json",
                            window_id=_week_id(now), run_dir=f"runs/{run_dir.name}",
                            metrics_sha=metrics_sha, metrics=metrics, now=_iso_now())
        det = run_dir / "determinism.json"
        if det.exists() and not json.loads(det.read_text(encoding="utf-8")).get("deterministic"):
            print("✗ determinism.json 判不可复算 ⇒ 红")
            return 1
        print(f"▶ run: {run_dir}")
        print(f"▶ armed: {cap_payload['armed']} "
              f"capability_set_size: {cap_payload['capability_set_size']}")
        return 1 if cap_payload["failed_ids"] else 0
    except Exception as exc:  # noqa: BLE001 —— 环境/参数错误显式 rc=3，不静默
        print(f"✗ 夜间入口异常: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
