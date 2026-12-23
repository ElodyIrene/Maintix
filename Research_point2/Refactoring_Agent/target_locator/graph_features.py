"""Stage C — dependency-graph features N / H / R.

Builds a *verified* internal class-dependency graph (deduplicated by endpoint
pair), then computes for each candidate:

- ``N_raw``: mean ``Q_raw`` of adjacent classes (union of in+out neighbours).
- ``H_raw``: ``ln(1 + #in_dependents)`` (1 hop).
- ``R_raw``: ``0.8*log1p(LOC) + 0.2*is_public``; degrades to LOC-only when
  ``is_public`` is unavailable (the adapter does not export modifiers).

All features are min-max normalized over the *same run's* candidate set.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .schemas import Diagnostics


def build_verified_graph(
    dependencies: Dict[str, Any], config: Dict[str, Any], diag: Diagnostics
) -> Tuple[Dict[str, set], Dict[str, set], bool, str]:
    g_cfg = config["graph"]
    edges = dependencies.get("edges", []) if dependencies else []
    graph_status = dependencies.get("graph_status", "unavailable") if dependencies else "unavailable"

    adj_out: Dict[str, set] = {}
    adj_in: Dict[str, set] = {}

    usable = graph_status == "complete" and bool(dependencies)
    for edge in edges:
        src, tgt = edge.get("source"), edge.get("target")
        if not src or not tgt:
            continue
        if src == tgt and g_cfg.get("remove_self_loops", True):
            continue
        if g_cfg.get("verified_edges_only", True) and edge.get("direction_verified") is False:
            usable = False
            continue
        adj_out.setdefault(src, set()).add(tgt)
        adj_in.setdefault(tgt, set()).add(src)

    if not usable:
        diag.warn("GRAPH_UNVERIFIED", "依赖图不可信或缺失，N/H 特征关闭", graph_status=graph_status)
    return adj_out, adj_in, usable, graph_status


def _is_public(entity: Dict[str, Any]) -> Optional[int]:
    attrs = entity.get("attributes", {}) or {}
    ip = attrs.get("is_public")
    if isinstance(ip, bool):
        return 1 if ip else 0
    mod = attrs.get("modifiers")
    if isinstance(mod, str):
        return 1 if "public" in mod.split() else 0
    return None


def _minmax_norm(values: Dict[str, float]) -> Tuple[Dict[str, float], bool]:
    if not values:
        return {}, True
    mn = min(values.values())
    mx = max(values.values())
    if mx - mn <= 1e-12:
        return {k: 0.0 for k in values}, True
    return {k: (v - mn) / (mx - mn) for k, v in values.items()}, False


def compute_graph_features(
    candidate_ids: List[str],
    q_raw: Dict[str, float],
    entity_by_id: Dict[str, Dict[str, Any]],
    dependencies: Dict[str, Any],
    config: Dict[str, Any],
    diag: Diagnostics,
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    adj_out, adj_in, graph_usable, graph_status = build_verified_graph(dependencies, config, diag)

    n_raw: Dict[str, float] = {}
    h_raw: Dict[str, float] = {}
    r_raw: Dict[str, float] = {}
    r_loc_available: Dict[str, bool] = {}
    neighbors_map: Dict[str, List[str]] = {}
    in_dependents_map: Dict[str, List[str]] = {}

    is_public_any = False
    for cid in candidate_ids:
        entity = entity_by_id.get(cid, {})
        neighbors = (adj_out.get(cid, set()) | adj_in.get(cid, set())) - {cid}
        neighbors_map[cid] = sorted(neighbors)
        in_dep = adj_in.get(cid, set())
        in_dependents_map[cid] = sorted(in_dep)

        n_vals = [q_raw.get(n, 0.0) for n in neighbors]
        n_raw[cid] = (sum(n_vals) / len(n_vals)) if n_vals else 0.0
        h_raw[cid] = math.log1p(len(in_dep))

        metrics = entity.get("metrics", {}) or {}
        loc = metrics.get("LOC")
        if isinstance(loc, (int, float)) and not isinstance(loc, bool) and math.isfinite(float(loc)):
            r_loc_available[cid] = True
        else:
            r_loc_available[cid] = False

        is_public = _is_public(entity)
        if is_public is not None:
            is_public_any = True
        r_raw[cid] = (loc if r_loc_available[cid] else None, is_public)

    # R feature: use LOC (+is_public if available); degrade to LOC-only otherwise.
    r_cfg = config["risk_proxy"]
    loc_w = float(r_cfg.get("loc_log_weight", 0.8))
    pub_w = float(r_cfg.get("is_public_weight", 0.2))
    r_available = all(r_loc_available.values()) and bool(candidate_ids)
    use_public = is_public_any and pub_w > 0

    r_final: Dict[str, float] = {}
    for cid in candidate_ids:
        loc_val, is_pub = r_raw[cid]
        if not r_loc_available[cid] or loc_val is None:
            r_final[cid] = 0.0  # will be treated unavailable globally
        else:
            base = math.log1p(max(float(loc_val), 0.0))
            if use_public and is_pub is not None:
                wsum = loc_w + pub_w
                r_final[cid] = (loc_w * base + pub_w * float(is_pub)) / wsum
            else:
                r_final[cid] = base  # renormalized to LOC-only
    if not r_available:
        diag.warn("RISK_FEATURE_UNAVAILABLE", "LOC 缺失，R 特征全局关闭", candidates=len(candidate_ids))

    # normalization over candidates
    norm_q, const_q = _minmax_norm({cid: q_raw.get(cid, 0.0) for cid in candidate_ids})
    norm_n, const_n = _minmax_norm(n_raw)
    norm_h, const_h = _minmax_norm(h_raw)
    norm_r, const_r = _minmax_norm(r_final)

    constant = []
    if const_q:
        constant.append("Q")
    if const_n:
        constant.append("N")
    if const_h:
        constant.append("H")
    if const_r:
        constant.append("R")

    availability: Dict[str, str] = {
        "Q": "available",
        "N": "available" if graph_usable else "unavailable",
        "H": "available" if graph_usable else "unavailable",
        "R": ("loc_only" if r_available and not use_public else "available" if r_available else "unavailable"),
    }

    features: List[Dict[str, Any]] = []
    for cid in candidate_ids:
        features.append(
            {
                "entity_id": cid,
                "q_raw": q_raw.get(cid, 0.0),
                "n_raw": n_raw.get(cid, 0.0),
                "h_raw": h_raw.get(cid, 0.0),
                "r_raw": r_final.get(cid, 0.0),
                "normalized": {
                    "Q": norm_q.get(cid, 0.0),
                    "N": norm_n.get(cid, 0.0),
                    "H": norm_h.get(cid, 0.0),
                    "R": norm_r.get(cid, 0.0),
                },
                "neighbors": neighbors_map[cid],
                "in_dependents": in_dependents_map[cid],
                "risk_proxy": {
                    "loc": (entity_by_id.get(cid, {}).get("metrics", {}) or {}).get("LOC"),
                    "is_public": _is_public(entity_by_id.get(cid, {})),
                    "loc_available": r_loc_available[cid],
                },
            }
        )
    features.sort(key=lambda f: f["entity_id"])

    doc = {
        "schema_version": "1.0",
        "graph_status": graph_status,
        "graph_usable": graph_usable,
        "edge_direction": dependencies.get("edge_direction") if dependencies else None,
        "features": features,
        "constant_features": constant,
        "feature_availability": availability,
    }
    return doc, availability
