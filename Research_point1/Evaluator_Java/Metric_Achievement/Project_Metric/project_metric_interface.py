from Dependency_Analysis.Relation_Info import Relation_Info, rel_ADT
from Metric_Achievement.Module_Metric.module_metric_interface import get_module_metric

from Metric_Achievement.Project_Metric.LOC import LOC
from Metric_Achievement.Project_Metric.CYC import Avg_CCN
from Metric_Achievement.Project_Metric.FileDep import PC
from Metric_Achievement.Project_Metric.MOOD import MHF, AHF, MIF, AIF, CF, PF
from Metric_Achievement.Class_Metric.QMOOD import NOH


def get_project_metric(file_path, dep_path):
    project_value = dict()  # 存储所有项目级指标结果

    # 从json文件中解析实体依赖信息
    (module_info, class_define, _, method_class, _, _, call, called, class_dep,
     file_dep, _, non_inherit_dep, inherit, descendent, override, overrided, _, _, parameter,
     method_define_var, method_use_field, entity_loc, variables) = Relation_Info(dep_path)
    ADT_list = rel_ADT(variables)

    # 模块级指标信息
    module_value = get_module_metric(module_info, class_define, variables, method_class, class_dep,
                                     inherit, descendent, call, called, override, overrided, parameter,
                                     method_use_field, method_define_var, ADT_list, entity_loc)

    # 外部工具计算指标
    project_value['LOC'] = LOC(file_path)
    project_value['Avg_CCN'] = float(format(Avg_CCN(file_path), '.4f'))

    # 文件依赖指标
    project_value['PC'] = PC(variables, file_dep)

    # MOOD
    project_value['MHF'] = MHF(module_value)
    project_value['AHF'] = AHF(module_value)
    project_value['MIF'], method_or_field_num = MIF(module_value, inherit, variables)
    project_value['AIF'] = AIF(module_value, method_or_field_num)
    project_value['CF'] = CF(module_info, module_value, non_inherit_dep)
    project_value['PF'] = PF(module_value)

    # QMOOD
    project_value['NOH'] = NOH(module_value)

    # 存储模块级指标结果
    project_value['modules'] = module_value

    return project_value
