"""Stage A — project / dimension quality diagnosis.

Computes per-metric gap ``q_i=(10-s_i)/10`` and loss ``L_i=w_i*q_i``, then the
five-dimension losses without applying any extra dimension weight (no double
counting). ``L_total`` is the total quality loss of the frozen MMI+ score.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from .schemas import DIMENSION_ORDER, BundleData, Diagnostics, MetricRegistryEntry


def diagnose_quality(
    bundle: BundleData,
    registry: List[MetricRegistryEntry],
    config: Dict[str, Any],
    diag: Diagnostics,
) -> Tuple[Dict[str, Any], Dict[str, float]]:
    qd_cfg = config["quality_diagnosis"]
    scores = bundle.mmi_scores
    total_score = scores.get("total_score")

    # index score entries
    score_by_id: Dict[str, Dict[str, Any]] = {}
    for m in scores.get("metrics", []):
        score_by_id[m["metric_id"]] = m

    metric_losses: Dict[str, float] = {}
    metric_rows: List[Dict[str, Any]] = []
    weight_sum_total = 0.0
    for entry in registry:
        s_entry = score_by_id.get(entry.metric_id, {})
        s = s_entry.get("score")
        w = entry.weight
        weight_sum_total += w
        if s is None or not isinstance(s, (int, float)):
            diag.warn("MISSING_CORE_METRIC", "核心指标缺少得分", metric=entry.metric_id)
            s = 0.0
        q = (10.0 - float(s)) / 10.0
        loss = w * q
        metric_losses[entry.metric_id] = loss
        metric_rows.append(
            {
                "metric_id": entry.metric_id,
                "scope": entry.scope,
                "quality_dimension": entry.quality_dimension,
                "score": s,
                "weight": w,
                "gap": q,
                "loss": loss,
                "original_metric_value": s_entry.get("original_metric_value"),
                "project_feature_value": s_entry.get("project_feature_value"),
            }
        )

    loss_total = sum(metric_losses.values())

    # consistency check (only meaningful if weights sum to 1 and score is a plain weighted sum)
    consistency_delta = None
    if abs(weight_sum_total - 1.0) < 1e-9 and isinstance(total_score, (int, float)):
        consistency_delta = loss_total - (1.0 - float(total_score) / 10.0)

    # dimensions
    dim_loss: Dict[str, float] = {}
    dim_weight: Dict[str, float] = {}
    for entry in registry:
        d = entry.quality_dimension
        if d is None:
            continue
        dim_loss[d] = dim_loss.get(d, 0.0) + metric_losses[entry.metric_id]
        dim_weight[d] = dim_weight.get(d, 0.0) + entry.weight

    dim_rows: List[Dict[str, Any]] = []
    for d in DIMENSION_ORDER:
        if d not in dim_loss and d not in dim_weight:
            continue
        dl = dim_loss.get(d, 0.0)
        dw = dim_weight.get(d, 0.0)
        normalized_gap = (dl / dw) if dw > 0 else None
        loss_share = (dl / loss_total) if loss_total > 0 else 0.0
        dim_rows.append(
            {
                "name": d,
                "weight_sum": dw,
                "loss_contribution": dl,
                "normalized_gap": normalized_gap,
                "loss_share": loss_share,
            }
        )
    # order by loss contribution desc (DIMENSION_ORDER already canonical; sort by D_d desc)
    dim_rows.sort(key=lambda r: (-r["loss_contribution"], DIMENSION_ORDER.index(r["name"])))
    for i, r in enumerate(dim_rows, 1):
        r["priority_rank"] = i

    # selected dimensions
    share_min = qd_cfg.get("dimension_loss_share_min", 0.15)
    gap_min = qd_cfg.get("dimension_gap_min", 0.30)
    coverage = qd_cfg.get("within_dimension_loss_coverage", 0.80)

    selected: List[str] = []
    for r in dim_rows:
        if r["loss_share"] >= share_min and (r["normalized_gap"] is not None and r["normalized_gap"] >= gap_min):
            selected.append(r["name"])
    fallback = False
    if not selected:
        positive = [r for r in dim_rows if r["loss_contribution"] > 0]
        if positive:
            selected = [positive[0]["name"]]
            fallback = True

    # key metrics per selected dimension (cumulative 80% coverage)
    key_metric_ids: List[str] = []
    for d in selected:
        d_metrics = [m for m in metric_rows if m["quality_dimension"] == d]
        d_metrics.sort(key=lambda m: -m["loss"])
        total = sum(m["loss"] for m in d_metrics)
        acc = 0.0
        for m in d_metrics:
            key_metric_ids.append(m["metric_id"])
            acc += m["loss"]
            if total <= 0 or acc >= coverage * total:
                break

    # sort metric rows: dimension priority order, then loss desc
    dim_rank = {r["name"]: i for i, r in enumerate(dim_rows)}
    metric_rows.sort(
        key=lambda m: (dim_rank.get(m["quality_dimension"], 99), -m["loss"], m["metric_id"])
    )

    doc = {
        "schema_version": "1.0",
        "project_summary": {
            "mmi_score": total_score,
            "loss_total": loss_total,
            "consistency_delta": consistency_delta,
        },
        "dimensions": dim_rows,
        "metrics": metric_rows,
        "selected_dimensions": selected,
        "selected_dimension_fallback": fallback,
        "key_metric_ids": key_metric_ids,
    }
    return doc, metric_losses
