"""Bridges to module1 (locator) and module2 (executor) for the full session.

These are thin subprocess wrappers; the session controller treats them as
injectable callables so Mock tests can replace them with fixtures.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Optional

from .errors import UpstreamError

_REPO_ROOT = Path(__file__).resolve().parents[3]


def run_adapter(project_dir: Path, param_dir: Path, output_dir: Path) -> Path:
    """Bootstrap step: run Agent_Adapter source on the baseline project."""
    cmd = [sys.executable, "-m", "Research_point2.Agent_Adapter", "source",
           "--project", str(project_dir), "--params", str(param_dir),
           "--output", str(output_dir), "--force"]
    proc = subprocess.run(cmd, cwd=str(_REPO_ROOT), shell=False, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=1800)
    if proc.returncode != 0:
        raise UpstreamError("Agent_Adapter source 运行失败", code="BOOTSTRAP_ADAPTER_FAILED")
    return output_dir


def run_locator(adapter_dir: Path, output_dir: Path, top_k: int = 10) -> Path:
    cmd = [sys.executable, "-m", "Research_point2.Refactoring_Agent.target_locator", "locate",
           "--bundle", str(adapter_dir), "--output", str(output_dir), "--force", "--top-k", str(top_k)]
    proc = subprocess.run(cmd, cwd=str(_REPO_ROOT), shell=False, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=600)
    if proc.returncode != 0:
        raise UpstreamError("target_locator 重新运行失败", code="NEXT_LOCATOR_FAILED")
    return output_dir


def run_module2(locator_dir: Path, adapter_dir: Path, project_dir: Path, output_dir: Path,
                provider: str = "fake", fixture_path: Optional[Path] = None,
                feedback_path: Optional[Path] = None, scope_approval_path: Optional[Path] = None,
                model_config_path: Optional[Path] = None) -> Path:
    cmd = [sys.executable, "-m", "Research_point2.Refactoring_Agent.refactor_executor", "execute",
           "--locator", str(locator_dir), "--adapter", str(adapter_dir),
           "--project", str(project_dir), "--output", str(output_dir), "--provider", provider]
    if fixture_path:
        cmd += ["--fixture", str(fixture_path)]
    if feedback_path:
        cmd += ["--feedback", str(feedback_path)]
    if scope_approval_path:
        cmd += ["--scope-approval", str(scope_approval_path)]
    if model_config_path:
        cmd += ["--model-config", str(model_config_path)]
    proc = subprocess.run(cmd, cwd=str(_REPO_ROOT), shell=False, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=1200)
    if proc.returncode != 0:
        raise UpstreamError("refactor_executor 运行失败", code="UPSTREAM_EXECUTOR_FAILED")
    return output_dir
