"""LLM provider protocol + offline Fake provider."""

from .base import LLMClient, LLMResponse
from .fake import FakeProvider

__all__ = ["LLMClient", "LLMResponse", "FakeProvider"]
