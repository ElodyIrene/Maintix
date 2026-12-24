"""Deterministic candidate + session control policy (weighted tradeoff, v2).

Decision semantics per ``Module3_反馈机制约束说明_修订版_v2.md`` §7:

* ``target_reversed`` is a diagnostic only; it no longer rejects on its own.
* A candidate is accepted on a *project* path (weighted project benefit
  U_P = B_P - λ·L_P clears a minimum utility and the real total score rises)
  or a *target* path (bounded local progress U_T clears its minimum while the
  project tradeoff stays safe).
* Serious degradation still rejects via guard limits (total score, normalized
  project loss, single metric score drop, single target bounded regression,
  change scope).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .schemas import QualityComparison, SessionState


def decide_quality_candidate(comparison: QualityComparison, config: Dict[str, Any]) -> Tuple[str, List[str]]:
    q = config["quality"]
    cs = config["change_scope"]
    eps = float(q["epsilon_score"])
    eps_u = float(q.get("epsilon_utility", 1e-9))
    lam = float(q.get("loss_penalty", 2.0))
    min_proj = float(q.get("min_project_utility", 0.0001))
    min_tgt = float(q.get("min_target_utility", 0.001))

    pt = comparison.project_tradeoff or {}
    tt = comparison.target_tradeoff or {}
    B_P = float(pt.get("benefit", 0.0))
    L_P = float(pt.get("loss", 0.0))
    max_metric_drop = float(pt.get("max_metric_drop", 0.0))
    U_P = B_P - lam * L_P
    B_T = float(tt.get("benefit", 0.0))
    L_T = float(tt.get("loss", 0.0))
    U_T = B_T - lam * L_T
    local_available = tt.get("status") == "available"
    max_target_reg = float(tt.get("max_regression", 0.0))

    scope_over = (
        comparison.change_scope["changed_files"] > int(cs["max_changed_files"])
        or comparison.change_scope["churn"] > int(cs["max_churn_lines"])
    )
    no_source_change = (
        comparison.change_scope.get("changed_files", 0) == 0
        and comparison.change_scope.get("churn", 0) == 0
    )
    total_degraded = comparison.total_delta < -max(float(q["max_total_score_drop"]), eps)
    loss_over = L_P > float(q["max_weighted_regression"]) + eps_u
    single_drop_over = max_metric_drop > float(q["max_single_metric_drop"]) + eps
    target_reg_over = local_available and max_target_reg > float(q["max_single_target_regression"]) + eps_u

    project_qualified = comparison.total_delta > eps and U_P > min_proj + eps_u
    # target path must not paper over already-visible project degradation:
    project_tradeoff_safe = (L_P <= eps_u) or (U_P > eps_u)
    target_qualified = local_available and (U_T > min_tgt + eps_u) and project_tradeoff_safe

    # Annotate the comparison in place so the feedback exporter can record
    # tradeoffs, guard checks and the acceptance path without re-deriving them.
    comparison.project_tradeoff.update({
        "loss_penalty": lam, "utility": U_P, "min_utility": min_proj, "qualified": project_qualified,
    })
    comparison.target_tradeoff.update({
        "loss_penalty": lam, "utility": U_T, "min_utility": min_tgt, "qualified": target_qualified,
    })
    comparison.guard_checks = [
        {"id": "total_score_drop", "value": comparison.total_delta,
         "limit": float(q["max_total_score_drop"]), "scale": "score", "exceeded": total_degraded},
        {"id": "project_loss", "value": L_P,
         "limit": float(q["max_weighted_regression"]), "scale": "normalized_contribution", "exceeded": loss_over},
        {"id": "single_metric_drop", "value": max_metric_drop,
         "limit": float(q["max_single_metric_drop"]), "scale": "score_points", "exceeded": single_drop_over},
        {"id": "single_target_regression", "value": max_target_reg,
         "limit": float(q["max_single_target_regression"]), "scale": "bounded_progress", "exceeded": target_reg_over},
    ]

    # 1. No source change: a real score change without a source change is a
    #    consistency problem, not an improvement.
    if no_source_change:
        if comparison.total_delta > eps or comparison.total_delta < -eps:
            return "rejected", ["score_changed_without_source_change"]
        return "stalled", ["no_source_change"]

    # 2. Scope + degradation guards → reject (collect every violated reason).
    reasons: List[str] = []
    if scope_over:
        reasons.append("change_scope_over_budget")
    if total_degraded:
        reasons.append("total_score_degraded")
    if loss_over:
        reasons.append("project_loss_over_limit")
    if single_drop_over:
        reasons.append("single_metric_drop_over_limit")
    if target_reg_over:
        reasons.append("single_target_regression_over_limit")
    if reasons:
        return "rejected", reasons

    # 3. Either path qualifies → accept.
    if project_qualified or target_qualified:
        return "accepted", ["project_qualified"] if project_qualified else ["target_qualified"]

    # 4. No path passed but material loss exists → rejected (insufficient
    #    compensation / below minimum effective utility).
    material_loss = L_P > eps_u or (local_available and L_T > eps_u)
    if material_loss:
        return "rejected", ["insufficient_compensation"]

    # 5. Otherwise stalled.
    stall_reasons: List[str] = []
    if not local_available:
        stall_reasons.append("local_comparison_unavailable")
    stall_reasons.append("below_min_utility")
    return "stalled", stall_reasons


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
    if state.same_task_failure_count >= int(ac["max_same_task_failures"]):
        return "stop_same_task_failures", "same_task_failures_reached"
    if state.quality_iteration_count >= int(ac["max_quality_iterations"]):
        return "stop_iteration_limit", "iteration_limit_reached"
    target = ac.get("target_mmi_score")
    if target is not None and latest_mmi is not None and latest_mmi >= float(target):
        return "stop_target_reached", "target_mmi_reached"
    return None
