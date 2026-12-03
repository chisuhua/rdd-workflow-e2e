#!/usr/bin/env bash
# 扩量门的 CI 壳（change A，design D-7）：仅当 diff 含**新增** case 文件时运行扩量门。
#
# 用法：bash scripts/ci_expand_gate.sh [BASE]
#   BASE 缺省 = $GITHUB_EVENT_BEFORE（push 事件基线）；不可解析 ⇒ 退 HEAD~1；
#   仍不可得（首提交仓库）⇒ 打印「基线不可得」并以 0 跳过——**如实打印跳过原因**，
#   不静默、不误红（Actions 首帧无历史）。
set -euo pipefail
cd "${REPO_ROOT:-$(dirname "$0")/..}"

BASE="${1:-${GITHUB_EVENT_BEFORE:-}}"   # ⚠ GITHUB_EVENT_BEFORE 在 Actions 里**不会被注入**
# （`github.event.before` 只存在于 expression 上下文）——该回退仅供本地手工调试；CI 走实参。
if [ -z "$BASE" ] || ! git cat-file -e "${BASE}^{commit}" 2>/dev/null; then
    # ⚠ `--verify --quiet`：`git rev-parse HEAD~1` 失败时仍**回显输入**（非零退出但 stdout 非空），
    #   裸 `|| echo ''` 会被污染成 BASE="HEAD~1" ⇒ 后续 git diff 以 128 崩。
    BASE="$(git rev-parse --verify --quiet 'HEAD~1^{commit}' || true)"
fi
if [ -z "$BASE" ]; then
    echo "⚠ 基线不可得（首提交）⇒ 扩量门跳过，依赖本地纪律（如实标注，不冒充已验）"
    exit 0
fi

NEWCASES="$(git diff --name-only --diff-filter=A "$BASE" HEAD -- 'harness/criteria/cases/*.json' | paste -sd, -)"
if [ -z "$NEWCASES" ]; then
    echo "无新增 case 文件 ⇒ 扩量门不适用（新增 case 必改判据 ⇒ 同时被 P1 触发清单约束）"
    exit 0
fi
echo "新增 case: $NEWCASES"
python3 -m harness.eval.cli expand-gate --paths "$NEWCASES"
