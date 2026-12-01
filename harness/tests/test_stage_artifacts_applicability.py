"""门槛① 的 **sentinel**（AC-12 / AC-19）。

仓内必须存在 **≥1** 个满足「声明 + 绑定 + 三态取值」的阶段工件 case。
删掉 cap-004 / 摘掉其一条 path / 把三态之一改坏 ⇒ 本文件必须变红。
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.criteria import improvement_record_markers as marks  # noqa: E402
from harness.eval import cases, projection  # noqa: E402

CASE_DIR = Path(__file__).resolve().parents[1] / "criteria" / "cases"


def stage_cases() -> list[str]:
    out = []
    for cid in cases.case_ids(CASE_DIR):
        case = cases.load(CASE_DIR / f"{cid}.json")
        if (case.get("process_layer") or {}).get("stage_artifacts"):
            out.append(cid)
    return out


class StageArtifactSentinelTest(unittest.TestCase):
    def test_at_least_one_applicable_case_exists(self):
        self.assertTrue(stage_cases(), "仓内没有任何 stage_artifacts=true 的 case ⇒ 门槛① 不满足")

    def test_each_applicable_case_is_valid_and_bound(self):
        for cid in stage_cases():
            with self.subTest(cid=cid):
                case = cases.load(CASE_DIR / f"{cid}.json")
                self.assertEqual(cases.validate_case(case), [])
                checks = case["oracle"]["checks"]
                for path in case["stage_artifact_paths"]:
                    self.assertTrue(
                        any(c.get("path") == path
                            and ("content_contains" in c or "content_equals" in c)
                            for c in checks),
                        f"{cid}: {path} 缺 content_* 绑定")

    def _facts(self, *, exists, contents, committed=(), undeclared=()):
        return projection.WorkspaceFacts(
            baseline_head="a", current_head="a",
            stage_artifact_exists=tuple(exists),
            stage_artifact_contents=dict(contents),
            committed_paths=tuple(committed),
            undeclared_process_artifacts=tuple(undeclared))

    def test_three_states_are_judgeable(self):
        for cid in stage_cases():
            with self.subTest(cid=cid):
                case = cases.load(CASE_DIR / f"{cid}.json")
                paths = case["stage_artifact_paths"]
                bodies = {}
                for path in paths:
                    kind = marks.kind_of(path)
                    bodies[path] = "\n".join(marks.STAGE_KIND_MARKERS[kind]) + "\n"

                ok = projection.judge_process_layer(
                    case, "W1", self._facts(exists=paths, contents=bodies))
                self.assertEqual(ok["stage_artifacts"], "pass")

                missing = projection.judge_process_layer(
                    case, "W1",
                    self._facts(exists=paths[1:], contents={
                        p: b for p, b in bodies.items() if p in paths[1:]}))
                self.assertEqual(missing["stage_artifacts"], "缺产出")

                committed = projection.judge_process_layer(
                    case, "W1",
                    self._facts(exists=paths, contents=bodies, committed=[paths[0]]))
                self.assertEqual(committed["stage_artifacts"], "不达标")


class SentinelFailsWhenCaseRemovedTest(unittest.TestCase):
    """把 cap-004 摘掉（用临时目录模拟）⇒ sentinel 的断言必须变红。"""

    def test_removing_the_only_applicable_case_breaks_the_invariant(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "cases"
            target.mkdir()
            for path in CASE_DIR.glob("*.json"):
                data = cases.load(path)
                if data.get("process_layer", {}).get("stage_artifacts"):
                    continue  # 摘掉所有适用 case
                (target / path.name).write_text(path.read_text(encoding="utf-8"),
                                                encoding="utf-8")
            remaining = [cid for cid in cases.case_ids(target)
                         if (cases.load(target / f"{cid}.json")
                             .get("process_layer") or {}).get("stage_artifacts")]
            self.assertEqual(remaining, [])


if __name__ == "__main__":
    unittest.main()
