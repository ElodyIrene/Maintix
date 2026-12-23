"""Deterministic safety checks for structured edits (doc 9)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Tuple

from . import _util

_DANGEROUS_PARTS = {"..", ""}


def _safe_relative_path(path: str) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(path, str) or not path:
        return None, "空路径"
    if path.startswith("/") or path.startswith("\\") or (len(path) > 1 and path[1] == ":"):
        return None, "拒绝绝对路径"
    parts = [p for p in path.replace("\\", "/").split("/")]
    if any(p in _DANGEROUS_PARTS for p in parts):
        return None, "拒绝 ../ 或空段"
    if not path.endswith(".java"):
        return None, "只允许 .java 文件"
    return path, None


def validate_edit_proposal(
    proposal: Dict[str, Any],
    workspace_root: Path,
    allowed_write_paths: List[str],
    allow_new_files: bool,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (validated_edits, errors). Never touches the filesystem except to hash."""
    errors: List[Dict[str, Any]] = []
    validated: List[Dict[str, Any]] = []

    for edit in proposal.get("edits", []):
        op = edit.get("operation")
        if op not in ("modify", "create"):
            errors.append({"path": edit.get("path"), "error": f"非法 operation: {op!r}"})
            continue
        rel, err = _safe_relative_path(edit.get("path", ""))
        if err:
            errors.append({"path": edit.get("path"), "error": err})
            continue

        if op == "create":
            if not allow_new_files:
                errors.append({"path": rel, "error": "未授权新建文件"})
                continue
            if rel not in allowed_write_paths:
                errors.append({"path": rel, "error": "新建路径未在审批范围内"})
                continue
            if (workspace_root / rel).exists():
                errors.append({"path": rel, "error": "新建文件已存在"})
                continue
            validated.append({"path": rel, "operation": "create", "replacement_text": edit.get("replacement_text", "")})
            continue

        # modify
        if rel not in allowed_write_paths:
            errors.append({"path": rel, "error": "写入路径未在授权范围内"})
            continue
        target = workspace_root / rel
        if not target.is_file():
            errors.append({"path": rel, "error": "目标文件不存在"})
            continue
        actual_hash = _util.sha256_file(target)
        if edit.get("base_sha256") != actual_hash:
            errors.append({"path": rel, "error": f"base_sha256 不匹配（expected {edit.get('base_sha256')} actual {actual_hash}）"})
            continue
        match_text = edit.get("match_text")
        if not isinstance(match_text, str) or not match_text:
            errors.append({"path": rel, "error": "match_text 为空"})
            continue
        content = target.read_text(encoding="utf-8")
        occurrences = content.count(match_text)
        expected = int(edit.get("expected_occurrences", 1))
        if occurrences != expected:
            errors.append({"path": rel, "error": f"match_text 出现 {occurrences} 次，期望 {expected} 次"})
            continue
        validated.append({
            "path": rel, "operation": "modify",
            "base_sha256": actual_hash,
            "match_text": match_text,
            "replacement_text": edit.get("replacement_text", ""),
        })

    return validated, errors
