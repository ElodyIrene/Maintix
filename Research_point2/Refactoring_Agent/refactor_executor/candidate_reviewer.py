"""Candidate review: deterministic checks + bounded LLM self-review (doc 9.2)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from . import _util
from .providers.base import LLMClient
from . import prompt_builder
from . import response_parser

_PUBLIC_METHOD_RE = re.compile(r"\bpublic\s+(?:static\s+|final\s+|synchronized\s+|abstract\s+)*[\w<>\[\],\s.?$]+\s+([A-Za-z_$][\w$]*)\s*\(([^)]*)\)")
_PUBLIC_FIELD_RE = re.compile(r"\bpublic\s+(?:static\s+|final\s+)*[\w<>\[\],\s.?$]+\s+([A-Za-z_$][\w$]*)\s*[=;]")


def _public_signatures(content: str) -> set:
    sigs = set()
    for m in _PUBLIC_METHOD_RE.finditer(content):
        params = "".join(m.group(2).split())
        sigs.add(("method", m.group(1), params))
    for m in _PUBLIC_FIELD_RE.finditer(content):
        sigs.add(("field", m.group(1)))
    return sigs


def deterministic_review(
    changed_files: List[Dict[str, Any]],
    workspace_root: Path,
    baseline_contents: Dict[str, str],
) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    public_api_changed = False
    total_added = 0
    total_removed = 0
    for cf in changed_files:
        path = cf["path"]
        if cf["operation"] == "create":
            findings.append({"level": "info", "path": path, "message": "新建文件"})
            continue
        new_content = (workspace_root / path).read_text(encoding="utf-8")
        old_content = baseline_contents.get(path, "")
        old_sigs = _public_signatures(old_content)
        new_sigs = _public_signatures(new_content)
        removed = old_sigs - new_sigs
        if removed:
            public_api_changed = True
            findings.append({"level": "warning", "path": path, "message": "公共签名缺失",
                             "removed": sorted(str(s) for s in removed)})
        # rough size delta
        total_added += max(0, len(new_content) - len(old_content))
        total_removed += max(0, len(old_content) - len(new_content))

    return {
        "deterministic": {
            "changed_file_count": len(changed_files),
            "public_api_changed": public_api_changed,
            "approximate_added_chars": total_added,
            "approximate_removed_chars": total_removed,
            "findings": findings,
        }
    }


def llm_review(
    client: LLMClient,
    diff: str,
    context: Dict[str, Any],
    generation_config: Dict[str, Any],
) -> Dict[str, Any]:
    messages = prompt_builder.build_review_messages(diff, context)
    resp = client.generate(messages, generation_config={**generation_config, "role": "review"})
    data, err = response_parser.parse_review(resp.text)
    if err or data is None:
        return {"recommendation": "abstain", "review_findings": [{"error": err}], "parse_error": err}
    rec = data.get("recommendation")
    if rec not in ("finish", "revise_locally", "abstain"):
        rec = "abstain"
    return {"recommendation": rec, "review_findings": data.get("review_findings", [])}
