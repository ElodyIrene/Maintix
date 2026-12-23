"""Deterministic orchestration of ``import`` and ``source`` into a data bundle.

The pipeline reuses Research_point1 exclusively through ``legacy_bridge``:
``source`` runs ``metric single`` in an isolated work directory, then both
modes run the frozen ``score`` and reuse the legacy scoring functions. No new
metric or scoring algorithm is implemented here.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import _util
from . import constants
from . import dependency_normalizer
from . import entity_normalizer
from . import legacy_bridge
from . import metric_loader
from . import score_exporter
from . import validator
from . import enre_loader
from . import config_snapshot
from . import source_snapshot
from .constants import ADAPTER_VERSION as __version__
from .diagnostics import Diagnostics
from .errors import (
    AdapterError,
    EnreGenerationError,
    EnvironmentError_,
    OutputError,
    ScoreError,
    UsageError,
    ValidationError,
)

# Files the adapter owns inside an output directory (safe to overwrite with --force).
_OWNED_ARTIFACTS = [
    "manifest.json",
    "diagnostics.json",
    "project_metrics.json",
    "mmi_scores.json",
    "mmi_config.snapshot.json",
    "entities.json",
    "dependencies.json",
]
_OWNED_DIRS = ["raw", "work", "metric_work", "legacy_score_out"]


@dataclass
class AnalyzeResult:
    output_dir: Path
    mode: str
    run_id: str
    status: str
    exit_code: int
    summary: Dict[str, Any] = field(default_factory=dict)


def _infer_project_name(metrics_path: Path) -> str:
    stem = metrics_path.name
    if stem.endswith("_metric.json"):
        stem = stem[: -len("_metric.json")]
    else:
        stem = metrics_path.stem
    return stem or "project"


def _prepare_output_dir(output_dir: Path, force: bool) -> None:
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise OutputError(f"无法创建输出目录 {output_dir}: {e}")

    contents = [p for p in output_dir.iterdir()]
    if contents and not force:
        raise OutputError(
            f"输出目录非空且未指定 --force: {output_dir}（已有 {len(contents)} 个条目）"
        )
    if force:
        for name in _OWNED_ARTIFACTS:
            p = output_dir / name
            if p.is_file():
                p.unlink()
        for name in _OWNED_DIRS:
            p = output_dir / name
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)


def _resolve_rp1_root(rp1_root: Optional[Path]) -> Path:
    root = rp1_root if rp1_root is not None else _util.default_rp1_root()
    if not isinstance(root, Path):
        root = Path(root)
    root = root.resolve()
    problems = legacy_bridge.verify_rp1_root(root)
    if problems:
        raise EnvironmentError_("研究点一目录不可用: " + "; ".join(problems))
    return root


def _git_head(root: Path) -> Optional[str]:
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


_SKIP_DIRS = {".git", ".idea", "target", "build", "node_modules", ".gradle", "out"}


def _source_tree_fingerprint(root: Path) -> Optional[str]:
    try:
        files = sorted(p for p in root.rglob("*") if p.is_file())
    except OSError:
        return None
    h = hashlib.sha256()
    for p in files:
        try:
            rel = p.relative_to(root)
        except ValueError:
            continue
        if any(part in _SKIP_DIRS for part in rel.parts):
            continue
        h.update(rel.as_posix().encode("utf-8"))
        h.update(b"\x00")
        try:
            h.update(p.read_bytes())
        except OSError:
            h.update(b"<unreadable>")
        h.update(b"\x00")
    return h.hexdigest()


def _discover_outputs(metric_work_dir: Path, project_name: str) -> tuple[Path, Path]:
    metric = metric_work_dir / project_name / f"{project_name}_metric.json"
    enre = metric_work_dir / project_name / f"{project_name}_enre.json"
    if metric.is_file() and enre.is_file():
        return metric, enre
    # Fall back to scanning the work tree for the first *_metric.json / *_enre.json.
    metric_files = sorted(metric_work_dir.rglob("*_metric.json"))
    enre_files = sorted(metric_work_dir.rglob("*_enre.json"))
    if not metric_files:
        raise EnreGenerationError(f"未找到 metric 输出（*_metric.json）于 {metric_work_dir}")
    if not enre_files:
        raise EnreGenerationError(f"未找到 enre 输出（*_enre.json）于 {metric_work_dir}")
    return metric_files[0], enre_files[0]


def analyze_existing(
    metrics_path: Path | str,
    enre_path: Path | str,
    param_dir: Path | str,
    output_dir: Path | str,
    project_name: Optional[str] = None,
    project_root: Optional[Path | str] = None,
    rp1_root: Optional[Path | str] = None,
    force: bool = False,
    strict: bool = False,
    emit_legacy_xlsx: bool = True,
    run_id: Optional[str] = None,
) -> AnalyzeResult:
    metrics_path = Path(metrics_path)
    enre_path = Path(enre_path)
    param_dir = Path(param_dir)
    output_dir = Path(output_dir)
    if not metrics_path.is_file():
        raise UsageError(f"度量 JSON 不存在: {metrics_path}")
    if not enre_path.is_file():
        raise UsageError(f"ENRE JSON 不存在: {enre_path}")
    if project_root is not None:
        project_root = Path(project_root)

    rp1_root_resolved = _resolve_rp1_root(Path(rp1_root) if rp1_root else None)
    _prepare_output_dir(output_dir, force)

    if project_name is None:
        project_name = _infer_project_name(metrics_path)
    if run_id is None:
        run_id = f"run-{int(time.time())}"

    try:
        return _build_bundle(
            mode="import",
            metrics_path=metrics_path,
            enre_path=enre_path,
            param_dir=param_dir,
            output_dir=output_dir,
            project_name=project_name,
            project_root=project_root,
            rp1_root=rp1_root_resolved,
            strict=strict,
            run_id=run_id,
        )
    except AdapterError as e:
        _write_failure_artifacts(output_dir, run_id, project_name, "import", e)
        raise


def analyze_source(
    project_dir: Path | str,
    param_dir: Path | str,
    output_dir: Path | str,
    force: bool = False,
    rp1_root: Optional[Path | str] = None,
    strict: bool = False,
    run_id: Optional[str] = None,
) -> AnalyzeResult:
    project_dir = Path(project_dir)
    param_dir = Path(param_dir)
    output_dir = Path(output_dir)
    if not project_dir.is_dir():
        raise UsageError(f"Java 项目目录不存在: {project_dir}")

    rp1_root_resolved = _resolve_rp1_root(Path(rp1_root) if rp1_root else None)
    _prepare_output_dir(output_dir, force)

    project_name = project_dir.name or "project"
    if run_id is None:
        run_id = f"run-{int(time.time())}"

    try:
        metric_work_dir = output_dir / "metric_work"
        metric_work_dir.mkdir(parents=True, exist_ok=True)

        diag = Diagnostics()
        metric_run = legacy_bridge.run_legacy_metric_single(
            rp1_root_resolved, project_dir, metric_work_dir, diag
        )
        if metric_run.returncode != 0:
            raise EnreGenerationError(
                "旧 metric single 执行失败: " + (metric_run.stderr or metric_run.stdout)[-2000:]
            )

        metric_path, enre_path = _discover_outputs(metric_work_dir, project_name)

        return _build_bundle(
            mode="source",
            metrics_path=metric_path,
            enre_path=enre_path,
            param_dir=param_dir,
            output_dir=output_dir,
            project_name=project_name,
            project_root=project_dir,
            rp1_root=rp1_root_resolved,
            strict=strict,
            run_id=run_id,
        )
    except AdapterError as e:
        _write_failure_artifacts(output_dir, run_id, project_name, "source", e)
        raise


def _build_bundle(
    mode: str,
    metrics_path: Path,
    enre_path: Path,
    param_dir: Path,
    output_dir: Path,
    project_name: str,
    project_root: Optional[Path],
    rp1_root: Path,
    strict: bool,
    run_id: str,
) -> AnalyzeResult:
    diag = Diagnostics()
    raw_dir = output_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # 0) Copy immutable raw inputs.
    shutil.copyfile(metrics_path, raw_dir / "metric.json")
    shutil.copyfile(enre_path, raw_dir / "enre.json")
    metric_sha = _util.sha256_file(raw_dir / "metric.json")
    enre_sha = _util.sha256_file(raw_dir / "enre.json")

    # 1) Organize work directory for the legacy score CLI convention.
    work_dir = output_dir / "work" / project_name
    work_dir.mkdir(parents=True, exist_ok=True)
    work_metric = work_dir / f"{project_name}_metric.json"
    work_enre = work_dir / f"{project_name}_enre.json"
    shutil.copyfile(metrics_path, work_metric)
    shutil.copyfile(enre_path, work_enre)

    # 2) Frozen config snapshot (copies CSVs into raw/).
    constants_info = legacy_bridge.get_mmi_constants(rp1_root)
    snapshot = config_snapshot.snapshot_params(param_dir, raw_dir, constants_info, diag)
    if not snapshot.get("files"):
        raise ScoreError("固定参数三表缺失（thresholds/weights/score_table.csv）；拒绝训练，直接失败")
    param_fingerprint = snapshot.get("parameter_fingerprint")

    # 3) Legacy scoring: subprocess (canonical Excel) + in-process reuse (exact JSON).
    score_out_dir = output_dir / "legacy_score_out"
    score_run = legacy_bridge.run_legacy_score(rp1_root, output_dir / "work", score_out_dir, param_dir, diag)
    if score_run.returncode != 0:
        raise ScoreError("旧 score 执行失败: " + (score_run.stderr or score_run.stdout)[-2000:])

    expected_xlsx = score_out_dir / project_name / f"{project_name}_MMI.xlsx"
    if not expected_xlsx.is_file():
        # batch layout fallback
        batch_xlsx = score_out_dir / "total_MMI.xlsx"
        if batch_xlsx.is_file():
            expected_xlsx = batch_xlsx
    if expected_xlsx.is_file():
        shutil.copyfile(expected_xlsx, raw_dir / "legacy_score.xlsx")
    else:
        diag.warn("NO_LEGACY_XLSX", "未定位到旧引擎 Excel 输出")

    try:
        extracted = legacy_bridge.extract_scores(rp1_root, param_dir, work_metric, diag)
    except Exception as e:  # noqa: BLE001 — any legacy failure here is a score failure
        raise ScoreError(f"旧评分函数调用失败: {e}") from e

    mmi_scores = score_exporter.build_mmi_scores(
        extracted, constants_info, work_metric, param_fingerprint, diag
    )

    if (raw_dir / "legacy_score.xlsx").is_file():
        ok, diffs = score_exporter.verify_against_excel(
            raw_dir / "legacy_score.xlsx", mmi_scores, project_name
        )
        if not ok:
            for d in diffs:
                diag.warn("SCORE_EXCEL_MISMATCH", "JSON 与旧 Excel 不一致", **d)

    # 4) Load metric + ENRE facts.
    pm, mdiag = metric_loader.load_metric_json(metrics_path)
    diag.merge(mdiag)
    enre, ediag = enre_loader.load_enre_json(enre_path)
    diag.merge(ediag)

    # 5) Entities + dependencies.
    entities_doc = entity_normalizer.build_entities(pm, enre, project_root, diag)
    # v3.1: per-Java-file sha256 + source_fingerprint for downstream version binding.
    mapped_rel_paths = [
        e["source"]["relative_path"]
        for e in entities_doc["entities"]
        if e.get("source") and e["source"].get("relative_path")
    ]
    snapshot_doc, source_fingerprint = source_snapshot.build_source_snapshot(project_root, mapped_rel_paths, diag)
    if snapshot_doc is not None:
        sha_map = {f["relative_path"]: f["sha256"] for f in snapshot_doc["files"]}
        for e in entities_doc["entities"]:
            rel = (e.get("source") or {}).get("relative_path")
            e["source"]["sha256"] = sha_map.get(rel)
    class_entity_ids = {e["entity_id"] for e in entities_doc["entities"]}
    id_to_entity_id: Dict[int, str] = {}
    for e in entities_doc["entities"]:
        if isinstance(e.get("enre_id"), int) and not isinstance(e.get("enre_id"), bool):
            id_to_entity_id[e["enre_id"]] = e["entity_id"]
    deps_doc = dependency_normalizer.build_dependencies(enre, class_entity_ids, id_to_entity_id, diag)

    # 6) project_metrics.json (facts only).
    project_metrics_doc = {
        "schema_version": constants.SCHEMA_VERSION,
        "scope": "project",
        "metrics": pm.metrics,
        "source": "raw/metric.json",
        "warnings": [
            w for w in diag.warnings
            if w.get("field") is not None and w.get("code") in ("SUSPICIOUS_ZERO", "NON_FINITE_VALUE")
        ],
    }

    # 7) manifest.
    source_revision = _git_head(project_root) if project_root else None
    source_tree_fingerprint = _source_tree_fingerprint(project_root) if project_root else None
    automation_ready = source_fingerprint is not None
    if project_root is not None and source_fingerprint is None:
        diag.warn("SOURCE_FINGERPRINT_UNAVAILABLE", "无法生成 source_fingerprint，automation_ready=false")
    manifest = {
        "schema_version": constants.SCHEMA_VERSION,
        "adapter_version": __version__,
        "run_id": run_id,
        "project": {
            "name": project_name,
            "root": str(project_root) if project_root else None,
            "language": "Java",
            "source_revision": source_revision,
            "source_fingerprint": source_fingerprint,
            "source_tree_fingerprint": source_tree_fingerprint,
        },
        "mode": mode,
        "status": "success_with_warnings" if diag.warnings else "success",
        "automation_ready": automation_ready,
        "inputs": {
            "metric_sha256": metric_sha,
            "enre_sha256": enre_sha,
            "params_sha256": param_fingerprint,
        },
        "outputs": {
            "mmi_scores": "mmi_scores.json",
            "entities": "entities.json",
            "dependencies": "dependencies.json",
            "diagnostics": "diagnostics.json",
            "project_metrics": "project_metrics.json",
            "mmi_config_snapshot": "mmi_config.snapshot.json",
            "source_snapshot": "source_snapshot.json",
        },
        "legacy": {
            "score_command": score_run.cmd,
            "score_returncode": score_run.returncode,
            "score_elapsed_seconds": score_run.elapsed_seconds,
        },
    }

    # 8) Aggregate statistics into diagnostics.
    stats = {
        "metric_classes": len(pm.classes),
        "enre_class_nodes": entities_doc["statistics"]["enre_class_nodes"],
        "matched_classes": entities_doc["statistics"]["matched_classes"],
        "unmatched_enre_classes": entities_doc["statistics"]["unmatched_enre_classes"],
        "unmatched_metric_classes": entities_doc["statistics"]["unmatched_metric_classes"],
        "raw_enre_entities": len(enre.variables),
        "raw_enre_cells": len(enre.cells),
        "class_dependency_edges": deps_doc["statistics"]["class_edges"],
    }

    # 9) Write outputs.
    _util.write_json(output_dir / "entities.json", entities_doc)
    _util.write_json(output_dir / "dependencies.json", deps_doc)
    _util.write_json(output_dir / "project_metrics.json", project_metrics_doc)
    _util.write_json(output_dir / "mmi_scores.json", mmi_scores)
    _util.write_json(output_dir / "mmi_config.snapshot.json", snapshot)
    if snapshot_doc is not None:
        _util.write_json(output_dir / "source_snapshot.json", snapshot_doc)
    _util.write_json(output_dir / "manifest.json", manifest)
    _util.write_json(output_dir / "diagnostics.json", _diagnostics_doc(diag, stats))

    # 10) Validate the bundle on disk.
    verr, vwarn = validator.validate_bundle(output_dir)
    diag.warnings.extend(vwarn)
    diag.errors.extend(verr)

    # 11) Final status (re-write manifest + diagnostics with validator findings).
    status = "failed" if diag.errors else ("success_with_warnings" if diag.warnings else "success")
    manifest["status"] = status
    _util.write_json(output_dir / "manifest.json", manifest)
    _util.write_json(output_dir / "diagnostics.json", _diagnostics_doc(diag, stats))

    if strict and diag.errors:
        raise ValidationError(
            "严格校验失败: " + "; ".join(f"{e['code']}: {e['message']}" for e in diag.errors[:5])
        )

    return AnalyzeResult(
        output_dir=output_dir,
        mode=mode,
        run_id=run_id,
        status=status,
        exit_code=0,
        summary=stats,
    )


def _diagnostics_doc(diag: Diagnostics, stats: Dict[str, Any]) -> Dict[str, Any]:
    doc = diag.as_dict()
    doc["statistics"] = stats
    return doc


def _write_failure_artifacts(
    output_dir: Path, run_id: str, project_name: str, mode: str, exc: AdapterError
) -> None:
    try:
        manifest = {
            "schema_version": constants.SCHEMA_VERSION,
            "adapter_version": __version__,
            "run_id": run_id,
            "project": {"name": project_name, "root": None, "language": "Java", "source_revision": None, "source_fingerprint": None},
            "mode": mode,
            "status": "failed",
            "inputs": {},
            "outputs": {},
        }
        diag = Diagnostics()
        diag.error("PIPELINE_FAILED", str(exc), exit_code=exc.exit_code)
        _util.write_json(output_dir / "manifest.json", manifest)
        _util.write_json(output_dir / "diagnostics.json", _diagnostics_doc(diag, {}))
    except OSError:
        pass
