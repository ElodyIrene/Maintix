"""Synthetic fixtures for target_locator unit/integration tests.

Reuses the Agent_Adapter test fixtures to produce a *real* adapter bundle, and
provides minimal in-memory structures for stage-level unit tests.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from Research_point2.Refactoring_Agent.target_locator.schemas import BundleData, MetricRegistryEntry

# Real frozen thresholds/dimensions for the 11 core metrics (from the adapter).
METRIC_SPECS = [
    ("CF", "project", "coupling", "lower_is_better", None, None),
    ("MHF", "project", "encapsulation", "higher_is_better", None, None),
    ("AHF", "project", "encapsulation", "higher_is_better", None, None),
    ("PF", "project", "inheritance", "higher_is_better", None, None),
    ("Avg_CCN", "project", "size_complexity", "lower_is_better", None, None),
    ("CBO", "class", "coupling", "lower_is_better", 9.0, ">"),
    ("NOF", "class", "size_complexity", "lower_is_better", 9.0, ">"),
    ("NOP", "class", "inheritance", "higher_is_better", 0.0, "<"),
    ("LCOM", "class", "cohesion", "lower_is_better", 496.0, ">"),
    ("DAC", "class", "coupling", "lower_is_better", 8.0, ">"),
    ("MPC", "class", "coupling", "lower_is_better", 44.0, ">"),
]

# weights matching the frozen weights.csv
WEIGHTS = {
    "CF": 0.16470199104695635, "MHF": 0.050561248513531123, "AHF": 0.026582438660397945,
    "PF": 0.14647128228465825, "Avg_CCN": 0.04276741313596607, "CBO": 0.07856745703948088,
    "NOF": 0.08201975969835756, "NOP": 0.09020666100691134, "LCOM": 0.10832680466118315,
    "DAC": 0.10552709628310103, "MPC": 0.10426784766945638,
}


def make_registry() -> List[MetricRegistryEntry]:
    out = []
    for mid, scope, dim, direction, threshold, comparator in METRIC_SPECS:
        out.append(
            MetricRegistryEntry(
                metric_id=mid,
                scope=scope,
                direction=direction,
                quality_dimension=dim,
                class_threshold=threshold,
                threshold_comparator=comparator,
                raw_metric_key=mid if scope == "class" else None,
                refactoring_advice=None,
                weight=WEIGHTS[mid],
            )
        )
    return out


def make_mmi_scores(total_score: float = 5.0, score_overrides: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    overrides = score_overrides or {}
    metrics = []
    for mid, scope, dim, direction, threshold, comparator in METRIC_SPECS:
        entry: Dict[str, Any] = {
            "metric_id": mid,
            "scope": scope,
            "original_metric_value": 0.0,
            "project_feature_value": 0.0,
            "score": overrides.get(mid, 5),
            "weight": WEIGHTS[mid],
            "weighted_score": WEIGHTS[mid] * overrides.get(mid, 5),
            "mapping_status": "verified",
        }
        if scope == "class":
            entry["threshold"] = threshold
            entry["threshold_comparator"] = comparator
            entry["abnormal_class_count"] = 0
            entry["class_denominator"] = 2
        metrics.append(entry)
    return {"total_score": total_score, "parameter_fingerprint": "fp-test", "metrics": metrics}


def make_entities(class_metrics: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """class_metrics: list of {entity_id, qualified_name, metrics:{...}, source?, enre_id?}."""
    out = []
    for cm in class_metrics:
        out.append(
            {
                "entity_id": cm["entity_id"],
                "qualified_name": cm.get("qualified_name", cm["entity_id"]),
                "enre_id": cm.get("enre_id"),
                "enre_category": "Class",
                "package_name": None,
                "source": cm.get("source", {"relative_path": None, "start_line": None, "end_line": None, "path_status": "missing"}),
                "metric_status": "matched",
                "metrics": cm["metrics"],
                "mmi_core_metric_values": {},
                "attributes": {"external": False},
            }
        )
    return out


def make_bundle_data(
    mmi_scores: Optional[Dict[str, Any]] = None,
    entities: Optional[List[Dict[str, Any]]] = None,
    dependencies: Optional[Dict[str, Any]] = None,
    mmi_config: Optional[Dict[str, Any]] = None,
    manifest: Optional[Dict[str, Any]] = None,
    bundle_dir: Optional[Path] = None,
) -> BundleData:
    return BundleData(
        bundle_dir=bundle_dir or Path("."),
        manifest=manifest or {"run_id": "test", "status": "success", "project": {"root": None}},
        mmi_scores=mmi_scores or make_mmi_scores(),
        mmi_config=mmi_config or {"parameter_fingerprint": "fp-test", "core_metrics": []},
        entities={"entities": entities or []},
        dependencies=dependencies or {},
        diagnostics={"warnings": [], "errors": []},
        project_metrics=None,
    )


def build_synthetic_bundle(tmp: Path) -> Path:
    """Run the adapter on synthetic metric/enre fixtures and return the bundle dir."""
    from Research_point2.Agent_Adapter.pipeline import analyze_existing
    from Research_point2.tests.agent_adapter.fixtures import (
        RP1_ROOT,
        frozen_param_dir,
        make_enre_doc,
        make_metric_doc,
    )

    params = frozen_param_dir()
    mp = tmp / "S_metric.json"
    ep = tmp / "S_enre.json"
    mp.write_text(json.dumps(make_metric_doc()), encoding="utf-8")
    ep.write_text(json.dumps(make_enre_doc()), encoding="utf-8")
    bundle = tmp / "run"
    analyze_existing(
        metrics_path=mp, enre_path=ep, param_dir=params, output_dir=bundle,
        project_name="S", rp1_root=RP1_ROOT, run_id="locator-fixture",
    )
    return bundle
