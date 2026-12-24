import functools
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional

import _ayu
import _ayu_java


class HookStrategy(Enum):
    CANCEL = "cancel"
    MODIFY = "modify"
    DEFAULT = "default"
    MODIFY_FINAL = "modify_final"


class IntentHookType(Enum):
    BEFORE = 0
    AFTER = 1


class AppEvent(Enum):
    START = "start"
    STOP = "stop"
    PAUSE = "pause"
    RESUME = "resume"


class MenuItemType(Enum):
    MESSAGE_CONTEXT_MENU = "message_context_menu"
    DRAWER_MENU = "drawer_menu"
    MAIN_MENU = "main_menu"
    CHAT_ACTION_MENU = "chat_action_menu"
    PROFILE_ACTION_MENU = "profile_action_menu"


@dataclass
class PluginMetadata:
    id: str = ""
    name: str = ""
    description: str = ""
    author: str = ""
    version: str = ""
    icon: str = ""
    min_version: str = ""
    requirements: list[str] = field(default_factory=list)


@dataclass
class HookResult:
    strategy: HookStrategy = HookStrategy.DEFAULT
    request: Any = None
    response: Any = None
    update: Any = None
    updates: Any = None
    error: Any = None
    params: Any = None


@dataclass
class MenuItemData:
    menu_type: MenuItemType
    text: str
    on_click: Callable[[dict[str, Any]], None]
    item_id: Optional[str] = None
    icon: Optional[str] = None
    subtext: Optional[str] = None
    condition: Optional[str] = None
    priority: int = 0
    on_long_click: Optional[Callable[[dict[str, Any]], None]] = None


class PluginError(Exception):
    def __init__(self, message, plugin_id=None):
        super().__init__(message)
        self.plugin_id = plugin_id


class XposedHook(ABC):
    pass


class MethodReplacement(XposedHook):
    @abstractmethod
    def replace_hooked_method(self, param):
        return None


class MethodHook(XposedHook):
    def before_hooked_method(self, param):
        pass

    def after_hooked_method(self, param):
        pass


PluginsConstants = _ayu_java.phantom("com.exteragram.messenger.plugins.PluginsConstants")
PluginsController = _ayu_java.phantom("com.exteragram.messenger.plugins.PluginsController")
XC_MethodHook = _ayu_java.phantom("de.robv.android.xposed.XC_MethodHook")
XC_MethodReplacement = _ayu_java.phantom("de.robv.android.xposed.XC_MethodReplacement")
Member = _ayu_java.phantom("java.lang.reflect.Member")


class PartialChain:
    def __init__(self, chain, param_types=None):
        self.java = chain
        self.param_types = list(param_types or ())
        self.threw = False

    @property
    def this_object(self):
        return self.java.this_object

    @property
    def caller(self):
        return self.java.caller

    @property
    def args(self):
        return list(self.java.args)

    def arg(self, index):
        return self.java.args[index]

    def proceed(self, *args):
        return self.java.proceed(*args) if args else self.java.proceed(*self.java.args)

    def throw_to_caller(self, throwable):
        self.threw = True
        self.java.throw_to_caller(throwable)


@dataclass
class HookFilterData:
    filter_type: str = ""
    arg_index: Optional[int] = None
    or_filters: Optional[Any] = None
    mvel_expression: Optional[str] = None
    instance_of: Optional[Any] = None
    object: Any = None

    @property
    def filter_data(self):
        return self

    def to_java_filter(self):
        return self


JavaHookFilter = HookFilterData


