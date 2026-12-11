def MPC(method_value):
    MPC_val = 0
    # 类中所有的函数调用数量
    for method_name in method_value:
        MPC_val += method_value[method_name]['methodsInvokedQty']

    return MPC_val



def DAC(variable_list, variables, ADT_list):
    DAC_val = 0
    for var_id in variable_list:
        var_type = variables[var_id]['rawType']
        if var_type in ADT_list:
            DAC_val += 1

    return DAC_val