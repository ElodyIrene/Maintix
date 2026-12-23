"""Isolated full candidate-copy of the Java project (doc 10.1)."""

from __future__ import annotations

import shutil
from pathlib import Path

from .errors import OutputError

_SKIP_DIRS = {".git", ".idea", "target", "build", "node_modules", ".gradle", "out", "__pycache__"}
_SKIP_FILES = {".env", "credentials.json", "id_rsa", ".gitmodules"}
_SKIP_EXT = {".class", ".jar", ".war", ".zip"}


def create_isolated_copy(project_dir: Path, output_dir: Path) -> Path:
    candidate = output_dir / "workspace" / "candidate"
    if candidate.exists():
        shutil.rmtree(candidate, ignore_errors=True)
    candidate.mkdir(parents=True, exist_ok=True)

    try:
        for item in project_dir.iterdir():
            name = item.name
            if name in _SKIP_DIRS:
                continue
            if name in _SKIP_FILES:
                continue
            if item.is_file() and item.suffix.lower() in _SKIP_EXT:
                continue
            if item.is_symlink():
                raise OutputError(f"拒绝符号链接: {item}")
            dest = candidate / name
            if item.is_dir():
                shutil.copytree(item, dest, symlinks=False, ignore=_copytree_ignore)
            else:
                shutil.copy2(item, dest)
    except (OSError, shutil.Error) as e:
        raise OutputError(f"无法创建隔离副本: {e}")
    return candidate


def _copytree_ignore(directory, names):
    ignored = set()
    for n in names:
        p = Path(directory) / n
        if n in _SKIP_DIRS or n in _SKIP_FILES:
            ignored.add(n)
        elif p.is_file() and p.suffix.lower() in _SKIP_EXT:
            ignored.add(n)
        elif p.is_symlink():
            ignored.add(n)
    return ignored
