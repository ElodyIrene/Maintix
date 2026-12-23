"""Prompt assembly (initial vs feedback modes, plan/action/review)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def _load(name: str) -> str:
    return (_PROMPTS_DIR / name).read_text(encoding="utf-8").strip()


def _messages(system_extra: str, user: str) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": _load("system.txt") + "\n" + system_extra},
        {"role": "user", "content": user},
    ]


def build_plan_messages(context: Dict[str, Any], feedback_mode: bool) -> List[Dict[str, str]]:
    user = _load("feedback_refactor.txt" if feedback_mode else "initial_refactor.txt")
    user += "\n\n[Context]\n" + json.dumps(context, ensure_ascii=False, indent=2, default=str)
    return _messages(_load("strategy_planning.txt"), user)


def build_action_messages(context: Dict[str, Any], feedback_mode: bool) -> List[Dict[str, str]]:
    user = _load("feedback_refactor.txt" if feedback_mode else "initial_refactor.txt")
    user += "\n\n[Latest context / tool results]\n" + json.dumps(context, ensure_ascii=False, indent=2, default=str)
    return _messages(_load("agent_action.txt"), user)


def build_review_messages(diff: str, context: Dict[str, Any]) -> List[Dict[str, str]]:
    user = _load("candidate_review.txt") + "\n\n[Diff]\n" + diff[:40000] + "\n\n[Context]\n" + json.dumps(context, ensure_ascii=False, default=str)
    return _messages("", user)
