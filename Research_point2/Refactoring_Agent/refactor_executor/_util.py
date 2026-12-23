"""Shared helpers: safe JSON, hashing, source-tree fingerprint."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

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


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_ignored(rel: Path) -> bool:
    return any(part in _SKIP_DIRS for part in rel.parts) or rel.suffix.lower() in _SKIP_EXT


def source_tree_fingerprint(root: Path) -> str:
    """Deterministic fingerprint over source files (skips VCS/build/secret noise).

    Canonical for module 2; module 3 must reuse this exact function when
    producing ``next_baseline.source_fingerprint`` so hashes remain comparable.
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


def git_head(root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None
