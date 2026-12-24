"""Dataclasses for module 3 (stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "1.0"

# candidate-level decisions
CANDIDATE_DECISIONS = {"accepted", "rejected", "stalled", "blocked_environment", "not_evaluable"}
# session-level decisions
SESSION_DECISIONS = {
    "continue_behavior_repair", "continue_quality_reoptimization",
    "stop_no_targets", "stop_target_reached", "stop_stagnation",
    "stop_same_task_failures", "stop_iteration_limit", "stop_blocked",
    "stop_user", "failed",
}


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False


@dataclass
class BehaviorResult:
    status: str  # passed | compile_only | failed_candidate | blocked_environment
    compile: Dict[str, Any] = field(default_factory=dict)
    tests: Dict[str, Any] = field(default_factory=dict)
    summaries: List[str] = field(default_factory=list)
    confidence: str = "full"  # full | reduced


@dataclass
class LineageInfo:
    task_id: str
    candidate_id: str
    adapter_source_fingerprint: Optional[str]
    parameter_fingerprint: str
    target_entity_id: str
    target_source_sha256: Optional[str]
    baseline_source_fingerprint: Optional[str]


@dataclass
class QualityComparison:
    total_delta: float
    metrics: List[Dict[str, Any]]
    target_progress: List[Dict[str, Any]]
    regressions: Dict[str, Any]
    dimensions: List[Dict[str, Any]]
    change_scope: Dict[str, Any]
    total_before: Optional[float] = None
    total_after: Optional[float] = None
    # --- weighted-tradeoff (v2) fields, populated by quality_comparator ---
    dimension_tradeoffs: List[Dict[str, Any]] = field(default_factory=list)
    project_tradeoff: Dict[str, Any] = field(default_factory=dict)
    target_tradeoff: Dict[str, Any] = field(default_factory=dict)
    guard_checks: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class CandidateDecision:
    candidate_decision: str
    reasons: List[str]
    session_decision: str
    session_reason: str


@dataclass
class SessionState:
    session_id: str
    iteration_index: int = 0
    accepted_baseline: Dict[str, Any] = field(default_factory=dict)
    current_task_id: Optional[str] = None
    current_candidate_id: Optional[str] = None
    behavior_repair_count: int = 0
    quality_iteration_count: int = 0
    stagnation_count: int = 0
    same_task_failure_count: int = 0
    cumulative_mmi_gain: float = 0.0
    initial_mmi: Optional[float] = None
    retained_mmi: Optional[float] = None
    status: str = "running"
    history: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class FeedbackResult:
    status: str
    candidate_decision: str
    session_decision: str
    output_dir: Path
    iteration_feedback_path: Optional[Path] = None
    diagnostics_path: Optional[Path] = None
    summary: Dict[str, Any] = field(default_factory=dict)


class Diagnostics:
    def __init__(self) -> None:
        self.warnings: List[Dict[str, Any]] = []
        self.errors: List[Dict[str, Any]] = []

    def warn(self, code: str, message: str, **extra: Any) -> None:
        e = {"code": code, "message": message}
        e.update({k: v for k, v in extra.items() if v is not None})
        self.warnings.append(e)

    def error(self, code: str, message: str, **extra: Any) -> None:
        e = {"code": code, "message": message}
        e.update({k: v for k, v in extra.items() if v is not None})
        self.errors.append(e)

    def as_dict(self, status: str) -> Dict[str, Any]:
        return {"schema_version": SCHEMA_VERSION, "status": status, "warnings": list(self.warnings), "errors": list(self.errors)}
