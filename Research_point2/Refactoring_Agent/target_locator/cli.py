"""CLI for ``python -m Research_point2.Refactoring_Agent.target_locator``."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from . import __version__
from .errors import LocatorError
from .locator import locate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m Research_point2.Refactoring_Agent.target_locator",
        description="模块一：质量异常贡献与结构关联驱动的重构目标定位。",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("locate", help="定位重构目标")
    p.add_argument("--bundle", required=True, help="Agent_Adapter v3 输出目录")
    p.add_argument("--output", required=True, help="定位结果输出目录")
    p.add_argument("--config", default=None, help="配置文件路径（默认使用内置 default.yaml）")
    p.add_argument("--top-k", type=int, default=None, help="导出任务数量（默认取配置 top_k）")
    p.add_argument("--strict", action="store_true", help="关键缺失/覆盖率不足立即失败")
    p.add_argument("--explain", action="store_true", help="输出逐项拆解（已默认写入 ranked_targets.json）")
    p.add_argument("--min-coverage", type=float, default=None, help="class_metric_coverage 下限（默认 0.8）")
    p.add_argument("--force", action="store_true", help="覆盖输出目录中的已知输出文件")
    p.add_argument("--project-mapping", default="off", choices=["off"], help="项目级归因插件（v1 仅支持 off）")
    p.add_argument("--scale-snapshot", default=None, help="复用上次 locator_scale.snapshot.json（跨迭代冻结尺度）")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = locate(
            bundle_dir=args.bundle,
            output_dir=args.output,
            top_k=args.top_k,
            config_path=args.config,
            strict=args.strict,
            explain=args.explain,
            min_coverage=args.min_coverage,
            force=args.force,
            project_mapping=args.project_mapping,
            scale_snapshot_path=args.scale_snapshot,
        )
        print(f"[locator] 完成: status={result.status} mode={result.mode}")
        print(f"[locator] 候选 {result.num_candidates} 个，任务 {result.num_tasks} 条")
        print(f"[locator] 重点维度: {result.top_dimensions}")
        print(f"[locator] 输出: {result.output_dir}")
        return 0
    except LocatorError as e:
        print(f"[locator][error] {e}", file=sys.stderr)
        return e.exit_code
    except ValueError as e:
        print(f"[locator][error] {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"[locator][internal-error] {type(e).__name__}: {e}", file=sys.stderr)
        return 1
