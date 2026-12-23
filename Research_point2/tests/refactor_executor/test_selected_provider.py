"""Offline tests for SelectedProvider (no network): URL/key resolution + response parsing."""

import os
import unittest

from Research_point2.Refactoring_Agent.refactor_executor.providers.selected_provider import SelectedProvider


def _cfg(**provider_overrides):
    provider = {
        "kind": "OpenRouter",
        "api_style": "openai_compatible",
        "base_url": "https://openrouter.ai/api/v1",
        "base_url_env": None,
        "model_id": "deepseek/deepseek-v4.1-flash",
        "api_key_env": "TEST_MAINTIX_KEY",
        "allow_source_upload": True,
    }
    provider.update(provider_overrides)
    return {
        "provider": provider,
        "generation": {"temperature": 0.1, "top_p": None, "max_output_tokens": 4096, "timeout_seconds": 90},
        "retry": {"max_retries": 2},
    }


class TestSelectedProviderOffline(unittest.TestCase):
    def setUp(self):
        os.environ["TEST_MAINTIX_KEY"] = "dummy"

    def tearDown(self):
        os.environ.pop("TEST_MAINTIX_KEY", None)
        os.environ.pop("TEST_BASE_URL", None)

    def test_endpoint_appends_chat_completions(self):
        cl = SelectedProvider(_cfg())  # base_url ends with /v1
        self.assertEqual(cl._endpoint(), "https://openrouter.ai/api/v1/chat/completions")

    def test_endpoint_adds_v1_when_base_lacks_it(self):
        cl = SelectedProvider(_cfg(base_url="https://openrouter.ai/api"))
        self.assertEqual(cl._endpoint(), "https://openrouter.ai/api/v1/chat/completions")

    def test_base_url_from_env(self):
        os.environ["TEST_BASE_URL"] = "https://gateway.example/v1"
        cl = SelectedProvider(_cfg(base_url=None, base_url_env="TEST_BASE_URL"))
        self.assertEqual(cl._endpoint(), "https://gateway.example/v1/chat/completions")

    def test_missing_key_raises(self):
        os.environ.pop("TEST_MAINTIX_KEY", None)
        with self.assertRaises(ValueError):
            SelectedProvider(_cfg())

    def test_to_response_parses_content(self):
        cl = SelectedProvider(_cfg())
        r = cl._to_response({
            "id": "gen-1", "model": "deepseek/deepseek-v4.1-flash",
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "{\"kind\":\"ok\"}"}}],
        })
        self.assertEqual(r.text, '{"kind":"ok"}')
        self.assertEqual(r.finish_reason, "stop")
        self.assertEqual(r.model_id, "deepseek/deepseek-v4.1-flash")


if __name__ == "__main__":
    unittest.main()
