#!/usr/bin/env bats
# tests/integration/test_model_fallback_runtime.bats
#
# 运行时 E2E：**模型降级链真的推进**（opencode 仓 `plugins/model-fallback.ts` 的 `session.retry` 钩子）。
#
# ── 门控 ──────────────────────────────────────────────────────────────
#   E2E_REAL_RUNTIME 未设置 → 全部用例 skip，bats 退出码 0（默认态，不进 CI）。
#   E2E_REAL_RUNTIME=1      → 用例真正执行（需要真实模型 + 真宿主）。
#
# ── 被测契约 ──────────────────────────────────────────────────────────
#   MF-1（主臂）链首模型不可用 ⇒ 链真的推进到链次 ⇒ **会话完成**（不是「只说了要切」）。
#   MF-2（对照臂）链长 1 ⇒ 插件早退不碰 decision ⇒ 宿主默认行为 ⇒ 会话**以错误终止**、零 switch。
#   MF-3（变红 a）链次也不可用 ⇒ 有 switch 行 ∧ 有 give up 行 ∧ **无完成态**。
#   MF-4（变红 b）链首本身可用 ⇒ 零 switch 行 ∧ 在链首完成。
#   MF-5（变红 c）对照臂反向：链首可用 ⇒ 零 switch 行 ∧ 完成态（对照臂的「不该切」面）。
#
# ── 判别力要求（ADR-0003 转正规则 + 2026-12-10 判据审计 D1–D6）────────────
#   每条用例都必须**行为级**可判别：关键行为改坏 ⇒ **not ok**（不是 skip）。
#   ⇒ 「未判定（skip）」只允许出现在**前提不成立**时（插件未加载 / 请求没到 provider /
#     额度污染 / 对照臂超时），**不得**用来吞掉「不再切换」这类核心回归。
#
# ── 断言口径 ──────────────────────────────────────────────────────────
#   只断言**结构化事实**：退出码、NDJSON 事件类型、插件日志行与端点、文件是否存在。
#   **不断言模型自然语言措辞**。
#
# ── 隔离（hermetic HOME）──────────────────────────────────────────────
#   配置目录 = 真实安装态的**符号链接农场**（`$OC_ROOT` 全部条目，`.git` 除外）
#   ⇒ `plugins/` 被链入 ⇒ **插件真加载**（不链 ⇒ 插件不加载 ⇒ 零 switch 行无法区分
#   「插件没加载」与「钩子没触发」⇒ **假阴性**）。
#   例外（写成**真文件**，不链接）：`opencode.jsonc`（测试专用 provider + 无效 id 声明）
#   与 `model-fallback.json`（测试专用链）⇒ 绝不写进活配置（每例用哈希自证）。
#   其余隔离：`env -u OPENCODE_SERVER_URL` + `--standalone` + `OPENCODE_DB` 落 hermetic HOME
#   + `--auto` + `--archived`（会话不进列表）。
#
# ── 探针依据（阶段 A 五问，见 .rddf/reviews/model-fallback-runtime-probe.md）──
#   组合 = `minimax-cn` × 无效 id：失败形态 `provider.invalid-request/400`
#   + 文案含 `unknown model` ⇒ 插件分类 `model-unavailable` ⇒ 换链。
#   ⚠ **文案优先于 status**：若只看 status（400）会被归 `client-error` ⇒ 不降级。
#   对照臂阈值：宿主默认耗时实测 15s ⇒ 探针④×1.5 ≈ 23s ⇒ 实现取 60s。
#
# ── 未覆盖面（**机械 token 登记**，现在就点名，不许事后补票）─────────────────
#   ① MODEL-FALLBACK-PROMPT-HOOK-UNOBSERVABLE
#      `prompt` 钩子（重置降级状态）的 L2 语义**结构性不可注入**（真实 provider 无法确定性
#      注入「恰好一次瞬时失败」）⇒ 本族不覆盖。
#   ② MODEL-FALLBACK-NEGATIVE-CLASS-PATH
#      负向分类路径（**不该切时就不切**）的**分类矩阵**未覆盖：MF-4/MF-5 只证明
#      「链首可用 ⇒ 不切」这一条路径，其余错误类别（内容策略 / 上下文超限）的分类面未覆盖。
#   ③ MODEL-FALLBACK-SWITCH-BUDGET
#      多次切换预算（`maxSameModelRetries` / 冷却 / 绕回链首）未覆盖：MF-3 只到 give up 一层。
#   ④ MODEL-FALLBACK-CROSS-PROVIDER-ERROR-MATRIX
#      跨 provider 错误形态矩阵未覆盖：探针只覆盖 `minimax-cn`（400 + "unknown model"）；
#      `opencode-go` 的 400「不在套餐」被判 `client-error` ⇒ **不降级**（该组合不适用）。

