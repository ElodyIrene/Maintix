"""Canonical MMI+ core-metric definitions.

These values are the *fallback / documentation* copy of the real definitions
living in Research_point1:

- ``project_metric_list`` / ``class_metric_list`` -> Research_point1/MMI_score/run.py
- ``HIGHER_IS_BETTER_METRICS``                    -> Research_point1/MMI_score/calculate_MMI.py

``legacy_bridge.get_mmi_constants()`` re-reads the real values from the legacy
modules at runtime and asserts they match these copies, so a single source of
truth (the legacy code) is always used for scoring.
"""

from __future__ import annotations

PROJECT_METRIC_LIST = ["CF", "MHF", "AHF", "PF", "Avg_CCN"]
CLASS_METRIC_LIST = ["CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"]
CORE_METRIC_LIST = PROJECT_METRIC_LIST + CLASS_METRIC_LIST

# From calculate_MMI.py BIGER_BETTER_METRICS (scoring direction).
HIGHER_IS_BETTER_METRICS = frozenset({"MHF", "AHF", "PF", "NOP"})

# Class-level dependency relation types that Relation_Info.py turns into
# class->class dependencies (see Dependency_Analysis/Relation_Info.py:
# Inherit / Import / Implement -> add_dep(class_dep, src, dest);
# Call -> convert_call_to_dep). Ownership relations (Define / Contain) are
# structural and must NOT be emitted as class dependencies.
CLASS_DEPENDENCY_RELATIONS = ("Call", "Import", "Inherit", "Implement")
OWNERSHIP_RELATIONS = frozenset({"Define", "Contain"})

# Exit codes (see spec section 3.5).
EXIT_OK = 0
EXIT_USAGE = 2
EXIT_ENRE_FAIL = 3
EXIT_SCORE_FAIL = 4
EXIT_VALIDATION_FAIL = 5
EXIT_OUTPUT_FAIL = 6
EXIT_ENV_FAIL = 7

SCHEMA_VERSION = "1.0"
ADAPTER_VERSION = "0.1.0"
