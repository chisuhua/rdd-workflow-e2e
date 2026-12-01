"""trial DB 隔离与 credential 注入的单元测试（ADR-0009）。"""

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from harness.eval import trial_db
from harness.tests._tmp import tmp_root


def _make_credential_db(path: Path, rows: int = 3) -> None:
    conn = sqlite3.connect(str(path))
    try:
        conn.execute(
            "create table credential (id TEXT, integration_id TEXT, label TEXT, "
            "value TEXT, active INTEGER)"
        )
        conn.executemany(
            "insert into credential values (?,?,?,?,?)",
            [(f"cred_{i}", "opencode-go", "Default", f"secret-value-{i}", 1)
             for i in range(rows)],
        )
        conn.commit()
    finally:
        conn.close()


class TrialDbPathTests(unittest.TestCase):
    def test_path_is_under_state_root_db_and_unique_per_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "db"
            a = trial_db.trial_db_path(run_id="runA", trial_index=1, root=root)
            b = trial_db.trial_db_path(run_id="runB", trial_index=1, root=root)
            self.assertEqual(a.parent.parent.name, "db")
            self.assertEqual(a.parent.name, "runA")
            self.assertNotEqual(a, b)
            self.assertTrue(str(a).endswith("trial-1.db"))

    def test_empty_run_id_is_rejected(self):
        with self.assertRaises(ValueError):
            trial_db.trial_db_path(run_id="", trial_index=1,
                                   root=tmp_root() / "x")

    def test_chmod_private_is_strict_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope"
            with self.assertRaises(trial_db.PermissionError):
                trial_db.chmod_private(missing)

    def test_chmod_private_sets_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "trial.db"
            target.write_bytes(b"x")
            trial_db.chmod_private(target)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            directory = Path(tmp) / "d"
            directory.mkdir()
            trial_db.chmod_private(directory)
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)


