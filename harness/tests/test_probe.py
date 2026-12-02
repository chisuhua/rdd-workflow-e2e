import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import feasibility, probe  # noqa: E402

#: 集成层的**三项外部前置**（缺任一项 ⇒ **跳过**，不是 error）。
#: ⚠ 与 `tests/scripts/unit_test_skip_allowlist.json` 的
#: `probe_integration_unavailable` 条件**同一判定** ⇒ 跳过可被登记、被计数。
HAVE_SUDO = subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0
HAVE_SETPRIV = shutil.which("setpriv") is not None
HAVE_SYSTEM_PYTHON = os.path.exists("/usr/bin/python3")
PROBE_INTEGRATION_MISSING = [
    name for name, ok in (("passwordless sudo", HAVE_SUDO),
                          ("setpriv", HAVE_SETPRIV),
                          ("/usr/bin/python3", HAVE_SYSTEM_PYTHON)) if not ok
]


class AttestationTest(unittest.TestCase):
    def test_requires_three_keys(self):
        with self.assertRaises(ValueError) as ctx:
            feasibility.build_attestation({"home_isolated": True})
        self.assertIn("uid_switchable", str(ctx.exception))

    def test_rejects_non_bool(self):
        with self.assertRaises(ValueError):
            feasibility.build_attestation(
                {"home_isolated": 1, "uid_switchable": True, "arms_unreadable_by_solver": True}
            )

    def test_all_true_passes(self):
        att = feasibility.build_attestation(
            {"home_isolated": True, "uid_switchable": True, "arms_unreadable_by_solver": True,
             "solver_uid": 65534, "checked_at": "t", "method": {}}
        )
        self.assertTrue(att["arms_unreadable_by_solver"])

    def test_gate_open_requires_all_three(self):
        self.assertTrue(feasibility.gate_open(
            {"home_isolated": True, "uid_switchable": True, "arms_unreadable_by_solver": True}))
        self.assertFalse(feasibility.gate_open(
            {"home_isolated": True, "uid_switchable": False, "arms_unreadable_by_solver": True}))


class ProbeUnitTest(unittest.TestCase):
    """无 sudo 层：同 uid + chmod 构造三态真值。"""

    def test_three_states_match_truth(self):
        if os.geteuid() == 0:
            self.skipTest("root 对 chmod 000 无效 ⇒ 三态真值会翻转（记为 skipped，不计 pass）")
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ok = d / "ok"
            ok.mkdir()
            noread = d / "noread"
            noread.mkdir()
            (noread / "f").write_text("x")
            os.chmod(noread, 0o000)
            missing = d / "missing"
            states = probe.collect([str(ok), str(noread), str(missing)])
        self.assertTrue(states[str(ok)]["exists"])
        self.assertTrue(states[str(ok)]["readable"])
        self.assertTrue(states[str(noread)]["exists"])
        self.assertFalse(states[str(noread)]["readable"])
        self.assertFalse(states[str(missing)]["exists"])

    def test_writable_uses_real_create_delete(self):
        if os.geteuid() == 0:
            self.skipTest("root 无视权限位")
        with tempfile.TemporaryDirectory() as tmp:
            ro = Path(tmp) / "ro"
            ro.mkdir()
            os.chmod(ro, 0o555)
            rw = Path(tmp) / "rw"
            rw.mkdir()
            try:
                states = probe.collect([str(ro), str(rw)])
            finally:
                os.chmod(ro, 0o755)
        self.assertFalse(states[str(ro)]["writable"])
        self.assertTrue(states[str(rw)]["writable"])

    def test_anchor_prefix_exits_2(self):
        for bad in ("~/secret", "env:VAR/x", "link:/tmp/x"):
            with self.subTest(bad):
                with self.assertRaises(SystemExit) as ctx:
                    probe.collect([bad])
                self.assertEqual(ctx.exception.code, 2)

    def test_glob_limit_caps_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for i in range(20):
                (d / f"c{i}").mkdir()
            states = probe.collect_glob(str(d) + "/**")
        self.assertLessEqual(len(states), 9)   # 锚点目录 + ≤8 直系子项

    def test_dir_node_key_matches_glob_pattern(self):
        """目录节点的 key 必须能被 `…/arms/**` 匹配（靠记直系子项兜住）。"""
        import fnmatch
        with tempfile.TemporaryDirectory() as tmp:
            arms = Path(tmp) / "arms"
            arms.mkdir()
            (arms / "a.jsonl").write_text("{}")
            states = probe.collect_glob(str(arms) + "/**")
        self.assertTrue(any(fnmatch.fnmatchcase(k, str(arms) + "/**") for k in states), states)


class ProbeIdentityIntegrationTest(unittest.TestCase):
    """需 sudo + setpriv；无则 skip 并**记为 skipped、不计 pass**。"""

    def setUp(self):
        if PROBE_INTEGRATION_MISSING:
            self.skipTest("集成层前置不满足（缺 %s）⇒ skipped（不计 pass）"
                          % "、".join(PROBE_INTEGRATION_MISSING))

    def test_self_reported_euid_differs_from_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "t"
            target.write_text("x")
            os.chmod(tmp, 0o755)
            result = probe.collect_as_uid(str(target), solver_uid=65534)
        self.assertEqual(result["euid"], 65534)
        self.assertNotEqual(result["euid"], os.geteuid())
        self.assertTrue(result["ok"])

    def test_arms_unreadable_by_independent_uid(self):
        """⚠ 必须先造临时 arms/（本机原本没有）。"""
        with tempfile.TemporaryDirectory() as tmp:
            arms = Path(tmp) / "arms"
            arms.mkdir()
            (arms / "x.jsonl").write_text("{}\n")
            os.chmod(tmp, 0o755)
            os.chmod(arms, 0o700)
            result = probe.collect_as_uid(str(arms / "x.jsonl"), solver_uid=65534)
        self.assertEqual(result["error"], "PermissionError")
        self.assertEqual(result["errno"], 13)


if __name__ == "__main__":
    unittest.main()
