from collections import defaultdict

def MHF(module_value):
    MHF_val = 0
    hidden_method = 0
    total_method = 0
    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            hidden_method += class_value[class_name]['privateMethodsQty'] + class_value[class_name]['protectedMethodsQty']
            total_method += class_value[class_name]['NOM']

    if total_method != 0:
        MHF_val = round(hidden_method / total_method, 4)
    return MHF_val


def AHF(module_value):
    AHF_val = 0
    hidden_field = 0
    total_field = 0
    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            hidden_field += class_value[class_name]['privateFieldsQty'] + class_value[class_name]['protectedFieldsQty']
            total_field += class_value[class_name]['NOF']

    if total_field != 0:
        AHF_val = round(hidden_field / total_field, 4)
    return AHF_val


def MIF(module_value, inherit, variables):
    MIF_val = 0
    inherit_method = 0
    all_method = 0
    method_or_field_num = rel_inherit_data(module_value, inherit, variables)
    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            class_member = method_or_field_num[class_name]
            override_method = class_value[class_name]['NOP']
            inherit_method += class_member['inherit_method'] - override_method
            all_method += inherit_method + class_member['self_method']

    if all_method != 0:
        MIF_val = round(inherit_method / all_method, 4)
    return MIF_val, method_or_field_num


def AIF(module_value, method_or_field_num):
    AIF_val = 0
    inherit_field = 0
    all_field = 0
    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            class_member = method_or_field_num[class_name]
            inherit_field += class_member['inherit_field']
            all_field += inherit_field + class_member['self_field']

    if all_field != 0:
        AIF_val = round(inherit_field / all_field, 4)
    return AIF_val


def CF(module_info, module_value, non_inherit_dep):
    CF_val = 0
    class_num = 0  # 类总数
    descendant = 0  # 子类总数
    non_inherit_num = 0  # 非继承耦合数量
    class_list = list()

    for module_id in module_info:
        for class_id in module_info[module_id]:
            class_list.append(class_id)

    # 计算非继承耦合总数
    for class_id in non_inherit_dep:
        if class_id in class_list:
            for dep_id in non_inherit_dep[class_id]:
                if dep_id != class_id and dep_id in class_list:
                    non_inherit_num += non_inherit_dep[class_id][dep_id]
    # 分母
    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            class_num += 1
            descendant += class_value[class_name]['NDC']

    # 分母 = class_num^2 - class_num - 2 * descendant
    denominator = class_num * class_num - class_num - 2 * descendant
    if denominator != 0:
        CF_val = round(non_inherit_num / denominator, 4)

    return CF_val


def PF(module_value):
    PF_val = 0
    override_method = 0
    denominator = 0  # 分母 = new_method * descendant
    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            tmp_override_num = class_value[class_name]['NOP']
            override_method += tmp_override_num
            new_method = class_value[class_name]['NOM'] - tmp_override_num
            descendant = class_value[class_name]['NDC']
            denominator += new_method * descendant

    if denominator != 0:
        PF_val = round(override_method / denominator, 4)
    return PF_val


def rel_inherit_data(module_value, inherit, variables):
    inherit_info = defaultdict(list)
    class_info = dict()
    method_or_field_num = dict()

    for class_id in inherit:
        class_name = variables[class_id]['qualifiedName']
        father_list = inherit_node(inherit, class_id, list(), variables)
        inherit_info[class_name] = father_list

    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            class_info[class_name] = class_value[class_name]

    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            inherit_method, inherit_field = 0, 0
            father = inherit_info[class_name]
            for father_class in father:
                if father_class in class_info:
                    inherit_method += int(class_info[father_class]['NOM'])
                    inherit_field += int(class_info[father_class]['NOF'])

            method_or_field_num[class_name] = dict(inherit_method=inherit_method, inherit_field=inherit_field,
                                                   self_method=int(class_value[class_name]['NOM']),
                                                   self_field=int(class_value[class_name]['NOF']),)
    return method_or_field_num


def inherit_node(inherit, class_id, father_list, variables):
    if class_id in inherit:
        for father_id in inherit[class_id]:
            father_name = variables[father_id]['qualifiedName']
            if father_name not in father_list:
                father_list.append(father_name)
                inherit_node(inherit, father_id, father_list, variables)  # 间接基类
    return father_list