load ../test_helper

mf_enabled() {
    [[ "${E2E_REAL_RUNTIME:-}" == "1" ]]
}

MF_ROOT="${MF_ROOT:-$REPO_ROOT/.tmp-mf}"
MF_FIXTURE_ROOT="${MF_FIXTURE_ROOT:-/workspace/main/rdd-workflow-e2e-mf}"
# 被测配置仓根（插件 + model-fallback-core 都在这里）
OC_ROOT="${OC_ROOT:-$HOME/.config/opencode}"

MF_MAIN_TIMEOUT="${MF_MAIN_TIMEOUT:-180}"
MF_CONTRAST_TIMEOUT="${MF_CONTRAST_TIMEOUT:-60}"

MF_PROVIDER="minimax-cn"
MF_PACKAGE="@opencode/ai/providers/anthropic"
MF_BASE_URL="https://api.minimaxi.com/anthropic/v1"
MF_KEY_ENV="MINIMAX_API_KEY"
MF_INVALID_ID="mf-probe-invalid-id"
# ⚠ 第二个**不同的**无效 id：链构造会**去重** ⇒ [同 id, 同 id] 的链长仍是 1
#   ⇒ 插件早退 ⇒ 变红演练 a 根本不会触发 switch ⇒ 必须用两个不同的无效 id。
MF_INVALID_ID2="mf-probe-invalid-id-2"
MF_VALID_ID="MiniMax-M3.1-Flash"

setup() {
    if ! mf_enabled; then
        skip "运行时用例需显式开启：E2E_REAL_RUNTIME=1（默认 skip，不进 CI）"
    fi
    export TMPDIR="$MF_ROOT"
    mkdir -p "$MF_ROOT" "$MF_FIXTURE_ROOT"
}

