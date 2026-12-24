"""Multi-dimensional frozen-MMI+ quality comparison (doc 7)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import _util
from .schemas import Diagnostics, QualityComparison


def _load_scores(adapter_dir: Path) -> Tuple[Optional[float], Dict[str, float], Dict[str, float]]:
    p = adapter_dir / "mmi_scores.json"
    if not p.is_file():
        return None, {}, {}
    d = _util.read_json(p)
    scores: Dict[str, float] = {}
    weights: Dict[str, float] = {}
    for m in d.get("metrics", []):
        mid = m.get("metric_id")
        s = m.get("score")
        w = m.get("weight")
        if mid is not None and isinstance(s, (int, float)):
            scores[mid] = float(s)
        if mid is not None and isinstance(w, (int, float)):
            weights[mid] = float(w)
    return d.get("total_score"), scores, weights


def _load_entity_metrics(adapter_dir: Path, entity_id: str) -> Dict[str, float]:
    p = adapter_dir / "entities.json"
    if not p.is_file():
        return {}
    d = _util.read_json(p)
    for e in d.get("entities", []):
        if e.get("entity_id") == entity_id:
            return {k: float(v) for k, v in (e.get("metrics") or {}).items() if isinstance(v, (int, float))}
    return {}


def _load_scales(locator_dir: Path) -> Dict[str, float]:
    p = locator_dir / "locator_scale.snapshot.json"
    if not p.is_file():
        return {}
    d = _util.read_json(p)
    out = {}
    for mid, info in (d.get("scales") or {}).items():
        if isinstance(info, dict) and isinstance(info.get("scale"), (int, float)):
            out[mid] = float(info["scale"])
    return out


def _load_dimensions(locator_dir: Path) -> Dict[str, str]:
    p = locator_dir / "metric_registry.snapshot.json"
    if not p.is_file():
        return {}
    d = _util.read_json(p)
    return {m.get("metric_id"): m.get("quality_dimension") for m in d.get("metrics", []) if m.get("metric_id")}


def _change_scope(executor_run: Path) -> Dict[str, Any]:
    cm = _util.read_json(executor_run / "candidate_manifest.json") if (executor_run / "candidate_manifest.json").is_file() else {}
    changed = cm.get("changed_files", []) or []
    diff_text = (executor_run / "changes.diff").read_text(encoding="utf-8", errors="replace") if (executor_run / "changes.diff").is_file() else ""
    added = diff_text.count("\n+")
    deleted = diff_text.count("\n-")
    return {
        "changed_files": len(changed),
        "added_lines": added,
        "deleted_lines": deleted,
        "churn": added + deleted,
        "create_count": sum(1 for c in changed if c.get("operation") == "create"),
        "cross_file": len(changed) > 1,
        "strategy": cm.get("strategy"),
        "changed_paths": [c.get("path") for c in changed if c.get("path")],
    }


def compare_quality(
    baseline_adapter: Path,
    candidate_adapter: Path,
    baseline_locator: Path,
    task: Dict[str, Any],
    executor_run: Path,
    diag: Diagnostics,
) -> QualityComparison:
    s_before, scores_before, weights = _load_scores(baseline_adapter)
    s_after, scores_after, _ = _load_scores(candidate_adapter)

    if s_before is None or s_after is None:
        diag.error("QUALITY_COMPARISON_INCOMPLETE", "缺 baseline/candidate mmi_scores")
        return QualityComparison(0.0, [], [], {}, [], {})

    total_delta = s_after - s_before
    dims = _load_dimensions(baseline_locator)
    scales = _load_scales(baseline_locator)

    # Normalized effective metric weights (sum to 1 over the compared metric set).
    # Idempotent when MMI+ already emits normalized weights.
    w_sum = sum(max(0.0, float(w)) for w in weights.values())
    norm_w = {
        mid: (max(0.0, float(weights.get(mid, 0.0))) / w_sum) if w_sum > 0 else 0.0
        for mid in scores_before
    }

    # dimension 2: per-metric score deltas + normalized contribution c_i
    metric_rows: List[Dict[str, Any]] = []
    contributions: Dict[str, float] = {}
    for mid, sb in scores_before.items():
        sa = scores_after.get(mid, sb)
        w = weights.get(mid, 0.0)
        c = norm_w.get(mid, 0.0) * (sa - sb) / 10.0
        contributions[mid] = c
        metric_rows.append({
            "metric_id": mid, "weight": w, "normalized_weight": norm_w.get(mid, 0.0),
            "dimension": dims.get(mid),
            "score_before": sb, "score_after": sa,
            "score_delta": sa - sb, "weighted_delta": w * (sa - sb) / 10.0,
            "contribution": c,
        })
    metric_rows.sort(key=lambda r: r["metric_id"])

    # dimension 3: target entity abnormal-distance progress (bounded)
    target = task.get("target", {})
    entity_id = target.get("entity_id")
    target_metrics = {e.get("metric_id") for e in task.get("metric_evidence", [])}
    before_metrics = _load_entity_metrics(baseline_adapter, entity_id) if entity_id else {}
    after_metrics = _load_entity_metrics(candidate_adapter, entity_id) if entity_id else {}

    target_progress: List[Dict[str, Any]] = []
    for ev in task.get("metric_evidence", []):
        mid = ev.get("metric_id")
        tau = ev.get("threshold")
        comparator = ev.get("threshold_comparator")
        scale = scales.get(mid)
        if mid not in before_metrics or mid not in after_metrics or tau is None or scale is None:
            continue
        xb, xa = before_metrics[mid], after_metrics[mid]
        if comparator == ">":  # lower_is_better
            eb = max(0.0, (xb - float(tau)) / scale)
            ea = max(0.0, (xa - float(tau)) / scale)
        else:  # "<" higher_is_better
            eb = max(0.0, (float(tau) - xb) / scale)
            ea = max(0.0, (float(tau) - xa) / scale)
        bounded = (eb - ea) / max(1.0, eb, ea)
        target_progress.append({
            "metric_id": mid, "raw_before": xb, "raw_after": xa, "threshold": tau,
            "scale": scale, "excess_before": eb, "excess_after": ea, "progress": eb - ea,
            "bounded_progress": bounded,
        })
    target_progress.sort(key=lambda r: r["metric_id"])
    missing_target = target_metrics - {t["metric_id"] for t in target_progress}
    if target_metrics and missing_target:
        diag.warn("TARGET_METRIC_DATA_MISSING", "目标指标原始数据缺失", metric_ids=sorted(missing_target))

    # dimension 4: non-target regressions (diagnostic only in v2)
    regressed_ids = []
    weighted_regression = 0.0
    max_drop = 0.0
    for mid, sb in scores_before.items():
        if mid in target_metrics:
            continue
        drop = max(0.0, sb - scores_after.get(mid, sb))
        if drop > 1e-12:
            regressed_ids.append(mid)
            weighted_regression += weights.get(mid, 0.0) * drop / 10.0
            max_drop = max(max_drop, drop)
    regressions = {"metric_ids": sorted(regressed_ids), "weighted_regression": weighted_regression, "max_score_drop": max_drop}

    # dimension 5: quality dimension gains (legacy diagnostic, raw weights)
    dim_gain: Dict[str, float] = {}
    for mid, sb in scores_before.items():
        d = dims.get(mid)
        if d is None:
            continue
        sa = scores_after.get(mid, sb)
        dim_gain[d] = dim_gain.get(d, 0.0) + weights.get(mid, 0.0) * (sa - sb) / 10.0
    dimensions = [{"name": k, "gain": v} for k, v in sorted(dim_gain.items())]

    # ---- weighted tradeoff (v2) ----
    # project-level benefit/loss split per metric BEFORE dimension aggregation,
    # so same-dimension gains cannot hide losses.
    B_P = sum(max(0.0, c) for c in contributions.values())
    L_P = sum(max(0.0, -c) for c in contributions.values())
    max_all_drop = max((max(0.0, sb - scores_after.get(mid, sb)) for mid, sb in scores_before.items()), default=0.0)

    dim_benefit: Dict[str, float] = {}
    dim_loss: Dict[str, float] = {}
    for mid, c in contributions.items():
        d = dims.get(mid)
        if d is None:
            diag.warn("METRIC_DIMENSION_MISSING", "指标缺少质量维度标签，仍计入项目收益/损失", metric_id=mid)
            continue
        if c >= 0:
            dim_benefit[d] = dim_benefit.get(d, 0.0) + c
        else:
            dim_loss[d] = dim_loss.get(d, 0.0) + (-c)
    dim_names = sorted(set(dim_benefit) | set(dim_loss))
    dimension_tradeoffs = [
        {"name": d, "benefit": dim_benefit.get(d, 0.0), "loss": dim_loss.get(d, 0.0),
         "net": dim_benefit.get(d, 0.0) - dim_loss.get(d, 0.0)}
        for d in dim_names
    ]

    # local (class-level) target progress tradeoff on bounded progress u_i
    T = [t["metric_id"] for t in target_progress]
    tw_sum = sum(max(0.0, float(weights.get(mid, 0.0))) for mid in T)
    local_w = {mid: (max(0.0, float(weights.get(mid, 0.0))) / tw_sum) if tw_sum > 0 else 0.0 for mid in T}
    for t in target_progress:
        t["local_weight"] = local_w.get(t["metric_id"], 0.0)
    B_T = sum(local_w.get(t["metric_id"], 0.0) * max(0.0, t["bounded_progress"]) for t in target_progress)
    L_T = sum(local_w.get(t["metric_id"], 0.0) * max(0.0, -t["bounded_progress"]) for t in target_progress)
    max_target_regression = max((max(0.0, -t["bounded_progress"]) for t in target_progress), default=0.0)
    target_reversed = any(t["bounded_progress"] < -1e-12 for t in target_progress)
    target_tradeoff = {
        "status": "available" if target_progress else "unavailable",
        "benefit": B_T, "loss": L_T, "reversed": target_reversed,
        "max_regression": max_target_regression,
    }

    return QualityComparison(
        total_delta=total_delta,
        metrics=metric_rows,
        target_progress=target_progress,
        regressions=regressions,
        dimensions=dimensions,
        change_scope=_change_scope(executor_run),
        total_before=s_before,
        total_after=s_after,
        dimension_tradeoffs=dimension_tradeoffs,
        project_tradeoff={"benefit": B_P, "loss": L_P, "max_metric_drop": max_all_drop},
        target_tradeoff=target_tradeoff,
    )
