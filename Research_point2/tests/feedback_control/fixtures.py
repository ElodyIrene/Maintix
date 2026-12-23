"""Minimal adapter/locator/executor fixtures for module-3 tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from Research_point2.Refactoring_Agent.feedback_control import _util

CORE = ["CF", "MHF", "AHF", "PF", "Avg_CCN", "CBO", "NOF", "NOP", "LCOM", "DAC", "MPC"]
WEIGHTS = {
    "CF": 0.1647, "MHF": 0.0506, "AHF": 0.0266, "PF": 0.1465, "Avg_CCN": 0.0428,
    "CBO": 0.0786, "NOF": 0.0820, "NOP": 0.0902, "LCOM": 0.1083, "DAC": 0.1055, "MPC": 0.1043,
}
PARAM_FP = "fp-params"


def make_adapter_dir(tmp: Path, name: str, total: float, scores: Dict[str, float],
                     entity_metrics: Optional[Dict[str, Dict[str, float]]] = None,
                     source_fingerprint: str = "fp-src", param_fp: str = PARAM_FP) -> Path:
    d = tmp / name
    d.mkdir(parents=True)
    metrics = []
    for mid in CORE:
        s = scores.get(mid, 5.0)
        metrics.append({"metric_id": mid, "scope": "class" if mid in ("CBO", "NOF", "NOP", "LCOM", "DAC", "MPC") else "project",
                        "score": s, "weight": WEIGHTS.get(mid, 0.0), "weighted_score": WEIGHTS.get(mid, 0.0) * s})
    (d / "mmi_scores.json").write_text(json.dumps({"total_score": total, "parameter_fingerprint": param_fp, "metrics": metrics}), encoding="utf-8")
    (d / "mmi_config.snapshot.json").write_text(json.dumps({"parameter_fingerprint": param_fp, "core_metrics": []}), encoding="utf-8")
    entities = []
    for eid, m in (entity_metrics or {}).items():
        entities.append({"entity_id": eid, "qualified_name": eid.replace("class:", ""),
                         "metrics": m, "source": {"relative_path": "src/main/java/com/example/X.java", "sha256": "sha"}})
    (d / "entities.json").write_text(json.dumps({"entities": entities}), encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({"project": {"source_fingerprint": source_fingerprint}, "inputs": {"params_sha256": param_fp}}), encoding="utf-8")
    return d


def make_locator_dir(tmp: Path, name: str, task_id: str, entity_id: str, metric_evidence: List[Dict[str, Any]],
                     scales: Optional[Dict[str, float]] = None) -> Path:
    d = tmp / name
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"run_id": "loc", "source_parameter_fingerprint": PARAM_FP}), encoding="utf-8")
    (d / "refactoring_tasks.json").write_text(json.dumps({
        "schema_version": "1.0", "status": "success",
        "tasks": [{"task_id": task_id, "rank": 1,
                   "target": {"entity_type": "class", "entity_id": entity_id,
                              "qualified_name": entity_id.replace("class:", ""),
                              "relative_file": "src/main/java/com/example/X.java",
                              "source_sha256": "sha", "executable": True},
                   "metric_evidence": metric_evidence}],
    }), encoding="utf-8")
    (d / "locator_scale.snapshot.json").write_text(json.dumps({
        "scales": {k: {"scale": v, "source": "x"} for k, v in (scales or {}).items()},
    }), encoding="utf-8")
    (d / "metric_registry.snapshot.json").write_text(json.dumps({
        "metrics": [{"metric_id": m, "quality_dimension": "coupling"} for m in CORE],
    }), encoding="utf-8")
    return d


def make_executor_run(tmp: Path, name: str, task_id: str, candidate_id: str, target_file_content: str = "class X {}") -> Path:
    d = tmp / name
    d.mkdir(parents=True)
    (d / "workspace" / "candidate" / "src/main/java/com/example").mkdir(parents=True)
    (d / "workspace" / "candidate" / "src/main/java/com/example/X.java").write_text(target_file_content, encoding="utf-8")
    (d / "workspace" / "candidate" / "pom.xml").write_text("<project/>", encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({"status": "candidate_ready", "task_id": task_id,
                                                 "source": {"adapter_source_fingerprint": "fp-src"}}), encoding="utf-8")
    (d / "candidate_manifest.json").write_text(json.dumps({
        "candidate_id": candidate_id, "status": "candidate_ready", "task_id": task_id,
        "changed_files": [{"path": "src/main/java/com/example/X.java", "operation": "modify", "old_sha256": "a", "new_sha256": "b"}],
        "strategy": "remove_internal_duplication", "validation": {"compile": "not_run", "tests": "not_run", "mmi_score": "not_run"},
    }), encoding="utf-8")
    (d / "selected_task.json").write_text(json.dumps({"task_id": task_id}), encoding="utf-8")
    (d / "changes.diff").write_text("--- a/X.java\n+++ b/X.java\n+new line\n-old line\n", encoding="utf-8")
    return d


def make_params_dir(tmp: Path) -> Path:
    d = tmp / "params"
    d.mkdir(parents=True)
    for name in ("thresholds.csv", "weights.csv", "score_table.csv"):
        (d / name).write_text("x", encoding="utf-8")
    return d
