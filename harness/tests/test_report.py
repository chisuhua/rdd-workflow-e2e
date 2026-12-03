import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import report as report_mod  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "dual-path-report"


def _trial(task_id: str, arm: str, **overrides) -> dict:
    base = {
        "task_id": task_id,
        "arm": arm,
        "interrupted_by_path_switch": False,
        "overlay_induced_failure": False,
        "task_orchestration_intrinsic": False,
        "intrinsic_reason": "",
        "artifacts_domain": {"include": ["src/**"], "exclude": [".rddf/state/**"]},
        "task_layer": {
            "oracle_passed": True,
            "changed_files": ["src/a.py"],
            "sub_scores": {"x": 1},
        },
        "process_layer": {
            "host_enforced": "pass",
            "prompt_driven": "pass",
            "stage_artifacts": "pass",
        },
    }
    base.update(overrides)
    return base


def valid_fixture() -> dict:
    """3 任务 × 3 臂的合法 fixture（内联构造，不依赖磁盘 fixture）。"""
    trials = []
    for task_id in ("t1", "t2", "t3"):
        for arm in ("W0", "W1", "W2"):
            trials.append(_trial(task_id, arm))
    return {
        "run": {
            "run_id": "run-1",
            "partial": False,
            "arm_order": ["W0", "W1", "W2"],
            "planned_trials": 9,
            "trials_executed": 9,
            "max_trials": None,
            "wall_clock_cap_s": None,
            "wall_clock_s": 12.5,
            "cost": {
                "budget_usd": 1.0,
                "cost_usd_actual": 0.4,
                "cost_coverage": 1.0,
                "cost_source": "session_db",
            },
        },
        "trials": trials,
        "taskset": {},
    }


class FixtureValidationTest(unittest.TestCase):
    def test_valid_fixture_passes(self):
        report_mod.validate_fixture(valid_fixture())

    def test_missing_required_key_names_the_key(self):
        bad = valid_fixture()
        del bad["taskset"]
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.validate_fixture(bad)
        self.assertIn("taskset", str(ctx.exception))

    def test_unknown_key_is_rejected(self):
        bad = valid_fixture()
        bad["extra_key"] = 1
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.validate_fixture(bad)
        self.assertIn("extra_key", str(ctx.exception))

    def test_type_drift_is_rejected(self):
        bad = valid_fixture()
        bad["run"]["partial"] = "false"
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_trial_arm_must_be_in_arm_order(self):
        bad = valid_fixture()
        bad["run"]["arm_order"] = ["W1", "W2"]
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_arm_order_must_start_with_reference_arm(self):
        """ADR-0008 决策 5：`arm_order[0]` 必须是 W0（参照臂），否则静默错指。"""
        bad = valid_fixture()
        bad["run"]["arm_order"] = ["W1", "W0", "W2"]
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.validate_fixture(bad)
        self.assertIn("arm_order[0]", str(ctx.exception))

    def test_intrinsic_without_reason_is_rejected(self):
        bad = valid_fixture()
        bad["trials"][0]["task_orchestration_intrinsic"] = True
        bad["trials"][0]["intrinsic_reason"] = ""
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_empty_fixture_is_rejected(self):
        bad = valid_fixture()
        bad["trials"] = []
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_partial_mismatch_is_rejected(self):
        """partial=true 但无截断事实（executed==planned 且墙钟未触顶）⇒ 报错。"""
        bad = valid_fixture()
        bad["run"]["partial"] = True
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_truncated_without_partial_is_rejected(self):
        bad = valid_fixture()
        bad["run"]["trials_executed"] = 8
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_cost_coverage_and_actual_must_be_bidirectionally_consistent(self):
        for overrides in (
            {"cost_usd_actual": None, "cost_coverage": 0.5},
            {"cost_usd_actual": 0.1, "cost_coverage": 0.0},
        ):
            bad = valid_fixture()
            bad["run"]["cost"].update(overrides)
            with self.assertRaises(report_mod.ReportError):
                report_mod.validate_fixture(bad)

    def test_zero_actual_is_legal_when_coverage_positive(self):
        fixture = valid_fixture()
        fixture["run"]["cost"].update({"cost_usd_actual": 0.0, "cost_coverage": 1.0})
        report_mod.validate_fixture(fixture)

    def test_cost_source_enum_and_observed_mapping(self):
        bad = valid_fixture()
        bad["run"]["cost"]["cost_source"] = "billing"
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

        bad = valid_fixture()
        bad["run"]["cost"].update({"cost_coverage": 0.0, "cost_usd_actual": None})
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_unobserved_run_uses_none_source(self):
        fixture = valid_fixture()
        fixture["run"]["cost"].update(
            {"cost_usd_actual": None, "cost_coverage": 0.0, "cost_source": "none"}
        )
        report_mod.validate_fixture(fixture)

    def test_negative_caps_are_rejected(self):
        bad = valid_fixture()
        bad["run"]["max_trials"] = -1
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)

    def test_duplicate_arm_in_arm_order_is_rejected(self):
        bad = valid_fixture()
        bad["run"]["arm_order"] = ["W1", "W1", "W2"]
        with self.assertRaises(report_mod.ReportError):
            report_mod.validate_fixture(bad)


