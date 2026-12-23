"""validate-result for a feedback-run directory."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from . import _util


def validate_result(result_dir: str | Path) -> Dict[str, Any]:
    result_dir = Path(result_dir)
    problems: List[str] = []
    manifest = _util.read_json(result_dir / "manifest.json") if (result_dir / "manifest.json").is_file() else {}
    status = manifest.get("status")

    for name in ("manifest.json", "lineage.json", "behavior_result.json", "control_decision.json", "diagnostics.json"):
        if not (result_dir / name).is_file():
            problems.append(f"缺输出文件: {name}")

    if status in ("accepted", "rejected", "stalled") and not (result_dir / "quality_comparison.json").is_file():
        problems.append("质量决策缺 quality_comparison.json")

    fb_path = result_dir / "iteration_feedback.json"
    if fb_path.is_file():
        fb = _util.read_json(fb_path)
        for key in ("feedback_type", "task_id", "decision"):
            if key not in fb:
                problems.append(f"iteration_feedback 缺字段: {key}")

    return {"schema_version": "1.0", "status": status, "valid": not problems, "problems": problems}
