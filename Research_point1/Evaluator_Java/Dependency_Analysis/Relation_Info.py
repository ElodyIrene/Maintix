import json
from collections import defaultdict


def add_list_value(dic, id1, id2):
    if id1 not in dic:
        dic[id1] = list()
    if id2 not in dic[id1]:
        dic[id1].append(id2)


def add_dep(dic, src_id, dest_id, class_define):
    if src_id not in class_define or dest_id not in class_define:
        return
    if src_id not in dic:
        dic[src_id] = dict()
    if dest_id not in dic[src_id]:
        dic[src_id][dest_id] = 0
    dic[src_id][dest_id] += 1


def add_file_dep(file_dep, entity_file, file_name_to_id, inherit, import_val, call):
    rel_dict = defaultdict(list)
    for d in [inherit, import_val, call]:
        for key, value in d.items():
            rel_dict[key].extend(value)

    rel_dict = {key: list(set(value)) for key, value in rel_dict.items()}

    # print(entity_file)
    # print(file_name_to_id)
    for src in rel_dict:
        if src in entity_file and entity_file[src] in file_name_to_id:
            src_file_id = file_name_to_id[entity_file[src]]
            if src_file_id not in file_dep:
                file_dep[src_file_id] = list()
            for dest in rel_dict[src]:
                if dest in entity_file and entity_file[dest] in file_name_to_id:
                    dest_file_id = file_name_to_id[entity_file[dest]]
                    if dest_file_id != src_file_id:
                        file_dep[src_file_id].append(dest_file_id)

    for f in list(file_dep):
        file_dep[f] = list(set(file_dep[f]))
        if len(file_dep[f]) == 0:
            del file_dep[f]


def convert_call_to_dep(call, method_class, dep):
    for src_method_id in call:
        for dest_method_id in call[src_method_id]:
            if src_method_id in method_class and dest_method_id in method_class:
                if method_class[src_method_id] not in dep:
                    dep[method_class[src_method_id]] = dict()
                if method_class[dest_method_id] not in dep[method_class[src_method_id]]:
                    dep[method_class[src_method_id]][method_class[dest_method_id]] = 0
                dep[method_class[src_method_id]][method_class[dest_method_id]] += 1


