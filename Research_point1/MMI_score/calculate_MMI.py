import csv
import json
import pandas as pd


# 定义数值越大越好的指标
BIGER_BETTER_METRICS = {'MHF', 'AHF', 'PF', 'NOP'}


# 获取指标结果
def Metric_RES(metrics, project_metric_list, class_metric_list, threshold_res):
    metric_res = dict()
    class_num = 0
    over_threshold_class = {metric: 0 for metric in class_metric_list}    # 超过阈值的类级指标数量

    modules = metrics['modules']
    for mkey in modules:
        classes = modules[mkey]['classes']
        class_num += len(classes)
        for ckey in classes:
            class_data = classes[ckey]
            for metric in class_metric_list:
                if metric in class_data and metric in threshold_res:
                    # 获取当前指标值和阈值
                    value = class_data[metric]
                    threshold = threshold_res[metric]
                    # 判断是否超过阈值（根据指标类型）
                    if metric in BIGER_BETTER_METRICS:
                        # 数值越大越好的指标：值 < 阈值
                        if value < threshold:
                            over_threshold_class[metric] += 1
                    else:
                        # 数值越小越好的指标：值 > 阈值
                        if value > threshold:
                            over_threshold_class[metric] += 1


    # 添加项目级指标结果
    for metric in project_metric_list:
        metric_res[metric] = metrics.get(metric, 0.0)
    # 添加类级指标结果
    for metric in class_metric_list:
        if class_num > 0:
            pct = over_threshold_class[metric] / class_num
            metric_res[metric] = round(pct, 4)  # 保留4位小数
        else:
            metric_res[metric] = 0.0

    return metric_res


def Get_Score(metric_res, score_table):
    score_res = dict()

    # 计算指标得分
    for metric, value in metric_res.items():
        if metric not in score_table:
            score_res[metric] = 0
            continue

        # 获取该指标的所有阈值
        metric_score = score_table[metric]

        if metric in BIGER_BETTER_METRICS:
            # 越大越好：若 value ≤ 0分阈值，则得0分
            if value <= metric_score[0]:
                score_res[metric] = 0
                continue

            for x in range(1, 10):
                if metric_score[x] < value <= metric_score[x + 1]:
                    score_res[metric] = x
                    break
            else:
                score_res[metric] = 10  # value > 所有阈值（表现最好）

        else:
            # 越小越好：若 value ≥ 0分阈值，则得0分
            if value >= metric_score[0]:
                score_res[metric] = 0
                continue

            for x in range(1, 10):
                if metric_score[x + 1] <= value < metric_score[x]:
                    score_res[metric] = x
                    break
            else:
                score_res[metric] = 10  # value < 所有阈值（表现最好）

    return score_res


def Sum_Score(score_dict, weight_res):
    total_score = 0
    for metric, weight in weight_res.items():
        if metric in score_dict:
            # 指标得分乘以权重
            total_score += score_dict[metric] * weight

    return total_score


def get_construct_res(threshold_path, weight_path, score_path):
    # 读取阈值结果
    df_t = pd.read_csv(threshold_path)
    threshold_res = dict(zip(df_t['Metric'], df_t['80% Threshold']))

    # 读取权重结果
    df_w = pd.read_csv(weight_path)
    weight_res = dict(zip(df_w['Standard'], df_w['Weight']))

    # 读取评分结果
    score_table = dict()
    df_s = pd.read_csv(score_path)
    score_columns = []
    for col in df_s.columns:
        try:
            # 尝试将列名转为数值
            score = float(col)
            if score.is_integer() and 0 <= score <= 10:  # 只保留0-10的整数分
                score_columns.append(col)
        except (ValueError, TypeError):
            continue
    for _, row in df_s.iterrows():
        metric = row['Standard']
        score_table[metric] = {
            int(score): row[score]
            for score in score_columns
        }

    return threshold_res, weight_res, score_table


def origin_calculate(threshold_path, weight_path, score_path,
                     project_metric_list, class_metric_list, metric_path):
    # 获取阈值、权重、评分规则结果
    threshold_res, weight_res, score_table = get_construct_res(threshold_path, weight_path, score_path)
    # print(threshold_res)
    # print(weight_res)
    # print(score_table)

    # 获取所有指标结果
    with open(metric_path, "r", encoding="utf-8") as f:
        metrics = json.load(f)
    # 获取指标结果(类级指标为占比)
    metric_res = Metric_RES(metrics, project_metric_list, class_metric_list, threshold_res)

    # 计算所有标准得分
    score_dict = Get_Score(metric_res, score_table)
    total_score = Sum_Score(score_dict, weight_res)

    # print(score_dict)

    return total_score, score_dict, metric_res