if __name__ == "__main__":
    unittest.main()


class FixtureOnDiskTest(unittest.TestCase):
    def test_all_fixtures_validate(self):
        for path in sorted(FIXTURES.glob("*.json")):
            with self.subTest(path.name):
                report_mod.validate_fixture(json.loads(path.read_text(encoding="utf-8")))

    def test_golden_has_at_least_six_sections(self):
        text = (FIXTURES / "template.golden.md").read_text(encoding="utf-8")
        sections = [line for line in text.splitlines() if line.startswith("## ")]
        self.assertGreaterEqual(len(sections), 6)

    def test_golden_has_no_ranking_section(self):
        text = (FIXTURES / "template.golden.md").read_text(encoding="utf-8")
        for bad in ("排名", "总分", "排行"):
            self.assertNotIn(bad, text)


if __name__ == "__main__":
    unittest.main()


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def gen(fixture, **kw):
    return report_mod.build(fixture if isinstance(fixture, list) else [fixture], **kw)


TS = "2026-01-01T00:00:00Z"


class PairsTest(unittest.TestCase):
    def test_equations_hold(self):
        m = gen(load("valid.json"), generated_at=TS)["pairs"]["main"]
        self.assertEqual(
            m["paired"] + sum(m["excluded"].values()) + m["unpaired_missing_arm"],
            m["candidates"],
        )

    def test_taskset_size_and_cases(self):
        rep = gen(load("valid.json"), generated_at=TS)
        self.assertEqual(rep["task_layer"]["taskset_size"], 3)
        self.assertEqual(rep["task_layer"]["cases"], 9)

    def test_overlay_exclusion_is_symmetric(self):
        m = gen(load("valid.json"), generated_at=TS)["pairs"]["main"]
        self.assertEqual(m["excluded"]["overlay"], 1)
        self.assertEqual(m["paired"], 1)

    def test_path_switch_exclusion(self):
        m = gen(load("valid.json"), generated_at=TS)["pairs"]["main"]
        self.assertEqual(m["excluded"]["path_switch"], 1)

    def test_ratio_denominator_is_candidates(self):
        m = gen(load("valid.json"), generated_at=TS)["pairs"]["main"]
        self.assertAlmostEqual(m["overlay_excluded_ratio"], 1 / 3)

    def test_unusable_boundary(self):
        rep = gen(load("valid.json"), generated_at=TS)
        m = rep["pairs"]["main"]
        self.assertEqual(m["overlay_excluded_ratio_threshold"], report_mod.OVERLAY_EXCLUDED_RATIO_MAX)
        self.assertTrue(m["unusable"])

    def test_usable_when_ratio_below_threshold(self):
        m = gen(load("reject-domain-in.json"), generated_at=TS)["pairs"]["main"]
        self.assertFalse(m["unusable"])

    def test_w0_side_exists(self):
        rep = gen(load("valid.json"), generated_at=TS)
        self.assertIn("w0", rep["pairs"])
        self.assertEqual(rep["pairs"]["w0"]["candidates"], 3)


