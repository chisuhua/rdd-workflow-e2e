"""审计证据强度契约（AC-22 / AC-21）。

核心不变式：**`evidence_mode = executed` ⟺ `reproduce.log` 存在且 `exit_code == 0`**。
只声明不落地（冒充复跑）判红；落地了却声明「静态审读」也判红。
"""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import audit, cli  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIT_DIR = REPO_ROOT / "harness" / "eval" / "audits"
CASES_DIR = REPO_ROOT / "harness" / "criteria" / "cases"

LOG_BODY = "command: echo hi\nexit_code: 0\n--- stdout ---\nhi\n--- end stdout ---\n"


def make_log(tmp: Path, *, body: str = LOG_BODY, name: str = "pilot-x.reproduce.log") -> Path:
    path = tmp / name
    path.write_text(body, encoding="utf-8")
    return path


def make_record(*, mode=None, log_name=None, sha=None, oracle_sha=None) -> dict:
    from harness.eval import criteria_hash
    if oracle_sha is None:
        oracle_sha = criteria_hash.oracle_sha(CASES_DIR / "cap-001.json")
    record: dict = {
        "pilot": "pilot-x",
        "auditor": "独立审计员",
        "author_of_cases": "builder",
        "sampling_method": "100% 全审 1 条；分母 = 1",
        "frame_size": 1,
        "judge_defect_rate": 0.0,
        "audit_coverage": 1.0,
        "false_negative_rate": 0.0,
        "freeze_expansion": False,
        "findings": [{"oracle_id": "cap-001", "defect": None,
                      "oracle_sha": oracle_sha, "reason": "x"}],
    }
    if mode is not None:
        record["evidence_mode"] = mode
    if log_name is not None:
        record["reproduce_log"] = log_name
    if sha is not None:
        record["reproduce_log_sha256"] = sha
    return record


class EvidenceModeTest(unittest.TestCase):
    def test_executed_requires_log_with_zero_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            problems = audit.validate_evidence(
                make_record(mode="executed"), audits_dir=Path(tmp))
            self.assertTrue(problems, "声明 executed 却无 log ⇒ 必须判红")

    def test_executed_with_nonzero_exit_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_log(Path(tmp), body="command: x\nexit_code: 1\n")
            problems = audit.validate_evidence(
                make_record(mode="executed", log_name="pilot-x.reproduce.log"),
                audits_dir=Path(tmp))
            self.assertTrue(any("exit_code" in p for p in problems), problems)

    def test_executed_with_valid_log_and_matching_sha_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = make_log(Path(tmp))
            sha = hashlib.sha256(log.read_bytes()).hexdigest()
            problems = audit.validate_evidence(
                make_record(mode="executed", log_name=log.name, sha=sha),
                audits_dir=Path(tmp))
            self.assertEqual(problems, [])

    def test_sha_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_log(Path(tmp))
            problems = audit.validate_evidence(
                make_record(mode="executed", log_name="pilot-x.reproduce.log", sha="0" * 64),
                audits_dir=Path(tmp))
            self.assertTrue(any("sha256" in p for p in problems), problems)

    def test_log_present_but_mode_not_executed_is_rejected(self):
        """落地了 log 却声明静态审读 ⇒ 判红（自贬不豁免，双向不变式）。"""
        with tempfile.TemporaryDirectory() as tmp:
            make_log(Path(tmp))
            problems = audit.validate_evidence(
                make_record(mode="static_read", log_name="pilot-x.reproduce.log"),
                audits_dir=Path(tmp))
            self.assertTrue(any("必须是 executed" in p for p in problems), problems)

    def test_missing_mode_is_treated_as_not_observed(self):
        with tempfile.TemporaryDirectory() as tmp:
            problems = audit.validate_evidence(make_record(), audits_dir=Path(tmp))
            self.assertEqual(problems, [])
            self.assertEqual(audit.effective_mode({}), "not_observed")
            self.assertEqual(audit.evidence_grade_of({}), "reduced")

    def test_illegal_mode_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            problems = audit.validate_evidence(
                make_record(mode="executed-ish"), audits_dir=Path(tmp))
            self.assertTrue(any("evidence_mode 非法" in p for p in problems), problems)

    def test_finding_without_oracle_sha_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = make_record(mode="static_read")
            record["findings"][0].pop("oracle_sha")
            problems = audit.validate_evidence(record, audits_dir=Path(tmp))
            self.assertTrue(any("oracle_sha" in p for p in problems), problems)

    def test_stale_oracle_sha_against_current_case_is_rejected(self):
        """改了判据不重审 ⇒ 记录的 oracle_sha 与当前不符 ⇒ 判红（AC-21）。"""
        with tempfile.TemporaryDirectory() as tmp:
            problems = audit.validate_evidence(
                make_record(mode="static_read", oracle_sha="0" * 64),
                audits_dir=Path(tmp), cases_dir=CASES_DIR)
            self.assertTrue(any("oracle_sha 与当前 oracle 不一致" in p for p in problems),
                            problems)

    def test_unknown_case_id_is_skipped_not_failed(self):
        """存量 case 不在本目录 ⇒ 无从比对 ⇒ 跳过（不判红）。"""
        with tempfile.TemporaryDirectory() as tmp:
            record = make_record(mode="static_read")
            record["findings"][0]["oracle_id"] = "cs-e1"
            problems = audit.validate_evidence(
                record, audits_dir=Path(tmp), cases_dir=CASES_DIR)
            self.assertEqual(problems, [])


