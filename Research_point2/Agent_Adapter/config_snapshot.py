"""Freeze the three scoring CSVs and emit ``mmi_config.snapshot.json``.

This module is *evidence*, not training: it copies the provided frozen CSV
bytes, records their sha256, and reads the actual per-metric threshold / weight
/ score-table columns so the exact parameter set of a run is auditable.
"""

from __future__ import annotations

import csv
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import _util
from .constants import SCHEMA_VERSION
from .diagnostics import Diagnostics

CSV_NAMES = ("thresholds.csv", "weights.csv", "score_table.csv")


def _parse_float(s: str) -> Optional[float]:
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _read_thresholds(path: Path) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            metric = row.get("Metric") or row.get("Standard")
            if metric is None:
                continue
            out[metric] = _parse_float(row.get("80% Threshold", row.get("80%Threshold", "")))
    return out


def _read_weights(path: Path) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            metric = row.get("Standard")
            if metric is None:
                continue
            out[metric] = _parse_float(row.get("Weight", ""))
    return out


def _read_score_table(path: Path) -> Dict[str, List[Optional[float]]]:
    out: Dict[str, List[Optional[float]]] = {}
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        cols = [c for c in reader.fieldnames or [] if c != "Standard"]
        for row in reader:
            metric = row.get("Standard")
            if metric is None:
                continue
            out[metric] = [_parse_float(row.get(c, "")) for c in cols]
    return out


def snapshot_params(
    param_dir: Path,
    raw_dir: Path,
    constants_info: Dict[str, Any],
    diag: Diagnostics,
) -> Dict[str, Any]:
    """Copy CSVs into raw_dir and return the snapshot document + fingerprint."""
    raw_dir.mkdir(parents=True, exist_ok=True)

    required = [param_dir / name for name in CSV_NAMES]
    missing = [p.name for p in required if not p.is_file()]
    if missing:
        diag.error("MISSING_PARAM_CSV", "固定参数 CSV 缺失", files=missing)
        return {
            "schema_version": SCHEMA_VERSION,
            "parameter_source": "provided_frozen_csv",
            "files": [],
            "core_metrics": [],
            "metadata_provenance": {},
        }

    file_hashes = {}
    for src in required:
        dst = raw_dir / src.name
        shutil.copyfile(src, dst)
        file_hashes[src.name] = _util.sha256_file(dst)

    fingerprint = _util.combined_params_fingerprint([raw_dir / n for n in CSV_NAMES])

    thresholds = _read_thresholds(raw_dir / "thresholds.csv")
    weights = _read_weights(raw_dir / "weights.csv")
    score_tables = _read_score_table(raw_dir / "score_table.csv")

    core_metric_list: List[str] = constants_info["core_metric_list"]
    project_list = set(constants_info["project_metric_list"])
    higher_better = set(constants_info["higher_is_better"])

    core_metrics = []
    for metric in core_metric_list:
        scope = "project" if metric in project_list else "class"
        direction = "higher_is_better" if metric in higher_better else "lower_is_better"
        entry: Dict[str, Any] = {
            "metric_id": metric,
            "scope": scope,
            "direction": direction,
            "quality_dimension": None,
            "threshold": thresholds.get(metric),
            "weight": weights.get(metric),
            "score_table_ref": metric if metric in score_tables else None,
        }
        if scope == "class" and thresholds.get(metric) is None:
            diag.warn("NO_THRESHOLD", "类级指标缺少阈值", metric=metric)
        if weights.get(metric) is None:
            diag.warn("NO_WEIGHT", "指标缺少权重", metric=metric)
        if metric not in score_tables:
            diag.warn("NO_SCORE_TABLE", "指标缺少打分表", metric=metric)
        core_metrics.append(entry)

    return {
        "schema_version": SCHEMA_VERSION,
        "parameter_source": "provided_frozen_csv",
        "parameter_fingerprint": fingerprint,
        "files": [{"name": name, "sha256": file_hashes[name]} for name in CSV_NAMES],
        "core_metrics": core_metrics,
        "metadata_provenance": {
            "metric_names": "existing_score_implementation",
            "dimension_labels": "not_verified_in_repository",
            "refactoring_advice": "not_required_in_adapter",
        },
    }
