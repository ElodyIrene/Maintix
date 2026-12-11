def CBO(c_FAN_IN, c_FAN_OUT):
    CBO_val = c_FAN_IN + c_FAN_OUT

    return CBO_val


def RFC(NOM_val, CTM_val):
    RFC_val = NOM_val + CTM_val

    return RFC_val


def LCOM(class_contain, method_class, method_use_field):
    LCOM_val = 0
    method_list = list()  # 类中所有方法
    current_method_use_field = dict()  # 方法使用的字段
    for method_or_field_id in class_contain:
        if method_or_field_id in method_class:
            method_list.append(method_or_field_id)
            if method_or_field_id in method_use_field:
                current_method_use_field[method_or_field_id] = method_use_field[method_or_field_id]

    for index1 in range(0, len(method_list)):
        for index2 in range(index1 + 1, len(method_list)):
            intersection_fields = list()  # 方法对共用字段数
            if method_list[index1] in current_method_use_field and method_list[index2] in current_method_use_field:
                intersection_fields = list(current_method_use_field[method_list[index1]].intersection(
                    current_method_use_field[method_list[index2]]))  # 找出两个列表的交集元素
            if len(intersection_fields) == 0:
                LCOM_val += 1
            else:
                LCOM_val -= 1
    if LCOM_val < 0:
        LCOM_val = 0
    return LCOM_val


def DIT(class_id, inherit):
    DIT_val = calculate_DIT(class_id, inherit)

    return DIT_val


def calculate_DIT(class_id, inherit, visited=None):
    if visited is None:
        visited = set()
    if class_id in visited:
        return -1

    if class_id not in inherit or not inherit[class_id]:
        return 0

    visited.add(class_id)

    # 递归计算所有父类的 DIT，取最大值加 1
    max_depth = 0
    for parent_id in inherit[class_id]:
        current_depth = calculate_DIT(parent_id, inherit, visited)
        if current_depth == -1:  # 如果检测到循环继承
            return -1
        if current_depth > max_depth:
            max_depth = current_depth

    # 将当前类从递归路径中移除
    visited.remove(class_id)

    return max_depth + 1
