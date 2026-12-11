"""
    单项目模式：
        python run.py single <项目目录> <输出目录>
        例：python run.py single G:/repos/vaadin G:/output

    批量模式：
        python run.py batch <项目根目录> <输出目录>
        例：python run.py batch G:/repos G:/output
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

from Metric_Achievement.Project_Metric.project_metric_interface import get_project_metric

# 以本文件位置定位工具，保证从任意工作目录运行都能找到 jar / cloc
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TOOL_DIR = os.path.join(SCRIPT_DIR, "tool")
ENRE_JAR = os.path.join(TOOL_DIR, "enre_java.jar")


def ensure_tool_path():
    """把 tool 目录加入 PATH，便于 LOC 指标调用 cloc.exe。"""
    path = os.environ.get("PATH", "")
    if TOOL_DIR not in path:
        os.environ["PATH"] = TOOL_DIR + os.pathsep + path


def run_enre(project_dir, work_dir):
    """调用 enre_java.jar，在 work_dir 下生成 <项目名>-enre-out/<项目名>-out.json。

    返回生成的 enre json 文件路径。注意：<项目名> 必须是项目目录名。
    """
    project_name = os.path.basename(os.path.normpath(project_dir))
    enre_out_dir = os.path.join(work_dir, f"{project_name}-enre-out")

    # 清理旧输出，避免上次失败残留影响本次
    shutil.rmtree(enre_out_dir, ignore_errors=True)

    cmd = ["java", "-jar", ENRE_JAR, "java", os.path.abspath(project_dir), project_name]
    subprocess.run(cmd, cwd=work_dir, check=True)

    enre_json = os.path.join(enre_out_dir, f"{project_name}-out.json")
    if not os.path.isfile(enre_json):
        raise FileNotFoundError(f"未找到 enre 输出文件: {enre_json}")
    return enre_json


def compute_metric(project_dir, enre_json, metric_json):
    """基于 enre 依赖 json 计算项目指标，并写入 metric_json。"""
    project_value = get_project_metric(project_dir, enre_json)
    with open(metric_json, "w", encoding="utf-8", newline="\n") as f:
        json.dump(project_value, f, ensure_ascii=False, indent=4)


def process_project(project_dir, output_dir, skip_existing=True):
    """处理单个项目：在 输出目录/项目名/ 下生成 <项目名>_enre.json 与 <项目名>_metric.json。"""
    project_name = os.path.basename(os.path.normpath(project_dir))
    project_out_dir = os.path.join(output_dir, project_name)
    os.makedirs(project_out_dir, exist_ok=True)

    enre_target = os.path.join(project_out_dir, f"{project_name}_enre.json")
    metric_target = os.path.join(project_out_dir, f"{project_name}_metric.json")

    # 已存在则跳过，便于批量模式断点续跑
    if skip_existing and os.path.isfile(metric_target) and os.path.getsize(metric_target) > 0:
        print(f"[skip] {project_name}（{metric_target} 已存在）", flush=True)
        return

    # 1) 抽取 enre 依赖
    enre_json = run_enre(project_dir, project_out_dir)

    # 2) 重命名为 <项目名>_enre.json，并清理临时目录 <项目名>-enre-out
    shutil.move(enre_json, enre_target)
    shutil.rmtree(os.path.dirname(enre_json), ignore_errors=True)

    # 3) 计算指标
    compute_metric(project_dir, enre_target, metric_target)

    print(f"[done] {project_name}: enre={enre_target}, metric={metric_target}", flush=True)


def build_parser():
    parser = argparse.ArgumentParser(description="Evaluator_Java 度量工具入口")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_single = sub.add_parser("single", help="单项目模式：输入为单个项目目录")
    p_single.add_argument("project_dir", help="项目目录，形如 XXXX/项目名")
    p_single.add_argument("output_dir", help="输出根目录，形如 XXXX")
    p_single.add_argument("--no-skip", action="store_true", help="即使指标已存在也重新计算")

    p_batch = sub.add_parser("batch", help="批量模式：输入为包含多个项目目录的根目录")
    p_batch.add_argument("input_dir", help="项目根目录，每个项目位于 输入目录/项目名")
    p_batch.add_argument("output_dir", help="输出根目录，形如 XXXX")
    p_batch.add_argument("--no-skip", action="store_true", help="即使指标已存在也重新计算")

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    ensure_tool_path()
    skip = not args.no_skip

    if args.mode == "single":
        project_dir = os.path.abspath(args.project_dir)
        if not os.path.isdir(project_dir):
            print(f"错误：项目目录不存在 {project_dir}", file=sys.stderr)
            return 1
        try:
            process_project(project_dir, args.output_dir, skip_existing=skip)
        except Exception as e:
            print(f"[error] {project_dir}: {e}", file=sys.stderr)
            return 1
        return 0

    # batch 模式
    input_dir = os.path.abspath(args.input_dir)
    if not os.path.isdir(input_dir):
        print(f"错误：输入目录不存在 {input_dir}", file=sys.stderr)
        return 1

    project_names = sorted(
        name for name in os.listdir(input_dir)
        if os.path.isdir(os.path.join(input_dir, name))
    )
    if not project_names:
        print(f"警告：输入目录下未找到项目文件夹 {input_dir}", file=sys.stderr)
        return 1

    for i, name in enumerate(project_names, 1):
        project_dir = os.path.join(input_dir, name)
        print(f"[{i}/{len(project_names)}] 处理项目: {name}", flush=True)
        try:
            process_project(project_dir, args.output_dir, skip_existing=skip)
        except Exception as e:
            print(f"[error] {name}: {e}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
