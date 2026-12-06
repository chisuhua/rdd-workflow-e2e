#!/usr/bin/env bash
# commit-form-probe —— **DF-007 closure 的复测探针**（两条判据 ⇒ 一条命令出结论）
#
# 判据来源：`.rddf/roadmap/defect-findings-2026-12-06.md` §DF-007 的 `closure` 行
#   ① **机制部署判据**：`legacy-compound == 0`（旧文案不再产生 ⇒ 消息层已全面接管）
#      —— **弱判据**：旧样本出窗后**自动**满足 ⇒ 只证明机制上线，不证明 agent 学会了。
#   ② **agent 行为判据**（**真主判据**）：`legacy-compound + actionable:* <= 5`
#      （复合形态拒绝几乎归零；修复前同口径 135 次 ≈ 19 次/天）。
#   ⚠ `other-commit-gate` **不纳入**（别的形态：取不到 shell 命令 / `git -C` 换仓 /
#     解释器闭口 / 命令替换；分类枚举**有意未穷尽** ⇒ 该计数不会归零 ⇒ 纳入会把判据做废）。
#
# 用法：
#   bash scripts/commit-form-probe.sh                                  # 窗口 = 规则表 recent_window_days
#   bash scripts/commit-form-probe.sh --since-days 7
#   bash scripts/commit-form-probe.sh --now 2026-12-15T00:00:00Z       # 注入窗口锚点（可复算）
#   DB=/path/to/opencode.db bash scripts/commit-form-probe.sh
#
# 退出码：0 = 两条判据都过；1 = 有未过项（并打印差额）；2 = 取数失败（blocked）
#
# ⚠ **耗时**：live 库扫描 13 万+ parts ⇒ 约 **5–10 分钟**（与 `harness.defect_triage` 同量级）。
set -euo pipefail
cd "$(dirname "$0")/.."

DB="${DB:-$HOME/.local/share/opencode/opencode.db}"
SINCE_DAYS=""
NOW=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --since-days) SINCE_DAYS="$2"; shift 2 ;;
        --now) NOW="$2"; shift 2 ;;
        --db) DB="$2"; shift 2 ;;
        -h|--help) sed -n '2,26p' "$0"; exit 0 ;;
        *) echo "未知参数：$1" >&2; exit 2 ;;
    esac
done

if [[ ! -f "$DB" ]]; then
    echo "blocked: 找不到 DB（$DB）—— 用 DB=<path> 指定" >&2
    exit 2
fi

args=(--db "$DB" --json)
[[ -n "$SINCE_DAYS" ]] && args+=(--since-days "$SINCE_DAYS")
[[ -n "$NOW" ]] && args+=(--now "$NOW")

out="$(python3 -m harness.defect_triage "${args[@]}")" || {
    echo "blocked: 分诊管线取数失败（见上方输出）" >&2
    exit 2
}

python3 - "$out" <<'PY'
import json
import sys

report = json.loads(sys.argv[1])
verdict = report.get("commit_form_verdict") or {}
if not verdict:
    print("blocked: 报告里没有 commit_form_verdict（规则表或管线版本过旧？）", file=sys.stderr)
    sys.exit(2)

window = report.get("recent_window") or {}
print(f"窗口：{window.get('days')} 天（起 {window.get('since') or '全窗口'}）｜"
      f"取数时刻 {report.get('generated_at')}｜可复算={report.get('reproducible')}")
by_rule = (report.get("by_rule") or {}).get("misuse.commit-form") or {}
print(f"by_rule[misuse.commit-form]：窗口内 {by_rule.get('count_in_window', 0)}｜"
      f"累计 {by_rule.get('count_total', 0)}｜变体 {by_rule.get('variants', {})}")

mech = verdict.get("mechanism") or {}
beh = verdict.get("behavior") or {}
exc = verdict.get("excluded") or {}
print()
print(f"[{'PASS' if mech.get('ok') else 'FAIL'}] 机制部署：{mech.get('name')} = {mech.get('value')}"
      f"（{mech.get('note', '')}）")
print(f"[{'PASS' if beh.get('ok') else 'FAIL'}] agent 行为：{beh.get('name')} = {beh.get('value')}"
      f"（上限 {beh.get('limit')}；{beh.get('note', '')}）")
print(f"[排除] other-commit-gate = {exc.get('other-commit-gate', 0)}（{exc.get('note', '')}）")
sys.exit(0 if verdict.get("ok") else 1)
PY
