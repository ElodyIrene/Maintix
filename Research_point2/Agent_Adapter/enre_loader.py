"""Read ENRE static-analysis JSON.

Verified layout (from Evaluator_Java/Dependency_Analysis/Relation_Info.py)::

    { "schemaVersion": ..., "variables": [...], "cells": [...],
      "entityNum": ..., "relationNum": ..., "categories": [...] }

- ``variables[]`` entries carry ``id``, ``qualifiedName``, ``category``,
  ``parentId``, ``external``, ``File``, ``location`` (``startLine``/``endLine``),
  and other fields.
- ``cells[]`` entries carry ``src``, ``dest`` and ``values`` (a dict whose keys
  are relation types such as ``Contain`` / ``Call`` / ``Import``).

``id`` values equal their position in the ``variables`` list in the real ENRE
output; we still key by ``id`` and fall back to list position so either layout
resolves correctly.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .diagnostics import Diagnostics


@dataclass
class EnreData:
    raw: Dict[str, Any] = field(default_factory=dict)
    variables: List[Dict[str, Any]] = field(default_factory=list)
    cells: List[Dict[str, Any]] = field(default_factory=list)
    id_to_var: Dict[int, Dict[str, Any]] = field(default_factory=dict)

    def resolve(self, identifier: Any) -> Optional[Dict[str, Any]]:
        """Resolve a cell src/dest identifier to a variable dict."""
        if isinstance(identifier, bool):
            return None
        if isinstance(identifier, int):
            if identifier in self.id_to_var:
                return self.id_to_var[identifier]
            if 0 <= identifier < len(self.variables):
                return self.variables[identifier]
            return None
        if isinstance(identifier, str):
            try:
                identifier = int(identifier)
            except (ValueError, TypeError):
                return None
            return self.resolve(identifier)
        return None


def load_enre_json(path: Path) -> tuple[EnreData, Diagnostics]:
    diag = Diagnostics()
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        data = json.load(f)

    if not isinstance(data, dict):
        diag.error("BAD_ENRE_JSON", "ENRE JSON 根节点不是对象")
        return EnreData(), diag

    variables = data.get("variables")
    cells = data.get("cells")
    if not isinstance(variables, list):
        diag.error("BAD_ENRE_VARIABLES", "ENRE 缺少 variables 列表")
        variables = []
    if not isinstance(cells, list):
        diag.error("BAD_ENRE_CELLS", "ENRE 缺少 cells 列表")
        cells = []

    enre = EnreData(raw=data, variables=variables, cells=cells)

    for idx, var in enumerate(variables):
        if not isinstance(var, dict):
            continue
        vid = var.get("id", idx)
        if not isinstance(vid, int) or isinstance(vid, bool):
            diag.warn("BAD_ENRE_ID", "ENRE 变量 id 不是整数，回退到列表下标", index=idx)
            vid = idx
        if vid in enre.id_to_var:
            diag.warn("DUPLICATE_ENRE_ID", "ENRE 变量 id 重复", id=vid)
        enre.id_to_var[vid] = var

    for i, cell in enumerate(cells):
        if not isinstance(cell, dict):
            diag.warn("BAD_ENRE_CELL", "ENRE cell 不是对象", index=i)
            continue
        if "src" not in cell or "dest" not in cell:
            diag.warn("MISSING_CELL_ENDPOINT", "ENRE cell 缺少 src/dest", index=i)

    return enre, diag
