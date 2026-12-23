"""Shared helpers: JSON IO, hashing, params fingerprint (matches Adapter)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

CSV_NAMES = ("thresholds.csv", "weights.csv", "score_table.csv")


def read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def params_fingerprint(param_dir: Path) -> str:
    """Same combined fingerprint as Agent_Adapter.config_snapshot (name + sha256)."""
    h = hashlib.sha256()
    for name in CSV_NAMES:
        p = param_dir / name
        h.update(name.encode("utf-8"))
        h.update(b"\x00")
        if p.is_file():
            h.update(sha256_file(p).encode("utf-8"))
        else:
            h.update(b"<missing>")
        h.update(b"\x00")
    return h.hexdigest()
