"""Export MMI+ scores as ``mmi_scores.json`` using only the legacy engine.

Values come from ``origin_calculate`` (total, per-metric score, metric feature
value) and ``get_construct_res`` (weights, thresholds, score table) — the exact
functions the legacy ``score`` command runs. The class-level abnormal-count /
denominator are recomputed with the *same* counting rule as ``Metric_RES`` and
verified item-by-item against the legacy ratio before being exported.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .constants import SCHEMA_VERSION
from .diagnostics import Diagnostics


def _recompute_class_stats(
    metric_path: Path,
    class_metric_list: List[str],
    threshold_res: Dict[str, float],
    higher_better: set,
) -> Dict[str, Dict[str, Any]]:
    with open(metric_path, "r", encoding="utf-8") as f:
        metrics = json.load(f)

    class_num = 0
    over = {m: 0 for m in class_metric_list}

    for module_data in metrics.get("modules", {}).values():
        for ckey, cdata in module_data.get("classes", {}).items():
            class_num += 1
            for metric in class_metric_list:
                if metric in cdata and metric in threshold_res:
                    value = cdata[metric]
                    threshold = threshold_res[metric]
                    if metric in higher_better:
                        if value < threshold:
                            over[metric] += 1
                    else:
                        if value > threshold:
                            over[metric] += 1

    out = {}
    for metric in class_metric_list:
        out[metric] = {
            "abnormal_class_count": over[metric],
            "class_denominator": class_num,
            "threshold_comparator": "<" if metric in higher_better else ">",
        }
    return out


def build_mmi_scores(
    extracted: Dict[str, Any],
    constants_info: Dict[str, Any],
    metric_path: Path,
    parameter_fingerprint: str,
    diag: Diagnostics,
) -> Dict[str, Any]:
    total_score = extracted["total_score"]
    score_dict = extracted["score_dict"]
    metric_res = extracted["metric_res"]
    weight_res = extracted["weight_res"]
    threshold_res = extracted["threshold_res"]

    project_list = set(constants_info["project_metric_list"])
    class_list = list(constants_info["class_metric_list"])
    higher_better = set(constants_info["higher_is_better"])

    class_stats = _recompute_class_stats(metric_path, class_list, threshold_res, higher_better)

    metric_entries: List[Dict[str, Any]] = []
    recomputed_total = 0.0
    for metric in constants_info["core_metric_list"]:
        scope = "project" if metric in project_list else "class"
        score = score_dict.get(metric)
        weight = weight_res.get(metric)
        value = metric_res.get(metric)
        weighted = (score * weight) if (score is not None and weight is not None) else None
        if weighted is not None:
            recomputed_total += weighted

        entry: Dict[str, Any] = {
            "metric_id": metric,
            "scope": scope,
            "original_metric_value": value,
            "project_feature_value": value,
            "score": score,
            "weight": weight,
            "weighted_score": weighted,
            "mapping_status": "verified" if (score is not None and weight is not None) else "unavailable",
        }
        if scope == "class":
            stats = class_stats.get(metric, {})
            entry["threshold"] = threshold_res.get(metric)
            entry["threshold_comparator"] = stats.get("threshold_comparator")
            entry["abnormal_class_count"] = stats.get("abnormal_class_count")
            entry["class_denominator"] = stats.get("class_denominator")
            # Verify recomputed ratio matches the legacy metric_res exactly.
            denom = stats.get("class_denominator", 0)
            abnormal = stats.get("abnormal_class_count", 0)
            if denom and value is not None:
                legacy_ratio = value
                recomputed_ratio = round(abnormal / denom, 4)
                if not math.isclose(legacy_ratio, recomputed_ratio, rel_tol=1e-6, abs_tol=1e-6):
                    diag.warn(
                        "CLASS_RATIO_MISMATCH",
                        "类级占比重算与旧引擎不一致",
                        metric=metric,
                        legacy=legacy_ratio,
                        recomputed=recomputed_ratio,
                    )
        metric_entries.append(entry)

    if not math.isclose(recomputed_total, total_score, rel_tol=1e-9, abs_tol=1e-9):
        diag.warn(
            "TOTAL_SCORE_MISMATCH",
            "加权分求和与旧引擎总分不一致",
            legacy_total=total_score,
            recomputed_total=recomputed_total,
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "scale": {"min": 0, "max": 10, "higher_is_better": True},
        "total_score": total_score,
        "score_engine": "legacy_MMI_score",
        "parameter_fingerprint": parameter_fingerprint,
        "metrics": metric_entries,
        "calculation_status": "from_legacy_engine",
    }


def verify_against_excel(
    excel_path: Path,
    mmi_scores: Dict[str, Any],
    project_name: str,
) -> Tuple[bool, List[Dict[str, Any]]]:
    """Compare mmi_scores.json against the legacy Excel output. Returns (ok, diffs)."""
    if not excel_path.is_file():
        return False, [{"code": "NO_LEGACY_XLSX", "message": f"缺少旧引擎 Excel: {excel_path}"}]

    df = pd.read_excel(excel_path)
    rows = df[df["project"] == project_name]
    if rows.empty:
        # batch layout: total_MMI.xlsx uses project column; fall back to first row.
        rows = df.head(1)

    if rows.empty:
        return False, [{"code": "NO_PROJECT_ROW", "message": f"Excel 中找不到项目 {project_name}"}]

    row = rows.iloc[0]
    diffs: List[Dict[str, Any]] = []

    excel_total = row.get("MMI_score")
    json_total = mmi_scores["total_score"]
    if not _close(excel_total, json_total):
        diffs.append({"field": "MMI_score", "excel": excel_total, "json": json_total})

    for entry in mmi_scores["metrics"]:
        metric = entry["metric_id"]
        s_key = f"score_{metric}"
        m_key = f"metric_{metric}"
        if s_key in df.columns:
            excel_score = row.get(s_key)
            if not _close(excel_score, entry["score"]):
                diffs.append({"field": s_key, "excel": excel_score, "json": entry["score"]})
        if m_key in df.columns:
            excel_metric = row.get(m_key)
            if not _close(excel_metric, entry["original_metric_value"]):
                diffs.append({"field": m_key, "excel": excel_metric, "json": entry["original_metric_value"]})

    return (len(diffs) == 0), diffs


def _close(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    try:
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    except (ValueError, TypeError):
        return a == b
