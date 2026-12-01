"""CI 单测入口的 **skip 纪律**（ADR-0003 决策 8）与四元组。

判据来源：ADR-0003 决策 8「skip 纪律：评测 gate 必须读取 `executed / pass / fail / skip`
四元组；`skip` 总数超过基线即判红，**不允许「全 skip 但 0 新增失败」通过**」。
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNNER_PATH = REPO_ROOT / "tests" / "scripts" / "run_unit_tests.py"
ALLOWLIST_PATH = REPO_ROOT / "tests" / "scripts" / "unit_test_skip_allowlist.json"


def _load_runner():
    spec = importlib.util.spec_from_file_location("ci_gate_runner", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = _load_runner()


class GatePureFunctionTest(unittest.TestCase):
    """`evaluate_gate` 是纯函数 ⇒ 六种形态可直接断言。"""

    ALLOW = [{"test": "mod.Test.test_ok", "when": "root"}]

    def test_normal_run_passes(self):
        ok, problems = runner.evaluate_gate(
            executed=10, failures=0, skipped=[], allowlist=self.ALLOW,
            env={"root": False})
        self.assertTrue(ok, problems)

    def test_failure_is_red(self):
        ok, problems = runner.evaluate_gate(
            executed=10, failures=1, skipped=[], allowlist=self.ALLOW,
            env={"root": False})
        self.assertFalse(ok)
        self.assertTrue(any("fail=1" in p for p in problems))

    def test_all_skip_is_red(self):
        """ADR-0003 决策 8 明文：「全 skip 但 0 新增失败」**不得**通过。"""
        ok, problems = runner.evaluate_gate(
            executed=0, failures=0, skipped=["x.Y.test_z"], allowlist=self.ALLOW,
            env={"root": False})
        self.assertFalse(ok)
        self.assertTrue(any("executed=0" in p for p in problems))

    def test_every_test_skipped_is_red(self):
        """全部跳过 ⇒ `pass == 0` ⇒ 判红（不是只有「没跑到用例」才红）。"""
        ok, problems = runner.evaluate_gate(
            executed=3, failures=0, skipped=["a.b", "c.d", "e.f"],
            allowlist=self.ALLOW, env={"root": False})
        self.assertFalse(ok)
        self.assertTrue(any("pass=0" in p for p in problems))

    def test_unregistered_skip_is_red(self):
        ok, problems = runner.evaluate_gate(
            executed=5, failures=0, skipped=["mod.Test.test_unknown"],
            allowlist=self.ALLOW, env={"root": False})
        self.assertFalse(ok)
        self.assertTrue(any("未登记" in p for p in problems))

    def test_registered_but_condition_not_met_is_red(self):
        """登记了、但**条件在当前环境不成立**却跳过 ⇒ 同样判红。"""
        ok, problems = runner.evaluate_gate(
            executed=5, failures=0, skipped=["mod.Test.test_ok"],
            allowlist=self.ALLOW, env={"root": False})
        self.assertFalse(ok)
        self.assertTrue(any("条件在当前环境不成立" in p for p in problems))

    def test_registered_and_condition_met_is_green(self):
        ok, problems = runner.evaluate_gate(
            executed=5, failures=0, skipped=["mod.Test.test_ok"],
            allowlist=self.ALLOW, env={"root": True})
        self.assertTrue(ok, problems)


class AllowlistConsistencyTest(unittest.TestCase):
    """登记表与 runner 的条件词表**必须一致**（否则登记项永不生效）。"""

    def test_all_when_values_are_known_conditions(self):
        env = runner.probe_env()
        doc = json.loads(ALLOWLIST_PATH.read_text(encoding="utf-8"))
        self.assertTrue(doc["entries"], "登记表不得为空")
        for entry in doc["entries"]:
            self.assertIn(entry["when"], env,
                          f"登记项 {entry['test']} 用了未知条件 {entry['when']!r}")
            self.assertTrue(entry.get("reason"), "登记项必须写明理由")

    def test_allowlist_entries_reference_existing_tests(self):
        """登记的用例 id 必须**真实存在**（否则是死登记）。"""
        loader = unittest.TestLoader()
        suite = loader.discover(start_dir=str(REPO_ROOT / "harness" / "tests"),
                                top_level_dir=str(REPO_ROOT))
        ids = set()

        def flat(node):
            for item in node:
                if isinstance(item, unittest.TestSuite):
                    yield from flat(item)
                else:
                    yield item.id()

        ids.update(flat(suite))
        doc = json.loads(ALLOWLIST_PATH.read_text(encoding="utf-8"))
        for entry in doc["entries"]:
            self.assertIn(entry["test"], ids, f"登记的用例不存在：{entry['test']}")


class RunnerEndToEndTest(unittest.TestCase):
    """真跑 runner（不是纯函数自证）：全 skip ⇒ 红；全通过 ⇒ 绿。"""

    def _run(self, body: str) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as tmp:
            suite_dir = Path(tmp) / "suite"
            suite_dir.mkdir()
            (suite_dir / "test_sample.py").write_text(body, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(RUNNER_PATH),
                 "--suite-dir", str(suite_dir), "--top-level", str(suite_dir),
                 "--allowlist", str(ALLOWLIST_PATH)],
                capture_output=True, text=True, check=False)

    def test_all_skip_run_is_red(self):
        proc = self._run(
            "import unittest\n\n"
            "class SampleTest(unittest.TestCase):\n"
            "    def test_skips(self):\n"
            "        self.skipTest('always')\n")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("pass=0", proc.stderr)

    def test_all_pass_run_is_green(self):
        proc = self._run(
            "import unittest\n\n"
            "class SampleTest(unittest.TestCase):\n"
            "    def test_passes(self):\n"
            "        self.assertTrue(True)\n")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertEqual(payload["executed"], 1)
        self.assertEqual(payload["pass"], 1)
        self.assertEqual(payload["fail"], 0)
        self.assertEqual(payload["skip"], 0)


class FourTupleTest(unittest.TestCase):
    """四元组恒等式：`executed = pass + fail + skip`。"""

    def test_identity_holds_for_a_real_result(self):
        result = unittest.TestResult()
        runner_mod = runner

        class _Fake(unittest.TestCase):
            def test_ok(self):
                pass

            def test_bad(self):
                raise AssertionError("boom")

            def test_skip(self):
                self.skipTest("s")

        suite = unittest.TestSuite([_Fake("test_ok"), _Fake("test_bad"), _Fake("test_skip")])
        suite.run(result)
        four = runner_mod.four_tuple(result)
        self.assertEqual(four["executed"], three := four["pass"] + four["fail"] + four["skip"])
        self.assertEqual(three, 3)
        self.assertEqual(four["fail"], 1)
        self.assertEqual(four["skip"], 1)


if __name__ == "__main__":
    unittest.main()
