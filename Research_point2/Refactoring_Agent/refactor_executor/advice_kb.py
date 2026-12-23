"""Refactoring advice knowledge base (B 方案词表) loader + guidance builder.

The authoritative knowledge base lives in
``Refactoring_Agent/refactoring_advice.json``. Module 1 stores only the compact
``metrics[id].summary`` in ``metric_evidence[].refactoring_advice`` (to keep the
task JSON small); this module expands it into the full per-metric block
(``problem_meaning / cases[].advice / checks / pitfalls / risk``) for module 2's
prompt context.

``strategy_key=null`` advice entries are text-only guidance and never a
machine-validated strategy; the machine-validated vocabulary is
``schemas.REFACTORING_STRATEGY_VOCABULARY`` (the 19 B-scheme keys).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from . import _util

_DEFAULT_KB_PATH = Path(__file__).resolve().parents[1] / "refactoring_advice.json"

_cache: Dict[Path, Optional[Dict[str, Any]]] = {}


def load_advice_kb(path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Load the knowledge base (cached per path; returns None if missing/invalid)."""
    p = path or _DEFAULT_KB_PATH
    if p in _cache:
        return _cache[p]
    kb: Optional[Dict[str, Any]] = None
    if p.is_file():
        try:
            data = _util.read_json(p)
            if isinstance(data, dict):
                kb = data
        except Exception:
            kb = None
    _cache[p] = kb
    return kb


def metric_block(kb: Optional[Dict[str, Any]], metric_id: str) -> Optional[Dict[str, Any]]:
    """Return the full per-metric advice block, or None if absent."""
    if not kb:
        return None
    metrics = kb.get("metrics")
    if not isinstance(metrics, dict):
        return None
    block = metrics.get(metric_id)
    return block if isinstance(block, dict) else None


def _trim_block(block: Dict[str, Any]) -> Dict[str, Any]:
    """Keep the fields module 2's prompt uses (doc 4.5: problem_meaning /
    cases[].advice / checks / pitfalls / risk)."""
    return {
        "problem_meaning": block.get("problem_meaning"),
        "result_indication": block.get("result_indication"),
        "trigger_policy": block.get("trigger_policy"),
        "default_risk": block.get("default_risk"),
        "summary": block.get("summary"),
        "cases": block.get("cases"),
        "checks": block.get("checks"),
        "pitfalls": block.get("pitfalls"),
    }


def build_refactoring_guidance(
    metric_evidence: List[Dict[str, Any]],
    kb_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Expand ``metric_evidence`` into ``{metric_id: full_advice_block}``.

    Falls back to the compact summary already carried in the evidence when the
    metric is absent from the knowledge base (never invents advice).
    """
    kb = load_advice_kb(kb_path)
    guidance: Dict[str, Any] = {}
    for e in metric_evidence or []:
        mid = e.get("metric_id")
        if not mid:
            continue
        block = metric_block(kb, mid)
        if block is None:
            guidance[mid] = {"summary": e.get("refactoring_advice")}
            continue
        guidance[mid] = _trim_block(block)
    return guidance
