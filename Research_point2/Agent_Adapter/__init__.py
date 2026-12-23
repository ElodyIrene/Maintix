"""Research_point2.Agent_Adapter — cross-research-point engineering adapter.

Wraps the frozen Research_point1 analysis/scoring CLI behind a unified,
machine-readable, traceable data bundle, without modifying Research_point1.

Public API:
    analyze_source(project_dir, param_dir, output_dir, ...) -> AnalyzeResult
    analyze_existing(metrics_path, enre_path, param_dir, output_dir, ...) -> AnalyzeResult
"""

from .pipeline import analyze_source, analyze_existing, AnalyzeResult
from .constants import ADAPTER_VERSION as __version__

__all__ = [
    "analyze_source",
    "analyze_existing",
    "AnalyzeResult",
    "__version__",
]
