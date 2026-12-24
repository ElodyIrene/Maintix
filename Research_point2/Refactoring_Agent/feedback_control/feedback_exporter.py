"""iteration_feedback.json generation (behavior_repair / quality_reoptimization).

v2: quality_reoptimization is emitted not only on acceptance but also on
reject/stall continuation, with ``origin_candidate_decision`` and
``feedback_context`` (after_accept / after_reject / after_stall) so the model
learns from failed attempts. Only ``decision=revise`` triggers a model call.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .schemas import BehaviorResult, LineageInfo, QualityComparison


def _base(lineage: LineageInfo, iteration_index: int, feedback_type: str, decision: str,
          policy_fingerprint: Optional[str] = None) -> Dict[str, Any]:
    fb: Dict[str, Any] = {
        "schema_version": "2.0",
        "feedback_id": f"feedback-{iteration_index:03d}",
        "iteration_index": iteration_index,
        "feedback_type": feedback_type,
        "task_id": lineage.task_id,
        "target_entity_id": lineage.target_entity_id,
        "decision": decision,
    }
    if policy_fingerprint:
        fb["policy_fingerprint"] = policy_fingerprint
    return fb


def _acceptance_path(comparison: QualityComparison) -> Optional[str]:
    if comparison.project_tradeoff.get("qualified"):
        return "project"
    if comparison.target_tradeoff.get("qualified"):
        return "target"
    return None


def _quality_feedback(comparison: QualityComparison, quality_evaluated: bool) -> Optional[Dict[str, Any]]:
    if not quality_evaluated:
        return None
    return {
        "mmi_total_before": round(comparison.total_before, 6) if comparison.total_before is not None else None,
        "mmi_total_after": round(comparison.total_after, 6) if comparison.total_after is not None else None,
        "total_delta": round(comparison.total_delta, 6),
        "metric_deltas": [
            {
                "metric_id": m["metric_id"], "weight": m.get("weight"),
                "normalized_weight": m.get("normalized_weight"), "dimension": m.get("dimension"),
                "score_before": m.get("score_before"), "score_after": m.get("score_after"),
                "score_delta": m.get("score_delta"), "contribution": m.get("contribution"),
            } for m in comparison.metrics
        ],
        "dimension_tradeoffs": comparison.dimension_tradeoffs,
        "project_tradeoff": comparison.project_tradeoff,
        "target_progress": comparison.target_progress,
        "target_tradeoff": comparison.target_tradeoff,
        "regressions": {
            "metric_ids": comparison.regressions.get("metric_ids", []),
            "is_target": False,
        },
        "guard_checks": comparison.guard_checks,
        "change_scope": comparison.change_scope,
        "acceptance_path": _acceptance_path(comparison),
    }


def build_behavior_repair_feedback(
    lineage: LineageInfo,
    behavior: BehaviorResult,
    iteration_index: int,
    candidate_id: str,
    next_baseline_source_root: str,
    next_baseline_fingerprint: Optional[str],
    retained_fingerprint: Optional[str] = None,
    policy_fingerprint: Optional[str] = None,
) -> Dict[str, Any]:
    fb = _base(lineage, iteration_index, "behavior_repair", "revise", policy_fingerprint)
    fb["origin_candidate_id"] = candidate_id
    fb["origin_task_id"] = lineage.task_id
    fb["origin_candidate_decision"] = "behavior_repair"
    fb["feedback_context"] = "after_behavior_repair"
    fb["quality_evaluated"] = False
    fb["reason_codes"] = ["compile_or_test_failed"]
    fb["retained_baseline"] = {"source_fingerprint": retained_fingerprint}
    fb["next_baseline"] = {
        "source_root": next_baseline_source_root,
        "source_fingerprint": next_baseline_fingerprint,
        "selection_reason": "re_edit_retained_baseline",
    }
    fb["behavior_feedback"] = {
        "compile": behavior.compile.get("returncode") == 0 if behavior.compile else None,
        "tests": (behavior.tests or {}).get("returncode") == 0 if behavior.tests else "not_run",
        "failure_summaries": behavior.summaries[:10],
    }
    fb["quality_feedback"] = None
    fb["next_iteration_guidance"] = {
        "focus_metric_ids": [],
        "avoid_patterns": ["修复当前编译/测试错误，不扩大修改范围"],
        "max_edit_scope": "target_file_only",
    }
    return fb


def build_quality_reoptimization_feedback(
    lineage: LineageInfo,
    comparison: QualityComparison,
    behavior: BehaviorResult,
    iteration_index: int,
    previous_candidate_id: str,
    next_task_id: str,
    next_target_entity_id: str,
    next_source_root: str,
    next_source_fingerprint: Optional[str],
    focus_metric_ids: List[str],
    avoid_patterns: List[str],
    origin_candidate_decision: str = "accepted",
    feedback_context: str = "after_accept",
    quality_evaluated: bool = True,
    reason_codes: Optional[List[str]] = None,
    retained_fingerprint: Optional[str] = None,
    policy_fingerprint: Optional[str] = None,
) -> Dict[str, Any]:
    fb = _base(lineage, iteration_index, "quality_reoptimization", "revise", policy_fingerprint)
    fb["task_id"] = next_task_id
    fb["target_entity_id"] = next_target_entity_id
    fb["origin_candidate_id"] = previous_candidate_id
    fb["origin_task_id"] = lineage.task_id
    fb["origin_candidate_decision"] = origin_candidate_decision
    fb["feedback_context"] = feedback_context
    fb["quality_evaluated"] = quality_evaluated
    if reason_codes:
        fb["reason_codes"] = reason_codes
    fb["retained_baseline"] = {"source_fingerprint": retained_fingerprint}
    fb["next_baseline"] = {
        "source_root": next_source_root,
        "source_fingerprint": next_source_fingerprint,
        "selection_reason": {
            "after_accept": "accepted_candidate_then_relocated",
            "after_reject": "rejected_keep_retained_baseline",
            "after_stall": "stalled_keep_retained_baseline",
        }.get(feedback_context, "continue"),
    }
    fb["quality_feedback"] = _quality_feedback(comparison, quality_evaluated)
    fb["behavior_feedback"] = {"compile": "passed", "tests": "passed"}
    fb["change_feedback"] = {
        "previous_strategy": comparison.change_scope.get("strategy"),
        "changed_paths": comparison.change_scope.get("changed_paths", []),
    }
    fb["next_iteration_guidance"] = {
        "focus_metric_ids": focus_metric_ids,
        "avoid_patterns": avoid_patterns,
        "max_edit_scope": "target_file_only",
    }
    return fb
