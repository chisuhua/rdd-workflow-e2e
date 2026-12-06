# Handoff Brief — DF-008 role-gate 目标路径解析失败 —— **已闭合，撤回新建会话**

> **2026-12-06 再更正**：本条**不需要新建会话**。上游已实施并归档。

## 结论

- 上游 improvement `role-gate-edit-tool-contract-drift`：**已实施 2026-12-01**；
- 载体 change `openspec/changes/archive/2026-12-05-role-gate-contract-diagnosis/`：**已归档 2026-12-05**，验收 **14/14 PASS**（oracle BLOCK → 全闭合；critic APPROVE_WITH_CONDITIONS，0 BLOCKER）；
- 上游已确证根因：宿主 tool-input-repair 按 `additionalProperties=false` **删掉路径别名键**（`file_path`/`filePath`/`file`）+ Provider 发出的调用**没有参数载荷** ⇒ 到达门控时**没有 path 键** ⇒ fail-closed 拒绝**是正确行为**（无目标路径不得放行）；
- 上游据此只把拒绝消息改成**可行动诊断**（`role-gate[contract]:` + `input 类型` / `path 键` 状态 / 下一步），**判定语义未动**。

## 残余（不在本仓可修范围）

| 残余 | 归属 | 状态 |
|---|---|---|
| 宿主把路径别名**归一**为 `path`（上游 B2） | **上游宿主**（不可控） | 上游已登记为跨仓依赖，不承诺可用性 |
| 模型侧发出**空参数**工具调用 | 模型/Provider 侧 | 由 `4a9f2a9` 的模型配置与降级链处理（另一问题） |

## 本仓动作

- 观测项保留：重跑 `python3 -m harness.defect_triage --db ~/.local/share/opencode/opencode.db --since-days 7 --json`
  ⇒ 看 `product.role-gate-parse` / `product.role-gate-contract` 的 `count_in_window`（**只作观测，不再作为缺陷门**）。
- 分类规则已补 `role-gate[contract]:` 形态（本仓 DF-006，已修）⇒ 新诊断不再漏判到 unknown。

## 若将来仍要动

需要的是**上游宿主**改别名归一（B2），或在**宿主层**过滤掉空参数调用 —— 二者都不在本仓（`~/.config/opencode`）可改范围内 ⇒ 属**跨仓上游依赖**，不在本 SOP 的「新建会话到治理面」路径内。
