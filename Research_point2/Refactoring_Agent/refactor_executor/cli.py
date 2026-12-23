"""CLI for ``python -m Research_point2.Refactoring_Agent.refactor_executor``."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from . import __version__
from .errors import ExecutorError
from .executor import execute, prepare, validate_result


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m Research_point2.Refactoring_Agent.refactor_executor",
                                description="模块二：目标约束自主规划式重构 Agent")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    pr = sub.add_parser("prepare", help="不调用模型：任务/源码映射与工具白名单")
    for a in ("--locator", "--adapter", "--project", "--output"):
        pr.add_argument(a, required=True)
    pr.add_argument("--task-id", default=None)
    pr.add_argument("--allow-low-confidence", action="store_true")

    ex = sub.add_parser("execute", help="运行 Agent（Fake 或已配置真实 Provider）")
    for a in ("--locator", "--adapter", "--project", "--output"):
        ex.add_argument(a, required=True)
    ex.add_argument("--task-id", default=None)
    ex.add_argument("--feedback", default=None)
    ex.add_argument("--history", default=None)
    ex.add_argument("--scope-approval", default=None)
    ex.add_argument("--model-config", default=None)
    ex.add_argument("--provider", default="fake", choices=["fake", "real"])
    ex.add_argument("--fixture", default=None)
    ex.add_argument("--allow-low-confidence", action="store_true")

    vr = sub.add_parser("validate-result", help="校验 executor-run 产物")
    vr.add_argument("--result", required=True)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "prepare":
            report = prepare(args.locator, args.adapter, args.project, args.output, args.task_id, args.allow_low_confidence)
            print(f"[executor] prepare 完成: task={report['task']['task_id']} target={report['task']['target_file']}")
            return 0
        if args.command == "execute":
            result = execute(
                args.locator, args.adapter, args.project, args.output,
                task_id=args.task_id, feedback_path=args.feedback, history_dir=args.history,
                scope_approval_path=args.scope_approval, model_config_path=args.model_config,
                provider=args.provider, fixture_path=args.fixture,
                allow_low_confidence=args.allow_low_confidence,
            )
            print(f"[executor] 完成: status={result.status} task={result.task_id}")
            print(f"[executor] 摘要: {result.summary}")
            print(f"[executor] 输出: {result.output_dir}")
            return 0
        if args.command == "validate-result":
            out = validate_result(args.result)
            print(f"[executor] validate-result: valid={out['valid']} status={out.get('status')}")
            for prob in out["problems"]:
                print(f"  - {prob}", file=sys.stderr)
            return 0 if out["valid"] else 5
        return 2
    except ExecutorError as e:
        print(f"[executor][error] {e}", file=sys.stderr)
        return e.exit_code
    except Exception as e:  # noqa: BLE001
        print(f"[executor][internal-error] {type(e).__name__}: {e}", file=sys.stderr)
        return 1
