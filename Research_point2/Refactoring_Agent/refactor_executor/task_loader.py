"""Load and validate a Module-1 task + its upstream manifests (doc 4.2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from . import _util
from .errors import UpstreamError
from .schemas import Diagnostics, TaskEvidence


def load_locator_manifest(locator_dir: Path) -> Dict[str, Any]:
    p = locator_dir / "manifest.json"
    if not p.is_file():
        raise UpstreamError(f"locator 缺 manifest.json: {p}")
    return _util.read_json(p)


def load_task(
    locator_dir: Path,
    task_id: Optional[str],
    allow_low_confidence: bool,
    diag: Diagnostics,
) -> TaskEvidence:
    manifest = load_locator_manifest(locator_dir)
    status = manifest.get("status")
    if status == "no_eligible_targets":
        raise UpstreamError("模块一无合格目标（no_eligible_targets）")
    if status == "low_confidence" and not allow_low_confidence:
        raise UpstreamError("模块一结果为 low_confidence；需 --allow-low-confidence 才能继续")

    tasks_file = locator_dir / "refactoring_tasks.json"
    if not tasks_file.is_file():
        raise UpstreamError(f"locator 缺 refactoring_tasks.json: {tasks_file}")
    tasks_doc = _util.read_json(tasks_file)
    tasks = tasks_doc.get("tasks", [])
    if not tasks:
        raise UpstreamError("refactoring_tasks.json 无任务")

    if task_id is not None:
        selected = next((t for t in tasks if t.get("task_id") == task_id), None)
        if selected is None:
            raise UpstreamError(f"任务 ID 不存在: {task_id}")
    else:
        # default: first executable Top-K task
        selected = next((t for t in tasks if t.get("target", {}).get("executable")), None)
        if selected is None:
            selected = tasks[0]
            diag.warn("NO_EXECUTABLE_TASK", "无 executable 任务，回退首个任务（离线模式）")

    target = selected.get("target", {})
    evidence = selected.get("metric_evidence")
    if not isinstance(evidence, list) or not evidence:
        raise UpstreamError(f"任务 {selected.get('task_id')} 缺 metric_evidence")

    entity_id = target.get("entity_id")
    qualified_name = target.get("qualified_name")
    relative_file = target.get("relative_file")
    if not entity_id or not qualified_name:
        raise UpstreamError(f"任务 {selected.get('task_id')} 缺 entity_id/qualified_name")

    return TaskEvidence(
        task_id=selected["task_id"],
        rank=selected.get("rank", 0),
        entity_id=entity_id,
        qualified_name=qualified_name,
        relative_file=relative_file,
        start_line=target.get("start_line"),
        end_line=target.get("end_line"),
        executable=bool(target.get("executable")),
        main_dimension=selected.get("main_dimension"),
        source_sha256=target.get("source_sha256"),
        source_fingerprint=target.get("source_fingerprint"),
        metric_evidence=evidence,
        scores=selected.get("scores", {}),
        related_classes=selected.get("related_classes", []),
        explanation=selected.get("explanation", ""),
        raw=selected,
    )
