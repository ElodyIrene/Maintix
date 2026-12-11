from Metric_Achievement.Class_Metric.ModifierQty import ModifierQty

from Metric_Achievement.Method_Metric.Variable import *
from Metric_Achievement.Method_Metric.Coupling import Fan_In, Fan_Out
from Metric_Achievement.Method_Metric.MethodsInvoked import (MethodInvoked, MethodInvokedLocal,
                                                             MethodInvokedIndirectLocal)


def get_method_metric(variables, entity_loc, class_id, class_contain, method_class,
                      call, called, override, overrided, parameter, method_define_var):
    method_value = dict()  # 存储所有方法级指标结果

    for method_or_field_id in class_contain:
        # 遍历该类的所有方法
        if method_or_field_id in method_class:
            method_id = method_or_field_id  # 该id表示方法
            method_name = variables[method_id]['qualifiedName']
            method_value[method_name] = dict()

            # LOC
            method_value[method_name]['LOC'] = entity_loc[method_id]

            # 耦合指标
            method_value[method_name]['FAN_IN'] = Fan_In(method_id, method_class, class_id, called, overrided)
            method_value[method_name]['FAN_OUT'] = Fan_Out(method_id, method_class, class_id, call, override)

            # 变量数量指标
            method_value[method_name]['parameter'] = Parameter(method_id, parameter)
            method_value[method_name]['variables'] = Variable(method_id, method_define_var)

            # 修饰符相关指标
            method_value[method_name]['modifiersQty'] = ModifierQty(variables[method_id])

            # 方法调用指标
            method_value[method_name]['methodsInvokedQty'] = MethodInvoked(method_id, call)
            method_value[method_name]['methodsInvokedLocalQty'] = (
                MethodInvokedLocal(class_id, method_id, method_class, call))
            method_value[method_name]['methodsInvokedIndirectLocalQty'] = (
                MethodInvokedIndirectLocal(class_id, method_id, method_class, call))

    return method_value
