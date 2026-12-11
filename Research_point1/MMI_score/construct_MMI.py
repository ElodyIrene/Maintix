from Data_Deal.combine_res import combine
from Get_Weight.AHP import ahp
from Get_Score.Sigmoid import sigmoid


def origin_construct(combine_path, weight_path, score_path,
                     threshold_res, metric_files, project_metric_list, class_metric_list):
    standards = project_metric_list + class_metric_list

    # 整合所有度量指标(每个项目对应一行，每个标准对应一列)
    # 类级指标为占比，项目级指标为直接结果
    combine(project_metric_list, class_metric_list, metric_files, threshold_res, combine_path)

    # 通过AHP计算每条标准的权重(得到权重矩阵)
    weight_res = dict.fromkeys(standards, 0)
    ahp(weight_res, standards, combine_path, weight_path)

    # 通过Sigmoid计算每条标准的评分规则
    sigmoid(standards, combine_path, score_path)