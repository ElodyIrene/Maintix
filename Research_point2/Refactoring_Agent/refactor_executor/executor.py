"""prepare / execute / validate-result orchestration + output export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import _util
from . import agent
from . import feedback_loader
from . import model_config
from . import scope_approval
from . import source_resolver
from . import task_loader
from . import workspace
from .agent_state import AgentState
from .config import load_config
from .errors import (
    ExecutorError,
    FeedbackMismatchError,
    InputError,
    ModelConfigError,
    OutputError,
    UpstreamError,
)
from .providers.base import LLMClient
from .providers.fake import FakeProvider
from .schemas import Diagnostics, ExecuteRequest, ExecuteResult, TaskEvidence

_OWNED = [
    "manifest.json", "selected_task.json", "strategy_plan.json", "context_manifest.json",
    "iteration_context.json", "agent_trace.jsonl", "scope_request.json", "scope_approval.snapshot.json",
    "edit_proposal.json", "patch_validation.json", "candidate_review.json", "changes.diff",
    "candidate_manifest.json", "diagnostics.json", "prepare_report.json",
]


def _prepare_output_dir(output_dir: Path, force: bool = True) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in _OWNED:
        p = output_dir / name
        if p.is_file():
            p.unlink()


def _load_adapter_source_fingerprint(adapter_dir: Path) -> Optional[str]:
    m = adapter_dir / "manifest.json"
    if not m.is_file():
        return None
    try:
        data = _util.read_json(m)
        return (data.get("project") or {}).get("source_fingerprint")
    except Exception:
        return None


def _load_adapter_maps(adapter_dir: Path) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Any]]:
    entities_file = adapter_dir / "entities.json"
    deps_file = adapter_dir / "dependencies.json"
    entities = _util.read_json(entities_file) if entities_file.is_file() else {}
    deps = _util.read_json(deps_file) if deps_file.is_file() else {}
    return entities, deps


def _entity_id_to_path(entities: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for e in entities.get("entities", []):
        eid = e.get("entity_id")
        rel = (e.get("source") or {}).get("relative_path")
        if eid and rel:
            out[eid] = rel
    return out


def _related_paths(task: TaskEvidence, entities: Dict[str, Any], deps: Dict[str, Any]) -> Dict[str, str]:
    """rel_path -> entity_id for trusted read set (related classes + dependency neighbours)."""
    e2p = _entity_id_to_path(entities)
    out: Dict[str, str] = {}
    for rc in task.related_classes:
        eid = rc.get("entity_id")
        if eid and eid in e2p:
            out[e2p[eid]] = eid
    edges = deps.get("edges", [])
    for edge in edges:
        src, tgt = edge.get("source"), edge.get("target")
        other = None
        if src == task.entity_id:
            other = tgt
        elif tgt == task.entity_id:
            other = src
        if other and other in e2p:
            out[e2p[other]] = other
    return out


def _read_snippets(workspace_root: Path, rel_paths: Dict[str, str], max_bytes: int) -> Dict[str, str]:
    snippets: Dict[str, str] = {}
    for rel in rel_paths:
        p = workspace_root / rel
        if p.is_file():
            data = p.read_bytes()
            snippets[rel] = data[:max_bytes].decode("utf-8", errors="replace")
    return snippets


def resolve_client(provider: str, fixture_path: Optional[Path], model_config_path: Optional[Path]) -> Tuple[LLMClient, Dict[str, Any]]:
    if provider == "fake":
        if fixture_path is None or not fixture_path.is_file():
            raise InputError("Fake provider 需要 --fixture 动作序列文件")
        return FakeProvider.from_fixture(fixture_path), {"provider": "fake", "model_id": "fake"}

    # real provider
    cfg = model_config.load_model_config(model_config_path)
    if not model_config.is_configured(cfg):
        raise ModelConfigError("MODEL_CONFIG_REQUIRED：真实模型未配置（provider/model_id 未设置）")
    if not model_config.source_upload_allowed(cfg):
        raise ModelConfigError("SOURCE_UPLOAD_NOT_AUTHORIZED：未获授权把 Java 源码发送到该 Provider")

    from .providers.selected_provider import SelectedProvider
    p = cfg.get("provider", {})
    return SelectedProvider(cfg), {"provider": p.get("kind", "openai_compatible"), "model_id": p.get("model_id")}


def prepare(
    locator_dir: str | Path,
    adapter_dir: str | Path,
    project_dir: str | Path,
    output_dir: str | Path,
    task_id: Optional[str] = None,
    allow_low_confidence: bool = False,
) -> Dict[str, Any]:
    diag = Diagnostics()
    locator_dir, adapter_dir, project_dir, output_dir = Path(locator_dir), Path(adapter_dir), Path(project_dir), Path(output_dir)
    task = task_loader.load_task(locator_dir, task_id, allow_low_confidence, diag)
    target_file = source_resolver.resolve_target_file(project_dir, task, diag)
    entities, deps = _load_adapter_maps(adapter_dir)
    related = _related_paths(task, entities, deps)
    model_cfg = model_config.load_model_config(None)

    report = {
        "schema_version": "2.0",
        "task": {
            "task_id": task.task_id, "entity_id": task.entity_id, "qualified_name": task.qualified_name,
            "relative_file": task.relative_file, "target_file": str(target_file),
            "executable": task.executable, "main_dimension": task.main_dimension,
        },
        "readable_files": sorted(set([task.relative_file] + list(related.keys())) if task.relative_file else list(related.keys())),
        "tool_whitelist": sorted(["inspect_metric_evidence", "read_target_source", "inspect_class_structure", "read_related_source", "inspect_build_metadata"]),
        "model_config": {"provider": "fake_or_unconfigured", "is_configured": model_config.is_configured(model_cfg)},
        "scope_mode": "target_file_only",
    }
    _prepare_output_dir(output_dir)
    _util.write_json(output_dir / "prepare_report.json", report)
    _util.write_json(output_dir / "diagnostics.json", diag.as_dict("success"))
    return report


def execute(
    locator_dir: str | Path,
    adapter_dir: str | Path,
    project_dir: str | Path,
    output_dir: str | Path,
    task_id: Optional[str] = None,
    feedback_path: Optional[str | Path] = None,
    history_dir: Optional[str | Path] = None,
    scope_approval_path: Optional[str | Path] = None,
    model_config_path: Optional[str | Path] = None,
    provider: str = "fake",
    fixture_path: Optional[str | Path] = None,
    allow_low_confidence: bool = False,
) -> ExecuteResult:
    diag = Diagnostics()
    locator_dir, adapter_dir, project_dir, output_dir = Path(locator_dir), Path(adapter_dir), Path(project_dir), Path(output_dir)
    cfg = load_config()

    task = task_loader.load_task(locator_dir, task_id, allow_low_confidence, diag)
    target_file = source_resolver.resolve_target_file(project_dir, task, diag)
    if task.source_sha256 is not None:
        actual = _util.sha256_file(target_file)
        if task.source_sha256 != actual:
            raise ExecutorError(
                f"STALE_LOCATOR_TASK：目标文件 hash 与定位任务不一致（task={task.source_sha256[:12]}… actual={actual[:12]}…），需重跑 Adapter/Locator",
                exit_code=4,
            )

    feedback = None
    if feedback_path is not None:
        feedback = feedback_loader.load_feedback(Path(feedback_path), task, project_dir, diag)
        if feedback.get("decision") != "revise":
            # module-2 must not call the model for non-revise decisions
            return _export_terminal(output_dir, "no_model_call", task, feedback, diag, "decision 非 revise，模块二不调用模型")

    client, model_summary = resolve_client(provider, Path(fixture_path) if fixture_path else None, Path(model_config_path) if model_config_path else None)
    model_cfg = model_config.load_model_config(Path(model_config_path) if model_config_path else None)

    _prepare_output_dir(output_dir)
    workspace_root = workspace.create_isolated_copy(project_dir, output_dir)

    entities, deps = _load_adapter_maps(adapter_dir)
    related = _related_paths(task, entities, deps)

    # scope: default target file only; cross-file only via approval
    target_rel = task.relative_file
    allowed_write_paths = [target_rel] if target_rel else []
    allow_new_files = False
    approval = scope_approval.load_approval(Path(scope_approval_path) if scope_approval_path else None)
    if approval is not None:
        fp = _util.source_tree_fingerprint(project_dir)
        approved, allow_new_files, errs = scope_approval.validate_approval(approval, task.task_id, fp)
        if errs:
            raise ExecutorError("审批无效: " + "; ".join(errs), exit_code=5)
        allowed_write_paths = approved
        _util.write_json(output_dir / "scope_approval.snapshot.json", {"schema_version": "2.0", "approved_paths": approved, "allow_new_files": allow_new_files})

    # readable snippets
    allowed_read = dict(related)
    if target_rel:
        allowed_read[target_rel] = task.entity_id
    allowed_read_paths = {rel: (workspace_root / rel) for rel in allowed_read}
    snippets = _read_snippets(workspace_root, allowed_read, int(cfg["limits"]["max_read_bytes"]))
    constraints = {
        "allowed_write_paths": allowed_write_paths,
        "allow_new_files": allow_new_files,
        "scope_mode": "target_plus_approved_files" if approval else "target_file_only",
        "tools": sorted(["inspect_metric_evidence", "read_target_source", "inspect_class_structure", "read_related_source", "inspect_build_metadata"]),
        "budgets": cfg["limits"],
    }

    state = AgentState(
        task=task, workspace_root=workspace_root, budgets=cfg["limits"],
        allowed_write_paths=allowed_write_paths, allow_new_files=allow_new_files, feedback=feedback,
    )
    state.set_phase("TASK_LOCKED")

    status, state = agent.run_agent(state, client, model_cfg, snippets, snippets, constraints, allowed_read_paths, diag)
    project_fp = _util.source_tree_fingerprint(project_dir)
    adapter_source_fp = _load_adapter_source_fingerprint(adapter_dir)
    return _export(output_dir, status, state, task, feedback, model_summary, constraints, diag, project_fp, adapter_source_fp)


def _export_terminal(output_dir: Path, status: str, task: TaskEvidence, feedback: Dict[str, Any], diag: Diagnostics, reason: str) -> ExecuteResult:
    _prepare_output_dir(output_dir)
    manifest = {"schema_version": "2.0", "module": "refactor_executor", "status": status,
                "task_id": task.task_id, "iteration_mode": "feedback", "reason": reason}
    _util.write_json(output_dir / "manifest.json", manifest)
    _util.write_json(output_dir / "selected_task.json", {"task_id": task.task_id, "raw": task.raw})
    _util.write_json(output_dir / "diagnostics.json", diag.as_dict(status))
    return ExecuteResult(status=status, task_id=task.task_id, output_dir=output_dir,
                         diagnostics_path=output_dir / "diagnostics.json")


def _export(
    output_dir: Path, status: str, state: AgentState, task: TaskEvidence,
    feedback: Optional[Dict[str, Any]], model_summary: Dict[str, Any], constraints: Dict[str, Any], diag: Diagnostics,
    project_fp: Optional[str] = None,
    adapter_source_fp: Optional[str] = None,
) -> ExecuteResult:
    task_doc = {"task_id": task.task_id, "entity_id": task.entity_id, "qualified_name": task.qualified_name,
                "relative_file": task.relative_file, "raw": task.raw}

    _util.write_json(output_dir / "selected_task.json", task_doc)
    _util.write_json(output_dir / "strategy_plan.json", state.plan or {"status": status, "strategy": state.strategy})
    _util.write_json(output_dir / "edit_proposal.json", state.edit_proposal or {"status": "none"})
    _util.write_json(output_dir / "context_manifest.json", {
        "schema_version": "2.0", "read_scope": constraints.get("allowed_write_paths"),
        "tools": constraints.get("tools"), "budgets": constraints.get("budgets"),
        "baseline_target_sha256": state.baseline_hashes.get(task.relative_file) if task.relative_file else None,
        "prompt_excluded_paths": ["gradle.properties", "settings.xml", ".github", "Jenkinsfile", ".gitlab-ci.yml", ".env", "credentials", "*.key", "*.pem", ".git/config"],
        "policy": "workspace_copy != llm_context",
    })

    if feedback is not None:
        _util.write_json(output_dir / "iteration_context.json", {
            "schema_version": "2.0", "feedback_id": feedback.get("feedback_id"),
            "decision": feedback.get("decision"), "next_baseline": feedback.get("next_baseline"),
            "guidance": feedback.get("next_iteration_guidance"),
        })

    # trace
    trace_path = output_dir / "agent_trace.jsonl"
    with open(trace_path, "w", encoding="utf-8") as f:
        for rec in state.trace:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    diff_path = output_dir / "changes.diff"
    diff_path.write_text(state.diff if status == "candidate_ready" else "", encoding="utf-8")

    if status == "needs_scope_approval":
        _util.write_json(output_dir / "scope_request.json", {
            "schema_version": "2.0", "task_id": task.task_id, "request_id": "scope-001",
            "reason": "目标类需要跨文件重构", "requested_paths": constraints.get("allowed_write_paths"),
            "status": "needs_approval",
        })

    if status == "candidate_ready":
        candidate_id = f"candidate-{task.task_id}"
        cand = {
            "schema_version": "2.0", "candidate_id": candidate_id, "status": "candidate_ready",
            "task_id": task.task_id, "parent_candidate_id": None,
            "baseline_source_fingerprint": project_fp,
            "approved_write_scope": state.allowed_write_paths,
            "candidate_dir": "workspace/candidate",
            "changed_files": state.changed_files,
            "strategy": state.strategy,
            "review_status": "reviewed_with_unverified_behavior",
            "validation": {"path_guard": "passed", "base_hash_guard": "passed", "patch_integrity": "passed",
                           "compile": "not_run", "tests": "not_run", "mmi_score": "not_run"},
            "acceptance": "pending_feedback_control",
        }
        _util.write_json(output_dir / "candidate_manifest.json", cand)

    manifest = {
        "schema_version": "2.0", "module": "refactor_executor", "status": status,
        "task_id": task.task_id,
        "iteration_mode": "feedback" if feedback else "initial",
        "source": {
            "adapter_source_fingerprint": adapter_source_fp,
            "baseline_tree_fingerprint": project_fp,
            "baseline_target_file_sha256": state.baseline_hashes.get(task.relative_file) if task.relative_file else None,
        },
        "model": model_summary,
        "feedback_id": (feedback or {}).get("feedback_id"),
        "feedback_type": (feedback or {}).get("feedback_type"),
        "budgets": state.budgets,
        "model_requests": state.model_requests,
        "read_calls": state.read_calls,
        "outputs": {"candidate_manifest": "candidate_manifest.json", "trace": "agent_trace.jsonl",
                    "diff": "changes.diff", "candidate_dir": "workspace/candidate"},
    }
    _util.write_json(output_dir / "manifest.json", manifest)
    _util.write_json(output_dir / "patch_validation.json", {
        "schema_version": "2.0", "status": "passed" if status == "candidate_ready" else status,
        "changed_files": state.changed_files,
    })
    _util.write_json(output_dir / "candidate_review.json", {
        "schema_version": "2.0", "status": status,
        "note": "模型自审仅为未验证意见；compile/tests/mmi_score 由模块三执行",
    })
    _util.write_json(output_dir / "diagnostics.json", diag.as_dict(status))

    return ExecuteResult(
        status=status, task_id=task.task_id, output_dir=output_dir,
        candidate_dir=output_dir / "workspace" / "candidate" if status == "candidate_ready" else None,
        trace_path=trace_path, diff_path=diff_path,
        candidate_manifest_path=output_dir / "candidate_manifest.json" if status == "candidate_ready" else None,
        diagnostics_path=output_dir / "diagnostics.json",
        summary={"model_requests": state.model_requests, "read_calls": state.read_calls,
                 "changed_files": len(state.changed_files), "strategy": state.strategy},
    )


def validate_result(result_dir: str | Path) -> Dict[str, Any]:
    result_dir = Path(result_dir)
    problems: List[str] = []
    manifest = _util.read_json(result_dir / "manifest.json") if (result_dir / "manifest.json").is_file() else {}
    status = manifest.get("status")

    if status == "candidate_ready":
        cm = _util.read_json(result_dir / "candidate_manifest.json")
        for cf in cm.get("changed_files", []):
            p = result_dir / "workspace" / "candidate" / cf["path"]
            if not p.is_file():
                problems.append(f"changed_file 不存在: {cf['path']}")
            elif cf.get("new_sha256") and _util.sha256_file(p) != cf["new_sha256"]:
                problems.append(f"new_sha256 不匹配: {cf['path']}")
        for k in ("compile", "tests", "mmi_score"):
            if cm.get("validation", {}).get(k) != "not_run":
                problems.append(f"validation.{k} 应由模块三填写，模块二不得声明为已执行")
        if cm.get("acceptance") != "pending_feedback_control":
            problems.append("acceptance 应为 pending_feedback_control")
    return {"schema_version": "2.0", "status": status, "valid": not problems, "problems": problems}
