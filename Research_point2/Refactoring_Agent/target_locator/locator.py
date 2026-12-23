"""Orchestration of module 1 (the ``locate`` entry point).

Pipeline: load bundle -> resolve metric registry -> quality diagnosis ->
class attribution -> candidate selection -> graph features -> joint ranking ->
task export. All intermediate results are written for later experiment reuse.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import class_attribution
from . import graph_features
from . import loader
from . import metric_registry
from . import quality_diagnosis
from . import ranker
from . import task_exporter
from .config import load_config
from .errors import OutputError, ValidationError
from .schemas import (
    DIMENSION_ORDER,
    LOCATOR_VERSION,
    SCHEMA_VERSION,
    BundleData,
    Diagnostics,
    LocatorResult,
    MetricRegistryEntry,
)

_OWNED_ARTIFACTS = [
    "manifest.json",
    "quality_diagnosis.json",
    "class_attribution.json",
    "graph_features.json",
    "ranked_targets.json",
    "refactoring_tasks.json",
    "diagnostics.json",
    "locator_scale.snapshot.json",
    "explanation.txt",
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _prepare_output_dir(output_dir: Path, force: bool) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    contents = list(output_dir.iterdir())
    if contents and not force:
        raise OutputError(f"输出目录非空且未指定 --force: {output_dir}")
    if force:
        for name in _OWNED_ARTIFACTS:
            p = output_dir / name
            if p.is_file():
                p.unlink()


def _registry_snapshot(registry: List[MetricRegistryEntry]) -> Dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "metrics": [
            {
                "metric_id": e.metric_id,
                "scope": e.scope,
                "quality_dimension": e.quality_dimension,
                "direction": e.direction,
                "class_threshold": e.class_threshold,
                "threshold_comparator": e.threshold_comparator,
                "raw_metric_key": e.raw_metric_key,
                "refactoring_advice": e.refactoring_advice,
                "result_indication": e.result_indication,
                "weight": e.weight,
                "provenance": e.provenance,
                "advice": e.advice,
            }
            for e in registry
        ],
    }


def _config_fingerprint(cfg: Dict[str, Any]) -> str:
    return _sha256_bytes(json.dumps(cfg, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def locate(
    bundle_dir: Path | str,
    output_dir: Path | str,
    top_k: Optional[int] = None,
    config_path: Optional[Path | str] = None,
    strict: bool = False,
    explain: bool = False,
    min_coverage: Optional[float] = None,
    force: bool = False,
    project_mapping: str = "off",
    scale_snapshot_path: Optional[Path | str] = None,
) -> LocatorResult:
    if project_mapping != "off":
        raise ValueError("v1 只支持 project_mapping=off（项目级归因插件未实现）")

    cfg = load_config(Path(config_path) if config_path else None)
    if top_k is not None:
        cfg["ranking"]["top_k"] = int(top_k)
    if min_coverage is not None:
        cfg["quality_gates"]["minimum_class_metric_coverage"] = float(min_coverage)

    diag = Diagnostics()
    bundle = loader.load_bundle(Path(bundle_dir), diag)

    registry, dim_labels = metric_registry.build_metric_registry(bundle, diag)
    registry_by_id: Dict[str, MetricRegistryEntry] = {e.metric_id: e for e in registry}

    # Stage A
    qdiag_doc, metric_losses = quality_diagnosis.diagnose_quality(bundle, registry, cfg, diag)

    # Stage B (frozen + training scales; prior snapshot wins across iterations)
    class_metric_ids = [e.metric_id for e in registry if e.scope == "class"]
    frozen_scales = class_attribution.load_scale_snapshot(Path(scale_snapshot_path)) if scale_snapshot_path else None
    training_scales: Dict[str, float] = {}
    ca_cfg = cfg["class_attribution"]
    if ca_cfg.get("excess_scale_source") in ("training_distribution", "training_distribution_or_frozen_baseline"):
        training_dir = ca_cfg.get("training_metric_dir")
        if training_dir:
            training_scales = class_attribution.load_training_distribution(Path(training_dir), class_metric_ids, diag)
    attr_doc, scale_snapshot = class_attribution.attribute_class_losses(
        bundle, registry, metric_losses, cfg, diag,
        frozen_scales=frozen_scales, training_scales=training_scales,
    )

    _prepare_output_dir(Path(output_dir), force)
    out = Path(output_dir)

    # entities
    entities_by_id: Dict[str, Dict[str, Any]] = {}
    for e in bundle.entities.get("entities", []):
        entities_by_id[e["entity_id"]] = e

    # candidate selection: classes with at least one violation
    attr_by_id: Dict[str, Dict[str, Any]] = {c["entity_id"]: c for c in attr_doc["classes"]}
    candidate_ids = sorted(
        c["entity_id"] for c in attr_doc["classes"] if c["violations"]
    )
    q_raw = {c["entity_id"]: c["q_raw"] for c in attr_doc["classes"]}
    violation_count = {c["entity_id"]: c["attributable_metric_count"] for c in attr_doc["classes"]}

    # coverage gates
    matched = [e for e in bundle.entities.get("entities", []) if e.get("metric_status") == "matched"]
    matched_mapped = [e for e in matched if isinstance(e.get("enre_id"), int)]
    class_coverage = (len(matched_mapped) / len(matched)) if matched else 1.0

    graph_nodes = set(bundle.dependencies.get("nodes", [])) if bundle.dependencies else set()
    dep_coverage = (sum(1 for c in candidate_ids if c in graph_nodes) / len(candidate_ids)) if candidate_ids else 1.0

    min_cov = float(cfg["quality_gates"].get("minimum_class_metric_coverage", 0.80))
    if strict and class_coverage < min_cov:
        raise ValidationError(f"class_metric_coverage={class_coverage:.4f} 低于阈值 {min_cov}")
    if strict and diag.has_errors:
        raise ValidationError("严格模式：存在阻断性错误 " + "; ".join(e["code"] for e in diag.errors[:5]))

    features_doc: Dict[str, Any] = {"schema_version": SCHEMA_VERSION, "features": [], "feature_availability": {}}
    availability: Dict[str, str] = {"Q": "available", "N": "unavailable", "H": "unavailable", "R": "unavailable"}
    features_by_id: Dict[str, Dict[str, Any]] = {}

    if candidate_ids:
        features_doc, availability = graph_features.compute_graph_features(
            candidate_ids, q_raw, entities_by_id, bundle.dependencies, cfg, diag
        )
        features_by_id = {f["entity_id"]: f for f in features_doc["features"]}

    ranked, eff_weights, degrad_mode = ranker.rank_candidates(
        candidate_ids, features_by_id, q_raw, violation_count, cfg, availability, diag
    )

    top_k_val = int(cfg["ranking"].get("top_k", 10))
    ranked_doc = task_exporter.build_ranked_targets(ranked, attr_by_id, entities_by_id, features_by_id)
    tasks_doc = task_exporter.build_tasks(
        ranked, top_k_val, attr_by_id, entities_by_id, features_by_id,
        registry_by_id, metric_losses, bundle, diag, locator_run_id=bundle.adapter_run_id,
    )

    # status
    if diag.has_errors:
        status = "failed"
    elif not candidate_ids:
        status = "no_eligible_targets"
    elif class_coverage < min_cov:
        status = "low_confidence"
    elif degrad_mode.startswith("quality_only"):
        status = "quality_only"
    elif diag.warnings:
        status = "success_with_warnings"
    else:
        status = "success"

    # manifest
    cfg_fingerprint = _config_fingerprint(cfg)
    adapter_manifest_sha = _sha256_file(bundle.bundle_dir / "manifest.json")
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "locator_version": LOCATOR_VERSION,
        "run_id": bundle.adapter_run_id,
        "source_adapter_manifest_sha256": adapter_manifest_sha,
        "source_parameter_fingerprint": bundle.parameter_fingerprint,
        "locator_config_sha256": cfg_fingerprint,
        "class_scale_snapshot_sha256": _sha256_bytes(json.dumps(scale_snapshot, sort_keys=True).encode("utf-8")),
        "project": bundle.manifest.get("project"),
        "status": status,
        "unit": cfg.get("unit", "class"),
        "candidate_count": len(candidate_ids),
        "task_count": len(tasks_doc["tasks"]),
        "effective_ranking_weights": eff_weights,
        "degradation_mode": degrad_mode,
        "class_metric_coverage": class_coverage,
        "dependency_coverage": dep_coverage,
        "executable_tasks": sum(1 for t in tasks_doc["tasks"] if t["target"]["executable"]),
        "outputs": {
            "quality_diagnosis": "quality_diagnosis.json",
            "class_attribution": "class_attribution.json",
            "graph_features": "graph_features.json",
            "ranked_targets": "ranked_targets.json",
            "refactoring_tasks": "refactoring_tasks.json",
            "diagnostics": "diagnostics.json",
            "locator_scale_snapshot": "locator_scale.snapshot.json",
        },
    }

    # diagnostics document (merge summary stats)
    diag_doc = diag.as_dict()
    diag_doc["statistics"] = {
        "metric_classes": len(matched),
        "metric_classes_mapped": len(matched_mapped),
        "class_metric_coverage": class_coverage,
        "dependency_coverage": dep_coverage,
        "candidate_count": len(candidate_ids),
        "task_count": len(tasks_doc["tasks"]),
        "quality_dimensions": sorted(dim_labels.keys()) or DIMENSION_ORDER,
        "selected_dimensions": qdiag_doc["selected_dimensions"],
    }

    _write_json(out / "quality_diagnosis.json", qdiag_doc)
    _write_json(out / "class_attribution.json", attr_doc)
    _write_json(out / "graph_features.json", features_doc)
    _write_json(out / "ranked_targets.json", ranked_doc)
    _write_json(out / "refactoring_tasks.json", tasks_doc)
    _write_json(out / "locator_scale.snapshot.json", scale_snapshot)
    _write_json(out / "metric_registry.snapshot.json", _registry_snapshot(registry))
    _write_json(out / "diagnostics.json", diag_doc)
    _write_json(out / "manifest.json", manifest)
    if explain:
        (out / "explanation.txt").write_text(
            task_exporter.build_explanation_text(tasks_doc, manifest), encoding="utf-8"
        )

    return LocatorResult(
        output_dir=out,
        status=status,
        mode=degrad_mode,
        num_candidates=len(candidate_ids),
        num_tasks=len(tasks_doc["tasks"]),
        top_dimensions=qdiag_doc["selected_dimensions"],
        ranked_targets_file=out / "ranked_targets.json",
        tasks_file=out / "refactoring_tasks.json",
        diagnostics=diag_doc,
        effective_weights=eff_weights,
        degradation_mode=degrad_mode,
    )
