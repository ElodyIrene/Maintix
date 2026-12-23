"""Budget-aware context assembly for prompt generation (doc 7)."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from . import advice_kb
from .schemas import TaskEvidence


def build_context(
    task: TaskEvidence,
    feedback: Optional[Dict[str, Any]],
    strategy: Optional[str],
    plan: Optional[Dict[str, Any]],
    source_snippets: Dict[str, str],
    related_snippets: Dict[str, str],
    constraints: Dict[str, Any],
    tool_results: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    ctx: Dict[str, Any] = {
        "task": {
            "task_id": task.task_id,
            "entity_id": task.entity_id,
            "qualified_name": task.qualified_name,
            "relative_file": task.relative_file,
            "main_dimension": task.main_dimension,
            "metric_evidence": task.metric_evidence,
            "explanation": task.explanation,
        },
        # Full per-metric advice block (problem_meaning / cases / checks /
        # pitfalls / risk) looked up from refactoring_advice.json by metric_id.
        "refactoring_guidance": advice_kb.build_refactoring_guidance(task.metric_evidence),
        "strategy": strategy,
        "plan": plan,
        "constraints": constraints,
        "source_snippets": source_snippets,
        "related_snippets": related_snippets,
    }
    if feedback is not None:
        ctx["feedback"] = _feedback_summary(feedback)
    if tool_results:
        ctx["tool_results"] = tool_results
    return ctx


def _feedback_summary(feedback: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "iteration_index": feedback.get("iteration_index"),
        "decision": feedback.get("decision"),
        "quality_feedback": feedback.get("quality_feedback"),
        "behavior_feedback": feedback.get("behavior_feedback"),
        "change_feedback": feedback.get("change_feedback"),
        "next_iteration_guidance": feedback.get("next_iteration_guidance"),
    }
