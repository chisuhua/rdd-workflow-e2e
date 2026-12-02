import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, dual_path_run as dpr, report, trial_db  # noqa: E402
from harness.tests._env import dummy_base_env  # noqa: E402
from harness.tests._tmp import tmp_root  # noqa: E402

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


class PerTrialDbLifecycleTest(unittest.TestCase):
    """per-trial 的 service/DB 生命周期（ADR-0009 决策 3）：起→停→注入→起→跑→停→删。"""

    class _FakeLifecycle:
        def __init__(self, tmp: Path, *, inject_rows: int = 1, session: str | None = None):
            self.calls: list[str] = []
            self.tmp = tmp
            self.inject_rows = inject_rows
            # 默认：runner 会用的 session 标签（run() 传给 solver 的那个）
            self.session = session or dpr.session_label("phase-a-lifecycle", "W1")
            self.db_path: Path | None = None
            self.db_paths: list[Path] = []

        def start(self, *, home, db_path, port, base_env=None):
            self.calls.append("start")
            self.db_path = Path(db_path)
            self.db_paths.append(self.db_path)
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path))
            try:
                conn.execute("create table if not exists session_v2 (id TEXT, cost REAL)")
                conn.execute("create table if not exists credential "
                             "(id TEXT, integration_id TEXT, label TEXT, value TEXT, active INTEGER)")
                conn.execute("insert into session_v2 values (?, ?)",
                             (self.session, 0.0001))
                conn.commit()
            finally:
                conn.close()

        def stop(self, *, home, db_path, port, base_env=None):
            self.calls.append("stop")

        def inject(self, *, db_path, snapshot):
            self.calls.append("inject")
            if self.inject_rows <= 0:
                raise trial_db.InjectionError("注入失败（测试构造）")
            conn = sqlite3.connect(str(db_path))
            try:
                with conn:
                    conn.executemany(
                        "insert into credential values (?,?,?,?,?)",
                        [(f"cred_{i}", "opencode-go", "Default", f"value-{i}", 1)
                         for i in range(self.inject_rows)])
                return self.inject_rows
            finally:
                conn.close()

        def cleanup(self, *, db_path):
            self.calls.append("cleanup")
            return trial_db.cleanup_trial_db(Path(db_path))

    def _run(self, tmp: Path, *, lifecycle, isolation_ready=True, arms=("W1",),
             snapshot="default", uid_probe=None, attestation=True):
        snap = None
        if snapshot == "default":
            snap = trial_db.CredentialSnapshot(
                columns=("id", "integration_id", "label", "value", "active"),
                rows=(("cred_1", "opencode-go", "Default", "secret-value-1", 1),))
        elif snapshot is not None:
            snap = snapshot
        state_dir = Path(tmp) / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        if attestation:
            (state_dir / "isolation-feasibility.json").write_text(
                json.dumps({"home_isolated": True, "uid_switchable": True,
                            "arms_unreadable_by_solver": True, "solver_uid": 65534}),
                encoding="utf-8")
        probe_fn = uid_probe or (lambda path, solver_uid: {
            "euid": 65534, "ok": False, "error": "PermissionError"})
        return dpr.run(
            case=CASE,
            arms=list(arms),
            model="opencode-go/deepseek-v4.1-flash",
            prompt=PROMPT_FILE.read_text(encoding="utf-8"),
            prompt_file=PROMPT_FILE,
            run_id="phase-a-lifecycle",
            run_dir=tmp / "run",
            arms_index_path=tmp / "arms" / "arms.jsonl",
            total_cap_usd=0.30,
            per_trial_cap_usd=0.10,
            db_path=tmp / "fake.db",
            service_hooks=True,
            lifecycle=lifecycle,
            isolation_ready=isolation_ready,
            credential_snapshot=snap,
            db_root=tmp / "db",
            attestation_dir=state_dir,
            uid_probe=probe_fn,
            runner=_fake_runner,
            preflight_fn=lambda *a, **k: (True, []),
            base_env=dummy_base_env(),
        )

    def test_lifecycle_order_is_start_stop_inject_start_run_stop_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            result = self._run(Path(tmp), lifecycle=lifecycle)
            self.assertEqual(lifecycle.calls,
                             ["start", "stop", "inject", "start", "stop", "cleanup"])
            trial = result["trials"][0]
            self.assertEqual(trial.credential_rows_copied, 1)
            self.assertTrue(trial.db_cleanup_ok)

    def test_isolation_not_ready_refuses_to_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            with self.assertRaises(trial_db.IsolationUnavailable):
                self._run(Path(tmp), lifecycle=lifecycle, isolation_ready=False)
            self.assertEqual(lifecycle.calls, [])

    def test_injection_failure_fails_closed_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp), inject_rows=0)
            result = self._run(Path(tmp), lifecycle=lifecycle)
            trial = result["trials"][0]
            self.assertEqual(trial.credential_rows_copied, 0)
            self.assertFalse(trial.db_isolated)
            self.assertTrue(any("注入失败" in p for p in trial.problems), trial.problems)

    def test_trial_db_path_is_under_run_specific_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            self._run(Path(tmp), lifecycle=lifecycle)
            self.assertIsNotNone(lifecycle.db_path)
            self.assertIn("phase-a-lifecycle", str(lifecycle.db_path))
            self.assertTrue(str(lifecycle.db_path).endswith("trial-1.db"))

    def test_missing_snapshot_fails_closed_without_injecting(self):
        """快照不可得（真实 DB 读不到）⇒ 不注入、不伪造成本（coverage<1）。"""
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            result = self._run(Path(tmp), lifecycle=lifecycle, snapshot=None)
            self.assertNotIn("inject", lifecycle.calls)
            trial = result["trials"][0]
            self.assertEqual(trial.credential_rows_copied, 0)
            self.assertFalse(trial.db_isolated)
            self.assertTrue(any("快照不可得" in p for p in trial.problems), trial.problems)

    def test_join_miss_keeps_trial_unisolated(self):
        """session 没落进 trial DB ⇒ `db_isolated=false` + 记录问题（不得判绿）。"""
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            lifecycle.session = "ses_other"       # DB 里没有这个 session
            result = self._run(Path(tmp), lifecycle=lifecycle)
            trial = result["trials"][0]
            self.assertFalse(trial.db_isolated)
            self.assertTrue(any("join 断言失败" in p for p in trial.problems),
                            trial.problems)

    def test_readable_db_under_solver_uid_is_isolation_violation(self):
        """探针报「solver uid 可读」⇒ 该 trial 判 isolation_violation（不得继续跑）。"""
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            result = self._run(Path(tmp), lifecycle=lifecycle,
                               uid_probe=lambda path, solver_uid: {
                                   "euid": 65534, "ok": True})
            trial = result["trials"][0]
            self.assertEqual(trial.status, "isolation_violation")
            self.assertTrue(any("独立 uid 探针" in p for p in trial.problems),
                            trial.problems)
            self.assertNotIn("inject", lifecycle.calls)

    def test_probe_running_as_runner_euid_is_rejected(self):
        """探针自报 euid == runner ⇒ 假隔离（自欺）⇒ 必须拒绝。"""
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            result = self._run(Path(tmp), lifecycle=lifecycle,
                               uid_probe=lambda path, solver_uid: {
                                   "euid": os.geteuid(), "ok": False})
            trial = result["trials"][0]
            self.assertEqual(trial.status, "isolation_violation")

    def test_missing_attestation_refuses_to_start(self):
        """attestation 缺失 ⇒ gate 不开 ⇒ **不启动真实 eval**（fail-closed）。"""
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            with self.assertRaises(trial_db.IsolationUnavailable):
                self._run(Path(tmp), lifecycle=lifecycle, attestation=False)
            self.assertEqual(lifecycle.calls, [])

    def test_db_paths_are_not_shared_between_trials(self):
        """AC-20：trial 间 DB 路径**不共享**（每个 trial 自己的文件）。"""
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            self._run(Path(tmp), lifecycle=lifecycle, arms=("W1", "W2"))
            unique = list(dict.fromkeys(lifecycle.db_paths))
            self.assertEqual(len(unique), 2)
            self.assertNotEqual(unique[0], unique[1])
            self.assertTrue(str(unique[0]).endswith("trial-1.db"))
            self.assertTrue(str(unique[1]).endswith("trial-2.db"))

    def test_trial_db_is_removed_after_cleanup(self):
        """AC-15：stop 之后删 DB ⇒ 文件不在了（也不会被 daemon 重建）。"""
        with tempfile.TemporaryDirectory() as tmp:
            lifecycle = self._FakeLifecycle(Path(tmp))
            self._run(Path(tmp), lifecycle=lifecycle)
            self.assertIsNotNone(lifecycle.db_path)
            self.assertFalse(lifecycle.db_path.exists())


