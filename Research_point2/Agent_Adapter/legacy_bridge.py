"""Bridge to the frozen Research_point1 CLI and scoring functions.

Two complementary mechanisms:

1. *Subprocess isolation* (primary, for producing legacy artifacts): run
   ``Research_point1/main.py metric single`` and ``score`` in a child process
   with ``cwd`` pinned to the Research_point1 root.
2. *Read-only in-process reuse* (for exact score extraction): load the legacy
   ``MMI_score`` modules the same way ``Research_point1/main.py`` does
   (``importlib`` + ``sys.path``), then call the *same* ``origin_calculate`` /
   ``get_construct_res`` functions the legacy ``score`` command uses. No score
   formula is re-implemented here.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import constants
from .diagnostics import Diagnostics


@dataclass
class SubprocessResult:
    cmd: List[str]
    returncode: int
    stdout: str
    stderr: str
    elapsed_seconds: float
    cwd: str
    output_paths: List[Path] = field(default_factory=list)


def verify_rp1_root(rp1_root: Path) -> List[str]:
    """Return a list of problems; empty means the root looks usable."""
    problems = []
    for rel in ("main.py", "Evaluator_Java/run.py", "MMI_score/run.py"):
        if not (rp1_root / rel).is_file():
            problems.append(f"缺少文件: {rp1_root / rel}")
    if not (rp1_root / "Evaluator_Java/tool/enre_java.jar").is_file():
        problems.append("缺少工具: Evaluator_Java/tool/enre_java.jar")
    return problems


def _add_sys_path(p: str) -> None:
    if p not in sys.path:
        sys.path.insert(0, p)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载模块 {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_MODULE_CACHE: Dict[str, Any] = {}


def _load_mmi_modules(rp1_root: Path):
    cache_key = str(rp1_root.resolve())
    if cache_key in _MODULE_CACHE:
        return _MODULE_CACHE[cache_key]
    mmi_dir = rp1_root / "MMI_score"
    _add_sys_path(str(mmi_dir))
    run_mod = _load_module("mmi_run_adapter", mmi_dir / "run.py")
    calc_mod = _load_module("mmi_calc_adapter", mmi_dir / "calculate_MMI.py")
    _MODULE_CACHE[cache_key] = (run_mod, calc_mod)
    return run_mod, calc_mod


def get_mmi_constants(rp1_root: Path) -> Dict[str, Any]:
    """Return the real core-metric definitions read from the legacy code."""
    run_mod, calc_mod = _load_mmi_modules(rp1_root)
    project_list = list(run_mod.project_metric_list)
    class_list = list(run_mod.class_metric_list)
    higher_better = set(calc_mod.BIGER_BETTER_METRICS)

    # Guard against drift between this adapter's fallback constants and legacy.
    assert project_list == list(constants.PROJECT_METRIC_LIST), "project metric list drift"
    assert class_list == list(constants.CLASS_METRIC_LIST), "class metric list drift"
    assert higher_better == set(constants.HIGHER_IS_BETTER_METRICS), "direction drift"

    return {
        "project_metric_list": project_list,
        "class_metric_list": class_list,
        "core_metric_list": project_list + class_list,
        "higher_is_better": higher_better,
    }


def run_legacy_score(
    rp1_root: Path,
    input_dir: Path,
    output_dir: Path,
    param_dir: Path,
    diag: Diagnostics,
    timeout: Optional[int] = None,
) -> SubprocessResult:
    cmd = [
        sys.executable,
        str(rp1_root / "main.py"),
        "score",
        str(input_dir),
        str(output_dir),
        str(param_dir),
    ]
    return _run(cmd, rp1_root, diag, timeout=timeout)


def run_legacy_metric_single(
    rp1_root: Path,
    project_dir: Path,
    output_dir: Path,
    diag: Diagnostics,
    timeout: Optional[int] = None,
) -> SubprocessResult:
    cmd = [
        sys.executable,
        str(rp1_root / "main.py"),
        "metric",
        "single",
        str(project_dir),
        str(output_dir),
        "--no-skip",
    ]
    return _run(cmd, rp1_root, diag, timeout=timeout)


def _run(cmd: List[str], cwd: Path, diag: Diagnostics, timeout: Optional[int]) -> SubprocessResult:
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            shell=False,
            check=False,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        diag.error("LEGACY_TIMEOUT", "旧流程执行超时", cmd=cmd, timeout=timeout)
        return SubprocessResult(cmd, -1, "", "", time.monotonic() - start, str(cwd))
    elapsed = time.monotonic() - start
    result = SubprocessResult(cmd, proc.returncode, proc.stdout or "", proc.stderr or "", elapsed, str(cwd))
    if proc.returncode != 0:
        diag.error(
            "LEGACY_NONZERO_EXIT",
            "旧流程返回非零退出码",
            returncode=proc.returncode,
            cmd=cmd,
            stderr=(proc.stderr or "")[-2000:],
        )
    return result


def extract_scores(
    rp1_root: Path,
    param_dir: Path,
    metric_path: Path,
    diag: Diagnostics,
) -> Dict[str, Any]:
    """Reuse the exact legacy scoring functions to obtain full-precision values.

    Returns a dict with keys: total_score, score_dict, metric_res, weight_res,
    threshold_res, score_table.
    """
    run_mod, calc_mod = _load_mmi_modules(rp1_root)

    project_metric_list = list(run_mod.project_metric_list)
    class_metric_list = list(run_mod.class_metric_list)

    threshold_path = str(param_dir / "thresholds.csv")
    weight_path = str(param_dir / "weights.csv")
    score_path = str(param_dir / "score_table.csv")

    threshold_res, weight_res, score_table = calc_mod.get_construct_res(
        threshold_path, weight_path, score_path
    )
    total_score, score_dict, metric_res = calc_mod.origin_calculate(
        threshold_path, weight_path, score_path,
        project_metric_list, class_metric_list, str(metric_path),
    )

    return {
        "total_score": total_score,
        "score_dict": score_dict,
        "metric_res": metric_res,
        "weight_res": weight_res,
        "threshold_res": threshold_res,
        "score_table": score_table,
        "project_metric_list": project_metric_list,
        "class_metric_list": class_metric_list,
    }
