import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cost  # noqa: E402

ZERO_TOKENS = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
USED_TOKENS = {"input": 3450, "output": 246, "reasoning": 126, "cache_read": 4470, "cache_write": 0}


class TokensKnownTest(unittest.TestCase):
    def test_all_five_present_is_known(self):
        self.assertTrue(cost.tokens_known(USED_TOKENS))

    def test_one_missing_is_unknown(self):
        tokens = dict(USED_TOKENS, cache_write=None)
        self.assertFalse(cost.tokens_known(tokens))

    def test_partial_dict_is_unknown(self):
        # 只观测到 cache_read=0，其余缺失 —— 不得当成「未调用模型」。
        self.assertFalse(cost.tokens_known({"cache_read": 0}))

    def test_none_is_unknown(self):
        self.assertFalse(cost.tokens_known(None))


class TotalTokensTest(unittest.TestCase):
    def test_sums_five_fields(self):
        self.assertEqual(cost.total_tokens(USED_TOKENS), 3450 + 246 + 126 + 4470 + 0)

    def test_unknown_returns_none_not_typeerror(self):
        self.assertIsNone(cost.total_tokens({"cache_read": 0}))

    def test_none_returns_none(self):
        self.assertIsNone(cost.total_tokens(None))


class ObservedTest(unittest.TestCase):
    """AC-6：trial 级哨兵四象限。"""

    def test_positive_cost_is_observed(self):
        self.assertTrue(cost.observed(1e-4, None))

    def test_zero_with_used_tokens_is_unreadable(self):
        self.assertFalse(cost.observed(0.0, USED_TOKENS))

    def test_zero_with_zero_tokens_is_real_zero(self):
        self.assertTrue(cost.observed(0.0, ZERO_TOKENS))

    def test_zero_with_unknown_tokens_is_unreadable(self):
        self.assertFalse(cost.observed(0.0, {"cache_read": 0}))
        self.assertFalse(cost.observed(0.0, None))

    def test_none_cost_is_unobserved(self):
        self.assertFalse(cost.observed(None, ZERO_TOKENS))


class CoverageTest(unittest.TestCase):
    def test_empty_is_zero(self):
        self.assertEqual(cost.coverage([]), 0.0)

    def test_ratio(self):
        self.assertAlmostEqual(cost.coverage([False, True]), 0.5)
        self.assertAlmostEqual(cost.coverage([True, True, False]), 2 / 3)


if __name__ == "__main__":
    unittest.main()
