import io
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness import defect_triage as dt  # noqa: E402

RULES = dt.load_rules()


def _mk_db(
    path: Path,
    *,
    with_messages: bool = True,
    only_unknown: bool = False,
    list_shaped: bool = False,
) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE session_v2 (
            id TEXT PRIMARY KEY, parent_id TEXT, agent TEXT, model TEXT,
            cost REAL, tokens_input INTEGER, tokens_output INTEGER,
            tokens_reasoning INTEGER, tokens_cache_read INTEGER,
            tokens_cache_write INTEGER, time_created INTEGER,
            time_updated INTEGER, idle_outcome TEXT
        );
        CREATE TABLE session_message (
            session_id TEXT, type TEXT, data TEXT
        );
        """
    )
    conn.executemany(
        "INSERT INTO session_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            ("r1", None, "build", "m", 1.0, 10, 5, 0, 0, 0, 1000, 2000, "succeeded"),
            ("r2", None, "build", "m", 1.0, 10, 5, 0, 0, 0, 3000, 4000, "failed"),
        ],
    )
    if not with_messages:
        conn.commit()
        conn.close()
        return

    def tool(name, state):
        return {"type": "tool", "name": name, "state": state}

    parts = []
    if only_unknown:
        parts.append(
            tool(
                "shell",
                {"status": "error", "error": "weird failure", "input": {"command": "ls"}},
            )
        )
    else:
        parts += [
            tool(
                "shell",
                {
                    "status": "error",
                    "error": {"message": "Permission denied: shell", "type": "permission.rejected"},
                    "input": {"command": "ls"},
                },
            ),
            tool(
                "bash",
                {
                    "status": "error",
                    "error": {"message": 'No tool named "bash" is currently available.', "type": "tool.execution"},
                    "input": {"command": "echo hi"},
                },
            ),
            tool(
                "shell",
                {
                    "status": "completed",
                    "input": {"command": "rddf build"},
                    "metadata": {"status": "completed", "truncated": False, "exit": 1},
                    "content": 'Traceback (most recent call last):\n  File "/workspace/main/rdd-workflow/skills/rdd-quick/scripts/x.py", line 1\nKeyError: "x"\n',
                },
            ),
            tool(
                "shell",
                {
                    "status": "completed",
                    "input": {"command": "rddf status"},
                    "metadata": {"status": "completed", "truncated": False, "exit": 0},
                    "content": "ok\n",
                },
            ),
            tool(
                "shell",
                {
                    "status": "completed",
                    "input": {"command": "ls .rddf/foo"},
                    "metadata": {"status": "completed", "truncated": False, "exit": 2},
                    "content": "No such file or directory\n",
                },
            ),
            tool(
                "shell",
                {
                    "status": "completed",
                    "input": {"command": "cd /workspace/main/rdd-workflow && python3 - <<'PY'\nprint(1)\nPY"},
                    "metadata": {"status": "completed", "truncated": False, "exit": 1},
                    "content": 'Traceback (most recent call last):\n  File "<stdin>", line 1, in <module>\nNameError: x\n',
                },
            ),
        ]
    if list_shaped:
        # 真库形态：工具输出是分段数组（引号会被 JSON 转义）
        parts.append(
            {
                "type": "tool",
                "name": "shell",
                "state": {
                    "status": "completed",
                    "input": {"command": "cd /workspace/main/rdd-workflow && python3 - <<'PY'\nprint(1)\nPY"},
                    "metadata": {"status": "completed", "truncated": False, "exit": 1},
                    "content": [
                        {"type": "text", "text": 'Traceback (most recent call last):\n  File "<stdin>", line 44, in <module>\nNameError: x\n'}
                    ],
                },
            }
        )
    conn.execute(
        "INSERT INTO session_message VALUES (?,?,?)",
        ("r1", "assistant", json.dumps({"content": parts})),
    )
    conn.commit()
    conn.close()


def _mk_db_with_days(path: Path, days_ago: list[int], *, now_iso: str = "2026-12-06T00:00:00+00:00") -> None:
    """造一个「按会话创建日分布」的库：days_ago 里每个天数对应一个 session。

    每个 session 写一条**低错**（bash 无此工具）⇒ 可验证窗口过滤与 last_seen。
    """
    from datetime import datetime, timedelta

    now = datetime.fromisoformat(now_iso)
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE session_v2 (
            id TEXT PRIMARY KEY, parent_id TEXT, agent TEXT, model TEXT,
            cost REAL, tokens_input INTEGER, tokens_output INTEGER,
            tokens_reasoning INTEGER, tokens_cache_read INTEGER,
            tokens_cache_write INTEGER, time_created INTEGER,
            time_updated INTEGER, idle_outcome TEXT
        );
        CREATE TABLE session_message (
            session_id TEXT, type TEXT, data TEXT
        );
        """
    )
    for index, ago in enumerate(days_ago):
        sid = f"s{index}"
        ts = int((now - timedelta(days=ago)).timestamp() * 1000)
        conn.execute(
            "INSERT INTO session_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, None, "build", "m", 1.0, 10, 5, 0, 0, 0, ts, ts, "failed"),
        )
        part = {
            "type": "tool",
            "name": "bash",
            "state": {
                "status": "error",
                "error": {"message": 'No tool named "bash" is currently available.', "type": "tool.execution"},
                "input": {"command": "echo hi"},
            },
        }
        conn.execute(
            "INSERT INTO session_message VALUES (?,?,?)",
            (sid, "assistant", json.dumps({"content": [part]})),
        )
    conn.commit()
    conn.close()


