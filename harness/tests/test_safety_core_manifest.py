import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import safety_core  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "harness" / "safety-core.manifest"


class SafetyCoreManifestTest(unittest.TestCase):
    def test_every_repo_entry_matches_something_on_disk(self):
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        unmatched = [e.glob for e in report.entries if e.scope == "repo" and not e.matched_paths]
        self.assertEqual(unmatched, [])

    def test_metrics_single_file_is_covered(self):
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        covered = {
            str(p.relative_to(REPO_ROOT))
            for e in report.entries
            for p in e.matched_paths
        }
        self.assertIn("harness/metrics.py", covered)

    def test_sha256_sidecar_matches(self):
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        self.assertEqual(report.manifest_sha256, report.recorded_sha256)

    def test_manifest_parses_with_reason(self):
        entries = safety_core.parse_manifest("# c\nrepo:harness/metrics.py  单文件\n")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].glob, "harness/metrics.py")
        self.assertEqual(entries[0].reason, "单文件")
        self.assertEqual(entries[0].scope, "repo")

    def test_manifest_rejects_line_without_reason(self):
        with self.assertRaises(ValueError):
            safety_core.parse_manifest("repo:harness/metrics.py\n")

    def test_external_entries_are_recorded_but_not_matched(self):
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        external = [e for e in report.entries if e.scope == "external"]
        self.assertTrue(external, "清单必须登记跨仓载体")
        for entry in external:
            self.assertEqual(entry.matched_paths, [])

    def test_scope_whitelist_is_exactly_four_values(self):
        """白名单**恰四值** —— 多一个少一个都红（ADR-0004 决策 4）。"""
        self.assertEqual(
            safety_core.SCOPE_WHITELIST,
            frozenset({"repo", "repo-writeonly", "external", "runtime"}),
        )

    def test_unknown_scope_is_rejected(self):
        for bad in ("repo-write:", "Runtime:", "home"):
            with self.assertRaises(ValueError):
                safety_core.parse_manifest(f"{bad}:harness/metrics.py  理由\n")

    def test_manifest_header_scope_set_equals_whitelist(self):
        """头部注释是 scope 集合的声明位 —— 它与代码不一致 ⇒ 清单自相矛盾。"""
        header = safety_core.manifest_scope_set(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(header, safety_core.SCOPE_WHITELIST)

    def test_runtime_entries_cover_all_data_dirs(self):
        """ADR-0001 决策 2 的目录全集都要在清单里（`runtime:`）。

        ⚠ 下面的名字是**手写期望**（不是从 ADR 解析 —— ADR 不是机器可读源，
        另建解析器等于第二处真源）；加目录时须同步改本元组。
        """
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        runtime = {e.glob for e in report.entries if e.scope == "runtime"}
        for name in ("snapshots", "traces", "runs", "arms", "proposals", "datasets"):
            self.assertTrue(
                any(name in g for g in runtime), f"runtime 缺 {name}: {runtime}"
            )

    def test_scope_classification_of_tests_dirs(self):
        """两个「tests」不是一回事：bats 套件可读，harness 自己的测试不可读。"""
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        by_glob = {e.glob: e.scope for e in report.entries}
        self.assertEqual(by_glob.get("tests/**"), "repo-writeonly")
        self.assertEqual(by_glob.get(".github/workflows/**"), "repo-writeonly")
        self.assertEqual(by_glob.get("harness/tests/**"), "repo")

    def test_repo_dot_rdf_is_not_listed(self):
        """本仓 .rddf 是运行态，不是判据资产 ⇒ 不进清单。

        ⚠ 只查**本仓** scope（`repo:` / `repo-writeonly:`）—— `external:link:…/rdd-workflow/.rddf/state/**`
        指的是**被测仓**的 state schema，是跨仓登记项，不在此列。
        """
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        local = [
            e.glob
            for e in report.entries
            if e.scope in safety_core.CHECKED_SCOPES and ".rddf" in e.glob
        ]
        self.assertEqual(local, [])

    def test_writeonly_entries_are_also_matched(self):
        """`repo-writeonly:` 同样要做 glob↔布局核对（否则安全核漏覆盖）。"""
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        writeonly = [e for e in report.entries if e.scope == "repo-writeonly"]
        self.assertTrue(writeonly)
        for entry in writeonly:
            self.assertTrue(entry.matched_paths, f"未匹配: {entry.glob}")

    def test_runtime_and_external_are_not_layout_checked(self):
        """`runtime:` / `external:` 只登记不核对（ADR-0004 决策 4）。"""
        report = safety_core.audit(REPO_ROOT, MANIFEST)
        for entry in report.entries:
            if entry.scope in {"runtime", "external"}:
                self.assertEqual(entry.matched_paths, [], entry.glob)

    def test_unmatched_entry_makes_report_red(self):
        """已核对但匹配 0 个文件 ⇒ 判红（安全核漏覆盖）。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "harness").mkdir()
            (root / "harness" / "x.py").write_text("x = 1\n", encoding="utf-8")
            manifest = root / "m.manifest"
            manifest.write_text("repo:.rddf/state/**  运行态\n", encoding="utf-8")
            report = safety_core.audit(root, manifest)
        self.assertFalse(report.ok)
        self.assertIn(".rddf/state/**", report.unmatched)

    def test_runtime_only_manifest_is_not_red(self):
        """只有 `runtime:` 条目的清单 ⇒ 不判红（不核对 ⇒ 无未匹配）。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "m.manifest"
            manifest.write_text(
                "runtime:~/.local/share/rddf-harness/arms/**  臂索引\n", encoding="utf-8"
            )
            report = safety_core.audit(root, manifest)
        self.assertEqual(report.unmatched, [])
        self.assertTrue(report.ok)
