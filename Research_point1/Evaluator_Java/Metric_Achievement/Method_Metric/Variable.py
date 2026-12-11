def Parameter(method_id, parameter):
    parametersQty = 0
    if method_id in parameter:
        parametersQty += len(parameter[method_id])

    return parametersQty


def Variable(method_id, method_define_var):
    variablesQty = 0
    if method_id in method_define_var:
        variablesQty += len(method_define_var[method_id])

    return variablesQty
