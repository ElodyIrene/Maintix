def ModifierQty(entity):
    modifierQty = 0
    if 'modifiers' in entity:
        modifier_list = entity['modifiers'].split(' ')  # 修饰词列表
        modifierQty += len(modifier_list)

    return modifierQty


def PrivateMethodQty(modifier_info):
    privateMethodsQty = modifier_info['private_m']

    return privateMethodsQty


def ProtectedMethodQty(modifier_info):
    protectedMethodsQty = modifier_info['protected_m']

    return protectedMethodsQty


def AbstractMethodQty(modifier_info):
    abstractMethodsQty = modifier_info['abstract_m']

    return abstractMethodsQty


def PublicFieldQty(modifier_info):
    publicFieldsQty = modifier_info['public_f']

    return publicFieldsQty


def PrivateFieldQty(modifier_info):
    privateFieldsQty = modifier_info['private_f']

    return privateFieldsQty


def ProtectedFieldQty(modifier_info):
    protectedFieldsQty = modifier_info['protected_f']

    return protectedFieldsQty
