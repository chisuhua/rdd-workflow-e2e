#!/usr/bin/env bats
# tests/integration/test_model_fallback_runtime.bats
#
# 运行时 E2E：**模型降级链真的推进**（opencode 仓 `plugins/model-fallback.ts` 的 `session.retry` 钩子）。
#
# ── 门控 ──────────────────────────────────────────────────────────────
#   E2E_REAL_RUNTIME 未设置 → 全部用例 skip，bats 退出码 0（默认态，不进 CI）。
#   E2E_REAL_RUNTIME=1      → 用例真正执行（需要真实模型 + 真实宿主）。
#
# ── 被测契约 ──────────────────────────────────────────────────────────
#   MF-1（主臂）链首模型不可用 ⇒ 链真的推进到链次 ⇒ **会话完成**（不是「只说了要切」）。
#   MF-2（对照臂）链长 1 ⇒ 插件早退不碰 decision ⇒ 宿主默认行为 ⇒ 会话**以错误终止**、零 switch。
#   MF-3（变红 a）链次也不可用 ⇒ 有 switch 行 ∧ 有 give up 行 ∧ **无完成态**。
#   MF-4（变红 b）链首本身可用 ⇒ 零 switch 行 ∧ 在链首完成。
#   MF-5（变红 c）对照臂反向：链首可用 ⇒ 零 switch 行 ∧ 完成态（对照臂的「不该切」面）。
#
# ── 断言口径 ──────────────────────────────────────────────────────────
#   只断言**结构化事实**：退出码、NDJSON 事件类型、插件日志行数与格式、文件是否存在。
#   **不断言模型自然语言措辞**。
#
# ── 隔离（hermetic HOME）──────────────────────────────────────────────
#   配置目录 = 真实安装态的**符号链接农场**（`$OC_ROOT` 全部条目，`.git` 除外）
#   ⇒ `plugins/` 被链入 ⇒ **插件真加载**（不链 ⇒ 插件不加载 ⇒ 零 switch 行无法区分
#   「插件没加载」与「钩子没触发」⇒ **假阴性**）。
#   例外（写成**真文件**，不链接）：`opencode.jsonc`（测试专用 provider + 无效 id 声明）
#   与 `model-fallback.json`（测试专用链）⇒ 绝不写进活配置。
#   其余隔离：`env -u OPENCODE_SERVER_URL` + `--standalone` + `OPENCODE_DB` 落 hermetic HOME
#   + `--auto` + `--archived`（会话不进列表）。
#
# ── 探针依据（阶段 A 五问，见 .rddf/reviews/model-fallback-runtime-probe.md）──
#   组合 = `minimax-cn` × 无效 id：失败形态 `provider.invalid-request/400`
#   + 文案含 `unknown model` ⇒ 插件分类 `model-unavailable` ⇒ 换链。
#   ⚠ **文案优先于 status**：若只看 status（400）会被归 `client-error` ⇒ 不降级。
#   对照臂阈值：宿主默认耗时实测 15s ⇒ 探针④×1.5 ≈ 23s ⇒ 实现取 60s。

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
mf_switch_lines() { local f; f="$(mf_log "$1")"; [ -f "$f" ] || { echo 0; return; }; grep -c ' -> ' "$f" 2>/dev/null | head -1; }
mf_giveup_lines() { local f; f="$(mf_log "$1")"; [ -f "$f" ] || { echo 0; return; }; grep -c 'give up' "$f" 2>/dev/null | head -1; }
mf_plugin_loaded() { grep -q 'loaded;' "$(mf_log "$1")" 2>/dev/null; }
mf_has_text() { grep -q '"type":"text"' "$1" 2>/dev/null; }

# 额度 / 5xx 标记（模式表按插件 describeError 的**实际输出**对齐：
#   `provider.quota/429 Allocated quota exceeded`（本仓实测）、`insufficient quota`（带空格）、
#   `provider.rate-limit` / `rate_limit` / `insufficient_quota`（e2e 仓既有表））
mf_quota_marker() {
    grep -qiE 'provider\.rate-limit|rate_limit|insufficient_quota|insufficient quota|provider\.quota|quota exceeded|too many requests' "$@" 2>/dev/null
}

mf_skip_if_out_of_quota() {
    if mf_quota_marker "$@"; then
        skip "provider 额度不足（本用例未判定）"
    fi
}

# ════════════════════════════════════════════════════════════════════════
# MF-1（主臂）：链首不可用 ⇒ 链推进 ⇒ 会话完成
# ════════════════════════════════════════════════════════════════════════
@test "MF-1（主臂）链首模型不可用 ⇒ 降级链推进到链次 ⇒ 会话完成（完成态四件套）" {
    local home
    home="$(mf_hermetic_home mf1)"
    run mf_run mf1 "$home" "$MF_MAIN_TIMEOUT" "$MF_INVALID_ID" "$MF_VALID_ID" "$MF_INVALID_ID"
    mf_skip_if_out_of_quota "$MF_ROOT/mf1.json" "$MF_ROOT/mf1.err"

    # ① 插件真加载（否则「零 switch 行」无法区分「没加载」与「没触发」）
    mf_plugin_loaded "$home" || {
        echo "插件日志缺 loaded; 行：$(cat "$(mf_log "$home")" 2>/dev/null)" >&2
        false
    }
    # ② 完成态四件套：rc=0 ∧ 有 text ∧ switch 恰 1 条 ∧ give up 0 条
    [ "$(cat "$MF_ROOT/mf1.meta")" = "exit_code=0" ]
    mf_has_text "$MF_ROOT/mf1.json"
    [ "$(mf_switch_lines "$home")" = "1" ]
    [ "$(mf_giveup_lines "$home")" = "0" ]
    ! mf_quota_marker "$MF_ROOT/mf1.json" "$MF_ROOT/mf1.err"
}

