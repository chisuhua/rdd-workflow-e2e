import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import budget, opencode_solver as oc  # noqa: E402

TOKENS = {"input": 100, "output": 5, "reasoning": 0, "cache_read": 0, "cache_write": 0}


class PollReadingTest(unittest.TestCase):
    """AC-4：轮询到 >0 即返回；用尽返回最后一次原始值（保留 0.0 / None）。"""

    def test_positive_returns_immediately_with_payload(self):
        calls = iter([(1e-4, "p")])
        value, payload = budget.poll_reading(
            lambda: next(calls), attempts=3, delay=0, sleep=lambda _: None
        )
        self.assertEqual((value, payload), (1e-4, "p"))

    def test_zero_then_positive(self):
        calls = iter([(0.0, "a"), (1e-4, "b")])
        value, payload = budget.poll_reading(
            lambda: next(calls), attempts=2, delay=0, sleep=lambda _: None
        )
        self.assertEqual((value, payload), (1e-4, "b"))

    def test_exhausted_returns_last_raw_zero(self):
        """用尽时保留 0.0 —— 不得归并成 None。"""
        calls = iter([(0.0, "a"), (0.0, "b")])
        value, payload = budget.poll_reading(
            lambda: next(calls), attempts=2, delay=0, sleep=lambda _: None
        )
        self.assertEqual((value, payload), (0.0, "b"))

    def test_exhausted_returns_none(self):
        value, _ = budget.poll_reading(
            lambda: (None, None), attempts=2, delay=0, sleep=lambda _: None
        )
        self.assertIsNone(value)


class ReadCostPollingTest(unittest.TestCase):
    def _poll(self, values):
        it = iter(values)
        return budget.read_cost_polling(
            lambda: next(it), attempts=len(values), delay=0, sleep=lambda _: None
        )

    def test_zero_zero_returns_zero_not_none(self):
        self.assertEqual(self._poll([0.0, 0.0]), 0.0)

    def test_zero_then_positive(self):
        self.assertAlmostEqual(self._poll([0.0, 1e-4]), 1e-4)

    def test_zero_then_none_returns_none(self):
        self.assertIsNone(self._poll([0.0, None]))

    def test_none_returns_none(self):
        self.assertIsNone(self._poll([None]))


class ReadCostTokensTest(unittest.TestCase):
    """AC-7：cost 与 tokens 同一行同一次读取。"""

    def _db(self, **cols) -> Path:
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "oc.db"
        conn = sqlite3.connect(str(db))
        conn.execute(
            "create table session_v2 (id text, cost real, tokens_input int, tokens_output int, "
            "tokens_reasoning int, tokens_cache_read int, tokens_cache_write int)"
        )
        conn.execute(
            "insert into session_v2 values (?,?,?,?,?,?,?)",
            (
                "ses_1",
                cols.get("cost"),
                cols.get("input"),
                cols.get("output"),
                cols.get("reasoning"),
                cols.get("cache_read"),
                cols.get("cache_write"),
            ),
        )
        conn.commit()
        conn.close()
        return db

    def test_reads_cost_and_tokens_same_row(self):
        db = self._db(cost=0.0, input=3450, output=246, reasoning=126,
                      cache_read=4470, cache_write=0)
        cost, tokens = oc.read_cost_tokens_from_db(db, "ses_1")
        self.assertEqual(cost, 0.0)
        self.assertEqual(tokens["input"], 3450)
        self.assertEqual(tokens["cache_write"], 0)

    def test_null_cost_keeps_none(self):
        db = self._db(cost=None, input=1, output=2, reasoning=0, cache_read=0, cache_write=0)
        cost, tokens = oc.read_cost_tokens_from_db(db, "ses_1")
        self.assertIsNone(cost)
        self.assertEqual(tokens["input"], 1)

    def test_missing_db_returns_none_pair(self):
        self.assertEqual(
            oc.read_cost_tokens_from_db(Path("/nonexistent/x.db"), "ses_x"), (None, None)
        )


class RunReturnsTokensTest(unittest.TestCase):
    def test_run_returns_tokens_and_raw_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(
                oc.subprocess, "run",
                return_value=SimpleNamespace(stdout='{"sessionID":"ses_abc"}\n', returncode=0),
            ), mock.patch.object(
                oc, "read_cost_tokens_from_db", return_value=(0.0, TOKENS),
            ), mock.patch.object(
                oc.budget, "poll_reading",
                side_effect=lambda read_once, **kw: read_once(),
            ):
                out = oc.run(
                    arm="W1", arm_home=Path(tmp), workspace=Path(tmp), model="m",
                    session="ses_abc", prompt="T", db_path=Path(tmp) / "oc.db",
                    base_env={"PATH": "/usr/bin", "OPENCODE_GO_KEY": "k"},
                )
        self.assertEqual(out["cost"], 0.0)
        self.assertEqual(out["tokens"], TOKENS)


class CliArgsTest(unittest.TestCase):
    """AC-5/AC-6：run 级上限与 nullable 成本参数的默认值。"""

    def _parse(self, *argv):
        from harness.eval import cli

        return cli.build_parser().parse_args(list(argv))

    def test_run_level_caps_default_none(self):
        args = self._parse(
            "dual-path-run", "--case", "cap-001", "--model", "m",
            "--out", "/tmp/x", "--max-cost-usd-total", "1",
            "--max-cost-usd-per-trial", "1",
        )
        self.assertIsNone(args.max_trials)
        self.assertIsNone(args.wall_clock_cap_s)

    def test_eval_manifest_cost_actual_defaults_none(self):
        args = self._parse(
            "eval-manifest", "--out", "/tmp/x", "--opencode-sha", "a",
            "--product-sha", "b", "--model-id", "m", "--prompt-version", "p",
            "--criteria-version", "c", "--taskset-version", "t",
            "--snapshot-sha", "s",
        )
        self.assertIsNone(args.cost_usd_actual)


if __name__ == "__main__":
    unittest.main()
