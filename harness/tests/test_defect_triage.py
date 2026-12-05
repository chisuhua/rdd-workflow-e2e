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

    def test_unknown_fallback(self):
        hit = dt.classify_error(RULES, "shell", "", "totally new failure")
        self.assertEqual(hit.cls, "unknown")
        self.assertTrue(hit.rule_id.startswith("fallback.unknown"))

    def test_message_is_secondary_only(self):
        # 同 error_type，但 message 不命中 ⇒ 不应用 misuse 规则
        hit = dt.classify_error(RULES, "bash", "tool.execution", "something else")
        self.assertEqual(hit.cls, "unknown")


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
