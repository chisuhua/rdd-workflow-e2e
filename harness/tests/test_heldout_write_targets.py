import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness import run as run_mod  # noqa: E402
from harness.eval import heldout, trial_db  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


class HeldOutRootTest(unittest.TestCase):
    def test_root_is_under_datasets_not_repo(self):
        """held-out 根在状态根 `datasets/` 下（ADR-0001 七目录穷举内），不入 git。"""
        root = heldout.held_out_root()
        self.assertTrue(str(root).endswith("datasets/held-out"))
        self.assertFalse(root.is_relative_to(REPO))

    def test_writer_defaults_exclude_held_out_root(self):
        """**按写目标**（ADR-0003:87）：真实写者入口的默认落点逐一断言不含 held-out 根。

        ⚠ 可 import 的默认常量一律 import（写者默认改动时本测试随动）；
        cli.py 内联构造的两处（task-prompts / arms-index）无模块常量可引，
        以注释钉源——若那两处常量被提出，改测试为 import。
        """
        default_state = Path(run_mod.DEFAULT_OUT).expanduser()   # harness/run.py:24
        root = heldout.held_out_root()
        writers = {
            "metrics/runs": default_state / "runs",      # run.DEFAULT_OUT 派生
            "traces": default_state / "traces",          # harness/trace.py:15（文档性默认）
            "arms-index": trial_db.DEFAULT_STATE_ROOT / "arms",   # cli.py:280 同根内联
            "trial-db": trial_db.DEFAULT_STATE_ROOT / "db",       # trial_db.py:47
            "baseline": REPO / "harness/criteria/baseline.json",  # write_baseline 既定落点
            "task-prompts": REPO / "harness/criteria/task-prompts",  # cli.py:270 内联默认
            "audit-records": REPO / "harness/eval/audits",        # pilot-*.json（审计侧写入）
        }
        for name, target in writers.items():
            self.assertFalse(
                Path(target).resolve().is_relative_to(root),
                f"写者 {name} 的默认落点命中 held-out 根: {target}")

    def test_no_writer_targets_datasets_at_all(self):
        """任何自动化写者的默认落点都不得写进 `datasets/`（held-out 的父目录，判据输入区）。"""
        datasets = heldout.state_root() / "datasets"
        state = heldout.state_root()
        for name in ("runs", "traces", "arms", "db", "proposals", "snapshots"):
            self.assertFalse((state / name).resolve().is_relative_to(datasets), name)
        self.assertFalse(datasets.resolve().is_relative_to(REPO))

    def test_audit_guard_flags_heldout_content(self):
        """守卫判别力（阳性对照）：内容键 + 根路径文本 ⇒ 均判违规。"""
        bad = {
            "pilot": "pilot-009",
            "task_statement": "held-out 题面",
            "path": str(heldout.held_out_root() / "cap-x.json"),
            "nested": {"inner": [{"oracle": "x"}]},
        }
        violations = heldout.audit_record_violations(bad)
        self.assertTrue(any("task_statement" in v for v in violations), violations)
        self.assertTrue(any("oracle" in v for v in violations), violations)
        self.assertTrue(any("根路径文本" in v for v in violations), violations)

    def test_audit_guard_flags_relative_form(self):
        """相对形态 `datasets/held-out/…` 的**值**与**键**都判泄露（D-1 路径明细条款）。"""
        bad_value = {"audit_note": "见 datasets/held-out/cap-x.json 的断言"}
        self.assertTrue(any("根路径文本泄露" in v
                            for v in heldout.audit_record_violations(bad_value)))
        bad_key = {"datasets/held-out/cap-y": "x"}
        self.assertTrue(any("根路径文本泄露(键)" in v
                            for v in heldout.audit_record_violations(bad_key)))

    def test_nested_heldout_flag_checked(self):
        """嵌套层级的 `held_out: true` 记录同样要求 sha 引用（critic NIT：只认顶层键已修）。"""
        nested = {"meta": {"entries": [{"held_out": True, "case_ref": "ho-1"}]}}
        self.assertTrue(any("case_ref" in v for v in heldout.audit_record_violations(nested)))

    def test_audit_guard_accepts_whitelisted_record(self):
        """阴性对照：sha 引用 + id + findings 元数据 ⇒ 无违规（守卫不是恒红）。"""
        good = {"pilot": "pilot-009", "held_out": True,
                "case_ref": "sha256:" + "ab" * 32,
                "findings": [{"case": "ho-x", "check": "c1", "defect": False}]}
        self.assertEqual(heldout.audit_record_violations(good), [])

    def test_heldout_record_requires_sha_ref(self):
        """`held_out: true` 却裸写 case id / 路径 ⇒ 违规（存在性泄露的最低门槛）。"""
        bad = {"pilot": "pilot-009", "held_out": True, "case_ref": "ho-secret-1"}
        self.assertTrue(any("case_ref" in v for v in heldout.audit_record_violations(bad)))


if __name__ == "__main__":
    unittest.main()
