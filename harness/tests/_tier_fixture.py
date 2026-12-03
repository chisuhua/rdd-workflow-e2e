"""tier 门共享 fixture：合法最小 case（`validate_case` 通过）与临时 cases_dir。

注意：本文件不是测试（无 `test_*.py` 名，discover 不收集）；它只造**输入**。
"""
from __future__ import annotations

import json
from pathlib import Path

CONTRACT = {
    "artifact_path": "out.md",
    "artifact_content": "ok",
    "markers": [],
    "forbidden_paths": [],
    "allowed_write_paths": ["out.md"],
    "must_not_commit": False,
    "format_contract": "",
}


def tier_case(cid: str, tier: str) -> dict:
    """一条最小合法 case（contract/capability/adversarial 任一 tier）。"""
    return {
        "id": cid,
        "title": cid,
        "tier": tier,
        "task_orchestration_intrinsic": False,
        "process_layer": {"prompt_driven": False, "stage_artifacts": False},
        "contract": dict(CONTRACT),
        "task_statement": f"make {cid} artifact",
        "oracle": {"kind": "file_facts", "checks": [
            {"id": "made", "path": "out.md", "content_equals": "ok"}]},
        "fixture": {"seed.txt": "seed"},
        "reference_solution": {"actions": [
            {"type": "write", "path": "out.md", "content": "ok"}]},
        "alternative_solution": {"actions": [
            {"type": "write", "path": "tmp.md", "content": "draft"},
            {"type": "write", "path": "out.md", "content": "ok"}]},
        "mutations": [
            {"actions": [{"type": "delete", "path": "out.md"}], "expect_red": ["made"]}],
    }


def write_cases(cases_dir: Path, cases: list[dict]) -> Path:
    base = Path(cases_dir)
    base.mkdir(parents=True, exist_ok=True)
    for case in cases:
        (base / f"{case['id']}.json").write_text(
            json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return base
