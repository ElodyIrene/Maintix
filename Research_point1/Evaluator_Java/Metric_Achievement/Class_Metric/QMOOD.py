def NOH(module_value):
    NOH_val = 0
    for module_name in module_value:
        class_value = module_value[module_name]['classes']
        for class_name in class_value:
            NAC_val = class_value[class_name]['NAC']  # 基类数量 == 1则为非继承类
            NDC_val = class_value[class_name]['NDC']  # 子类数量
            if NAC_val == 1 and NDC_val > 0:
                NOH_val += 1

    return NOH_val


def DSC(class_info):
    DSC_val = len(class_info)

    return DSC_val


def MFA(class_info, class_id, method_class, inherit, self_method, private_method):
    MFA_val = 0
    inherit_method = 0
    father_list = inherit_node(class_id, inherit, list())
    for father_id in father_list:
        if father_id in class_info:
            inherit_method += NOM(class_info[father_id], method_class)
    access_method = self_method + inherit_method - private_method
    if access_method != 0:
        MFA_val = round(inherit_method / access_method, 4)

    return MFA_val


def DAM(private_field, total_field):
    DAM_val = 0
    if total_field != 0:
        DAM_val = round(private_field / total_field, 4)

    return DAM_val


def CIS(modifier_info):
    CIS_val = modifier_info['public_m']

    return CIS_val


def NOM(class_contain, method_class):
    NOM_val = 0
    for method_or_field_id in class_contain:
        if method_or_field_id in method_class:
            NOM_val += 1

    return NOM_val


def NOP(class_contain, method_class, override):
    NOP_val = 0
    for m in override:
        if m in class_contain and m in method_class:
            NOP_val += 1

    return NOP_val


def inherit_node(class_id, inherit, father_list):
    if class_id in inherit:
        for father_id in inherit[class_id]:
            if father_id not in father_list:
                father_list.append(father_id)
                inherit_node(father_id, inherit, father_list)  # 间接基类
    return father_list



