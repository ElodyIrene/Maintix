"""Small shared helpers: safe JSON serialization, hashing, path resolution."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any


def json_safe(obj: Any) -> Any:
    """Recursively convert non-finite floats to None so JSON stays valid."""
    if isinstance(obj, dict):
        return {k: json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    return obj


def write_json(path: Path, obj: Any) -> None:
    """Write an object as indented UTF-8 JSON with non-finite sanitization."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(json_safe(obj), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def combined_params_fingerprint(csv_paths: list[Path]) -> str:
    """Stable combined fingerprint of the three frozen CSV files."""
    h = hashlib.sha256()
    for p in csv_paths:
        h.update(p.name.encode("utf-8"))
        h.update(b"\x00")
        h.update(sha256_file(p).encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def default_rp1_root() -> Path:
    """Derive the default Research_point1 directory from this package location."""
    # Research_point2/Agent_Adapter/_util.py -> repo_root/Research_point1
    here = Path(__file__).resolve()
    repo_root = here.parents[2]
    return repo_root / "Research_point1"


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]
