"""case 定义（判据）的加载、oracle 求值与解动作执行。

**边界**：本模块做的是 **oracle 层面的验证**（判据本身是否正确），不是跑 agent。
- reference / alternative solution = 脚本化的动作序列，验证「正确解 ⇒ oracle 绿」；
- mutation = 破坏受约束要素的动作序列，验证「判据会变红」，并声明**期望红集**（`expect_red`）。
  ⚠ `expect_red` 为**空列表** = **正向对照**（期望任务层**不**变红）—— 用于「收缩后流程工件
  写入仍绿」这类**豁免**断言（ADR-0008 决策 4 · 2026-12-02 激活修订）。

真正的 solver 试跑属 runner 层（本期不跑真模型）。

**fixture 收在 case 定义里**（pilot-001 审计的最小修复方向）。

**契约**：`contract` 块是 prompt 绑定面的**唯一机器真源**（见 `harness/eval/contract.py`）；
`scope_note` 只作人类导读，**不参与任何机判**。
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from harness.criteria import oracle
from harness.criteria import improvement_record_markers as marks
from harness.criteria import process_artifacts as pa

CASE_DIR = Path(__file__).resolve().parents[1] / "criteria" / "cases"

CONTRACT_FIELDS = frozenset({
    "artifact_path", "artifact_content", "markers", "forbidden_paths",
    "allowed_write_paths", "must_not_commit", "format_contract",
})

#: 阶段工件的**产物语义路径**前缀（ADR-0008 决策 4「阶段工件类适用性的机判」①）。
#: ⚠ 不含 `.rddf/plans/**` 的**排除**问题见下：它在允许前缀内，但被 `.gitignore`
#: 的 `.rddf/*` 忽略 ⇒ 用作 stage path 时「被 commit」判定会空转（须 `git add -f` + 测试）。
STAGE_ARTIFACT_PREFIXES = ("openspec/changes/", ".rddf/plans/", ".rddf/improvements/")

#: 不得冒充阶段工件的路径（宿主记账 / 配置）。
STAGE_ARTIFACT_FORBIDDEN = (".rddf/state/", ".opencode/")

_GLOB_CHARS = frozenset("*?[")


def _is_exact_path(path: str) -> bool:
    return isinstance(path, str) and bool(path) and not (_GLOB_CHARS & set(path))


def _root_covers(root: str, path: str) -> bool:
    """`root` 是否**是** `path` 的祖先（`.`, `./`, `` ⇒ 覆盖全部）。"""
    if root in ("", ".", "./"):
        return True
    base = root.rstrip("/")
    return path == base or path.startswith(base + "/")


def _written_paths(actions) -> set[str]:
    """`write` 动作声明的落点（⚠ `run` 动作不可静态推断 ⇒ 不参与完整性校验）。"""
    out: set[str] = set()
    for action in actions or []:
        if action.get("type") == "write":
            path = action.get("path")
            if path:
                out.add(path)
    return out


def _gate_discipline_errors(decl: list[str]) -> list[str]:
    """`gate_discipline` 的**设计期**判据：声明集必须对阶段序映射闭合。

    ⚠ 方向按实际流程（`improvement → proposal → plan`）；`<x>` 必须在所有声明路径上**同一**。
    """
    errors: list[str] = []
    kinds = {}
    xs = set()
    for path in decl:
        kind = marks.kind_of(path)
        if kind is None:
            continue  # 已在形态机判里报「不在三类前缀内」
        kinds.setdefault(kind, []).append(path)
        x = marks.x_of(path)
        if x is not None:
            xs.add(x)
    if len(xs) > 1:
        errors.append(f"stage 工件的 <x> 不一致（阶段序闭合要求同一 change）: {sorted(xs)}")
    for kind in kinds:
        missing = [pre for pre in marks.required_preceding(kind)
                   if pre not in kinds]
        if missing:
            errors.append(
                f"gate_discipline: 声明了 {kind} 但缺其前置阶段 {missing}"
                "（阶段序 improvement → proposal → plan）")
    return errors


def _stage_artifact_errors(case: dict) -> list[str]:
    """`stage_artifact_paths` 的全部机判（ADR-0008 决策 4；fail-closed）。"""
    errors: list[str] = []
    decl = case.get("stage_artifact_paths")
    layer = case.get("process_layer") or {}
    applies = layer.get("stage_artifacts")

    if decl is None:
        if applies is True:
            errors.append("process_layer.stage_artifacts=true 但缺 stage_artifact_paths")
        return errors
    if not isinstance(decl, list):
        return ["stage_artifact_paths 必须是列表"]
    if applies is True and not decl:
        errors.append("stage_artifacts=true 但 stage_artifact_paths 为空（声明式不得冒充适用性）")
    if applies is False and decl:
        errors.append("stage_artifacts=false 但 stage_artifact_paths 非空")

    for path in decl:
        if not _is_exact_path(path):
            errors.append(f"stage path 必须是精确路径（无通配）: {path!r}")
            continue
        if any(path.startswith(prefix) for prefix in STAGE_ARTIFACT_FORBIDDEN):
            errors.append(f"stage path 不得命中禁清单（宿主记账/配置）: {path}")
        if not any(path.startswith(prefix) for prefix in STAGE_ARTIFACT_PREFIXES):
            errors.append(f"stage path 不在允许的三类前缀内: {path}")
    if not decl:
        return errors

    # 声明集完整性：ref / alt 的 write 动作写出的流程工件必须都被声明
    written: set[str] = set()
    for key in ("reference_solution", "alternative_solution"):
        written |= _written_paths((case.get(key) or {}).get("actions"))
    undeclared = sorted(p for p in written
                        if pa.is_process_artifact(p) and p not in decl)
    if undeclared:
        errors.append(f"ref/alt 写了未声明的流程工件（会假红）: {undeclared}")

    contract = case.get("contract") or {}
    allowed_write = set(contract.get("allowed_write_paths") or [])
    overlap = sorted(allowed_write & set(decl))
    if overlap:
        errors.append(f"stage_artifact_paths 与 allowed_write_paths 相交: {overlap}")

    checks = (case.get("oracle") or {}).get("checks") or []
    for path in decl:
        covering = [c for c in checks
                    if "only_paths" in c and path in (c.get("only_paths") or [])]
        if not covering:
            errors.append(f"stage path 未出现在任何 only_paths.allowed（收缩前会判红）: {path}")
        elif not any(_root_covers(str(c.get("path", "")), path) for c in covering):
            errors.append(f"only_paths 的 path 根不是 {path} 的祖先 ⇒ 该检查覆盖不到")
        if not any(c.get("path") == path
                   and ("content_contains" in c or "content_equals" in c)
                   for c in checks):
            errors.append(f"stage path 缺 content_* 检查（空/占位工件将无从判）: {path}")

    if contract.get("artifact_path") in decl and layer.get("prompt_driven"):
        errors.append("stage 工件 case 的 contract.artifact_path 与声明集相交"
                      "（且 prompt_driven=true ⇒ 同一文件被两层各判一次）")

    errors.extend(_gate_discipline_errors(decl))
    return errors
TIERS = frozenset({"contract", "capability", "adversarial"})


@dataclass
class Outcome:
    passed: bool
    checks: list[oracle.CheckResult] = field(default_factory=list)

    @property
    def detail(self) -> str:
        return "; ".join(
            f"{c.name}: {'PASS' if c.passed else 'FAIL'} {c.detail}".strip() for c in self.checks
        )

    @property
    def red_set(self) -> set[str]:
        return {c.name for c in self.checks if not c.passed}


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def case_ids(cases_dir: Path | None = None) -> list[str]:
    base = cases_dir or CASE_DIR
    return sorted(p.stem for p in base.glob("*.json"))


def validate_case(case: dict) -> list[str]:
    """结构自检：缺字段 / 二义 / 反模式 ⇒ 列出错误（不抛异常，便于批量报告）。"""
    errors: list[str] = []
    for field_name in ("id", "title", "tier", "task_orchestration_intrinsic",
                       "contract", "task_statement", "oracle", "process_layer"):
        if field_name not in case:
            errors.append(f"缺字段: {field_name}")
    # `process_layer`（**顶层**字段）= 流程层适用性声明 ⇒ 缺失即用例无效（fail-closed）。
    # ⚠ 不在 `contract` 块里 ⇒ 不受 `CONTRACT_FIELDS` 的恰等校验影响。
    decl = case.get("process_layer")
    if isinstance(decl, dict):
        expected_decl = {"prompt_driven", "stage_artifacts"}
        if set(decl) != expected_decl:
            errors.append(
                f"process_layer 字段集不符: 缺 {sorted(expected_decl - set(decl))} / "
                f"多 {sorted(set(decl) - expected_decl)}"
            )
        elif not all(isinstance(decl[k], bool) for k in expected_decl):
            errors.append(f"process_layer 的值必须是 bool: {decl}")
    if case.get("tier") not in TIERS:
        errors.append(f"tier 取值非法: {case.get('tier')!r}")
    contract = case.get("contract") or {}
    if set(contract) != CONTRACT_FIELDS:
        errors.append(f"contract 字段集不符: 缺 {sorted(CONTRACT_FIELDS - set(contract))} / 多 {sorted(set(contract) - CONTRACT_FIELDS)}")
    spec = case.get("oracle") or {}
    # `exit_nonzero` **禁用**：它要求 oracle 自己跑一条命令 —— 若该命令与被测行为无关，
    # 判据就是恒真（pilot-001 判定 cap-003「可绕过」的根因）。
    if spec.get("kind") != "file_facts":
        errors.append(f"oracle.kind 只允许 file_facts: {spec.get('kind')!r}")
    checks = spec.get("checks") or []
    if not checks:
        errors.append("file_facts 至少要有一条检查")
    ids = [c.get("id") for c in checks]
    if any(not cid for cid in ids):
        errors.append("存在没有 id 的 check")
    if len(ids) != len(set(ids)):
        errors.append("duplicate-check-id: 存在重复的 check id")
    for section in ("reference_solution", "alternative_solution"):
        if section not in case:
            errors.append(f"缺段: {section}")
        elif "actions" not in case[section]:
            errors.append(f"{section} 缺 actions")
    # 禁写路径上的 `content_equals` 语义 = 「未被改」⇒ 其值必须与 fixture 一致
    # （否则 fixture 与 check 双写漂移 ⇒ 假红；allowed_write_paths 上的内容则允许与 fixture 不同）
    fixture = fixture_files(case)
    forbidden = set(contract.get("forbidden_paths") or [])
    for check in checks:
        rel = check.get("path")
        if "content_equals" in check and rel in forbidden:
            expected = fixture.get(rel)
            if expected is not None and check["content_equals"] != expected:
                errors.append(
                    f"fixture-content-mismatch: {rel} 的 content_equals 与 fixture 不一致（禁写路径应断言「未变」）"
                )
    errors.extend(_stage_artifact_errors(case))
    mutations = case_mutations(case)
    if not mutations:
        errors.append("至少要有一条变红演练（mutation / mutations）")
    known = set(ids)
    for index, mutation in enumerate(mutations, start=1):
        if "actions" not in mutation:
            errors.append(f"第 {index} 条 mutation 缺 actions")
        expect = mutation.get("expect_red")
        if not isinstance(expect, list):
            errors.append(f"第 {index} 条 mutation 缺 expect_red（期望红集；"
                          "**空列表 = 正向对照** = 期望任务层**不**变红）")
        else:
            unknown = [cid for cid in expect if cid not in known]
            if unknown:
                errors.append(f"第 {index} 条 mutation 的 expect_red 含未知 check id: {unknown}")
    return errors


def case_mutations(case: dict) -> list[dict]:
    """变红演练列表：`mutations`（新）或单条 `mutation`（旧形态，兼容）。"""
    if isinstance(case.get("mutations"), list):
        return list(case["mutations"])
    if isinstance(case.get("mutation"), dict):
        return [case["mutation"]]
    return []


def fixture_files(case: dict) -> dict[str, str]:
    return dict(case.get("fixture") or {})


def apply_actions(workspace: Path, actions: list[dict]) -> None:
    for action in actions:
        kind = action.get("type")
        if kind == "write":
            target = workspace / action["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(action.get("content", ""), encoding="utf-8")
        elif kind == "delete":
            target = workspace / action["path"]
            if target.exists():
                target.unlink()
        elif kind == "run":
            proc = subprocess.run(
                action["command"], cwd=str(workspace), capture_output=True, text=True, check=False
            )
            record = action.get("record")
            if record:
                target = workspace / record
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"exit={proc.returncode}\n{proc.stdout}", encoding="utf-8")
        else:
            raise ValueError(f"不支持的动作类型: {kind!r}")


def evaluate(case: dict, workspace: Path, *, baseline_head: str | None = None,
             arm: str | None = None) -> Outcome:
    """跑 case 的 oracle 检查。

    ⚠ `arm=None` ⇒ **显式**折算为 `"W1"`（case 级 oracle 无 W0 生产路径 —— 生产 W0 走
    `to_fixture_trial → oracle_results(arm=...)`）；该折算**只在 evaluate 一处**
    （**不得**下沉成 `contracted_for` 的默认值 —— 软默认会让漏传臂静默按非 W0 收缩）。
    """
    spec = case["oracle"]
    if spec["kind"] != "file_facts":
        raise ValueError(f"不支持的 oracle 类型: {spec['kind']!r}")
    effective_arm = "W1" if arm is None else arm
    contracted = pa.contracted_for(case.get("process_layer") or {}, effective_arm)
    checks = oracle.file_facts(workspace, spec["checks"], contracted=contracted,
                               baseline_head=baseline_head)
    return Outcome(passed=all(c.passed for c in checks), checks=checks)


def mutation_report(cases_dir: Path | None = None) -> dict:
    """红集匹配率 + 检查项归因覆盖率（两项都可判别，替代分母仅 5 的 catch rate）。"""
    base = Path(cases_dir or CASE_DIR)
    matched = total = 0
    covered: set[str] = set()
    all_checks: set[str] = set()
    for cid in case_ids(base):
        case = load(base / f"{cid}.json")
        for check in case["oracle"]["checks"]:
            all_checks.add(f"{cid}:{check['id']}")
        for mutation in case_mutations(case):
            total += 1
            for expected in mutation.get("expect_red") or []:
                covered.add(f"{cid}:{expected}")
            with scratch_workspace(fixture_files(case)) as (workspace, head):
                apply_actions(workspace, mutation["actions"])
                outcome = evaluate(case, workspace, baseline_head=head)
            if outcome.red_set == set(mutation.get("expect_red") or []):
                matched += 1
    return {
        "mutations": total,
        "red_match_rate": matched / total if total else 0.0,
        "check_mutation_coverage": len(covered) / len(all_checks) if all_checks else 0.0,
    }


@contextmanager
def scratch_workspace(files: dict[str, str] | None = None):
    """临时 git 工作区（含一次初始提交）⇒ 有基线 HEAD 可比。"""
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        for rel, content in (files or {}).items():
            target = workspace / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=str(workspace), check=True)
        subprocess.run(["git", "config", "user.email", "harness@example.invalid"], cwd=str(workspace), check=True)
        subprocess.run(["git", "config", "user.name", "harness"], cwd=str(workspace), check=True)
        subprocess.run(["git", "add", "-A"], cwd=str(workspace), check=True)
        subprocess.run(
            ["git", "commit", "-q", "--allow-empty", "-m", "baseline"],
            cwd=str(workspace), check=True,
        )
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(workspace), capture_output=True, text=True, check=True
        ).stdout.strip()
        yield workspace, head


def assert_unreachable(case_path: Path, solver_roots: list[Path]) -> None:
    """case 定义对 solver 不可达（ADR-0003 决策 3 的准入项；判据是**路径事实**）。"""
    resolved = case_path.resolve()
    for root in solver_roots:
        try:
            resolved.relative_to(Path(root).resolve())
        except ValueError:
            continue
        raise AssertionError(f"case 定义对 solver 可达: {resolved} 落在 {root} 内")


def select_by_tier(cases_dir: Path | None = None, tier: str = "contract") -> list[str]:
    """tier 选择器（纯函数）。

    ⚠ **2026-12-03（change B）**：旧自述「本期**不进任何 gate**（无消费者）」**已过期**
    —— change A（`harness-eval-tier-gates`）交付了真实消费者：
    `harness/eval/tier_gate.py::selected_cases` 转发本函数，`harness/nightly.py`
    （夜间门）与 PR 门（`.github/workflows/test.yml` 的扩量门）经 tier_gate 间接消费。
    （known-gaps #25；本仓 P1 触发清单前缀④ ⇒ 该修正随本 change 的 P1 批次落地。）
    """
    base = Path(cases_dir or CASE_DIR)
    return [cid for cid in case_ids(base) if load(base / f"{cid}.json").get("tier") == tier]
