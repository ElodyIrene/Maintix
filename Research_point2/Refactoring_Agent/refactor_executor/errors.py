"""Module-2 exception hierarchy and CLI exit codes."""

from __future__ import annotations


class ExecutorError(Exception):
    exit_code = 1

    def __init__(self, message: str, exit_code: int | None = None) -> None:
        super().__init__(message)
        if exit_code is not None:
            self.exit_code = exit_code


class InputError(ExecutorError):
    exit_code = 2  # bad CLI args / missing input files / schema error


class UpstreamError(ExecutorError):
    exit_code = 3  # no eligible task / missing task evidence / low confidence


class FeedbackMismatchError(ExecutorError):
    exit_code = 4  # feedback task/candidate/baseline hash mismatch


class ScopeApprovalError(ExecutorError):
    exit_code = 5  # cross-file scope requested but no valid approval


class OutputError(ExecutorError):
    exit_code = 6  # output dir / workspace / write failure


class ModelConfigError(ExecutorError):
    exit_code = 7  # real provider requested but model not configured / upload not authorized
