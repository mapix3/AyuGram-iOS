import sys

import _ayu

ELYX_PLUGIN_NAMESPACE = "elyx_plugins"


def get_plugin_id(fn=None):
    target = getattr(fn, "__func__", fn)
    while target is not None and hasattr(target, "func"):
        target = getattr(target.func, "__func__", target.func)
    values = getattr(target, "__globals__", None)
    if values is None and target is not None:
        module = sys.modules.get(getattr(target, "__module__", None) or getattr(type(target), "__module__", None) or "")
        values = getattr(module, "__dict__", None)
    found = (values or {}).get("__ayu_space__")
    if found in _ayu.spaces:
        return found
    return _ayu.current().id or None