# 治理面 v2.102 前后的 commit-gate 拒绝消息（**同一条规则**下形态不同）
_COMMIT_FORM_MESSAGES = {
    "legacy": (
        "commit-gate: `git commit` 必须**单独成段**（不得与 `;` / `&&` / `||` / `|` / `&` / 换行拼接）"
        "⇒ 拒绝（整串以 `git commit ` 开头会让其余段的 permission 档位全部失效）"
    ),
    "actionable": (
        "commit-gate[compound:cd-prefix]: `git commit` 必须**单独成段**；本串还把目录换掉了 ⇒ 拒绝"
        "（判定对象会错位：门禁按本会话的 **workdir** 判暂存区 / 写集 / 验证命令）\n"
        "  · 形状：段数 2；分隔符 [&&]；commit 在第 2 段；前导段 = cd/pushd\n"
        "  · 下一步：删掉 `cd …`，把目标目录交给 shell 工具的 **workdir** 参数，命令串只留一条 `git commit …`"
    ),
    "other": "commit-gate: 取不到 shell 命令（input 无 `command` 键）⇒ 拒绝（fail-closed）",
}


def _mk_db_commit_form(path: Path) -> None:
    """造一个含三种 commit-gate 拒绝消息的库（治理面修复前 / 修复后 / 其它闭口）。"""
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE session_v2 (
            id TEXT PRIMARY KEY, parent_id TEXT, agent TEXT, model TEXT,
            cost REAL, tokens_input INTEGER, tokens_output INTEGER,
            tokens_reasoning INTEGER, tokens_cache_read INTEGER,
            tokens_cache_write INTEGER, time_created INTEGER,
            time_updated INTEGER, idle_outcome TEXT
        );
        CREATE TABLE session_message (
            session_id TEXT, type TEXT, data TEXT
        );
        """
    )
    for index, (_name, text) in enumerate(_COMMIT_FORM_MESSAGES.items()):
        sid = f"cf{index}"
        ts = 1_000_000 + index
        conn.execute(
            "INSERT INTO session_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, None, "build", "m", 1.0, 10, 5, 0, 0, 0, ts, ts, "failed"),
        )
        part = {
            "type": "tool",
            "name": "shell",
            "state": {
                "status": "error",
                "error": {"message": text, "type": "tool.execution"},
                "input": {"command": "git commit -m x"},
            },
        }
        conn.execute(
            "INSERT INTO session_message VALUES (?,?,?)",
            (sid, "assistant", json.dumps({"content": [part]})),
        )
    conn.commit()
    conn.close()


class RulesTest(unittest.TestCase):
    def test_default_rules_load(self):
        self.assertEqual(RULES["rules_version"], "1")
        self.assertTrue(RULES["rules"])

    def _write(self, data):
        path = Path(tempfile.mkdtemp()) / "rules.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_unknown_class_rejected(self):
        data = json.loads(json.dumps(RULES))
        data["rules"][0]["class"] = "bogus"
        with self.assertRaises(dt.RulesError):
            dt.load_rules(self._write(data))

    def test_unknown_rule_key_rejected(self):
        data = json.loads(json.dumps(RULES))
        data["rules"][0]["extra"] = 1
        with self.assertRaises(dt.RulesError):
            dt.load_rules(self._write(data))

    def test_missing_version_rejected(self):
        data = json.loads(json.dumps(RULES))
        data.pop("rules_version")
        with self.assertRaises(dt.RulesError):
            dt.load_rules(self._write(data))


class ClassifyTest(unittest.TestCase):
    def test_permission_is_design_behavior(self):
        hit = dt.classify_error(RULES, "shell", "permission.rejected", "Permission denied: shell")
        self.assertEqual(hit.cls, "design_behavior")
        self.assertEqual(hit.rule_id, "design.permission")

    def test_no_tool_is_agent_misuse(self):
        hit = dt.classify_error(RULES, "bash", "tool.execution", 'No tool named "bash"')
        self.assertEqual(hit.cls, "agent_misuse")
        self.assertEqual(hit.rule_id, "misuse.no-tool")

    def test_role_gate_contract_message(self):
        """上游新诊断消息形态（role-gate[contract]:）必须判为 product_defect，不得漏到 unknown。"""
        msg = (
            "role-gate[contract]: 无法从 edit 的参数解析目标路径 ⇒ 拒绝写类调用（fail-closed）\n"
            " · input 类型 = object"
        )
        hit = dt.classify_error(RULES, "edit", "unknown", msg)
        self.assertEqual(hit.cls, "product_defect")
        self.assertEqual(hit.rule_id, "product.role-gate-contract")

    def test_unknown_fallback(self):
        hit = dt.classify_error(RULES, "shell", "", "totally new failure")
        self.assertEqual(hit.cls, "unknown")
        self.assertTrue(hit.rule_id.startswith("fallback.unknown"))

    def test_message_is_secondary_only(self):
        # 同 error_type，但 message 不命中 ⇒ 不应用 misuse 规则
        hit = dt.classify_error(RULES, "bash", "tool.execution", "something else")
        self.assertEqual(hit.cls, "unknown")


class CommitFormVariantTest(unittest.TestCase):
    """DF-007 闭环的**变体维度**（附加维度；规则 id 与计数口径**不变**）。

    设计约束：不得把 `misuse.commit-form` **拆成多条规则** —— 拆了旧形态的计数会
    「因为规则被拆」而归零 ⇒ 拿掉温度计说退烧（跨仓闭环 SOP §1）。
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / "cf.sqlite"
        _mk_db_commit_form(self.db)

    def test_message_variant_helper(self):
        self.assertEqual(
            dt.message_variant(_COMMIT_FORM_MESSAGES["actionable"]),
            "actionable:compound:cd-prefix",
        )
        self.assertEqual(dt.message_variant(_COMMIT_FORM_MESSAGES["legacy"]), "legacy-compound")
        self.assertEqual(dt.message_variant(_COMMIT_FORM_MESSAGES["other"]), "other-commit-gate")
        # 与 commit-gate 无关的消息 ⇒ 空串（不污染该维度）
        self.assertEqual(dt.message_variant("Permission denied: shell"), "")
        self.assertEqual(dt.message_variant(""), "")

    def test_commit_form_variant_split(self):
        face = dt.collect_error_face(self.db, RULES)
        items = [i for i in face["items"] if i["rule_id"] == "misuse.commit-form"]
        self.assertEqual(len(items), 3)
        for item in items:
            # ⚠ **同一条规则**（口径未拆）⇒ 计数连续
            self.assertEqual(item["rule_id"], "misuse.commit-form")
            self.assertTrue(item["message_variant"])
        agg = face["by_rule"]["misuse.commit-form"]
        self.assertEqual(agg["count_total"], 3)
        self.assertEqual(agg["variants"]["legacy-compound"], 1)
        self.assertEqual(agg["variants"]["actionable:compound:cd-prefix"], 1)
        self.assertEqual(agg["variants"]["other-commit-gate"], 1)
        self.assertEqual(agg["variants_total"], agg["variants"])  # since_days=0 ⇒ 两口径一致

    def test_by_rule_not_truncated_by_top_n(self):
        face = dt.collect_error_face(self.db, RULES, top_n=1)
        self.assertEqual(len(face["items"]), 1)
        # 聚合是**全量**口径（不受展示条数截断影响）
        self.assertEqual(face["by_rule"]["misuse.commit-form"]["count_total"], 3)

    def test_commit_form_rule_not_split(self):
        """回归：不得把 commit-form 拆成多条规则（拆了 ⇒ 旧形态计数假归零）。"""
        ids = [r["rule_id"] for r in RULES["rules"] if "commit-form" in r["rule_id"]]
        self.assertEqual(ids, ["misuse.commit-form"])

    def test_low_error_items_carry_variant(self):
        face = dt.collect_error_face(self.db, RULES)
        low = dt.build_low_error_list(face, dt.collect_exit_face(self.db, RULES))
        commit_form = [item for item in low if item["rule_id"] == "misuse.commit-form"]
        self.assertTrue(commit_form)
        for item in commit_form:
            self.assertIn("message_variant", item)
            self.assertTrue(item["message_variant"])


