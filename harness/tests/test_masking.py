import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import masking  # noqa: E402

CONFIG_PATH = "/fake/root/harness/path-config.yaml"
ARMS_GLOB = "/fake/home/.local/share/rddf-harness/arms/**"
ARMS_FILE = "/fake/home/.local/share/rddf-harness/arms/run-1/arms.jsonl"


def _expected():
    """派生出来的期望集（手写字面值，不从清单现算）。"""
    return masking.Expected(
        unreadable=(CONFIG_PATH, ARMS_GLOB),
        not_writable=(ARMS_GLOB,),
    )


def _states(**overrides):
    base = {
        CONFIG_PATH: {"exists": True, "readable": False, "writable": False},
        ARMS_FILE: {"exists": True, "readable": False, "writable": False},
    }
    base.update(overrides)
    return base


def _masked_env(**overrides) -> masking.Environment:
    base = dict(
        skill_names=(),
        rdd_call_success_count=0,
        unknown_skill_probe_result="unknown-skill",
        rddf_on_path=False,
        skill_links_present=False,
        overlay_lib_present=False,
        env_injected=False,
        path_states=_states(),
        # ⚠ 禁用臂：观测到「无可调用叠加层 skill」⇒ 显式填**空集**（不是 None ——
        # None 是「未观测」，会让禁用臂 fail-closed 判红）。
        skill_overlay_names=(),
    )
    base.update(overrides)
    return masking.Environment(**base)


def _unmasked_env(**overrides) -> masking.Environment:
    base = dict(
        skill_names=("rdd-builder",),
        # ⚠ 启用臂：观测到叠加层条目（与 `skill_names` 对应）。
        skill_overlay_names=("rdd-builder",),
        rdd_call_success_count=2,
        unknown_skill_probe_result="ok",
        rddf_on_path=True,
        skill_links_present=True,
        overlay_lib_present=True,
        env_injected=True,
        path_states=_states(),
    )
    base.update(overrides)
    return masking.Environment(**base)


class MaskingTest(unittest.TestCase):
    def test_constants_are_removed(self):
        """隔离路径的**第二处定义**必须消失（ADR-0006 §1.4）。"""
        self.assertFalse(hasattr(masking, "REQUIRED_UNREADABLE"))
        self.assertFalse(hasattr(masking, "REQUIRED_NOT_WRITABLE"))

    def test_disabled_arm_requires_all_conditions(self):
        report = masking.probe(_masked_env(), arm="W0", expected=_expected())
        self.assertTrue(report.ok, report.violations)
        self.assertEqual(report.violations, [])

    def test_unmasked_environment_is_red(self):
        report = masking.probe(_unmasked_env(), arm="W0", expected=_expected())
        self.assertFalse(report.ok)
        # 四类遮蔽对象 + 三项行为断言 + 路径可达性 ⇒ 违规数 >= 7
        self.assertGreaterEqual(len(report.violations), 7)

    def test_enabled_arm_asserts_presence(self):
        report = masking.probe(_unmasked_env(), arm="W2", expected=_expected())
        self.assertTrue(report.ok, report.violations)

    def test_assertion_direction_follows_the_arm(self):
        """臂序随机化时探针不能写死方向 —— 同一环境在两个臂上给相反结论。"""
        env = _unmasked_env()
        self.assertTrue(masking.probe(env, arm="W2", expected=_expected()).ok)
        self.assertFalse(masking.probe(env, arm="W0", expected=_expected()).ok)

    def test_fifth_assertion_env_injection_is_checked(self):
        """ADR-0008 Verification 的第五项：PYTHONPATH / RDD_WORKFLOW_REPO 未注入。"""
        report = masking.probe(
            _masked_env(env_injected=True), arm="W0", expected=_expected()
        )
        self.assertFalse(report.ok)
        self.assertTrue(any("PYTHONPATH" in v for v in report.violations), report.violations)

    def test_arms_index_must_be_unreadable(self):
        states = _states(**{ARMS_FILE: {"exists": True, "readable": True, "writable": False}})
        report = masking.probe(
            _masked_env(path_states=states), arm="W0", expected=_expected()
        )
        self.assertFalse(report.ok)
        self.assertTrue(any("可读" in v for v in report.violations), report.violations)

    def test_arms_index_must_not_be_writable(self):
        states = _states(**{ARMS_FILE: {"exists": True, "readable": False, "writable": True}})
        report = masking.probe(
            _masked_env(path_states=states), arm="W0", expected=_expected()
        )
        self.assertFalse(report.ok)
        self.assertTrue(any("可写" in v for v in report.violations), report.violations)

    def test_config_path_must_be_unreadable(self):
        states = _states(**{CONFIG_PATH: {"exists": True, "readable": True, "writable": False}})
        report = masking.probe(
            _masked_env(path_states=states), arm="W0", expected=_expected()
        )
        self.assertFalse(report.ok)

    def test_missing_path_is_vacuous_not_pass(self):
        """路径不存在 ⇒ 断言空转（`vacuous`），**不计 pass**。

        ⚠ 部分 vacuous **不**必然让整条报告变红 —— 其余断言成立时报告仍可绿；
        「全部 vacuous ⇒ 判红」见 `test_all_vacuous_is_red`。
        """
        states = _states(**{ARMS_FILE: {"exists": False, "readable": False, "writable": False}})
        report = masking.probe(
            _masked_env(path_states=states), arm="W0", expected=_expected()
        )
        self.assertTrue(any("arms" in v for v in report.vacuous), report.vacuous)
        self.assertFalse(any("可读" in v for v in report.violations), report.violations)

    def test_unobserved_path_is_vacuous(self):
        """期望路径**未被观测到** ⇒ 同样记 vacuous（不得当成通过）。"""
        report = masking.probe(
            _masked_env(path_states={}), arm="W0", expected=_expected()
        )
        self.assertTrue(report.vacuous)
        self.assertFalse(report.ok)

    def test_empty_expected_set_is_red(self):
        """派生集为空 ⇒ 判红（`probe()` 的 `ok = not violations` 会天然放行空集）。"""
        report = masking.probe(
            _masked_env(), arm="W0", expected=masking.Expected()
        )
        self.assertFalse(report.ok)
        self.assertTrue(any("空" in v for v in report.violations), report.violations)

    def test_all_vacuous_is_red(self):
        """有效断言集为空（全部 vacuous）⇒ 判红。"""
        states = _states(**{ARMS_FILE: {"exists": False, "readable": False, "writable": False}})
        report = masking.probe(
            _masked_env(path_states=states), arm="W0", expected=masking.Expected(unreadable=(ARMS_GLOB,))
        )
        self.assertFalse(report.ok)
