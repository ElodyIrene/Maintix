"""Validate a produced adapter bundle for structural and numeric consistency.

Not a full JSON-Schema implementation: it checks the invariants the research
pipeline actually cares about (file presence, required fields, numeric sanity,
entity/edge referential integrity, core-metric set consistency, and parameter
fingerprint agreement with the raw CSV copies).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

from . import _util
from .constants import CORE_METRIC_LIST
from .diagnostics import Diagnostics


def _load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _is_finite_number(v: Any) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return math.isfinite(float(v))
    return False


def validate_bundle(output_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    def err(code: str, message: str, **extra: Any) -> None:
        errors.append({"code": code, "message": message, **extra})

    def warn(code: str, message: str, **extra: Any) -> None:
        warnings.append({"code": code, "message": message, **extra})

    expected_files = [
        "manifest.json",
        "diagnostics.json",
        "project_metrics.json",
        "mmi_scores.json",
        "mmi_config.snapshot.json",
        "entities.json",
        "dependencies.json",
    ]
    for name in expected_files:
        if not (output_dir / name).is_file():
            err("MISSING_OUTPUT", f"缺少输出文件 {name}", file=name)

    doc = {}
    for name in expected_files:
        p = output_dir / name
        if p.is_file():
            try:
                doc[name] = _load_json(p)
            except (json.JSONDecodeError, OSError) as e:
                err("BAD_JSON", f"输出文件无法解析 {name}", file=name, detail=str(e))

    # entities
    entities_doc = doc.get("entities.json")
    if isinstance(entities_doc, dict):
        entities = entities_doc.get("entities", [])
        ids: Dict[str, int] = {}
        for e in entities:
            eid = e.get("entity_id")
            if not isinstance(eid, str) or not eid:
                err("BAD_ENTITY_ID", "实体缺少 entity_id")
                continue
            ids[eid] = ids.get(eid, 0) + 1
        for eid, n in ids.items():
            if n > 1:
                err("DUPLICATE_ENTITY_ID", "实体 ID 重复", entity_id=eid, count=n)

    # dependencies
    deps_doc = doc.get("dependencies.json")
    if isinstance(deps_doc, dict):
        node_set = set(deps_doc.get("nodes", []))
        for edge in deps_doc.get("edges", []):
            src, tgt = edge.get("source"), edge.get("target")
            if src not in node_set:
                err("EDGE_SRC_NOT_IN_NODES", "边起点不在节点集合", source=src)
            if tgt not in node_set:
                err("EDGE_TGT_NOT_IN_NODES", "边终点不在节点集合", target=tgt)
            if src == tgt:
                err("SELF_LOOP_EDGE", "存在类内自环边", source=src)

    # mmi_scores
    scores_doc = doc.get("mmi_scores.json")
    if isinstance(scores_doc, dict):
        metrics = scores_doc.get("metrics", [])
        metric_ids = [m.get("metric_id") for m in metrics if isinstance(m, dict)]
        if len(metric_ids) != len(CORE_METRIC_LIST):
            err("CORE_METRIC_COUNT", "核心指标数量不等于 11", count=len(metric_ids))
        if set(metric_ids) != set(CORE_METRIC_LIST):
            err("CORE_METRIC_SET", "核心指标集合与旧实现不一致", missing=sorted(set(CORE_METRIC_LIST) - set(metric_ids)))
        total = scores_doc.get("total_score")
        if total is not None and not _is_finite_number(total):
            err("BAD_TOTAL_SCORE", "总分不是有限数值", total=total)
        for m in metrics:
            score = m.get("score")
            if score is not None and (not _is_finite_number(score) or score < 0 or score > 10):
                err("BAD_METRIC_SCORE", "指标得分越界", metric=m.get("metric_id"), score=score)
            w = m.get("weight")
            if w is not None and (not _is_finite_number(w) or w < 0 or w > 1):
                err("BAD_METRIC_WEIGHT", "指标权重越界", metric=m.get("metric_id"), weight=w)

    # config snapshot vs raw CSVs fingerprint
    snapshot = doc.get("mmi_config.snapshot.json")
    if isinstance(snapshot, dict):
        fingerprint = snapshot.get("parameter_fingerprint")
        raw_csvs = [output_dir / "raw" / n for n in ("thresholds.csv", "weights.csv", "score_table.csv")]
        if all(p.is_file() for p in raw_csvs):
            actual = _util.combined_params_fingerprint(raw_csvs)
            if fingerprint and fingerprint != actual:
                err("PARAM_FINGERPRINT_MISMATCH", "参数指纹与 raw CSV 不一致", snapshot=fingerprint, actual=actual)

    # manifest input hashes vs raw copies
    manifest = doc.get("manifest.json")
    if isinstance(manifest, dict):
        raw_metric = output_dir / "raw" / "metric.json"
        raw_enre = output_dir / "raw" / "enre.json"
        inputs = manifest.get("inputs", {})
        if raw_metric.is_file() and inputs.get("metric_sha256"):
            actual = _util.sha256_file(raw_metric)
            if inputs["metric_sha256"] != actual:
                err("MANIFEST_METRIC_HASH_MISMATCH", "manifest 度量哈希与 raw 副本不一致")
        if raw_enre.is_file() and inputs.get("enre_sha256"):
            actual = _util.sha256_file(raw_enre)
            if inputs["enre_sha256"] != actual:
                err("MANIFEST_ENRE_HASH_MISMATCH", "manifest ENRE 哈希与 raw 副本不一致")

    return errors, warnings
