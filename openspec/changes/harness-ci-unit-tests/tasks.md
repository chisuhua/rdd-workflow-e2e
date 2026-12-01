# Tasks: harness-ci-unit-tests

## 1. 临时根

- [x] T1 新建 `harness/tests/_tmp.py`（`tmp_root()`：默认 `/tmp/opencode` + `HARNESS_TEST_TMP` 覆盖 + 调用即创建）
- [x] T2 清 8 处硬编码：`test_arm_runtime`(5) / `test_cli_masking`(1) / `test_dual_path_run`(1) / `test_trial_db`(1)

## 2. skip 纪律与 CI 入口

- [x] T3 新建 `tests/scripts/run_unit_tests.py`（跑套件 + 四元组 + `evaluate_gate` 纯函数）
- [x] T4 新建 `tests/scripts/unit_test_skip_allowlist.json`（4 条登记：root 2 条 + sudo 2 条）
- [x] T5 `harness/tests/test_probe.py`：skip 条件补全（sudo + setpriv + 系统 python3）
- [x] T6 新建 `harness/tests/test_ci_gate.py`（gate 六形态单测 + 两条 e2e：全 skip ⇒ 红 / 全通过 ⇒ 绿）

## 3. CI 接线

- [x] T7 `.github/workflows/test.yml`：新增「跑 harness 单测」步骤 + 固定 python 3.12

## 4. 验证与归档

- [x] T8 全量单测 0 失败（≥ 628 + 新增）；`HARNESS_TEST_TMP` 指向不存在路径仍全绿
- [x] T9 遗留清扫（TODO / 注释代码 / 调试日志 / 新增 skip）= 0
- [x] T10 验收报告落 `.rddf/reviews/harness-ci-unit-tests-verify.md`
- [x] T11 台账（known-gaps + roadmap E 项）+ 归档 + commit
