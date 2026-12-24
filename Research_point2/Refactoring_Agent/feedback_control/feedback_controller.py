"""Single-candidate evaluation flow (P0): lineage -> behavior gate -> quality -> decision."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from . import _util
from . import behavior_validator
from . import control_policy
from . import feedback_exporter
from . import lineage
from . import quality_analyzer
from . import quality_comparator
from .baseline_manager import BaselineManager
from .config import load_build_config, load_config
from .command_runner import CommandRunner
from .errors import LineageError
from .schemas import (
    BehaviorResult,
    CandidateDecision,
    Diagnostics,
    FeedbackResult,
    QualityComparison,
)

_OWNED = [
    "manifest.json", "lineage.json", "behavior_result.json", "quality_comparison.json",
    "control_decision.json", "iteration_feedback.json", "diagnostics.json",
]


def _prepare_output(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in _OWNED:
        p = output_dir / name
        if p.is_file():
            p.unlink()


def _read_relocated_task(next_locator_dir: Path) -> Dict[str, Any]:
    """Return the new Top-1 task produced by re-locating on the accepted baseline."""
    tasks_doc = _util.read_json(next_locator_dir / "refactoring_tasks.json")
    tasks = tasks_doc.get("tasks", [])
    if not tasks:
        return {"status": "no_eligible_targets", "task_id": None, "target_entity_id": None}
    top = tasks[0]
    return {
        "status": "ok",
        "task_id": top.get("task_id"),
        "target_entity_id": (top.get("target") or {}).get("entity_id"),
    }


def _relocate(candidate_adapter: Path, next_locator_dir: Path) -> Dict[str, Any]:
    """Run the Locator on the accepted candidate adapter; return the new Top-1 task."""
    from .bridges import run_locator
    run_locator(candidate_adapter, next_locator_dir)
    return _read_relocated_task(next_locator_dir)


def evaluate_candidate(
    executor_run: str | Path,
    baseline_adapter: str | Path,
    baseline_locator: str | Path,
    param_dir: str | Path,
    output_dir: str | Path,
    build_config_path: Optional[str | Path] = None,
    command_runner: Optional[CommandRunner] = None,
    candidate_adapter_dir: Optional[str | Path] = None,
    accepted_baseline: Optional[Dict[str, Any]] = None,
    iteration_index: int = 0,
    config: Optional[Dict[str, Any]] = None,
    retained_source_root: Optional[str | Path] = None,
) -> FeedbackResult:
    cfg = config or load_config()
    diag = Diagnostics()
    executor_run, baseline_adapter, baseline_locator, param_dir, output_dir = (
        Path(executor_run), Path(baseline_adapter), Path(baseline_locator), Path(param_dir), Path(output_dir),
    )
    _prepare_output(output_dir)

    pol_fp = _util.policy_fingerprint(cfg)
    info = lineage.validate_lineage(executor_run, baseline_adapter, baseline_locator, param_dir, diag)
    candidate_manifest = _util.read_json(executor_run / "candidate_manifest.json")
    candidate_workspace = executor_run / "workspace" / "candidate"
    retained_root = str(retained_source_root) if retained_source_root else str(candidate_workspace)

    # select task from baseline locator
    locator_tasks = _util.read_json(baseline_locator / "refactoring_tasks.json")
    task = next(t for t in locator_tasks["tasks"] if t.get("task_id") == info.task_id)
    focus_metric_ids = [e.get("metric_id") for e in task.get("metric_evidence", []) if e.get("metric_id")]

    # ---- behavior gate ----
    build_cfg = load_build_config(Path(build_config_path) if build_config_path else None)
    behavior = behavior_validator.run_behavior(candidate_workspace, build_cfg, cfg, command_runner, diag)

    # write raw behavior result
    _util.write_json(output_dir / "behavior_result.json", {
        "schema_version": "1.0", "status": behavior.status,
        "compile": behavior.compile, "tests": behavior.tests,
        "summaries": behavior.summaries, "confidence": behavior.confidence,
    })
    _util.write_json(output_dir / "lineage.json", {
        "schema_version": "1.0", "task_id": info.task_id, "candidate_id": info.candidate_id,
        "adapter_source_fingerprint": info.adapter_source_fingerprint,
        "parameter_fingerprint": info.parameter_fingerprint,
        "target_entity_id": info.target_entity_id, "target_source_sha256": info.target_source_sha256,
        "baseline_source_fingerprint": info.baseline_source_fingerprint,
    })

    # ---- environment blocked ----
    if behavior.status == "blocked_environment":
        decision = CandidateDecision("blocked_environment", ["environment_blocked"], "stop_blocked", "environment_blocked")
        return _finish(output_dir, decision, info, behavior, None, diag, None, iteration_index, accepted_baseline, task, cfg, pol_fp)

    # ---- candidate behavior failure -> behavior_repair ----
    if behavior.status == "failed_candidate":
        retained_fp = _util.source_tree_fingerprint(Path(retained_root))
        fb = feedback_exporter.build_behavior_repair_feedback(
            info, behavior, iteration_index, info.candidate_id,
            retained_root, retained_fp,
            retained_fingerprint=retained_fp, policy_fingerprint=pol_fp,
        )
        decision = CandidateDecision("behavior_repair", ["compile_or_test_failed"], "continue_behavior_repair", "behavior_failed")
        return _finish(output_dir, decision, info, behavior, None, diag, fb, iteration_index, accepted_baseline, task, cfg, pol_fp)

    # ---- behavior passed -> frozen MMI+ re-analysis + comparison ----
    cand_adapter = Path(candidate_adapter_dir) if candidate_adapter_dir else quality_analyzer.analyze_candidate(
        candidate_workspace, param_dir, output_dir / "candidate_adapter", diag
    )
    # parameter fingerprint consistency
    cand_mmi_cfg = _util.read_json(cand_adapter / "mmi_config.snapshot.json")
    if cand_mmi_cfg.get("parameter_fingerprint") != info.parameter_fingerprint:
        from .errors import ParameterMismatchError
        raise ParameterMismatchError("candidate adapter parameter_fingerprint 与 baseline 不一致")

    comparison = quality_comparator.compare_quality(baseline_adapter, cand_adapter, baseline_locator, task, executor_run, diag)
    cd, reasons = control_policy.decide_quality_candidate(comparison, cfg)  # annotates comparison in place
    _util.write_json(output_dir / "quality_comparison.json", _comparison_doc(comparison))

    # P0 single-candidate path: session-level stop conditions (stagnation /
    # iteration limit) are applied by session_controller.advance() in the P1
    # loop; here we only reflect the immediate consequence of this candidate.
    session_decision = "continue_quality_reoptimization"
    decision = CandidateDecision(cd, reasons, session_decision, "; ".join(reasons))

    # baseline selection: only 'accepted' promotes; otherwise retain unchanged.
    bm = BaselineManager(accepted_baseline)
    new_baseline = bm.select({
        "candidate_id": info.candidate_id,
        "source_fingerprint": _util.read_json(cand_adapter / "manifest.json").get("project", {}).get("source_fingerprint"),
        "mmi_before": comparison.total_before,
        "mmi_after": comparison.total_after,
    }, cd, iteration_index) if cd == "accepted" else accepted_baseline

    fb = None
    if cd == "accepted":
        reloc = _relocate(cand_adapter, output_dir / "next_locator")
        if reloc["status"] == "no_eligible_targets":
            decision = CandidateDecision(cd, reasons, "stop_no_targets", "no_eligible_targets_after_relocate")
        else:
            accepted_fp = _util.source_tree_fingerprint(candidate_workspace)
            fb = feedback_exporter.build_quality_reoptimization_feedback(
                info, comparison, behavior, iteration_index, info.candidate_id,
                reloc["task_id"], reloc["target_entity_id"], str(candidate_workspace),
                accepted_fp, focus_metric_ids, [],
                origin_candidate_decision="accepted", feedback_context="after_accept",
                retained_fingerprint=accepted_fp, policy_fingerprint=pol_fp,
            )
    elif cd in ("rejected", "stalled"):
        # Emit after_reject / after_stall quality feedback bound to the SAME
        # task on the RETAINED baseline so the model can learn from the attempt.
        retained_fp = _util.source_tree_fingerprint(Path(retained_root))
        fb = feedback_exporter.build_quality_reoptimization_feedback(
            info, comparison, behavior, iteration_index, info.candidate_id,
            info.task_id, info.target_entity_id, retained_root, retained_fp,
            focus_metric_ids,
            ["避免重复上一轮被拒绝的修改策略"] if cd == "rejected" else ["避免无实质进展的修改"],
            origin_candidate_decision=cd,
            feedback_context="after_reject" if cd == "rejected" else "after_stall",
            reason_codes=reasons,
            retained_fingerprint=retained_fp, policy_fingerprint=pol_fp,
        )

    return _finish(output_dir, decision, info, behavior, comparison, diag, fb, iteration_index, accepted_baseline, task, cfg, pol_fp)


def _comparison_doc(c: QualityComparison) -> Dict[str, Any]:
    return {
        "schema_version": "2.0", "total_delta": c.total_delta, "metrics": c.metrics,
        "target_progress": c.target_progress, "regressions": c.regressions,
        "dimensions": c.dimensions, "change_scope": c.change_scope,
        "dimension_tradeoffs": c.dimension_tradeoffs, "project_tradeoff": c.project_tradeoff,
        "target_tradeoff": c.target_tradeoff, "guard_checks": c.guard_checks,
    }


def _finish(
    output_dir: Path, decision: CandidateDecision, info, behavior: BehaviorResult,
    comparison: Optional[QualityComparison], diag: Diagnostics, feedback: Optional[Dict[str, Any]],
    iteration_index: int, accepted_baseline: Optional[Dict[str, Any]], task: Dict[str, Any], cfg: Dict[str, Any],
    policy_fingerprint: Optional[str] = None,
) -> FeedbackResult:
    _util.write_json(output_dir / "control_decision.json", {
        "schema_version": "2.0", "candidate_id": info.candidate_id,
        "candidate_decision": decision.candidate_decision, "candidate_reasons": decision.reasons,
        "session_decision": decision.session_decision, "session_reason": decision.session_reason,
        "next_baseline": {"type": "candidate" if decision.candidate_decision == "accepted" else "unchanged"},
        "policy_fingerprint": policy_fingerprint,
        "counters": {"behavior_repairs": 0, "quality_iterations": iteration_index, "stagnation": 0},
    })
    fb_path = None
    if feedback is not None:
        _util.write_json(output_dir / "iteration_feedback.json", feedback)
        fb_path = output_dir / "iteration_feedback.json"
    manifest = {
        "schema_version": "2.0", "module": "feedback_control", "status": decision.candidate_decision,
        "task_id": info.task_id, "candidate_id": info.candidate_id, "iteration_index": iteration_index,
        "parameter_fingerprint": info.parameter_fingerprint,
        "policy_fingerprint": policy_fingerprint,
        "candidate_decision": decision.candidate_decision, "session_decision": decision.session_decision,
    }
    _util.write_json(output_dir / "manifest.json", manifest)
    _util.write_json(output_dir / "diagnostics.json", diag.as_dict(decision.candidate_decision))
    return FeedbackResult(
        status=decision.candidate_decision, candidate_decision=decision.candidate_decision,
        session_decision=decision.session_decision, output_dir=output_dir,
        iteration_feedback_path=fb_path, diagnostics_path=output_dir / "diagnostics.json",
        summary={"task_id": info.task_id, "candidate_id": info.candidate_id, "reasons": decision.reasons},
    )
