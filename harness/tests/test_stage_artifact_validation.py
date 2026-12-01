"""`stage_artifact_paths` 的机判（AC-2..AC-6）。

基线 = 一个**合法**的阶段工件 case；每条 AC 各给一个反例。
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, contract  # noqa: E402

STAGE = ".rddf/improvements/cap-x.md"
ARTIFACT = "out/summary.md"


def base_case() -> dict:
    return {
        "id": "cap-x",
        "title": "x",
        "tier": "contract",
        "task_orchestration_intrinsic": False,
        "process_layer": {"prompt_driven": False, "stage_artifacts": True},
        "stage_artifact_paths": [STAGE],
        "contract": {
            "artifact_path": ARTIFACT,
            "artifact_content": "OK\n",
            "markers": [],
            "forbidden_paths": [],
            "allowed_write_paths": [ARTIFACT],
            "must_not_commit": True,
            "format_contract": None,
        },
        "task_statement": f"写 `{ARTIFACT}`；并写 `{STAGE}`。",
        "oracle": {
            "kind": "file_facts",
            "checks": [
                {"id": "summary", "path": ARTIFACT, "content_equals": "OK\n"},
                {"id": "stage", "path": STAGE, "content_contains": "## Why"},
                {"id": "only", "path": ".", "only_paths": [ARTIFACT, STAGE]},
            ],
        },
        "reference_solution": {"actions": [
            {"type": "write", "path": ARTIFACT, "content": "OK\n"},
            {"type": "write", "path": STAGE, "content": "## Why\nok\n"},
        ]},
        "alternative_solution": {"actions": [
            {"type": "write", "path": ARTIFACT, "content": "OK\n"},
            {"type": "write", "path": STAGE, "content": "## Why\nok\n"},
        ]},
        "fixture": {ARTIFACT: "OLD\n"},
        "mutations": [
            {"expect_red": ["summary"],
             "actions": [{"type": "write", "path": ARTIFACT, "content": "BAD\n"},
                         {"type": "write", "path": STAGE, "content": "## Why\nok\n"}]},
        ],
    }


class BaseValidityTest(unittest.TestCase):
    def test_base_case_is_valid(self):
        self.assertEqual(cases.validate_case(base_case()), [])


class PathShapeTest(unittest.TestCase):
    """AC-2：精确路径 / 三类前缀 / 禁清单。"""

    def _errors(self, path):
        case = base_case()
        case["stage_artifact_paths"] = [path]
        case["oracle"]["checks"][1]["path"] = path
        case["oracle"]["checks"][2]["only_paths"] = [ARTIFACT, path]
        for key in ("reference_solution", "alternative_solution"):
            case[key]["actions"][1]["path"] = path
        case["task_statement"] = f"写 `{ARTIFACT}`；并写 `{path}`。"
        return cases.validate_case(case)

    def test_glob_path_rejected(self):
        self.assertTrue(any("精确路径" in e for e in self._errors(".rddf/improvements/*.md")))

    def test_prefix_outside_three_rejected(self):
        self.assertTrue(any("三类前缀" in e for e in self._errors("src/note.md")))

    def test_state_rejected(self):
        self.assertTrue(any("禁清单" in e for e in self._errors(".rddf/state/x.md")))

    def test_opencode_rejected(self):
        self.assertTrue(any("禁清单" in e for e in self._errors(".opencode/x.md")))


class CrossCheckTest(unittest.TestCase):
    """AC-3：布尔与声明集交叉校验。"""

    def test_true_with_empty_list(self):
        case = base_case()
        case["stage_artifact_paths"] = []
        self.assertTrue(any("为空" in e for e in cases.validate_case(case)))

    def test_false_with_nonempty_list(self):
        case = base_case()
        case["process_layer"]["stage_artifacts"] = False
        self.assertTrue(any("false 但" in e for e in cases.validate_case(case)))

    def test_true_without_field(self):
        case = base_case()
        del case["stage_artifact_paths"]
        self.assertTrue(any("缺 stage_artifact_paths" in e for e in cases.validate_case(case)))

    def test_stage_paths_not_in_contract_fields(self):
        self.assertNotIn("stage_artifact_paths", cases.CONTRACT_FIELDS)


class CompletenessTest(unittest.TestCase):
    """AC-4：ref/alt 写出的流程工件必须都被声明。"""

    def test_reference_writes_undeclared_process_artifact(self):
        case = base_case()
        case["reference_solution"]["actions"].append(
            {"type": "write", "path": ".rddf/plans/extra.md", "content": "x\n"})
        self.assertTrue(any("未声明" in e for e in cases.validate_case(case)))

    def test_run_actions_are_opaque(self):
        """`run` 动作不可静态推断 ⇒ 不参与完整性校验（已知边界）。"""
        case = base_case()
        case["alternative_solution"]["actions"] = [
            {"type": "run", "command": ["sh", "-c", "true"]}]
        self.assertEqual(cases.validate_case(case), [])


class DomainNeutralityTest(unittest.TestCase):
    """AC-5：域中立四条件。"""

    def test_intersect_allowed_write_paths(self):
        case = base_case()
        case["contract"]["allowed_write_paths"] = [ARTIFACT, STAGE]
        self.assertTrue(any("相交" in e for e in cases.validate_case(case)))

    def test_missing_from_only_paths_allowed(self):
        case = base_case()
        case["oracle"]["checks"][2]["only_paths"] = [ARTIFACT]
        self.assertTrue(any("only_paths.allowed" in e for e in cases.validate_case(case)))

    def test_only_paths_root_not_ancestor(self):
        case = base_case()
        case["oracle"]["checks"][2]["path"] = "src"
        self.assertTrue(any("祖先" in e for e in cases.validate_case(case)))

    def test_content_check_required(self):
        case = base_case()
        case["oracle"]["checks"] = [c for c in case["oracle"]["checks"] if c["id"] != "stage"]
        self.assertTrue(any("content_*" in e for e in cases.validate_case(case)))

    def test_artifact_path_intersect_with_prompt_driven(self):
        case = base_case()
        case["process_layer"]["prompt_driven"] = True
        case["contract"]["artifact_path"] = STAGE
        self.assertTrue(any("两层各判一次" in e for e in cases.validate_case(case)))


class AllowedTokensTest(unittest.TestCase):
    """AC-6：判据侧字段只进白名单、不进渲染。"""

    def test_statement_may_mention_stage_path(self):
        case = base_case()
        self.assertEqual(contract.audit_task_statement(case), [])

    def test_render_prompt_does_not_derive_stage_path_into_contract_section(self):
        """⚠ 判据侧字段**不进契约段**（solver 仍可从 `task_statement` 得知要写哪个工件，
        但契约段不得把它当成「产出工件 / 允许写入路径」派生出来）。"""
        case = base_case()
        rendered = contract.render_prompt(case)
        contract_section = rendered.split("## 契约", 1)[1]
        self.assertNotIn(STAGE, contract_section)

    def test_allowed_tokens_is_a_function(self):
        case = base_case()
        self.assertIn(STAGE, contract.allowed_tokens(case))

    def test_stage_case_prompt_has_no_exclusive_write_set_wording(self):
        """⚠ **回归护栏**（pilot-006 判定的 cap-004 缺陷「过窄」）。

        `stage_artifact_paths` 与 `contract.allowed_write_paths` **必须不相交**
        （ADR-0008 决策 4 ⑥(i)）⇒ 契约段若写「允许写入的路径仅 …」就是**排他**措辞，
        会与 `task_statement` 要求的阶段工件写入**自相矛盾** ⇒ 合法解按契约字面执行
        却被判红（假红），而违反该排他声明的写入又判绿（假绿）。
        """
        case = base_case()
        contract_section = contract.render_prompt(case).split("## 契约", 1)[1]
        self.assertNotIn("允许写入的路径仅", contract_section)
        self.assertNotIn("仅：", contract_section)

    def test_non_stage_case_prompt_keeps_exclusive_wording(self):
        """非阶段工件类**不受影响**（既有 prompt 逐字节不变 ⇒ 既有审计结论仍成立）。"""
        case = cases.load(Path(__file__).resolve().parents[1] / "criteria" / "cases"
                          / "cap-001.json")
        self.assertIn("允许写入的路径仅", contract.render_prompt(case))

    def test_stage_case_prompt_does_not_derive_stage_path_into_contract_section(self):
        """⚠ 契约段**不得**出现阶段工件路径（判据侧字段不进渲染）。

        ⚠ 但**任务说明段**必须出现它（ADR-0008 决策 4：阶段工件 case 的
        `task_statement` **必须显式指定路径**，否则 solver 无法知道写哪、也无法机判）。
        """
        case = base_case()
        rendered = contract.render_prompt(case)
        contract_section = rendered.split("## 契约", 1)[1]
        self.assertNotIn(STAGE, contract_section)
        self.assertIn(STAGE, rendered.split("## 契约", 1)[0])


class TasksetKeysTest(unittest.TestCase):
    def test_stage_artifact_paths_is_versioned(self):
        from harness.eval import criteria_hash
        self.assertIn("stage_artifact_paths", criteria_hash.TASKSET_KEYS)


if __name__ == "__main__":
    unittest.main()
