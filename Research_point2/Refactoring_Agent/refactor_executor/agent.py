"""Bounded autonomous agent loop (doc 12): plan -> tool calls -> edit -> review."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import _util
from . import candidate_reviewer
from . import context_builder
from . import patch_applier
from . import patch_guard
from . import prompt_builder
from . import response_parser
from . import strategy_planner
from . import tools
from .agent_state import AgentState
from .providers.base import LLMClient
from .schemas import Diagnostics, READ_ONLY_TOOLS, TaskEvidence


def _refresh_after_edit(state: AgentState) -> None:
    """Re-read changed files so a revise_locally action sees the current sha256/content.

    After the first edit is applied the file hash changes; the model's next
    (revision) edit must use the *current* base_sha256, so inject fresh tool
    results instead of the stale pre-edit read.
    """
    max_bytes = int(state.budgets.get("max_read_bytes", 200000))
    for cf in state.changed_files:
        rel = cf.get("path")
        if not rel:
            continue
        p = state.workspace_root / rel
        if p.is_file():
            state.last_tool_results.append({
                "tool": "read_target_source",
                "status": "ok",
                "relative_path": rel,
                "content": p.read_bytes()[:max_bytes].decode("utf-8", errors="replace"),
                "source_sha256": _util.sha256_file(p),
                "note": "候选已应用；这是当前文件内容与哈希（revise 用）",
            })


def run_agent(
    state: AgentState,
    client: LLMClient,
    model_cfg: Dict[str, Any],
    source_snippets: Dict[str, str],
    related_snippets: Dict[str, str],
    constraints: Dict[str, Any],
    allowed_read_paths: Dict[str, Path],
    diag: Diagnostics,
) -> Tuple[str, AgentState]:
    task = state.task
    feedback_mode = state.feedback is not None
    gen_cfg = dict(model_cfg.get("generation", {}))
    registry = tools.ToolRegistry(task, state.workspace_root, allowed_read_paths, state.budgets, diag)

    # baseline hashes + contents for allowed write files
    for rel in state.allowed_write_paths:
        p = state.workspace_root / rel
        if p.is_file():
            state.baseline_hashes[rel] = _util.sha256_file(p)
            state.baseline_contents[rel] = p.read_text(encoding="utf-8")

    base_ctx = context_builder.build_context(task, state.feedback, None, None, source_snippets, related_snippets, constraints)

    # ---- plan (model request) ----
    plan, err = _generate_plan(client, state, base_ctx, feedback_mode, gen_cfg, diag)
    if err:
        return "failed", state
    if plan.get("abstain_reason"):
        state.set_phase("NO_CHANGE")
        state.record("NO_CHANGE", reason=plan["abstain_reason"])
        return "no_change", state
    if plan.get("requires_scope_approval") and not _approved_for_plan(plan, state):
        state.set_phase("NEEDS_SCOPE_APPROVAL")
        state.record("NEEDS_SCOPE_APPROVAL", plan=plan)
        return "needs_scope_approval", state

    # ---- bounded action loop: read-only tools then propose edit ----
    applied = False
    while state.can_act() and state.can_model_request():
        action_ctx = context_builder.build_context(
            task, state.feedback, state.strategy, state.plan,
            source_snippets, related_snippets, constraints,
            tool_results=state.last_tool_results or None,
        )
        messages = prompt_builder.build_action_messages(action_ctx, feedback_mode)
        resp = client.generate(messages, generation_config={**gen_cfg, "role": "action"})
        state.model_requests += 1
        action, aerr = response_parser.parse_action(resp.text)
        if aerr:
            state.record("ACTION_PARSE_ERROR", error=aerr)
            continue
        state.record("ACTION", action=action)
        kind = action.get("kind")

        if kind == "tool_call":
            tool = action.get("tool")
            if tool not in READ_ONLY_TOOLS:
                state.last_tool_results.append({"tool": tool, "status": "tool_error", "error": "未注册工具"})
                state.record("TOOL_REJECTED", tool=tool)
                continue
            result = registry.execute(tool, action.get("arguments", {}) or {})
            state.read_calls = registry.read_calls
            state.last_tool_results.append(result)
            state.record("TOOL_RESULT", tool=tool, status=result.get("status"))
            continue

        if kind == "propose_code_edit":
            proposal = action.get("arguments", {}) or {}
            ok, changed, diff = _apply_proposal(state, proposal, diag)
            if not ok:
                return "failed", state
            applied = True
            state.set_phase("CANDIDATE_APPLIED")
            state.record("CANDIDATE_APPLIED", changed_files=changed)
            _refresh_after_edit(state)
            break

        if kind == "request_scope_extension":
            state.set_phase("NEEDS_SCOPE_APPROVAL")
            state.record("NEEDS_SCOPE_APPROVAL", scope_request=action.get("arguments", {}))
            return "needs_scope_approval", state

        if kind == "finish_candidate":
            break

        if kind == "no_change":
            state.set_phase("NO_CHANGE")
            state.record("NO_CHANGE", reason=action.get("arguments", {}).get("reason"))
            return "no_change", state

        state.record("UNKNOWN_ACTION", kind=kind)

    if not applied:
        state.set_phase("NO_CHANGE" if state.model_requests < int(state.budgets.get("max_model_requests", 5)) else "BUDGET_EXHAUSTED")
        state.record("NO_CHANGE", reason="未产生任何编辑")
        return state.phase.lower(), state

    # ---- review (deterministic + bounded LLM, at most 1 local revision) ----
    review = _review(state, client, base_ctx, gen_cfg)
    rec = review["llm"]["recommendation"]

    if rec == "revise_locally" and state.can_local_revise() and state.can_model_request():
        state.local_revisions += 1
        rev_ctx = context_builder.build_context(
            task, state.feedback, state.strategy, state.plan,
            source_snippets, related_snippets, constraints,
            tool_results=state.last_tool_results or None,
        )
        messages = prompt_builder.build_action_messages(rev_ctx, feedback_mode)
        resp = client.generate(messages, generation_config={**gen_cfg, "role": "action"})
        state.model_requests += 1
        action, aerr = response_parser.parse_action(resp.text)
        if aerr is None and action.get("kind") == "propose_code_edit":
            ok, _, _ = _apply_proposal(state, action.get("arguments", {}) or {}, diag)
            if ok:
                review = _review(state, client, base_ctx, gen_cfg)
                rec = review["llm"]["recommendation"]
            else:
                return "failed", state

    if rec == "finish":
        state.candidate_ready = True
        state.set_phase("CANDIDATE_READY")
        state.record("CANDIDATE_READY")
        return "candidate_ready", state
    state.set_phase("NO_CHANGE")
    state.record("NO_SAFE_CANDIDATE", recommendation=rec)
    return "no_safe_candidate", state


def _generate_plan(client, state, base_ctx, feedback_mode, gen_cfg, diag) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    messages = prompt_builder.build_plan_messages(base_ctx, feedback_mode)
    resp = client.generate(messages, generation_config={**gen_cfg, "role": "plan"})
    state.model_requests += 1
    plan, err = response_parser.parse_plan(resp.text)
    if err:
        state.record("PLAN_PARSE_ERROR", error=err)
        return None, err
    plan, verr = strategy_planner.validate_plan(plan, state.task, diag)
    if verr:
        state.record("PLAN_INVALID", error=verr)
        return None, verr
    state.plan = plan
    state.strategy = plan["strategy"]
    state.set_phase("PLAN_READY")
    state.record("PLAN_READY", strategy=plan["strategy"], quality_evidence_ids=plan.get("quality_evidence_ids"))
    return plan, None


def _approved_for_plan(plan: Dict[str, Any], state: AgentState) -> bool:
    # approved if all requested write paths are within allowed_write_paths
    requested = plan.get("requested_write_paths", [])
    if not requested:
        return True
    allowed = set(state.allowed_write_paths)
    return all(p in allowed for p in requested)


def _apply_proposal(state: AgentState, proposal: Dict[str, Any], diag: Diagnostics) -> Tuple[bool, List[Dict[str, Any]], str]:
    validated, errs = patch_guard.validate_edit_proposal(
        proposal, state.workspace_root, state.allowed_write_paths, state.allow_new_files
    )
    if errs:
        state.record("PATCH_REJECTED", errors=errs)
        diag.error("PATCH_REJECTED", "补丁校验失败", errors=errs)
        return False, [], ""
    changed, diff = patch_applier.apply_edits_transactional(validated, state.workspace_root)
    state.changed_files = changed
    state.diff = diff
    state.edit_proposal = proposal
    return True, changed, diff


def _review(state: AgentState, client: LLMClient, base_ctx: Dict[str, Any], gen_cfg: Dict[str, Any]) -> Dict[str, Any]:
    det = candidate_reviewer.deterministic_review(state.changed_files, state.workspace_root, state.baseline_contents)
    llm = candidate_reviewer.llm_review(client, state.diff, base_ctx, gen_cfg)
    state.model_requests += 1
    state.set_phase("REVIEWED")
    state.record("REVIEWED", recommendation=llm["recommendation"], public_api_changed=det["deterministic"]["public_api_changed"])
    return {"deterministic": det, "llm": llm}
