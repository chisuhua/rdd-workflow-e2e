# Tasks: harness-p1-base

## 1. 实现

- [x] T1 `harness/eval/commit_paths.py`：加 `P1_BASE_REMOTE` / `P1_BASE_BRANCH` 常量、
      `BaseResolutionError(ValueError)`、`resolve_p1_base(workspace)`（**不接受** base 入参）、
      `P1_TRIGGER_PREFIXES` 增三项（④⑤⑥）
- [x] T2 `harness/eval/cli.py`：`p1-trigger` 改双模式（默认义务模式 / `--paths` 调试模式）、
      `--base` 与 `--paths` 互斥、base 不可解析 ⇒ 退出码 2 且不输出 `NOT TRIGGERED`

## 2. 测试

- [x] T3 `harness/tests/test_commit_paths.py`：base 自算 / 不可解析 fail-closed /
      清单三项命中 / 清单外不命中 / revert-only 仍触发 / 无关提交不触发 /
      CLI 两模式 + 互斥用法错 + fail-closed 退出码

## 3. 文档台账

- [x] T4 `docs/known-gaps-and-ownership.md` #22：`--base` 自算 + 触发清单增三项 = 已落地；
      登记 R1（机制自身不在清单）
- [x] T5 `docs/adr/ADR-0008-*.md`：「本 ADR 新增义务的落地状态」行 ③ 移入「已落地」
      （并更正 ⑥⑦⑧）+「关联 change」行回填本 change —— **事实性回填 · 非决策变更**

## 4. 验证与归档

- [x] T6 全量单测 0 失败（≥ 616 + 新增）
- [x] T7 遗留清扫（TODO / 注释代码 / 调试日志 / skip）= 0
- [x] T8 验收报告落 `.rddf/reviews/harness-p1-base-verify.md`（逐条 AC + 工具证据）
- [x] T9 归档 + commit
