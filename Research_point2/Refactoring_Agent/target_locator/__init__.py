"""Module 1 — quality-anomaly + structure-driven refactoring target locator.

Consumes an Agent_Adapter v3 data bundle and produces: five-dimension quality
diagnosis, per-class threshold-anomaly attribution, dependency graph features,
a deterministic joint ranking, and Top-K refactoring task JSON.

Public API::

    from Research_point2.Refactoring_Agent.target_locator import locate
    result = locate(bundle_dir=..., output_dir=..., top_k=10)
"""

from .locator import locate, LocatorResult

__version__ = "0.1.0"

__all__ = ["locate", "LocatorResult", "__version__"]
