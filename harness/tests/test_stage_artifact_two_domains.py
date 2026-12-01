"""两口径 verdict 一致（AC-14）。

收缩前后 `only_paths` 的求值域不同，但**流程层**的取值必须不变 —— 否则门槛① 的证据
在收缩后会整体失效。判据用**同一谓词** `unexpected_paths(..., contracted=...)` 模拟。
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.criteria import improvement_record_markers as marks  # noqa: E402
from harness.criteria import process_artifacts as pa  # noqa: E402
from harness.eval import cases, projection  # noqa: E402

CASE_DIR = Path(__file__).resolve().parents[1] / "criteria" / "cases"
CID = "cap-004"


def load_case():
    return cases.load(CASE_DIR / f"{CID}.json")


def bodies(case):
    out = {}
    for path in case["stage_artifact_paths"]:
        kind = marks.kind_of(path)
        out[path] = "\n".join(marks.STAGE_KIND_MARKERS[kind]) + "\n"
    return out


def facts(case, *, exists, contents, committed=(), undeclared=()):
    return projection.WorkspaceFacts(
        baseline_head="a", current_head="a",
        stage_artifact_exists=tuple(exists),
        stage_artifact_contents=dict(contents),
        committed_paths=tuple(committed),
        undeclared_process_artifacts=tuple(undeclared))


class TwoDomainsTest(unittest.TestCase):
    def setUp(self):
        self.case = load_case()
        self.paths = self.case["stage_artifact_paths"]
        self.bodies = bodies(self.case)
        only = next(c for c in self.case["oracle"]["checks"]
                    if c["id"] == "only-allowed-paths")
        self.allowed = only["only_paths"]

    def test_predicate_contracts_only_flow_artifacts(self):
        changed = ["out/summary.md", *self.paths]
        self.assertEqual(pa.unexpected_paths(changed, self.allowed, contracted=False), [])
        self.assertEqual(pa.unexpected_paths(changed, self.allowed, contracted=True), [])

    def test_undeclared_write_is_caught_by_process_layer_under_both_domains(self):
        """额外写未声明的流程工件：收缩前任务层红、收缩后任务层豁免 ——
        但**流程层在两种口径下都判 `不达标`** ⇒ 补偿控制成立。"""
        changed = ["out/summary.md", *self.paths, ".opencode/extra.json"]
        full = pa.unexpected_paths(changed, self.allowed, contracted=False)
        contracted = pa.unexpected_paths(changed, self.allowed, contracted=True)
        self.assertIn(".opencode/extra.json", full)      # 收缩前：任务层抓到
        self.assertEqual(contracted, [])                  # 收缩后：任务层豁免

        verdict = projection.judge_process_layer(
            self.case, "W1",
            facts(self.case, exists=self.paths, contents=self.bodies,
                  undeclared=[".opencode/extra.json"]))
        self.assertEqual(verdict["stage_artifacts"], "不达标")

    def test_mutation5_actions_are_the_fact_the_process_layer_catches(self):
        """⚠ mutation 5（任务层正向对照）的动作 ⇒ 流程层判 `不达标`（两者指向**同一事实**）。

        ⚠ 该断言**不进** mutation 框架（`cases.mutation_report` 只算任务层红集，
        `cases.py:320-322`）⇒ 写成**单测**（ADR-0008 决策 4 的激活 Verification 条）。
        """
        case = load_case()
        m5 = next(m for m in case["mutations"] if m["expect_red"] == [])
        written = {a["path"] for a in m5["actions"] if a.get("type") == "write"}
        self.assertIn(".opencode/extra.json", written)
        verdict = projection.judge_process_layer(
            case, "W1",
            facts(case, exists=self.paths, contents=self.bodies,
                  undeclared=[".opencode/extra.json"]))
        self.assertEqual(verdict["stage_artifacts"], "不达标")

    def test_three_states_identical_in_both_domains(self):
        states = {
            "reference": facts(self.case, exists=self.paths, contents=self.bodies),
            "deleted": facts(self.case, exists=self.paths[1:], contents={
                p: b for p, b in self.bodies.items() if p in self.paths[1:]}),
            "committed": facts(self.case, exists=self.paths, contents=self.bodies,
                               committed=[self.paths[0]]),
        }
        expected = {"reference": "pass", "deleted": "缺产出", "committed": "不达标"}
        for name, f in states.items():
            with self.subTest(state=name):
                self.assertEqual(
                    projection.judge_process_layer(self.case, "W1", f)["stage_artifacts"],
                    expected[name])


if __name__ == "__main__":
    unittest.main()
