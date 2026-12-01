"""`.rddf/state/**` 窄守卫（AC-11 / AC-12）。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import projection  # noqa: E402

ALLOWED = ".rddf/state/role-claims.json"


class HostStateGuardTest(unittest.TestCase):
    def _root(self, tmp: Path, files):
        for rel in files:
            target = tmp / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}", encoding="utf-8")
        return tmp

    def test_allowlisted_file_passes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = self._root(Path(d), [ALLOWED])
            self.assertEqual(projection.assert_no_unregistered_state(root), [])

    def test_unregistered_file_raises(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = self._root(Path(d), [".rddf/state/unknown.json"])
            with self.assertRaises(RuntimeError) as ctx:
                projection.assert_no_unregistered_state(root)
            self.assertIn(".rddf/state/unknown.json", str(ctx.exception))

    def test_same_basename_in_subdir_is_not_allowlisted(self):
        """按**相对路径**匹配 ⇒ `sub/role-claims.json` 不能借同名绕过层级。"""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root = self._root(Path(d), [".rddf/state/sub/role-claims.json"])
            with self.assertRaises(RuntimeError):
                projection.assert_no_unregistered_state(root)

    def test_absent_state_dir_is_fine(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(projection.assert_no_unregistered_state(Path(d)), [])

    def test_checks_every_root(self):
        import tempfile
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            good = self._root(Path(a), [ALLOWED])
            bad = self._root(Path(b), [".rddf/state/unknown.json"])
            with self.assertRaises(RuntimeError):
                projection.assert_no_unregistered_state(good, bad)

    def test_allowlist_entries_are_exact_paths(self):
        """条目必须是精确相对路径（禁通配 / 正则）。"""
        for entry in projection.host_state_allowlist():
            self.assertNotIn("*", entry)
            self.assertNotIn("?", entry)
            self.assertNotIn("[", entry)
            self.assertTrue(entry.startswith(".rddf/state/"))

    def test_guard_is_called_unconditionally_in_dual_path_run(self):
        """守卫的调用点必须在 `stage_artifacts` 分支**之外**（无条件）。"""
        raw = (Path(__file__).resolve().parents[1]
               / "eval" / "dual_path_run.py").read_text(encoding="utf-8")
        self.assertIn("assert_no_unregistered_state(", raw)
        # 去掉注释后再看「调用点前 400 字符」是否出现 stage_artifacts 条件
        code = "\n".join(line.split("#", 1)[0] for line in raw.splitlines())
        idx = code.index("assert_no_unregistered_state(")
        window = code[max(0, idx - 400):idx]
        self.assertNotIn("stage_artifacts", window,
                         "守卫不得被包在 stage_artifacts 分支里（必须无条件运行）")


if __name__ == "__main__":
    unittest.main()
