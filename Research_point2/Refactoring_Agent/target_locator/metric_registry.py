"""Resolve the 11 real MMI+ core metrics by merging two verified sources.

- ``mmi_config.snapshot.json`` -> scope, direction, class threshold, weight,
  frozen parameter fingerprint (the scoring semantics).
- ``Agent_Adapter/config/metric_metadata.json`` -> quality dimension label and
  (currently null) refactoring advice (the metric knowledge base).

The per-metric ``threshold_comparator`` is read from ``mmi_scores.json`` (which
the adapter derived from the original ``Metric_RES`` counting rule); it is only
derived from ``direction`` as a last resort and always reported.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .errors import ScoringConfigError
from .schemas import BundleData, Diagnostics, MetricRegistryEntry

EXPECTED_CORE_METRICS = 11

_DEFAULT_METADATA_PATH = (
    Path(__file__).resolve().parents[2] / "Agent_Adapter" / "config" / "metric_metadata.json"
)
_DEFAULT_ADVICE_PATH = (
    Path(__file__).resolve().parents[1] / "refactoring_advice.json"
)


def _load_metadata(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("metrics", {}) if isinstance(data, dict) else {}


def _load_advice(path: Path) -> Dict[str, Any]:
    """Read the B-scheme knowledge base's per-metric blocks (full advice)."""
    if not path.is_file():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    metrics = data.get("metrics", {}) if isinstance(data, dict) else {}
    return metrics if isinstance(metrics, dict) else {}


def _derive_comparator(direction: str) -> Optional[str]:
    return ">" if direction == "lower_is_better" else ("<" if direction == "higher_is_better" else None)


def build_metric_registry(
    bundle: BundleData,
    diag: Diagnostics,
    metadata_path: Optional[Path] = None,
) -> Tuple[List[MetricRegistryEntry], Dict[str, str]]:
    core_metrics = bundle.mmi_config.get("core_metrics", [])
    if not isinstance(core_metrics, list) or len(core_metrics) != EXPECTED_CORE_METRICS:
        raise ScoringConfigError(
            f"核心指标数量异常（应为 {EXPECTED_CORE_METRICS}，实际 {len(core_metrics) if isinstance(core_metrics, list) else 0}）"
        )

    meta_path = metadata_path or _DEFAULT_METADATA_PATH
    metadata: Dict[str, Any] = {}
    if meta_path.is_file():
        metadata = _load_metadata(meta_path)
    else:
        diag.warn("METADATA_MISSING", f"指标知识库缺失: {meta_path}")

    # B-scheme advice KB (full per-metric block; summary feeds refactoring_advice).
    advice_kb: Dict[str, Any] = {}
    if _DEFAULT_ADVICE_PATH.is_file():
        advice_kb = _load_advice(_DEFAULT_ADVICE_PATH)
    else:
        diag.warn("ADVICE_KB_MISSING", f"重构建议知识库缺失: {_DEFAULT_ADVICE_PATH}")

    # dimension label lookup (slug -> human label)
    dim_labels: Dict[str, str] = {}
    if meta_path.is_file():
        with open(meta_path, "r", encoding="utf-8") as f:
            dim_labels = json.load(f).get("provenance", {}).get("dimension_labels", {}) or {}

    # per-metric comparator / abnormal count from mmi_scores.json
    scores_by_id: Dict[str, Dict[str, Any]] = {}
    for m in bundle.mmi_scores.get("metrics", []):
        if isinstance(m, dict) and m.get("metric_id"):
            scores_by_id[m["metric_id"]] = m

    entries: List[MetricRegistryEntry] = []
    for cm in core_metrics:
        metric_id = cm.get("metric_id")
        scope = cm.get("scope")
        direction = cm.get("direction")
        if direction not in ("higher_is_better", "lower_is_better"):
            raise ScoringConfigError(f"指标 {metric_id} 方向未知: {direction!r}")

        meta = metadata.get(metric_id, {}) if isinstance(metadata, dict) else {}
        advice_block = advice_kb.get(metric_id) if isinstance(advice_kb, dict) else None
        if not isinstance(advice_block, dict):
            advice_block = None
        kb_summary = advice_block.get("summary") if advice_block else None
        dimension = meta.get("dimension")
        if dimension is None:
            diag.warn("METADATA_MISSING", "指标缺少质量维度标签", metric=metric_id)

        class_threshold = cm.get("threshold")
        comparator = None
        if scope == "class":
            if class_threshold is None:
                diag.warn("CORE_THRESHOLD_MISSING", "类级指标缺少阈值，无法归因", metric=metric_id)
            s_entry = scores_by_id.get(metric_id, {})
            comparator = s_entry.get("threshold_comparator") or _derive_comparator(direction)
            if s_entry.get("threshold_comparator") is None:
                diag.warn(
                    "THRESHOLD_COMPARATOR_DERIVED",
                    "比较符由方向推导而非原实现直接提供",
                    metric=metric_id,
                )

        entries.append(
            MetricRegistryEntry(
                metric_id=metric_id,
                scope=scope,
                direction=direction,
                quality_dimension=dimension,
                class_threshold=class_threshold,
                threshold_comparator=comparator,
                raw_metric_key=metric_id if scope == "class" else None,
                refactoring_advice=kb_summary or meta.get("refactoring_advice"),
                weight=float(cm.get("weight")) if cm.get("weight") is not None else 0.0,
                description=meta.get("description"),
                result_indication=meta.get("result_indication"),
                advice=advice_block,
            )
        )

    return entries, dim_labels
