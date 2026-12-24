import functools

import _ayu
import _ayu_java

ELYX_ID = "elyx"


def dlog(msg):
    _ayu.log("debug", "[elyx] " + str(msg))


class LazyDict(dict):
    def __setattr__(self, key, value):
        self[key] = value

    def __getattr__(self, item):
        if item.startswith("__") and item.endswith("__"):
            raise AttributeError(item)
        try:
            return self[item]
        except KeyError:
            raise AttributeError(item) from None


def _answer(fn, args, kwargs, return_value, default_value):
    if fn is None:
        return default_value if return_value else None
    result = _ayu.guard(fn, *_ayu_java._fit(fn, args), **kwargs)
    if return_value:
        return default_value if result is None else result
    return None


def gen(java_class, method_name, return_value=False, default_value=None):
    def __init__(self, fn=None, *args, **kwargs):
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    def run(self, *args):
        return _answer(self.fn, args + self.args, self.kwargs, return_value, default_value)
    run.__name__ = str(method_name)
    return type(str(method_name)[:1].upper() + str(method_name)[1:], (_ayu_java.dynamic_proxy(java_class),), {"__init__": __init__, str(method_name): run})


def gen2(java_class, return_value=False, **methods):
    def bind(fn):
        def run(self, *args):
            return _answer(fn, args, {}, return_value, None)
        return run
    members = {name: bind(fn) for name, fn in methods.items()}
    members["__call__"] = lambda self, *args, **kwargs: self
    return type("Elyx", (_ayu_java.dynamic_proxy(java_class),), members)()


def mvel_execute(script, data, to_type=None, java_instance=None):
    import _ayu_mvel
    return _ayu_mvel.execute(script, dict(data) if data else {}, java_instance, to_type)


def safe_func(fn):
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as error:
            _ayu.report(error, getattr(fn, "__name__", "callback"))
            return None
    return run


def safe_run_on_queue(fn):
    import client_utils
    client_utils.run_on_queue(safe_func(fn))


def hash_map(dict_):
    return _ayu_java.HashMap(dict_ or {})


def resize_image(image, width, height):
    import io

    from PIL import Image
    with Image.open(io.BytesIO(bytes(image))) as source:
        source.load()
        out = io.BytesIO()
        source.convert("RGBA").resize((max(1, int(width)), max(1, int(height))), Image.LANCZOS).save(out, format="PNG")
    return out.getvalue()


_JAVA = {
    "ApplicationLoader": "org.telegram.messenger.ApplicationLoader",
    "Class": "java.lang.Class",
    "ContextCompat": "androidx.core.content.ContextCompat",
    "CustomSetting": "com.exteragram.messenger.plugins.models.CustomSetting",
    "DividerSetting": "com.exteragram.messenger.plugins.models.DividerSetting",
    "EditTextSetting": "com.exteragram.messenger.plugins.models.EditTextSetting",
    "HeaderSetting": "com.exteragram.messenger.plugins.models.HeaderSetting",
    "InputSetting": "com.exteragram.messenger.plugins.models.InputSetting",
    "InstallPluginBottomSheet": "com.exteragram.messenger.plugins.ui.components.InstallPluginBottomSheet",
    "MVEL": "org.mvel2.MVEL",
    "PipController": "com.exteragram.messenger.plugins.pip.PipController",
    "Plugin": "com.exteragram.messenger.plugins.Plugin",
    "PluginCellDelegate": "com.exteragram.messenger.plugins.ui.components.PluginCellDelegate",
    "PluginRequirementsView": "com.exteragram.messenger.plugins.ui.components.PluginRequirementsView",
    "PluginSettingsActivity": "com.exteragram.messenger.plugins.ui.PluginSettingsActivity",
    "PluginsActivity": "com.exteragram.messenger.plugins.ui.PluginsActivity",
    "PluginsController": "com.exteragram.messenger.plugins.PluginsController",
    "PluginsHooks": "com.exteragram.messenger.plugins.hooks.PluginsHooks",
    "PyException": "com.chaquo.python.PyException",
    "SelectorSetting": "com.exteragram.messenger.plugins.models.SelectorSetting",
    "SwitchSetting": "com.exteragram.messenger.plugins.models.SwitchSetting",
    "TextSetting": "com.exteragram.messenger.plugins.models.TextSetting",
    "XposedBridge": "de.robv.android.xposed.XposedBridge"
}


def java_names(module):
    def find(name):
        if name in _JAVA:
            return _ayu_java.phantom(_JAVA[name])
        if name in ("dynamic_proxy", "jarray", "jbyte", "jclass", "jfloat", "jint", "jlong"):
            import java
            return getattr(java, name)
        raise AttributeError("module '" + module + "' has no attribute '" + name + "'")
    return find


__getattr__ = java_names(__name__)
_VIEW = _ayu_java.phantom("android.view.View")
_UTILITIES = _ayu_java.phantom("org.telegram.messenger.Utilities")
OnClickListener = gen(_VIEW.OnClickListener, "onClick")
Runnable = gen(_ayu_java.phantom("java.lang.Runnable"), "run")
Callback = gen(_UTILITIES.Callback, "run")
Callback2 = gen(_UTILITIES.Callback2, "run")
Callback3 = gen(_UTILITIES.Callback3, "run")
CallbackReturn = gen(_UTILITIES.CallbackReturn, "run", True)
