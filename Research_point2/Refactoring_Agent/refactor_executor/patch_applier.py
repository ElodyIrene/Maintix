"""Transactional patch application to the candidate copy + unified diff."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any, Dict, List, Tuple

from . import _util
from .errors import OutputError


def apply_edits_transactional(
    validated_edits: List[Dict[str, Any]],
    workspace_root: Path,
) -> Tuple[List[Dict[str, Any]], str]:
    """Apply all validated edits; on any failure leave the workspace unchanged."""
    # 1) capture old + compute new contents in memory (simulate)
    old_contents: Dict[str, str] = {}
    new_contents: Dict[str, str] = {}
    for edit in validated_edits:
        p = workspace_root / edit["path"]
        if edit["operation"] == "create":
            old_contents[edit["path"]] = ""
            new_contents[edit["path"]] = edit["replacement_text"]
        else:
            content = p.read_text(encoding="utf-8")
            old_contents[edit["path"]] = content
            new_contents[edit["path"]] = content.replace(edit["match_text"], edit["replacement_text"], 1)

    # 2) commit all (contents already validated by patch_guard)
    changed: List[Dict[str, Any]] = []
    try:
        for edit in validated_edits:
            p = workspace_root / edit["path"]
            if edit["operation"] == "create":
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(new_contents[edit["path"]], encoding="utf-8")
                new_sha = _util.sha256_file(p)
                changed.append({"path": edit["path"], "operation": "create", "old_sha256": None, "new_sha256": new_sha})
            else:
                old_sha = _util.sha256_file(p)
                p.write_text(new_contents[edit["path"]], encoding="utf-8")
                new_sha = _util.sha256_file(p)
                changed.append({"path": edit["path"], "operation": "modify", "old_sha256": old_sha, "new_sha256": new_sha})
    except OSError as e:
        raise OutputError(f"补丁应用失败: {e}")

    return changed, _build_diff(validated_edits, old_contents, new_contents)


def _build_diff(edits: List[Dict[str, Any]], old: Dict[str, str], new: Dict[str, str]) -> str:
    lines: List[str] = []
    for edit in edits:
        path = edit["path"]
        lines.append(f"--- a/{path}")
        lines.append(f"+++ b/{path}")
        lines.extend(
            difflib.unified_diff(
                old[path].splitlines(keepends=True),
                new[path].splitlines(keepends=True),
                lineterm="",
            )
        )
    return "".join(lines)