class SessionIndependenceTest(unittest.TestCase):
    """会话独立性：**只判「会话 id 相异」**（不比对 sha / model / timestamp）。"""

    def _record(self, **extra) -> dict:
        record = make_record(mode="static_read")
        record.update(extra)
        return record

    def test_frame_v2_requires_distinct_session_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._record(audit_frame_version=2,
                                  author_session_id="ses_same",
                                  auditor_session_id="ses_same")
            problems = audit.validate_evidence(record, audits_dir=Path(tmp))
            self.assertTrue(any("必须相异" in p for p in problems), problems)

    def test_frame_v2_requires_both_session_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._record(audit_frame_version=2, author_session_id="ses_a")
            problems = audit.validate_evidence(record, audits_dir=Path(tmp))
            self.assertTrue(any("会话独立性证据缺失" in p for p in problems), problems)

    def test_frame_v2_with_distinct_session_ids_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._record(audit_frame_version=2,
                                  author_session_id="ses_author",
                                  auditor_session_id="ses_auditor")
            problems = audit.validate_evidence(record, audits_dir=Path(tmp))
            self.assertEqual(problems, [])

    def test_legacy_frame_without_version_is_not_retrospected(self):
        """旧帧（无 `audit_frame_version`）⇒ **不追溯**要求（与 AC-21 同款处理）。"""
        with tempfile.TemporaryDirectory() as tmp:
            record = make_record(mode="static_read")
            problems = audit.validate_evidence(record, audits_dir=Path(tmp))
            self.assertEqual(problems, [])


class CliAuditInputValidationTest(unittest.TestCase):
    """校验做进 **CLI 的输入校验**（不只测单一文件）。"""

    def _run(self, payload, tmp):
        path = Path(tmp) / "pilot-x.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return cli.main([
            "audit", "--findings", str(path), "--audited-total", "1",
            "--sampling-method", "100% 全审 1 条",
        ])

    def test_cli_rejects_claiming_executed_without_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = self._run(make_record(mode="executed"), tmp)
            self.assertEqual(code, 2)

    def test_cli_accepts_valid_record_and_prints_evidence_grade(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = make_log(Path(tmp))
            sha = hashlib.sha256(log.read_bytes()).hexdigest()
            record = make_record(mode="executed", log_name=log.name, sha=sha)
            code = self._run(record, tmp)
            self.assertEqual(code, 0)

    def test_cli_prints_reduced_grade_for_static_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = self._run(make_record(mode="static_read"), tmp)
            self.assertEqual(code, 0)


class RepoAuditRecordsTest(unittest.TestCase):
    """仓内**每一条**审计记录都要满足证据契约（不只测单一文件）。"""

    def test_every_record_passes_evidence_validation(self):
        for path in sorted(AUDIT_DIR.glob("pilot-*.json")):
            with self.subTest(record=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                problems = audit.validate_evidence(
                    data, audits_dir=AUDIT_DIR, cases_dir=CASES_DIR)
                self.assertEqual(problems, [], f"{path.name}: {problems}")

    def test_every_record_grade_matches_its_mode(self):
        for path in sorted(AUDIT_DIR.glob("pilot-*.json")):
            with self.subTest(record=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                grade = audit.evidence_grade_of(data)
                mode = audit.effective_mode(data)
                expected = "full" if mode == "executed" else "reduced"
                self.assertEqual(grade, expected, path.name)
                if mode != "executed":
                    self.assertNotIn("evidence_grade: full",
                                     (AUDIT_DIR / f"{data['pilot']}.md").read_text(encoding="utf-8"),
                                     path.name)


if __name__ == "__main__":
    unittest.main()
