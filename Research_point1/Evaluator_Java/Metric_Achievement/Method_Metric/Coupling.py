def Fan_In(method_id, method_class, cur_class, called, overrided):
    fan_in = list()
    append_list(method_id, method_class, fan_in, cur_class)

    if method_id in called:
        for called_id in called[method_id]:
            append_list(called_id, method_class, fan_in, cur_class)

    if method_id in overrided:
        for overrided_id in overrided[method_id]:
            append_list(overrided_id, method_class, fan_in, cur_class)

    return len(set(fan_in))


def Fan_Out(method_id, method_class, cur_class, call, override):
    fan_out = list()

    if method_id in call:
        for call_id in call[method_id]:
            append_list(call_id, method_class, fan_out, cur_class)

    if method_id in override:
        for override_id in override[method_id]:
            append_list(override_id, method_class, fan_out, cur_class)

    return len(set(fan_out))


def append_list(method_id, method_class, fan_list, cur_class):
    if method_id in method_class and method_class[method_id] != cur_class:
        fan_list.append(method_class[method_id])
