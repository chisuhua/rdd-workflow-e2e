import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

REPO = Path(__file__).resolve().parents[2]
ARCH = REPO / "docs" / "architecture" / "agent-harness-and-rsi.md"


class CrontabDocLineTest(unittest.TestCase):
    def _install_line(self) -> str:
        """从 §5.1 提取装机行（反引号内 `0 2 * * * ...` 整体）。"""
        for raw in ARCH.read_text(encoding="utf-8").splitlines():
            if "nightly.sh" in raw:
                m = re.search(r"`(0 \d+ \* \* \* .+?)`", raw)
                if m:
                    return m.group(1)
        self.fail("§5.1 装机行缺失/形态变（此断言即『无格式即可自证』的回归保护）")

    def test_install_line_uses_bash_not_python(self):
        """解释器回归保护：本仓文档曾写 `python3 scripts/nightly.sh`（critic 抓出）。"""
        line = self._install_line()
        self.assertIn(" bash scripts/nightly.sh", line)
        self.assertNotIn("python3 scripts/nightly.sh", line)

    def test_verbatim_drill_runs(self):
        """逐字演练：替换 `~` 与 `<本仓>` 后**整行原样**执行（cron 五字段剥掉）。

        无 db ⇒ rc=2 + 「无数据」标记落在日志同级目录；日志重定向路径**存在性**一并断言
        （装机行写的目录必须先存在，否则 cron 的重定向本身失败——演练覆盖这一步）。
        """
        cmd = self._install_line().split(" ", 5)[-1]
        tmp_home = Path(tempfile.mkdtemp(prefix="cronhome-"))
        state = tmp_home / ".local" / "share" / "rddf-harness"
        state.mkdir(parents=True)
        resolved = cmd.replace("<本仓>", str(REPO)).replace("~", str(tmp_home))
        env = dict(os.environ,
                   HARNESS_STATE_ROOT=str(state),
                   OPENCODE_DB=str(tmp_home / "absent.db"),
                   PATH=os.environ.get("PATH", ""))
        env.pop("HARNESS_NIGHTLY_SNAPSHOT", None)
        proc = subprocess.run(["bash", "-c", resolved], capture_output=True, text=True,
                              env=env, cwd=str(REPO))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        log = state / "nightly.log"
        self.assertTrue(log.exists(), "日志重定向路径必须存在且可写（装机行含日志落点）")
        self.assertTrue((state / "nightly-nodata.json").exists(),
                        "无 db ⇒ nodata 标记必须经日志同一 state 根落盘")
        self.assertIn("nightly", log.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
