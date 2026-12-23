"""Argparse CLI for ``python -m Research_point2.Agent_Adapter``.

Commands: ``import`` (from existing JSON), ``source`` (from Java source),
``validate`` (validate an existing bundle).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from . import __version__
from . import validator
from .constants import ADAPTER_VERSION as __version__
from .errors import AdapterError, UsageError
from .pipeline import analyze_existing, analyze_source


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m Research_point2.Agent_Adapter",
        description="研究点二工程适配层：把研究点一的 ENRE/度量/MMI+ 评分复用为可追溯数据包。",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_import = sub.add_parser("import", help="从已有 *_metric.json 与 *_enre.json 构建数据包")
    p_import.add_argument("--metrics", required=True, help="已有分层度量 JSON 路径")
    p_import.add_argument("--enre", required=True, help="ENRE 实体依赖 JSON 路径")
    p_import.add_argument("--params", required=True, help="冻结参数目录（thresholds/weights/score_table.csv）")
    p_import.add_argument("--output", required=True, help="输出目录")
    p_import.add_argument("--project-name", default=None, help="项目名（默认从度量文件名推断，仅用于展示）")
    p_import.add_argument("--project-root", default=None, help="源码根目录（可选，用于路径验证与指纹）")
    p_import.add_argument("--rp1-root", default=None, help="研究点一目录（默认仓库根/Research_point1）")
    p_import.add_argument("--force", action="store_true", help="覆盖输出目录中的适配层文件")
    p_import.add_argument("--strict", action="store_true", help="关键不一致即失败")
    p_import.add_argument("--emit-legacy-xlsx", action="store_true", default=True,
                          help="保留旧引擎 Excel 到 raw/legacy_score.xlsx（默认开启）")
    p_import.add_argument("--run-id", default=None, help="本次运行标识")

    p_source = sub.add_parser("source", help="从 Java 源码完整分析（metric single + score）")
    p_source.add_argument("--project", required=True, help="待分析 Java 项目目录")
    p_source.add_argument("--params", required=True, help="冻结参数目录")
    p_source.add_argument("--output", required=True, help="输出目录")
    p_source.add_argument("--force", action="store_true", help="覆盖输出目录中的适配层文件")
    p_source.add_argument("--rp1-root", default=None, help="研究点一目录")
    p_source.add_argument("--strict", action="store_true", help="关键不一致即失败")
    p_source.add_argument("--run-id", default=None, help="本次运行标识")

    p_validate = sub.add_parser("validate", help="校验已生成的数据包")
    p_validate.add_argument("--bundle", required=True, help="数据包目录（含 manifest.json 等）")
    p_validate.add_argument("--strict", action="store_true", help="存在错误则返回非零")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "import":
            result = analyze_existing(
                metrics_path=args.metrics,
                enre_path=args.enre,
                param_dir=args.params,
                output_dir=args.output,
                project_name=args.project_name,
                project_root=args.project_root,
                rp1_root=args.rp1_root,
                force=args.force,
                strict=args.strict,
                emit_legacy_xlsx=args.emit_legacy_xlsx,
                run_id=args.run_id,
            )
            print(f"[adapter] {result.mode} 完成: status={result.status} run_id={result.run_id}")
            print(f"[adapter] 输出目录: {result.output_dir}")
            print(f"[adapter] 摘要: {result.summary}")
            return result.exit_code

        if args.command == "source":
            result = analyze_source(
                project_dir=args.project,
                param_dir=args.params,
                output_dir=args.output,
                force=args.force,
                rp1_root=args.rp1_root,
                strict=args.strict,
                run_id=args.run_id,
            )
            print(f"[adapter] {result.mode} 完成: status={result.status} run_id={result.run_id}")
            print(f"[adapter] 输出目录: {result.output_dir}")
            print(f"[adapter] 摘要: {result.summary}")
            return result.exit_code

        if args.command == "validate":
            bundle = Path(args.bundle)
            if not bundle.is_dir():
                raise UsageError(f"数据包目录不存在: {bundle}")
            errors, warnings = validator.validate_bundle(bundle)
            for w in warnings:
                print(f"[warn] {w.get('code')}: {w.get('message')}")
            for e in errors:
                print(f"[error] {e.get('code')}: {e.get('message')}", file=sys.stderr)
            if errors and args.strict:
                return 5
            print(f"[adapter] validate 完成: errors={len(errors)} warnings={len(warnings)}")
            return 0

        return 2
    except AdapterError as e:
        print(f"[adapter][error] {e}", file=sys.stderr)
        return e.exit_code
    except KeyboardInterrupt:
        print("[adapter] 已中断", file=sys.stderr)
        return 130
    except Exception as e:  # noqa: BLE001 — never silently succeed on unexpected errors
        print(f"[adapter][internal-error] {type(e).__name__}: {e}", file=sys.stderr)
        return 1
