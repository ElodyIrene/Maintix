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

    # dimension 2: per-metric score deltas
    metric_rows: List[Dict[str, Any]] = []
    for mid, sb in scores_before.items():
        sa = scores_after.get(mid, sb)
        w = weights.get(mid, 0.0)
        metric_rows.append({
            "metric_id": mid, "weight": w, "score_before": sb, "score_after": sa,
            "score_delta": sa - sb, "weighted_delta": w * (sa - sb) / 10.0,
        })
    metric_rows.sort(key=lambda r: r["metric_id"])

    # dimension 3: target entity abnormal-distance progress
    target = task.get("target", {})
    entity_id = target.get("entity_id")
    scales = _load_scales(baseline_locator)
    dims = _load_dimensions(baseline_locator)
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
        target_progress.append({
            "metric_id": mid, "raw_before": xb, "raw_after": xa, "threshold": tau,
            "scale": scale, "excess_before": eb, "excess_after": ea, "progress": eb - ea,
        })
    target_progress.sort(key=lambda r: r["metric_id"])

    # dimension 4: non-target regressions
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

    # dimension 5: quality dimension gains
    dim_gain: Dict[str, float] = {}
    for mid, sb in scores_before.items():
        d = dims.get(mid)
        if d is None:
            continue
        sa = scores_after.get(mid, sb)
        dim_gain[d] = dim_gain.get(d, 0.0) + weights.get(mid, 0.0) * (sa - sb) / 10.0
    dimensions = [{"name": k, "gain": v} for k, v in sorted(dim_gain.items())]

    return QualityComparison(
        total_delta=total_delta,
        metrics=metric_rows,
        target_progress=target_progress,
        regressions=regressions,
        dimensions=dimensions,
        change_scope=_change_scope(executor_run),
        total_before=s_before,
        total_after=s_after,
    )