def Relation_Info(dep_path):
    with open(dep_path, "r", encoding="utf-8", errors="ignore") as f:
        content = json.load(f)
    variables = content['variables']  # 变量列表
    cells = content['cells']  # 依赖关系列表

    entity_loc = dict()  # 实体的LOC
    entity_file = dict()  # 实体所属文件
    file_name_to_id = dict()  # 文件名对应的文件id
    method_class = dict()  # 方法所属类
    method_interface = dict()  # 方法所属接口
    method_module = dict()  # 方法所属模块
    method_define_var = dict()  # 方法定义的变量
    package_contain = dict()  # 包中包含的文件
    file_contain_class = dict()  # 文件中包含的类
    file_contain_interface = dict()  # 文件中包含的接口
    class_define = dict()  # 类中包含的方法和变量
    interface_define = dict()  # 接口中包含的方法和变量

    set_var = dict()  # 在类或方法中赋值的变量
    method_use_field = dict()  # 方法使用的字段
    parameter = dict()  # 方法接收的参数

    class_dep = dict()  # 类依赖关系矩阵 src:{dest: 依赖次数}
    file_dep = dict()  # 文件依赖关系矩阵 src:(dest1, dest2)
    file_deped = defaultdict(list)  # 文件被依赖关系矩阵
    non_inherit_dep = dict()  # 非继承耦合依赖关系矩阵
    inherit = dict()  # 基类列表
    descendent = dict()  # 派生类列表
    import_val = dict()  # 导入(包/类/方法/变量等)列表
    imported_val = dict()  # 被导入列表
    call = dict()  # 调用列表
    called = dict()  # 被调用列表
    override = dict()  # 重写列表
    overrided = dict()  # 被重写列表

    for v in variables:
        # 处理实体所属文件
        if 'File' in v:
            # print(v['id'], v)
            entity_file[v['id']] = v['File']
        # 处理实体LOC
        if 'location' in v:
            entity_loc[v['id']] = v['location']['endLine'] - v['location']['startLine'] + 1

    for c in cells:
        # Define
        if 'Define' in c['values']:
            if variables[c['dest']]['category'] == 'Method' or variables[c['dest']]['category'] == 'Variable':
                if variables[c['src']]['category'] == 'Interface':
                    if c['src'] not in interface_define:
                        interface_define[c['src']] = list()
                    interface_define[c['src']].append(c['dest'])
                    if variables[c['dest']]['category'] == 'Method':
                        method_interface[c['dest']] = c['src']

                if variables[c['src']]['category'] == 'Class':
                    if c['src'] not in class_define:
                        class_define[c['src']] = list()
                    class_define[c['src']].append(c['dest'])
                    if variables[c['dest']]['category'] == 'Method':
                        method_class[c['dest']] = c['src']
                if variables[c['src']]['category'] == 'Method' and variables[c['dest']]['category'] == 'Variable':
                    if c['src'] not in method_define_var:
                        method_define_var[c['src']] = set(list())
                    method_define_var[c['src']].add(c['dest'])

        # Contain
        if 'Contain' in c['values']:
            if variables[c['src']]['category'] == 'Package' and variables[c['dest']]['category'] == 'File':
                if c['src'] not in package_contain:
                    package_contain[c['src']] = list()
                package_contain[c['src']].append(c['dest'])
            #  Java程序中一个文件中只能有一个public类
            if variables[c['src']]['category'] == 'File' and variables[c['dest']]['category'] == 'Class':
                file_contain_class[c['src']] = (c['dest'])
            elif variables[c['src']]['category'] == 'File' and variables[c['dest']]['category'] == 'Interface':
                file_contain_interface[c['src']] = (c['dest'])


    for c in cells:
        # Set
        if 'Set' in c['values']:
            if c['src'] not in set_var:
                set_var[c['src']] = list()
            set_var[c['src']].append(c['dest'])

        # Method Inner Var_relation
        if variables[c['src']]['category'] == 'Method' and variables[c['dest']]['category'] == 'Variable':
            # UseVar
            if 'UseVar' in c['values']:
                if c['src'] not in method_use_field:
                    method_use_field[c['src']] = set(list())
                if variables[c['dest']]['global']:
                    method_use_field[c['src']].add(c['dest'])
            # Parameter
            if 'Parameter' in c['values']:
                if c['src'] not in parameter:
                    parameter[c['src']] = list()
                parameter[c['src']].append(c['dest'])

        # Inherit/Import/Implement/Cast/Reflect/Annotate
        if 'Inherit' in c['values'] or 'Import' in c['values'] or 'Implement' in c['values']:
            if 'Inherit' in c['values']:
                add_list_value(inherit, c['src'], c['dest'])
                add_list_value(descendent, c['dest'], c['src'])
            if 'Import' in c['values']:
                add_list_value(import_val, c['src'], c['dest'])
                add_list_value(imported_val, c['dest'], c['src'])
                add_dep(non_inherit_dep, c['src'], c['dest'], class_define)
            add_dep(class_dep, c['src'], c['dest'], class_define)

        if 'Call' in c['values']:
            add_list_value(call, c['src'], c['dest'])
            add_list_value(called, c['dest'], c['src'])

        # Call non-dynamic/Override (they have included in inherit, so don't need to be added in dep)
        if 'Call non-dynamic' in c['values'] or 'Override' in c['values']:
            add_list_value(override, c['src'], c['dest'])
            add_list_value(overrided, c['dest'], c['src'])

    # call -> dep
    convert_call_to_dep(call, method_class, class_dep)
    convert_call_to_dep(call, method_class, non_inherit_dep)
    # "模块名":{"类名":{方法/字段名}}
    module_info = get_module_info(package_contain, file_contain_class, class_define,
                                  method_use_field, set_var, variables)

    # 类中方法属于的模块
    for module_id in module_info:
        class_info = module_info[module_id]
        for class_id in class_info:
            class_contain = class_info[class_id]
            for method_or_field_id in class_contain:
                if method_or_field_id in method_class:
                    method_module[method_or_field_id] = module_id

    # 接口中方法属于的模块
    for package in package_contain:
        for file in package_contain[package]:
            if file in file_contain_interface and file_contain_interface[file] in interface_define:
                # 定义的方法
                for method_id in interface_define[file_contain_interface[file]]:
                    method_module[method_id] = package

    # 将File类型实体加入entity_file
    for file in file_contain_class:
        class_id = file_contain_class[file]
        if class_id in entity_file:
            entity_file[file] = entity_file[class_id]
    for file in file_contain_interface:
        interface_id = file_contain_interface[file]
        if interface_id in entity_file:
            entity_file[file] = entity_file[interface_id]
    for v in variables:
        if 'category' in v and v['category'] == 'File':
            if v['id'] in entity_file:
                file_name_to_id[entity_file[v['id']]] = v['id']


    # 将依赖转化为两个文件间的依赖关系
    add_file_dep(file_dep, entity_file, file_name_to_id, inherit, import_val, call)
    for src in file_dep:
        for dest in file_dep[src]:
            file_deped[dest].append(src)
    for f in file_deped:
        file_deped[f] = list(set(file_deped[f]))

    return (module_info, class_define, interface_define, method_class, method_interface, method_module, call, called, class_dep,
            file_dep, file_deped, non_inherit_dep, inherit, descendent, override, overrided, import_val, imported_val, parameter,
            method_define_var, method_use_field, entity_loc, variables)


def get_module_info(package_contain, file_contain_class, class_define, method_use_field, set_var, variables):
    module_info = dict()
    for package in package_contain:
        module_info[package] = dict()
        for file in package_contain[package]:
            if file in file_contain_class and file_contain_class[file] in class_define:
                contain_list = list()
                # 定义的方法和字段
                for method_or_field_id in class_define[file_contain_class[file]]:
                    contain_list.append(method_or_field_id)
                    if (variables[method_or_field_id]['category'] == 'Method'
                            and method_or_field_id in method_use_field):
                        # 方法使用的字段
                        contain_list.extend(method_use_field[method_or_field_id])
                # 定义并赋值的字段
                if file_contain_class[file] in set_var:
                    contain_list.extend(set_var[file_contain_class[file]])
                module_info[package][file_contain_class[file]] = list(set(contain_list))
        if len(module_info[package]) == 0:
            del module_info[package]
    return module_info


def rel_ADT(variables):
    ADT_list = list()
    # 抽象数据类型 —— 用户定义的类 & 接口
    for var in variables:
        if 'category' in var and var['category'] == 'Interface':
            var_name = var['qualifiedName']
            if var_name not in ADT_list:
                ADT_list.append(var_name)
        elif 'category' in var and var['category'] == 'Class':
            var_name = var['qualifiedName']
            if var_name not in ADT_list:
                ADT_list.append(var_name)

    return ADT_list
