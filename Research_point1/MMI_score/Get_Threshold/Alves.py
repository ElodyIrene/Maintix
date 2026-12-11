import json
import pandas as pd
from collections import defaultdict


# 定义数值越大越好的指标
BIGER_BETTER_METRICS = {'NOP'}


# 读取JSON文件并转换为DataFrame格式
def read_json_file(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    rows = []
    # 遍历modules下的所有类
    for module_data in data['modules'].values():
        for class_name, class_info in module_data['classes'].items():
            row = {'class_name': class_name}
            row.update(class_info)
            rows.append(row)

    df = pd.DataFrame(rows)
    # 确保LOC列存在并作为第二列
    if 'LOC' in df.columns:
        cols = ['class_name', 'LOC'] + [col for col in df.columns if col not in ['class_name', 'LOC']]
        df = df[cols]
    return df


# 计算每个实体的权重比例
def calculate_weight_ratios(df, loc_column='LOC'):
    total_LOC = df[loc_column].sum()
    df['WeightRatio'] = df[loc_column] / total_LOC
    return df


# 聚合权重（相同指标值的实体合并权重）
def aggregate_weights(df, metric_column):
    # 确保指标列是数值类型
    if not pd.api.types.is_numeric_dtype(df[metric_column]):
        # 如果不是数值类型，转换为数值
        df[metric_column] = pd.to_numeric(df[metric_column])
    df = df.dropna(subset=[metric_column])  # 过滤掉NaN值

    aggregated_weights = df.groupby(metric_column)['WeightRatio'].sum().reset_index()
    aggregated_weights = aggregated_weights.sort_values(by=metric_column)
    return aggregated_weights


# 计算累积分布
def calculate_cumulative_distribution(aggregated_weights, metric_column):
    cumulative_distribution = []
    total_weight = aggregated_weights['WeightRatio'].sum()
    cumulative_weight = 0

    # 根据指标指向决定排序方向
    # 越大越好的指标，从大到小累积
    # 其他指标，从小到大累积
    ascending = metric_column not in BIGER_BETTER_METRICS
    aggregated_weights = aggregated_weights.sort_values(by=metric_column, ascending=ascending)

    for _, row in aggregated_weights.iterrows():
        cumulative_weight += row['WeightRatio']
        # 归一化
        cumulative_distribution.append((row[metric_column], cumulative_weight / total_weight))

    return cumulative_distribution


# 计算不同百分比对应的阈值
def calculate_thresholds(cumulative_distribution, percentages):
    thresholds = {}
    for percentage in percentages:
        for mc, cumulative_weight in cumulative_distribution:
            if cumulative_weight >= percentage:
                thresholds[percentage] = mc
                break
    return thresholds


# 处理单个文件并返回聚合后的权重
def process_file(file_path, class_metric_list):
    df = read_json_file(file_path)
    metric_results = {}

    # 只处理类级指标
    for metric_column in class_metric_list:
        if metric_column in df.columns:
            df_with_ratios = calculate_weight_ratios(df)
            aggregated_weights = aggregate_weights(df_with_ratios, metric_column)
            metric_results[metric_column] = aggregated_weights

    return metric_results


# 将所有项目的度量值权重归一化并聚合
def aggregate_all_projects(file_paths, class_metric_list):
    all_metrics = defaultdict(list)

    # 遍历所有文件，聚合每个文件的度量值权重
    for file_path in file_paths:
        metric_results = process_file(file_path, class_metric_list)
        for metric_column, aggregated_weights in metric_results.items():
            all_metrics[metric_column].append(aggregated_weights)

    # 合并所有项目的度量值权重
    global_aggregated_weights = {}
    for metric_column, weights_list in all_metrics.items():
        if weights_list:
            combined_weights = pd.concat(weights_list)  # 合并所有项目的权重
            # 按度量值聚合权重
            combined_weights = combined_weights.groupby(metric_column)['WeightRatio'].sum().reset_index()
            combined_weights['WeightRatio'] /= len(file_paths)  # 归一化：权重除以项目总数

            # 根据指标指向决定排序方向
            ascending = metric_column not in BIGER_BETTER_METRICS
            combined_weights = combined_weights.sort_values(by=metric_column, ascending=ascending)

            global_aggregated_weights[metric_column] = combined_weights

    return global_aggregated_weights


# 计算全局阈值并保存结果
def calculate_global_thresholds(threshold_res, class_metric_list, global_aggregated_weights, threshold_path):
    # 存储结果到阈值矩阵
    for metric in class_metric_list:
        if metric in global_aggregated_weights:
            aggregated_weights = global_aggregated_weights[metric]
            cumulative_distribution = calculate_cumulative_distribution(aggregated_weights, metric)
            thresholds = calculate_thresholds(cumulative_distribution, (0.8,))
            threshold_res[metric] = thresholds.get(0.8, 0)

    results = []
    for metric_column in class_metric_list:
        if metric_column in global_aggregated_weights:
            aggregated_weights = global_aggregated_weights[metric_column]
            # 计算累积分布
            cumulative_distribution = calculate_cumulative_distribution(aggregated_weights, metric_column)
            thresholds = calculate_thresholds(cumulative_distribution, (0.70, 0.80, 0.90))
            results.append({
                'Metric': metric_column,
                '70% Threshold': thresholds.get(0.70, None),
                '80% Threshold': thresholds.get(0.80, None),
                '90% Threshold': thresholds.get(0.90, None)
            })

    results_df = pd.DataFrame(results)
    results_df.to_csv(threshold_path, index=False)
    print(f"Threshold have been saved in {threshold_path}")


# 处理所有JSON文件并生成全局阈值
def alves(threshold_res, class_metric_list, metric_files, threshold_path):
    # 聚合所有项目的度量值权重
    global_aggregated_weights = aggregate_all_projects(metric_files, class_metric_list)

    calculate_global_thresholds(threshold_res, class_metric_list, global_aggregated_weights, threshold_path)
