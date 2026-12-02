import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import opencode_solver as oc  # noqa: E402

MODEL = "opencode-go/deepseek-v4.1-flash"


class ArgvTest(unittest.TestCase):
    def test_argv_has_auto_and_json(self):
        argv = oc.build_argv(agent="build", model=MODEL, session="s1", prompt="T")
        self.assertIn("--auto", argv)
        self.assertEqual(argv[argv.index("--format") + 1], "json")

    def test_argv_has_no_unsupported_flags(self):
        argv = oc.build_argv(agent="build", model=MODEL, session="s1", prompt="T")
        for bad in ("--archived", "--worktree", "--fork", "--continue"):
            self.assertNotIn(bad, argv, f"仓内零依据的 flag 不应使用: {bad}")

    def test_argv_has_agent_model_session(self):
        argv = oc.build_argv(agent="w0", model=MODEL, session="s9", prompt="P")
        self.assertEqual(argv[argv.index("--agent") + 1], "w0")
        self.assertEqual(argv[argv.index("--model") + 1], MODEL)
        self.assertEqual(argv[argv.index("--session") + 1], "s9")


class EnvTest(unittest.TestCase):
    def test_env_uses_whitelist_and_no_session_poison(self):
        env = oc.build_env(arm="W1", arm_home=Path("/tmp/h"),
                           base_env={"PATH": "/usr/bin", "OPENCODE_GO_KEY": "k",
                                     "OPENCODE_SERVER_URL": "http://x", "UNRELATED": "z"})
        self.assertNotIn("OPENCODE_SERVER_URL", env)
        self.assertNotIn("UNRELATED", env)
        self.assertEqual(env["HOME"], "/tmp/h")

    def test_missing_credentials_exits(self):
        with self.assertRaises(SystemExit):
            oc.build_env(arm="W1", arm_home=Path("/tmp/h"), base_env={"PATH": "/usr/bin"})


class SessionLabelTest(unittest.TestCase):
    def test_label_must_start_with_ses(self):
        """⚠ 实测：非 `ses` 前缀会被宿主直接拒绝（rc=1，且不产生 session）。"""
        with self.assertRaises(ValueError):
            oc.require_session_label("smoke-w1")
        self.assertEqual(oc.require_session_label("ses_abc"), "ses_abc")

    def test_run_rejects_bad_label_before_spawning(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                oc.run(arm="W1", arm_home=Path(tmp), workspace=Path(tmp),
                       model=MODEL, session="bad-label", prompt="T",
                       base_env={"PATH": "/usr/bin", "OPENCODE_GO_KEY": "k"})


class SessionIdTest(unittest.TestCase):
    def test_read_from_first_event_with_session_id(self):
        events = [{"type": "step_start"}, {"type": "step_start", "sessionID": "ses_abc"}]
        self.assertEqual(oc.read_session_id(events), "ses_abc")

    def test_none_when_absent(self):
        self.assertIsNone(oc.read_session_id([{"type": "text"}]))

    def test_parse_events_skips_bad_lines(self):
        events = oc.parse_events('{"a":1}\nnot-json\n{"b":2}\n')
        self.assertEqual(len(events), 2)


class CostTest(unittest.TestCase):
    def _db_with(self, session_id: str, cost) -> Path:
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "oc.db"
        conn = sqlite3.connect(str(db))
        conn.execute("create table session_v2 (id text, cost real)")
        conn.execute("insert into session_v2 values (?, ?)", (session_id, cost))
        conn.commit()
        conn.close()
        return db

    def test_reads_cost(self):
        db = self._db_with("ses_1", 0.00003)
        self.assertAlmostEqual(oc.read_cost_from_db(db, "ses_1"), 0.00003)

    def test_null_cost_returns_none_not_zero(self):
        db = self._db_with("ses_2", None)
        self.assertIsNone(oc.read_cost_from_db(db, "ses_2"))

    def test_missing_db_returns_none(self):
        self.assertIsNone(oc.read_cost_from_db(Path("/nonexistent/x.db"), "ses_x"))

    def test_unknown_session_returns_none(self):
        db = self._db_with("ses_3", 0.5)
        self.assertIsNone(oc.read_cost_from_db(db, "ses_other"))


class NoRealRunTest(unittest.TestCase):
    def test_module_never_invokes_opencode_at_import(self):
        """⚠ 本文件是适配器，**不得**在导入时跑任何东西。"""
        src = Path(oc.__file__).read_text(encoding="utf-8")
        import_lines = [line for line in src.splitlines()
                        if line.strip().startswith(("import ", "from "))]
        self.assertFalse(any("subprocess.run(" in line for line in import_lines))


if __name__ == "__main__":
    unittest.main()
