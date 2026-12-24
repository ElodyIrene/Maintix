"""Real OpenAI-compatible provider (OpenRouter / DeepSeek) for module 2.

Speaks the ``POST {base_url}/v1/chat/completions`` protocol. The agent drives
the model with JSON-in-text (no native tool calling), so we return
``choices[0].message.content`` as the response text and ignore any separate
``reasoning`` field emitted by reasoning models.

Secrets stay out of the repo: the API key is read from the environment variable
named by ``provider.api_key_env``; the base URL may come from
``provider.base_url`` or from the environment variable named by
``provider.base_url_env``.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from .base import LLMResponse

_RETRYABLE_HTTP = (429, 500, 502, 503, 504)


class SelectedProvider:
    provider = "selected"

    def __init__(self, config: Dict[str, Any]) -> None:
        p = config.get("provider", {}) or {}
        g = config.get("generation", {}) or {}
        r = config.get("retry", {}) or {}

        self._model_id = p.get("model_id")
        if not self._model_id:
            raise ValueError("provider.model_id 未配置")
        self._base_url = self._resolve_base_url(p)
        self._api_key = self._resolve_api_key(p)
        self._gen = {
            "temperature": g.get("temperature"),
            "top_p": g.get("top_p"),
            "max_tokens": g.get("max_output_tokens"),
        }
        self._reasoning = p.get("reasoning")  # 如 {"enabled": false} 关闭推理模型的 reasoning
        self._timeout = float(g.get("timeout_seconds") or 90)
        self._max_retries = int(r.get("max_retries") or 2)

    @staticmethod
    def _resolve_base_url(p: Dict[str, Any]) -> str:
        env_name = p.get("base_url_env")
        if env_name and os.environ.get(env_name):
            return os.environ[env_name].rstrip("/")
        base = p.get("base_url")
        if base:
            return str(base).rstrip("/")
        raise ValueError("provider.base_url / base_url_env 均未配置")

    @staticmethod
    def _resolve_api_key(p: Dict[str, Any]) -> str:
        env_name = p.get("api_key_env") or "MAINTIX_LLM_API_KEY"
        key = os.environ.get(env_name)
        if not key:
            raise ValueError(f"API key 环境变量未设置: {env_name}")
        return key

    def _endpoint(self) -> str:
        if self._base_url.endswith("/v1"):
            return self._base_url + "/chat/completions"
        return self._base_url + "/v1/chat/completions"

    def generate(
        self,
        messages: List[Dict[str, str]],
        *,
        tools: Optional[List[Dict[str, Any]]] = None,
        response_schema: Optional[Dict[str, Any]] = None,
        timeout_seconds: float = 90,
        generation_config: Optional[Dict[str, Any]] = None,
    ) -> LLMResponse:
        gen = generation_config or {}
        body: Dict[str, Any] = {"model": self._model_id, "messages": messages}

        temperature = gen.get("temperature", self._gen["temperature"])
        top_p = gen.get("top_p", self._gen["top_p"])
        max_tokens = gen.get("max_output_tokens", self._gen["max_tokens"])
        if temperature is not None:
            body["temperature"] = temperature
        if top_p is not None:
            body["top_p"] = top_p
        if max_tokens is not None:
            body["max_tokens"] = int(max_tokens)
        if self._reasoning is not None:
            body["reasoning"] = self._reasoning

        timeout = float(gen.get("timeout_seconds") or timeout_seconds or self._timeout)
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

        last_exc: Optional[Exception] = None
        for attempt in range(self._max_retries + 1):
            req = urllib.request.Request(self._endpoint(), data=payload, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                return self._to_response(data)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", errors="replace")[:500]
                if e.code in _RETRYABLE_HTTP and attempt < self._max_retries:
                    last_exc = e
                    time.sleep(min(2 ** attempt, 8))
                    continue
                raise RuntimeError(f"LLM HTTP {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                last_exc = e
                if attempt < self._max_retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                raise RuntimeError(f"LLM 连接失败: {e}") from e
        raise RuntimeError(f"LLM 请求重试耗尽: {last_exc}")

    def _to_response(self, data: Dict[str, Any]) -> LLMResponse:
        choices = data.get("choices") or []
        text = ""
        finish_reason = None
        if choices:
            message = choices[0].get("message") or {}
            text = message.get("content") or ""
            finish_reason = choices[0].get("finish_reason")
        return LLMResponse(
            text=text,
            model_id=data.get("model") or self._model_id,
            provider=self.provider,
            request_id=data.get("id"),
            usage=data.get("usage"),
            finish_reason=finish_reason,
        )
