def CTA(class_define, variables, ADT_list):
    CTA_list = list()
    for method_or_field_id in class_define:
        # 遍历类中属性
        if variables[method_or_field_id]['category'] == 'Variable':
            var_type = variables[method_or_field_id]['rawType']
            # 该属性的类型为其他类且该ADT类第一次出现
            if var_type in ADT_list and var_type not in CTA_list:
                CTA_list.append(var_type)

    return len(CTA_list)


def NAC(class_id, inherit):
    # Java中所有类都有一个公共基类Object
    NAC_val = inherit_node_num(inherit, class_id, 1)

    return NAC_val


def NDC(class_id, descendent):
    NDC_val = inherit_node_num(descendent, class_id, 0)

    return NDC_val


def inherit_node_num(rel, c, count, visited=None):
    if visited is None:
        visited = set()
    if c in visited:
        return count
    visited.add(c)
    if c in rel:
        for next_c in rel[c]:
            if next_c not in visited:
                count += 1
                count = inherit_node_num(rel, next_c, count, visited)
    return count
