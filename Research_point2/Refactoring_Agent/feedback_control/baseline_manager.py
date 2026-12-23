"""Accepted-baseline management (reject never overwrites; accept promotes)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


class BaselineManager:
    def __init__(self, initial: Optional[Dict[str, Any]] = None) -> None:
        self.current: Optional[Dict[str, Any]] = initial
        self.lineage: List[Dict[str, Any]] = []

    def select(self, candidate: Dict[str, Any], decision: str, iteration_index: int) -> Dict[str, Any]:
        """Return the baseline to use next; only 'accepted' promotes the candidate."""
        if decision == "accepted":
            prev_fp = (self.current or {}).get("source_fingerprint")
            self.current = candidate
            self.lineage.append({
                "accepted_candidate_id": candidate.get("candidate_id"),
                "parent_source_fingerprint": prev_fp,
                "new_source_fingerprint": candidate.get("source_fingerprint"),
                "mmi_before": candidate.get("mmi_before"),
                "mmi_after": candidate.get("mmi_after"),
                "iteration_index": iteration_index,
            })
        return self.current if self.current is not None else {}