class DiscriminativeContrastTest(unittest.TestCase):
    """AC-17 判别性对照：**有 / 无** credential 必须让成本可读性**可区分**。

    ⚠ 反例：`cost=0.0` **且** tokens 全 0 ⇒ 哨兵认成「真实 0」⇒ 空转 ⇒ 不算证据。
    """

    def _run_with(self, tmp: Path, *, cost, tokens):
        def runner(*, workspace, session, **kwargs):
            target = Path(workspace) / "src" / "guard.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("OK\n", encoding="utf-8")
            return {"returncode": 0, "timeout": False, "events": [],
                    "session_id": session, "cost": cost, "tokens": tokens}

        return dpr.run(
            case=CASE,
            arms=["W1"],
            model="opencode-go/deepseek-v4.1-flash",
            prompt=PROMPT_FILE.read_text(encoding="utf-8"),
            prompt_file=PROMPT_FILE,
            run_id="phase-a-contrast",
            run_dir=tmp / "run",
            arms_index_path=tmp / "arms" / "arms.jsonl",
            total_cap_usd=0.30,
            per_trial_cap_usd=0.10,
            db_path=tmp / "fake.db",
            service_hooks=False,
            runner=runner,
            preflight_fn=lambda *a, **k: (True, []),
            base_env=dummy_base_env(),
        )

    def test_zero_cost_with_tokens_is_not_observed(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run_with(
                Path(tmp), cost=0.0,
                tokens={"input": 100, "output": 5, "reasoning": 0,
                        "cache_read": 0, "cache_write": 0})
            self.assertLess(result["cost_coverage"], 1.0)
            self.assertEqual(result["cost_source"], "none")

    def test_positive_cost_is_observed(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run_with(
                Path(tmp), cost=1.2e-4,
                tokens={"input": 100, "output": 5, "reasoning": 0,
                        "cache_read": 0, "cache_write": 0})
            self.assertEqual(result["cost_coverage"], 1.0)
            self.assertEqual(result["cost_source"], "session_db")


class TrialSummaryTest(unittest.TestCase):
    """AC-19：3 个新字段必须**有消费者**（CLI trial 摘要）。"""

    def test_summary_contains_db_fields(self):
        trial = dpr.TrialRecord(arm="W1", agent="build", db_isolated=True,
                                credential_rows_copied=10, db_cleanup_ok=True)
        text = dpr.format_trial_summary(trial)
        self.assertIn("db_isolated=True", text)
        self.assertIn("credential_rows_copied=10", text)
        self.assertIn("db_cleanup_ok=True", text)


class ArchiveOutputsTest(unittest.TestCase):
    """ADR-0009 决策 2：`runs/<run_id>/` 是 run 级事实的**唯一**长期落点。"""

    def test_archives_manifests_into_runs_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "scratch" / "run"
            run_dir.mkdir(parents=True)
            (run_dir / "run-manifest.json").write_text("{}", encoding="utf-8")
            (run_dir / "eval-manifest.json").write_text("{}", encoding="utf-8")
            archived = dpr.archive_run_outputs(run_dir, "run-x",
                                               state_root=Path(tmp) / "state")
            self.assertEqual(sorted(archived),
                             ["eval-manifest.json", "run-manifest.json"])
            self.assertTrue(
                (Path(tmp) / "state" / "runs" / "run-x" / "run-manifest.json").is_file())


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
    def test_executed_counts_all_but_partial_gate(self):
        """AC-9：executed = count(status != partial_gate)，含失败。"""
        statuses = ["ok", "solver_error", "budget_exceeded", "solver_timeout", "partial_gate"]
        trials = [dpr.TrialRecord(arm="W0", agent="w0", status=s) for s in statuses]
        self.assertEqual(dpr.count_executed(trials), 4)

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
    """facts_environment 在**禁用臂 / 启用臂**下的填值。

    ⚠ 曾被同名类遮蔽 ⇒ 本类的两个用例从未执行（见 `FactsEnvironmentOverlayTest`）。
    """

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
             total=0.30, per_trial=0.10, arms=("W0", "W1", "W2"),
             max_trials=None, wall_clock_cap_s=None):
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
            base_env=dummy_base_env(),
            service_hooks=False,
            max_trials=max_trials,
            wall_clock_cap_s=wall_clock_cap_s,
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
                partial=result["partial"], budget_usd=0.30,
                cost_usd_actual=result["spent_usd"],
                cost_coverage=result["cost_coverage"],
                cost_source=result["cost_source"],
                planned_trials=len(result["plan"]),
                trials_executed=result["trials_executed"],
                max_trials=result["max_trials"],
                wall_clock_cap_s=result["wall_clock_cap_s"],
                wall_clock_s=result["wall_clock_s"],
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

    def test_max_trials_truncates_and_keeps_planned_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), max_trials=2)
            self.assertEqual([t.status for t in result["trials"]],
                             ["ok", "ok", "partial_gate"])
            self.assertEqual(result["trials_executed"], 2)
            self.assertEqual(len(result["plan"]), 3)
            self.assertTrue(result["partial"])

    def test_wall_clock_cap_zero_stops_before_any_trial(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), wall_clock_cap_s=0.0)
            self.assertEqual([t.status for t in result["trials"]], ["partial_gate"] * 3)
            self.assertEqual(result["trials_executed"], 0)
            self.assertTrue(result["partial"])
            # AC-16：executed==0 ⇒ coverage=0 / actual=null / source=none
            self.assertEqual(result["cost_coverage"], 0.0)
            self.assertEqual(result["cost_source"], "none")
            self.assertEqual(result["spent_usd"], 0.0)

    def test_gate_stops_with_trials_when_cost_unreadable(self):
        """AC-18：成本恒不可读时，截断仍由试次上限触发（不依赖美元下界）。"""

        def unreadable_runner(**kwargs):
            return {"returncode": 0, "timeout": False, "events": [],
                    "session_id": kwargs["session"], "cost": None, "tokens": None}

        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), runner=unreadable_runner, max_trials=1,
                               total=1e9, per_trial=0.0)
            self.assertEqual(result["trials_executed"], 1)
            self.assertEqual(result["trials"][1].status, "partial_gate")
            self.assertTrue(result["partial"])
            self.assertEqual(result["cost_coverage"], 0.0)

    def test_last_trial_over_per_trial_cap_is_failure_not_partial(self):
        """AC-20：最后一个 trial 超 per-trial 上限 ⇒ 失败，但 executed==planned ⇒ partial=false。"""
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(Path(tmp), per_trial=0.00005)
            self.assertEqual([t.status for t in result["trials"]],
                             ["budget_exceeded"] * 3)
            self.assertEqual(result["trials_executed"], 3)
            self.assertFalse(result["partial"])


