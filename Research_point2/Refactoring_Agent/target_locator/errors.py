"""Locator exception hierarchy and CLI exit codes."""

from __future__ import annotations


class LocatorError(Exception):
    exit_code = 1

    def __init__(self, message: str, exit_code: int | None = None) -> None:
        super().__init__(message)
        if exit_code is not None:
            self.exit_code = exit_code


class InputError(LocatorError):
    exit_code = 2  # bundle missing / schema error


class UpstreamFailedError(LocatorError):
    exit_code = 3  # upstream run failed / config mismatch


class ScoringConfigError(LocatorError):
    exit_code = 4  # missing core metric / threshold / direction


class ValidationError(LocatorError):
    exit_code = 5  # strict validation failure


class OutputError(LocatorError):
    exit_code = 6  # output dir conflict / write failure
