"""Dataclasses and shared constants for refactor_executor (stdlib only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "2.0"
MODULE = "refactor_executor"

# Authoritative refactoring strategy vocabulary (B 方案词表,
# refactoring_advice.json strategies[].strategy_key — 19 keys). validate_plan
# only accepts names present in STRATEGIES, so the LLM cannot invent strategy
# names.
REFACTORING_STRATEGY_VOCABULARY = {
    "extract_private_helper",
    "guard_clause",
    "simplify_conditionals",
    "remove_internal_duplication",
    "remove_dead_code",
    "move_method",
    "encapsulate_field",
    "introduce_facade",
    "hide_public_members",
    "extract_value_object",
    "extract_class",
    "extract_interface",
    "dependency_inversion",
    "replace_conditional_with_polymorphism",
    "replace_inheritance_with_composition",
    "collapse_hierarchy",
    "pull_up_members",
    "push_down_members",
    "modularize",
}

# Legacy single-file strategies from design doc v2, kept for backward
# compatibility. "improve_internal_decomposition" is subsumed by
# "extract_private_helper" in the B vocabulary.
LEGACY_STRATEGIES = {
    "extract_local_constant",
    "improve_internal_decomposition",
}

# Sentinel: the model may declare no safe refactor (must be allowed, doc v2).
NO_SAFE_REFACTOR = "no_safe_refactor"
# Alias the model sometimes emits for the same intent (the action-level
# "no_change" leaking into the plan-level strategy field). Both are treated as
# an abstention signal, not an error.
NO_CHANGE = "no_change"
ABSTAIN_STRATEGIES = {NO_SAFE_REFACTOR, NO_CHANGE}

# Candidate refactoring strategies (B vocabulary + legacy + sentinel).
STRATEGIES = REFACTORING_STRATEGY_VOCABULARY | LEGACY_STRATEGIES | {NO_SAFE_REFACTOR}

# Read-only tools the model may request; executed deterministically (doc 6.1).
READ_ONLY_TOOLS = {
    "inspect_metric_evidence",
    "read_target_source",
    "inspect_class_structure",
    "read_related_source",
    "inspect_build_metadata",
}

# Structured (non-file-writing) actions.
STRUCTURED_ACTIONS = {
    "propose_refactoring_plan",
    "propose_code_edit",
    "validate_patch",
    "request_scope_extension",
    "review_candidate",
    "finish_candidate",
}


@dataclass
class TaskEvidence:
    task_id: str
    rank: int
    entity_id: str
    qualified_name: str
    relative_file: Optional[str]
    start_line: Optional[int]
    end_line: Optional[int]
    executable: bool
    main_dimension: Optional[str]
    source_sha256: Optional[str]
    source_fingerprint: Optional[str]
    metric_evidence: List[Dict[str, Any]]
    scores: Dict[str, Any]
    related_classes: List[Dict[str, Any]]
    explanation: str
    raw: Dict[str, Any]


@dataclass
class ExecuteRequest:
    locator_dir: Path
    adapter_dir: Path
    project_dir: Path
    output_dir: Path
    task_id: Optional[str] = None
    feedback_path: Optional[Path] = None
    history_dir: Optional[Path] = None
    scope_approval_path: Optional[Path] = None
    model_config_path: Optional[Path] = None
    provider: str = "fake"
    fixture_path: Optional[Path] = None
    allow_low_confidence: bool = False


@dataclass
class ExecuteResult:
    status: str
    task_id: Optional[str]
    output_dir: Path
    candidate_dir: Optional[Path] = None
    trace_path: Optional[Path] = None
    diff_path: Optional[Path] = None
    candidate_manifest_path: Optional[Path] = None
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
        return {
            "schema_version": SCHEMA_VERSION,
            "status": status,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }
