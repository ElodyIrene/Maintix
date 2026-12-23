"""v3.1 — per-Java-file SHA256 + ``source_fingerprint`` for downstream version binding.

``source_fingerprint`` is computed from the *stable-sorted* list of mapped Java
source files as ``sha256(concat("relative_path\\0sha256\\n"))``, never from Git
HEAD alone, so two runs over the same source always agree (POSIX relative
paths, Windows-safe).
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import _util
from .diagnostics import Diagnostics


def _posix(rel: str) -> str:
    return rel.replace("\\", "/")


def build_source_snapshot(
    project_root: Optional[Path],
    relative_paths: List[str],
    diag: Diagnostics,
) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    if project_root is None:
        return None, None

    files: List[Dict[str, Any]] = []
    seen = set()
    for rel in sorted(set(relative_paths)):
        rel = _posix(rel)
        if rel in seen:
            continue
        seen.add(rel)
        p = project_root / rel
        if not p.is_file():
            diag.warn("SOURCE_FILE_MISSING", "映射的源码文件不存在", relative_path=rel)
            continue
        files.append({"relative_path": rel, "sha256": _util.sha256_file(p), "size_bytes": p.stat().st_size})

    if not files:
        return None, None

    h = hashlib.sha256()
    for f in files:
        h.update(f["relative_path"].encode("utf-8"))
        h.update(b"\x00")
        h.update(f["sha256"].encode("utf-8"))
        h.update(b"\n")
    fingerprint = h.hexdigest()

    return {
        "schema_version": "1.0",
        "fingerprint_policy": "analyzed_java_files_v1",
        "source_fingerprint": fingerprint,
        "files": files,
    }, fingerprint
