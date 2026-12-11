import csv
import json
import xlsxwriter


def deal_metric(project_metric_list, class_metric_list, metric_files, threshold_res):
    project_metric = {key: [] for key in project_metric_list}
    class_metric = {key: [] for key in class_metric_list}

    for file in metric_files:
        with open(file, "r", encoding="utf-8") as f:
            content = json.load(f)
        # PROJECT
        total_classes = 0  # 总类数
        metric_exceed_ratio = {metric: 0.0 for metric in class_metric_list}  # 类级指标占比
        for p_metric in project_metric_list:
            if p_metric in content:
                project_metric[p_metric].append(content[p_metric])

        modules = content['modules']
        for mkey in modules:
            # CLASS
            classes = modules[mkey]['classes']
            total_classes += len(classes)  # 项目中类的总个数
            # 初始化结果字典，存储每个指标超过阈值的比例
            for ckey in classes:
                for c_metric in class_metric_list:
                    if c_metric in classes[ckey] and c_metric in threshold_res and c_metric != 'LOC':
                        # 如果当前类的指标值超过阈值
                        if classes[ckey][c_metric] > threshold_res[c_metric]:
                            metric_exceed_ratio[c_metric] += 1
        # 计算比例（超过阈值的类数/总类数）
        for index in metric_exceed_ratio:
            if total_classes > 0:
                metric_exceed_ratio[index] = metric_exceed_ratio[index] / total_classes
            else:
                metric_exceed_ratio[index] = 0

        # class_metric存储的是超过阈值的比例
        for c_metric in metric_exceed_ratio:
            class_metric[c_metric].append(round(metric_exceed_ratio[c_metric], 4))

    return project_metric, class_metric


def combine(project_metric_list, class_metric_list, metric_files, threshold_res, combine_path):
    project_metric, class_metric = deal_metric(project_metric_list, class_metric_list, metric_files, threshold_res)

    workbook = xlsxwriter.Workbook(combine_path)
    worksheet1 = workbook.add_worksheet('Project')
    worksheet2 = workbook.add_worksheet('Class')

    col1, col2 = 0, 0
    for p_metric in project_metric.keys():
        worksheet1.write(0, col1, p_metric)
        row = 1

        for val in project_metric[p_metric]:
            worksheet1.write(row, col1, val)
            row += 1
        col1 += 1

    for c_metric in class_metric.keys():
        if c_metric == 'LOC':
            continue
        worksheet2.write(0, col2, c_metric)
        row = 1
        for val in class_metric[c_metric]:
            worksheet2.write(row, col2, val)
            row += 1
        col2 += 1

    workbook.close()

    print(f"Data have been saved in {combine_path}")
