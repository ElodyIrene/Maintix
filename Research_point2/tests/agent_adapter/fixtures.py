"""Synthetic test fixtures mimicking the real metric / ENRE JSON layouts.

These are *not* the AceQL samples (which are absent from this repository); they
exercise the same structural conventions the adapter was written against, so
unit tests run without Java / ENRE tooling.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parents[3]
RP1_ROOT = REPO_ROOT / "Research_point1"
PARAM_DIR = RP1_ROOT / "MMI_score" / "Get_Threshold"  # holds thresholds.csv
PARAM_DIR_WEIGHTS = RP1_ROOT / "MMI_score" / "Get_Weight"  # holds weights.csv
PARAM_DIR_SCORE = RP1_ROOT / "MMI_score" / "Get_Score"  # holds score_table.csv


def frozen_param_dir() -> Path:
    """Return a directory containing all three frozen CSV files.

    The three CSVs live in different directories inside Research_point1; copy
    them into one temporary directory so the adapter's single ``--params``
    contract is satisfied without touching the originals.
    """
    import tempfile

    d = Path(tempfile.mkdtemp(prefix="adapter_params_"))
    import shutil

    shutil.copyfile(PARAM_DIR / "thresholds.csv", d / "thresholds.csv")
    shutil.copyfile(PARAM_DIR_WEIGHTS / "weights.csv", d / "weights.csv")
    shutil.copyfile(PARAM_DIR_SCORE / "score_table.csv", d / "score_table.csv")
    return d


def _class_metrics(cbo, nof, nop, lcom, dac, mpc, loc):
    return {
        "LOC": loc,
        "CBO": cbo,
        "NOF": nof,
        "NOP": nop,
        "LCOM": lcom,
        "DAC": dac,
        "MPC": mpc,
        "RFC": cbo + nop + 1,
        "DIT": 1,
        "FAN_IN": cbo,
        "FAN_OUT": cbo,
        "NOM": nop,
        "methods": {
            "run": {"LOC": 3, "CCN": 1},
            "helper": {"LOC": 5, "CCN": 2},
        },
    }


def make_metric_doc() -> Dict[str, Any]:
    return {
        "LOC": 200,
        "Avg_CCN": 2.5,
        "PC": 3.0,
        "MHF": 0.55,
        "AHF": 0.62,
        "MIF": 0.71,
        "AIF": 0.19,
        "CF": 0.42,
        "PF": 0.53,
        "NOH": 4,
        "modules": {
            "com.example": {
                "DSC": 4,
                "classes": {
                    "com.example.Foo": _class_metrics(3, 4, 1, 120, 2, 10, 80),
                    "com.example.Bar": _class_metrics(12, 11, 0, 520, 9, 45, 60),
                    "com.example.Baz": _class_metrics(1, 2, 2, 40, 0, 5, 30),
                    "com.example.MetricOnly": _class_metrics(5, 5, 0, 200, 3, 20, 30),
                },
            }
        },
    }


def make_enre_doc() -> Dict[str, Any]:
    variables = [
        {"id": 0, "qualifiedName": "com.example", "category": "Package", "parentId": None},
        {"id": 1, "qualifiedName": "com.example.Foo.java", "category": "File", "parentId": 0, "File": "src/main/java/com/example/Foo.java"},
        {"id": 2, "qualifiedName": "com.example.Foo", "category": "Class", "parentId": 1, "File": "src/main/java/com/example/Foo.java", "location": {"startLine": 1, "endLine": 50}, "external": False, "modifiers": "public"},
        {"id": 3, "qualifiedName": "com.example.Foo.foo", "category": "Method", "parentId": 2, "File": "src/main/java/com/example/Foo.java", "location": {"startLine": 10, "endLine": 20}},
        {"id": 4, "qualifiedName": "com.example.Bar.java", "category": "File", "parentId": 0, "File": "src/main/java/com/example/Bar.java"},
        {"id": 5, "qualifiedName": "com.example.Bar", "category": "Class", "parentId": 4, "File": "src/main/java/com/example/Bar.java", "location": {"startLine": 1, "endLine": 40}, "external": False, "modifiers": "public"},
        {"id": 6, "qualifiedName": "com.example.Bar.bar", "category": "Method", "parentId": 5, "File": "src/main/java/com/example/Bar.java", "location": {"startLine": 5, "endLine": 15}},
        {"id": 7, "qualifiedName": "com.example.Baz.java", "category": "File", "parentId": 0, "File": "src/main/java/com/example/Baz.java"},
        {"id": 8, "qualifiedName": "com.example.Baz", "category": "Class", "parentId": 7, "File": "src/main/java/com/example/Baz.java", "location": {"startLine": 1, "endLine": 30}, "external": False, "modifiers": "private"},
        {"id": 9, "qualifiedName": "com.example.Unmatched.java", "category": "File", "parentId": 0, "File": "src/main/java/com/example/Unmatched.java"},
        {"id": 10, "qualifiedName": "com.example.Unmatched", "category": "Class", "parentId": 9, "File": "src/main/java/com/example/Unmatched.java", "location": {"startLine": 1, "endLine": 10}, "external": False, "modifiers": "public"},
        {"id": 11, "qualifiedName": "com.example.Foo.field", "category": "Variable", "parentId": 2, "File": "src/main/java/com/example/Foo.java"},
    ]
    cells = [
        {"src": 0, "dest": 1, "values": {"Contain": {}}},
        {"src": 1, "dest": 2, "values": {"Contain": {}}},
        {"src": 0, "dest": 4, "values": {"Contain": {}}},
        {"src": 4, "dest": 5, "values": {"Contain": {}}},
        {"src": 0, "dest": 7, "values": {"Contain": {}}},
        {"src": 7, "dest": 8, "values": {"Contain": {}}},
        {"src": 0, "dest": 9, "values": {"Contain": {}}},
        {"src": 9, "dest": 10, "values": {"Contain": {}}},
        {"src": 2, "dest": 3, "values": {"Define": {}}},
        {"src": 5, "dest": 6, "values": {"Define": {}}},
        {"src": 2, "dest": 11, "values": {"Define": {}}},
        {"src": 3, "dest": 6, "values": {"Call": {}}},
        {"src": 2, "dest": 5, "values": {"Import": {}}},
        {"src": 5, "dest": 8, "values": {"Inherit": {}}},
        {"src": 3, "dest": 11, "values": {"UseVar": {}}},
    ]
    return {
        "schemaVersion": "1.0",
        "variables": variables,
        "cells": cells,
        "entityNum": len(variables),
        "relationNum": len(cells),
        "categories": ["Package", "File", "Class", "Method", "Variable"],
    }


def write_metric_enre(tmp: Path) -> tuple[Path, Path]:
    metric_path = tmp / "fixture_metric.json"
    enre_path = tmp / "fixture_enre.json"
    metric_path.write_text(json.dumps(make_metric_doc()), encoding="utf-8")
    enre_path.write_text(json.dumps(make_enre_doc()), encoding="utf-8")
    return metric_path, enre_path