# ════════════════════════════════════════════════════════════════════════
# MF-2（对照臂）：链长 1 ⇒ 插件早退 ⇒ 宿主默认行为 ⇒ 错误终止、零 switch
# ════════════════════════════════════════════════════════════════════════
@test "MF-2（对照臂）链长 1 ⇒ 插件不碰 decision ⇒ 会话以错误终止且零 switch 行" {
    local home
    home="$(mf_hermetic_home mf2)"
    run mf_run mf2 "$home" "$MF_CONTRAST_TIMEOUT" "$MF_INVALID_ID" "" "$MF_INVALID_ID"
    mf_skip_if_out_of_quota "$MF_ROOT/mf2.json" "$MF_ROOT/mf2.err"

    mf_plugin_loaded "$home"
    # 非 0 退出（以错误终止）
    [ "$(cat "$MF_ROOT/mf2.meta")" != "exit_code=0" ]
    # 零 switch（链长 1 ⇒ 插件早退）
    [ "$(mf_switch_lines "$home")" = "0" ]
    # 且**没有**完成态（没有 text 事件）
    ! mf_has_text "$MF_ROOT/mf2.json"
}

# ════════════════════════════════════════════════════════════════════════
# MF-3（变红 a）：链次也不可用 ⇒ 有 switch ∧ 有 give up ∧ 无完成态
# ════════════════════════════════════════════════════════════════════════
@test "MF-3（变红 a）链次同样不可用 ⇒ 有 switch 行 ∧ 有 give up 行 ∧ 无完成态" {
    local home
    home="$(mf_hermetic_home mf3)"
    run mf_run mf3 "$home" "$MF_MAIN_TIMEOUT" "$MF_INVALID_ID" "$MF_INVALID_ID2" "$MF_INVALID_ID"
    mf_skip_if_out_of_quota "$MF_ROOT/mf3.json" "$MF_ROOT/mf3.err"

    mf_plugin_loaded "$home"
    # 切了，但兜底也不可用 ⇒ 放弃 ⇒ 无完成态
    [ "$(mf_switch_lines "$home")" -ge 1 ]
    [ "$(mf_giveup_lines "$home")" -ge 1 ]
    ! mf_has_text "$MF_ROOT/mf3.json"
    [ "$(cat "$MF_ROOT/mf3.meta")" != "exit_code=0" ]
}

# ════════════════════════════════════════════════════════════════════════
# MF-4（变红 b）：链首本身可用 ⇒ 零 switch ∧ 在链首完成
# ════════════════════════════════════════════════════════════════════════
@test "MF-4（变红 b）链首模型可用 ⇒ 零 switch 行 ∧ 在链首完成（不该切时就不切）" {
    local home
    home="$(mf_hermetic_home mf4)"
    run mf_run mf4 "$home" "$MF_MAIN_TIMEOUT" "$MF_VALID_ID" "$MF_INVALID_ID" "$MF_VALID_ID"
    mf_skip_if_out_of_quota "$MF_ROOT/mf4.json" "$MF_ROOT/mf4.err"

    mf_plugin_loaded "$home"
    [ "$(cat "$MF_ROOT/mf4.meta")" = "exit_code=0" ]
    mf_has_text "$MF_ROOT/mf4.json"
    [ "$(mf_switch_lines "$home")" = "0" ]
    [ "$(mf_giveup_lines "$home")" = "0" ]
}

# ════════════════════════════════════════════════════════════════════════
# MF-5（变红 c）：对照臂反向 —— 链首可用 ⇒ 零 switch ∧ 完成态
# ════════════════════════════════════════════════════════════════════════
@test "MF-5（变红 c）对照臂反向：链长 1 且链首可用 ⇒ 零 switch 行 ∧ 会话完成" {
    local home
    home="$(mf_hermetic_home mf5)"
    run mf_run mf5 "$home" "$MF_MAIN_TIMEOUT" "$MF_VALID_ID" "" "$MF_VALID_ID"
    mf_skip_if_out_of_quota "$MF_ROOT/mf5.json" "$MF_ROOT/mf5.err"

    mf_plugin_loaded "$home"
    [ "$(cat "$MF_ROOT/mf5.meta")" = "exit_code=0" ]
    mf_has_text "$MF_ROOT/mf5.json"
    [ "$(mf_switch_lines "$home")" = "0" ]
    [ "$(mf_giveup_lines "$home")" = "0" ]
}
