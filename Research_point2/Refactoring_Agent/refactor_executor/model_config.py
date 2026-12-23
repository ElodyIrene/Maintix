"""Model configuration loading and validation (secret-separated).

Real-model config is intentionally UNCONFIGURED by default. A real ``execute``
must return ``MODEL_CONFIG_REQUIRED`` / ``SOURCE_UPLOAD_NOT_AUTHORIZED`` rather
than silently selecting a provider.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

DEFAULT_CONFIG: Dict[str, Any] = {
    "provider": {
        "kind": "UNCONFIGURED",
        "api_style": "UNCONFIGURED",
        "base_url": None,
        "base_url_env": None,
        "model_id": None,
        "api_key_env": "MAINTIX_LLM_API_KEY",
        "allow_source_upload": False,
        "supports_native_tools": None,
        "supports_json_schema": None,
    },
    "generation": {
        "temperature": None,
        "top_p": None,
        "max_output_tokens": None,
        "timeout_seconds": 90,
    },
    "limits": {
        "max_agent_actions": 12,
        "max_model_requests": 5,
        "max_read_calls": 6,
        "max_local_revisions": 1,
        "max_remote_cost_usd": None,
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_model_config(path: Optional[Path] = None) -> Dict[str, Any]:
    if path is None:
        return _deep_merge(DEFAULT_CONFIG, {})
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return _deep_merge(DEFAULT_CONFIG, data)


def is_configured(cfg: Dict[str, Any]) -> bool:
    p = cfg.get("provider", {})
    return p.get("kind") not in (None, "UNCONFIGURED") and bool(p.get("model_id"))


def source_upload_allowed(cfg: Dict[str, Any]) -> bool:
    return bool(cfg.get("provider", {}).get("allow_source_upload"))


def api_key_value(cfg: Dict[str, Any]) -> Optional[str]:
    env = cfg.get("provider", {}).get("api_key_env")
    if not env:
        return None
    return os.environ.get(env)
