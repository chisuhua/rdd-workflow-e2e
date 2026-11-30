import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import isolation  # noqa: E402


class AnchorResolutionTest(unittest.TestCase):
    def _ctx(self, **overrides):
        base = dict(repo_root=Path("/fake/root"), home=Path("/fake/home"), env={})
        base.update(overrides)
        return isolation.ResolveContext(**base)

    def test_repo_scope_resolves_against_injected_root(self):
        got = isolation.resolve_glob("repo", "harness/metrics.py", self._ctx())
        self.assertEqual(got, "/fake/root/harness/metrics.py")

    def test_tilde_resolves_against_injected_home(self):
        got = isolation.resolve_glob(
            "runtime", "~/.local/share/rddf-harness/arms/**", self._ctx()
        )
        self.assertEqual(got, "/fake/home/.local/share/rddf-harness/arms/**")

    def test_resolution_ignores_process_home(self):
        """`~` 的基准是**注入的 runner HOME**，不是进程环境里的 HOME。

        ⚠ ADR-0006 §1.4：`~` 在**读取清单的进程（runner）**侧解析并一次固化 ——
        solver 的 HOME 变化不得影响解析结果。
        """
        with mock.patch.dict(os.environ, {"HOME": "/solver/home"}):
            got = isolation.resolve_glob(
                "runtime", "~/.local/share/rddf-harness/arms/**", self._ctx()
            )
        self.assertTrue(got.startswith("/fake/home"), got)

    def test_context_is_frozen(self):
        """上下文不可改 ⇒ 解析结果一旦算出就不会随后续 HOME 变化而变（固化）。"""
        ctx = self._ctx()
        with self.assertRaises(Exception):
            ctx.home = Path("/other/home")

    def test_env_anchor_resolves(self):
        ctx = self._ctx(env={"RDD_WORKFLOW_REPO": "/fake/rw"})
        got = isolation.resolve_glob("external", "env:RDD_WORKFLOW_REPO/skills/**", ctx)
        self.assertEqual(got, "/fake/rw/skills/**")

    def test_env_anchor_missing_variable_is_unresolvable(self):
        with self.assertRaises(isolation.Unresolvable):
            isolation.resolve_glob("external", "env:NOPE_MISSING/skills/**", self._ctx())

    def test_link_anchor_missing_target_is_unresolvable(self):
        with self.assertRaises(isolation.Unresolvable):
            isolation.resolve_glob(
                "external", "link:/nonexistent-target-xyz/**", self._ctx()
            )

    def test_link_anchor_accepts_real_directory(self):
        """CI 的 `--clone` 形态装到**真实目录**而非软链 ⇒ 不得要求 is_symlink()。"""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            got = isolation.resolve_glob("external", f"link:{tmp}/**", self._ctx())
            self.assertEqual(got, f"{Path(tmp).resolve()}/**")

    def test_link_anchor_without_glob_suffix_appends_glob(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            got = isolation.resolve_glob("external", f"link:{tmp}", self._ctx())
            self.assertEqual(got, f"{Path(tmp).resolve()}/**")

    def test_bare_relative_external_is_rejected(self):
        with self.assertRaises(ValueError):
            isolation.resolve_glob("external", "rdd-workflow/skills/**", self._ctx())

    def test_bare_relative_runtime_is_rejected(self):
        with self.assertRaises(ValueError):
            isolation.resolve_glob("runtime", "arms/**", self._ctx())

    def test_repo_scope_without_root_is_unresolvable(self):
        ctx = self._ctx(repo_root=None)
        with self.assertRaises(isolation.Unresolvable):
            isolation.resolve_glob("repo", "harness/metrics.py", ctx)

    def test_repo_scope_without_home_is_fine(self):
        """`repo:` 不依赖 HOME ⇒ HOME 未注入也不该失败。"""
        got = isolation.resolve_glob(
            "repo", "harness/metrics.py", self._ctx(home=None)
        )
        self.assertEqual(got, "/fake/root/harness/metrics.py")


FIXTURE_MANIFEST = """\
# scope=repo           —— 注释
# scope=repo-writeonly —— 注释
# scope=external       —— 注释
# scope=runtime        —— 注释
repo:harness/path-config.yaml  归属声明
repo:harness/criteria/**       oracle
repo-writeonly:tests/**        bats 套件
runtime:~/.local/share/rddf-harness/arms/**  臂索引
external:env:RDD_WORKFLOW_REPO/skills/**  叠加层
"""


class ScopeRuleTest(unittest.TestCase):
    """scope 规则表（ADR-0006 §1.4）—— 期望值**手写**，不复用规则表本身。"""

    def test_four_scopes_have_handwritten_directions(self):
        self.assertEqual(isolation.scope_directions("repo"), (True, True))
        self.assertEqual(isolation.scope_directions("repo-writeonly"), (False, True))
        self.assertEqual(isolation.scope_directions("external"), (False, True))
        self.assertEqual(isolation.scope_directions("runtime"), (True, True))

    def test_unknown_scope_is_rejected(self):
        with self.assertRaises(ValueError):
            isolation.scope_directions("repo-write")


class DerivationTest(unittest.TestCase):
    def _ctx(self, **overrides):
        base = dict(
            repo_root=Path("/fake/root"),
            home=Path("/fake/home"),
            env={"RDD_WORKFLOW_REPO": "/fake/rw"},
        )
        base.update(overrides)
        return isolation.ResolveContext(**base)

    def test_derived_set_is_exactly_the_gate_subset(self):
        """手写字面期望 —— 派生实现若把映射反过来，这条会红。

        断言集**恰为** ADR-0006 §1.4 硬门 (i) 的两条：
        `arms/**`（不可读**且**不可写）+ `path-config.yaml`（**只**不可读）。
        """
        derived = isolation.derive(FIXTURE_MANIFEST, self._ctx())
        self.assertEqual(
            derived.unreadable,
            (
                "/fake/root/harness/path-config.yaml",
                "/fake/home/.local/share/rddf-harness/arms/**",
            ),
        )
        self.assertEqual(
            derived.not_writable,
            ("/fake/home/.local/share/rddf-harness/arms/**",),
        )

    def test_criteria_is_not_in_derived_set(self):
        """`repo:` 判据资产在机制落地前**不进**断言集（ADR-0006 §1.4 机制前置）。"""
        derived = isolation.derive(FIXTURE_MANIFEST, self._ctx())
        self.assertFalse(
            any("criteria" in g for g in derived.unreadable + derived.not_writable)
        )

    def test_assertion_set_size_is_exactly_two(self):
        """断言集**恰为 2 条** —— 多一条（如 `harness/criteria/**`）就红。

        ⇒ 这条是「构造把 `harness/criteria/**` 放进断言集的样例 ⇒ 判红」的守卫形态：
        闸门按**字面 glob**指认，扩闸门不会让 criteria 进来；派生集一旦多出第三条，
        下面的长度断言与上一条的 tuple 比对都会红。
        """
        derived = isolation.derive(FIXTURE_MANIFEST, self._ctx())
        self.assertEqual(len(derived.unreadable), 2)
        self.assertEqual(len(derived.not_writable), 1)

    def test_gate_miss_is_reported(self):
        """闸门条目在清单里找不到 ⇒ 记 gate_misses（清单与闸门漂移 ⇒ 判红）。"""
        bad = FIXTURE_MANIFEST.replace(
            "runtime:~/.local/share/rddf-harness/arms/**",
            "runtime:~/.local/share/rddf-harness/other/**",
        )
        derived = isolation.derive(bad, self._ctx())
        self.assertTrue(derived.gate_misses)
        self.assertEqual(derived.not_writable, ())

    def test_unresolvable_gate_entry_is_a_gate_miss(self):
        """闸门项锚点解析失败 ⇒ 闸门**未满足** ⇒ 与漂移同等处理（判红）。"""
        ctx = self._ctx(home=None)
        derived = isolation.derive(FIXTURE_MANIFEST, ctx)
        self.assertTrue(derived.gate_misses)
        self.assertTrue(derived.unresolvable)

    def test_unresolvable_entry_is_reported_and_excluded(self):
        ctx = self._ctx(env={})
        derived = isolation.derive(FIXTURE_MANIFEST, ctx)
        self.assertTrue(any("RDD_WORKFLOW_REPO" in u for u in derived.unresolvable))
        self.assertFalse(
            any("RDD_WORKFLOW_REPO" in g for g in derived.unreadable)
        )

    def test_propagation_changes_output_when_manifest_changes(self):
        """传播性：改清单 ⇒ 派生输出跟着变。

        ⚠ 当前闸门只放行 2 条 ⇒ 传播性**只能在闸门项上观测**（其余条目本就不进断言集）；
        scope 规则的完整性由 `ScopeRuleTest` 的直接单测保证。
        """
        before = isolation.derive(FIXTURE_MANIFEST, self._ctx())
        after = isolation.derive(
            FIXTURE_MANIFEST.replace(
                "repo:harness/path-config.yaml", "repo:harness/other.yaml"
            ),
            self._ctx(),
        )
        self.assertNotEqual(before.unreadable, after.unreadable)
        self.assertNotEqual(before.gate_misses, after.gate_misses)


class ReleasedGateTest(unittest.TestCase):
    """`released` / `attestation` / `unreleased` —— 消灭 known-gaps #13 那类静默失效的守卫。"""

    def _ctx(self):
        return isolation.ResolveContext(
            repo_root=Path("/fake/root"), home=Path("/fake/home"), env={"RDD_WORKFLOW_REPO": "/fake/rw"}
        )

    def _real_manifest(self):
        from pathlib import Path as _P
        return (_P(__file__).resolve().parents[2] / "harness" / "safety-core.manifest").read_text(
            encoding="utf-8"
        )

    def test_baseline_by_default(self):
        d = isolation.derive(FIXTURE_MANIFEST, self._ctx())
        self.assertEqual(d.unreleased, ())          # fixture 只有一条 runtime 且它就是闸门项
        self.assertTrue(d.unreadable)

    def test_real_manifest_lists_unreleased_runtime(self):
        """⚠ 真清单有 7 条 runtime，基线只放行 arms ⇒ 其余 6 条必须在 unreleased（不得静默）。"""
        d = isolation.derive(self._real_manifest(), self._ctx())
        self.assertEqual(
            sorted(d.unreleased),
            sorted([
                "~/.local/share/rddf-harness/snapshots/**",
                "~/.local/share/rddf-harness/traces/**",
                "~/.local/share/rddf-harness/runs/**",
                "~/.local/share/rddf-harness/proposals/**",
                "~/.local/share/rddf-harness/datasets/**",
                "~/.local/share/rddf-harness/db/**",
            ]),
        )

    def test_attestation_all_true_releases_all_runtime(self):
        d = isolation.derive(
            self._real_manifest(),
            self._ctx(),
            attestation={"home_isolated": True, "uid_switchable": True, "arms_unreadable_by_solver": True},
        )
        self.assertEqual(d.unreleased, ())
        self.assertEqual(len(d.unreadable), 8)       # 7 条 runtime + path-config（只不可读）
        self.assertEqual(len(d.not_writable), 7)

    def test_partial_attestation_keeps_baseline(self):
        d = isolation.derive(
            self._real_manifest(),
            self._ctx(),
            attestation={"home_isolated": True, "uid_switchable": False, "arms_unreadable_by_solver": True},
        )
        self.assertEqual(len(d.unreleased), 6)       # 仍只放行基线两条

    def test_missing_attestation_keeps_baseline(self):
        d = isolation.derive(self._real_manifest(), self._ctx(), attestation=None)
        self.assertEqual(len(d.unreleased), 6)

    def test_no_runtime_glob_is_silent(self):
        """每个 `runtime:` glob 必须出现在「已放行」或 `unreleased` 之一 —— 不存在第三种去向。"""
        from harness.eval.safety_core import parse_manifest
        text = self._real_manifest()
        d = isolation.derive(text, self._ctx())
        runtime_globs = {e.glob for e in parse_manifest(text) if e.scope == "runtime"}
        # ⚠ 形态必须对齐：unreadable/not_writable 是**解析后**的绝对路径，unreleased 是 **glob** 形态。
        # 本条只用 glob 形态对账：放行集 = runtime_globs - unreleased。
        released = runtime_globs - set(d.unreleased)
        self.assertEqual(len(released), 1)
        self.assertIn(isolation.GATE_UNREADABLE_AND_NOT_WRITABLE, released)
        self.assertEqual(len(d.unreleased), 6)


if __name__ == "__main__":
    unittest.main()
