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


class ImplHashTest(unittest.TestCase):
    """known-gaps #22 的**双向**哈希：判据实现进哈希，改非关键字段不进哈希。

    ⚠ 拷贝范式：case JSON 落 `tmp/cases/`，判据实现落 `tmp/`（= `cases_dir.parent`
    ⇒ 派生即命中）⇒ 可以在 tmp 里改实现文件而不碰仓内文件。
    """

    def _tree(self, tmp: Path) -> Path:
        cases = tmp / "cases"
        cases.mkdir()
        for f in CASES.glob("*.json"):
            (cases / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
        for f in CASES.parent.glob("*.py"):
            (tmp / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp / "stage_gate_map.json").write_text(
            (CASES.parent / "stage_gate_map.json").read_text(encoding="utf-8"),
            encoding="utf-8")
        return cases

    def test_criteria_version_changes_when_impl_file_changes(self):
        """**正向**：判据实现 `.py` 改一字节 ⇒ `criteria_version` 变。"""
        with tempfile.TemporaryDirectory() as tmp:
            cases = self._tree(Path(tmp))
            base = criteria_hash.criteria_version(cases)
            impl = Path(tmp) / "oracle.py"
            impl.write_text(impl.read_text(encoding="utf-8") + "\n# probe\n",
                            encoding="utf-8")
            self.assertNotEqual(criteria_hash.criteria_version(cases), base)

    def test_criteria_version_unchanged_when_non_key_field_changes(self):
        """**反向**：非关键顶层字段（`title` / `source`）改 ⇒ `criteria_version` **不变**。"""
        with tempfile.TemporaryDirectory() as tmp:
            cases = self._tree(Path(tmp))
            base = criteria_hash.criteria_version(cases)
            target = cases / "cap-001.json"
            data = json.loads(target.read_text(encoding="utf-8"))
            data["title"] = "PROBE TITLE"
            data["source"] = "PROBE SOURCE"
            target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(criteria_hash.criteria_version(cases), base)

    def test_taskset_version_unchanged_when_impl_file_changes(self):
        """实现变更**不动** taskset（用例集与实现集分离）。"""
        with tempfile.TemporaryDirectory() as tmp:
            cases = self._tree(Path(tmp))
            base = criteria_hash.taskset_version(cases)
            impl = Path(tmp) / "oracle.py"
            impl.write_text(impl.read_text(encoding="utf-8") + "\n# probe\n",
                            encoding="utf-8")
            self.assertEqual(criteria_hash.taskset_version(cases), base)

    def test_oracle_sha_unchanged_when_non_key_field_changes(self):
        """`oracle_sha` 语义**不变**（只吃 `oracle` 块）⇒ 既有审计帧 findings 不失效。"""
        target = CASES / "cap-001.json"
        original = target.read_text(encoding="utf-8")
        try:
            base = criteria_hash.oracle_sha(target)
            data = json.loads(original)
            data["title"] = "PROBE TITLE"
            target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(criteria_hash.oracle_sha(target), base)
        finally:
            target.write_text(original, encoding="utf-8")

    def test_criteria_version_ignores_baseline_json(self):
        """`baseline.json` **排除**（自引用：它存的就是 `criteria_version` 本身）。"""
        with tempfile.TemporaryDirectory() as tmp:
            cases = self._tree(Path(tmp))
            base = criteria_hash.criteria_version(cases)
            (Path(tmp) / "baseline.json").write_text('{"criteria_version": "x"}\n',
                                                     encoding="utf-8")
            self.assertEqual(criteria_hash.criteria_version(cases), base)

    def test_stage_gate_map_is_covered(self):
        """`stage_gate_map.json`（**阶段序唯一真源**）也必须进哈希 ⇒ 改它必跳版本。"""
        with tempfile.TemporaryDirectory() as tmp:
            cases = self._tree(Path(tmp))
            base = criteria_hash.criteria_version(cases)
            target = Path(tmp) / "stage_gate_map.json"
            target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            self.assertNotEqual(criteria_hash.criteria_version(cases), base)

    def test_criteria_version_is_machine_independent(self):
        """收集键用**文件名**（不是绝对路径）⇒ 换目录重算得同一值。"""
        with tempfile.TemporaryDirectory() as tmp:
            cases = self._tree(Path(tmp))
            self.assertEqual(criteria_hash.criteria_version(cases),
                             criteria_hash.criteria_version(CASES))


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
