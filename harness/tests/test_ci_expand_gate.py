import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "ci_expand_gate.sh"
WORKFLOW = REPO / ".github" / "workflows" / "test.yml"


def _scratch_repo(freeze: bool | None = None, new_case: bool = True) -> tuple[Path, str]:
    """scratch git 仓：harness/ 完整拷贝 + 审计帧 +（可选）新增 case。返回 (repo, base_sha)。"""
    root = Path(tempfile.mkdtemp(prefix="expgate-ci-"))
    shutil.copytree(REPO / "harness", root / "harness", ignore=shutil.ignore_patterns("__pycache__"))
    env = dict(os.environ,
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

    def git(*a):
        subprocess.run(["git", *a], cwd=root, check=True, env=env,
                       capture_output=True, text=True)

    git("init", "-q")
    if freeze is not None:
        # ⚠ 帧必须是**自洽**的（`findings` 重算得出 `judge_defect_rate` 与 `freeze_expansion`）
        # ⇒ 空 findings 帧会被扩量门按「无审计证据」拒绝（另由 test_expansion_gate 覆盖）。
        defects = 2 if freeze else 0
        frame = {"pilot": "pilot-099",
                 "findings": [{"oracle_id": f"cap-{i:03d}", "defect": i < defects}
                              for i in range(10)],
                 "judge_defect_rate": defects / 10,
                 "audit_coverage": 1.0,
                 "freeze_expansion": freeze}
        (root / "harness" / "eval" / "audits" / "pilot-099.json").write_text(
            json.dumps(frame), encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "base")
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, env=env,
                          capture_output=True, text=True, check=True).stdout.strip()
    if new_case:
        (root / "harness" / "criteria" / "cases" / "cap-900.json").write_text(
            "{}", encoding="utf-8")
        git("add", "-A")
        git("commit", "-qm", "add case")
    return root, base


def _run(root: Path, base: str, head: str = "HEAD") -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(SCRIPT), base],
        cwd=root, capture_output=True, text=True,
        env=dict(os.environ, REPO_ROOT=str(root)))


class CiScriptTest(unittest.TestCase):
    def test_frozen_frame_denies_new_case(self):
        root, base = _scratch_repo(freeze=True)
        proc = _run(root, base)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("冻结", proc.stdout)

    def test_clean_frame_allows_new_case(self):
        root, base = _scratch_repo(freeze=False)
        proc = _run(root, base)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("allowed: True", proc.stdout)

    def test_no_new_case_not_applicable(self):
        root, base = _scratch_repo(freeze=True, new_case=False)
        proc = _run(root, base)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("无新增 case", proc.stdout)

    def test_baseline_unavailable_reports_skip_not_silent(self):
        root = Path(tempfile.mkdtemp(prefix="expgate-empty-"))
        (root / "harness").mkdir()
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        (root / "x").write_text("x")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True, env=env)
        subprocess.run(["git", "commit", "-qm", "only"], cwd=root, check=True, env=env)
        proc = subprocess.run(["bash", str(SCRIPT), "deadbeefdeadbeef"],
                              cwd=root, capture_output=True, text=True,
                              env=dict(os.environ, REPO_ROOT=str(root),
                                       GITHUB_EVENT_BEFORE="deadbeefdeadbeef"))
        self.assertEqual(proc.returncode, 0)
        self.assertIn("基线不可得", proc.stdout + proc.stderr)


class WorkflowStructureTest(unittest.TestCase):
    def test_expansion_gate_step_after_unit_tests(self):
        """结构断言（纯文本扫描，不依赖 pyyaml）：扩量门步骤存在且位于单测步骤之后。"""
        text = WORKFLOW.read_text(encoding="utf-8")
        unit = text.index("Run harness unit tests")
        gate = text.index("ci_expand_gate.sh")
        self.assertLess(unit, gate, "扩量门必须排在单测之后（帧与代码先绿再判门）")
        self.assertIn("- name: Expansion gate", text)

    def test_main_checkout_is_full_history(self):
        """BLOCKER 回归保护（critic 2026-12-03）：主 checkout 必须 `fetch-depth: 0`。

        浅克隆（actions/checkout@v4 默认 depth=1）下 `event.before`/`HEAD~1` 均不可解析
        ⇒ 扩量门在 CI 恒走「基线不可得 ⇒ 跳过」= 门存在但永不动作。
        ⚠ 只认**非注释行**的 yaml 键（第 2 轮 critic：注释里含该字面量会让旧断言
        「删键留注释」仍绿 = 平凡满足）；自变异演练见任务记录。
        """
        text = WORKFLOW.read_text(encoding="utf-8")
        checkout_block = text[text.index("Checkout rdd-workflow-e2e"):
                              text.index("Set up Python")]
        yaml_lines = [ln for ln in checkout_block.splitlines()
                      if not ln.strip().startswith("#")]
        self.assertRegex("\n".join(yaml_lines), r"(?m)^\s+fetch-depth:\s*0\s*$")


if __name__ == "__main__":
    unittest.main()
