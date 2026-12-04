#!/usr/bin/env bats
# tests/integration/test_session_lesson_criteria.bats
#
# 由来：2026-12-04 的两段真实会话（change B `harness-contract-expansion` 的实施与验收，
# 以及 architect 更正债 #28 的 ADR 回填）。两段会话里**真正出错的地方全部落在
# 「记录与工具链」层**，而不是实现层 —— 逐条复盘后，其中 3 类能被机械判据抓住：
#
#   C1 工具链覆盖：会话导出器必须认识本机 schema 的 **parts 载体**（`session_part` 表）
#       ⇒ 否则 assistant/tool 行被**静默丢弃**（导出只剩 user 行、无报错无告警）
#       ⇒ 挖掘结果恒零 ⇒ 把「没挖到」误当成「没有教训」（本轮实测：11 行 vs 1709 行）
#   C2 记录自洽：同一 ADR 内**同一实体**（如 `known-gaps #22`）的状态词不得自相矛盾
#       ⇒ 本轮真实事故：`:147` 写了「#22 已闭合」，同表 `:146` 仍写「#22 仍开放」
#       ⇒ **patch 自己制造矛盾** ⇒ 合入后比改前更不一致
#   C3 环境卫生：`~/.agents/skills/**` 不得留**悬空软链**（`-L` 真 `-e` 假）
#       ⇒ 本轮真实事故：上游把 skill 改名后旧软链悬空 ⇒ 仓内「叠加层按软链目标判定」
#       把悬空软链误判为**非叠加层** ⇒ 链进 W0 臂 ⇒ 遮蔽探针见 `rdd-*` 名 ⇒
#       preflight fail-closed ⇒ **5 个仓内测试被判 isolation_violation**（与代码无关）
#
# 判别力要求（本仓纪律：判据必须能被反例打红）：
#   每条检查都配 **合成反例**（造一份"错的"样例 ⇒ 必须报出）+ **正例**（同一概念的
#   正确写法 ⇒ 不许报）+ **真实仓**用例。
#
# 范围（有意收窄 —— 理由写在各条旁边，避免"判据看着严、实际只能对历史存量判红"）：
#   - C1 的被测目标是**上游产品**（`$RDD_WORKFLOW_REPO/skills/session-lesson-mining/`）
#     ⇒ 本文件是外部测试床对上游的判据；上游未修前该用例为**已知失败**
#     （见 `tests/KNOWN_FAILURES.txt` 与 known-gaps #30）。
#   - C2 只扫 **ADR 活文档面**（`docs/adr/**`）。理由：台账面（known-gaps）**故意**并列
#     「旧陈述 + 新结论」，那是它的记录职责 ⇒ 不适用本判据。
#   - C3 的扫描根可由 `SKILLS_ROOT` 覆盖 ⇒ 合成反例不碰用户真实目录。
#
# 不依赖模型。
#
# 用法：
#   bats tests/integration/test_session_lesson_criteria.bats
#   SKILLS_ROOT=/tmp/xxx bats tests/integration/test_session_lesson_criteria.bats

load ../test_helper

EXPORT_PY="$RDD_WORKFLOW_REPO/skills/session-lesson-mining/scripts/session_export.py"
SKILLS_ROOT="${SKILLS_ROOT:-$HOME/.agents/skills}"
REAL_DB="${OPENCODE_DB:-$HOME/.local/share/opencode/opencode.db}"

# ─────────────────────────────────────────────────────────────
# 合成夹具（全部落在 $BATS_TEST_TMPDIR ⇒ 不碰用户真实状态）
# ─────────────────────────────────────────────────────────────