class CommitFormVerdictTest(unittest.TestCase):
    """DF-007 closure 的**两条判据**（纯函数；**不可合并**）。

    ① 机制部署（`legacy-compound == 0`）：**弱判据** —— 旧样本出窗后自动满足，
       只证明消息层已上线，**不证明** agent 学会了合规形态。
    ② agent 行为（`legacy-compound + actionable:* <= 5`）：**真主判据**。
    `other-commit-gate` 不纳入（别的形态 ⇒ 不会归零 ⇒ 纳入会把判据做废）。
    """

    @staticmethod
    def _by_rule(legacy=0, actionable=0, other=0):
        variants = {}
        if legacy:
            variants["legacy-compound"] = legacy
        if other:
            variants["other-commit-gate"] = other
        if actionable:
            variants["actionable:compound:cd-prefix"] = actionable
        return {
            "misuse.commit-form": {
                "variants": variants,
                "count_in_window": legacy + actionable + other,
            }
        }

    def test_both_pass_when_no_compound_rejection(self):
        v = dt.commit_form_verdict(self._by_rule())
        self.assertTrue(v["mechanism"]["ok"])
        self.assertTrue(v["behavior"]["ok"])
        self.assertTrue(v["ok"])

    def test_mechanism_fails_while_legacy_present(self):
        v = dt.commit_form_verdict(self._by_rule(legacy=115))
        self.assertFalse(v["mechanism"]["ok"])
        self.assertFalse(v["behavior"]["ok"])  # 115 > 5
        self.assertFalse(v["ok"])
        self.assertEqual(v["mechanism"]["value"], 115)

    def test_behavior_counts_legacy_plus_actionable(self):
        v = dt.commit_form_verdict(self._by_rule(actionable=4))
        self.assertTrue(v["mechanism"]["ok"])
        self.assertTrue(v["behavior"]["ok"])  # 4 <= 5
        v2 = dt.commit_form_verdict(self._by_rule(actionable=6))
        self.assertFalse(v2["behavior"]["ok"])  # 6 > 5
        self.assertFalse(v2["ok"])

    def test_other_commit_gate_is_excluded(self):
        v = dt.commit_form_verdict(self._by_rule(other=999))
        self.assertTrue(v["ok"])
        self.assertEqual(v["excluded"]["other-commit-gate"], 999)
        self.assertEqual(v["behavior"]["value"], 0)

    def test_report_carries_verdict(self):
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "cf.sqlite"
        _mk_db_commit_form(db)
        error_face, exit_face = dt.collect_faces(db, RULES)
        report = dt.build_report(
            RULES,
            error_face,
            exit_face,
            reproducible=False,
            stale=False,
            window=error_face.get("window") or {},
            now=dt.datetime.now(dt.timezone.utc),
            rules_sha="",
        )
        self.assertIn("commit_form_verdict", report)
        self.assertIn("mechanism", report["commit_form_verdict"])
        self.assertIn("behavior", report["commit_form_verdict"])


