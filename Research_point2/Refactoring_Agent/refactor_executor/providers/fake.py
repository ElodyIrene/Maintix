"""Offline Fake LLM provider for deterministic Agent-loop testing.

Reads a fixture JSON: a list of ``{"role": "...", "body": {...}}`` entries
where ``role`` is one of ``plan`` / ``action`` / ``review`` and ``body`` is the
JSON payload the agent would otherwise receive from a real model. Returns them
in order; when exhausted, emits a conservative ``finish_candidate`` action so a
mis-scripted fixture cannot hang or fabricate edits.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .base import LLMResponse


class FakeProvider:
    provider = "fake"

    def __init__(self, responses: List[Dict[str, Any]]) -> None:
        self._responses = list(responses)
        self._idx = 0

    @classmethod
    def from_fixture(cls, fixture_path: Path) -> "FakeProvider":
        with open(fixture_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(data if isinstance(data, list) else [])

    def generate(
        self,
        messages: List[Dict[str, str]],
        *,
        tools: Optional[List[Dict[str, Any]]] = None,
        response_schema: Optional[Dict[str, Any]] = None,
        timeout_seconds: float = 90,
        generation_config: Optional[Dict[str, Any]] = None,
    ) -> LLMResponse:
        role = (generation_config or {}).get("role")
        # advance to the next fixture entry matching the requested role
        while self._idx < len(self._responses):
            item = self._responses[self._idx]
            if role is None or item.get("role") == role:
                self._idx += 1
                return LLMResponse(
                    text=json.dumps(item.get("body", {}), ensure_ascii=False),
                    model_id="fake", provider="fake", finish_reason="stop",
                )
            self._idx += 1
        return LLMResponse(
            text=json.dumps(
                {"schema_version": "1.0", "action_id": "fake-exhausted", "kind": "tool_call",
                 "tool": "finish_candidate", "arguments": {"reason": "fixture exhausted"}}
            ),
            model_id="fake", provider="fake", finish_reason="stop",
        )
