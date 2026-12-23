"""CLI for ``python -m Research_point2.Refactoring_Agent.feedback_control``."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from . import __version__
from .errors import FeedbackControlError
from .feedback_controller import evaluate_candidate
from .session_controller import iterate_session
from .validator import validate_result


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m Research_point2.Refactoring_Agent.feedback_control",
                                description="模块三：基于多维质量反馈的自适应迭代控制")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    ev = sub.add_parser("evaluate", help="单候选评价")
    for a in ("--executor-run", "--baseline-adapter", "--baseline-locator", "--params", "--output"):
        ev.add_argument(a, required=True)
    ev.add_argument("--build-config", default=None)
    ev.add_argument("--strict", action="store_true")
    ev.add_argument("--force", action="store_true")

    it = sub.add_parser("iterate", help="完整自适应会话（P1）")
    it.add_argument("--project", required=True)
    it.add_argument("--params", required=True)
    it.add_argument("--session-output", required=True)
    it.add_argument("--provider", default="fake", choices=["fake", "real"])
    it.add_argument("--fixture-dir", default=None)
    it.add_argument("--model-config", default=None)

    vr = sub.add_parser("validate-result", help="校验 feedback-run")
    vr.add_argument("--result", required=True)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "evaluate":
            result = evaluate_candidate(
                args.executor_run, args.baseline_adapter, args.baseline_locator,
                args.params, args.output, build_config_path=args.build_config,
            )
            print(f"[feedback] 完成: status={result.status} decision={result.candidate_decision}")
            print(f"[feedback] session_decision={result.session_decision}")
            print(f"[feedback] 输出: {result.output_dir}")
            return 0
        if args.command == "iterate":
            out = iterate_session(args.project, args.params, args.session_output,
                                  provider=args.provider, fixture_dir=args.fixture_dir,
                                  model_config_path=args.model_config)
            print(f"[feedback] session status={out.get('status')}")
            return 0
        if args.command == "validate-result":
            out = validate_result(args.result)
            print(f"[feedback] validate: valid={out['valid']} status={out.get('status')}")
            for prob in out["problems"]:
                print(f"  - {prob}", file=sys.stderr)
            return 0 if out["valid"] else 5
        return 2
    except FeedbackControlError as e:
        print(f"[feedback][error] {e.code}: {e}", file=sys.stderr)
        return e.exit_code
    except Exception as e:  # noqa: BLE001
        print(f"[feedback][internal-error] {type(e).__name__}: {e}", file=sys.stderr)
        return 1
