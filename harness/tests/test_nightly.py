import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "nightly.sh"


def _synthetic_db(path: Path) -> None:
    """与 `test_metrics._mk_db` 同 schema（session_v2 + session_message）。"""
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
        """)
    conn.executemany("INSERT INTO session_v2 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("r1", None, "build", '{"id":"m1"}', 1.0, 10, 5, 0, 0, 0, 1000, 2000, "succeeded"),
        ("r2", None, "oracle", '{"id":"m3"}', None, 1, 1, 0, 0, 0, 3000, 3500, None),
    ])
    conn.execute("INSERT INTO session_message VALUES (?,?,?)",
                 ("r1", "assistant", json.dumps({"content": [
                     {"type": "tool", "name": "edit",
                      "state": {"status": "error", "error": "boom", "input": {}}}]})))
    conn.commit()
    conn.close()


class NightlyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nightly-"))
        self.state = self.tmp / "state"
        self.state.mkdir()

    def _env(self, extra=None):
        env = dict(os.environ)
        env["HARNESS_STATE_ROOT"] = str(self.state)
        env.pop("HARNESS_NIGHTLY_SNAPSHOT", None)
        env.update(extra or {})
        return env

    def _run(self, extra=None):
        return subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True,
                              env=self._env(extra), cwd=str(REPO))

    def _runs(self):
        return sorted((self.state / "runs").glob("*/run-manifest.json"))

    def test_no_db_nonzero_and_nodata_marker(self):
        """无 opencode.db ⇒ rc≠0 + 「无数据」标记 + **不产出 run 目录**（空报告冒充绿 = 违 §5）。"""
        proc = self._run({"OPENCODE_DB": str(self.tmp / "missing.db")})
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        marker = self.state / "nightly-nodata.json"
        self.assertTrue(marker.exists())
        self.assertEqual(json.loads(marker.read_text())["kind"], "nightly-nodata")
        self.assertEqual(self._runs(), [])

    def test_fixed_snapshot_double_run_byte_equal(self):
        """行为判据（ADR-0005 §4 ①）：固定快照两次运行 metrics.json **字节一致**。

        ⚠ 判据钉在 metrics.json 内容上——两次运行的 run 目录名/`generated_at` 必然不同，
        「整目录字节一致」是不成立的强命题；该限定如实写进测试名与验收报告。
        ⚠ 两次跑用**不同 state 根**（`_run_dir` 是秒级时间戳，同秒会撞名覆盖）。
        """
        db = self.tmp / "opencode.db"
        _synthetic_db(db)
        first = self._run({"OPENCODE_DB": str(db)})
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        snaps = sorted((self.state / "snapshots").glob("*.db"))
        self.assertEqual(len(snaps), 1, "首轮应产恰好一个快照")
        state2 = self.tmp / "state2"
        state2.mkdir()
        second = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True,
                                env=self._env({"HARNESS_NIGHTLY_SNAPSHOT": str(snaps[0]),
                                               "HARNESS_STATE_ROOT": str(state2)}),
                                cwd=str(REPO))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        m1 = sorted(self.state.glob("runs/*/metrics.json"))
        m2 = sorted(state2.glob("runs/*/metrics.json"))
        self.assertEqual(len(m1), 1)
        self.assertEqual(len(m2), 1)
        self.assertEqual(m1[0].read_bytes(), m2[0].read_bytes(),
                         "固定快照两次运行 metrics.json 必须字节一致")

    def test_unarmed_follows_real_capability_selection(self):
        """关系式（不钉集大小——B/容器期首条 capability case 落地日自动随动）：
        夜间产物的 size == `select_by_tier(真实集, capability)` ∧ armed == (size>0) ∧
        real_sampling 恒 blocked（不得用「门存在」冒充「门会跑真跑」）。"""
        sys.path.insert(0, str(REPO))
        from harness.eval import cases as cases_mod  # noqa: E402
        db = self.tmp / "opencode.db"
        _synthetic_db(db)
        proc = self._run({"OPENCODE_DB": str(db)})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        run = self._runs()[-1].parent
        cap = json.loads((run / "nightly-capability.json").read_text())
        expect = set(cases_mod.select_by_tier(REPO / "harness" / "criteria" / "cases", "capability"))
        self.assertEqual(cap["capability_set_size"], len(expect))
        self.assertEqual(cap["armed"], bool(expect))
        self.assertTrue(cap["real_sampling"].startswith("blocked"))
        self.assertFalse(cap["failed_ids"])

    def test_window_state_written_comparable_next(self):
        """窗口段接线：夜间运行写 `runs/window-state.json`（schema 版本 + 本周条目）。"""
        db = self.tmp / "opencode.db"
        _synthetic_db(db)
        proc = self._run({"OPENCODE_DB": str(db)})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        ws = self.state / "runs" / "window-state.json"
        self.assertTrue(ws.exists())
        state = json.loads(ws.read_text())
        self.assertEqual(state["schema_version"], 1)
        self.assertEqual(len(state["windows"]), 1)

    def test_broken_cases_dir_fails_red(self):
        """判别力：坏 capability case（no-op 也过）进入选集 ⇒ 夜间 rc=1，不是静默绿。"""
        from harness.tests._tier_fixture import tier_case, write_cases  # noqa: E402
        cases_dir = self.tmp / "cases"
        broken = tier_case("fx-cap-broken", "capability")
        broken["oracle"]["checks"] = [{"id": "always", "path": "seed.txt", "content_equals": "seed"}]
        broken["mutations"] = [{"actions": [{"type": "write", "path": "extra.md", "content": "x"}],
                                "expect_red": []}]
        write_cases(cases_dir, [broken])
        db = self.tmp / "opencode.db"
        _synthetic_db(db)
        proc = self._run({"OPENCODE_DB": str(db), "HARNESS_CASES_DIR": str(cases_dir)})
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        cap = json.loads((self._runs()[-1].parent / "nightly-capability.json").read_text())
        self.assertIn("fx-cap-broken", cap["failed_ids"])


if __name__ == "__main__":
    unittest.main()
