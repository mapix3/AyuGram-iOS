import inspect
from dataclasses import dataclass, field, fields
from typing import Any, Callable
import _ayu
import _ayu_java
from _ayu_java import JavaObject, jarray, phantom, register

View = phantom("android.view.View")
UItem = phantom("org.telegram.ui.Components.UItem")
PluginsConstants = phantom("com.exteragram.messenger.plugins.PluginsConstants")
pyobject_type = object
object_array_type = jarray(phantom("java.lang.Object"))
typehelper = type
pyobject_call_method = getattr


def _setting(cls):
    cls = dataclass(cls)
    generated = cls.__init__
    names = [item.name for item in fields(cls) if item.init]

    def __init__(self, *args, **kwargs):
        for name in [name for name in kwargs if name not in names]:
            _ayu.log("warn", cls.__name__ + " has no parameter " + name)
            del kwargs[name]
        generated(self, *args, **kwargs)
    __init__.__signature__ = inspect.signature(generated)
    cls.__init__ = __init__
    return cls


def _hidden(default=None):
    return field(default=default, compare=False, repr=False)


def _kind(name):
    return field(default=name, init=False)


@_setting
class Switch:
    key: str
    text: str
    default: bool = False
    subtext: str = None
    icon: str = None
    on_change: Callable[[bool], None] = _hidden()
    type: str = _kind(PluginsConstants.Settings.TYPE_SWITCH)
    on_long_click: Callable[[View], None] = _hidden()
    link_alias: str = None


@_setting
class Selector:
    key: str
    text: str
    default: int = 0
    items: list[str] = field(default_factory=list)
    icon: str = None
    on_change: Callable[[int], None] = _hidden()
    type: str = _kind(PluginsConstants.Settings.TYPE_SELECTOR)
    on_long_click: Callable[[View], None] = _hidden()
    link_alias: str = None


@_setting
class Input:
    key: str
    text: str
    default: str = ""
    subtext: str = None
    icon: str = None
    on_change: Callable[[str], None] = _hidden()
    type: str = _kind(PluginsConstants.Settings.TYPE_INPUT)
    on_long_click: Callable[[View], None] = _hidden()
    link_alias: str = None


def _is_icon(value):
    return isinstance(value, str) and "_" in value and value.replace("_", "").isalnum() and value == value.lower() and value.isascii()


@_setting
class Text:
    text: str
    subtext: str = None
    icon: str = None
    accent: bool = False
    red: bool = False
    on_click: Callable[[View], None] = _hidden()
    create_sub_fragment: Callable[[], list[Any]] = _hidden()
    type: str = _kind(PluginsConstants.Settings.TYPE_TEXT)
    on_long_click: Callable[[View], None] = _hidden()
    link_alias: str = None

    def __post_init__(self) -> None:
        if isinstance(self.icon, bool):
            self.subtext, self.icon, self.accent, self.red, self.on_click, self.create_sub_fragment, self.on_long_click, self.link_alias = None, self.subtext, self.icon, self.accent, self.red or None, self.on_click, self.create_sub_fragment, self.on_long_click or self.link_alias
        elif self.icon is None and _is_icon(self.subtext):
            self.icon, self.subtext = self.subtext, None


@_setting
class Header:
    text: str = ""
    type: str = _kind(PluginsConstants.Settings.TYPE_HEADER)


@_setting
class Divider:
    text: str = None
    type: str = _kind(PluginsConstants.Settings.TYPE_DIVIDER)


@_setting
class EditText:
    key: str
    hint: str = ""
    default: str = ""
    multiline: bool = False
    max_length: int = 256
    mask: str = None
    on_change: Callable[[str], None] = _hidden()
    type: str = _kind(PluginsConstants.Settings.TYPE_EDIT_TEXT)


class _Argument(tuple):
    def __new__(cls, value):
        return super().__new__(cls, (value,))

    def __getattr__(self, name):
        return getattr(tuple.__getitem__(self, 0), name)

    def __getitem__(self, key):
        value = tuple.__getitem__(self, 0)
        if key in (0, -1) and not isinstance(value, (list, tuple, dict)):
            return value
        return value[key]

    def __call__(self, *args, **kwargs):
        return tuple.__getitem__(self, 0)(*args, **kwargs)

    def __str__(self):
        return str(tuple.__getitem__(self, 0))

    def __eq__(self, other):
        return tuple.__getitem__(self, 0) == other or tuple.__eq__(self, other) is True

    def __hash__(self):
        return tuple.__hash__(self)


