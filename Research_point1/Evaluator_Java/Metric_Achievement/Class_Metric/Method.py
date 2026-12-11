def NOVM(class_contain, variables):
    NOVM_val = 0
    for method_or_field_id in class_contain:
        if variables[method_or_field_id]['category'] == 'Method':
            # 非私有方法数量
            if 'modifiers' not in variables[method_or_field_id]:
                NOVM_val += 1
            elif 'private' not in variables[method_or_field_id]['modifiers']:
                NOVM_val += 1

    return NOVM_val


def CTM(class_contain, method_class, call):
    CTM_list = list()
    for m_src in call:
        if m_src in class_contain:
            for m_dest in call[m_src]:
                # 被调用函数和调用函数属于不同类
                if m_dest not in method_class or method_class[m_src] != method_class[m_dest]:
                    CTM_list.append(m_dest)

    CTM_val = len(set(CTM_list))

    return CTM_val


def NOSI(class_contain, method_class, call, variables):
    NOSI_list = list()
    for m_src in call:
        if m_src in class_contain:
            for m_dest in call[m_src]:
                # 被调用函数和调用函数属于不同类
                if m_dest not in method_class or method_class[m_src] != method_class[m_dest]:
                    # 调用的静态方法
                    if 'modifiers' in variables[m_dest] and 'static' in variables[m_dest]['modifiers']:
                        NOSI_list.append(m_dest)

    NOSI_val = len(set(NOSI_list))

    return NOSI_val
