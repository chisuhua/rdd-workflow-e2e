"""路径解析的**共享测试向量**（ADR-0008 决策 4「路径口径的唯一真源」）。

⚠ 判据侧（`harness/criteria/oracle.py`）与评测侧（`harness/eval/projection.py`）**各自实现**
（判据面不得 import 评测面，ADR-0004 决策 4）⇒ 口径一致靠**同一组向量**锁定。
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.criteria import oracle  # noqa: E402
from harness.eval import projection  # noqa: E402

VECTORS = Path(__file__).resolve().parent / "fixtures" / "porcelain_paths_vectors.json"


def load_vectors() -> list[dict]:
    return json.loads(VECTORS.read_text(encoding="utf-8"))["cases"]


class SharedVectorTests(unittest.TestCase):
    def test_vector_file_exists_and_has_cases(self):
        vectors = load_vectors()
        self.assertGreaterEqual(len(vectors), 5)
        for case in vectors:
            self.assertIn("name", case)
            self.assertIn("porcelain", case)

    def test_both_sides_agree_exactly(self):
        """两侧对**同一输入**产出**同一**结果（顺序 + 去重 + rename + 引号 + 非 ASCII）。"""
        for case in load_vectors():
            stdout = case["porcelain"]
            self.assertEqual(
                projection._parse_porcelain(stdout),
                oracle._porcelain_paths(stdout),
                case["name"])

    def test_expected_values_match_criteria_side(self):
        """向量自带期望值 ⇒ 口径漂移时**两边同时**变红（不是「实现迁就向量」）。"""
        for case in load_vectors():
            self.assertEqual(
                oracle._porcelain_paths(case["porcelain"]),
                case["expected"],
                case["name"])


if __name__ == "__main__":
    unittest.main()
