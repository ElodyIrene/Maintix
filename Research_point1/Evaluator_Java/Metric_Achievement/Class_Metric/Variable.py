def VariableQty(class_contain, variables, method_define_var):
    variable_list = list()
    for method_or_field_id in class_contain:
        if variables[method_or_field_id]['category'] == 'Variable':
            variable_list.append(method_or_field_id)
        # 方法中使用的变量
        elif method_or_field_id in method_define_var:
            variable_list.extend(list(method_define_var[method_or_field_id]))

    variablesQty = len(set(variable_list))

    return variablesQty, set(variable_list)


def NOF(class_contain, variables):
    field_list = list()
    for method_or_field_id in class_contain:
        if variables[method_or_field_id]['category'] == 'Variable':
            field_list.append(method_or_field_id)

    NOF_val = len(set(field_list))

    return NOF_val
