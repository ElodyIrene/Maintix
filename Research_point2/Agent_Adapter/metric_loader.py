"""Read and validate hierarchical metric JSON (Research_point1 ``*_metric.json``).

The real layout (verified against Evaluator_Java source) is::

    {
        "LOC": 0, "Avg_CCN": 2.3737, "PC": 7.303, "MHF": ..., "AHF": ...,
        "MIF": ..., "AIF": ..., "CF": ..., "PF": ..., "NOH": ...,
        "modules": {
            "<package qualifiedName>": {
                "DSC": ...,
                "classes": {
                    "<class qualifiedName>": { "LOC": ..., "CBO": ..., ..., "methods": {...} }
                }
            }
        }
    }

This module exports *facts only*: raw numeric values are preserved exactly and
never replaced by 0 or any other guess.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .diagnostics import Diagnostics


@dataclass
class ClassMetricRecord:
    package_name: str
    qualified_name: str
    metrics: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProjectMetrics:
    metrics: Dict[str, Any] = field(default_factory=dict)
    classes: List[ClassMetricRecord] = field(default_factory=list)
    module_names: List[str] = field(default_factory=list)

    def class_by_fqn(self) -> Dict[str, ClassMetricRecord]:
        out: Dict[str, ClassMetricRecord] = {}
        for c in self.classes:
            if c.qualified_name not in out:
                out[c.qualified_name] = c
        return out


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_finite(v: Any) -> bool:
    if isinstance(v, float):
        return math.isfinite(v)
    return True


def load_metric_json(path: Path) -> tuple[ProjectMetrics, Diagnostics]:
    diag = Diagnostics()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict):
        diag.error("BAD_METRIC_JSON", "指标 JSON 根节点不是对象")
        return ProjectMetrics(), diag

    pm = ProjectMetrics()

    # Project-level numeric facts: every root numeric key except "modules".
    for key, value in data.items():
        if key == "modules":
            continue
        if _is_number(value):
            if not _check_finite(value):
                diag.warn("NON_FINITE_VALUE", "项目级指标存在非有限数值", field=key)
                pm.metrics[key] = None
            else:
                pm.metrics[key] = value
            if value == 0:
                diag.warn(
                    "SUSPICIOUS_ZERO",
                    "原始项目级指标为 0；未做替换，需核对工具语义",
                    field=key,
                )

    modules = data.get("modules")
    if not isinstance(modules, dict):
        diag.error("BAD_MODULES", "缺少 modules 对象（非字典）")
        return pm, diag

    if len(modules) == 0:
        diag.warn("EMPTY_MODULES", "modules 为空：项目没有可度量的模块")

    for module_name, module_data in modules.items():
        if not isinstance(module_data, dict):
            diag.warn("BAD_MODULE", "模块数据不是对象", module=module_name)
            continue
        pm.module_names.append(module_name)
        classes = module_data.get("classes")
        if not isinstance(classes, dict):
            diag.warn("BAD_CLASSES", "模块缺少 classes 对象", module=module_name)
            continue
        for class_fqn, class_data in classes.items():
            if not isinstance(class_data, dict):
                diag.warn("BAD_CLASS", "类数据不是对象", class_fqn=class_fqn)
                continue
            metrics: Dict[str, Any] = {}
            for mk, mv in class_data.items():
                if mk == "methods":
                    # methods is hierarchical; never flatten into class metrics.
                    continue
                if _is_number(mv):
                    if not _check_finite(mv):
                        diag.warn(
                            "NON_FINITE_VALUE",
                            "类级指标存在非有限数值",
                            class_fqn=class_fqn,
                            field=mk,
                        )
                        metrics[mk] = None
                    else:
                        metrics[mk] = mv
            pm.classes.append(
                ClassMetricRecord(
                    package_name=module_name,
                    qualified_name=class_fqn,
                    metrics=metrics,
                )
            )

    # Duplicate FQN detection (should not happen; report, never merge).
    seen: Dict[str, int] = {}
    for c in pm.classes:
        seen[c.qualified_name] = seen.get(c.qualified_name, 0) + 1
    for fqn, count in seen.items():
        if count > 1:
            diag.warn("DUPLICATE_FQN", "同一运行内类 FQN 重复", class_fqn=fqn, count=count)

    return pm, diag
