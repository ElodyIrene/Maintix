"""iteration_feedback.json generation (behavior_repair / quality_reoptimization)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .schemas import BehaviorResult, LineageInfo, QualityComparison


def _base(lineage: LineageInfo, iteration_index: int, feedback_type: str, decision: str) -> Dict[str, Any]:
    return {
        "schema_version": "1.0",
        "feedback_id": f"feedback-{iteration_index:03d}",
        "iteration_index": iteration_index,
        "feedback_type": feedback_type,
        "task_id": lineage.task_id,
        "target_entity_id": lineage.target_entity_id,
        "decision": decision,
    }


def build_behavior_repair_feedback(
    lineage: LineageInfo,
    behavior: BehaviorResult,
    iteration_index: int,
    candidate_id: str,
    next_baseline_source_root: str,
    next_baseline_fingerprint: Optional[str],
) -> Dict[str, Any]:
    fb = _base(lineage, iteration_index, "behavior_repair", "revise")
    fb["previous_candidate_id"] = candidate_id
    fb["next_baseline"] = {
        "source_root": next_baseline_source_root,
        "source_fingerprint": next_baseline_fingerprint,
        "selection_reason": "repair_failed_candidate",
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
    new_task_id: str,
    new_target_entity_id: str,
    accepted_source_root: str,
    accepted_source_fingerprint: Optional[str],
    focus_metric_ids: List[str],
    avoid_patterns: List[str],
) -> Dict[str, Any]:
    fb = _base(lineage, iteration_index, "quality_reoptimization", "revise")
    fb["task_id"] = new_task_id
    fb["target_entity_id"] = new_target_entity_id
    fb["previous_candidate_id"] = previous_candidate_id
    fb["next_baseline"] = {
        "source_root": accepted_source_root,
        "source_fingerprint": accepted_source_fingerprint,
        "selection_reason": "accepted_candidate_then_relocated",
    }
    fb["quality_feedback"] = {
        "mmi_total_before": round(comparison.total_before, 6) if comparison.total_before is not None else None,
        "mmi_total_after": round(comparison.total_after, 6) if comparison.total_after is not None else None,
        "metric_deltas": [
            {"metric_id": m["metric_id"], "score_delta": m["score_delta"]} for m in comparison.metrics
        ],
        "target_progress": comparison.target_progress,
        "regressions": comparison.regressions.get("metric_ids", []),
    }
    fb["behavior_feedback"] = {"compile": "passed", "tests": "passed"}
    fb["change_feedback"] = {
        "previous_strategy": comparison.change_scope.get("strategy"),
        "changed_paths": [],
    }
    fb["next_iteration_guidance"] = {
        "focus_metric_ids": focus_metric_ids,
        "avoid_patterns": avoid_patterns,
        "max_edit_scope": "target_file_only",
    }
    return fb