class HookFilter(Enum):
    RESULT_IS_NULL = "RESULT_IS_NULL"
    RESULT_IS_TRUE = "RESULT_IS_TRUE"
    RESULT_IS_FALSE = "RESULT_IS_FALSE"
    RESULT_NOT_NULL = "RESULT_NOT_NULL"

    @property
    def filter_data(self):
        return HookFilterData(self.value)

    def to_java_filter(self):
        return self.filter_data

    @staticmethod
    def ResultIsInstanceOf(clazz):
        return HookFilterData("RESULT_IS_INSTANCE_OF", instance_of=clazz)

    @staticmethod
    def ResultEqual(value):
        return HookFilterData("RESULT_EQUAL", object=value)

    @staticmethod
    def ResultNotEqual(value):
        return HookFilterData("RESULT_NOT_EQUAL", object=value)

    @staticmethod
    def ArgumentIsNull(index):
        return HookFilterData("ARGUMENT_IS_NULL", index)

    @staticmethod
    def ArgumentIsTrue(index):
        return HookFilterData("ARGUMENT_IS_TRUE", index)

    @staticmethod
    def ArgumentIsFalse(index):
        return HookFilterData("ARGUMENT_IS_FALSE", index)

    @staticmethod
    def ArgumentNotNull(index):
        return HookFilterData("ARGUMENT_NOT_NULL", index)

    @staticmethod
    def ArgumentIsInstanceOf(index, clazz):
        return HookFilterData("ARGUMENT_IS_INSTANCE_OF", index, instance_of=clazz)

    @staticmethod
    def ArgumentEqual(index, value):
        return HookFilterData("ARGUMENT_EQUAL", index, object=value)

    @staticmethod
    def ArgumentNotEqual(index, value):
        return HookFilterData("ARGUMENT_NOT_EQUAL", index, object=value)

    @staticmethod
    def Condition(condition, object=None):
        return HookFilterData("CONDITION", mvel_expression=condition, object=object)

    @staticmethod
    def Or(*filters):
        return HookFilterData("OR", or_filters=filters)


def hook_filters(*filters):
    def decorator(func):
        func._ayu_filters = tuple(getattr(func, "_ayu_filters", ())) + tuple(filters)
        return func
    return decorator


def fn_hook_filters(field_name):
    def decorator(func):
        func._ayu_filter_field = field_name
        return func
    return decorator


class BaseHook(MethodHook):
    def __init__(self, plugin=None, *, before=None, after=None, before_filters=None, after_filters=None):
        if callable(plugin) and not isinstance(plugin, BasePlugin):
            plugin, before = None, before or plugin
        self.plugin = plugin
        self.before = before
        self.after = after
        self.before_filters = list(before_filters or ())
        self.after_filters = list(after_filters or ())

    @fn_hook_filters("before_filters")
    def before_hooked_method(self, param):
        if self.before is not None:
            self.before(param)

    @fn_hook_filters("after_filters")
    def after_hooked_method(self, param):
        if self.after is not None:
            self.after(param)


class _Replacement(MethodReplacement):
    def __init__(self, replace):
        self.replace = replace

    def replace_hooked_method(self, param):
        return self.replace(param)


def _hook_of(plugin, hook, options):
    before = options.get("before") or options.get("before_hook")
    after = options.get("after") or options.get("after_hook")
    replace = options.get("replace") or options.get("replacement")
    if replace:
        return _Replacement(replace)
    if before or after:
        return BaseHook(plugin, before=before, after=after, before_filters=options.get("before_filters"), after_filters=options.get("after_filters"))
    return options.get("xposed_hook") or options.get("hook") or hook


def _routed(fn):
    @functools.wraps(fn)
    def call(self, *args, **kwargs):
        space = self.__dict__.get("_space")
        if space is None or space is _ayu.current():
            return fn(self, *args, **kwargs)
        with _ayu.using(space):
            return fn(self, *args, **kwargs)
    return call


