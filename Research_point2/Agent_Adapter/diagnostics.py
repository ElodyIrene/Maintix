"""Shared diagnostics collector used across the adapter.

Warnings/errors are structured dicts with a stable ``code`` so downstream
consumers (and the final diagnostics.json) can be machine-read.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


class Diagnostics:
    def __init__(self) -> None:
        self.warnings: List[Dict[str, Any]] = []
        self.errors: List[Dict[str, Any]] = []

    def warn(self, code: str, message: str, **extra: Any) -> None:
        entry: Dict[str, Any] = {"code": code, "message": message}
        entry.update({k: v for k, v in extra.items() if v is not None})
        self.warnings.append(entry)

    def error(self, code: str, message: str, **extra: Any) -> None:
        entry: Dict[str, Any] = {"code": code, "message": message}
        entry.update({k: v for k, v in extra.items() if v is not None})
        self.errors.append(entry)

    def merge(self, other: "Diagnostics") -> None:
        self.warnings.extend(other.warnings)
        self.errors.extend(other.errors)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    def as_dict(self, status: Optional[str] = None) -> Dict[str, Any]:
        if status is None:
            status = "success" if not self.errors else "failed"
        return {
            "schema_version": "1.0",
            "status": status,
            "statistics": {},
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }
