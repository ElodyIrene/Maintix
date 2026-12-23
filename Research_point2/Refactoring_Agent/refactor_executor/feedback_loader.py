"""Load and validate module-3 ``iteration_feedback.json`` (doc 7.2/7.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from . import _util
from .errors import FeedbackMismatchError
from .schemas import Diagnostics, TaskEvidence

_VALID_DECISIONS = {"revise", "stop", "accepted", "rejected"}
_VALID_FEEDBACK_TYPES = {"behavior_repair", "quality_reoptimization"}


def load_feedback(
    feedback_path: Path,
    task: TaskEvidence,
    project_dir: Path,
    diag: Diagnostics,
) -> Dict[str, Any]:
    if not feedback_path.is_file():
        raise FeedbackMismatchError(f"反馈文件不存在: {feedback_path}")
    fb = _util.read_json(feedback_path)

    if fb.get("task_id") != task.task_id:
        raise FeedbackMismatchError("反馈 task_id 与当前任务不一致")
    if fb.get("target_entity_id") != task.entity_id:
        raise FeedbackMismatchError("反馈 target_entity_id 与当前任务不一致")

    decision = fb.get("decision")
    if decision not in _VALID_DECISIONS:
        raise FeedbackMismatchError(f"反馈 decision 非法: {decision!r}")

    feedback_type = fb.get("feedback_type")
    if feedback_type is not None and feedback_type not in _VALID_FEEDBACK_TYPES:
        raise FeedbackMismatchError(f"反馈 feedback_type 非法: {feedback_type!r}")

    # next_baseline fingerprint must match the actual --project tree
    nb = fb.get("next_baseline", {}) or {}
    expected_fp = nb.get("source_fingerprint")
    if expected_fp:
        actual_fp = _util.source_tree_fingerprint(project_dir)
        if expected_fp != actual_fp:
            raise FeedbackMismatchError(
                f"next_baseline.source_fingerprint 与 --project 树指纹不一致（expected={expected_fp[:12]}… actual={actual_fp[:12]}…）"
            )

    return fb
