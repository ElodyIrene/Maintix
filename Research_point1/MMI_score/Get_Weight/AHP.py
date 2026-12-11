import numpy as np
import pandas as pd

# 计算变异系数
def calculate_cv(data):
    cv = {}
    for k, v in data.items():
        if np.all(v == 0):
            continue
        if np.mean(v) == 0:  # 避免除以零
            cv[k] = 0
        else:
            cv[k] = np.std(v) / np.mean(v)

    return cv


# 通过CV生成初始判断矩阵
def build_judgment_matrix(cv, indicators):
    n = len(indicators)
    matrix = np.ones((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            if indicators[i] not in cv or indicators[j] not in cv:
                continue
            if cv[indicators[i]] == 0 or cv[indicators[j]] == 0:
                ratio = 1  # 如果某个指标的CV为0，设为中性比例1
            else:
                ratio = cv[indicators[i]] / cv[indicators[j]]
            # 将CV比值映射到1-9标度
            if ratio > 9:
                ratio = 9
            elif ratio < 1 / 9:
                ratio = 1 / 9
            matrix[i, j] = ratio
            matrix[j, i] = 1 / ratio
    return matrix


def calculate_weights(matrix):
    # 计算权重
    geom_mean = np.prod(matrix, axis=1) ** (1 / len(matrix))
    weights = geom_mean / np.sum(geom_mean)
    return weights


def check_consistency(matrix):
    # 跳过结果全部为0的指标
    if np.isnan(matrix).any():
        return np.nan
    # 检查一致性
    eigenvalues = np.linalg.eigvals(matrix)
    lambda_max = np.max(eigenvalues).real
    n = matrix.shape[0]
    CI = (lambda_max - n) / (n - 1)
    RI = {3: 0.58, 4: 0.90, 5: 1.12}.get(n, 0.58)  # 随机一致性指数
    CR = CI / RI
    return CR


def adjust_matrix(matrix, max_iter=100, step=0.1):
    # 调整矩阵至CR < 0.1
    n = matrix.shape[0]

    for _ in range(max_iter):
        CR = check_consistency(matrix)
        if CR < 0.1:
            return matrix, CR

        # 找到矛盾最严重的三角组合(i,j,k)
        max_error = 0
        worst_i, worst_j, worst_k = 0, 0, 0
        for i in range(n):
            for j in range(n):
                for k in range(n):
                    error = abs(matrix[i, j] * matrix[j, k] - matrix[i, k])
                    if error > max_error:
                        max_error = error
                        worst_i, worst_j, worst_k = i, j, k

        # 微调矛盾元素, 向几何均值靠近
        if max_error > 0:
            target = matrix[worst_i, worst_j] * matrix[worst_j, worst_k]
            current = matrix[worst_i, worst_k]
            adjustment = current + (target - current) * step
            # 限制标度在1-9范围内
            if 1 / 9 <= adjustment <= 9:
                matrix[worst_i, worst_k] = adjustment
                matrix[worst_k, worst_i] = 1 / adjustment

    return matrix, CR


def save_to_csv(weight_res, weight_path):
    df = pd.DataFrame({
        "Standard": weight_res.keys(),  # 第一列：标准名称
        "Weight": weight_res.values()  # 第二列：权重
    })

    # 保存到 Excel 文件
    df.to_csv(weight_path, index=False)

    print(f"Weight have been saved in {weight_path}")


def ahp(weight_res, standards, data_path, weight_path):
    # 读取并合并数据
    sheet1 = pd.read_excel(data_path, sheet_name="Project")
    sheet2 = pd.read_excel(data_path, sheet_name="Class")
    sheet1 = sheet1.reset_index(drop=True)
    sheet2 = sheet2.reset_index(drop=True)
    # 按列拼接
    data = pd.concat([sheet1, sheet2], axis=1)
    # print(data)

    # 计算变异系数
    cv = calculate_cv(data)

    # 生成初始判断矩阵
    initial_matrix = build_judgment_matrix(cv, standards)

    # 计算初始权重和CR
    initial_weights = calculate_weights(initial_matrix)
    initial_CR = check_consistency(initial_matrix)
    # print("初始权重:", dict(zip(standards, initial_weights)))

    # 若CR≥0.1, 自动调整矩阵
    if initial_CR >= 0.1:
        adjusted_matrix, final_CR = adjust_matrix(initial_matrix)
        final_weights = calculate_weights(adjusted_matrix)
        # print("调整后权重:", dict(zip(standards, final_weights)))
        weights = final_weights
    else:
        weights = initial_weights
        # print("CR < 0.1，无需调整")

    # 生成权重矩阵
    for standard, weight in zip(standards, weights):
        weight_res[standard] = weight

    save_to_csv(weight_res, weight_path)