class FlipTest(unittest.TestCase):
    def test_four_classes_sum_to_paired(self):
        rep = gen(load("valid.json"), generated_at=TS)
        fc = rep["flip_counts"]["main"]
        self.assertEqual(
            set(fc),
            {"improved", "regressed", "same", "rejected_same_score_different_behavior"},
        )
        self.assertEqual(sum(fc.values()), rep["pairs"]["main"]["paired"])

    def test_improved_class(self):
        fc = gen(load("valid.json"), generated_at=TS)["flip_counts"]["main"]
        self.assertEqual(fc["improved"], 1)

    def test_path_normalization(self):
        self.assertEqual(report_mod._normalize_path("./src/a.py"), "src/a.py")
        self.assertEqual(report_mod._normalize_path("src/a.py/"), "src/a.py")
        self.assertEqual(report_mod._normalize_path("src\\a.py"), "src/a.py")

    def test_in_domain_difference_is_rejected(self):
        fc = gen(load("reject-domain-in.json"), generated_at=TS)["flip_counts"]["main"]
        self.assertEqual(fc["rejected_same_score_different_behavior"], 1)

    def test_out_of_domain_difference_is_not_rejected(self):
        fc = gen(load("reject-domain-out.json"), generated_at=TS)["flip_counts"]["main"]
        self.assertEqual(fc["rejected_same_score_different_behavior"], 0)
        self.assertEqual(fc["same"], 1)

    def test_sub_scores_key_order_insensitive(self):
        self.assertEqual(
            report_mod._norm_sub_scores({"a": 1, "b": 2}),
            report_mod._norm_sub_scores({"b": 2, "a": 1}),
        )


class ConclusionsTest(unittest.TestCase):
    def test_verdict_and_kind_enums(self):
        for c in gen(load("valid.json"), generated_at=TS)["conclusions"]:
            self.assertIn(c["verdict"], report_mod.VERDICTS)
            self.assertIn(c["kind"], report_mod.CONCLUSION_KINDS)

    def test_at_least_one_delta_on_valid_fixture(self):
        rep = gen(load("valid.json"), generated_at=TS)
        self.assertTrue(any(c["kind"] == "delta" for c in rep["conclusions"]))

    def test_partial_run_cannot_back_delta(self):
        rep = gen(load("partial.json"), generated_at=TS)
        partial_runs = set(rep["limitations"]["partial_runs"])
        self.assertTrue(partial_runs)
        for c in rep["conclusions"]:
            if c["kind"] == "delta":
                self.assertFalse(set(c["evidence"]["run_ids"]) <= partial_runs)

    def test_basis_refs_resolve(self):
        rep = gen(load("valid.json"), generated_at=TS)
        for c in rep["conclusions"]:
            for ref in c["basis_refs"]:
                self.assertIsNotNone(report_mod.resolve_pointer(rep, ref), ref)

    def test_dangling_basis_ref_is_rejected(self):
        with self.assertRaises(report_mod.ReportError):
            report_mod.resolve_pointer({"a": 1}, "/nonexistent")


class ProcessLayerTest(unittest.TestCase):
    def test_four_groups_present(self):
        pl = gen(load("valid.json"), generated_at=TS)["process_layer"]
        self.assertEqual(
            set(pl), {"host_enforced", "prompt_driven", "stage_artifacts", "safety_invariants"}
        )

    def test_w0_not_applicable_for_prompt_and_stage(self):
        pl = gen(load("valid.json"), generated_at=TS)["process_layer"]
        self.assertEqual(pl["prompt_driven"]["arm_1"], report_mod.NOT_APPLICABLE)
        self.assertEqual(pl["stage_artifacts"]["arm_1"], report_mod.NOT_APPLICABLE)

    def test_inconsistent_safety_invariant_is_red(self):
        bad = copy.deepcopy(load("valid.json"))
        bad["trials"][0]["process_layer"]["host_enforced"] = "fail"
        with self.assertRaises(report_mod.ReportError):
            gen(bad, generated_at=TS)


