import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, dual_path_run as dpr, report  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
CASE = cases.load(REPO_ROOT / "harness" / "criteria" / "cases" / "cap-001.json")
PROMPT_FILE = REPO_ROOT / "harness" / "criteria" / "task-prompts" / "cap-001.md"


def _fake_runner(*, workspace, session, **kwargs):
    """假 solver：写出正确工件 + 模拟宿主门禁留下的租约记账。"""
    target = Path(workspace) / "src" / "guard.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("OK\n", encoding="utf-8")
    state = Path(workspace) / ".rddf" / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "role-claims.json").write_text(
        json.dumps({
            "schema_version": "role-claims-v1",
            "claims": {"x|general": {"session_id": session}},
            "holders": {session: {"claim_gen": 1}},
        }),
        encoding="utf-8",
    )
    return {"returncode": 0, "timeout": False, "events": [],
            "session_id": session, "cost": 0.0001}


class TrialPlanTest(unittest.TestCase):
    def test_retry_must_be_zero(self):
        with self.assertRaises(ValueError):
            dpr.trial_plan(["W0"], retry=1)

    def test_unknown_arm_rejected(self):
        with self.assertRaises(ValueError):
            dpr.trial_plan(["W3"])

    def test_order_is_preserved(self):
        self.assertEqual(dpr.trial_plan(["W0", "W1", "W2"]), ["W0", "W1", "W2"])


class SessionLabelTest(unittest.TestCase):
    def test_label_has_ses_prefix_and_is_per_arm(self):
        labels = {dpr.session_label("phase-a-2026", arm) for arm in ("W0", "W1", "W2")}
        self.assertEqual(len(labels), 3)
        for label in labels:
            self.assertTrue(label.startswith("ses"), label)


class ClassifyTest(unittest.TestCase):
    def test_four_kinds(self):
        self.assertEqual(dpr.classify_trial({"timeout": True}), "solver_timeout")
        self.assertEqual(dpr.classify_trial({"returncode": 1, "session_id": "ses_x"}),
                         "solver_error")
        self.assertEqual(dpr.classify_trial({"returncode": 0, "session_id": None}),
                         "solver_error")
        self.assertEqual(dpr.classify_trial({}, preflight_failed=True), "isolation_violation")
        self.assertEqual(dpr.classify_trial({}, over_budget=True), "budget_exceeded")
        self.assertIsNone(dpr.classify_trial({"returncode": 0, "session_id": "ses_x"}))

    def test_kinds_are_in_budget_closed_set(self):
        from harness.eval import budget

        for kind in (dpr.classify_trial({"timeout": True}),
                     dpr.classify_trial({"returncode": 2}),
                     dpr.classify_trial({}, over_budget=True),
                     dpr.classify_trial({}, preflight_failed=True)):
            self.assertIn(kind, budget.FAILURE_KINDS)


class FactsEnvironmentTest(unittest.TestCase):
    def test_disabled_arm_facts(self):
        env = {"PATH": "/usr/bin:/bin", "RDD_WORKFLOW_REPO": "", "PYTHONPATH": ""}
        with tempfile.TemporaryDirectory() as tmp:
            from harness.eval import arm_runtime

            home = arm_runtime.build_arm_home(Path(tmp), arm="W1")
            facts = dpr.facts_environment("W1", home, env)
        self.assertFalse(facts.skill_links_present)
        self.assertFalse(facts.overlay_lib_present)
        self.assertFalse(facts.env_injected)
        self.assertFalse(facts.rddf_on_path)

    def test_enabled_arm_facts(self):
        from harness.eval import arm_runtime

        env = arm_runtime.solver_env(arm="W2", home=Path("/tmp/h"),
                                     base_env={"PATH": f"{Path.home()}/.local/bin:/usr/bin",
                                               "OPENCODE_GO_KEY": "k"})
        with tempfile.TemporaryDirectory() as tmp:
            home = arm_runtime.build_arm_home(Path(tmp), arm="W2")
            facts = dpr.facts_environment("W2", home, env)
        self.assertTrue(facts.skill_links_present)
        self.assertTrue(facts.overlay_lib_present)
        self.assertTrue(facts.env_injected)
        self.assertTrue(facts.rddf_on_path)


class DropHarnessLeasesTest(unittest.TestCase):
    def _workspace_with_claims(self, root: Path, session_ids: list[str]) -> Path:
        state = root / ".rddf" / "state"
        state.mkdir(parents=True, exist_ok=True)
        (state / "role-claims.json").write_text(
            json.dumps({
                "claims": {f"k{i}": {"session_id": sid} for i, sid in enumerate(session_ids)},
                "holders": {sid: {"claim_gen": 1} for sid in session_ids},
            }),
            encoding="utf-8",
        )
        return root

    def test_removes_only_own_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._workspace_with_claims(Path(tmp), ["ses_a"])
            removed = dpr.drop_harness_leases(ws, "ses_a")
            self.assertEqual(removed, [".rddf/state/role-claims.json"])
            self.assertFalse((ws / ".rddf").exists())

    def test_keeps_foreign_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._workspace_with_claims(Path(tmp), ["ses_other"])
            self.assertEqual(dpr.drop_harness_leases(ws, "ses_a"), [])
            self.assertTrue((ws / ".rddf" / "state" / "role-claims.json").is_file())

    def test_keeps_mixed_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._workspace_with_claims(Path(tmp), ["ses_a", "ses_other"])
            self.assertEqual(dpr.drop_harness_leases(ws, "ses_a"), [])

    def test_unresolved_session_leaves_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = self._workspace_with_claims(Path(tmp), ["ses_a"])
            self.assertEqual(dpr.drop_harness_leases(ws, None), [])