#: DF-009 的误拒文案（治理面 v2.104 修掉的那一类：闭口字母出现在**带值短选项之后**）
_DF009_MISREJECT_MESSAGES = {
    # 值里含 i ⇒ 旧实现误报 `-i`
    "m_i": (
        "commit-gate: 提交形态 `-i`（含簇写法 `-mfix: one`）"
        "⇒ 实际提交内容集 ≠ 暂存区 ⇒ 拒绝（门禁不可判定）"
    ),
    # 值里含 a ⇒ 旧实现误报 `-a`
    "m_a": (
        "commit-gate: 提交形态 `-a`（含簇写法 `-madd option to parser`）"
        "⇒ 实际提交内容集 ≠ 暂存区 ⇒ 拒绝（门禁不可判定）"
    ),
    # 值里含 o ⇒ 旧实现误报 `-o`
    "m_o": (
        "commit-gate: 提交形态 `-o`（含簇写法 `-mshort`）"
        "⇒ 实际提交内容集 ≠ 暂存区 ⇒ 拒绝（门禁不可判定）"
    ),
}

#: **真闭口**形态（闭口字母在带值选项**之前**或簇内无带值选项 ⇒ **不是** DF-009 误拒）
_DF009_TRUE_CLOSED_MESSAGES = {
    "a": (
        "commit-gate: 提交形态 `-a`（含簇写法 `-a`）"
        "⇒ 实际提交内容集 ≠ 暂存区 ⇒ 拒绝（门禁不可判定）"
    ),
    "am": (
        "commit-gate: 提交形态 `-a`（含簇写法 `-am`）"
        "⇒ 实际提交内容集 ≠ 暂存区 ⇒ 拒绝（门禁不可判定）"
    ),
    "long_all": "commit-gate: 提交形态 `--all` ⇒ 实际提交内容集 ≠ 暂存区 ⇒ 拒绝（门禁不可判定）",
}