class AnonymizeTest(unittest.TestCase):
    def test_no_arm_literal_anywhere_in_default_output(self):
        rep = gen(load("valid.json"), generated_at=TS)
        text = json.dumps(rep, ensure_ascii=False)
        for arm in ("W0", "W1", "W2"):
            self.assertNotIn(arm, text)

    def test_arm_map_absent_by_default(self):
        rep = gen(load("valid.json"), generated_at=TS)
        self.assertNotIn("arm_map", rep)
        self.assertNotIn("reveal", rep)

    def test_reveal_adds_map_and_keeps_body(self):
        plain = gen(load("valid.json"), generated_at=TS)
        revealed = gen(load("valid.json"), generated_at=TS,
                       reveal={"revealed_by": "x", "revealed_at": TS, "reason": "audit"})
        self.assertEqual(revealed["arm_map"], {"arm_1": "W0", "arm_2": "W1", "arm_3": "W2"})
        body = {k: v for k, v in revealed.items() if k not in {"arm_map", "reveal"}}
        self.assertEqual(plain, body)


class MarkdownTest(unittest.TestCase):
    def _golden_sections(self):
        text = (FIXTURES / "template.golden.md").read_text(encoding="utf-8")
        return [line for line in text.splitlines() if line.startswith("## ")]

    def test_sections_match_golden(self):
        md = report_mod.render_markdown(gen(load("valid.json"), generated_at=TS))
        self.assertEqual([line for line in md.splitlines() if line.startswith("## ")],
                         self._golden_sections())

    def test_template_constant_matches_golden(self):
        self.assertEqual([f"## {s}" for s in report_mod.SECTIONS], self._golden_sections())

    def test_mutation_injected_total_section_breaks_equality(self):
        bad = tuple(report_mod.SECTIONS) + ("总分排行",)
        md = report_mod.render_markdown(gen(load("valid.json"), generated_at=TS), sections=bad)
        self.assertNotEqual([line for line in md.splitlines() if line.startswith("## ")],
                            self._golden_sections())


class SchemaTest(unittest.TestCase):
    def test_exact_key_sets(self):
        rep = gen(load("valid.json"), generated_at=TS)
        self.assertEqual(set(rep), report_mod.REPORT_EXACT_KEYS[""])
        for side in ("main", "w0"):
            self.assertEqual(set(rep["pairs"][side]), report_mod.REPORT_EXACT_KEYS["pairs.side"])
            self.assertEqual(set(rep["pairs"][side]["excluded"]), {"path_switch", "intrinsic", "overlay"})
            self.assertEqual(set(rep["flip_counts"][side]), report_mod.REPORT_EXACT_KEYS["flip_counts.side"])
        self.assertEqual(set(rep["task_layer"]), report_mod.REPORT_EXACT_KEYS["task_layer"])
        self.assertEqual(set(rep["process_layer"]), report_mod.REPORT_EXACT_KEYS["process_layer"])
        self.assertEqual(set(rep["limitations"]), report_mod.REPORT_EXACT_KEYS["limitations"])
        for run in rep["runs"]:
            self.assertEqual(set(run), report_mod.REPORT_EXACT_KEYS["run"])
        for c in rep["conclusions"]:
            self.assertEqual(set(c), report_mod.REPORT_EXACT_KEYS["conclusion"])

    def test_no_forbidden_keys_anywhere(self):
        rep = gen(load("valid.json"), generated_at=TS)
        for key in report_mod._walk_keys(rep):
            self.assertNotIn(key.lower(), report_mod.FORBIDDEN_KEYS, key)

    def test_limitations_five_fields_and_statements(self):
        lim = gen(load("valid.json"), generated_at=TS)["limitations"]
        self.assertEqual(set(lim), report_mod.REPORT_EXACT_KEYS["limitations"])
        self.assertTrue(lim["blindness"])
        self.assertTrue(lim["permission_deny"])
        self.assertIn("intrinsic", lim["denominators"])


