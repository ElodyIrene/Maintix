"""MMI 训练/计算入口。

输入路径结构（evaluator-java 的输出目录）：
    输入路径/项目名/项目名_metric.json

用法：
    训练（从项目指标 json 生成阈值/权重/打分表 csv）：
        python main.py train <输入路径> <参数输出路径>

    计算（读取参数 csv，计算各项目 MMI 分数）：
        python main.py calculate <输入路径> <结果输出路径> <参数路径>
"""

import argparse
import os

import pandas as pd

from Get_Threshold.Alves import alves
from construct_MMI import origin_construct
from calculate_MMI import origin_calculate


# 度量指标列表
project_metric_list = ['CF', 'MHF', 'AHF', 'PF', 'Avg_CCN']
class_metric_list = ['CBO', 'NOF', 'NOP', 'LCOM', 'DAC', 'MPC']


def collect_projects(input_path):
    """遍历输入路径，返回 {项目名: 指标 json 路径}。指标 json 按 *_metric.json 后缀识别。"""
    projects = {}
    for name in sorted(os.listdir(input_path)):
        project_dir = os.path.join(input_path, name)
        if not os.path.isdir(project_dir):
            continue
        for fn in os.listdir(project_dir):
            if fn.endswith("_metric.json"):
                projects[name] = os.path.join(project_dir, fn)
                break
    return projects


def train(input_path, output_path):
    """训练接口：遍历输入路径下所有项目的 *_metric.json，生成参数文件。

    Args:
        input_path: 包含多个项目目录的路径
        output_path: 参数输出目录，将生成 thresholds.csv / weights.csv / score_table.csv
    """
    projects = collect_projects(input_path)
    if not projects:
        raise ValueError(f"输入路径下未找到 *_metric.json: {input_path}")

    os.makedirs(output_path, exist_ok=True)
    threshold_path = os.path.join(output_path, "thresholds.csv")
    weight_path = os.path.join(output_path, "weights.csv")
    score_path = os.path.join(output_path, "score_table.csv")
    combine_path = os.path.join(output_path, "res_data.xlsx")

    metric_files = list(projects.values())
    print(f"开始训练，共 {len(projects)} 个项目", flush=True)

    # 1) 类级指标阈值
    threshold_res = dict.fromkeys(class_metric_list, 0)
    alves(threshold_res, class_metric_list, metric_files, threshold_path)

    # 2) 权重 + 打分表
    origin_construct(combine_path, weight_path, score_path,
                     threshold_res, metric_files, project_metric_list, class_metric_list)

    print(f"训练完成，参数已保存到 {output_path}", flush=True)


def calculate(input_path, output_path, param_path):
    """计算接口：读取参数 csv，计算每个项目的指标分数与总 MMI 分数。

    Args:
        input_path: 包含多个项目目录的路径
        output_path: 结果输出目录
        param_path: 参数目录（thresholds.csv / weights.csv / score_table.csv）
    """
    projects = collect_projects(input_path)
    if not projects:
        raise ValueError(f"输入路径下未找到 *_metric.json: {input_path}")

    threshold_path = os.path.join(param_path, "thresholds.csv")
    weight_path = os.path.join(param_path, "weights.csv")
    score_path = os.path.join(param_path, "score_table.csv")

    results = []
    for project_name, metric_path in projects.items():
        score, score_dict, metric_res = origin_calculate(
            threshold_path, weight_path, score_path,
            project_metric_list, class_metric_list, metric_path)
        results.append({
            "project": project_name,
            "MMI_score": score,
            **{f"score_{k}": v for k, v in score_dict.items()},
            **{f"metric_{k}": v for k, v in metric_res.items()},
        })
        print(f"[done] {project_name}: MMI={score}", flush=True)

    df = pd.DataFrame(results)

    if len(projects) == 1:
        # 单项目：输出路径/项目名/项目名_MMI.xlsx（仅一行）
        project_name = next(iter(projects))
        out_dir = os.path.join(output_path, project_name)
        os.makedirs(out_dir, exist_ok=True)
        out_file = os.path.join(out_dir, f"{project_name}_MMI.xlsx")
    else:
        # 批量：输出路径/total_MMI.xlsx（每个项目一行）
        os.makedirs(output_path, exist_ok=True)
        out_file = os.path.join(output_path, "total_MMI.xlsx")

    df.to_excel(out_file, index=False)
    print(f"结果已保存到: {out_file}", flush=True)


def build_parser():
    parser = argparse.ArgumentParser(description="MMI 训练/计算工具")
    sub = parser.add_subparsers(dest="mode", required=True)

    p_train = sub.add_parser("train", help="训练：从项目指标 json 生成阈值/权重/打分表")
    p_train.add_argument("input_path", help="包含多个项目的输入路径（每个项目目录内有 *_metric.json）")
    p_train.add_argument("output_path", help="参数输出目录")

    p_calc = sub.add_parser("calculate", help="计算：读取参数 csv 并计算各项目 MMI 分数")
    p_calc.add_argument("input_path", help="包含多个项目的输入路径（每个项目目录内有 *_metric.json）")
    p_calc.add_argument("output_path", help="结果输出目录")
    p_calc.add_argument("param_path", help="参数目录（thresholds.csv / weights.csv / score_table.csv）")

    return parser


if __name__ == "__main__":
    args = build_parser().parse_args()
    if args.mode == "train":
        train(args.input_path, args.output_path)
    else:
        calculate(args.input_path, args.output_path, args.param_path)