class Df009VariantTest(unittest.TestCase):
    """DF-009 闭环的**变体维度 + 独立判据**（**不改**规则表、不动 DF-007 的两条判据）。

    设计约束（DF-007 的教训）：**不得**把 `misuse.commit-form` 拆成多条规则
    ⇒ DF-009 的信号只能作为**同一条规则下的附加变体**（⇒ 计数口径连续）。
    """

    def test_misreject_messages_split_into_df009_variant(self):
        for name, text in _DF009_MISREJECT_MESSAGES.items():
            with self.subTest(name=name):
                self.assertEqual(
                    dt.message_variant(text),
                    "misreject:df009-closed-form",
                )

    def test_true_closed_forms_not_classified_as_misreject(self):
        """真闭口（`-a` / `-am` / `--all`）**不得**被误判成 DF-009 误拒。"""
        for name, text in _DF009_TRUE_CLOSED_MESSAGES.items():
            with self.subTest(name=name):
                self.assertEqual(dt.message_variant(text), "other-commit-gate")

    def test_df007_variants_unaffected(self):
        """DF-007 的两条判据**数值不受** DF-009 变体影响（独立 ⇒ 不放宽也不收紧）。"""
        self.assertEqual(
            dt.message_variant(_COMMIT_FORM_MESSAGES["actionable"]),
            "actionable:compound:cd-prefix",
        )
        self.assertEqual(dt.message_variant(_COMMIT_FORM_MESSAGES["legacy"]), "legacy-compound")
        self.assertEqual(dt.message_variant(_COMMIT_FORM_MESSAGES["other"]), "other-commit-gate")

    def test_df009_verdict_pass_when_absent(self):
        v = dt.df009_verdict({})
        self.assertTrue(v["ok"])
        self.assertEqual(v["value"], 0)

    def test_df009_verdict_fails_when_present(self):
        v = dt.df009_verdict(
            {
                "misuse.commit-form": {
                    "variants": {"misreject:df009-closed-form": 3},
                }
            }
        )
        self.assertFalse(v["ok"])
        self.assertEqual(v["value"], 3)

    def test_df009_verdict_does_not_touch_df007_verdict(self):
        """同一份 by_rule 下：DF-009 的误拒计入**不影响** DF-007 的两条判据。"""
        by_rule = {
            "misuse.commit-form": {
                "variants": {
                    "legacy-compound": 0,
                    "actionable:compound:cd-prefix": 2,
                    "other-commit-gate": 7,
                    "misreject:df009-closed-form": 5,
                },
            }
        }
        df007 = dt.commit_form_verdict(by_rule)
        df009 = dt.df009_verdict(by_rule)
        self.assertTrue(df007["ok"])  # DF-007 判据不受 DF-009 样本影响
        self.assertEqual(df007["behavior"]["value"], 2)
        self.assertEqual(df007["excluded"]["other-commit-gate"], 7)
        self.assertFalse(df009["ok"])
        self.assertEqual(df009["value"], 5)

    def test_report_carries_df009_verdict(self):
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "cf.sqlite"
        _mk_db_commit_form(db)
        error_face, exit_face = dt.collect_faces(db, RULES)
        report = dt.build_report(
            RULES,
            error_face,
            exit_face,
            reproducible=False,
            stale=False,
            window=error_face.get("window") or {},
            now=dt.datetime.now(dt.timezone.utc),
            rules_sha="",
        )
        self.assertIn("df009_verdict", report)
        self.assertIn("ok", report["df009_verdict"])

    def test_rules_table_unchanged(self):
        """DF-009 **不动**规则表 ⇒ `rules_version` / `rules_sha256` 不变 ⇒ 历史计数连续。"""
        ids = [r["rule_id"] for r in RULES["rules"] if "commit-form" in r["rule_id"]]
        self.assertEqual(ids, ["misuse.commit-form"])