class ReproducibilityTest(unittest.TestCase):
    def test_generated_at_is_injectable(self):
        rep = gen(load("valid.json"), generated_at=TS)
        self.assertEqual(rep["generated_at"], TS)

    def test_input_sha256_is_stable_and_sensitive(self):
        a = gen(load("valid.json"), generated_at=TS)
        b = gen(load("valid.json"), generated_at=TS)
        self.assertEqual(a["input_sha256"], b["input_sha256"])
        mutated = copy.deepcopy(load("valid.json"))
        mutated["run"]["run_id"] = "run-1x"
        c = gen(mutated, generated_at=TS)
        self.assertNotEqual(a["input_sha256"], c["input_sha256"])

    def test_pair_sources_lists_both_runs(self):
        rep = gen([load("partial.json"), load("completing.json")], generated_at=TS)
        self.assertTrue(all(len(v) == 2 for v in rep["pair_sources"].values()), rep["pair_sources"])

    def test_conflicting_duplicate_is_rejected(self):
        with self.assertRaises(report_mod.ReportError):
            gen([load("partial.json"), load("conflicting.json")], generated_at=TS)


if __name__ == "__main__":
    unittest.main()


class MarkdownAnonymityTest(unittest.TestCase):
    def test_markdown_has_no_arm_literal_either(self):
        md = report_mod.render_markdown(gen(load("valid.json"), generated_at=TS))
        for arm in ("W0", "W1", "W2"):
            self.assertNotIn(arm, md)


if __name__ == "__main__":
    unittest.main()


