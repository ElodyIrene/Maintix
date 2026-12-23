"""Module 2 — target-constrained autonomous planning refactoring agent."""

from .executor import execute, prepare, validate_result
from .schemas import ExecuteResult

__version__ = "2.0.0"

__all__ = ["prepare", "execute", "validate_result", "ExecuteResult", "__version__"]
