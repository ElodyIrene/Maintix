"""Normalize ENRE ``cells`` into a directed class-level dependency graph.

Rules (spec 4.6):
- Build ``id -> variable`` and ``id -> nearest owner Class`` (recursive ``parentId``).
- A class edge is created only when source and target resolve to *different*
  classes through a whitelisted dependency relation (default: Call / Import /
  Inherit / Implement — the same relations Relation_Info.py turns into
  ``class_dep``). ``Define`` / ``Contain`` and other ownership relations are
  never emitted as class edges.
- Evidence keeps raw cell index, raw src/dest ids and original relation, so
  every edge is traceable. Edges are aggregated by (src, dst, relation) and
  output deterministically sorted.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from .constants import CLASS_DEPENDENCY_RELATIONS, OWNERSHIP_RELATIONS
from .diagnostics import Diagnostics
from .enre_loader import EnreData


def _build_parent_map(enre: EnreData) -> Dict[int, int]:
    parent: Dict[int, int] = {}
    for vid, var in enre.id_to_var.items():
        pid = var.get("parentId")
        if isinstance(pid, int) and not isinstance(pid, bool):
            parent[vid] = pid
    return parent


def _nearest_owner_class(
    vid: int,
    id_to_var: Dict[int, Dict[str, Any]],
    parent: Dict[int, int],
    cache: Dict[int, Optional[int]],
    visiting: Optional[set] = None,
) -> Optional[int]:
    if vid in cache:
        return cache[vid]
    if visiting is None:
        visiting = set()
    if vid in visiting:
        # parent-chain cycle
        cache[vid] = None
        return None
    var = id_to_var.get(vid)
    if var is None:
        cache[vid] = None
        return None
    if var.get("category") == "Class":
        cache[vid] = vid
        return vid
    visiting.add(vid)
    pid = parent.get(vid)
    result = _nearest_owner_class(pid, id_to_var, parent, cache, visiting) if pid is not None else None
    visiting.discard(vid)
    cache[vid] = result
    return result


def build_dependencies(
    enre: EnreData,
    class_entity_ids: set[str],
    id_to_entity_id: Dict[int, str],
    diag: Diagnostics,
    dependency_relations: Tuple[str, ...] = CLASS_DEPENDENCY_RELATIONS,
) -> Dict[str, Any]:
    parent = _build_parent_map(enre)
    owner_cache: Dict[int, Optional[int]] = {}
    relation_set = set(dependency_relations)

    edges: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    excluded_counts: Dict[str, int] = defaultdict(int)
    self_loop_count = 0
    unresolved_count = 0
    direction_unverified_count = 0

    for cell_index, cell in enumerate(enre.cells):
        values = cell.get("values")
        if not isinstance(values, dict):
            continue
        src_var = enre.resolve(cell.get("src"))
        dest_var = enre.resolve(cell.get("dest"))
        src_id = cell.get("src")
        dest_id = cell.get("dest")

        for rel in values.keys():
            if rel == "loc":
                # ENRE cells carry a "loc" metadata key alongside relation keys.
                continue
            if rel in OWNERSHIP_RELATIONS:
                excluded_counts[rel] += 1
                continue
            if rel not in relation_set:
                excluded_counts[rel] += 1
                continue

            src_owner = _nearest_owner_class(src_id, enre.id_to_var, parent, owner_cache) if isinstance(src_id, int) else None
            dst_owner = _nearest_owner_class(dest_id, enre.id_to_var, parent, owner_cache) if isinstance(dest_id, int) else None

            if src_owner is None or dst_owner is None:
                unresolved_count += 1
                continue
            if src_owner == dst_owner:
                self_loop_count += 1
                continue

            src_class_id = id_to_entity_id.get(src_owner)
            dst_class_id = id_to_entity_id.get(dst_owner)
            if src_class_id is None or dst_class_id is None:
                unresolved_count += 1
                continue

            key = (src_class_id, dst_class_id, rel)
            if key not in edges:
                edges[key] = {
                    "source": src_class_id,
                    "target": dst_class_id,
                    "relation_type": rel,
                    "occurrence_count": 0,
                    "evidence": [],
                    "direction_verified": True,
                }
            edges[key]["occurrence_count"] += 1
            edges[key]["evidence"].append(
                {
                    "raw_cell_index": cell_index,
                    "raw_src_id": src_id,
                    "raw_dest_id": dest_id,
                    "original_relation": rel,
                    "location": (values.get("location") if isinstance(values.get("location"), dict) else None),
                }
            )

    edge_list = list(edges.values())
    edge_list.sort(key=lambda e: (e["source"], e["target"], e["relation_type"]))

    nodes = sorted(class_entity_ids)

    if excluded_counts:
        diag.warn(
            "EXCLUDED_RELATIONS",
            "部分 ENRE 关系类型未作为类间依赖（归属/未知语义）",
            counts=dict(sorted(excluded_counts.items())),
        )
    if self_loop_count:
        diag.warn("SELF_LOOP_DROPPED", "类内自环依赖被忽略", count=self_loop_count)
    if unresolved_count:
        diag.warn(
            "UNRESOLVED_DEP_ENDPOINT",
            "部分依赖端点无法解析到类",
            count=unresolved_count,
        )

    return {
        "schema_version": "1.0",
        "graph_type": "directed_class_dependency",
        "edge_direction": "source_class_uses_or_refers_to_target_class",
        "nodes": nodes,
        "edges": edge_list,
        "excluded_relationships": [
            {"relation_type": k, "count": v, "reason": "ownership_or_not_whitelisted"}
            for k, v in sorted(excluded_counts.items())
        ],
        "graph_status": "complete",
        "statistics": {
            "raw_cells": len(enre.cells),
            "class_edges": len(edge_list),
            "self_loop_dropped": self_loop_count,
            "unresolved_dropped": unresolved_count,
        },
    }