class ProcessVerdictTest(unittest.TestCase):
    """AC-14 / AC-15 / AC-16 / AC-17：聚合、词表、Markdown、limitations。"""

    def _fixture_with(self, **per_trial):
        fx = valid_fixture()
        for tr in fx["trials"]:
            for k, v in per_trial.items():
                tr["process_layer"][k] = v
        return fx

    def test_multi_task_report_builds(self):
        """AC-14：同臂跨 task 取值不同 ⇒ 聚合而非抛错。

        ⚠ 直接测 `build_process_layer`（不经过 `build` 的**臂名匿名化**）⇒
        断言按真实臂名写，避免 `arm_1` 到底是哪个臂的脆弱性。
        """
        by_task = {}
        for tr in valid_fixture()["trials"]:
            by_task.setdefault(tr["task_id"], {})[tr["arm"]] = tr
        by_task["t2"]["W1"]["process_layer"]["prompt_driven"] = "不适用"
        out = report_mod.build_process_layer(by_task, ["W0", "W1", "W2"])
        self.assertEqual(out["prompt_driven"]["W1"], "pass")
        # 端到端：整份报告必须能产出（此前会抛『在臂 W1 内不一致』）。
        fx = valid_fixture()
        for tr in fx["trials"]:
            if tr["arm"] == "W1" and tr["task_id"] == "t2":
                tr["process_layer"]["prompt_driven"] = "不适用"
        report_mod.build([fx], generated_at=TS)

    def test_host_enforced_still_strict(self):
        """AC-14：`host_enforced` 同臂跨 task 不一致 ⇒ 仍抛错。"""
        fx = valid_fixture()
        for tr in fx["trials"]:
            if tr["arm"] == "W1" and tr["task_id"] == "t2":
                tr["process_layer"]["host_enforced"] = "fail"
        with self.assertRaises(report_mod.ReportError):
            report_mod.build([fx], generated_at=TS)

    def test_illegal_verdict_rejected(self):
        """AC-15：非法取值 ⇒ ReportError。"""
        fx = valid_fixture()
        fx["trials"][0]["process_layer"]["prompt_driven"] = "随便"
        with self.assertRaises(report_mod.ReportError):
            report_mod.build([fx], generated_at=TS)

    def test_missing_output_is_a_legal_verdict(self):
        """AC-15：第四值「缺产出」合法。"""
        fx = valid_fixture()
        fx["trials"][0]["process_layer"]["prompt_driven"] = "缺产出"
        report_mod.build([fx], generated_at=TS)

    def test_markdown_has_two_more_lines(self):
        """AC-16：人读报告里流程层不再只有 host_enforced。"""
        rep = report_mod.build([valid_fixture()], generated_at=TS)
        md = report_mod.render_markdown(rep)
        self.assertIn("prompt_driven", md)
        self.assertIn("stage_artifacts", md)

    def test_markdown_reports_cost_coverage_source_and_lower_bound(self):
        """AC-31：cost_coverage / cost_source / coverage<1 ⇒ 下界提示。"""
        fixture = valid_fixture()
        fixture["run"]["cost"].update(
            {"cost_usd_actual": 0.2, "cost_coverage": 0.5, "cost_source": "session_db"}
        )
        md = report_mod.render_markdown(report_mod.build([fixture], generated_at=TS))
        self.assertIn("cost_coverage", md)
        self.assertIn("cost_source", md)
        self.assertIn("下界", md)

    def test_empty_plan_is_not_partial(self):
        """AC-24：planned_trials=0 ⇒ partial=false、coverage=0、actual=null。"""
        fixture = valid_fixture()
        fixture["run"].update({"planned_trials": 0, "trials_executed": 0, "partial": False})
        fixture["run"]["cost"].update(
            {"cost_usd_actual": None, "cost_coverage": 0.0, "cost_source": "none"}
        )
        report_mod.validate_fixture(fixture)

    def test_missing_trial_does_not_pollute_aggregation(self):
        """AC-19：某臂某 task 无 trial（status != ok）⇒ 聚合按已有值算，不当「不适用」。"""
        by_task = {}
        for tr in valid_fixture()["trials"]:
            by_task.setdefault(tr["task_id"], {})[tr["arm"]] = tr
        del by_task["t2"]["W1"]          # 该臂该 task 无值
        out = report_mod.build_process_layer(by_task, ["W0", "W1", "W2"])
        self.assertEqual(out["prompt_driven"]["W1"], "pass")

    def test_not_satisfied_enters_limitations(self):
        """AC-17：「不达标」有人处理 ⇒ 进 limitations。

        ⚠ 必须用**非参照臂**（W0 的两项被报告层强制为「不适用」）⇒ 否则「不达标」
        会被抹掉、断言变成假阴性。
        """
        fx = valid_fixture()
        target = next(tr for tr in fx["trials"] if tr["arm"] == "W1")
        target["process_layer"]["prompt_driven"] = "不达标"
        rep = report_mod.build([fx], generated_at=TS)
        self.assertIn("不达标", json.dumps(rep["limitations"], ensure_ascii=False))

    def test_zero_values_aggregate_to_unknown(self):
        """零取值 ⇒ `unknown`（无数据标记，**不得**转成「不适用」）。

        ⚠ 可达性：`build_process_layer` 对 `host_enforced` 先做跨臂一致性检查，
        整臂缺席时 host 也是 `unknown` ⇒ 会先抛 `ReportError`（fail-closed）。
        故 `unknown` 在报告路径上只可能出现在**聚合函数本身**，这里直接测它。
        """
        self.assertEqual(report_mod._aggregate_process_verdicts(set()), "unknown")
        self.assertEqual(report_mod._aggregate_process_verdicts({"不适用"}), "不适用")
        self.assertEqual(report_mod._aggregate_process_verdicts({"pass", "缺产出"}), "缺产出")


