"""Stage D — deterministic joint ranking.

``P(c) = a*normQ + b*normN + g*normH - d*normR`` with configurable weights.
In *full* mode the configured coefficients are used verbatim (the config default
``0.60 / 0.30 / 0.00 / -0.10``, matching ``config/default.yaml``). On
degradation, unavailable features are zeroed and the remaining *positive*
coefficients are renormalized to sum to 1 ("keep relative proportions"); the
risk penalty keeps its configured magnitude when ``R`` is available, else 0.

Tie-break order: ``P`` desc -> ``Q_raw`` desc -> abnormal-metric count desc ->
``entity_id`` ascending (Unicode). Deterministic; no set-iteration ordering.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .schemas import Diagnostics


def effective_ranking_weights(
    availability: Dict[str, str], config: Dict[str, Any]
) -> Tuple[Dict[str, float], str]:
    r_cfg = config["ranking"]
    alpha = float(r_cfg.get("quality_weight", 0.60))
    beta = float(r_cfg.get("neighbor_risk_weight", 0.30))
    gamma = float(r_cfg.get("impact_weight", 0.00))
    delta = float(r_cfg.get("modification_risk_penalty", 0.10))

    q_ok = availability.get("Q") == "available"
    n_ok = availability.get("N") == "available"
    h_ok = availability.get("H") == "available"
    r_ok = availability.get("R") in ("available", "loc_only")

    a = alpha if q_ok else 0.0
    b = beta if n_ok else 0.0
    g = gamma if h_ok else 0.0
    d = delta if r_ok else 0.0

    degraded = (not q_ok) or (not n_ok) or (not h_ok) or (not r_ok)
    if degraded:
        pos_sum = a + b + g
        if pos_sum > 0:
            a, b, g = a / pos_sum, b / pos_sum, g / pos_sum

    closed = []
    if not n_ok:
        closed.append("N")
    if not h_ok:
        closed.append("H")
    if not r_ok:
        closed.append("R")
    if not q_ok:
        closed.append("Q")

    mode = "none" if not degraded else ("quality_only" if (not n_ok and not h_ok and not r_ok) else "degraded_" + "_".join(closed))

    return {"Q": a, "N": b, "H": g, "R": d}, mode


def rank_candidates(
    candidate_ids: List[str],
    features_by_id: Dict[str, Dict[str, Any]],
    q_raw: Dict[str, float],
    violation_count: Dict[str, int],
    config: Dict[str, Any],
    availability: Dict[str, str],
    diag: Diagnostics,
) -> Tuple[List[Dict[str, Any]], Dict[str, float], str]:
    weights, mode = effective_ranking_weights(availability, config)
    tie_eps = float(config["ranking"].get("tie_epsilon", 1e-9))

    scored = []
    for cid in candidate_ids:
        f = features_by_id.get(cid, {}).get("normalized", {})
        p = (
            weights["Q"] * f.get("Q", 0.0)
            + weights["N"] * f.get("N", 0.0)
            + weights["H"] * f.get("H", 0.0)
            - weights["R"] * f.get("R", 0.0)
        )
        scored.append(
            {
                "entity_id": cid,
                "priority_score": p,
                "q_raw": q_raw.get(cid, 0.0),
                "abnormal_metric_count": violation_count.get(cid, 0),
                "component_values": {
                    "Q_raw": q_raw.get(cid, 0.0),
                    "N_raw": features_by_id.get(cid, {}).get("n_raw", 0.0),
                    "H_raw": features_by_id.get(cid, {}).get("h_raw", 0.0),
                    "R_raw": features_by_id.get(cid, {}).get("r_raw", 0.0),
                },
                "normalized_components": dict(f),
            }
        )

    def sort_key(r):
        return (-r["priority_score"], -r["q_raw"], -r["abnormal_metric_count"], r["entity_id"])

    scored.sort(key=sort_key)

    for i, r in enumerate(scored, 1):
        r["rank"] = i

    return scored, weights, mode