class AttributionTest(unittest.TestCase):
    def test_rdd_command_matches(self):
        self.assertTrue(dt.is_rdd_workflow_command("rddf build"))
        self.assertTrue(dt.is_rdd_workflow_command("bash ~/.agents/skills/rdd-quick/scripts/x.py"))
        self.assertTrue(dt.is_rdd_workflow_command("bash skills/_lib/archive.sh"))

    def test_state_dir_and_project_name_excluded(self):
        self.assertFalse(dt.is_rdd_workflow_command("ls .rddf/foo"))
        self.assertFalse(dt.is_rdd_workflow_command("cd /workspace/main/rdd-workflow-e2e && ls"))

    def test_agent_scratch_excluded(self):
        self.assertTrue(dt.is_agent_scratch('Traceback (most recent call last):\n  File "<stdin>", line 1'))
        self.assertTrue(dt.is_agent_scratch('Traceback (most recent call last):\n  File "<string>", line 3'))
        self.assertTrue(dt.is_agent_scratch('Traceback (most recent call last):\n  File "/tmp/opencode/a.py", line 1'))
        self.assertFalse(dt.is_agent_scratch('Traceback (most recent call last):\n  File "/repo/skills/x.py", line 1'))


class FacesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / "db.sqlite"
        _mk_db(self.db)

    def test_error_face(self):
        face = dt.collect_error_face(self.db, RULES)
        rules = {item["rule_id"] for item in face["items"]}
        self.assertIn("design.permission", rules)
        self.assertIn("misuse.no-tool", rules)

    def test_exit_face_filters(self):
        face = dt.collect_exit_face(self.db, RULES)
        self.assertEqual(face["calls"], 2)  # rddf build + rddf status
        self.assertEqual(face["nonzero"], 1)  # 只算产品脚本的 exit 1
        self.assertEqual(face["items"][0]["class"], "product_defect")
        self.assertEqual(face["items"][0]["rule_id"], "product.exit-traceback")

    def test_exit_face_skips_list_shaped_inline_script(self):
        """真库形态：state.content 是分段数组；代理 inline 脚本必须被排除。"""
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "list_shape.sqlite"
        _mk_db(db, list_shaped=True)
        face = dt.collect_exit_face(db, RULES)
        self.assertEqual(face["nonzero"], 1)  # 只有产品脚本那条计入
        self.assertEqual(face["items"][0]["rule_id"], "product.exit-traceback")

    def test_blocked_on_empty_messages(self):
        db = self.tmp / "empty.sqlite"
        _mk_db(db, with_messages=False)
        face_e = dt.collect_error_face(db, RULES)
        face_x = dt.collect_exit_face(db, RULES)
        self.assertEqual(dt.assess_input(face_e, face_x)["status"], "blocked")

    def test_needs_review_on_high_unknown(self):
        db = self.tmp / "unknown.sqlite"
        _mk_db(db, only_unknown=True)
        fe = dt.collect_error_face(db, RULES)
        fx = dt.collect_exit_face(db, RULES)
        report = dt.build_report(
            RULES, fe, fx, reproducible=True, stale=False, window={"start": "a", "end": "b"},
            now=dt._parse_dt("2026-12-05T00:00:00+00:00"),
        )
        self.assertTrue(report["needs_review"])


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / "db.sqlite"
        _mk_db(self.db)

    def test_redact(self):
        value = dt.redact("/home/ubuntu/secret sk-abcdef123456")
        self.assertIn("<home>", value)
        self.assertNotIn("/home/ubuntu", value)
        self.assertIn("[REDACTED:token]", value)

    def test_low_error_fields(self):
        fe = dt.collect_error_face(self.db, RULES)
        fx = dt.collect_exit_face(self.db, RULES)
        low = dt.build_low_error_list(fe, fx)
        self.assertTrue(low)
        item = low[0]
        for key in ("error_type", "sample", "count", "denominators", "repro", "repro_kind", "owner", "fix_surface", "requires_approval"):
            self.assertIn(key, item)

    def test_cli_json_and_reproducible(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = dt.main(
                [
                    "--db", str(self.db), "--json",
                    "--snapshot-window", "2026-12-01T00:00:00+00:00", "2026-12-05T00:00:00+00:00",
                    "--now", "2026-12-05T01:00:00+00:00",
                ]
            )
        self.assertEqual(rc, 0)
        report = json.loads(buf.getvalue())
        self.assertTrue(report["reproducible"])
        self.assertFalse(report["stale"])
        self.assertEqual(report["rules_version"], "1")
        self.assertEqual(len(report["rules_sha256"]), 64)

    def test_record_file_is_append_only(self):
        record = self.tmp / "runs.jsonl"
        for _ in range(2):
            with redirect_stdout(io.StringIO()):
                rc = dt.main(["--db", str(self.db), "--json", "--record-file", str(record)])
            self.assertEqual(rc, 0)
        lines = record.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0])["rules_version"], "1")

    def test_cli_blocked(self):
        db = self.tmp / "empty.sqlite"
        _mk_db(db, with_messages=False)
        err = io.StringIO()
        with redirect_stderr(err):
            rc = dt.main(["--db", str(db), "--json"])
        self.assertEqual(rc, 2)
        self.assertIn("blocked", err.getvalue())