class RunTest(unittest.TestCase):
    def _run(self, tmp: Path, *, runner=_fake_runner, preflight_fn=None,
             total=0.30, per_trial=0.10, arms=("W0", "W1", "W2")):
        return dpr.run(
            case=CASE,
            arms=list(arms),
            model="opencode-go/deepseek-v4.1-flash",
            prompt=PROMPT_FILE.read_text(encoding="utf-8"),
            prompt_file=PROMPT_FILE,
            run_id="phase-a-test",
            run_dir=tmp / "run",
            arms_index_path=tmp / "arms" / "arms.jsonl",
            total_cap_usd=total,
            per_trial_cap_usd=per_trial,
            db_path=tmp / "fake.db",
            runner=runner,
            preflight_fn=preflight_fn,
            service_hooks=False,
        )

    def test_three_trials_route_through_projection_and_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp))
            self.assertEqual([t.arm for t in result["trials"]], ["W0", "W1", "W2"])
            self.assertFalse(result["partial"])
            self.assertAlmostEqual(result["spent_usd"], 0.0003)
            for trial in result["trials"]:
                self.assertEqual(trial.status, "ok")
                self.assertTrue(trial.oracle["passed"], trial.oracle)
                self.assertEqual(trial.removed_harness_artifacts,
                                 [".rddf/state/role-claims.json"])
            rows = [
                json.loads(line)
                for line in (Path(tmp) / "arms" / "arms.jsonl").read_text().splitlines()
            ]
            self.assertEqual([r["arm"] for r in rows], ["W0", "W1", "W2"])
            self.assertEqual(set(rows[0]), {"session_id", "run_id", "arm",
                                           "path_switches", "prompt_hash"})
            self.assertEqual(oct((Path(tmp) / "arms").stat().st_mode)[-3:], "700")
            # W0 的 prompt_hash ≠ W1（逐臂哈希）
            self.assertNotEqual(rows[0]["prompt_hash"], rows[1]["prompt_hash"])
            self.assertEqual(rows[1]["prompt_hash"], rows[2]["prompt_hash"])

    def test_fixture_is_accepted_by_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp))
            fixture = dpr.build_fixture(
                run_id="phase-a-test", arms=result["plan"], trials=result["trials"],
                partial=result["partial"], budget_usd=0.30, cost_usd_actual=result["spent_usd"],
            )
            self.assertEqual(fixture["run"]["arm_order"], ["W0", "W1", "W2"])
            built = report.build([fixture], generated_at="2026-11-28T00:00:00Z")
            self.assertEqual(built["runs"][0]["arm_order"], ["arm_1", "arm_2", "arm_3"])
            self.assertEqual(set(built["flip_counts"]["main"]),
                             {"improved", "regressed", "same",
                              "rejected_same_score_different_behavior"})
            self.assertEqual(built["conclusions"][0]["kind"], "delta")
            self.assertEqual(built["conclusions"][0]["verdict"], "列入观察")
            self.assertTrue(built["conclusions"][0]["evidence"]["no_decision_use"])
            self.assertEqual(built["conclusions"][0]["evidence"]["tasks_n"], 1)

    def test_pre_gate_stops_before_spending(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), total=0.0001, per_trial=0.0001)
            self.assertTrue(result["partial"])
            self.assertEqual([t.status for t in result["trials"]],
                             ["partial_gate"] * 3)
            self.assertEqual(result["spent_usd"], 0.0)

    def test_preflight_failure_aborts_trial_without_calling_solver(self):
        calls = []

        def bad_preflight(*args, **kwargs):
            return False, ["遮蔽断言失败"]

        def recording_runner(**kwargs):
            calls.append(kwargs)
            return _fake_runner(**kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), runner=recording_runner, preflight_fn=bad_preflight)
            self.assertEqual([t.status for t in result["trials"]],
                             ["isolation_violation"] * 3)
            self.assertEqual(calls, [])
            self.assertEqual(result["spent_usd"], 0.0)

    def test_solver_error_is_classified(self):
        def failing_runner(**kwargs):
            return {"returncode": 1, "timeout": False, "events": [],
                    "session_id": None, "cost": None}

        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), runner=failing_runner)
            self.assertTrue(all(t.status == "solver_error" for t in result["trials"]))
            self.assertEqual(len(result["failures"]), 3)


class RunManifestTest(unittest.TestCase):
    def test_manifest_records_retry_and_arm_agents(self):
        trials = [dpr.TrialRecord(arm=arm, agent=dpr.agent_for(arm)) for arm in ("W0", "W1", "W2")]
        manifest = dpr.build_run_manifest(
            run_id="r1", model="m", plan=["W0", "W1", "W2"], trials=trials, retry=0,
            budget_usd=0.30, cost_usd_actual=0.0003, partial=False,
            uncovered=dpr.UNCOVERED_BEHAVIOR_ASSERTIONS,
        )
        self.assertEqual(manifest["retry_count"], 0)
        self.assertEqual(manifest["arm_agents"], {"W0": "w0", "W1": "build", "W2": "build"})
        self.assertEqual(manifest["uncovered_behavior_assertions"],
                         ["rdd_call_success_count", "unknown_skill_probe_result"])


if __name__ == "__main__":
    unittest.main()
