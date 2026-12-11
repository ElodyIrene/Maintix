from scipy.sparse import csr_matrix
import numpy as np


def PC(variables, file_dep):
    # 计算文件数量
    file_list = list()
    for var in variables:
        if 'category' in var and var['category'] == 'File':
            file_list.append(var['id'])
    file_num = len(file_list)

    # 获取所有文件编号
    all_files = set(file_dep.keys()) | {dep for deps in file_dep.values() for dep in deps}
    file_list = sorted(all_files)  # 按编号排序，保证索引稳定
    file_index = {file: i for i, file in enumerate(file_list)}  # 映射到 0~N-1

    file_num_r = len(file_list)  # 实际文件数量

    # 初始化 DSM 矩阵
    DSM = np.zeros((file_num_r, file_num_r), dtype=int)

    # 填充 DSM（直接依赖）
    for src, deps in file_dep.items():
        for dep in deps:
            DSM[file_index[src], file_index[dep]] = 1

    # 计算传递闭包（矩阵幂运算）
    DSM = csr_matrix(DSM)  # 转换为稀疏矩阵格式
    prev_DSM = None
    while prev_DSM is None or (DSM != prev_DSM).nnz > 0:  # 直到不再变化
        prev_DSM = DSM.copy()
        DSM = (DSM + DSM @ DSM).minimum(1)  # 限制为 0/1
    DSM = DSM.toarray()

    # 计算 PC 值
    non_empty_cells = np.count_nonzero(DSM) + file_num
    total_cells = file_num * file_num
    PC_val = (non_empty_cells / total_cells) * 100  # 转换为百分比

    print(f'PC: {round(PC_val, 2)}%')

    return round(PC_val, 4)