"""Module-3 exception hierarchy and error codes."""

from __future__ import annotations


class FeedbackControlError(Exception):
    exit_code = 1

    def __init__(self, message: str, code: str = "INTERNAL", exit_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        if exit_code is not None:
            self.exit_code = exit_code


class LineageError(FeedbackControlError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="LINEAGE_MISMATCH", exit_code=2)


class ParameterMismatchError(FeedbackControlError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="MMI_PARAMETER_MISMATCH", exit_code=3)


class BuildSystemError(FeedbackControlError):
    def __init__(self, message: str, code: str = "BUILD_SYSTEM_UNKNOWN") -> None:
        super().__init__(message, code=code, exit_code=4)


class OutputError(FeedbackControlError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="OUTPUT_ERROR", exit_code=6)


class UpstreamError(FeedbackControlError):
    def __init__(self, message: str, code: str = "UPSTREAM_EXECUTOR_FAILED") -> None:
        super().__init__(message, code=code, exit_code=3)