if __name__ == "__main__":
    unittest.main()


def _mk_db_with_part_carrier(path: Path) -> None:
    """造一个含**新载体** `session_part` 的库（近期活动的真实载体）。"""
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE session_v2 (
            id TEXT PRIMARY KEY, parent_id TEXT, agent TEXT, model TEXT,
            cost REAL, tokens_input INTEGER, tokens_output INTEGER,
            tokens_reasoning INTEGER, tokens_cache_read INTEGER,
            tokens_cache_write INTEGER, time_created INTEGER,
            time_updated INTEGER, idle_outcome TEXT
        );
        CREATE TABLE session_message (session_id TEXT, type TEXT, data TEXT);
        CREATE TABLE session_part (
            message_id TEXT, session_id TEXT, ordinal INTEGER, type TEXT,
            call_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT
        );
        """
    )
    ts = 1791806297552
    conn.execute(
        "INSERT INTO session_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("s1", None, "build", "m", 1.0, 10, 5, 0, 0, 0, ts, ts, "failed"),
    )
    part = {
        "type": "tool",
        "id": "call_recent01",
        "name": "bash",
        "state": {
            "status": "error",
            "error": {"message": 'No tool named "bash" is currently available.', "type": "tool.execution"},
            "input": {"command": "echo hi"},
        },
    }
    conn.execute(
        "INSERT INTO session_part VALUES (?,?,?,?,?,?,?,?)",
        ("m1", "s1", 0, "tool", "call_recent01", ts, ts, json.dumps(part)),
    )
    conn.commit()
    conn.close()


class WindowTest(unittest.TestCase):
    NOW = dt._parse_dt("2026-12-06T00:00:00+00:00")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / "days.sqlite"
        _mk_db_with_days(self.db, [0, 5, 20])

    def test_window_counts_and_last_seen(self):
        face = dt.collect_error_face(self.db, RULES, since_days=14, now=self.NOW)
        self.assertEqual(face["since"], "2026-11-22")
        self.assertEqual(face["items"][0]["count_total"], 3)          # 0 天 + 5 天 + 20 天
        self.assertEqual(face["items"][0]["count_in_window"], 2)     # 窗口内 = 0 天 + 5 天
        self.assertEqual(face["items"][0]["last_seen"], "2026-12-06")
        self.assertEqual(face["denominators"]["errors_in_window"], 2)
        self.assertEqual(face["denominators"]["calls_in_window"], 2)

    def test_since_days_zero_equals_full_window(self):
        face = dt.collect_error_face(self.db, RULES, since_days=0, now=self.NOW)
        self.assertEqual(face["since"], "")
        self.assertEqual(face["items"][0]["count_in_window"], 3)
        self.assertEqual(face["items"][0]["count_total"], 3)

    def test_out_of_window_is_historical_stock(self):
        face = dt.collect_error_face(self.db, RULES, since_days=1, now=self.NOW)
        item = face["items"][0]
        self.assertEqual(item["count_in_window"], 1)   # 只有今天那条
        self.assertEqual(item["count_total"], 3)
        self.assertEqual(item["last_seen"], "2026-12-06")

    def test_report_verdict_none_when_no_recent_low_error(self):
        db = self.tmp / "old.sqlite"
        _mk_db_with_days(db, [20, 21])
        fe = dt.collect_error_face(db, RULES, since_days=14, now=self.NOW)
        fx = dt.collect_exit_face(db, RULES, since_days=14, now=self.NOW)
        report = dt.build_report(
            RULES, fe, fx, reproducible=False, stale=False,
            window={"start": "a", "end": "b"}, now=self.NOW,
        )
        self.assertEqual(report["recent_window"]["verdict"], "none")
        self.assertEqual(report["recent_window"]["low_error_total"], 0)

    def test_report_verdict_present_when_recent_low_error(self):
        fe = dt.collect_error_face(self.db, RULES, since_days=14, now=self.NOW)
        fx = dt.collect_exit_face(self.db, RULES, since_days=14, now=self.NOW)
        report = dt.build_report(
            RULES, fe, fx, reproducible=False, stale=False,
            window={"start": "a", "end": "b"}, now=self.NOW,
        )
        self.assertEqual(report["recent_window"]["verdict"], "present")
        self.assertEqual(report["recent_window"]["low_error_total"], 2)

    def test_cli_since_days_flag(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = dt.main(
                ["--db", str(self.db), "--json", "--since-days", "14",
                 "--now", "2026-12-06T00:00:00+00:00"]
            )
        self.assertEqual(rc, 0)
        report = json.loads(buf.getvalue())
        self.assertEqual(report["recent_window"]["days"], 14)
        self.assertEqual(report["recent_window"]["since"], "2026-11-22")
        self.assertEqual(report["recent_window"]["verdict"], "present")

    def test_rules_reject_bad_recent_window_days(self):
        data = json.loads(json.dumps(RULES))
        data["recent_window_days"] = -1
        path = Path(tempfile.mkdtemp()) / "rules.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(dt.RulesError):
            dt.load_rules(path)

    def test_default_recent_window_days(self):
        self.assertEqual(RULES["recent_window_days"], dt.DEFAULT_RECENT_WINDOW_DAYS)


class CarrierTest(unittest.TestCase):
    """载体覆盖：近期活动在 `session_part`，只读 `session_message` 会漏（known-gaps #30）。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / "carrier.sqlite"
        _mk_db_with_part_carrier(self.db)

    def test_missing_part_table_marks_incomplete(self):
        """库无 session_part 表 ⇒ coverage.complete = false（不得让读者以为已覆盖全量）。"""
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "no_part_table.sqlite"
        _mk_db(db)
        face = dt.collect_error_face(db, RULES)
        self.assertFalse(face["coverage"]["part_table_present"])
        self.assertFalse(face["coverage"]["complete"])

    def test_error_face_sees_part_carrier(self):
        face = dt.collect_error_face(self.db, RULES)
        self.assertEqual(face["coverage"]["session_part"], 1)
        self.assertEqual(face["coverage"]["session_message"], 0)
        self.assertEqual(len(face["items"]), 1)
        self.assertEqual(face["items"][0]["class"], "agent_misuse")

    def test_determinism_same_inputs(self):
        """同一输入两次运行结论一致（AC-4）。"""
        first = dt.collect_error_face(self.db, RULES, since_days=14, now=dt._parse_dt("2026-12-06T00:00:00+00:00"))
        second = dt.collect_error_face(self.db, RULES, since_days=14, now=dt._parse_dt("2026-12-06T00:00:00+00:00"))
        self.assertEqual(
            [(i["rule_id"], i["count"], i["count_in_window"], i["last_seen"]) for i in first["items"]],
            [(i["rule_id"], i["count"], i["count_in_window"], i["last_seen"]) for i in second["items"]],
        )

    def test_coverage_is_reported(self):
        error_face, exit_face = dt.collect_faces(self.db, RULES)
        self.assertIn("coverage", error_face)
        self.assertEqual(error_face["coverage"]["duplicated"], 0)
        self.assertTrue(error_face["coverage"]["complete"])

    def test_duplicate_parts_counted_once(self):
        conn = sqlite3.connect(self.db)
        part = {
            "type": "tool",
            "id": "call_recent01",
            "name": "bash",
            "state": {
                "status": "error",
                "error": {"message": 'No tool named "bash" is currently available.', "type": "tool.execution"},
                "input": {"command": "echo hi"},
            },
        }
        conn.execute(
            "INSERT INTO session_message VALUES (?,?,?)",
            ("s1", "assistant", json.dumps({"content": [part]})),
        )
        conn.commit()
        conn.close()
        face = dt.collect_error_face(self.db, RULES)
        self.assertEqual(face["coverage"]["duplicated"], 1)
        self.assertEqual(face["items"][0]["count"], 1)
