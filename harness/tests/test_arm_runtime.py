import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import arm_runtime as ar  # noqa: E402
from harness.tests._tmp import tmp_root  # noqa: E402


class StopServiceStrictTest(unittest.TestCase):
    """⚠ `stop_service` 必须**致命**（ADR-0009 决策 1/5）：旧实现吞掉一切异常
    ⇒ 调用方无法知道 daemon 是否真停 ⇒ 删 DB 会被重建（WAL 复活）⇒ 凭据仍可读。"""

    def test_stop_service_raises_on_nonzero_rc(self):
        def runner(argv, **kwargs):
            class P:
                returncode = 1
                stdout = ""
                stderr = "boom"
            return P()

        with self.assertRaises(RuntimeError):
            ar.stop_service(Path("/tmp/does-not-matter"), runner=runner)

    def test_stop_service_raises_when_port_still_listening(self):
        def runner(argv, **kwargs):
            class P:
                returncode = 0
                stdout = ""
                stderr = ""
            return P()

        def always_open(port):
            return True

        with self.assertRaises(RuntimeError):
            ar.stop_service(Path("/tmp/x"), runner=runner, port=51999,
                            port_open_check=always_open, release_timeout_s=0.1)

    def test_stop_service_returns_when_port_is_released(self):
        def runner(argv, **kwargs):
            class P:
                returncode = 0
                stdout = ""
                stderr = ""
            return P()

        ar.stop_service(Path("/tmp/x"), runner=runner, port=51999,
                        port_open_check=lambda port: False)

    def test_stop_service_raises_when_the_call_itself_fails(self):
        def runner(argv, **kwargs):
            raise OSError("no such command")

        with self.assertRaises(RuntimeError):
            ar.stop_service(Path("/tmp/x"), runner=runner)


class OverlayClassificationTest(unittest.TestCase):
    def test_overlay_by_link_target_not_prefix(self):
        """`deps` / `propose` 不带 rdd- 前缀，但软链到 rdd-workflow 仓 ⇒ 算叠加层。"""
        self.assertTrue(ar.is_overlay("deps"))
        self.assertTrue(ar.is_overlay("propose"))
        self.assertTrue(ar.is_overlay("_lib"))

    def test_non_overlay_skill(self):
        self.assertFalse(ar.is_overlay("cmake"))

    def test_non_overlay_set_is_identical_across_arms(self):
        """非叠加层是**同一份**（否则 W1↔W2 多一个混淆变量）。"""
        non = ar.non_overlay_skills()
        self.assertIn("cmake", non)
        self.assertNotIn("deps", non)

    def test_non_overlay_skills_are_same_set_in_every_arm(self):
        """⚠ **关系式**断言（不依赖具体 skill 名）：各臂的非叠加层集合**逐项相同**。"""
        with tempfile.TemporaryDirectory() as tmp:
            sets = {}
            for arm in ("W0", "W1", "W2"):
                home = ar.build_arm_home(Path(tmp), arm=arm)
                skills_dir = home / ".agents" / "skills"
                sets[arm] = {p.name for p in skills_dir.iterdir()
                             if not ar.is_overlay_in(home, p.name)}
        self.assertEqual(sets["W1"], sets["W2"])
        self.assertEqual(sets["W0"], sets["W1"])

    def test_overlay_contains_more_than_rdd_prefix(self):
        overlay = ar.overlay_skills()
        self.assertGreater(len([n for n in overlay if not n.startswith("rdd-")]), 5, overlay)


