"""Six-key cross-module lineage validation (doc 1.2 / 5.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from . import _util
from .errors import LineageError, ParameterMismatchError
from .schemas import Diagnostics, LineageInfo


def _load_manifest(dir: Path) -> Dict[str, Any]:
    p = dir / "manifest.json"
    if not p.is_file():
        raise LineageError(f"缺 manifest.json: {p}")
    return _util.read_json(p)


def validate_lineage(
    executor_run: Path,
    baseline_adapter: Path,
    baseline_locator: Path,
    param_dir: Path,
    diag: Diagnostics,
) -> LineageInfo:
    exec_manifest = _load_manifest(executor_run)
    adapter_manifest = _load_manifest(baseline_adapter)
    locator_manifest = _load_manifest(baseline_locator)

    # executor must be candidate_ready (or a handled non-evaluable state)
    status = exec_manifest.get("status")
    if status != "candidate_ready":
        raise LineageError(f"executor 状态非 candidate_ready: {status}")

    task_id = exec_manifest.get("task_id")
    candidate_manifest_path = executor_run / "candidate_manifest.json"
    if not candidate_manifest_path.is_file():
        raise LineageError("executor 缺 candidate_manifest.json")
    cm = _util.read_json(candidate_manifest_path)
    candidate_id = cm.get("candidate_id")

    # selected task vs locator task
    selected = _util.read_json(executor_run / "selected_task.json") if (executor_run / "selected_task.json").is_file() else {}
    locator_tasks = _util.read_json(baseline_locator / "refactoring_tasks.json")
    loc_task = next((t for t in locator_tasks.get("tasks", []) if t.get("task_id") == task_id), None)
    if loc_task is None:
        raise LineageError(f"baseline locator 无 task_id={task_id}")

    # parameter fingerprint: baseline adapter must match --params
    adapter_params = adapter_manifest.get("inputs", {}).get("params_sha256")
    mmi_config = _util.read_json(baseline_adapter / "mmi_config.snapshot.json")
    adapter_params = adapter_params or mmi_config.get("parameter_fingerprint")
    actual_params = _util.params_fingerprint(param_dir)
    if adapter_params and adapter_params != actual_params:
        raise ParameterMismatchError(
            f"baseline adapter parameter_fingerprint 与 --params 不一致（{adapter_params[:12]}… vs {actual_params[:12]}…）"
        )

    target = loc_task.get("target", {})
    info = LineageInfo(
        task_id=task_id,
        candidate_id=candidate_id,
        adapter_source_fingerprint=(adapter_manifest.get("project") or {}).get("source_fingerprint"),
        parameter_fingerprint=actual_params,
        target_entity_id=target.get("entity_id", ""),
        target_source_sha256=target.get("source_sha256"),
        baseline_source_fingerprint=(adapter_manifest.get("project") or {}).get("source_fingerprint"),
    )

    # candidate target file hash must still match (STALE protection)
    candidate_workspace = executor_run / "workspace" / "candidate"
    if info.target_source_sha256 and target.get("relative_file"):
        p = candidate_workspace / target["relative_file"]
        if p.is_file():
            actual = _util.sha256_file(p)
            if actual != info.target_source_sha256:
                diag.warn("TARGET_SOURCE_CHANGED", "candidate 目标文件 hash 与 locator 任务不一致", task_id=task_id)
        else:
            diag.warn("TARGET_SOURCE_MISSING", "candidate 目标文件缺失", relative_file=target.get("relative_file"))

    return info
