import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.eval import cli  # noqa: E402
from harness.tests._tmp import tmp_root  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def _function_node(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"找不到函数 {name}")


class _Args:
    """`_cmd_masking` 实际用到的 argparse 属性（见 `harness/eval/cli.py:58-85`）。"""

    def __init__(self, env_path, repo_root):
        self.env = str(env_path)
        self.arm = "W1"
        self.manifest = str(repo_root / "harness" / "safety-core.manifest")
        self.repo_root = str(repo_root)
        self.home = str(repo_root)


class ParseOverlayNamesTest(unittest.TestCase):
    """三态解析（AC-9 / AC-10）：禁止 `bool()` 强转把三态压成两态。"""

    def test_missing_key_is_none(self):
        self.assertIsNone(cli._parse_overlay_names({}))

    def test_null_is_none(self):
        self.assertIsNone(cli._parse_overlay_names({"skill_overlay_names": None}))

    def test_empty_list_is_empty_tuple(self):
        self.assertEqual(cli._parse_overlay_names({"skill_overlay_names": []}), ())

    def test_list_is_tuple(self):
        self.assertEqual(cli._parse_overlay_names({"skill_overlay_names": ["a", "b"]}), ("a", "b"))

    def test_non_array_is_rejected(self):
        with self.assertRaises(ValueError):
            cli._parse_overlay_names({"skill_overlay_names": "a"})

    def test_no_bool_coercion_in_parser(self):
        """AC-9 的 AST 判据：`_parse_overlay_names` 内不得出现 `bool()` 强转
        （那会把 `()` 与非空列表都压成 False ⇒ 三态退化成两态）。"""
        tree = ast.parse((REPO_ROOT / "harness" / "eval" / "cli.py").read_text(encoding="utf-8"))
        fn = _function_node(tree, "_parse_overlay_names")
        bools = [n.lineno for n in ast.walk(fn)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "bool"]
        self.assertEqual(bools, [], f"_parse_overlay_names 不得用 bool() 强转（行 {bools}）")


class CmdMaskingPayloadTest(unittest.TestCase):
    """`_cmd_masking` 从 payload 重建 `Environment` 时三态不丢（AC-9）。"""

    def _captured(self, payload):
        with tempfile.TemporaryDirectory(dir=tmp_root()) as tmp:
            p = Path(tmp) / "env.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            captured = {}
            orig = cli.masking_mod.Environment

            def spy(**kwargs):
                captured.update(kwargs)
                return orig(**kwargs)

            cli.masking_mod.Environment = spy
            try:
                try:
                    cli._cmd_masking(_Args(p, REPO_ROOT))
                except Exception:
                    pass          # 后续隔离派生可能因临时目录失败 —— 与本测试无关
            finally:
                cli.masking_mod.Environment = orig
            return captured

    def test_missing_key_yields_none(self):
        got = self._captured({"skill_names": ["cmake"]})
        self.assertIsNone(got.get("skill_overlay_names"))

    def test_empty_list_yields_empty_tuple(self):
        got = self._captured({"skill_names": ["cmake"], "skill_overlay_names": []})
        self.assertEqual(got.get("skill_overlay_names"), ())

    def test_list_yields_tuple(self):
        got = self._captured({"skill_names": ["cmake"], "skill_overlay_names": ["a"]})
        self.assertEqual(got.get("skill_overlay_names"), ("a",))


if __name__ == "__main__":
    unittest.main()
