#!/usr/bin/env python3
"""CI 入口：跑 `harness/tests` 单测，并按 **skip 纪律**（ADR-0003 决策 8）判红。

**四元组** = `executed / pass / fail / skip` —— ADR-0003 决策 8：「评测 gate 必须读取
`executed / pass / fail / skip` 四元组；`skip` 总数超过基线即判红，**不允许
「全 skip 但 0 新增失败」通过**」。

判红条件（任一成立 ⇒ 退出码 1）：

1. `fail > 0` —— 常规失败；
2. `executed == 0` —— 没跑到任何用例（发现失败 / 套件为空）；
3. `pass == 0` —— **无任何用例真正通过** ⇒「全 skip 但 0 新增失败」**不得**通过；
4. 出现**未登记**的 skip，或已登记项的**条件在当前环境不成立**却跳过了
   ⇒ `skip` 总数超过基线（登记 = `tests/scripts/unit_test_skip_allowlist.json`）。

⚠ **登记是显式的**：新增可跳过用例必须先在登记里写明「什么条件下跳过 + 为什么」，
否则 CI 判红 ⇒ 纪律可见、可审（而不是「谁先跑谁说了算」）。

用法：

    python3 tests/scripts/run_unit_tests.py                 # 跑 harness/tests
    python3 tests/scripts/run_unit_tests.py --suite-dir DIR --top-level DIR
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SUITE_DIR = REPO_ROOT / "harness" / "tests"
DEFAULT_ALLOWLIST = Path(__file__).resolve().with_name("unit_test_skip_allowlist.json")


def probe_env() -> dict:
    """当前环境里**哪些 skip 条件成立**（登记项的 `when` 取值域）。"""
    has_sudo = subprocess.run(
        ["sudo", "-n", "true"], capture_output=True).returncode == 0
    has_setpriv = shutil.which("setpriv") is not None
    has_system_python = os.path.exists("/usr/bin/python3")
    return {
        "root": os.geteuid() == 0,
        "no_passwordless_sudo": not has_sudo,
        "no_setpriv": not has_setpriv,
        "no_system_python": not has_system_python,
        # ⚠ 与 `harness/tests/test_probe.py` 的集成层前置**同一判定**
        # （三项齐备才算可跑；缺任一项 ⇒ 跳过）。
        "probe_integration_unavailable": not (has_sudo and has_setpriv
                                              and has_system_python),
    }


def load_allowlist(path: Path) -> list[dict]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return list(doc.get("entries", []))


def evaluate_gate(*, executed: int, failures: int, skipped: list[str],
                  allowlist: list[dict], env: dict) -> tuple[bool, list[str]]:
    """四元组 + skip 登记 ⇒ `(ok, problems)`。**纯函数**（无 I/O，可单测）。

    ⚠ 恒等式 `executed == pass + fail + skip` 由调用方保证；本函数只消费
    `executed / failures / skipped`。
    """
    problems: list[str] = []
    if failures:
        problems.append(f"fail={failures} ⇒ 有失败用例")
    passed = executed - failures - len(skipped)
    if executed == 0:
        problems.append("executed=0 ⇒ 没有用例运行（发现失败？或套件为空）")
    elif passed <= 0:
        problems.append(f"pass={passed} ⇒ 无任何用例真正通过 ⇒"
                        "「全 skip 但 0 新增失败」不得通过")
    allowed = {e["test"] for e in allowlist if env.get(e.get("when"), False)}
    for tid in skipped:
        if tid not in allowed:
            problems.append(f"未登记（或条件在当前环境不成立）的 skip：{tid}")
    if len(skipped) > len(allowed):
        problems.append(f"skip 总数 {len(skipped)} > 基线 {len(allowed)}")
    return (not problems), problems


def _flatten(suite) -> list:
    out = []
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            out.extend(_flatten(item))
        else:
            out.append(item)
    return out


def run_suite(suite_dir: Path, top_level: Path, verbosity: int = 2) -> unittest.TestResult:
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(suite_dir), top_level_dir=str(top_level))
    runner = unittest.TextTestRunner(verbosity=verbosity, stream=sys.stderr)
    return runner.run(suite)


def four_tuple(result: unittest.TestResult) -> dict:
    """四元组（`executed = pass + fail + skip`，恒等式由调用方断言）。"""
    executed = result.testsRun
    failures = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    return {"executed": executed, "pass": executed - failures - skipped,
            "fail": failures, "skip": skipped}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="跑 harness 单测并按 skip 纪律判红")
    parser.add_argument("--suite-dir", default=str(DEFAULT_SUITE_DIR),
                        help="被发现的测试目录（默认 harness/tests）")
    parser.add_argument("--top-level", default=str(REPO_ROOT),
                        help="discover 的 top-level dir（默认仓根）")
    parser.add_argument("--allowlist", default=str(DEFAULT_ALLOWLIST),
                        help="skip 登记表（JSON）")
    parser.add_argument("--json-out", default="",
                        help="四元组 JSON 落盘路径（可选）")
    parser.add_argument("-v", "--verbosity", type=int, default=2)
    args = parser.parse_args(argv)

    suite_dir = Path(args.suite_dir)
    top_level = Path(args.top_level)
    allowlist = load_allowlist(Path(args.allowlist))
    env = probe_env()

    result = run_suite(suite_dir, top_level, args.verbosity)
    four = four_tuple(result)
    skipped_ids = [test.id() for test, _ in result.skipped]

    if four["executed"] != four["pass"] + four["fail"] + four["skip"]:
        print(f"✗ 四元组恒等式不成立：{four}", file=sys.stderr)
        return 1

    ok, problems = evaluate_gate(
        executed=four["executed"], failures=four["fail"], skipped=skipped_ids,
        allowlist=allowlist, env=env)

    payload = dict(four)
    payload["skipped"] = skipped_ids
    payload["skip_baseline"] = sorted(
        e["test"] for e in allowlist if env.get(e.get("when"), False))
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")

    if not ok:
        for problem in problems:
            print(f"✗ {problem}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