class Factory(JavaObject):
    _path = "com.exteragram.messenger.plugins.models.CustomSetting.Factory"
    owner = None

    @property
    def java(self):
        return self

    this = java

    def isClickable(self):
        return bool(self.owner is not None and (self.owner.is_clickable or self.owner.on_click is not None))

    def isShadow(self):
        return bool(self.owner is not None and self.owner.is_shadow)

    def create(self, arguments=None):
        values = tuple(arguments) if isinstance(arguments, (list, tuple)) else () if arguments is None else (arguments,)
        maker = self.owner.create_item if self.owner is not None else None
        item = _ayu.guard(maker, *_ayu_java._fit(maker, values)) if maker is not None else None
        if not isinstance(item, UItem):
            item = UItem("factory")
        if getattr(item, "object", None) is None:
            item.object = _Argument(values[0]) if len(values) == 1 else values
        item.args = values[0] if len(values) == 1 else values or None
        item.factory = self
        return item

    def createView(self, context, list_view=None, current_account=0, class_guid=0, resources_provider=None):
        maker = self.owner.create_view if self.owner is not None else None
        if maker is None:
            return None
        return maker(*_ayu_java._fit(maker, (context, list_view, current_account, class_guid, resources_provider)))

    def bindView(self, view, item, divider=False, adapter=None, list_view=None):
        binder = self.owner.bind_view if self.owner is not None else None
        if binder is not None and view is not None:
            _ayu.guard(binder, *_ayu_java._fit(binder, (view, item, divider, adapter, list_view)))

    def attachedView(self, list_view, view, item):
        attached = self.owner.attached_view if self.owner is not None else None
        if attached is not None and view is not None:
            _ayu.guard(attached, *_ayu_java._fit(attached, (list_view, view, item)))

    def equals(self, first, second=None):
        same = self.owner.equals if self.owner is not None else None
        return bool(same(first, second)) if same is not None else first is second

    def contentsEquals(self, first, second=None):
        same = self.owner.content_equals if self.owner is not None else None
        return bool(same(first, second)) if same is not None else first is second


register({Factory._path: Factory})


@_setting
class Custom:
    type: str = _kind(PluginsConstants.Settings.TYPE_CUSTOM)
    item: UItem = _hidden()
    view: View = _hidden()
    factory: Factory = _hidden()
    factory_args: Any = _hidden()
    on_click: Callable[[View], None] = _hidden()
    on_long_click: Callable[[View], None] = _hidden()
    create_sub_fragment: Callable[[], list[Any]] = _hidden()
    link_alias: str = None

    def __post_init__(self) -> None:
        self.text = ""

    def _factory(self):
        factory = self.factory
        if factory is None:
            return None
        if isinstance(factory, SimpleSettingFactory):
            return factory.instance
        for name in ("java", "instance"):
            found = getattr(factory, name, None)
            if isinstance(found, Factory):
                return found
        return factory

    def _made(self, context):
        factory = self._factory()
        if factory is None:
            return None, None
        if not (hasattr(factory, "createView") or hasattr(factory, "create")):
            return _ayu.guard(factory, *_ayu_java._fit(factory, (context, self.factory_args, self.item))), self.item
        item = self.item
        if item is None and hasattr(factory, "create"):
            item = _ayu.guard(factory.create, *_ayu_java._fit(factory.create, (self.factory_args,)))
        if isinstance(item, View):
            return item, self.item
        view = _ayu.guard(factory.createView, context, None, 0, 0, None)
        if view is not None:
            _ayu.guard(factory.bindView, view, item, False, None, None)
            if hasattr(factory, "attachedView"):
                _ayu.guard(factory.attachedView, None, view, item)
        return view, item

    def build(self):
        context = phantom("org.telegram.messenger.ApplicationLoader").applicationContext
        view, item = self.view, self.item
        if view is None and self.factory is not None:
            view, item = self._made(context)
        elif view is None and item is not None:
            view = item.build(context) if isinstance(item, UItem) else item
        if callable(view) and not isinstance(view, View):
            view = _ayu.guard(view, context)
        if not isinstance(view, View):
            return None
        view._state()
        owner = getattr(self._factory(), "owner", None)
        plugin = _ayu.state["plugin"]
        click = self._listener(self.on_click, getattr(owner, "on_click", None), plugin, item) or (getattr(item, "clickCallback", None) if isinstance(item, UItem) else None)
        if click is not None and view._on.get("click") is None:
            view.setOnClickListener(click)
        held = self._listener(self.on_long_click, getattr(owner, "on_long_click", None), plugin, item)
        if held is not None and view._on.get("longClick") is None:
            view.setOnLongClickListener(held)
        return view

    @staticmethod
    def _listener(own, shared, plugin, item):
        if own is not None:
            return own
        if shared is None:
            return None
        return lambda view: shared(*_ayu_java._fit(shared, (plugin, item, view)))


class SimpleSettingFactory:
    def __init__(self, create_view: Callable, bind_view: Callable = None, *, is_clickable: bool = False, is_shadow: bool = False, create_item: Callable | None = None, on_click: Callable | None = None, on_long_click: Callable | None = None, attached_view: Callable | None = None, equals: Callable | None = None, content_equals: Callable | None = None) -> None:
        self.create_view = create_view
        self.bind_view = bind_view
        self.is_clickable = is_clickable
        self.is_shadow = is_shadow
        self.create_item = create_item
        self.on_click = on_click
        self.on_long_click = on_long_click
        self.attached_view = attached_view
        self.equals = equals
        self.content_equals = content_equals
        self.instance = Factory()
        self.instance.owner = self

    def release(self):
        self.instance.owner = None

    def __call__(self, *args, create_sub_fragment=None, link_alias=None):
        return Custom(factory=self.instance, factory_args=args, create_sub_fragment=create_sub_fragment, link_alias=link_alias)
