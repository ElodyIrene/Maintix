def Judge_modifier(class_contain, variables):
    modifier_val = dict()

    modifier_val['public_f'] = 0
    modifier_val['private_f'] = 0
    modifier_val['protected_f'] = 0
    modifier_val['static_f'] = 0
    modifier_val['default_f'] = 0
    modifier_val['final_f'] = 0
    modifier_val['synchronized_f'] = 0

    modifier_val['public_m'] = 0
    modifier_val['private_m'] = 0
    modifier_val['protected_m'] = 0
    modifier_val['static_m'] = 0
    modifier_val['abstract_m'] = 0
    modifier_val['default_m'] = 0
    modifier_val['final_m'] = 0
    modifier_val['synchronized_m'] = 0

    for method_or_field_id in class_contain:
        if variables[method_or_field_id]['category'] == 'Method':
            if 'modifiers' not in variables[method_or_field_id]:
                modifier_val['default_m'] += 1
            else:
                if 'public' in variables[method_or_field_id]['modifiers']:
                    modifier_val['public_m'] += 1
                if 'private' in variables[method_or_field_id]['modifiers']:
                    modifier_val['private_m'] += 1
                if 'protected' in variables[method_or_field_id]['modifiers']:
                    modifier_val['protected_m'] += 1
                if 'static' in variables[method_or_field_id]['modifiers']:
                    modifier_val['static_m'] += 1
                    if 'public' not in variables[method_or_field_id]['modifiers'] and 'protected' not in \
                            variables[method_or_field_id]['modifiers'] and 'private' not in \
                            variables[method_or_field_id]['modifiers']:
                        modifier_val['default_m'] += 1
                if 'abstract' in variables[method_or_field_id]['modifiers']:
                    modifier_val['abstract_m'] += 1
                if 'default' in variables[method_or_field_id]['modifiers']:
                    modifier_val['default_m'] += 1
                if 'final' in variables[method_or_field_id]['modifiers']:
                    modifier_val['final_m'] += 1
                if 'synchronized' in variables[method_or_field_id]['modifiers']:
                    modifier_val['synchronized_m'] += 1
        else:
            if 'modifiers' not in variables[method_or_field_id]:
                modifier_val['default_f'] += 1
            else:
                if 'public' in variables[method_or_field_id]['modifiers']:
                    modifier_val['public_f'] += 1
                if 'private' in variables[method_or_field_id]['modifiers']:
                    modifier_val['private_f'] += 1
                if 'protected' in variables[method_or_field_id]['modifiers']:
                    modifier_val['protected_f'] += 1
                if 'static' in variables[method_or_field_id]['modifiers']:
                    modifier_val['static_f'] += 1
                    if 'public' not in variables[method_or_field_id]['modifiers'] and 'protected' not in \
                            variables[method_or_field_id]['modifiers'] and 'private' not in \
                            variables[method_or_field_id]['modifiers']:
                        modifier_val['default_f'] += 1
                if 'default' in variables[method_or_field_id]['modifiers']:
                    modifier_val['default_f'] += 1
                if 'final' in variables[method_or_field_id]['modifiers']:
                    modifier_val['final_f'] += 1
                if 'synchronized' in variables[method_or_field_id]['modifiers']:
                    modifier_val['synchronized_f'] += 1

    return modifier_val
