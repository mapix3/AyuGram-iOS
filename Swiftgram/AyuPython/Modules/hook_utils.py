import _ayu
import _ayu_java
from _ayu_java import JavaClass, class_of, is_phantom
from java import jclass, jarray, dynamic_proxy, cast

JavaObject = _ayu_java.JavaObject


def _target(value):
    return value.target if isinstance(value, JavaClass) else value


def find_class(class_name):
    if not class_name:
        return None
    return _ayu_java.jclass(class_name)


def get_private_field(obj, field_name):
    if obj is None:
        return None
    try:
        value = getattr(_target(obj), str(field_name))
    except Exception:
        return None
    return None if is_phantom(value) else value


def set_private_field(obj, field_name, new_value):
    if obj is None:
        return False
    import _ayu_hooks
    _ayu_hooks.honest(_target(obj), str(field_name))
    try:
        setattr(_target(obj), str(field_name), new_value)
        return True
    except Exception:
        return False


def get_static_private_field(clazz, field_name):
    return get_private_field(clazz, field_name)


def set_static_private_field(clazz, field_name, new_value):
    return set_private_field(clazz, field_name, new_value)


def java_class(clazz):
    return class_of(_target(clazz)) if clazz is not None else None


def get_method(clazz, method_name, *param_types):
    if clazz is None:
        return None
    return class_of(_target(clazz)).getDeclaredMethod(method_name, *param_types)


def get_constructor(clazz, *param_types):
    if clazz is None:
        return None
    return class_of(_target(clazz)).getDeclaredConstructor(*param_types)


def get_field(clazz, field_name):
    if clazz is None:
        return None
    try:
        return class_of(_target(clazz)).getDeclaredField(field_name)
    except Exception:
        return None


def call_method(obj, method_name, *args):
    if obj is None:
        return None
    return getattr(_target(obj), str(method_name))(*args)


invoke_method = call_method
call_static_method = call_method
