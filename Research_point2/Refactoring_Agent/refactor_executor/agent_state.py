"""Agent state machine, budgets and decision trace (doc 12)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .schemas import TaskEvidence

PHASES = [
    "CREATED", "INPUT_VALIDATED", "TASK_LOCKED", "CONTEXT_READY", "PLAN_READY",
    "INSPECTION_IN_PROGRESS", "EDIT_PROPOSED", "PATCH_VALIDATED", "CANDIDATE_APPLIED",
    "REVIEWED", "CANDIDATE_READY", "NO_CHANGE", "NEEDS_SCOPE_APPROVAL", "FAILED",
    "BUDGET_EXHAUSTED",
]


@dataclass
class AgentState:
    task: TaskEvidence
    workspace_root: Path
    budgets: Dict[str, Any]
    allowed_write_paths: List[str] = field(default_factory=list)
    allow_new_files: bool = False
    feedback: Optional[Dict[str, Any]] = None
    baseline_hashes: Dict[str, str] = field(default_factory=dict)  # rel_path -> sha256
    baseline_contents: Dict[str, str] = field(default_factory=dict)  # rel_path -> content (pre-edit)

    phase: str = "CREATED"
    plan: Optional[Dict[str, Any]] = None
    strategy: Optional[str] = None
    edit_proposal: Optional[Dict[str, Any]] = None
    changed_files: List[Dict[str, Any]] = field(default_factory=list)
    diff: str = ""
    candidate_ready: bool = False

    trace: List[Dict[str, Any]] = field(default_factory=list)
    model_requests: int = 0
    read_calls: int = 0
    local_revisions: int = 0
    last_tool_results: List[Dict[str, Any]] = field(default_factory=list)

    def set_phase(self, phase: str) -> None:
        self.phase = phase

    def record(self, phase: str, **entry: Any) -> None:
        rec = {"step_index": len(self.trace), "phase": phase, "ts": int(time.time() * 1000)}
        rec.update(entry)
        self.trace.append(rec)

    def can_model_request(self) -> bool:
        return self.model_requests < int(self.budgets.get("max_model_requests", 5))

    def can_read(self) -> bool:
        return self.read_calls < int(self.budgets.get("max_read_calls", 6))

    def can_local_revise(self) -> bool:
        return self.local_revisions < int(self.budgets.get("max_local_revisions", 1))

    def can_act(self) -> bool:
        return len(self.trace) < int(self.budgets.get("max_agent_actions", 12))