# ── 进程清理（照 test_subagent_contract_runtime.bats 的 sc_kill_sc_processes）──
# `opencode run --standalone` 会额外拉起 `opencode serve --stdio` 与 `opencode-pty daemon`，
# 它们继承 OPENCODE_DB 但不随父进程退出 ⇒ 临时 HOME 里的文件被占住（rm: Device or resource busy）。
# 这里按 /proc/<pid>/environ 里的 OPENCODE_DB **前缀**精确清理（不误杀本机真实服务）。
mf_kill_mf_processes() {
    [ -n "${MF_ROOT:-}" ] || return 0
    case "$MF_ROOT" in /*) ;; *) return 0 ;; esac
    local pid db
    for pid in $(pgrep -f "opencode" 2>/dev/null || true); do
        [ -r "/proc/$pid/environ" ] || continue
        db="$(tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | sed -n 's/^OPENCODE_DB=//p')"
        case "$db" in
            "$MF_ROOT"/*) kill -9 "$pid" 2>/dev/null || true ;;
        esac
    done
}

teardown() {
    mf_kill_mf_processes
}

# ── 真配置逐字节不变的哈希（hermetic 隔离的自证）────────────────────────────
# ⚠ 若误把测试链写进**活配置**（`~/.config/opencode/model-fallback.json`）⇒ 污染真环境。
#   ⇒ 真跑前后各取一次哈希并比对。
mf_real_config_hash() {
    local f="$HOME/.config/opencode/model-fallback.json"
    [ -f "$f" ] || { echo "MISSING"; return; }
    sha256sum "$f" 2>/dev/null | cut -d' ' -f1
}

# ── hermetic HOME（符号链接农场 + 两份测试专用真文件）────────────────────
mf_hermetic_home() { # $1 = tag ⇒ 打印 HOME 路径
    # ⚠ `local tag="$1" home="$MF_ROOT/home-$tag"` **不行**：同一条 local 里
    #   `$tag` 在赋值前就展开了（bash 语义）⇒ home 变成 `home-` ⇒ 所有用例共用一个
    #   HOME ⇒ 配置互相覆盖 + 插件日志累加 ⇒ 前面的用例**必然假红**（2026-12-10 实踩）。
    local tag="$1"
    local home="$MF_ROOT/home-$tag" f b
    rm -rf "$home"
    mkdir -p "$home/.config/opencode" "$home/.local/share/opencode"
    for f in "$OC_ROOT"/* "$OC_ROOT"/.[!.]*; do
        b="$(basename "$f")"
        case "$b" in .git) continue ;; esac
        [ -e "$f" ] || continue
        ln -sfn "$f" "$home/.config/opencode/$b"
    done
    for f in auth.json account.json; do
        [ -f "$HOME/.local/share/opencode/$f" ] &&
            ln -sfn "$HOME/.local/share/opencode/$f" "$home/.local/share/opencode/$f"
    done
    printf '%s' "$home"
}

# ── 测试专用配置（真文件；绝不写进活配置）───────────────────────────────
# $1=home $2=链首 id $3=链次 id（空 ⇒ 链长 1）
mf_write_config() {
    local home="$1" head="$2" second="$3" chain
    rm -f "$home/.config/opencode/opencode.jsonc" "$home/.config/opencode/model-fallback.json"
    cat > "$home/.config/opencode/opencode.jsonc" <<JSON
{
  "\$schema": "https://opencode.ai/config.json",
  "providers": {
    "$MF_PROVIDER": {
      "package": "$MF_PACKAGE",
      "settings": { "baseURL": "$MF_BASE_URL", "apiKey": "{env:$MF_KEY_ENV}" },
      "models": {
        "$MF_INVALID_ID": { "name": "$MF_INVALID_ID" },
        "$MF_INVALID_ID2": { "name": "$MF_INVALID_ID2" },
        "$MF_VALID_ID": { "name": "$MF_VALID_ID" }
      }
    }
  }
}
JSON
    # ⚠ 链条目必须是**对象** `{providerID, id}`：`parseConfig` 只接受对象形态
    #   （`lib/model-fallback-core.ts::parseConfig` 的过滤器）⇒ 写成字符串会被**静默丢弃**
    #   ⇒ `chains.build` 不存在 ⇒ 插件落回**内置链**（首候选 opencode-go/deepseek-v4.1-flash）
    #   ⇒ 断言看着「切了」，其实切的是别人的链（2026-12-10 实踩）。
    if [ -n "$second" ]; then
        chain="{ \"providerID\": \"$MF_PROVIDER\", \"id\": \"$head\" }, { \"providerID\": \"$MF_PROVIDER\", \"id\": \"$second\" }"
    else
        chain="{ \"providerID\": \"$MF_PROVIDER\", \"id\": \"$head\" }"
    fi
    cat > "$home/.config/opencode/model-fallback.json" <<JSON
{
  "chains": { "build": [ $chain ] },
  "notify": "log"
}
JSON
}

# ── 真实运行 ────────────────────────────────────────────────────────────
# $1=tag $2=home $3=timeout $4=链首 id $5=链次 id（空 ⇒ 链长 1）$6=会话模型 id
# ⇒ 落 MF_ROOT/<tag>.json（NDJSON）/ .err / .meta；返回退出码
mf_run() {
    local tag="$1" home="$2" tmo="$3" head="$4" second="$5" model="$6" rc
    mf_write_config "$home" "$head" "$second"
    ( cd "$MF_ROOT" && env -u OPENCODE_SERVER_URL \
        HOME="$home" \
        OPENCODE_DB="$home/.local/share/opencode/db" \
        MODEL_FALLBACK_CONFIG="$home/.config/opencode/model-fallback.json" \
        timeout "$tmo" opencode run --standalone --auto --archived \
          --agent build --model "$MF_PROVIDER/$model" --format json \
          "Reply with exactly: OK" ) >"$MF_ROOT/$tag.json" 2>"$MF_ROOT/$tag.err"
    rc=$?
    printf 'exit_code=%s\n' "$rc" > "$MF_ROOT/$tag.meta"
    return $rc
}

# ── 断言辅助 ────────────────────────────────────────────────────────────
mf_log() { printf '%s/.local/share/opencode/model-fallback.log' "$1"; }

# ⚠ `grep -c` 在 0 匹配时**打印 0 且退出码 1** ⇒ 不能写成 `grep -c ... || echo 0`
#   （会多打一个 0 ⇒ 变成 "0\n0" ⇒ 比较全红）
#
# ⚠ **只数「成功切换」**：失败切换记 `switch <from> -> <to> failed`（plugins/model-fallback.ts:185），
#   成功切换记 `<agent>: <from> -> <to>; <err>`（:191）⇒ 两者都含 ` -> ` ⇒ 必须排除 `failed:`
#   （否则「失败一次 + 成功一次」会算成 2 行 ⇒ 假红）。
mf_switch_lines() {
    local f; f="$(mf_log "$1")"; [ -f "$f" ] || { echo 0; return; }
    grep ' -> ' "$f" 2>/dev/null | grep -v 'failed:' | grep -c .
}
mf_giveup_lines() {
    local f; f="$(mf_log "$1")"; [ -f "$f" ] || { echo 0; return; }
    grep -c 'give up' "$f" 2>/dev/null | head -1
}
mf_plugin_loaded() { grep -q 'loaded;' "$(mf_log "$1")" 2>/dev/null; }

# **端点校验**：确实切到了指定目标（MF-1 切到链次；MF-3 切到第二个无效 id）
mf_switched_to() { # $1=home $2=from $3=to
    local f; f="$(mf_log "$1")"; [ -f "$f" ] || return 1
    grep -F "$2 -> $3" "$f" 2>/dev/null | grep -qv 'failed:'
}

mf_has_text() { grep -q '"type":"text"' "$1" 2>/dev/null; }
# 宿主有没有发起过 retry（NDJSON 里的 "type":"retry" 事件）
mf_had_retry() { grep -q '"type":"retry"' "$1" 2>/dev/null; }
# 链首是否**到达了 provider**（错误文案含 unknown model ⇒ provider 明确回了「模型不存在」）
mf_reached_provider() { grep -qi 'unknown model' "$1" 2>/dev/null; }

# NDJSON 里**最后一条 error** 事件的字段（type / status / message）
mf_last_error_field() { # $1=ndjson $2=field
    python3 - "$1" "$2" <<'PY'
import json, sys
last = None
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        r = json.loads(line)
    except Exception:
        continue
    if r.get("type") == "error":
        last = r.get("error") or {}
if last is None:
    print("")
    sys.exit(0)
f = sys.argv[2]
print(str(last.get(f, ""))[:240] if f == "message" else str(last.get(f, "")))
PY
}

# 额度 / 5xx 标记（**只扫最终错误事件**，不扫整份输出 ⇒ 早前的无关标记不致假 skip）
#   模式表按插件 describeError 的**实际输出**对齐：
#   `provider.quota/429 Allocated quota exceeded`（本仓实测）、`insufficient quota`（带空格）、
#   `provider.rate-limit` / `rate_limit` / `insufficient_quota`（e2e 仓既有表）、
#   5xx = `provider.<kind>/5xx` + 网关类文案（内核还认 `gateway timeout` 等 transient 文案）。
# ⚠ **不得用裸 `5[0-9][0-9]`**：NDJSON 的**时间戳**里就有 `5xx` 片段（实测 1796911508634）
#   ⇒ 会把「模型不可用」误判成「5xx ⇒ 未判定」⇒ 假 skip（2026-12-10 实踩）。
mf_final_error_is_quota() { # $1=ndjson
    local blob
    blob="$(mf_last_error_field "$1" type) $(mf_last_error_field "$1" status) $(mf_last_error_field "$1" message)"
    printf '%s' "$blob" | grep -qiE 'rate.limit|insufficient.quota|insufficient quota|provider.quota|quota exceeded|too many requests|provider\.[a-z-]+/5[0-9][0-9]|internal server error|bad gateway|service unavailable|gateway timeout'
}

# ── 「未判定」的**唯一**合法入口（判据审计 D1/D5）─────────────────────────
#   前提不成立才 skip：① 插件没加载 ② 请求没到达 provider
#   ③ **最终**错误被额度/5xx 污染（环境问题 ⇒ 不是产品回归）
#   ⚠ **不得**用「没有 retry 事件」当 skip 理由：那是「不再切换」这一核心回归的**症状**
#     （审计 D1：插件不再设置 decision ⇒ 无 retry ⇒ 旧实现直接 skip ⇒ 核心回归被吞掉）。
mf_skip_if_premise_broken() { # $1=tag $2=home $3=场景标签
    local tag="$1" home="$2" ctx="${3:-}"
    local ndjson="$MF_ROOT/$tag.json" err="$MF_ROOT/$tag.err" rc
    rc="$(sed -n 's/^exit_code=//p' "$MF_ROOT/$tag.meta" 2>/dev/null)"
    mf_plugin_loaded "$home" || skip "$ctx：插件未加载（宿主/环境 ⇒ 未判定）"
    # 「请求到达 provider」只在**失败**场景下是前提（成功场景没有 provider 错误）
    if [ "$rc" != "0" ] && ! mf_reached_provider "$ndjson"; then
        skip "$ctx：请求未到达 provider（无 unknown model 错误 ⇒ 未判定）"
    fi
    if mf_final_error_is_quota "$ndjson"; then
        skip "$ctx：最终错误被额度/5xx 污染（环境 ⇒ 未判定，不是产品回归）"
    fi
}

# 对照臂**连续**超时计数（成功一次即清零 ⇒ 只抓「连续空转」）
# ⚠ 达到阈值 ⇒ **判红**（不是继续 skip）⇒ token 才有消费者（审计 D6）
mf_note_contrast_timeout() {
    local c="$MF_ROOT/contrast-timeouts" n=0
    [ -f "$c" ] && n="$(cat "$c" 2>/dev/null || echo 0)"
    case "$n" in ''|*[!0-9]*) n=0 ;; esac
    n=$((n + 1))
    printf '%s' "$n" > "$c"
    if [ "$n" -ge 2 ]; then
        printf 'MODEL-FALLBACK-CONTRAST-TIMEOUT\n' > "$MF_ROOT/MODEL-FALLBACK-CONTRAST-TIMEOUT.token"
    fi
    printf '%s' "$n"
}
mf_reset_contrast_timeout() { printf '0' > "$MF_ROOT/contrast-timeouts"; }

# ════════════════════════════════════════════════════════════════════════
# MF-1（主臂）：链首不可用 ⇒ 链推进 ⇒ 会话完成
# ════════════════════════════════════════════════════════════════════════
@test "MF-1（主臂）链首模型不可用 ⇒ 降级链推进到链次 ⇒ 会话完成（完成态四件套）" {
    local home h_before
    home="$(mf_hermetic_home mf1)"
    h_before="$(mf_real_config_hash)"
    run mf_run mf1 "$home" "$MF_MAIN_TIMEOUT" "$MF_INVALID_ID" "$MF_VALID_ID" "$MF_INVALID_ID"
    # 前提不成立才 skip；前提成立而「不再切换」⇒ 落到下面断言 ⇒ **红**（审计 D1）
    mf_skip_if_premise_broken mf1 "$home" "MF-1"

    # 完成态四件套：rc=0 ∧ 有 text ∧ **成功** switch 恰 1 条 ∧ give up 0 条
    [ "$(cat "$MF_ROOT/mf1.meta")" = "exit_code=0" ]
    mf_has_text "$MF_ROOT/mf1.json"
    [ "$(mf_switch_lines "$home")" = "1" ]
    # 端点：确实从链首切到了链次（不是切去别的候选）
    mf_switched_to "$home" "$MF_PROVIDER/$MF_INVALID_ID" "$MF_PROVIDER/$MF_VALID_ID"
    [ "$(mf_giveup_lines "$home")" = "0" ]
    # hermetic 自证：真配置**逐字节未变**（测试链没写进活配置）
    [ "$h_before" = "$(mf_real_config_hash)" ]
}

# ════════════════════════════════════════════════════════════════════════
# MF-2（对照臂）：链长 1 ⇒ 插件早退 ⇒ 宿主默认行为 ⇒ 错误终止、零 switch
# ════════════════════════════════════════════════════════════════════════
@test "MF-2（对照臂）链长 1 ⇒ 插件不碰 decision ⇒ 会话以错误终止且零 switch 行" {
    local home h_before
    home="$(mf_hermetic_home mf2)"
    h_before="$(mf_real_config_hash)"
    run mf_run mf2 "$home" "$MF_CONTRAST_TIMEOUT" "$MF_INVALID_ID" "" "$MF_INVALID_ID"
    # 档④：对照臂**超时** ⇒ 未判定 ⇒ skip；**连续** 2 次 ⇒ 判红（token 落地，防空转）
    if [ "$status" -eq 124 ]; then
        local n; n="$(mf_note_contrast_timeout)"
        if [ "$n" -ge 2 ]; then
            false "对照臂连续超时 ${n} 次（token MODEL-FALLBACK-CONTRAST-TIMEOUT 已登记）⇒ 判红（防空转）"
        fi
        skip "MF-2：对照臂超时（未判定 ⇒ skip；连续 ${n} 次）"
    fi
    mf_reset_contrast_timeout
    mf_skip_if_premise_broken mf2 "$home" "MF-2"

    # 插件早退 ⇒ **不得**出现 give up（链耗尽才会 give up ⇒ 那是早退失效，审计 D2）
    [ "$(mf_giveup_lines "$home")" = "0" ]
    # 早退 ⇒ 宿主**不重试**（当前宿主契约：直接失败）
    ! mf_had_retry "$MF_ROOT/mf2.json"
    # 终态：错误终止（rc≠0、无 text、错误形态 = provider 明确回了「模型不存在」）
    [ "$(cat "$MF_ROOT/mf2.meta")" != "exit_code=0" ]
    ! mf_has_text "$MF_ROOT/mf2.json"
    [ "$(mf_last_error_field "$MF_ROOT/mf2.json" type)" = "provider.invalid-request" ]
    [ "$(mf_last_error_field "$MF_ROOT/mf2.json" status)" = "400" ]
    mf_reached_provider "$MF_ROOT/mf2.json"
    # 零 switch（链长 1 ⇒ 插件早退）
    [ "$(mf_switch_lines "$home")" = "0" ]
    [ "$h_before" = "$(mf_real_config_hash)" ]
}

# ════════════════════════════════════════════════════════════════════════
# MF-3（变红 a）：链次也不可用 ⇒ 有 switch ∧ 有 give up ∧ 无完成态
# ════════════════════════════════════════════════════════════════════════
@test "MF-3（变红 a）链次同样不可用 ⇒ 有 switch 行 ∧ 有 give up 行 ∧ 无完成态" {
    local home h_before
    home="$(mf_hermetic_home mf3)"
    h_before="$(mf_real_config_hash)"
    run mf_run mf3 "$home" "$MF_MAIN_TIMEOUT" "$MF_INVALID_ID" "$MF_INVALID_ID2" "$MF_INVALID_ID"
    mf_skip_if_premise_broken mf3 "$home" "MF-3"

    # 超时不算「以错误终止」（审计 D4）：超时 ⇒ 未判定
    [ "$status" -ne 124 ]
    # 切了（端点 = 第二个无效 id），但兜底也不可用 ⇒ 放弃 ⇒ 无完成态
    mf_switched_to "$home" "$MF_PROVIDER/$MF_INVALID_ID" "$MF_PROVIDER/$MF_INVALID_ID2"
    [ "$(mf_giveup_lines "$home")" -ge 1 ]
    ! mf_has_text "$MF_ROOT/mf3.json"
    [ "$(cat "$MF_ROOT/mf3.meta")" != "exit_code=0" ]
    # 最终错误来自**第二个**无效 id
    mf_last_error_field "$MF_ROOT/mf3.json" message | grep -q "$MF_INVALID_ID2"
    [ "$h_before" = "$(mf_real_config_hash)" ]
}

# ════════════════════════════════════════════════════════════════════════
# MF-4（变红 b）：链首本身可用 ⇒ 零 switch ∧ 在链首完成
# ════════════════════════════════════════════════════════════════════════
@test "MF-4（变红 b）链首模型可用 ⇒ 零 switch 行 ∧ 在链首完成（不该切时就不切）" {
    local home h_before
    home="$(mf_hermetic_home mf4)"
    h_before="$(mf_real_config_hash)"
    run mf_run mf4 "$home" "$MF_MAIN_TIMEOUT" "$MF_VALID_ID" "$MF_INVALID_ID" "$MF_VALID_ID"
    mf_skip_if_premise_broken mf4 "$home" "MF-4"

    [ "$(cat "$MF_ROOT/mf4.meta")" = "exit_code=0" ]
    mf_has_text "$MF_ROOT/mf4.json"
    [ "$(mf_switch_lines "$home")" = "0" ]
    [ "$(mf_giveup_lines "$home")" = "0" ]
    [ "$h_before" = "$(mf_real_config_hash)" ]
}

# ════════════════════════════════════════════════════════════════════════
# MF-5（变红 c）：对照臂反向 —— 链首可用 ⇒ 零 switch ∧ 完成态
# ════════════════════════════════════════════════════════════════════════
@test "MF-5（变红 c）对照臂反向：链长 1 且链首可用 ⇒ 零 switch 行 ∧ 会话完成" {
    local home h_before
    home="$(mf_hermetic_home mf5)"
    h_before="$(mf_real_config_hash)"
    run mf_run mf5 "$home" "$MF_MAIN_TIMEOUT" "$MF_VALID_ID" "" "$MF_VALID_ID"
    mf_skip_if_premise_broken mf5 "$home" "MF-5"

    [ "$(cat "$MF_ROOT/mf5.meta")" = "exit_code=0" ]
    mf_has_text "$MF_ROOT/mf5.json"
    [ "$(mf_switch_lines "$home")" = "0" ]
    [ "$(mf_giveup_lines "$home")" = "0" ]
    [ "$h_before" = "$(mf_real_config_hash)" ]
}
