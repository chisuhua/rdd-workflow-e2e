"""④a：**生产路径贯通**（$0 硬闸门，AC-18）。

证明「对冲在生产路径上真被接线」—— 用**单测注入** stub runner 走 `dual_path_run.run` 的
真实代码路径（`collect_facts` → `judge_process_layer` → `to_fixture_trial`）。

⚠ 证明边界：**只证明投影已接线**。`preflight` / 遮蔽 / 隔离被旁路，runner 是 stub
⇒ **不**证明隔离与宿主写入（那属 ④b 真模型证据）。
⚠ **不得**写成跑 CLI `dual-path-run`（`--model` 必填 ⇒ 不可能 $0）。
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cases, dual_path_run as dpr  # noqa: E402
from harness.tests._env import dummy_base_env  # noqa: E402

CASE_DIR = Path(__file__).resolve().parents[1] / "criteria" / "cases"
PROMPT_FILE = Path(__file__).resolve().parents[1] / "criteria" / "task-prompts" / "cap-004.md"
CID = "cap-004"


class ProjectionWiringTest(unittest.TestCase):
    def test_stage_artifacts_pass_through_real_projection_chain(self):
        case = cases.load(CASE_DIR / f"{CID}.json")
        actions = case["reference_solution"]["actions"]

        def stub_runner(*, workspace, session, **_kwargs):
            cases.apply_actions(Path(workspace), actions)
            return {"returncode": 0, "timeout": False, "events": [],
                    "session_id": session, "cost": 0.0,
                    "tokens": {"input": 1, "output": 1, "reasoning": 0,
                               "cache_read": 0, "cache_write": 0}}

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            result = dpr.run(
                case=case,
                arms=["W1"],
                model="stub",
                prompt=PROMPT_FILE.read_text(encoding="utf-8"),
                prompt_file=PROMPT_FILE,
                run_id="wiring",
                run_dir=tmp / "run",
                arms_index_path=tmp / "arms" / "arms.jsonl",
                # 预算上限只是门槛；stub runner **不花钱** ⇒ 实际成本 0。
                total_cap_usd=0.30,
                per_trial_cap_usd=0.10,
                db_path=tmp / "fake.db",
                service_hooks=False,
                # ⚠ ④a 只证明「投影已接线」⇒ 隔离层不参与（preflight 亦被旁路）。
                isolation_ready=True,
                runner=stub_runner,
                preflight_fn=lambda *a, **k: (True, []),
                workspace_factory=cases.scratch_workspace,
                base_env=dummy_base_env(),
            )

        self.assertEqual(result["trials_executed"], 1)
        trial = result["trials"][0]
        fixture_trial = trial.fixture_trial or {}
        self.assertEqual(
            fixture_trial["process_layer"]["stage_artifacts"], "pass",
            "④a 失败：生产投影链没有把阶段工件类判成 pass ⇒ 对冲未接线")


if __name__ == "__main__":
    unittest.main()
