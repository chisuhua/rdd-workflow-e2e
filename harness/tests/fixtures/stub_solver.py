"""Stub solver —— **不调用任何模型**。

用途：让 trial runner 在**不烧预算**的前提下跑通完整 trial
（工作区构造 → 启动 → 采集 → preflight → 判定）。

⚠ 必须是 `harness/` 下的 `.py`：`harness/tests/test_no_model_calls.py` 用 `rglob("*.py")` 扫全 `harness/`
⇒ `.sh` 的 stub 会逃出 AST 扫描。
"""
import sys


def main() -> int:
    workspace = sys.argv[1] if len(sys.argv) > 1 else "."
    # 只做一件可观测的事：在工作区写一个文件（证明 solver 进程真的跑过）
    with open(f"{workspace}/solver-ran.txt", "w", encoding="utf-8") as fh:
        fh.write("stub\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
