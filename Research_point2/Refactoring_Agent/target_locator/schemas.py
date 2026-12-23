"""Dataclasses and small helpers for module 1 (stdlib only — no Pydantic)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "1.0"
LOCATOR_VERSION = "0.1.0"

# Fixed dimension ordering used for deterministic tie-breaks.
DIMENSION_ORDER = ["coupling", "cohesion", "inheritance", "encapsulation", "size_complexity"]


class Diagnostics:
    """Structured warnings/errors with stable codes (mirrors adapter convention)."""

    def __init__(self) -> None:
        self.warnings: List[Dict[str, Any]] = []
        self.errors: List[Dict[str, Any]] = []

    def warn(self, code: str, message: str, **extra: Any) -> None:
        entry: Dict[str, Any] = {"code": code, "message": message}
        entry.update({k: v for k, v in extra.items() if v is not None})
        self.warnings.append(entry)

    def error(self, code: str, message: str, **extra: Any) -> None:
        entry: Dict[str, Any] = {"code": code, "message": message}
        entry.update({k: v for k, v in extra.items() if v is not None})
        self.errors.append(entry)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "status": "failed" if self.errors else ("success_with_warnings" if self.warnings else "success"),
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }


@dataclass
class MetricRegistryEntry:
    metric_id: str
    scope: str  # "project" | "class"
    direction: str  # "higher_is_better" | "lower_is_better"
    quality_dimension: Optional[str]
    class_threshold: Optional[float]
    threshold_comparator: Optional[str]  # ">" | "<" | None
    raw_metric_key: str
    refactoring_advice: Optional[str]  # compact summary (task JSON / registry snapshot)
    weight: float
    description: Optional[str] = None
    result_indication: Optional[str] = None
    provenance: str = "frozen_mmi_config_and_metric_knowledge_base"
    advice: Optional[Dict[str, Any]] = None  # full KB block (audit snapshot only)


@dataclass
class BundleData:
    bundle_dir: Path
    manifest: Dict[str, Any]
    mmi_scores: Dict[str, Any]
    mmi_config: Dict[str, Any]
    entities: Dict[str, Any]
    dependencies: Dict[str, Any]
    diagnostics: Dict[str, Any]
    project_metrics: Optional[Dict[str, Any]]

    @property
    def adapter_run_id(self) -> str:
        return self.manifest.get("run_id", "")

    @property
    def parameter_fingerprint(self) -> str:
        return self.mmi_scores.get("parameter_fingerprint", "") or self.mmi_config.get("parameter_fingerprint", "")


@dataclass
class LocatorResult:
    output_dir: Path
    status: str
    mode: str
    num_candidates: int
    num_tasks: int
    top_dimensions: List[str]
    ranked_targets_file: Path
    tasks_file: Path
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    effective_weights: Dict[str, float] = field(default_factory=dict)
    degradation_mode: str = "none"
