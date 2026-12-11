def MethodInvoked(method_id, call):
    methodsInvokedQty = 0
    if method_id in call:
        methodsInvokedQty += len(call[method_id])

    return methodsInvokedQty


def MethodInvokedLocal(class_id, method_id, method_class, call):
    methodsInvokedLocalQty = 0
    if method_id in call:
        for c_m in call[method_id]:
            if c_m in method_class and method_class[c_m] == class_id:
                methodsInvokedLocalQty += 1

    return methodsInvokedLocalQty


def MethodInvokedIndirectLocal(class_id, method_id, method_class, call):
    methodsInvokedIndirectLocalQty = 0
    if method_id in call:
        indirect_local_invoke = list()  # 当前方法所有间接本地调用
        visited = dict()
        for c_m in call[method_id]:
            # 对于每个直接调用，获取其所有间接本地调用
            indirect_invoke(indirect_local_invoke, visited, call, c_m, method_class, class_id)
        methodsInvokedIndirectLocalQty += len(indirect_local_invoke)

    return methodsInvokedIndirectLocalQty


def indirect_invoke(indirect_local_invoke, visited, call, c_m, method_class, class_id):
    visited[c_m] = 1
    if c_m in call:
        # 直接调用的方法调用的方法
        for next_c_m in call[c_m]:
            if next_c_m not in visited:
                # 遍历还没有访问到的间接方法，递归查找间接方法的调用
                indirect_invoke(indirect_local_invoke, visited, call, next_c_m, method_class, class_id)
                # 调用的为本地方法
                if next_c_m in method_class and method_class[next_c_m] == class_id:
                    indirect_local_invoke.append(next_c_m)