"""
    1) 只计算指标（Evaluator_Java）
    python main.py metric single <项目目录> <输出目录>
    python main.py metric batch  <项目根目录> <输出目录>

    2) 搭建 MMI 训练集（生成阈值/权重/打分表 csv）
    python main.py train <输入路径> <参数输出路径>

    3) 计算 MMI 分数
    python main.py score <输入路径> <结果输出路径> <参数路径>
"""

import argparse
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
EVALUATOR_DIR = os.path.join(ROOT, "Evaluator_Java")
MMI_DIR = os.path.join(ROOT, "MMI_score")

# 两个子项目各自是独立可运行的目录，这里把它们加入 sys.path 以满足其内部 import
sys.path.insert(0, EVALUATOR_DIR)
sys.path.insert(0, MMI_DIR)


def _load_module(name, path):
    """按绝对路径加载一个 .py 文件为模块，避免两个子项目同名 run.py 的歧义。"""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


evaluator_run = _load_module("evaluator_run", os.path.join(EVALUATOR_DIR, "run.py"))
mmi_run = _load_module("mmi_run", os.path.join(MMI_DIR, "run.py"))

process_project = evaluator_run.process_project      # 只计算指标：处理单个项目
ensure_tool_path = evaluator_run.ensure_tool_path    # 把 tool/cloc.exe 加入 PATH
mmi_train = mmi_run.train                            # 搭建 MMI 训练集
mmi_calculate = mmi_run.calculate                    # 计算 MMI 分数


def cmd_metric_single(project_dir, output_dir, skip_existing=True):
    ensure_tool_path()
    project_dir = os.path.abspath(project_dir)
    if not os.path.isdir(project_dir):
        print(f"错误：项目目录不存在 {project_dir}", file=sys.stderr)
        return 1
    try:
        process_project(project_dir, output_dir, skip_existing=skip_existing)
    except Exception as e:
        print(f"[error] {project_dir}: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_metric_batch(input_dir, output_dir, skip_existing=True):
    ensure_tool_path()
    input_dir = os.path.abspath(input_dir)
    if not os.path.isdir(input_dir):
        print(f"错误：输入目录不存在 {input_dir}", file=sys.stderr)
        return 1
    projects = sorted(name for name in os.listdir(input_dir)
                      if os.path.isdir(os.path.join(input_dir, name)))
    if not projects:
        print(f"警告：输入目录下未找到项目文件夹 {input_dir}", file=sys.stderr)
        return 1
    for i, name in enumerate(projects, 1):
        print(f"[{i}/{len(projects)}] 处理项目: {name}", flush=True)
        try:
            process_project(os.path.join(input_dir, name), output_dir, skip_existing=skip_existing)
        except Exception as e:
            print(f"[error] {name}: {e}", file=sys.stderr)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Reaserch_point1 统一入口")
    sub = parser.add_subparsers(dest="op", required=True)

    # 1) 只计算指标
    p_metric = sub.add_parser("metric", help="只计算指标（Evaluator_Java）")
    metric_sub = p_metric.add_subparsers(dest="metric_mode", required=True)
    p_single = metric_sub.add_parser("single", help="单项目")
    p_single.add_argument("project_dir", help="项目目录，形如 XXXX/项目名")
    p_single.add_argument("output_dir", help="输出根目录")
    p_single.add_argument("--no-skip", action="store_true", help="即使指标已存在也重新计算")
    p_batch = metric_sub.add_parser("batch", help="批量")
    p_batch.add_argument("input_dir", help="项目根目录，每个项目位于 输入目录/项目名")
    p_batch.add_argument("output_dir", help="输出根目录")
    p_batch.add_argument("--no-skip", action="store_true", help="即使指标已存在也重新计算")

    # 2) 搭建 MMI 训练集
    p_train = sub.add_parser("train", help="搭建 MMI 训练集（生成阈值/权重/打分表）")
    p_train.add_argument("input_path", help="包含多个项目 *_metric.json 的路径")
    p_train.add_argument("output_path", help="参数输出目录")

    # 3) 计算 MMI 分数
    p_score = sub.add_parser("score", help="计算 MMI 分数")
    p_score.add_argument("input_path", help="包含多个项目 *_metric.json 的路径")
    p_score.add_argument("output_path", help="结果输出目录")
    p_score.add_argument("param_path", help="参数目录（thresholds.csv / weights.csv / score_table.csv）")

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.op == "metric":
        skip = not getattr(args, "no_skip", False)
        if args.metric_mode == "single":
            return cmd_metric_single(args.project_dir, args.output_dir, skip_existing=skip)
        return cmd_metric_batch(args.input_dir, args.output_dir, skip_existing=skip)

    if args.op == "train":
        try:
            mmi_train(args.input_path, args.output_path)
            return 0
        except Exception as e:
            print(f"[error] {e}", file=sys.stderr)
            return 1

    if args.op == "score":
        try:
            mmi_calculate(args.input_path, args.output_path, args.param_path)
            return 0
        except Exception as e:
            print(f"[error] {e}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