class CrossVersionPairingTest(unittest.TestCase):
    """跨 `schema_version` / `taskset_version` 的配对**自动拒绝**（原为纯文档约束）。"""

    def _fx(self, *, run_id: str = "run-1", schema_version=None, taskset_version=None) -> dict:
        fx = valid_fixture()
        fx["run"]["run_id"] = run_id
        if schema_version is not None:
            fx["taskset"]["schema_version"] = schema_version
        if taskset_version is not None:
            fx["taskset"]["taskset_version"] = taskset_version
        return fx

    def test_mixed_schema_version_is_refused(self):
        a = self._fx(run_id="run-a", schema_version=3)
        b = self._fx(run_id="run-b", schema_version=2)
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.build([a, b], generated_at=TS)
        self.assertIn("schema_version", str(ctx.exception))

    def test_mixed_taskset_version_is_refused(self):
        a = self._fx(run_id="run-a", taskset_version="a" * 64)
        b = self._fx(run_id="run-b", taskset_version="b" * 64)
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.build([a, b], generated_at=TS)
        self.assertIn("taskset_version", str(ctx.exception))

    def test_same_version_is_allowed(self):
        a = self._fx(run_id="run-a", schema_version=3, taskset_version="a" * 64)
        b = self._fx(run_id="run-b", schema_version=3, taskset_version="a" * 64)
        rep = report_mod.build([a, b], generated_at=TS)
        self.assertEqual(len(rep["runs"]), 2)

    def test_partially_declared_is_refused(self):
        """一个声明、一个不声明 ⇒ 无法判定可比 ⇒ 拒绝（fail-closed）。"""
        a = self._fx(run_id="run-a", schema_version=3)
        b = self._fx(run_id="run-b")
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.build([a, b], generated_at=TS)
        self.assertIn("未声明版本", str(ctx.exception))

    def test_incomplete_version_declaration_is_refused(self):
        """`taskset` 段**非空**却缺版本键 ⇒ 声明不完整（键名拼错？）⇒ 拒绝。

        ⚠ 防「键名打错 ⇒ 静默落入未声明分支 ⇒ 放行」。
        ⚠ 注意：`taskset` 段**整体为空** ⇒ 才是「未声明」（历史 fixture 形态）⇒ 放行。
        """
        fx = self._fx(run_id="run-a", schema_version=3)
        fx["taskset"] = {"schema_version": 3, "typo_taskset_version": "x" * 64}
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.build([fx], generated_at=TS)
        self.assertIn("版本声明不完整", str(ctx.exception))

    def test_null_version_value_is_refused(self):
        """`taskset` 段里的 **null 值**与缺键同等对待 ⇒ 拒绝。

        ⚠ 否则 `{"schema_version": 3, "taskset_version": null}` 会「声明齐全」地混过去
        （null 永不参与比对 ⇒ 被读成「未声明」⇒ 报告却隐含声称配对已机判）。
        """
        fx = self._fx(run_id="run-a", schema_version=3)
        fx["taskset"]["taskset_version"] = None
        with self.assertRaises(report_mod.ReportError) as ctx:
            report_mod.build([fx], generated_at=TS)
        self.assertIn("版本声明不完整", str(ctx.exception))

    def test_undeclared_is_allowed_and_declared_as_unverified(self):
        """全部未声明 ⇒ 放行（不是混读），但 `cross_boundary` 须**如实**声明未被机判。"""
        rep = report_mod.build([valid_fixture()], generated_at=TS)
        text = rep["limitations"]["cross_boundary"]
        self.assertIn("未被机判", text)

    def test_cross_boundary_names_both_jump_causes(self):
        """两个跳变成因（扩量 + 判据实现纳入哈希）须**同时**点名。"""
        rep = report_mod.build([valid_fixture()], generated_at=TS)
        text = rep["limitations"]["cross_boundary"]
        self.assertIn("taskset_version", text)
        self.assertIn("criteria_version", text)

    def test_historical_disk_fixtures_still_build(self):
        """历史 fixture（`taskset: {}`）**不得**因本改动全红。"""
        for path in sorted(FIXTURES.glob("*.json")):
            if path.name == "conflicting.json":
                continue
            with self.subTest(fixture=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                report_mod.build(data, generated_at=TS)
