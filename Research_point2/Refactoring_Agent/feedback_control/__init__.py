"""Module 3 — multi-dimensional quality feedback + adaptive iteration control."""

from .feedback_controller import evaluate_candidate
from .session_controller import iterate_session
from .validator import validate_result

__version__ = "1.0.0"

__all__ = ["evaluate_candidate", "iterate_session", "validate_result", "__version__"]
