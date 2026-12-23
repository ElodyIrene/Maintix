"""Export ``ranked_targets.json`` and ``refactoring_tasks.json``.

Deterministic, evidence-only. No invented metric values, dependencies, line
numbers, or advice. ``executable`` is false when there is no project root or
the source path is not ``verified``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .schemas import DIMENSION_ORDER, BundleData, Diagnostics, MetricRegistryEntry


def _main_dimension(violations: List[Dict[str, Any]], registry_by_id: Dict[str, MetricRegistryEntry]) -> Optional[str]:
    dim_sum: Dict[str, float] = {}
    for v in violations:
        dim = registry_by_id.get(v["metric_id"])
        if dim is None or dim.quality_dimension is None:
            continue
        d = dim.quality_dimension
        dim_sum[d] = dim_sum.get(d, 0.0) + v["attributed_loss"]
    if not dim_sum:
        return None
    return max(dim_sum, key=lambda d: (dim_sum[d], -DIMENSION_ORDER.index(d)))


def _explanation(entity_name: str, violations: List[Dict[str, Any]], main_dim: Optional[str],
                 n_neighbors: int, n_dependents: int) -> str:
    metrics = ", ".join(v["metric_id"] for v in violations)
    total = sum(v["attributed_loss"] for v in violations)
    return (
        f"{entity_name} 在类级核心指标 [{metrics}] 上按研究点一阈值规则被判为异常，"
        f"分摊质量损失合计 {total:.8f}；主要质量维度为 {main_dim or 'unknown'}；"
        f"可信依赖图中关联类 {n_neighbors} 个、被依赖类 {n_dependents} 个。"
        f"（该分摊用于定位，不等于重构后的 MMI+ 实际变化。）"
    )


def build_ranked_targets(
    ranked: List[Dict[str, Any]],
    attribution_by_id: Dict[str, Dict[str, Any]],
    entities_by_id: Dict[str, Dict[str, Any]],
    graph_features_by_id: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    rows = []
    for r in ranked:
        cid = r["entity_id"]
        ent = entities_by_id.get(cid, {})
        attr = attribution_by_id.get(cid, {})
        src = ent.get("source", {}) or {}
        rows.append(
            {
                "entity_id": cid,
                "qualified_name": ent.get("qualified_name"),
                "rank": r["rank"],
                "priority_score": r["priority_score"],
                "Q_raw": r["component_values"]["Q_raw"],
                "N_raw": r["component_values"]["N_raw"],
                "H_raw": r["component_values"]["H_raw"],
                "R_raw": r["component_values"]["R_raw"],
                "component_values": r["component_values"],
                "normalized_components": r["normalized_components"],
                "violations": attr.get("violations", []),
                "editable": src.get("path_status") == "verified",
                "data_quality_flags": graph_features_by_id.get(cid, {}).get("data_quality_flags", []),
            }
        )
    return {
        "schema_version": "1.0",
        "targets": rows,
    }


def build_tasks(
    ranked: List[Dict[str, Any]],
    top_k: int,
    attribution_by_id: Dict[str, Dict[str, Any]],
    entities_by_id: Dict[str, Dict[str, Any]],
    graph_features_by_id: Dict[str, Dict[str, Any]],
    registry_by_id: Dict[str, MetricRegistryEntry],
    metric_losses: Dict[str, float],
    bundle: BundleData,
    diag: Diagnostics,
    locator_run_id: str = "",
) -> Dict[str, Any]:
    tasks: List[Dict[str, Any]] = []
    for r in ranked[:top_k]:
        cid = r["entity_id"]
        ent = entities_by_id.get(cid, {})
        src = ent.get("source", {}) or {}
        violations = attribution_by_id.get(cid, {}).get("violations", [])

        project_root = (bundle.manifest.get("project") or {}).get("root")
        executable = bool(project_root) and src.get("path_status") == "verified"

        evidence = []
        for v in violations:
            mid = v["metric_id"]
            advice = registry_by_id.get(mid).refactoring_advice if registry_by_id.get(mid) else None
            entry = registry_by_id.get(mid)
            evidence.append(
                {
                    "metric_id": mid,
                    "raw_value": v["raw_value"],
                    "threshold": v["threshold"],
                    "threshold_comparator": v.get("threshold_comparator"),
                    "abnormal": v["abnormal"],
                    "normalized_excess": v["normalized_excess"],
                    "metric_loss": metric_losses.get(mid, 0.0),
                    "attributed_loss": v["attributed_loss"],
                    "result_indication": entry.result_indication if entry else None,
                    "refactoring_advice": advice,
                }
            )
        # quality objectives: metric ids by attributed_loss desc
        evidence_sorted = sorted(evidence, key=lambda e: -e["attributed_loss"])
        quality_objectives = [e["metric_id"] for e in evidence_sorted]

        main_dim = _main_dimension(violations, registry_by_id)

        gf = graph_features_by_id.get(cid, {})
        neighbors = gf.get("neighbors", [])
        in_dependents = gf.get("in_dependents", [])

        related = []
        for n in neighbors[:10]:
            related.append(
                {
                    "entity_id": n,
                    "qualified_name": entities_by_id.get(n, {}).get("qualified_name"),
                }
            )

        tasks.append(
            {
                "task_id": f"locator-{r['rank']:04d}",
                "rank": r["rank"],
                "target": {
                    "entity_type": "class",
                    "entity_id": cid,
                    "qualified_name": ent.get("qualified_name"),
                    "relative_file": src.get("relative_path"),
                    "source_sha256": src.get("sha256"),
                    "source_fingerprint": (bundle.manifest.get("project") or {}).get("source_fingerprint"),
                    "start_line": src.get("start_line"),
                    "end_line": src.get("end_line"),
                    "executable": executable,
                },
                "main_dimension": main_dim,
                "metric_evidence": evidence_sorted,
                "scores": {
                    "q_raw": r["component_values"]["Q_raw"],
                    "n_raw": r["component_values"]["N_raw"],
                    "h_raw": r["component_values"]["H_raw"],
                    "r_raw": r["component_values"]["R_raw"],
                    "priority": r["priority_score"],
                    "normalized_components": r["normalized_components"],
                },
                "related_classes": related,
                "constraints": {
                    "preserve_external_behavior": True,
                    "scope": "class",
                    "quality_objectives": quality_objectives,
                    "do_not_assume_expected_gain": True,
                },
                "explanation": _explanation(ent.get("qualified_name", cid), violations, main_dim, len(neighbors), len(in_dependents)),
            }
        )

    status = "success" if tasks else "no_eligible_targets"
    return {
        "schema_version": "1.0",
        "source_adapter_run_id": bundle.adapter_run_id,
        "source_fingerprint": (bundle.manifest.get("project") or {}).get("source_fingerprint"),
        "source_parameter_fingerprint": bundle.parameter_fingerprint,
        "locator_run_id": locator_run_id,
        "status": status,
        "tasks": tasks,
    }


def build_explanation_text(tasks_doc: Dict[str, Any], manifest: Dict[str, Any]) -> str:
    """Human-readable breakdown of the Top-K tasks (``--explain``)."""
    lines: List[str] = []
    lines.append("Refactoring target locator — 逐项解释")
    lines.append(f"run_id={manifest.get('run_id')}  status={manifest.get('status')}  "
                 f"candidates={manifest.get('candidate_count')}  tasks={manifest.get('task_count')}")
    lines.append("")
    for t in tasks_doc.get("tasks", []):
        tg = t["target"]
        s = t["scores"]
        lines.append(f"#{t['rank']}  {tg['qualified_name']}  主要维度: {t['main_dimension']}")
        lines.append(
            f"   优先级分 P={s['priority']:.8f}  "
            f"(Q_raw={s['q_raw']:.6f}, N_raw={s['n_raw']:.6f}, H_raw={s['h_raw']:.6f}, R_raw={s['r_raw']:.6f})"
        )
        lines.append(f"   归一化分量: {s['normalized_components']}")
        if t["metric_evidence"]:
            lines.append("   异常指标证据:")
            for e in t["metric_evidence"]:
                cmp_sym = e.get("threshold_comparator") or (">" if e["raw_value"] > e["threshold"] else "<")
                lines.append(
                    f"     - {e['metric_id']}: raw={e['raw_value']} {cmp_sym} threshold={e['threshold']}"
                    f"  (归一超幅={e['normalized_excess']:.4f}, 分摊损失={e['attributed_loss']:.6f})"
                )
        if t["related_classes"]:
            names = ", ".join(rc["qualified_name"] for rc in t["related_classes"][:10])
            lines.append(f"   关联类({len(t['related_classes'])}): {names}")
        lines.append(f"   说明: {t['explanation']}")
        lines.append("")
    return "\n".join(lines)
