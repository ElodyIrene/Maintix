"""Match metric classes to ENRE class nodes and emit ``entities.json`` facts.

Matching key is the class ``qualifiedName`` (FQN). Only ENRE ``Class``-category
nodes participate in the class denominator — the legacy metric pipeline only
emits metrics for ``Class`` entities (interfaces/enums are tracked separately),
so they are reported under ``non_class_entities`` and never counted into the
MMI+ class denominator.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .constants import CLASS_METRIC_LIST
from .diagnostics import Diagnostics
from .enre_loader import EnreData
from .metric_loader import ProjectMetrics


def _derive_package(qualified_name: str, enre_var: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Best-effort package name: prefer explicit parent Package, else FQN prefix."""
    if enre_var:
        f = enre_var.get("File")
        if isinstance(f, str) and f:
            # File path is the most reliable package proxy when present.
            return None  # caller decides; do not guess from path slashes here
    if "." in qualified_name:
        return qualified_name.rsplit(".", 1)[0]
    return None


def _location(enre_var: Optional[Dict[str, Any]]) -> Optional[Dict[str, Optional[int]]]:
    if not enre_var:
        return None
    loc = enre_var.get("location")
    if not isinstance(loc, dict):
        return None
    start = loc.get("startLine", loc.get("start_line"))
    end = loc.get("endLine", loc.get("end_line"))
    return {
        "start_line": int(start) if isinstance(start, int) and not isinstance(start, bool) else None,
        "end_line": int(end) if isinstance(end, int) and not isinstance(end, bool) else None,
    }


def _is_public(enre_var: Optional[Dict[str, Any]]) -> Optional[bool]:
    """Derive the public-class flag from ENRE ``modifiers``.

    ``None`` means "modifiers not available" (never assumed false).
    """
    if not enre_var:
        return None
    mod = enre_var.get("modifiers")
    if not isinstance(mod, str):
        return None
    return "public" in mod.split()


def _path_status(enre_var: Optional[Dict[str, Any]], project_root: Optional[Path]) -> str:
    if not enre_var:
        return "missing"
    file_path = enre_var.get("File")
    if not isinstance(file_path, str) or not file_path:
        return "missing"
    if project_root is None:
        return "unverified"
    candidate = project_root / file_path
    if candidate.is_file():
        return "verified"
    return "missing"


def build_entities(
    metrics: ProjectMetrics,
    enre: EnreData,
    project_root: Optional[Path],
    diag: Diagnostics,
) -> Dict[str, Any]:
    # ENRE class nodes (category == 'Class'), keyed by qualifiedName.
    enre_classes: Dict[str, List[Dict[str, Any]]] = {}
    non_class_overview: Dict[str, int] = {}
    for var in enre.variables:
        cat = var.get("category")
        if cat == "Class":
            qn = var.get("qualifiedName")
            if isinstance(qn, str) and qn:
                enre_classes.setdefault(qn, []).append(var)
        else:
            non_class_overview[cat] = non_class_overview.get(cat, 0) + 1

    metric_by_fqn = metrics.class_by_fqn()

    entities: List[Dict[str, Any]] = []
    unmatched_metric: List[str] = []
    unmatched_enre: List[str] = []
    matched_count = 0

    # All metric classes (matched or not).
    for cls in metrics.classes:
        fqn = cls.qualified_name
        matches = enre_classes.get(fqn, [])
        enre_var: Optional[Dict[str, Any]] = None
        enre_id = None
        if matches:
            if len(matches) > 1:
                diag.warn(
                    "DUPLICATE_FQN_ENRE",
                    "ENRE 中同名 Class 有多个节点，按列表首个匹配",
                    class_fqn=fqn,
                    count=len(matches),
                )
            enre_var = matches[0]
            enre_id = enre_var.get("id")
            matched_count += 1

        core_values = {
            m: cls.metrics[m]
            for m in CLASS_METRIC_LIST
            if m in cls.metrics
        }

        loc = _location(enre_var)
        entities.append(
            {
                "entity_id": f"class:{fqn}",
                "qualified_name": fqn,
                "enre_id": enre_id,
                "enre_category": "Class" if enre_var else None,
                "package_name": cls.package_name,
                "source": {
                    "relative_path": enre_var.get("File") if enre_var else None,
                    "start_line": loc["start_line"] if loc else None,
                    "end_line": loc["end_line"] if loc else None,
                    "path_status": _path_status(enre_var, project_root),
                    "sha256": None,
                },
                "metric_status": "matched",
                "metrics": cls.metrics,
                "mmi_core_metric_values": core_values,
                "attributes": {
                    "external": bool(enre_var.get("external")) if enre_var else None,
                    "modifiers": enre_var.get("modifiers") if enre_var else None,
                    "is_public": _is_public(enre_var),
                },
            }
        )
        if not matches:
            unmatched_metric.append(fqn)

    # ENRE classes with no metric record.
    for fqn, vars_ in enre_classes.items():
        if fqn in metric_by_fqn:
            continue
        var = vars_[0]
        if len(vars_) > 1:
            diag.warn(
                "DUPLICATE_FQN_ENRE",
                "ENRE 中同名 Class 有多个节点（未匹配度量）",
                class_fqn=fqn,
                count=len(vars_),
            )
        loc = _location(var)
        entities.append(
            {
                "entity_id": f"class:{fqn}",
                "qualified_name": fqn,
                "enre_id": var.get("id"),
                "enre_category": "Class",
                "package_name": _derive_package(fqn, var),
                "source": {
                    "relative_path": var.get("File"),
                    "start_line": loc["start_line"] if loc else None,
                    "end_line": loc["end_line"] if loc else None,
                    "path_status": _path_status(var, project_root),
                    "sha256": None,
                },
                "metric_status": "missing",
                "metrics": {},
                "mmi_core_metric_values": {},
                "attributes": {
                    "external": bool(var.get("external")),
                    "modifiers": var.get("modifiers"),
                    "is_public": _is_public(var),
                },
            }
        )
        unmatched_enre.append(fqn)

    entities.sort(key=lambda e: e["qualified_name"])

    if unmatched_enre:
        diag.warn(
            "UNMATCHED_ENRE_CLASSES",
            "静态分析存在没有对应类度量的节点；不构造缺失数值",
            count=len(unmatched_enre),
        )
    if unmatched_metric:
        diag.warn(
            "UNMATCHED_METRIC_CLASSES",
            "度量类没有对应 ENRE 类节点；无法提供真实依赖",
            count=len(unmatched_metric),
        )

    return {
        "schema_version": "1.0",
        "entity_type": "class",
        "entities": entities,
        "unmatched_metric_classes": sorted(unmatched_metric),
        "unmatched_enre_classes": sorted(unmatched_enre),
        "non_class_entities": non_class_overview,
        "statistics": {
            "metric_classes": len(metrics.classes),
            "enre_class_nodes": sum(len(v) for v in enre_classes.values()),
            "matched_classes": matched_count,
            "unmatched_enre_classes": len(unmatched_enre),
            "unmatched_metric_classes": len(unmatched_metric),
        },
    }
