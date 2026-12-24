"""Validate the LLM's structured strategy plan (doc 5.3)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .schemas import ABSTAIN_STRATEGIES, STRATEGIES, Diagnostics, TaskEvidence


def validate_plan(plan: Dict[str, Any], task: TaskEvidence, diag: Diagnostics) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if plan.get("task_id") != task.task_id:
        return None, f"计划 task_id 与锁定任务不一致: {plan.get('task_id')}"
    if plan.get("target_entity_id") != task.entity_id:
        return None, f"计划 target_entity_id 与锁定任务不一致"

    strategy = plan.get("strategy")
    # Model declared "no safe refactor" (or leaked the action-level "no_change"
    # into the strategy field): treat as a clean abstention, not a bad plan.
    if strategy in ABSTAIN_STRATEGIES:
        plan["abstain_reason"] = plan.get("abstain_reason") or f"模型判定无需安全重构（{strategy}）"
        plan["strategy"] = None
        return plan, None
    if strategy not in STRATEGIES:
        return None, f"未注册的重构策略: {strategy!r}"

    # evidence ids must exist in the real upstream metric_evidence
    evidence_ids = plan.get("quality_evidence_ids", [])
    real_ids = {e.get("metric_id") for e in task.metric_evidence}
    for eid in evidence_ids:
        if eid not in real_ids:
            return None, f"引用不存在的 metric_id: {eid!r}"

    steps = plan.get("steps", [])
    if not isinstance(steps, list):
        return None, "steps 必须是列表"

    return plan, None
