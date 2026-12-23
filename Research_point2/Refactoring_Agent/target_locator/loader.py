"""Load and validate an Agent_Adapter v3 bundle (read-only)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from .errors import InputError, UpstreamFailedError
from .schemas import BundleData, Diagnostics

REQUIRED_FILES = [
    "manifest.json",
    "mmi_scores.json",
    "mmi_config.snapshot.json",
    "entities.json",
    "dependencies.json",
    "diagnostics.json",
]


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise InputError(f"无法解析 JSON {path}: {e}")
    if not isinstance(data, dict):
        raise InputError(f"JSON 根节点不是对象: {path}")
    return data


def load_bundle(bundle_dir: Path, diag: Diagnostics) -> BundleData:
    if not bundle_dir.is_dir():
        raise InputError(f"bundle 目录不存在: {bundle_dir}")

    for name in REQUIRED_FILES:
        if not (bundle_dir / name).is_file():
            if name == "dependencies.json":
                diag.warn("GRAPH_MISSING", "缺少 dependencies.json，将退化为 quality_only 排序", file=name)
                continue
            raise InputError(f"bundle 缺少必要文件: {name}")

    manifest = _read_json(bundle_dir / "manifest.json")
    if manifest.get("status") == "failed":
        raise UpstreamFailedError("上游 Adapter 运行状态为 failed，拒绝正式排序")

    mmi_scores = _read_json(bundle_dir / "mmi_scores.json")
    mmi_config = _read_json(bundle_dir / "mmi_config.snapshot.json")
    entities = _read_json(bundle_dir / "entities.json")
    upstream_diag = _read_json(bundle_dir / "diagnostics.json")

    dependencies: Dict[str, Any] = {}
    if (bundle_dir / "dependencies.json").is_file():
        dependencies = _read_json(bundle_dir / "dependencies.json")

    project_metrics: Optional[Dict[str, Any]] = None
    if (bundle_dir / "project_metrics.json").is_file():
        project_metrics = _read_json(bundle_dir / "project_metrics.json")

    # Cross-file parameter-fingerprint consistency.
    fp_scores = mmi_scores.get("parameter_fingerprint")
    fp_config = mmi_config.get("parameter_fingerprint")
    if fp_scores and fp_config and fp_scores != fp_config:
        diag.warn("MMI_CONFIG_MISMATCH", "mmi_scores 与 mmi_config 的参数指纹不一致")

    return BundleData(
        bundle_dir=bundle_dir,
        manifest=manifest,
        mmi_scores=mmi_scores,
        mmi_config=mmi_config,
        entities=entities,
        dependencies=dependencies,
        diagnostics=upstream_diag,
        project_metrics=project_metrics,
    )
