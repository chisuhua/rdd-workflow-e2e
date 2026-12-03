import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import p2_refs  # noqa: E402


def _anchor(reports: Path, stamp: str, metrics_sha: str) -> None:
    d = reports / "runs" / stamp
    d.mkdir(parents=True)
    (d / "run-manifest.json").write_text(
        json.dumps({"kind": "metrics", "metrics_sha": metrics_sha}), encoding="utf-8")


def _ref(stamp, week, sha=None):
    return p2_refs.Ref(stamp=stamp, metrics_sha=sha or ("ab" * 32), entered_week=week)


class P2RefsTest(unittest.TestCase):
    def setUp(self):
        self.reports = Path(tempfile.mkdtemp(prefix="p2refs-"))
        self.now = "2026-12-15T10:00:00+00:00"   # ISO 周 = 2026-W50

    def test_01_valid_three_reports_three_weeks(self):
        """样例① 有效引用（且满足：3 活动周 + 3 报告周）。"""
        for stamp in ("20261128T020000Z", "20261205T020000Z", "20261212T020000Z"):
            _anchor(self.reports, stamp, "ab" * 32)
        refs = [_ref("20261128T020000Z", "2026-W48"),
                _ref("20261205T020000Z", "2026-W49"),
                _ref("20261212T020000Z", "2026-W50")]
        r = p2_refs.check(refs, reports_root=self.reports, now=self.now)
        self.assertTrue(r.satisfied)
        self.assertEqual(r.valid_count, 3)
        self.assertEqual(len(r.report_weeks), 3)

    def test_02_anchor_missing(self):
        """样例② 锚不存在 ⇒ 该引用无效（理由点名「锚不存在」）。"""
        ref = _ref("20261128T020000Z", "2026-W48")
        r = p2_refs.check([ref], reports_root=self.reports, now=self.now)
        self.assertEqual(r.valid_count, 0)
        self.assertIn("锚不存在", r.invalid_reason(ref))
        self.assertFalse(r.satisfied)

    def test_03_metrics_sha_mismatch(self):
        """样例③ metrics_sha 与锚不符 ⇒ 无效。"""
        _anchor(self.reports, "20261128T020000Z", "cd" * 32)
        ref = _ref("20261128T020000Z", "2026-W48", "ab" * 32)
        r = p2_refs.check([ref], reports_root=self.reports, now=self.now)
        self.assertIn("metrics_sha 不符", r.invalid_reason(ref))

    def test_04_same_report_three_weeks_not_satisfied(self):
        """样例④ 同一份报告被引三周凑满三活动周 ⇒ 报告周=1 ⇒ **必须判不满足**。"""
        _anchor(self.reports, "20261128T020000Z", "ab" * 32)
        refs = [_ref("20261128T020000Z", "2026-W48"),
                _ref("20261128T020000Z", "2026-W49"),
                _ref("20261128T020000Z", "2026-W50")]
        r = p2_refs.check(refs, reports_root=self.reports, now=self.now)
        self.assertEqual(len(r.active_weeks), 3)   # 活动周够
        self.assertEqual(len(r.report_weeks), 1)   # 报告周不够
        self.assertFalse(r.satisfied)              # ⇒ 不满足

    def test_05_reference_before_report_week(self):
        """样例⑤ 引用进入周早于报告生成周 ⇒ 无效。"""
        _anchor(self.reports, "20261210T020000Z", "ab" * 32)   # 报告周 = 2026-W50
        ref = _ref("20261210T020000Z", "2026-W48")
        r = p2_refs.check([ref], reports_root=self.reports, now=self.now)
        self.assertIn("引用周早于报告周", r.invalid_reason(ref))

    def test_two_active_weeks_not_satisfied(self):
        """只有 2 个活动周（第 3 条锚坏）⇒ 活动周不足 ⇒ 不满足。"""
        _anchor(self.reports, "20261128T020000Z", "ab" * 32)
        _anchor(self.reports, "20261205T020000Z", "ab" * 32)
        refs = [_ref("20261128T020000Z", "2026-W48"),
                _ref("20261205T020000Z", "2026-W49"),
                _ref("20269999T020000Z", "2026-W50")]   # 锚不存在
        r = p2_refs.check(refs, reports_root=self.reports, now=self.now)
        self.assertEqual(len(r.active_weeks), 2)
        self.assertFalse(r.satisfied)

    def test_frozen_before_first_report(self):
        """计时起点前（入口/首报告缺失）⇒ satisfied=None（既非满足亦非不满足）。"""
        r = p2_refs.check([], reports_root=self.reports, now=self.now, entry_exists=False)
        self.assertIsNone(r.satisfied)
        self.assertIn("保持冻结", r.state)

    def test_zero_refs_after_origin_is_unsatisfied_not_frozen(self):
        """起点已到而引用为 0 ⇒ **不满足**（False），不得误标冻结态（critic SF-5）。"""
        r = p2_refs.check([], reports_root=self.reports, now=self.now,
                          entry_exists=True, first_report_exists=True)
        self.assertIs(r.satisfied, False)
        self.assertNotIn("保持冻结", r.state)

    def test_parse_ref_format_locked(self):
        """格式钉：偏离固定格式的行一律 parse 失败（堵「写一句即满足」）。"""
        good = f"夜间引用: runs/20261128T020000Z metrics_sha={'ab' * 32}"
        self.assertIsNotNone(p2_refs.parse_ref(good, "2026-W48"))
        for bad in (f"见夜间报告 runs/20261128T020000Z metrics_sha={'ab'*32}",
                    f"夜间引用: runs/20261128 metrics_sha={'ab'*32}",
                    f"夜间引用: runs/20261128T020000Z metrics_sha={'zz'*32}",
                    f"夜间引用: run-manifest 20261128T020000Z metrics_sha={'ab'*32}"):
            self.assertIsNone(p2_refs.parse_ref(bad, "2026-W48"), bad)

    def _commit_forked(self, repo: Path, line: str, author_date: str, committer_date: str):
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
        (repo / "note.md").write_text(line + "\n", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        env = dict(os.environ, GIT_AUTHOR_DATE=author_date, GIT_COMMITTER_DATE=committer_date)
        subprocess.run(["git", "commit", "-qm", "quote"], cwd=repo, check=True, env=env)

    def test_committer_date_is_the_only_source(self):
        """分叉正向：author 周早、committer 周晚 ⇒ `git log -S --format=%ct` 判按 **committer**。"""
        repo = Path(tempfile.mkdtemp(prefix="p2git-"))
        line = f"夜间引用: runs/20261128T020000Z metrics_sha={'ab' * 32}"
        self._commit_forked(repo, line,
                            author_date="2026-11-22T10:00:00+0000",      # author = 2026-W47
                            committer_date="2026-12-05T10:00:00+0000")   # committer = 2026-W49
        self.assertEqual(p2_refs.collect_entered_weeks(repo, line), ["2026-W49"])

    def test_committer_date_is_the_only_source_reverse(self):
        """分叉反向：author 周晚、committer 周早 ⇒ 仍判 **committer**（AC「两种取值各验一次」的另一向）。"""
        repo = Path(tempfile.mkdtemp(prefix="p2git-r-"))
        line = f"夜间引用: runs/20261205T020000Z metrics_sha={'ab' * 32}"
        self._commit_forked(repo, line,
                            author_date="2026-12-05T10:00:00+0000",      # author = 2026-W49
                            committer_date="2026-11-22T10:00:00+0000")   # committer = 2026-W47
        self.assertEqual(p2_refs.collect_entered_weeks(repo, line), ["2026-W47"])


if __name__ == "__main__":
    unittest.main()
