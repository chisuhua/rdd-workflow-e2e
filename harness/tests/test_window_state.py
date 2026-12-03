import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import window_state  # noqa: E402


def _metrics(pairs):
    return {"failure_modes": [{"key": k, "count": c} for k, c in pairs]}


class WindowStateTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp(prefix="window-")) / "window-state.json"

    def test_update_then_compare_degraded(self):
        window_state.update(self.path, window_id="2026-W48", run_dir="runs/A", metrics_sha="a" * 64,
                            metrics=_metrics([("e1", 1), ("e2", 2), ("e3", 3)]),
                            now="2026-11-27T02:00:00+00:00")
        window_state.update(self.path, window_id="2026-W49", run_dir="runs/B", metrics_sha="b" * 64,
                            metrics=_metrics([("e1", 5), ("e2", 2), ("e3", 3)]),
                            now="2026-12-04T02:00:00+00:00")
        result = window_state.recompute(self.path)
        self.assertEqual(result["2026-W49"]["degraded"], True)
        self.assertEqual(result["2026-W49"]["items"], [{"key": "e1", "count": 5, "prev_count": 1}])

    def test_flat_and_improve_not_degraded(self):
        window_state.update(self.path, window_id="2026-W48", run_dir="runs/A", metrics_sha="a" * 64,
                            metrics=_metrics([("e1", 3), ("e2", 2)]), now="2026-11-27T02:00:00+00:00")
        window_state.update(self.path, window_id="2026-W49", run_dir="runs/B", metrics_sha="b" * 64,
                            metrics=_metrics([("e1", 3), ("e2", 1)]), now="2026-12-04T02:00:00+00:00")
        self.assertEqual(window_state.recompute(self.path)["2026-W49"]["degraded"], False)

    def test_new_key_in_top3_counts_prev_zero(self):
        """新增 key 进 Top 3 ⇒ prev_count=0 ⇒ 计数 >0 即退化（不是「未知即放过」）。"""
        window_state.update(self.path, window_id="2026-W48", run_dir="runs/A", metrics_sha="a" * 64,
                            metrics=_metrics([("e1", 1)]), now="2026-11-27T02:00:00+00:00")
        window_state.update(self.path, window_id="2026-W49", run_dir="runs/B", metrics_sha="b" * 64,
                            metrics=_metrics([("e1", 1), ("new", 9)]), now="2026-12-04T02:00:00+00:00")
        r = window_state.recompute(self.path)["2026-W49"]
        self.assertTrue(r["degraded"])
        self.assertIn("new", [i["key"] for i in r["items"]])

    def test_first_window_incomparable(self):
        window_state.update(self.path, window_id="2026-W48", run_dir="runs/A", metrics_sha="a" * 64,
                            metrics=_metrics([("e1", 1)]), now="2026-11-27T02:00:00+00:00")
        self.assertEqual(window_state.recompute(self.path)["2026-W48"]["degraded"], None)

    def test_deterministic_recompute(self):
        window_state.update(self.path, window_id="2026-W48", run_dir="runs/A", metrics_sha="a" * 64,
                            metrics=_metrics([("e1", 1), ("e2", 2), ("e3", 3), ("e4", 9)]),
                            now="2026-11-27T02:00:00+00:00")
        self.assertEqual(window_state.recompute(self.path), window_state.recompute(self.path))

    def test_schema_and_rolling_cap(self):
        for i in range(12):
            window_state.update(self.path, window_id=f"2026-W{40 + i}", run_dir=f"runs/{i}",
                                metrics_sha="f" * 64, metrics=_metrics([("e1", i)]),
                                now=f"2026-12-{1 + i:02d}T02:00:00+00:00")
        state = window_state.load(self.path)
        self.assertEqual(state["schema_version"], window_state.SCHEMA_VERSION)
        self.assertLessEqual(len(state["windows"]), window_state.MAX_WINDOWS)
        self.assertNotIn("2026-W40", state["windows"])   # 最旧被滚动丢弃

    def test_top3_only_first_three_compared(self):
        """Top 3 之外不参与退化判定（ADR-0005 §4 ② 的「Top 3」字面）。

        d 从 1 涨到 6 但排第 4 ⇒ 不进 Top 3 ⇒ 不判退化。
        """
        window_state.update(self.path, window_id="2026-W48", run_dir="runs/A", metrics_sha="a" * 64,
                            metrics=_metrics([("a", 9), ("b", 8), ("c", 7), ("d", 1)]),
                            now="2026-11-27T02:00:00+00:00")
        window_state.update(self.path, window_id="2026-W49", run_dir="runs/B", metrics_sha="b" * 64,
                            metrics=_metrics([("a", 9), ("b", 8), ("c", 7), ("d", 6)]),
                            now="2026-12-04T02:00:00+00:00")
        r = window_state.recompute(self.path)["2026-W49"]
        self.assertEqual(r["degraded"], False)
        self.assertEqual(r["items"], [])


if __name__ == "__main__":
    unittest.main()
