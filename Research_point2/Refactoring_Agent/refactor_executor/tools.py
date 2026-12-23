"""Read-only tool registry + deterministic handlers (doc 6).

The model may only *request* registered read-only tools; every result is
produced locally, budget-limited, and carries a source hash + trust level.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import _util
from .schemas import Diagnostics, TaskEvidence


class ToolRegistry:
    def __init__(
        self,
        task: TaskEvidence,
        workspace_root: Path,
        allowed_read_paths: Dict[str, Path],
        budgets: Dict[str, Any],
        diag: Diagnostics,
    ) -> None:
        self.task = task
        self.root = workspace_root
        self.allowed_read_paths = allowed_read_paths  # rel_path -> abs path in workspace
        self.max_read_calls = int(budgets.get("max_read_calls", 6))
        self.max_read_bytes = int(budgets.get("max_read_bytes", 200000))
        self.read_calls = 0
        self.diag = diag

    def execute(self, tool: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        handler = getattr(self, f"_tool_{tool}", None)
        if handler is None:
            return {"tool": tool, "status": "tool_error", "error": f"未注册工具: {tool}"}
        if self.read_calls >= self.max_read_calls:
            return {"tool": tool, "status": "tool_error", "error": "读调用预算耗尽"}
        self.read_calls += 1
        return handler(arguments)

    def _read_file(self, rel_path: str) -> Dict[str, Any]:
        if rel_path not in self.allowed_read_paths:
            return {"status": "tool_error", "error": f"路径不在允许读取集合: {rel_path}"}
        p = self.allowed_read_paths[rel_path]
        if not p.is_file():
            return {"status": "tool_error", "error": f"文件不存在: {rel_path}"}
        data = p.read_bytes()
        truncated = len(data) > self.max_read_bytes
        content = data[: self.max_read_bytes].decode("utf-8", errors="replace")
        return {
            "status": "ok",
            "relative_path": rel_path,
            "content": content,
            "truncated": truncated,
            "byte_length": len(data),
            "source_sha256": _util.sha256_file(p),
        }

    def _tool_inspect_metric_evidence(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "tool": "inspect_metric_evidence",
            "status": "ok",
            "metric_evidence": self.task.metric_evidence,
            "main_dimension": self.task.main_dimension,
        }

    def _tool_read_target_source(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = args.get("relative_path") or self.task.relative_file
        if not rel:
            return {"tool": "read_target_source", "status": "tool_error", "error": "无目标相对路径"}
        return {"tool": "read_target_source", **self._read_file(rel)}

    def _tool_inspect_class_structure(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = args.get("relative_path") or self.task.relative_file
        result = self._read_file(rel)
        if result.get("status") != "ok":
            return {"tool": "inspect_class_structure", **result}
        return {"tool": "inspect_class_structure", "status": "ok", "relative_path": rel,
                "structure": _java_structure(result["content"])}

    def _tool_read_related_source(self, args: Dict[str, Any]) -> Dict[str, Any]:
        rel = args.get("relative_path")
        if not rel:
            return {"tool": "read_related_source", "status": "tool_error", "error": "缺 relative_path"}
        return {"tool": "read_related_source", **self._read_file(rel)}

    def _tool_inspect_build_metadata(self, args: Dict[str, Any]) -> Dict[str, Any]:
        allowed = ("pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")
        # credential/CI/secret-bearing files are NEVER sent to the model
        excluded = ("gradle.properties", "settings.xml", ".github", "Jenkinsfile", ".gitlab-ci.yml", ".env", "credentials")
        found = {}
        for name in allowed:
            p = self.root / name
            if p.is_file():
                found[name] = p.read_text(encoding="utf-8", errors="replace")[:4000]
        return {"tool": "inspect_build_metadata", "status": "ok", "files": found,
                "excluded_from_llm": list(excluded),
                "note": "仅读取构建元信息白名单，不运行任何命令；凭据/CI 配置不入模型上下文"}


_CLASS_RE = re.compile(r"\b(class|interface|enum|@interface)\s+([A-Za-z_$][\w$]*)")
_METHOD_RE = re.compile(r"^\s*(public|protected|private|static|final|synchronized|abstract|\s)*[\w<>\[\],\s.?$]+\s+([A-Za-z_$][\w$]*)\s*\([^;]*\)\s*(throws\s+[\w\s,]+)?\s*\{", re.M)
_FIELD_RE = re.compile(r"^\s*(public|protected|private|static|final|\s)*[\w<>\[\],\s.?$]+\s+([A-Za-z_$][\w$]*)\s*(=|;)", re.M)


def _java_structure(content: str) -> Dict[str, Any]:
    """Best-effort structural extraction (NOT a full Java parser)."""
    cls = _CLASS_RE.search(content)
    methods = [m.group(2) for m in _METHOD_RE.finditer(content)]
    fields = [m.group(2) for m in _FIELD_RE.finditer(content)]
    return {
        "declared_type": cls.group(1) if cls else None,
        "declared_name": cls.group(2) if cls else None,
        "method_names": methods[:200],
        "field_names": fields[:200],
        "approximate_line_count": content.count("\n") + 1,
        "parser_note": "regex-based, not a full Java parser",
    }
