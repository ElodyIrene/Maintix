"""Resolve a class FQN / task target to a real Java source file in --project."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .errors import UpstreamError
from .schemas import Diagnostics, TaskEvidence


def _fqn_to_relative_path(qualified_name: str) -> str:
    parts = qualified_name.split(".")
    # strip inner-class / anonymous suffix after '$'
    last = parts[-1].split("$")[0]
    return "src/main/java/" + "/".join(parts[:-1] + [last]) + ".java"


def resolve_target_file(project_dir: Path, task: TaskEvidence, diag: Diagnostics) -> Path:
    """Return the canonical absolute path of the target .java file."""
    rel = task.relative_file
    if rel:
        p = (project_dir / rel).resolve()
        if p.is_file():
            return p
        diag.warn("TARGET_FILE_MISSING", f"任务 relative_file 不存在，改用 FQN 推导", relative_file=rel)
    derived = _fqn_to_relative_path(task.qualified_name)
    p = (project_dir / derived).resolve()
    if p.is_file():
        diag.warn("TARGET_FILE_DERIVED", f"目标文件按 FQN 推导", relative_file=derived)
        return p
    raise UpstreamError(f"无法定位目标类源码: {task.qualified_name}（{task.relative_file or derived}）")


def ensure_within_project(project_root: Path, path: Path) -> None:
    """Reject paths escaping the project root (symlink-resolved)."""
    try:
        root = project_root.resolve()
        p = path.resolve()
    except OSError:
        raise UpstreamError(f"无法解析路径: {path}")
    if root != p and root not in p.parents:
        raise UpstreamError(f"路径越界: {path}")
