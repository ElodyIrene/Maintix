def com_coupling_metric(module_id, module_info, dep):
    """计算模块内每个类的扇入(fan_in)和扇出(fan_out)。"""
    fan_in = dict()
    fan_out = dict()

    # 模块内耦合：同一模块内类之间的依赖
    for id1 in module_info[module_id]:
        cur_class_odd = 0  # 扇出：id1 依赖的其他类数量
        cur_class_idd = 0  # 扇入：依赖 id1 的其他类数量
        for id2 in module_info[module_id]:
            if id1 != id2:
                if id1 in dep and id2 in dep[id1] and dep[id1][id2] != 0:
                    cur_class_odd += 1
                elif id2 in dep and id1 in dep[id2] and dep[id2][id1] != 0:
                    cur_class_idd += 1
        fan_in[id1] = cur_class_idd
        fan_out[id1] = cur_class_odd

    # 模块间耦合：跨模块类之间的依赖
    for module in module_info:
        if module != module_id:
            for id1 in module_info[module_id]:
                cur_class_odd = 0
                cur_class_idd = 0
                for id2 in module_info[module]:
                    if id1 in dep and id2 in dep[id1] and dep[id1][id2] != 0:
                        cur_class_odd += 1
                    elif id2 in dep and id1 in dep[id2] and dep[id2][id1] != 0:
                        cur_class_idd += 1
                fan_in[id1] += cur_class_idd
                fan_out[id1] += cur_class_odd

    return fan_in, fan_out