class ArmHomeTest(unittest.TestCase):
    def test_w0_keeps_governance_and_drops_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = ar.build_arm_home(Path(tmp), arm="W0")
            self.assertTrue((home / ".config/opencode/plugins").is_dir())
            self.assertTrue((home / ".config/opencode/AGENTS.md").is_file())
            skills = home / ".agents/skills"
            self.assertFalse((skills / "deps").exists(), "叠加层应被摘除")
            self.assertTrue((skills / "cmake").exists(), "非叠加层应保留")

    def test_w0_has_w0_agent_with_copy_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = ar.build_arm_home(Path(tmp), arm="W0")
            cfg = home / ".config/opencode/opencode.jsonc"
            import json
            data = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertIn("w0", data["agent"])
            self.assertIn("w0-base.md", data["agent"]["w0"]["prompt"])
            self.assertTrue((home / ".config/opencode/prompts/w0-base.md").is_file())
            # 治理面仍在（不是整份替换）
            self.assertIn("build", data["agent"])

    def test_w1_has_no_overlay_no_w0_agent(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = ar.build_arm_home(Path(tmp), arm="W1")
            self.assertFalse((home / ".agents/skills/deps").exists())
            import json
            data = json.loads((home / ".config/opencode/opencode.jsonc").read_text(encoding="utf-8"))
            self.assertNotIn("w0", data.get("agent", {}))

    def test_w2_keeps_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = ar.build_arm_home(Path(tmp), arm="W2")
            self.assertTrue((home / ".agents/skills/deps").exists())
            self.assertTrue((home / ".agents/skills/cmake").exists())

    def test_config_copy_excludes_secrets_and_heavy_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = ar.build_arm_home(Path(tmp), arm="W1")
            cfg_dir = home / ".config/opencode"
            self.assertFalse((cfg_dir / ".env").exists(), ".env 不应被复制")
            self.assertFalse((cfg_dir / "node_modules").exists())
            self.assertFalse((cfg_dir / "skills").exists())

    def test_model_fallback_plugin_is_absent_in_all_arms(self):
        """⚠ 三臂**一律**不装 model-fallback：它会静默切模型（ADR-0008 决策 5）。

        ⚠ 只靠 agent 映射**关不掉**它：`DEFAULT_FALLBACKS` 只登记了 `build` 一条链 ⇒
        W1/W2 能切、W0 不能切 ⇒ 臂间待遇不对称 ⇒ provider 故障时差异来自工具链而非任务质量。
        """
        for arm in ("W0", "W1", "W2"):
            with tempfile.TemporaryDirectory() as tmp:
                home = ar.build_arm_home(Path(tmp), arm=arm)
                plugins = home / ".config/opencode/plugins"
                self.assertFalse((plugins / "model-fallback.ts").exists(), arm)
                # 治理面**仍在**（ADR-0008:55）
                for name in ("commit-gate.ts", "role-gate.ts", "subagent-contract.ts"):
                    self.assertTrue((plugins / name).is_file(), f"{arm}: {name} 应保留")


class SolverEnvTest(unittest.TestCase):
    def test_disabled_arm_blanks_overlay_vars_and_path(self):
        env = ar.solver_env(arm="W1", home=Path("/tmp/h"),
                            base_env={"PATH": f"{Path.home()}/.local/bin:/usr/bin:/bin",
                                      "RDD_WORKFLOW_REPO": "/x", "PYTHONPATH": "/y",
                                      "OPENCODE_GO_KEY": "k"})
        self.assertEqual(env["RDD_WORKFLOW_REPO"], "")
        self.assertEqual(env["PYTHONPATH"], "")
        self.assertNotIn(str(Path.home() / ".local" / "bin"), env["PATH"])

    def test_w2_keeps_real_path_and_declares_overlay_env(self):
        """启用臂 = 叠加层的**声明环境**：`masking` 的启用臂断言要求这两项在场。"""
        env = ar.solver_env(arm="W2", home=Path("/tmp/h"),
                            base_env={"PATH": "/usr/bin:/bin", "OPENCODE_GO_KEY": "k"})
        self.assertEqual(env["RDD_WORKFLOW_REPO"], str(ar.RDD_WORKFLOW_REPO))
        self.assertEqual(env["PYTHONPATH"], str(ar.RDD_WORKFLOW_REPO))

    def test_db_path_sets_opencode_db_and_is_not_poison(self):
        """⚠ 实测：成本只能从**真实 DB** 读 ⇒ `OPENCODE_DB` 必须在白名单里（不是毒化变量）。"""
        env = ar.solver_env(arm="W1", home=Path("/tmp/h"),
                            base_env={"PATH": "/usr/bin", "OPENCODE_GO_KEY": "k"},
                            db_path=Path("/real/opencode.db"))
        self.assertEqual(env["OPENCODE_DB"], "/real/opencode.db")
        ar.assert_no_session_poison(env)   # 不得因 OPENCODE_DB 抛错

    def test_service_env_has_no_credentials(self):
        env = ar.service_env(home=Path("/tmp/h"),
                             base_env={"PATH": "/usr/bin", "OPENCODE_GO_KEY": "k"})
        self.assertNotIn("OPENCODE_GO_KEY", env)

    def test_missing_credentials_is_fail_closed(self):
        with self.assertRaises(SystemExit):
            ar.solver_env(arm="W1", home=Path("/tmp/h"), base_env={"PATH": "/usr/bin"})

    def test_env_does_not_inherit_whole_environ(self):
        env = ar.solver_env(arm="W1", home=Path("/tmp/h"), base_env={"PATH": "/usr/bin",
                                                                    "OPENCODE_GO_KEY": "k",
                                                                    "SECRET_UNRELATED": "z"})
        self.assertNotIn("SECRET_UNRELATED", env)

    def test_session_poison_is_detected(self):
        with self.assertRaises(ValueError):
            ar.assert_no_session_poison({"PATH": "/usr/bin", "OPENCODE_SERVER_URL": "http://x"})
        ar.assert_no_session_poison({"PATH": "/usr/bin"})


class RepoRootSanityTest(unittest.TestCase):
    """⚠ **防空转**：`RDD_WORKFLOW_REPO` 指错 ⇒ 叠加层分类**全部失效**
    （软链目标不在仓根下 ⇒ `is_overlay` 恒 False）⇒ 遮蔽断言**假绿**。

    ⇒ 这条是 CI 的**假绿防线**：CI 里 rdd-workflow 装在临时克隆路径 ⇒ 必须导出
    `RDD_WORKFLOW_REPO` ⇒ 指错时本条变红。
    """

    def test_overlay_classification_is_not_vacuous(self):
        root = ar.SKILLS_ROOT
        if not root.is_dir():
            self.fail(f"skills 根不存在：{root} ⇒ harness 的环境前置不满足")
        candidates = [p.name for p in root.iterdir() if p.name.startswith("rdd-")]
        if not candidates:
            self.fail(f"skills 根里没有 rdd-* 条目（{root}）⇒ 无从判断叠加层分类")
        self.assertTrue(
            any(ar.is_overlay(name) for name in candidates),
            f"RDD_WORKFLOW_REPO={ar.RDD_WORKFLOW_REPO} 不可达 ⇒ 叠加层分类失效（假绿面）")


class OverlayRootTest(unittest.TestCase):
    """判定根可注入 + 前缀误判修正 + 悬空软链（AC-4 / AC-7 / AC-8）。"""

    def _home_with_links(self, names_targets):
        root = Path(tempfile.mkdtemp(prefix="overlay-root-", dir=tmp_root()))
        self.addCleanup(shutil.rmtree, root, True)
        skills = root / ".agents" / "skills"
        skills.mkdir(parents=True)
        for name, target in names_targets.items():
            (skills / name).symlink_to(target, target_is_directory=True)
        return root

    def test_root_is_injectable(self):
        """真实根里没有的名字，在指定根下能被认出（AC-4）。"""
        repo = Path(tempfile.mkdtemp(prefix="fake-repo-", dir=tmp_root()))
        self.addCleanup(shutil.rmtree, repo, True)
        home = self._home_with_links({"tmp-only": repo})
        # ⚠ 必须把判定目标也 mock 成这个临时 repo —— 否则软链目标不在
        # `RDD_WORKFLOW_REPO` 下 ⇒ 判 False（那是对的，但测不到「根可注入」）。
        with mock.patch.object(ar, "RDD_WORKFLOW_REPO", repo):
            self.assertNotIn("tmp-only", ar.overlay_skills())     # 真实根判不出
            self.assertIn("tmp-only", ar.overlay_names_in(home))   # 指定根判得出

    def test_real_root_only_name_not_leaked_into_other_root(self):
        home = self._home_with_links({})
        self.assertNotIn("add-improve", ar.overlay_names_in(home))

    def test_prefix_sibling_is_not_overlay(self):
        """/repo 与 /repo-sibling：后者不在 repo 下（AC-8）。"""
        with tempfile.TemporaryDirectory(dir=tmp_root()) as tmp:
            base = Path(tmp)
            repo = base / "rddf-repo"
            repo.mkdir()
            sibling = base / "rddf-repo-sibling"
            sibling.mkdir()
            home = self._home_with_links({"sibling": sibling})
            with mock.patch.object(ar, "RDD_WORKFLOW_REPO", repo):
                self.assertNotIn("sibling", ar.overlay_names_in(home))

    def test_dangling_symlink_is_not_overlay(self):
        """悬空软链不可用 ⇒ 不算叠加层（禁用臂不得假红）（AC-7）。"""
        home = self._home_with_links({"dangling": tmp_root() / "definitely-missing-xyz"})
        self.assertNotIn("dangling", ar.overlay_names_in(home))

    def test_missing_skills_dir_is_empty(self):
        root = Path(tempfile.mkdtemp(prefix="overlay-empty-", dir=tmp_root()))
        self.addCleanup(shutil.rmtree, root, True)
        self.assertEqual(ar.overlay_names_in(root), set())


if __name__ == "__main__":
    unittest.main()
