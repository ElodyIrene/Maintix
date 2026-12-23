"""Stage B — class-level threshold-anomaly attribution.

For the 6 class-level core metrics, replicate the *original* MMI+ counting rule
(strict ``>`` for lower-is-better, strict ``<`` for higher-is-better) to mark
``h_ci``, compute a frozen per-metric scale, and split the metric's quality loss
``L_i`` across its abnormal classes proportionally to a severity ``q_ci``.

Scale priority (design §5.3):
1. ``training_distribution`` — P90-P10 over the frozen training metric set;
2. ``current_baseline`` — P90-P10 over the current project's class values;
3. ``fallback`` — ``max(abs(tau), 1)``.

A prior ``locator_scale.snapshot.json`` (``frozen_scales``) always wins so the
scale is not re-estimated across refactoring iterations. Project-level metrics
never enter this stage.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .schemas import BundleData, Diagnostics, MetricRegistryEntry


def _is_abnormal(value: float, threshold: float, comparator: str) -> bool:
    if comparator == ">":
        return value > threshold
    if comparator == "<":
        return value < threshold
    raise ValueError(f"未知比较符: {comparator}")


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    s = sorted(values)
    k = (len(s) - 1) * p
    lo = int(math.floor(k))
    hi = int(math.ceil(k))
    if lo == hi:
        return s[lo]
    frac = k - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


_TRAINING_CACHE: Dict[str, Dict[str, float]] = {}


def load_training_distribution(
    training_dir: Optional[Path],
    class_metric_ids: List[str],
    diag: Diagnostics,
) -> Dict[str, float]:
    """P90-P10 per class metric over all ``*.json`` metric files in ``training_dir``."""
    if training_dir is None:
        return {}
    td = Path(training_dir)
    key = str(td.resolve())
    if key in _TRAINING_CACHE:
        return _TRAINING_CACHE[key]

    files = sorted(td.glob("*.json")) if td.is_dir() else []
    if not files:
        diag.warn("TRAINING_DISTRIBUTION_MISSING", "训练分布目录为空或不可用", dir=str(td))
        _TRAINING_CACHE[key] = {}
        return {}

    values: Dict[str, List[float]] = {m: [] for m in class_metric_ids}
    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, OSError):
            continue
        for module in data.get("modules", {}).values():
            for cdata in module.get("classes", {}).values():
                for m in class_metric_ids:
                    v = cdata.get(m)
                    if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)):
                        values[m].append(float(v))

    scales: Dict[str, float] = {}
    for m in class_metric_ids:
        if values[m]:
            s = _percentile(values[m], 0.90) - _percentile(values[m], 0.10)
            if s > 1e-9:
                scales[m] = s
    _TRAINING_CACHE[key] = scales
    return scales


def _compute_scale(
    mid: str,
    values: List[float],
    threshold: Optional[float],
    source: str,
    training_scales: Dict[str, float],
) -> Tuple[float, str]:
    fallback = max(abs(threshold) if threshold is not None else 0.0, 1.0)
    if source == "fallback":
        return fallback, "fallback_max_abs_threshold_or_one"
    if source in ("training_distribution", "training_distribution_or_frozen_baseline"):
        if mid in training_scales:
            return training_scales[mid], "training_distribution_p90_p10"
        # training distribution unavailable -> fall through to current_baseline
    if values:
        s = _percentile(values, 0.90) - _percentile(values, 0.10)
        if s > 1e-9:
            return s, "current_baseline_p90_p10"
    return fallback, "fallback_max_abs_threshold_or_one"


def load_scale_snapshot(path: Path) -> Optional[Dict[str, float]]:
    """Read a prior ``locator_scale.snapshot.json`` into ``{metric_id: scale}``."""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return None
    scales = data.get("scales", {}) if isinstance(data, dict) else {}
    out: Dict[str, float] = {}
    for mid, info in scales.items():
        if isinstance(info, dict) and isinstance(info.get("scale"), (int, float)):
            out[mid] = float(info["scale"])
    return out


def attribute_class_losses(
    bundle: BundleData,
    registry: List[MetricRegistryEntry],
    metric_losses: Dict[str, float],
    config: Dict[str, Any],
    diag: Diagnostics,
    frozen_scales: Optional[Dict[str, float]] = None,
    training_scales: Optional[Dict[str, float]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    ca_cfg = config["class_attribution"]
    scale_source = ca_cfg.get("excess_scale_source", "training_distribution_or_frozen_baseline")
    excess_clip = float(ca_cfg.get("excess_clip", 10.0))
    strict_consistency = bool(ca_cfg.get("strict_threshold_consistency", True))
    training_scales = training_scales or {}
    frozen_scales = frozen_scales or {}

    class_entries = [e for e in registry if e.scope == "class"]
    entities = bundle.entities.get("entities", [])

    matched = [e for e in entities if e.get("metric_status") == "matched"]
    class_denominator = len(matched)

    scores_by_id: Dict[str, Dict[str, Any]] = {}
    for m in bundle.mmi_scores.get("metrics", []):
        scores_by_id[m["metric_id"]] = m

    class_metrics_map: Dict[str, Dict[str, Any]] = {}
    for e in matched:
        class_metrics_map[e["entity_id"]] = {
            "qualified_name": e.get("qualified_name"),
            "metrics": e.get("metrics", {}),
            "source": e.get("source", {}),
            "enre_id": e.get("enre_id"),
            "attributes": e.get("attributes", {}),
        }

    metric_summaries: List[Dict[str, Any]] = []
    class_violations: Dict[str, List[Dict[str, Any]]] = {eid: [] for eid in class_metrics_map}
    class_q_raw: Dict[str, float] = {eid: 0.0 for eid in class_metrics_map}
    scales: Dict[str, Dict[str, Any]] = {}

    for entry in class_entries:
        mid = entry.metric_id
        tau = entry.class_threshold
        comparator = entry.threshold_comparator
        if tau is None or comparator is None:
            diag.warn("CORE_THRESHOLD_MISSING", "类级指标无法归因（缺阈值/比较符）", metric=mid)
            metric_summaries.append(
                {
                    "metric_id": mid, "scope": "class", "threshold": tau,
                    "threshold_comparator": comparator, "attribution_status": "unavailable",
                    "metric_loss": metric_losses.get(mid, 0.0),
                    "unattributed_loss": metric_losses.get(mid, 0.0),
                    "abnormal_class_count": None, "class_denominator": class_denominator,
                }
            )
            continue

        values = []
        for eid, info in class_metrics_map.items():
            v = info["metrics"].get(mid)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)):
                values.append(float(v))

        if mid in frozen_scales:
            scale = frozen_scales[mid]
            scale_used = "frozen_snapshot"
        else:
            scale, scale_used = _compute_scale(mid, values, tau, scale_source, training_scales)
        scales[mid] = {"scale": scale, "source": scale_used, "n_values": len(values)}

        abnormal = 0
        h_flags: Dict[str, int] = {}
        for eid, info in class_metrics_map.items():
            v = info["metrics"].get(mid)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)):
                h_flags[eid] = 1 if _is_abnormal(float(v), float(tau), comparator) else 0
            else:
                h_flags[eid] = 0
            abnormal += h_flags[eid]

        expected = scores_by_id.get(mid, {}).get("abnormal_class_count")
        denominator_expected = scores_by_id.get(mid, {}).get("class_denominator")

        attribution_status = "attributed"
        if expected is not None and int(expected) != abnormal:
            msg = "异常类计数与 Adapter 提供的 abnormal_class_count 不一致"
            if strict_consistency:
                diag.error("CLASS_DENOMINATOR_MISMATCH", msg, metric=mid, recomputed=abnormal, adapter=expected)
            else:
                diag.warn("CLASS_DENOMINATOR_MISMATCH", msg, metric=mid, recomputed=abnormal, adapter=expected)
            attribution_status = "unavailable"

        loss = metric_losses.get(mid, 0.0)

        severity: Dict[str, float] = {}
        sum_q = 0.0
        for eid in class_metrics_map:
            if h_flags[eid] == 1:
                v = float(class_metrics_map[eid]["metrics"][mid])
                if entry.direction == "lower_is_better":
                    e_ci = max(0.0, (v - float(tau)) / scale)
                else:
                    e_ci = max(0.0, (float(tau) - v) / scale)
                e_ci = min(e_ci, excess_clip)
                q_ci = 1.0 + math.log1p(e_ci)
            else:
                q_ci = 0.0
            severity[eid] = q_ci
            sum_q += q_ci

        attributed_loss = 0.0
        if attribution_status == "attributed" and sum_q > 0:
            for eid in class_metrics_map:
                c_ci = loss * severity[eid] / sum_q
                attributed_loss += c_ci
                class_q_raw[eid] += c_ci
                if severity[eid] > 0:
                    v = float(class_metrics_map[eid]["metrics"][mid])
                    e_ci = (v - float(tau)) / scale if entry.direction == "lower_is_better" else (float(tau) - v) / scale
                    e_ci = max(0.0, min(e_ci, excess_clip))
                    class_violations[eid].append(
                        {
                            "metric_id": mid, "raw_value": v, "threshold": float(tau),
                            "threshold_comparator": comparator, "abnormal": True,
                            "normalized_excess": e_ci, "severity": severity[eid],
                            "attributed_loss": c_ci,
                        }
                    )
            unattributed = 0.0
        else:
            unattributed = loss
            attributed_loss = 0.0

        metric_summaries.append(
            {
                "metric_id": mid, "scope": "class", "threshold": float(tau),
                "threshold_comparator": comparator, "scale": scale, "scale_source": scale_used,
                "abnormal_class_count": abnormal, "class_denominator": class_denominator,
                "adapter_class_denominator": denominator_expected,
                "attribution_status": attribution_status, "metric_loss": loss,
                "attributed_loss": attributed_loss, "unattributed_loss": unattributed,
            }
        )

    class_rows: List[Dict[str, Any]] = []
    for eid in class_metrics_map:
        info = class_metrics_map[eid]
        class_rows.append(
            {
                "entity_id": eid, "qualified_name": info["qualified_name"],
                "violations": class_violations[eid], "q_raw": class_q_raw[eid],
                "attributable_metric_count": sum(1 for v in class_violations[eid] if v["abnormal"]),
            }
        )
    class_rows.sort(key=lambda r: (-r["q_raw"], r["entity_id"]))

    doc = {
        "schema_version": "1.0",
        "class_denominator": class_denominator,
        "metrics": metric_summaries,
        "classes": class_rows,
        "unattributed_metrics": [
            m["metric_id"] for m in metric_summaries if m["attribution_status"] != "attributed" or m["unattributed_loss"] > 0
        ],
    }

    scale_snapshot = {
        "schema_version": "1.0",
        "excess_scale_source": scale_source,
        "excess_clip": excess_clip,
        "scales": scales,
    }
    return doc, scale_snapshot
