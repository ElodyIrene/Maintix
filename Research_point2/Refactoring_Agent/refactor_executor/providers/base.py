"""LLM client protocol (doc 11.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol


@dataclass
class LLMResponse:
    text: str
    tool_calls: Optional[List[Dict[str, Any]]] = None
    model_id: Optional[str] = None
    provider: str = "unknown"
    request_id: Optional[str] = None
    usage: Optional[Dict[str, Any]] = None
    finish_reason: Optional[str] = None


class LLMClient(Protocol):
    def generate(
        self,
        messages: List[Dict[str, str]],
        *,
        tools: Optional[List[Dict[str, Any]]] = None,
        response_schema: Optional[Dict[str, Any]] = None,
        timeout_seconds: float = 90,
        generation_config: Optional[Dict[str, Any]] = None,
    ) -> LLMResponse: ...
