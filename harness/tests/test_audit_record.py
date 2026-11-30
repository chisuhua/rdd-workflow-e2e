import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import audit, criteria_hash  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIT_DIR = REPO_ROOT / "harness" / "eval" / "audits"
CASES_DIR = REPO_ROOT / "harness" / "criteria" / "cases"
PILOT_FILES = sorted(AUDIT_DIR.glob("pilot-*.json"))


class AuditRecordTest(unittest.TestCase):
    def test_at_least_one_pilot_exists(self):
        self.assertTrue(PILOT_FILES, "至少要有一轮审计记录")

    def test_each_pilot_declares_its_shape(self):
        for path in PILOT_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(data["pilot"], path.name)
            self.assertTrue(data["sampling_method"], path.name)
            self.assertTrue(data["auditor"], path.name)
            self.assertIn("defect_rate_threshold", data, path.name)

    def test_each_pilot_findings_are_well_formed(self):
        for path in PILOT_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(data["findings"], path.name)
            allowed = {None, "过窄", "过宽", "可绕过", "依赖环境"}
            for finding in data["findings"]:
                self.assertIn(finding.get("defect"), allowed, f"{path.name}: {finding}")
                self.assertTrue(finding.get("oracle_id"), f"{path.name}: {finding}")
                self.assertTrue(finding.get("reason"), f"{path.name}: {finding}")

    def test_auditor_is_not_the_author(self):
        for path in PILOT_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotEqual(data["auditor"], data["author_of_cases"], path.name)

    def test_recorded_rates_match_the_recomputation(self):
        for path in PILOT_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            report = audit.summarize(
                data["findings"],
                audited_total=len(data["findings"]),
                sampling_method=data["sampling_method"],
            )
            self.assertEqual(report.judge_defect_rate, data["judge_defect_rate"], path.name)
            self.assertEqual(report.audit_coverage, data["audit_coverage"], path.name)
            self.assertEqual(report.false_negative_rate, data["false_negative_rate"], path.name)

    def test_report_carries_the_three_rates_and_the_freeze_decision(self):
        for path in PILOT_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            report = audit.summarize(
                data["findings"],
                audited_total=len(data["findings"]),
                sampling_method=data["sampling_method"],
            )
            text = (AUDIT_DIR / f"{data['pilot']}.md").read_text(encoding="utf-8")
            self.assertIn(f"judge_defect_rate: {report.judge_defect_rate}", text, path.name)
            self.assertIn(f"audit_coverage: {report.audit_coverage}", text, path.name)
            self.assertIn(f"false_negative_rate: {report.false_negative_rate}", text, path.name)
            self.assertIn("冻结", text, path.name)

    def test_freeze_decision_is_consistent_between_json_and_report(self):
        for path in PILOT_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            report = audit.summarize(
                data["findings"],
                audited_total=len(data["findings"]),
                sampling_method=data["sampling_method"],
            )
            self.assertEqual(bool(data.get("freeze_expansion")), report.freeze_expansion, path.name)
            text = (AUDIT_DIR / f"{data['pilot']}.md").read_text(encoding="utf-8")
            self.assertIn("冻结" if report.freeze_expansion else "不冻结", text, path.name)

    def test_first_pilot_covered_ten_oracles(self):
        data = json.loads((AUDIT_DIR / "pilot-001.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["findings"]), 10)
        self.assertEqual(data["frame_size"], 10)

    def test_latest_audit_oracle_sha_matches_current_oracle(self):
        """审计记录必须锚定「审计的是哪一版 oracle」—— 改 oracle 后不重审 ⇒ 本条红。"""
        latest: dict[str, str | None] = {}
        for path in PILOT_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            for finding in data["findings"]:
                latest[finding["oracle_id"]] = finding.get("oracle_sha")
        for cid in ("cap-001", "cap-002", "cap-003"):
            recorded = latest.get(cid)
            self.assertTrue(recorded, f"{cid} 的最新审计记录缺 oracle_sha")
            current = criteria_hash.oracle_sha(CASES_DIR / f"{cid}.json")
            self.assertEqual(recorded, current, f"{cid}: 审计记录的 oracle_sha 与当前 oracle 不一致（须重审）")


class P1AuditRoundTests(unittest.TestCase):
    """P1 再审计的**义务本体**（ADR-0008 决策 4「P1 再审计的触发与范围」）。"""

    def _record(self) -> dict:
        path = AUDIT_DIR / "pilot-005.json"
        self.assertTrue(path.is_file(), "P1 的审计记录必须落盘")
        return json.loads(path.read_text(encoding="utf-8"))

    def test_frame_is_the_three_cap_cases_and_auditor_is_not_author(self):
        data = self._record()
        self.assertEqual(data["frame_size"], 3)
        self.assertEqual(sorted(f["oracle_id"] for f in data["findings"]),
                         ["cap-001", "cap-002", "cap-003"])
        self.assertNotEqual(data["auditor"], data["author_of_cases"])

    def test_defect_rate_is_recomputable(self):
        data = self._record()
        report = audit.summarize(
            data["findings"],
            audited_total=3,
            sampling_method=data["sampling_method"],
        )
        self.assertEqual(report.judge_defect_rate, data["judge_defect_rate"])
        self.assertEqual(report.audit_coverage, data["audit_coverage"])
        self.assertEqual(bool(report.freeze_expansion), data["freeze_expansion"])

    def test_record_declares_denominator_and_sampling_method(self):
        """分母口径与抽样方法**必须写明**（ADR-0005 指标定义要求）。"""
        data = self._record()
        self.assertIn("分母", data["sampling_method"])
        self.assertIn("100%", data["sampling_method"])
        self.assertTrue(data["false_negative_rate_denominator"])
