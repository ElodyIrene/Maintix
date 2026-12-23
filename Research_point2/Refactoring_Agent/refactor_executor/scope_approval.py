"""Scope-approval validation (doc 8): explicit, task/source/path/op-bound authorization."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import _util


def load_approval(path: Optional[Path]) -> Optional[Dict[str, Any]]:
    if path is None or not path.is_file():
        return None
    return _util.read_json(path)


def validate_approval(
    approval: Dict[str, Any],
    task_id: str,
    source_fingerprint: str,
) -> Tuple[List[str], bool, List[str]]:
    """Return (approved_write_paths, allow_new_files, errors)."""
    errors: List[str] = []
    if approval.get("task_id") != task_id:
        errors.append("approval task_id 与当前任务不一致")
    if approval.get("source_fingerprint") != source_fingerprint:
        errors.append("approval source_fingerprint 与当前源码树不一致")

    approved_write_paths: List[str] = []
    allow_new_files = False
    for item in approval.get("approved_paths", []) or []:
        path = item.get("path")
        op = item.get("operation")
        if path:
            approved_write_paths.append(path)
            if op == "create":
                allow_new_files = True
    return approved_write_paths, allow_new_files, errors
