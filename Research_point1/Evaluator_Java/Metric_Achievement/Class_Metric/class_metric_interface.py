from Metric_Achievement.Method_Metric.method_metric_interface import get_method_metric
from Dependency_Analysis.Modifier_Info import Judge_modifier

from Metric_Achievement.Class_Metric.QMOOD import MFA, DAM, CIS, NOM, NOP
from Metric_Achievement.Class_Metric.CK import *
from Metric_Achievement.Class_Metric.LH import *
from Metric_Achievement.Class_Metric.WeiLi import CTA, NAC, NDC
from Metric_Achievement.Class_Metric.Method import NOVM, CTM, NOSI
from Metric_Achievement.Class_Metric.Variable import *
from Metric_Achievement.Class_Metric.ModifierQty import *


def get_class_metric(class_info, class_define, variables, method_class, inherit, descendent, call, called, override,
                     overrided, parameter, method_use_field, method_define_var, ADT_list, fan_in, fan_out,
                     entity_loc):
    class_value = dict()  # 存储所有类级指标结果

    for class_id in class_info:
        class_name = variables[class_id]['qualifiedName']
        class_contain = class_info[class_id]  # 类中包含的方法和字段
        class_value[class_name] = dict()

        # 获取修饰符信息
        modifier_info = Judge_modifier(class_contain, variables)

        # 方法指标结果
        method_value = get_method_metric(variables, entity_loc, class_id, class_contain, method_class,
                                         call, called, override, overrided, parameter, method_define_var)

        # LOC
        class_value[class_name]['LOC'] = entity_loc[class_id]

        # 方法数量相关指标
        class_value[class_name]['NOVM'] = NOVM(class_contain, variables)
        # 方法调用相关指标
        class_value[class_name]['CTM'] = CTM(class_contain, method_class, call)
        class_value[class_name]['NOSI'] = NOSI(class_contain, method_class, call, variables)

        # 耦合内聚指标
        class_value[class_name]['FAN_IN'] = fan_in[class_id]
        class_value[class_name]['FAN_OUT'] = fan_out[class_id]

        # 变量数量相关指标
        class_value[class_name]['variablesQty'], variable_list = VariableQty(class_contain, variables, method_define_var)
        class_value[class_name]['NOF'] = NOF(class_contain, variables)

        # QNOOD指标集
        nom = NOM(class_contain, method_class)
        private_field = PrivateFieldQty(modifier_info)
        private_method = PrivateMethodQty(modifier_info)
        class_value[class_name]['MFA'] = MFA(class_info, class_id, method_class, inherit, nom, private_method)
        class_value[class_name]['DAM'] = DAM(private_field, class_value[class_name]['NOF'])
        class_value[class_name]['CIS'] = CIS(modifier_info)
        class_value[class_name]['NOM'] = nom
        class_value[class_name]['NOP'] = NOP(class_contain, method_class, override)

        # CK指标集
        class_value[class_name]['CBO'] = CBO(fan_in[class_id], fan_out[class_id])
        class_value[class_name]['RFC'] = RFC(class_value[class_name]['NOM'], class_value[class_name]['CTM'])
        class_value[class_name]['LCOM'] = LCOM(class_contain, method_class, method_use_field)
        class_value[class_name]['DIT'] = DIT(class_id, inherit)

        # LH指标集
        class_value[class_name]['MPC'] = MPC(method_value)
        class_value[class_name]['DAC'] = DAC(variable_list, variables, ADT_list)

        # WeiLi指标集
        class_value[class_name]['CTA'] = CTA(class_define[class_id], variables, ADT_list)
        class_value[class_name]['NAC'] = NAC(class_id, inherit)
        class_value[class_name]['NDC'] = NDC(class_id, descendent)

        # 修饰符数量指标集
        class_value[class_name]['privateMethodsQty'] = private_method
        class_value[class_name]['protectedMethodsQty'] = ProtectedMethodQty(modifier_info)
        class_value[class_name]['abstractMethodsQty'] = AbstractMethodQty(modifier_info)
        class_value[class_name]['publicFieldsQty'] = PublicFieldQty(modifier_info)
        class_value[class_name]['privateFieldsQty'] = private_field
        class_value[class_name]['protectedFieldsQty'] = ProtectedFieldQty(modifier_info)

        # 存储method级指标信息
        class_value[class_name]['methods'] = method_value

    return class_value
