"""Adaptive session control: state machine + outer loop (doc 11)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import _util
from . import bridges
from . import control_policy
from .config import load_config
from .schemas import SessionState


def advance(
    state: SessionState,
    candidate_decision: str,
    behavior_status: str,
    next_target_available: bool,
    latest_mmi: Optional[float],
    config: Dict[str, Any],
) -> Tuple[str, str]:
    """Apply one evaluated candidate to the session state; return (session_decision, reason).

    Mutates ``state`` counters. Candidate decision may be:
    accepted / rejected / stalled / blocked_environment / behavior_repair.
    """
    bcfg = config["behavior"]
    acfg = config["adaptive_control"]

    if candidate_decision == "blocked_environment":
        state.status = "stopped"
        return "stop_blocked", "environment_blocked"

    if candidate_decision == "behavior_repair":
        state.behavior_repair_count += 1
        if state.behavior_repair_count < int(bcfg["max_behavior_repairs_per_candidate"]):
            return "continue_behavior_repair", "repair_budget_remaining"
        # budget exhausted -> reject this candidate, record one failure on the
        # same task (stagnation + quality iteration each increment exactly once).
        state.stagnation_count += 1
        state.quality_iteration_count += 1
        state.same_task_failure_count += 1
        return "reject_and_continue", "behavior_repair_budget_exhausted"

    # quality-evaluated decisions
    if candidate_decision == "accepted":
        state.quality_iteration_count += 1
        state.stagnation_count = 0
        state.same_task_failure_count = 0
        state.retained_mmi = latest_mmi
        # cumulative gain = current retained total - initial total (NOT a sum of
        # absolute totals, which would double-count).
        if latest_mmi is not None and state.initial_mmi is not None:
            state.cumulative_mmi_gain = latest_mmi - state.initial_mmi
        stop = control_policy.should_stop(state, config, next_target_available, latest_mmi)
        if stop:
            state.status = "stopped"
            return stop
        return "continue_quality_reoptimization", "accepted_candidate"

    if candidate_decision in ("rejected", "stalled"):
        state.stagnation_count += 1
        state.quality_iteration_count += 1
        state.same_task_failure_count += 1
        stop = control_policy.should_stop(state, config, next_target_available, latest_mmi)
        if stop:
            state.status = "stopped"
            return stop
        return "continue_quality_reoptimization", f"candidate_{candidate_decision}"

    state.status = "failed"
    return "failed", f"unknown_candidate_decision_{candidate_decision}"


def _total_score(adapter_dir: Path) -> Optional[float]:
    p = adapter_dir / "mmi_scores.json"
    if not p.is_file():
        return None
    try:
        data = _util.read_json(p)
        ts = data.get("total_score")
        return float(ts) if isinstance(ts, (int, float)) else None
    except Exception:
        return None


def _executor_status(exec_dir: Path) -> str:
    """Read the module-2 executor-run status (candidate_ready / no_safe_candidate / ...)."""
    p = exec_dir / "manifest.json"
    if not p.is_file():
        return "missing"
    try:
        return _util.read_json(p).get("status", "unknown")
    except Exception:
        return "unknown"


def iterate_session(
    project_dir: str,
    param_dir: str,
    session_output: str,
    provider: str = "fake",
    fixture_dir: Optional[str] = None,
    model_config_path: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
    run_adapter_fn: Optional[Callable[..., Any]] = None,
    run_locator_fn: Optional[Callable[..., Any]] = None,
    run_module2_fn: Optional[Callable[..., Any]] = None,
    evaluate_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Full adaptive session loop (P1): bootstrap -> module2 -> evaluate -> advance.

    Bridges and ``evaluate_candidate`` are injectable so Mock tests can replace
    subprocess / LLM / compile steps with fixtures; by default the real bridges
    are used (``run_module2`` requires a configured module2 provider).
    """
    cfg = config or load_config()
    project_dir = Path(project_dir)
    param_dir = Path(param_dir)
    session_dir = Path(session_output)
    session_dir.mkdir(parents=True, exist_ok=True)

    run_adapter = run_adapter_fn or bridges.run_adapter
    run_locator = run_locator_fn or bridges.run_locator
    run_module2 = run_module2_fn or bridges.run_module2
    if evaluate_fn is None:
        from .feedback_controller import evaluate_candidate
        evaluate_fn = evaluate_candidate

    state = SessionState(session_id=f"session-{int(time.time())}")
    max_iter = int(cfg["adaptive_control"]["max_quality_iterations"])

    # bootstrap: Agent_Adapter source -> Locator on the baseline project
    adapter_dir = session_dir / "iteration-000" / "adapter"
    locator_dir = session_dir / "iteration-000" / "locator"
    run_adapter(project_dir, param_dir, adapter_dir)
    run_locator(adapter_dir, locator_dir)
    state.initial_mmi = _total_score(adapter_dir)
    state.retained_mmi = state.initial_mmi

    cur_project = project_dir
    cur_adapter = adapter_dir
    cur_locator = locator_dir
    feedback_path: Optional[Path] = None
    history: List[Dict[str, Any]] = []

    while state.status == "running" and state.quality_iteration_count < max_iter:
        idx = state.iteration_index
        iter_dir = session_dir / f"iteration-{idx:03d}"
        exec_dir = iter_dir / "executor"
        eval_dir = iter_dir / "feedback"

        fixture_path = Path(fixture_dir) / "agent_actions.json" if (provider == "fake" and fixture_dir) else None

        run_module2(
            cur_locator, cur_adapter, cur_project, exec_dir,
            provider=provider, fixture_path=fixture_path, feedback_path=feedback_path,
            model_config_path=Path(model_config_path) if model_config_path else None,
        )

        exec_status = _executor_status(exec_dir)
        if exec_status == "candidate_ready":
            result = evaluate_fn(
                exec_dir, cur_adapter, cur_locator, param_dir, eval_dir,
                accepted_baseline=state.accepted_baseline, iteration_index=idx, config=cfg,
                retained_source_root=cur_project,
            )
            candidate_decision = result.candidate_decision
            state.current_task_id = result.summary.get("task_id") if isinstance(result.summary, dict) else None
            next_target_available = result.session_decision != "stop_no_targets"
            latest_mmi = _total_score(eval_dir / "candidate_adapter")
            feedback = result.iteration_feedback_path
            decision_reason = None
        else:
            # module2 produced no candidate (no_safe_candidate / no_change /
            # budget_exhausted / needs_scope_approval / failed): nothing to
            # evaluate — treat as stagnation so the session stays bounded.
            candidate_decision = "stalled"
            next_target_available = True
            latest_mmi = None
            feedback = None
            decision_reason = f"executor_{exec_status}"

        session_decision, reason = advance(state, candidate_decision, "", next_target_available, latest_mmi, cfg)

        history.append({
            "iteration_index": idx,
            "candidate_decision": candidate_decision,
            "session_decision": session_decision,
            "reason": decision_reason or reason,
            "feedback_dir": str(eval_dir),
        })

        if session_decision.startswith("stop") or session_decision == "failed":
            break

        if session_decision == "continue_behavior_repair":
            # same candidate, behavior_repair feedback (locked task)
            feedback_path = feedback
            state.iteration_index += 1
            continue

        # move to the next quality iteration / next candidate
        state.behavior_repair_count = 0
        if candidate_decision == "accepted":
            cur_project = exec_dir / "workspace" / "candidate"
            cur_adapter = eval_dir / "candidate_adapter"
            cur_locator = eval_dir / "next_locator"
            feedback_path = feedback
        elif candidate_decision in ("rejected", "stalled"):
            # keep the retained baseline, but forward the after_reject /
            # after_stall quality feedback so the model learns from the attempt.
            feedback_path = feedback
        else:
            # executor-level stall (no candidate) or exhausted behavior repair
            # carries no usable feedback.
            feedback_path = None
        state.iteration_index += 1

    if state.status == "running":
        state.status = "stopped"

    manifest = {
        "schema_version": "1.0",
        "session_id": state.session_id,
        "status": state.status,
        "iterations": len(history),
        "quality_iteration_count": state.quality_iteration_count,
        "stagnation_count": state.stagnation_count,
        "same_task_failure_count": state.same_task_failure_count,
        "behavior_repair_count": state.behavior_repair_count,
        "initial_mmi": state.initial_mmi,
        "retained_mmi": state.retained_mmi,
        "cumulative_mmi_gain": state.cumulative_mmi_gain,
        "history": history,
    }
    _util.write_json(session_dir / "session_manifest.json", manifest)
    return manifest