# 造一个最小会话库：1 条 user + 1 条 assistant（带 1 个 tool part）。
# $1=db 路径  $2=parts 形态（separate=落 session_part 表〔本机真实形态〕 / inline=内联 data.content）
_cn_make_db() {
    python3 - "$1" "$2" <<'PY'
import json, sqlite3, sys
db, mode = sys.argv[1], sys.argv[2]
con = sqlite3.connect(db)
con.execute("drop table if exists session_message")
con.execute("drop table if exists session_part")
con.execute("create table session_message (id text, type text, seq integer,"
            " time_created integer, data text, session_id text)")
con.execute("create table session_part (message_id text, session_id text, ordinal integer,"
            " type text, call_id text, time_created integer, time_updated integer, data text)")
sid = "ses_synthetic"
con.execute("insert into session_message values (?,?,?,?,?,?)",
            ("m0", "user", 0, 1000, json.dumps({"text": "hello"}), sid))
ad = {"agent": "build", "content": []}
part = {"type": "tool", "name": "shell",
        "state": {"status": "completed", "input": {"command": "true"},
                  "content": [{"type": "text", "text": "ok"}]}}
if mode == "inline":
    ad["content"] = [part]
con.execute("insert into session_message values (?,?,?,?,?,?)",
            ("m1", "assistant", 1, 1001, json.dumps(ad), sid))
if mode == "separate":
    con.execute("insert into session_part values (?,?,?,?,?,?,?,?)",
                ("m1", sid, 0, "tool", "c0", 1001, 1001, json.dumps(part)))
con.commit()
PY
}

# 导出并打印 role 计数（形如 "user=1 assistant=1"）
_cn_export_roles() {
    python3 "$EXPORT_PY" --db "$1" --session ses_synthetic --max-text 0 --out - 2>/dev/null \
        | python3 -c '
import collections, json, sys
c = collections.Counter(json.loads(l).get("role") for l in sys.stdin if l.strip())
print(" ".join(f"{k}={v}" for k, v in sorted(c.items())))'
}

# ADR 面：同一实体在同一文件内的状态词自相矛盾检测器
# $1=文件  ⇒ 打印违规行（空 = 干净）
_cn_adr_entity_status_conflicts() {
    python3 - "$1" <<'PY'
import re, sys

path = sys.argv[1]
ENTITY = re.compile(r"(?:known-gaps\s*)?#(\d+)")
OPEN = re.compile(r"仍开放|未闭合|仍\s*backlog|登记为\s*backlog|仍是\s*backlog|开放中")
CLOSED = re.compile(r"已闭合|已关闭")
# ⚠ 「引用/更正语境」豁免：这些行本来就在**转述旧措辞**（本轮更正的写法就是
#   「原句写『…仍开放』—— 已 stale ⇒ 改为『…已闭合』」）⇒ 整行不计入状态判定。
QUOTE_CTX = re.compile(r"已\s*stale|原句写|原括注|原写|原措辞|原行|更正为|改写为|撤回|已删除")
PROX = 60  # 状态词必须与实体提及邻近（同一行内相距 ≤ PROX 个字符）

opens, closeds = {}, {}
for no, line in enumerate(open(path, encoding="utf-8"), 1):
    if QUOTE_CTX.search(line):
        continue
    ents = [(m.group(1), m.start()) for m in ENTITY.finditer(line)]
    if not ents:
        continue
    for m in OPEN.finditer(line):
        for e, pos in ents:
            if abs(m.start() - pos) <= PROX:
                opens.setdefault(e, []).append(no)
    for m in CLOSED.finditer(line):
        for e, pos in ents:
            if abs(m.start() - pos) <= PROX:
                closeds.setdefault(e, []).append(no)

bad = []
for e in sorted(set(opens) & set(closeds), key=int):
    bad.append(f"#NN={e} 开放声明行={sorted(set(opens[e]))} 闭合声明行={sorted(set(closeds[e]))}")
for b in bad:
    print(f"{path}: {b}")
PY
}