class CredentialSnapshotTests(unittest.TestCase):
    def test_snapshot_reads_rows_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "real.db"
            _make_credential_db(src, rows=3)
            snap = trial_db.read_credential_snapshot(src)
            self.assertEqual(len(snap.rows), 3)
            self.assertIn("value", snap.columns)
            self.assertFalse(Path(str(src) + "-wal").exists())

    def test_snapshot_raises_when_db_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(trial_db.InjectionError):
                trial_db.read_credential_snapshot(Path(tmp) / "nope.db")

    def test_snapshot_raises_when_table_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "real.db"
            conn = sqlite3.connect(str(src))
            conn.execute("create table other (id TEXT)")
            conn.commit()
            conn.close()
            with self.assertRaises(trial_db.InjectionError):
                trial_db.read_credential_snapshot(src)

    def test_inject_writes_all_rows_in_one_transaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "real.db"
            _make_credential_db(src, rows=3)
            target = Path(tmp) / "trial.db"
            _make_credential_db(target, rows=0)
            snap = trial_db.read_credential_snapshot(src)
            n = trial_db.inject_credential(target, snap)
            self.assertEqual(n, 3)
            conn = sqlite3.connect(str(target))
            try:
                self.assertEqual(
                    conn.execute("select count(*) from credential").fetchone()[0], 3)
            finally:
                conn.close()

    def test_inject_raises_when_schema_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "real.db"
            _make_credential_db(src)
            target = Path(tmp) / "trial.db"
            conn = sqlite3.connect(str(target))
            conn.execute("create table credential (id TEXT)")
            conn.commit()
            conn.close()
            snap = trial_db.read_credential_snapshot(src)
            with self.assertRaises(trial_db.InjectionError):
                trial_db.inject_credential(target, snap)

    def test_inject_raises_on_empty_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "real.db"
            _make_credential_db(src, rows=0)
            target = Path(tmp) / "trial.db"
            _make_credential_db(target, rows=0)
            snap = trial_db.read_credential_snapshot(src)
            with self.assertRaises(trial_db.InjectionError):
                trial_db.inject_credential(target, snap)

    def test_values_filters_short_values(self):
        snap = trial_db.CredentialSnapshot(columns=("value",),
                                           rows=(("long-secret-value-123456",), ("short",)))
        self.assertEqual(snap.values(), ("long-secret-value-123456",))

    def test_snapshot_keeps_every_provider_row(self):
        """AC-9：多 provider **整表**复制（不得只取一个 provider）。"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "real.db"
            conn = sqlite3.connect(str(src))
            conn.execute("create table credential (id TEXT, integration_id TEXT, "
                         "label TEXT, value TEXT, active INTEGER)")
            conn.executemany(
                "insert into credential values (?,?,?,?,?)",
                [(f"cred_{i}", f"provider-{i % 4}", "Default", f"value-{i}", 1)
                 for i in range(10)],
            )
            conn.commit()
            conn.close()
            target = Path(tmp) / "trial.db"
            _make_credential_db(target, rows=0)
            snap = trial_db.read_credential_snapshot(src)
            self.assertEqual(len(snap.rows), 10)
            self.assertEqual(len({r[1] for r in snap.rows}), 4)
            self.assertEqual(trial_db.inject_credential(target, snap), 10)


class CleanupAndScanTests(unittest.TestCase):
    def test_cleanup_removes_db_and_sidecars(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "trial-1.db"
            db.write_bytes(b"x")
            for suffix in ("-wal", "-shm", "-journal"):
                Path(str(db) + suffix).write_bytes(b"x")
            removed = trial_db.cleanup_trial_db(db)
            self.assertEqual(len(removed), 4)
            self.assertFalse(db.exists())
            self.assertFalse(Path(str(db) + "-wal").exists())

    def test_cleanup_raises_when_file_cannot_be_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "trial-1.db"
            db.write_bytes(b"x")
            parent = db.parent
            parent.chmod(0o500)               # 目录不可写 ⇒ unlink 失败
            try:
                with self.assertRaises(trial_db.CleanupError):
                    trial_db.cleanup_trial_db(db)
            finally:
                parent.chmod(0o700)

    def test_scan_skips_live_lock_and_reports_byte_hits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "db"
            stale = root / "old-run"
            stale.mkdir(parents=True)
            (stale / "trial-1.db").write_bytes(b"prefix-secret-value-1234567890suffix")
            live = root / "live-run"
            live.mkdir(parents=True)
            (live / "trial-1.db").write_bytes(b"prefix-secret-value-1234567890suffix")
            trial_db.write_lock(live, run_id="live-run", pid=os.getpid())
            snap = trial_db.CredentialSnapshot(
                columns=("value",), rows=(("secret-value-1234567890",),))
            report = trial_db.scan_residue(root=root, snapshot=snap, run_id="new-run")
            self.assertNotIn("live-run", report["stale_dirs"])
            self.assertIn("old-run", report["stale_dirs"])
            self.assertGreaterEqual(report["byte_hits"], 1)

    def test_scan_skips_current_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "db"
            current = root / "new-run"
            current.mkdir(parents=True)
            (current / "trial-1.db").write_bytes(b"x")
            snap = trial_db.CredentialSnapshot(columns=("value",), rows=())
            report = trial_db.scan_residue(root=root, snapshot=snap, run_id="new-run")
            self.assertEqual(report["stale_dirs"], [])

    def test_release_lock_removes_lock_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = trial_db.write_lock(Path(tmp), run_id="r", pid=os.getpid())
            self.assertTrue(lock.is_file())
            trial_db.release_lock(lock)
            self.assertFalse(lock.exists())

    def test_session_in_db_distinguishes_hit_miss_and_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "trial.db"
            self.assertIsNone(trial_db.session_in_db(db, "ses_x"))   # DB 不存在 ⇒ 无法判定
            conn = sqlite3.connect(str(db))
            conn.execute("create table session_v2 (id TEXT, cost REAL)")
            conn.execute("insert into session_v2 values ('ses_hit', 0.1)")
            conn.commit()
            conn.close()
            self.assertTrue(trial_db.session_in_db(db, "ses_hit"))
            self.assertFalse(trial_db.session_in_db(db, "ses_miss"))

    def test_protected_root_assertion_rejects_paths_inside(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "state"
            (root / "db" / "run1").mkdir(parents=True)
            outside = Path(tmp) / "scratch" / "home"
            with self.assertRaises(trial_db.IsolationUnavailable):
                trial_db.assert_outside_protected_roots(
                    paths=[root / "db" / "run1" / "home-W1"], state_root=root)
            trial_db.assert_outside_protected_roots(paths=[outside], state_root=root)

    def test_purge_stale_run_dir_removes_only_db_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            stale = Path(tmp) / "old-run"
            stale.mkdir()
            (stale / "trial-1.db").write_bytes(b"x")
            Path(str(stale / "trial-1.db") + "-wal").write_bytes(b"x")
            (stale / "notes.txt").write_text("keep", encoding="utf-8")
            removed = trial_db.purge_stale_run_dir(stale)
            self.assertEqual(len(removed), 2)
            self.assertTrue((stale / "notes.txt").is_file())

    def test_limit_core_dumps_does_not_raise(self):
        trial_db.limit_core_dumps()   # 幂等；不得抛


if __name__ == "__main__":
    unittest.main()
