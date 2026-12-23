"""Synthetic fixtures for refactor_executor Mock E2E (no Maven/MMI+/network)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from Research_point2.Refactoring_Agent.refactor_executor import _util

SERVICE_JAVA = """package com.example;

import com.example.Helper;

public class Service {
    private final Helper helper = new Helper();

    // TODO: simplify this duplicated logic
    public int compute(int a, int b) {
        int x = a + b;
        int y = a + b;
        return helper.add(x, y);
    }
}
"""

HELPER_JAVA = """package com.example;

public class Helper {
    public int add(int a, int b) {
        return a + b;
    }
}
"""

SERVICE_REL = "src/main/java/com/example/Service.java"
HELPER_REL = "src/main/java/com/example/Helper.java"


def create_java_project(tmp: Path) -> Path:
    proj = tmp / "project"
    (proj / "src/main/java/com/example").mkdir(parents=True)
    (proj / SERVICE_REL).write_text(SERVICE_JAVA, encoding="utf-8")
    (proj / HELPER_REL).write_text(HELPER_JAVA, encoding="utf-8")
    return proj


def create_adapter_dir(tmp: Path) -> Path:
    d = tmp / "adapter"
    d.mkdir(parents=True)
    entities = {
        "schema_version": "1.0",
        "entities": [
            {"entity_id": "class:com.example.Service", "qualified_name": "com.example.Service",
             "source": {"relative_path": SERVICE_REL, "path_status": "verified"}, "metric_status": "matched",
             "metrics": {"LOC": 14, "CBO": 2, "LCOM": 0.5}, "attributes": {"is_public": True}},
            {"entity_id": "class:com.example.Helper", "qualified_name": "com.example.Helper",
             "source": {"relative_path": HELPER_REL, "path_status": "verified"}, "metric_status": "matched",
             "metrics": {"LOC": 5}, "attributes": {"is_public": True}},
        ],
    }
    deps = {
        "schema_version": "1.0", "graph_type": "directed_class_dependency",
        "edge_direction": "source_class_uses_or_refers_to_target_class",
        "nodes": ["class:com.example.Service", "class:com.example.Helper"],
        "edges": [{"source": "class:com.example.Service", "target": "class:com.example.Helper",
                   "relation_type": "Import", "direction_verified": True}],
        "graph_status": "complete",
    }
    (d / "entities.json").write_text(json.dumps(entities), encoding="utf-8")
    (d / "dependencies.json").write_text(json.dumps(deps), encoding="utf-8")
    return d


def create_locator_dir(tmp: Path, status: str = "success") -> Path:
    d = tmp / "locator"
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "schema_version": "1.0", "run_id": "loc-run", "status": status,
        "source_parameter_fingerprint": "fp-locator", "source_adapter_manifest_sha256": "sha-locator",
    }), encoding="utf-8")
    (d / "refactoring_tasks.json").write_text(json.dumps({
        "schema_version": "1.0", "source_adapter_run_id": "adapter-run",
        "source_parameter_fingerprint": "fp-locator", "status": "success",
        "tasks": [{
            "task_id": "locator-0001", "rank": 1,
            "target": {"entity_type": "class", "entity_id": "class:com.example.Service",
                       "qualified_name": "com.example.Service", "relative_file": SERVICE_REL,
                       "start_line": 1, "end_line": 15, "executable": True},
            "main_dimension": "cohesion",
            "metric_evidence": [{
                "metric_id": "LCOM", "raw_value": 0.5, "threshold": 0.4,
                "threshold_comparator": ">", "abnormal": True, "normalized_excess": 0.25,
                "metric_loss": 0.1, "attributed_loss": 0.1,
                "result_indication": "越小越好", "refactoring_advice": "按共同访问字段提取类；移动关联弱的方法；",
            }],
            "scores": {"q_raw": 0.1, "n_raw": 0.0, "h_raw": 0.0, "r_raw": 0.1, "priority": 0.1},
            "related_classes": [{"entity_id": "class:com.example.Helper", "qualified_name": "com.example.Helper"}],
            "constraints": {"preserve_external_behavior": True, "scope": "class"},
            "explanation": "Service 内聚性异常",
        }],
    }), encoding="utf-8")
    return d


def make_fake_fixture(service_sha256: str) -> List[Dict[str, Any]]:
    return [
        {"role": "plan", "body": {
            "schema_version": "1.0", "task_id": "locator-0001",
            "target_entity_id": "class:com.example.Service",
            "strategy": "remove_internal_duplication",
            "quality_evidence_ids": ["LCOM"],
            "rationale": "去除重复计算", "steps": [{"step_id": "s1", "action": "inspect", "tool": "inspect_class_structure"}],
            "required_read_paths": [], "requested_write_paths": [SERVICE_REL],
            "requires_scope_approval": False, "expected_quality_effect": "hypothesis_only",
            "behavioral_risks": [], "abstain_reason": None,
        }},
        {"role": "action", "body": {"kind": "tool_call", "tool": "inspect_class_structure",
                                   "arguments": {"relative_path": SERVICE_REL}, "action_id": "act-1"}},
        {"role": "action", "body": {"kind": "tool_call", "tool": "read_related_source",
                                   "arguments": {"relative_path": HELPER_REL}, "action_id": "act-2"}},
        {"role": "action", "body": {"kind": "propose_code_edit", "arguments": {
            "schema_version": "1.0", "status": "proposed", "task_id": "locator-0001",
            "target_entity_id": "class:com.example.Service", "strategy": "remove_internal_duplication",
            "edits": [{"path": SERVICE_REL, "operation": "modify", "base_sha256": service_sha256,
                       "match_text": "        int y = a + b;", "replacement_text": "        int y = x;",
                       "expected_occurrences": 1}],
            "warnings": [], "changed_public_api": False,
        }, "action_id": "act-3"}},
        {"role": "review", "body": {"recommendation": "finish", "review_findings": []}},
    ]


def write_fake_fixture(tmp: Path, service_sha256: str) -> Path:
    p = tmp / "agent_actions.json"
    p.write_text(json.dumps(make_fake_fixture(service_sha256)), encoding="utf-8")
    return p