class BasePlugin:
    def __init__(self):
        self.__dict__.setdefault("_space", _ayu.current())
        self.id = ""
        self.name = ""
        self.description = ""
        self.author = ""
        self.min_version = ""
        self.version = ""
        self.requirements = []
        self.icon = None
        self.error_message = None
        self.enabled = False
        self.initialized = False

    @property
    def stop_event(self):
        return (self.__dict__.get("_space") or _ayu.current()).scope.stop_event

    def register_cleanup(self, cleanup):
        return (self.__dict__.get("_space") or _ayu.current()).scope.register_cleanup(cleanup)

    def on_plugin_load(self):
        pass

    def on_plugin_unload(self):
        pass

    def create_settings(self):
        return []

    def on_app_event(self, event_type):
        pass

    def pre_request_hook(self, request_name, account, request):
        return HookResult()

    def post_request_hook(self, request_name, account, response, error):
        return HookResult()

    def on_update_hook(self, update_name, account, update):
        return HookResult()

    def on_updates_hook(self, container_name, account, updates):
        return HookResult()

    def on_send_message_hook(self, account, params):
        return HookResult()

    @_routed
    def add_hook(self, name, match_substring=False, priority=0):
        if not name:
            return
        name = str(name)
        _ayu.state["hooks"][name] = priority
        if name == "on_send_message_hook":
            self.add_on_send_message_hook(priority)
            return
        if _ayu.tl_ready():
            import _ayu_tl
            if not _ayu_tl.register_hook(name, match_substring, priority):
                _ayu.log("warn", "Telegram on iOS has no request or update named " + name)
            return
        if "updateNewMessage" in name or "updateNewChannelMessage" in name or "updateShortMessage" in name:
            _ayu.call_quiet("events.subscribe", "message.received")

    @_routed
    def add_on_send_message_hook(self, priority=0):
        _ayu.state["hooks"]["on_send_message_hook"] = priority
        _ayu.call_quiet("intercept.register", "message.beforeSend")

    @_routed
    def remove_hook(self, name):
        _ayu.state["hooks"].pop(str(name), None)
        if _ayu.tl_ready():
            import _ayu_tl
            _ayu_tl.remove_hook(name)

    @_routed
    def add_file_hook(self, file_info):
        import file_utils
        return file_utils.FilesController.register(file_info)

    @_routed
    def remove_file_hook(self, ext, secret):
        import file_utils
        file_utils.FilesController.unregister(ext, secret)

    @_routed
    def add_intent_hook(self, info, type=IntentHookType.BEFORE):
        from intents import IntentsManager
        if type is IntentHookType.AFTER or getattr(type, "value", type) in (1, "after"):
            return IntentsManager.new_global_after_handler(info)
        return IntentsManager.new_global_before_handler(info)

    @_routed
    def remove_intent_hook(self, handler_id):
        from intents import IntentsManager
        IntentsManager.unhandle(getattr(handler_id, "handler_id", handler_id))

    @_routed
    def get_setting(self, key, default=None):
        return _ayu.setting(key, default)

    @_routed
    def set_setting(self, key, value, reload_settings=False):
        _ayu.set_setting(key, value)
        if reload_settings:
            _ayu.call_quiet("py.settingsAvailable", True)

    @_routed
    def export_settings(self):
        return _ayu.all_settings()

    @_routed
    def import_settings(self, settings, reload_settings=True):
        for key, value in dict(settings or {}).items():
            _ayu.set_setting(key, value)
        if reload_settings:
            _ayu.call_quiet("py.settingsAvailable", True)

    def unhook_all(self):
        import _ayu_hooks
        _ayu_hooks._release(self.__dict__.get("_space") or _ayu.current())
        import _ayu_live
        if _ayu_live.stages().wanted:
            _ayu_live.stages().plan()

    @property
    def logger(self):
        found = self.__dict__.get("_logger")
        if found is None:
            from log_utils import Logger
            found = self.__dict__["_logger"] = Logger(self.id or (self.__dict__.get("_space") or _ayu.current()).id or "plugin")
        return found

    @logger.setter
    def logger(self, value):
        self.__dict__["_logger"] = value

    @_routed
    def log(self, message):
        _ayu.log("info", "[" + str(self.id) + "] " + str(message))

    def client(self, account=None):
        import client_utils
        return client_utils.get_client(account)

    def _offered(self, item):
        if not item.condition:
            return True
        import _ayu_hooks
        import client_utils
        return bool(_ayu.guard(lambda: _ayu_hooks.evaluate(item.condition, client_utils._menu_context({}))))

    @_routed
    def add_menu_item(self, menu_item_data):
        if menu_item_data is None:
            return None
        item_id = str(menu_item_data.item_id or _ayu.next_id("menu"))
        menu_type = getattr(menu_item_data.menu_type, "value", menu_item_data.menu_type)
        _ayu.state["menu"][item_id] = menu_item_data
        options = {"id": item_id, "title": str(menu_item_data.text), "hookName": item_id}
        if _ayu.host().get("tl"):
            icon = menu_item_data.icon
            options["icon"] = str(getattr(icon, "name", icon) or "") if icon is not None else ""
            options["subtitle"] = str(menu_item_data.subtext or "")
            options["conditional"] = bool(menu_item_data.condition)
            options["priority"] = int(menu_item_data.priority or 0)
        if menu_type == MenuItemType.MESSAGE_CONTEXT_MENU.value:
            _ayu.call_quiet("menu.addItem", dict(options, locations=["message"]))
        elif menu_type in (MenuItemType.CHAT_ACTION_MENU.value, MenuItemType.PROFILE_ACTION_MENU.value):
            _ayu.call_quiet("menu.addItem", dict(options, locations=["profile"]))
        else:
            _ayu.state["actions"] = [a for a in _ayu.state["actions"] if a[0] != item_id]
            _ayu.state["actions"].append((item_id, menu_item_data))
            _ayu.call_quiet("py.settingsAvailable", True)
            if _ayu.host().get("rows") and self._offered(menu_item_data):
                _ayu.call_quiet("menu.addItem", dict(options, locations=["settings"]))
        return item_id

    @_routed
    def remove_menu_item(self, item_id):
        _ayu.state["menu"].pop(item_id, None)
        _ayu.state["actions"] = [a for a in _ayu.state["actions"] if a[0] != item_id]
        _ayu.call_quiet("menu.removeItem", str(item_id))
        return True

    @_routed
    def hook_method(self, method_or_constructor=None, xposed_hook=None, priority=None, **options):
        import _ayu_hooks
        return _ayu_hooks.install(method_or_constructor, _hook_of(self, xposed_hook, options), priority)

    @_routed
    def hook_all_methods(self, hook_class=None, method_name=None, xposed_hook=None, priority=None, **options):
        import _ayu_hooks
        return _ayu_hooks.install_all(hook_class, method_name, _hook_of(self, xposed_hook, options), priority)

    @_routed
    def hook_all_constructors(self, hook_class=None, xposed_hook=None, priority=None, **options):
        import _ayu_hooks
        return _ayu_hooks.install_constructors(hook_class, _hook_of(self, xposed_hook, options), priority)

    @_routed
    def unhook_method(self, unhook=None, *args, **kwargs):
        if isinstance(unhook, (list, tuple, set)):
            for item in list(unhook):
                self.unhook_method(item)
        elif unhook is not None and hasattr(unhook, "unhook"):
            unhook.unhook()

    @_routed
    def hook_call_site(self, in_method, callee, callback, occurrence=-1, priority=None):
        import _ayu_hooks
        return _ayu_hooks.partial("hook_call_site", in_method, callee, callback, priority)

    @_routed
    def hook_field_read(self, in_method, field, callback, occurrence=-1, priority=None):
        import _ayu_hooks
        return _ayu_hooks.partial("hook_field_read", in_method, field, callback, priority)

    @_routed
    def hook_field_write(self, in_method, field, callback, occurrence=-1, priority=None):
        import _ayu_hooks
        return _ayu_hooks.partial("hook_field_write", in_method, field, callback, priority)

    @_routed
    def hook_string_constant(self, in_method, text, callback, occurrence=-1, priority=None):
        import _ayu_hooks
        return _ayu_hooks.partial("hook_string_constant", in_method, text, callback, priority)

    @_routed
    def hook_return_value(self, in_method, callback, occurrence=-1, priority=None):
        import _ayu_hooks
        return _ayu_hooks.partial("hook_return_value", in_method, None, callback, priority)

    def unhook_partial(self, handle):
        self.unhook_method(handle)

    def add_autoupdater_task(self, *args, **kwargs):
        return None

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name.startswith("hook_") or name.startswith("add_") or name.startswith("remove_"):
            def missing(*args, **kwargs):
                with _ayu.using(self.__dict__.get("_space") or _ayu.current()):
                    _ayu.unsupported(name)
            return missing
        raise AttributeError(name)
