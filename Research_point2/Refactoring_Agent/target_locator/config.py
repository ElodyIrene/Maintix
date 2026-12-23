"""Locator configuration loading.

The config is a plain nested mapping (YAML). ``default_config()`` is the
documented default; ``load_config()`` deep-merges a YAML file over it so a
partial file (or an ablation override) only needs to specify the keys it
changes. These are *module-1 engineering/experiment parameters*, never the
frozen MMI+ training parameters (which come only from the adapter bundle).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config" / "default.yaml"


def default_config() -> Dict[str, Any]:
    with open(DEFAULT_CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    base = default_config()
    if path is None:
        return base
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return _deep_merge(base, data)
