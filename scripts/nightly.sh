#!/usr/bin/env bash
# 夜间唯一入口（ADR-0005 §4 ①）。⚠ 装机 crontab 必须用 bash 调本文件——
# `python3 scripts/nightly.sh` 是错的（critic 抓出的历史缺陷，回归保护见
# harness/tests/test_nightly_docline.py）。
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m harness.nightly "$@"
