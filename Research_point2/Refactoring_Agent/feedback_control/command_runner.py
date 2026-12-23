"""Argv-whitelist subprocess runner (never shell=True, never LLM-supplied argv)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List

from .schemas import CommandResult


class CommandRunner:
    def run(self, argv: List[str], cwd: Path, timeout: float, max_output_bytes: int = 200000) -> CommandResult:
        try:
            proc = subprocess.run(
                argv, cwd=str(cwd), shell=False, check=False,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout,
            )
            return CommandResult(
                returncode=proc.returncode,
                stdout=(proc.stdout or "")[:max_output_bytes],
                stderr=(proc.stderr or "")[:max_output_bytes],
                timed_out=False,
            )
        except subprocess.TimeoutExpired as e:
            return CommandResult(returncode=-1, stdout="", stderr=str(e), timed_out=True)
        except FileNotFoundError as e:
            return CommandResult(returncode=-2, stdout="", stderr=f"command not found: {e}", timed_out=False)
        except OSError as e:
            return CommandResult(returncode=-3, stdout="", stderr=str(e), timed_out=False)