class RunManifestTest(unittest.TestCase):
    def test_manifest_records_retry_and_arm_agents(self):
        trials = [dpr.TrialRecord(arm=arm, agent=dpr.agent_for(arm)) for arm in ("W0", "W1", "W2")]
        manifest = dpr.build_run_manifest(
            run_id="r1", model="m", plan=["W0", "W1", "W2"], trials=trials, retry=0,
            budget_usd=0.30, cost_usd_actual=0.0003, partial=False,
            uncovered=dpr.UNCOVERED_BEHAVIOR_ASSERTIONS,
            cost_coverage=1.0, cost_source="session_db",
            planned_trials=3, trials_executed=3,
            max_trials=None, wall_clock_cap_s=None, wall_clock_s=1.0,
        )
        self.assertEqual(manifest["retry_count"], 0)
        self.assertEqual(manifest["arm_agents"], {"W0": "w0", "W1": "build", "W2": "build"})
        self.assertEqual(manifest["uncovered_behavior_assertions"],
                         ["rdd_call_success_count", "unknown_skill_probe_result"])
        self.assertEqual(manifest["cost_coverage"], 1.0)
        self.assertEqual(manifest["planned_trials"], 3)


class FactsEnvironmentOverlayTest(unittest.TestCase):
    """facts_environment 的**叠加层**填值（AC-1 / AC-3 的调用侧）。

    ⚠ **曾与下方 `FactsEnvironmentTest` 同名** ⇒ 后定义者遮蔽先定义者 ⇒
    先定义者的两个用例**从未被执行**（39 个用例而非 41 个）。
    改名后两者并存 ⇒ 覆盖面恢复。
    """

    def _home(self, link_names):
        root = Path(tempfile.mkdtemp(prefix="facts-env-", dir=tmp_root()))
        self.addCleanup(shutil.rmtree, root, True)
        skills = root / ".agents" / "skills"
        skills.mkdir(parents=True)
        repo = Path.home() / ".agents" / "skills" / "rdd-workflow"
        for name in link_names:
            (skills / name).symlink_to(repo, target_is_directory=True)
        return root

    def test_overlay_names_come_from_arm_root(self):
        home = self._home(["add-improve", "deps"])
        env = dpr.facts_environment("W1", home, {"PATH": "/usr/bin:/bin"})
        self.assertEqual(set(env.skill_overlay_names or ()), {"add-improve", "deps"})

    def test_lib_entries_excluded_from_callable_overlay(self):
        """`_lib` / `rdd-workflow` 不是可调用 skill ⇒ 不进 skill_overlay_names。"""
        home = self._home(["add-improve", "_lib", "rdd-workflow"])
        env = dpr.facts_environment("W1", home, {"PATH": "/usr/bin:/bin"})
        self.assertEqual(set(env.skill_overlay_names or ()), {"add-improve"})

    def test_skill_links_present_is_derived(self):
        """skill_links_present 从 skill_overlay_names 派生，不再是独立定义。"""
        home = self._home(["rdd-builder", "add-improve"])
        env = dpr.facts_environment("W1", home, {"PATH": "/usr/bin:/bin"})
        self.assertTrue(env.skill_links_present)          # rdd-builder 是 rdd- 前缀
        home2 = self._home(["add-improve"])
        env2 = dpr.facts_environment("W1", home2, {"PATH": "/usr/bin:/bin"})
        self.assertFalse(env2.skill_links_present)         # 只有非前缀条目 ⇒ 不算 rdd 软链


if __name__ == "__main__":
    unittest.main()
