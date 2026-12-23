"""Adapter exception hierarchy mapping to the CLI exit-code contract (spec 3.5)."""

from __future__ import annotations


class AdapterError(Exception):
    """Base adapter error. ``exit_code`` maps to the CLI contract."""

    exit_code = 1

    def __init__(self, message: str, exit_code: int | None = None) -> None:
        super().__init__(message)
        if exit_code is not None:
            self.exit_code = exit_code


class UsageError(AdapterError):
    exit_code = 2  # argument / input file / schema error


class EnreGenerationError(AdapterError):
    exit_code = 3  # ENRE / metric generation failure


class ScoreError(AdapterError):
    exit_code = 4  # legacy MMI+ scoring failure / missing params


class ValidationError(AdapterError):
    exit_code = 5  # strict validation / consistency failure


class OutputError(AdapterError):
    exit_code = 6  # output dir conflict / permission / write failure


class EnvironmentError_(AdapterError):
    exit_code = 7  # environment dependency unavailable
