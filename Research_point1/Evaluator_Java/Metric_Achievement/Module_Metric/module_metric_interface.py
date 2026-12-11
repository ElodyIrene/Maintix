from Metric_Achievement.Class_Metric.class_metric_interface import get_class_metric
from Metric_Achievement.Module_Metric.Coupling import com_coupling_metric

from Metric_Achievement.Class_Metric.QMOOD import DSC


def get_module_metric(module_info, class_define, variables, method_class, dep, inherit, descendent,
                      call, called, override, overrided, parameter, method_use_field, method_define_var, ADT_list,
                      entity_loc):
    module_value = dict()  # 存储所有模块级指标结果

    for module_id in module_info:
        # 遍历该模块的所有类
        module_name = variables[module_id]['qualifiedName']
        module_value[module_name] = dict()

        fan_in, fan_out = com_coupling_metric(module_id, module_info, dep)

        # 设计中类的数量
        module_value[module_name]['DSC'] = DSC(module_info[module_id])

        module_value[module_name]['classes'] = get_class_metric(module_info[module_id], class_define, variables, method_class,
                                                                inherit, descendent, call, called, override, overrided,
                                                                parameter, method_use_field, method_define_var, ADT_list, fan_in, fan_out,
                                                                entity_loc)

    return module_value