# 悬空软链检测（`-L` 真 `-e` 假）⇒ 打印路径
_cn_dangling_symlinks() {
    local root="$1" l
    [[ -d "$root" ]] || return 0
    for l in "$root"/*; do
        [[ -L "$l" ]] || continue
        [[ -e "$l" ]] && continue
        echo "$l"
    done
}

# ═════════════════════════════════════════════════════════════
# C1 工具链覆盖：会话导出器必须认识本机 schema 的 parts 载体
# ═════════════════════════════════════════════════════════════

@test "C1 反例：parts 落在 session_part 表时导出器必须仍导出 assistant 行" {
    # 本机真实形态：assistant 的 parts 在 **session_part** 表，`data.content` 为空。
    # 事故：`session_export.py` 的 V2 分支按「parts 内联在 data.content」读 ⇒
    #       assistant/tool 行**全部被丢弃**，导出只剩 user 行，**且不报错**。
    [ -f "$EXPORT_PY" ] || skip "上游未安装 session_export.py（$EXPORT_PY）"
    local db="$BATS_TEST_TMPDIR/sep.db"
    _cn_make_db "$db" separate
    local roles
    roles="$(_cn_export_roles "$db")"
    [[ "$roles" == *"assistant="* ]] || {
        echo "❌ 导出器未覆盖 session_part 载体 ⇒ assistant 行被静默丢弃；role 计数：$roles" >&2
        return 1
    }
    [[ "$roles" == *"tool="* ]] || {
        echo "❌ tool part 未被导出；role 计数：$roles" >&2
        return 1
    }
}

@test "C1 正例：parts 内联在 data.content 时导出器必须照常导出 assistant 行" {
    # 证明 C1 不是「恒红」：内联形态（导出器**认得**的形态）必须照常导出。
    [ -f "$EXPORT_PY" ] || skip "上游未安装 session_export.py（$EXPORT_PY）"
    local db="$BATS_TEST_TMPDIR/inline.db"
    _cn_make_db "$db" inline
    local roles
    roles="$(_cn_export_roles "$db")"
    [[ "$roles" == *"assistant="* ]] || {
        echo "❌ 内联形态也导不出 assistant 行 ⇒ 导出器整体坏了（不是 parts 载体问题）；计数：$roles" >&2
        return 1
    }
}

@test "C1 真实库：本机会话库的 assistant 行必须被导出" {
    # 真库形态（若存在）⇒ 与合成库同判据。
    # ⚠ **只在导出器已满足合成判据时才跑**：否则本用例只是把同一个缺陷再报一遍
    #   （且在 CI 上会因「无会话库」退化成 skip ⇒ 让 KNOWN_FAILURES 的基线条目
    #   在 CI 里变成「基线已修复」的噪音）。⇒ 上游修好后本用例自动恢复为
    #   **真跑**（防「只修合成形态、真库仍坏」的半修）。
    [ -f "$EXPORT_PY" ] || skip "上游未安装 session_export.py（$EXPORT_PY）"
    local sep="$BATS_TEST_TMPDIR/sep-probe.db"
    _cn_make_db "$sep" separate
    local probe
    probe="$(_cn_export_roles "$sep")"
    [[ "$probe" == *"assistant="* ]] || skip "导出器连合成形态都未覆盖（已知失败，见 KNOWN_FAILURES）⇒ 真库判定无意义"
    [ -s "$REAL_DB" ] || skip "本机会话库不存在：$REAL_DB（CI 环境无此库）"
    local sid
    sid=$(python3 - "$REAL_DB" <<'PY'
import sqlite3, sys
con = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
row = con.execute(
    "select s.id from session_message m join session_v2 s on s.id = m.session_id"
    " where m.type='assistant' order by m.time_created desc limit 1").fetchone()
print(row[0] if row else "")
PY
)
    [ -n "$sid" ] || skip "真库里没有带 assistant 消息的会话"
    local roles
    roles=$(python3 "$EXPORT_PY" --db "$REAL_DB" --session "$sid" --max-text 0 --out - 2>/dev/null \
        | python3 -c '
import collections, json, sys
c = collections.Counter(json.loads(l).get("role") for l in sys.stdin if l.strip())
print(" ".join(f"{k}={v}" for k, v in sorted(c.items())))')
    [[ "$roles" == *"assistant="* ]] || {
        echo "❌ 真库导出只剩 user 行（会话 $sid）⇒ 静默降级；role 计数：$roles" >&2
        return 1
    }
}

# ═════════════════════════════════════════════════════════════
# C2 记录自洽：同一 ADR 内同一实体的状态词不得自相矛盾
# ═════════════════════════════════════════════════════════════

@test "C2 反例：同一 ADR 内同一实体既写「仍开放」又写「已闭合」必须报违规" {
    local f="$BATS_TEST_TMPDIR/bad.md"
    cat >"$f" <<'MD'
# ADR-X
| 事实 | known-gaps #22 的通用机读触发点**仍开放**，登记为 backlog |
| 更正结论 | known-gaps #22 **已闭合**（2026-12-03） |
MD
    local out
    out="$(_cn_adr_entity_status_conflicts "$f")"
    [ -n "$out" ] || { echo "❌ 未检出同表自相矛盾（#22 开放 + 闭合）" >&2; return 1; }
    [[ "$out" == *"#NN=22"* ]] || { echo "❌ 未点名实体：$out" >&2; return 1; }
}

@test "C2 正例：转述旧措辞的更正行不得被判为自相矛盾" {
    # 本轮更正的**正确写法**就是把旧句原文引出来 ⇒ 豁免是必须的，否则判据会咬正常文档。
    local f="$BATS_TEST_TMPDIR/good.md"
    cat >"$f" <<'MD'
# ADR-Y
| 更正（2026-12-04） | 原句写「#22 通用触发点仍开放」—— **已 stale** ⇒ 改为「#22 **已闭合**」 |
MD
    local out
    out="$(_cn_adr_entity_status_conflicts "$f")"
    [ -z "$out" ] || { echo "❌ 误报（引用语境被当成自相矛盾）：$out" >&2; return 1; }
}

@test "C2 真实仓：docs/adr 面不得有同实体状态自相矛盾" {
    local n=0 out="" scanned=0
    while IFS= read -r f; do
        scanned=$((scanned + 1))
        local o
        o="$(_cn_adr_entity_status_conflicts "$f")"
        if [ -n "$o" ]; then
            out+="$o"$'\n'
            n=$((n + 1))
        fi
    done < <(find "$REPO_ROOT/docs/adr" -name '*.md' 2>/dev/null | sort)
    # ⚠ 扫描根为空 ⇒ 判据空转（假绿）⇒ 必须显式判非空
    [ "$scanned" -gt 0 ] || { echo "❌ 扫描根为空（docs/adr 下无 .md）⇒ 判据空转" >&2; return 1; }
    [ "$n" -eq 0 ] || {
        echo "❌ $n 个 ADR 文件存在同实体状态自相矛盾：" >&2
        printf '%s' "$out" >&2
        return 1
    }
}

# ═════════════════════════════════════════════════════════════
# C3 环境卫生：skills 目录不得留悬空软链
# ═════════════════════════════════════════════════════════════

@test "C3 反例：skills 目录存在悬空软链必须报出" {
    local root="$BATS_TEST_TMPDIR/skills-bad"
    mkdir -p "$root"
    ln -s "$root/does-not-exist" "$root/rdd-ghost"
    local out
    out="$(_cn_dangling_symlinks "$root")"
    [ -n "$out" ] || { echo "❌ 未检出悬空软链" >&2; return 1; }
    [[ "$out" == *"rdd-ghost"* ]] || { echo "❌ 未点名悬空软链：$out" >&2; return 1; }
}

@test "C3 正例：skills 目录只有有效软链时不得报出" {
    local root="$BATS_TEST_TMPDIR/skills-good"
    mkdir -p "$root/target"
    ln -s "$root/target" "$root/rdd-ok"
    local out
    out="$(_cn_dangling_symlinks "$root")"
    [ -z "$out" ] || { echo "❌ 误报（有效软链被判悬空）：$out" >&2; return 1; }
}

@test "C3 真实仓：\$SKILLS_ROOT 不得有悬空软链" {
    # ⚠ 悬空软链会让仓内遮蔽探针把「改名前的 skill」误判为**非叠加层** ⇒
    #   W0 臂 HOME 里出现 `rdd-*` ⇒ preflight fail-closed ⇒ 仓内测试连带变红。
    [ -d "$SKILLS_ROOT" ] || skip "skills 目录不存在：$SKILLS_ROOT（CI 环境可能未装）"
    local out
    out="$(_cn_dangling_symlinks "$SKILLS_ROOT")"
    [ -z "$out" ] || {
        echo "❌ 存在悬空软链（会让仓内遮蔽探针 fail-closed ⇒ 测试连带变红）：" >&2
        printf '%s\n' "$out" >&2
        return 1
    }
}
