"""激活的**人审闸门**（ADR-0008 决策 4「激活的跨边界不可比」锁②③）。

⚠ 锁②：`check_baseline` 只校验**可机读、无需重跑**的部分（`mode == "contracted"` ⇒
`review_ref` 文件存在 ∧ `activated_at` 非空）—— ⚠ **不**跑 case 套件、**不** import 评测面。
⚠ 锁③：**哨兵绿 ∧ `baseline.mode == "contracted"` 才算一致** ⇒ 本文件**同时**读两者。

⇒ 因此：**哨兵已绿（口径已激活）而基线未记录激活** ⇒ 本文件**判红**（fail-closed：
激活的生效条件 = ①–④ 逐条留痕，缺一 ⇒ 视为未激活）。
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import criteria_hash  # noqa: E402
from harness.tests.test_eval_domain_sentinel import predicate_equivalence_holds  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
BASELINE = REPO / "harness" / "criteria" / "baseline.json"
CASE_DIR = REPO / "harness" / "criteria" / "cases"


class ActivationReviewRecordTest(unittest.TestCase):
    """基线的 `eval_domain` 段必须与**哨兵结果**一致，且带人审记录。"""

    def _baseline(self) -> dict:
        return json.loads(BASELINE.read_text(encoding="utf-8"))

    def test_baseline_has_the_eval_domain_segment(self):
        domain = self._baseline().get("eval_domain")
        self.assertIsInstance(domain, dict, "基线缺 eval_domain 段")
        self.assertEqual(set(domain), set(criteria_hash.EVAL_DOMAIN_FIELDS))
        self.assertIn(domain["mode"], criteria_hash.EVAL_DOMAIN_MODES)

    def test_sentinel_green_requires_baseline_to_record_the_activation(self):
        """哨兵绿（口径已激活）⇒ 基线必须记 `mode = "contracted"` + 人审记录。"""
        ok, mismatches = predicate_equivalence_holds()
        self.assertTrue(ok, mismatches)
        domain = self._baseline()["eval_domain"]
        self.assertEqual(domain["mode"], "contracted",
                         "哨兵已绿（口径已激活）但基线未记 activated ⇒ 视为未激活")
        self.assertTrue(domain["review_ref"], "缺 review_ref（人审记录指针）")
        self.assertTrue((REPO / domain["review_ref"]).is_file(),
                        f"review_ref 指向的文件不存在: {domain['review_ref']!r}")
        self.assertTrue(domain["activated_at"], "缺 activated_at（激活时间戳）")

    def test_check_baseline_is_red_when_review_ref_file_is_missing(self):
        """删掉 `review_ref` 指向的文件 ⇒ `check_baseline` 判红（人审闸门可机判）。"""
        with tempfile.TemporaryDirectory() as tmp:
            doc = self._baseline()
            doc["eval_domain"] = dict(doc["eval_domain"])
            doc["eval_domain"]["mode"] = "contracted"
            doc["eval_domain"]["review_ref"] = str(Path(tmp) / "no-such-review.md")
            path = Path(tmp) / "baseline.json"
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
            problems = criteria_hash.check_baseline(CASE_DIR, path)
        self.assertTrue(any("review_ref" in p for p in problems), problems)

    def test_check_baseline_is_red_when_mode_is_contracted_without_audit(self):
        """`mode = "contracted"` 但 `review_ref` 为空 ⇒ 判红（不得自称已激活）。"""
        with tempfile.TemporaryDirectory() as tmp:
            doc = self._baseline()
            doc["eval_domain"] = {"mode": "contracted", "review_ref": None,
                                   "activated_at": "2026-12-02T00:00:00+00:00"}
            path = Path(tmp) / "baseline.json"
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
            problems = criteria_hash.check_baseline(CASE_DIR, path)
        self.assertTrue(any("review_ref" in p for p in problems), problems)

    def test_write_baseline_always_writes_the_eval_domain_segment(self):
        """`write_baseline` **必写**三字段（否则下一次写基线产出的文件过不了自己的校验）。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "baseline.json"
            criteria_hash.write_baseline(CASE_DIR, path)
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(doc["eval_domain"]), set(criteria_hash.EVAL_DOMAIN_FIELDS))
            self.assertEqual(doc["eval_domain"]["mode"], "full")
            self.assertIsNone(doc["eval_domain"]["review_ref"])
            self.assertIsNone(doc["eval_domain"]["activated_at"])


if __name__ == "__main__":
    unittest.main()
