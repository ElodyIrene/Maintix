"""Parse structured model responses (plan / action / edit / review)."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional, Tuple


def _extract_json(text: str) -> Dict[str, Any]:
    """Parse JSON, tolerating a leading/trailing ```json fence."""
    s = text.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    return json.loads(s)


def parse_json(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        return _extract_json(text), None
    except (json.JSONDecodeError, AttributeError) as e:
        return None, f"JSON 解析失败: {e}"


def parse_plan(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    data, err = parse_json(text)
    if err:
        return None, err
    for key in ("strategy", "task_id", "target_entity_id"):
        if key not in data:
            return None, f"计划缺字段: {key}"
    return data, None


def parse_action(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    data, err = parse_json(text)
    if err:
        return None, err
    if "kind" not in data:
        return None, "动作缺 kind"
    return data, None


def parse_review(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    data, err = parse_json(text)
    if err:
        return None, err
    if "recommendation" not in data:
        return None, "审查缺 recommendation"
    return data, None


def parse_edit(text: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    data, err = parse_json(text)
    if err:
        return None, err
    if "edits" not in data or not isinstance(data.get("edits"), list):
        return None, "编辑响应缺 edits 列表"
    return data, None
