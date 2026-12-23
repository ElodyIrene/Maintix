"""Deterministic candidate + session control policy (doc 9 / 11)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .schemas import QualityComparison, SessionState


def decide_quality_candidate(comparison: QualityComparison, config: Dict[str, Any]) -> Tuple[str, List[str]]:
    q = config["quality"]
    cs = config["change_scope"]
    eps = float(q["epsilon_score"])
    eps_t = float(q["epsilon_target_progress"])

    tp = [t["progress"] for t in comparison.target_progress]
    project_improved = comparison.total_delta > eps
    target_improved = bool(tp) and any(p > eps_t for p in tp) and not any(p < -eps_t for p in tp)
    target_reversed = any(p < -eps_t for p in tp)
    # Material degradation must exceed the epsilon tolerance (consistent with
    # project_improved); a tiny negative ΔS within eps alongside target progress
    # must not be rejected as "degraded".
    degradation_tol = max(float(q["max_total_score_drop"]), eps)
    overall_degraded = comparison.total_delta < -degradation_tol
    regression_over = (
        comparison.regressions["weighted_regression"] > float(q["max_weighted_regression"])
        or comparison.regressions["max_score_drop"] > float(q["max_single_metric_drop"])
    )
    scope_over = (
        comparison.change_scope["changed_files"] > int(cs["max_changed_files"])
        or comparison.change_scope["churn"] > int(cs["max_churn_lines"])
    )

    reasons: List[str] = []
    if overall_degraded:
        reasons.append("total_score_materially_degraded")
    if target_reversed:
        reasons.append("target_reversed")
    if regression_over:
        reasons.append("regression_over_tolerance")
    if scope_over:
        reasons.append("change_scope_over_budget")
    if reasons:
        return "rejected", reasons

    if project_improved or target_improved:
        return "accepted", ["project_improved"] if project_improved else ["target_entity_progress"]

    return "stalled", ["no_material_change"]


def should_stop(
    state: SessionState,
    config: Dict[str, Any],
    next_target_available: bool,
    latest_mmi: Optional[float] = None,
) -> Optional[Tuple[str, str]]:
    ac = config["adaptive_control"]
    if not next_target_available and state.current_task_id is not None:
        return "stop_no_targets", "no_eligible_targets"
    if state.stagnation_count >= int(ac["stagnation_patience"]):
        return "stop_stagnation", "stagnation_patience_reached"
    if state.quality_iteration_count >= int(ac["max_quality_iterations"]):
        return "stop_iteration_limit", "iteration_limit_reached"
    target = ac.get("target_mmi_score")
    if target is not None and latest_mmi is not None and latest_mmi >= float(target):
        return "stop_target_reached", "target_mmi_reached"
    return None
