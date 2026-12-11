import numpy as np
import pandas as pd

# 定义数值越大越好的指标
BIGER_BETTER_METRICS = {'MHF', 'AHF', 'PF', 'NOP'}


# 根据结果分布计算规则的评分标准
def calculate_thresholds(data, standards, k=0.5):
    thresholds = {}
    for col in data.columns:
        if col in standards:
            col_data = data[col]
            min_val = col_data.min()
            max_val = col_data.max()

            # 生成0-10分的阈值
            score_points = np.arange(0, 12, 1)
            threshold_values = []

            for score in score_points:
                if score == 0:
                    x = min_val if col in BIGER_BETTER_METRICS else max_val
                elif score == 11:
                    x = max_val if col in BIGER_BETTER_METRICS else min_val
                else:
                    s = score / 10
                    eps = 1e-6
                    s = min(max(s, eps), 1 - eps)

                    # logit = sigmoid 的逆变换
                    z = np.log(s / (1 - s))

                    # 通过 sigmoid 进行归一化（k 为陡度系数）
                    sigmoid_value = 1 / (1 + np.exp(-k * z))

                    if col in BIGER_BETTER_METRICS:
                        x = min_val + (max_val - min_val) * sigmoid_value
                    else:
                        x = max_val - (max_val - min_val) * sigmoid_value
                threshold_values.append(x)

            thresholds[col] = [threshold_values[1]] + threshold_values[1:-1]
            # print(col, thresholds[col])

    return thresholds


# 保存评分标准
def save_to_csv(thresholds, output_file):
    # 创建DataFrame
    scores = [i for i in np.arange(0, 11, 1)]
    df = pd.DataFrame(thresholds).T
    df.columns = scores
    # 添加指标名列和评分标准说明
    df.insert(0, "Standard", df.index)

    df.to_csv(output_file, index=False)


def sigmoid(standards, data_path, score_path):
    # 读取并合并所有sheet数据
    all_sheets = pd.read_excel(data_path, sheet_name=None)
    data = pd.concat(all_sheets.values(), ignore_index=True)

    # 计算每个得分对应的阈值
    thresholds = calculate_thresholds(data, standards)

    # 保存结果
    save_to_csv(thresholds, score_path)
    print(f"Score have been saved in {score_path}")