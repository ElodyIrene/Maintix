"""Shared helpers: JSON IO, hashing, params fingerprint (matches Adapter)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict

CSV_NAMES = ("thresholds.csv", "weights.csv", "score_table.csv")

# Keep in sync with refactor_executor._util (module 2): these constants define
# the canonical source-tree fingerprint consumed by the module-2 feedback loader.
_SKIP_DIRS = {".git", ".idea", "target", "build", "node_modules", ".gradle", "out", "__pycache__"}
_SKIP_EXT = {".class", ".jar", ".war", ".zip", ".png", ".jpg", ".jpeg", ".gif", ".ico"}


def read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_ignored(rel: Path) -> bool:
    return any(part in _SKIP_DIRS for part in rel.parts) or rel.suffix.lower() in _SKIP_EXT


def source_tree_fingerprint(root: Path) -> str:
    """Deterministic fingerprint over source files (skips VCS/build/secret noise).

    Must match ``refactor_executor._util.source_tree_fingerprint`` exactly so
    ``next_baseline.source_fingerprint`` compares equal against the tree the
    module-2 feedback loader actually receives via ``--project``.
    """
    files = sorted(p for p in root.rglob("*") if p.is_file() and not _is_ignored(p.relative_to(root)))
    h = hashlib.sha256()
    for p in files:
        rel = p.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\x00")
        h.update(p.read_bytes())
        h.update(b"\x00")
    return h.hexdigest()


def params_fingerprint(param_dir: Path) -> str:
    """Same combined fingerprint as Agent_Adapter.config_snapshot (name + sha256)."""
    h = hashlib.sha256()
    for name in CSV_NAMES:
        p = param_dir / name
        h.update(name.encode("utf-8"))
        h.update(b"\x00")
        if p.is_file():
            h.update(sha256_file(p).encode("utf-8"))
        else:
            h.update(b"<missing>")
        h.update(b"\x00")
    return h.hexdigest()


def policy_fingerprint(config: Dict[str, Any]) -> str:
    """Fingerprint of the control-policy configuration (distinct from the frozen
    MMI+ parameter fingerprint). Covers the sections that shape decisions."""
    blob = json.dumps(
        {
            "quality": config.get("quality", {}),
            "change_scope": config.get("change_scope", {}),
            "adaptive_control": config.get("adaptive_control", {}),
            "behavior": config.get("behavior", {}),
        },
        sort_keys=True, ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
