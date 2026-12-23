"""Re-run frozen Agent_Adapter source on a candidate (no retraining)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from . import _util
from .errors import UpstreamError
from .schemas import Diagnostics

_REPO_ROOT = Path(__file__).resolve().parents[3]


def analyze_candidate(candidate_root: Path, param_dir: Path, output_dir: Path, diag: Diagnostics) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, "-m", "Research_point2.Agent_Adapter", "source",
        "--project", str(candidate_root), "--params", str(param_dir),
        "--output", str(output_dir), "--force",
    ]
    proc = subprocess.run(cmd, cwd=str(_REPO_ROOT), shell=False, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=1800)
    if proc.returncode != 0:
        diag.error("CANDIDATE_ADAPTER_FAILED", "candidate 重新分析失败", stderr=proc.stderr[-2000:])
        raise UpstreamError("candidate Adapter source 失败", code="CANDIDATE_ADAPTER_FAILED")
    manifest = output_dir / "manifest.json"
    if not manifest.is_file():
        diag.error("CANDIDATE_ADAPTER_FAILED", "candidate Adapter 未产出 manifest")
        raise UpstreamError("candidate Adapter 无输出", code="CANDIDATE_ADAPTER_FAILED")
    return output_dir
