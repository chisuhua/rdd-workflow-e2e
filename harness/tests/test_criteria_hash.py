import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import criteria_hash  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "harness" / "criteria" / "cases"


class DualHashTest(unittest.TestCase):
    def test_two_hashes_differ(self):
        self.assertNotEqual(criteria_hash.criteria_version(CASES), criteria_hash.taskset_version(CASES))

    def test_hashes_are_stable(self):
        self.assertEqual(criteria_hash.criteria_version(CASES), criteria_hash.criteria_version(CASES))

    def test_changing_oracle_changes_criteria_but_not_taskset(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "cases"
            target.mkdir()
            for f in CASES.glob("*.json"):
                (target / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            base_c = criteria_hash.criteria_version(target)
            base_t = criteria_hash.taskset_version(target)
            data = json.loads((target / "cap-001.json").read_text(encoding="utf-8"))
            data["oracle"]["checks"][0]["absent"] = False   # 只动 oracle
            (target / "cap-001.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(criteria_hash.criteria_version(target), base_c)
            self.assertEqual(criteria_hash.taskset_version(target), base_t)

    def test_changing_contract_changes_taskset_but_not_criteria(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "cases"
            target.mkdir()
            for f in CASES.glob("*.json"):
                (target / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            base_c = criteria_hash.criteria_version(target)
            base_t = criteria_hash.taskset_version(target)
            data = json.loads((target / "cap-001.json").read_text(encoding="utf-8"))
            data["contract"]["artifact_content"] = "OK2\n"   # 只动 contract
            (target / "cap-001.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(criteria_hash.criteria_version(target), base_c)
            self.assertNotEqual(criteria_hash.taskset_version(target), base_t)

    def test_oracle_sha_is_per_case(self):
        a = criteria_hash.oracle_sha(CASES / "cap-001.json")
        b = criteria_hash.oracle_sha(CASES / "cap-002.json")
        self.assertEqual(len(a), 64)
        self.assertNotEqual(a, b)


class BaselineGateTest(unittest.TestCase):
    def test_gate_green_when_matching_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            criteria_hash.write_baseline(CASES, baseline)
            self.assertEqual(criteria_hash.check_baseline(CASES, baseline), [])

    def test_gate_red_when_fingerprint_differs_without_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            criteria_hash.write_baseline(CASES, baseline)
            data = json.loads(baseline.read_text(encoding="utf-8"))
            data["criteria_version"] = "0" * 64
            baseline.write_text(json.dumps(data), encoding="utf-8")
            problems = criteria_hash.check_baseline(CASES, baseline)
            self.assertTrue(any("stale" in p for p in problems), problems)

    def test_baseline_write_is_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "baseline.json"
            criteria_hash.write_baseline(CASES, target)
            self.assertFalse((Path(tmp) / "baseline.json.tmp").exists())
            doc = json.loads(target.read_text(encoding="utf-8"))
            self.assertIn("rerun", doc)
            self.assertIn("updated_at", doc)

    def test_repo_baseline_matches_current_fingerprints(self):
        """仓内基线必须与当前判据一致 —— 改了判据不更新基线 ⇒ 本条红（= 强制重验）。"""
        baseline = ROOT / "harness" / "criteria" / "baseline.json"
        self.assertTrue(baseline.is_file(), "缺 harness/criteria/baseline.json")
        self.assertEqual(criteria_hash.check_baseline(CASES, baseline), [])

    def test_repo_baseline_rerun_is_recomputable_field_by_field(self):
        """AC-21：基线的 `rerun` 记录必须能被**现场重算**逐字段复现。

        ⇒ 「先改基线后补审计/重跑」会因计数或红集不符直接红。
        """
        baseline = ROOT / "harness" / "criteria" / "baseline.json"
        doc = json.loads(baseline.read_text(encoding="utf-8"))
        self.assertEqual(sorted(doc["rerun"]), sorted(criteria_hash.RERUN_FIELDS))
        snapshot = criteria_hash.rerun_snapshot(CASES)
        for field in criteria_hash.RERUN_FIELDS:
            self.assertEqual(doc["rerun"][field], snapshot[field], field)

    def test_rerun_snapshot_has_exactly_the_contracted_fields(self):
        snapshot = criteria_hash.rerun_snapshot(CASES)
        self.assertEqual(sorted(snapshot), sorted(criteria_hash.RERUN_FIELDS))
        # 计数随 case / mutation 扩展而增长 ⇒ 断言**下界**（精确值由 baseline 逐字段相等校验）
        self.assertGreaterEqual(snapshot["mutations"], 12)
        self.assertEqual(snapshot["red_match_rate"], 1.0)
        self.assertEqual(snapshot["check_mutation_coverage"], 1.0)

    def test_write_baseline_rejects_incomplete_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "baseline.json"
            with self.assertRaises(ValueError):
                criteria_hash.write_baseline(CASES, target, rerun={"mutations": 1})

    def test_gate_detects_baseline_rerun_that_does_not_match_live_rerun(self):
        """基线里的重跑记录被手改 ⇒ gate 判红（可复算等价物）。"""
        with tempfile.TemporaryDirectory() as tmp:
            baseline = Path(tmp) / "baseline.json"
            criteria_hash.write_baseline(CASES, baseline)
            data = json.loads(baseline.read_text(encoding="utf-8"))
            data["rerun"]["red_match_rate"] = 0.5
            baseline.write_text(json.dumps(data), encoding="utf-8")
            problems = criteria_hash.check_baseline(CASES, baseline)
            self.assertTrue(any("rerun.red_match_rate" in p for p in problems), problems)
