# Tasks: harness-eval-domain-activation

## 1. 判据面（口径规则的唯一落点）

- [x] T1 `process_artifacts.contracted_for(process_layer, arm) -> bool`（arm **必填**；缺键 / 非 bool ⇒ 抛错；
      `W0` 永不收缩）
- [x] T2 `oracle.check_only_paths(..., contracted)` 删默认值（必填关键字）；`oracle.file_facts(..., contracted=...)` 增必填关键字

## 2. 评测面（接线）

- [x] T3 `projection.oracle_results(case, workspace, *, arm, ...)` 传派生口径；`to_fixture_trial` 透传已有的 `arm`
- [x] T4 `cases.evaluate(..., arm=None)` ⇒ `arm is None` 显式折算为 `"W1"`（折算只在 evaluate 一处）
- [x] T5 `report.SCHEMA_VERSION` 2→3 + `limitations` 增 `eval_domain_frozen` / `cross_boundary` + 恰等键集更新

## 3. 判据数据与基线

- [x] T6 `cap-004` mutation 5 ⇒ `expect_red = []`；**新增** mutation 6（`out/extra.md` ⇒ `only-allowed-paths`）
- [x] T7 `criteria_hash`：`write_baseline` 必写 `eval_domain` 三字段；`check_baseline` 只校验可机读部分；
      `baseline.json` 落 `eval_domain`

## 4. 测试

- [x] T8 哨兵改 **(case, 臂) 全称谓词等价**（含 `cap-004` × W0 必红）+ 模块 docstring 改写
- [x] T9 生产链测试（`cap-004` × W1 绿 / `cap-004` × W0 红 / `cap-001` × 全臂红）+ 既有护栏测试改写
- [x] T10 流程层那一半的单测（`judge_process_layer` ⇒ `不达标`）+ `test_activation_requires_review_record`
      （哨兵 × baseline 交叉断言）+ 版本位断言同步

## 5. P1 义务（随激活复触发）

- [x] T11 变红演练重跑（`mutation_report` ⇒ `mutations == 14` / `red_match_rate == 1.0` / `coverage == 1.0`）
- [x] T12 既有 case **100% 独立再审计**（独立会话审计员 ≠ 实施者，`evidence_mode: executed`）+ 分母复算
      + 审计记录 `pilot-008`
- [x] T13 baseline **人审**更新（`eval_domain.mode = "contracted"` + `review_ref` 指向审计记录 + `activated_at`）

## 6. 验证与归档

- [x] T14 全量单测 0 失败（≥ 642 + 新增）
- [x] T15 遗留清扫（TODO / 注释代码 / 调试日志 / 新增 skip）= 0
- [x] T16 验收报告落 `.rddf/reviews/harness-eval-domain-activation-verify.md`
- [x] T17 台账（known-gaps #21 / #22 + roadmap）+ ADR 回填 + 归档 + commit
