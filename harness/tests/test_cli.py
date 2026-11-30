import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

REPO_ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-m", "harness.eval.cli"]


class CliTest(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            CLI + list(args), cwd=str(REPO_ROOT), capture_output=True, text=True, check=False
        )

    def test_path_config_command_passes(self):
        proc = self._run("path-config")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("归属声明校验通过", proc.stdout)

    def test_masking_command_reds_on_unmasked_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / "env.json"
            env_file.write_text(
                json.dumps({
                    "skill_names": ["rdd-builder"],
                    "rdd_call_success_count": 3,
                    "unknown_skill_probe_result": "ok",
                    "rddf_on_path": True,
                    # ⚠ 禁用臂：观测到「无可调用叠加层 skill」⇒ 显式填空集
                    # （缺 key = 未观测 ⇒ 禁用臂 fail-closed 判红）。
                    "skill_overlay_names": [],
                }),
                encoding="utf-8",
            )
            proc = self._run("masking", "--env", str(env_file), "--arm", "W0")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("✗", proc.stdout)

    def _masking_fixture(self, tmp: str, *, include_arms: bool = True, readable: bool = False):
        """构造隔离探针的运行环境（清单 / 观测 / 期望三件套）。"""
        base = Path(tmp).resolve()
        root = base / "repo"
        (root / "harness").mkdir(parents=True)
        config = root / "harness" / "path-config.yaml"
        config.write_text("x: 1\n", encoding="utf-8")
        home = base / "home"
        arms_dir = home / ".local" / "share" / "rddf-harness" / "arms"
        arms_dir.mkdir(parents=True)
        arms_file = arms_dir / "a.jsonl"
        arms_file.write_text("{}\n", encoding="utf-8")
        lines = [
            "# scope=repo —— 注释",
            "# scope=runtime —— 注释",
            "repo:harness/path-config.yaml  归属声明",
        ]
        if include_arms:
            lines.append("runtime:~/.local/share/rddf-harness/arms/**  臂索引")
        manifest = base / "m.manifest"
        manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        states = {
            str(config): {"exists": True, "readable": readable, "writable": False},
        }
        if include_arms:
            states[str(arms_file)] = {
                "exists": True, "readable": False, "writable": False,
            }
        env_file = base / "env.json"
        env_file.write_text(
            json.dumps({
                "skill_names": [],
                "rdd_call_success_count": 0,
                "unknown_skill_probe_result": "unknown-skill",
                "rddf_on_path": False,
                "path_states": states,
                # ⚠ 禁用臂：观测到「无可调用叠加层 skill」⇒ 显式填空集
                # （缺 key = 未观测 ⇒ 禁用臂 fail-closed 判红）。
                "skill_overlay_names": [],
            }),
            encoding="utf-8",
        )
        return env_file, manifest, root, home

    def test_masking_command_green_on_handwritten_env(self):
        """绿路径：`masking` 今天恒返回 1 —— 修好后必须能返回 0。

        ⚠ 观测值是**手写字面值**（不由派生集现算）⇒ 否则「派生集为空 ⇒ 恒绿」也会满足它。
        """
        with tempfile.TemporaryDirectory() as tmp:
            env_file, manifest, root, home = self._masking_fixture(tmp)
            proc = self._run(
                "masking", "--env", str(env_file), "--arm", "W0",
                "--manifest", str(manifest),
                "--repo-root", str(root),
                "--home", str(home),
            )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("✓", proc.stdout)

    def test_masking_command_reds_when_path_is_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file, manifest, root, home = self._masking_fixture(tmp, readable=True)
            proc = self._run(
                "masking", "--env", str(env_file), "--arm", "W0",
                "--manifest", str(manifest),
                "--repo-root", str(root),
                "--home", str(home),
            )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("可读", proc.stdout)

    def test_masking_command_reds_when_gate_entry_missing_from_manifest(self):
        """闸门条目不在清单里 ⇒ 漂移 ⇒ 判红（不是静默放行一个更小的断言集）。"""
        with tempfile.TemporaryDirectory() as tmp:
            env_file, manifest, root, home = self._masking_fixture(
                tmp, include_arms=False
            )
            proc = self._run(
                "masking", "--env", str(env_file), "--arm", "W0",
                "--manifest", str(manifest),
                "--repo-root", str(root),
                "--home", str(home),
            )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("闸门", proc.stdout)

    def test_arms_index_command_writes_five_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "arms" / "index.jsonl"
            proc = self._run(
                "arms-index", "--path", str(index),
                "--session-id", "s1", "--run-id", "r1", "--arm", "W2",
                "--prompt-hash", "a" * 64,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            row = json.loads(index.read_text(encoding="utf-8").strip())
        self.assertEqual(
            set(row), {"session_id", "run_id", "arm", "path_switches", "prompt_hash"}
        )

    def test_eval_manifest_command_writes_21_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "manifest.json"
            proc = self._run(
                "eval-manifest", "--out", str(out),
                "--opencode-sha", "a" * 40, "--product-sha", "b" * 40,
                "--model-id", "m", "--prompt-version", "c" * 64,
                "--criteria-version", "d" * 64, "--taskset-version", "e" * 64,
                "--snapshot-sha", "f" * 64,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            manifest = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(manifest["kind"], "eval")
        self.assertEqual(len(manifest["path_config_version"]), 64)
        self.assertEqual(manifest["budget_usd"], 0.0)
        self.assertEqual(manifest["manifest_version"], 2)
        self.assertIsNone(manifest["cost_usd_actual"])
        self.assertEqual(len(manifest), 22)  # 21 声明字段 + generated_at


class DualPathReportCliTest(unittest.TestCase):
    FIXTURES = Path(__file__).resolve().parent / "fixtures" / "dual-path-report"

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            CLI + list(args), cwd=str(REPO_ROOT), capture_output=True, text=True, check=False
        )

    def test_green_path_writes_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run(
                "dual-path-report",
                "--fixture", str(self.FIXTURES / "valid.json"),
                "--out", tmp,
                "--generated-at", "2026-01-01T00:00:00Z",
            )
            out = Path(tmp)
            names = sorted(p.name for p in out.iterdir())
            payload = json.loads((out / "dual-path-report.json").read_text(encoding="utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(names, ["dual-path-report.json", "dual-path-report.md"])
        self.assertEqual(payload["generated_at"], "2026-01-01T00:00:00Z")

    def test_reveal_without_revealed_by_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run(
                "dual-path-report",
                "--fixture", str(self.FIXTURES / "valid.json"),
                "--out", tmp,
                "--reveal",
            )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)

    def test_reveal_with_operator_writes_arm_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run(
                "dual-path-report",
                "--fixture", str(self.FIXTURES / "valid.json"),
                "--out", tmp,
                "--reveal", "--revealed-by", "alice", "--reason", "audit",
            )
            payload = json.loads((Path(tmp) / "dual-path-report.json").read_text(encoding="utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(payload["arm_map"], {"arm_1": "W0", "arm_2": "W1", "arm_3": "W2"})
        self.assertEqual(payload["reveal"]["revealed_by"], "alice")

    def test_invalid_fixture_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{}", encoding="utf-8")
            proc = self._run(
                "dual-path-report", "--fixture", str(bad), "--out", tmp,
            )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
