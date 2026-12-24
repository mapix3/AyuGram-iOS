import gc
import inspect
import threading
import weakref
import _ayu
import _ayu_java
from _ayu_java import ArrayList, JavaClass, JavaMeta, JavaObject, Phantom, PhantomMeta, class_of, is_phantom, phantom

_UNSET = object()
_PRIMITIVES = {"int": int, "long": int, "short": int, "byte": int, "char": str, "boolean": bool, "float": float, "double": float}
_BOXES = {"java.lang.Integer": int, "java.lang.Long": int, "java.lang.Short": int, "java.lang.Byte": int, "java.lang.Boolean": bool, "java.lang.Float": float, "java.lang.Double": float, "java.lang.Character": str, "java.lang.String": str, "java.lang.CharSequence": str}
_NAMES = {str: "java.lang.String", int: "int", bool: "boolean", float: "double", list: "java.util.List", dict: "java.util.Map", set: "java.util.Set", object: "java.lang.Object", bytes: "byte[]", None: "void", type(None): "void"}
_CONTAINERS = {"java.util.List": list, "java.util.ArrayList": list, "java.util.Collection": (list, tuple, set), "java.util.Map": dict, "java.util.HashMap": dict, "java.util.Set": (set, frozenset)}
_guard = threading.RLock()
_bridges = {}


def _type_name(value):
    if isinstance(value, JavaClass):
        return value.path
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("[L") and text.endswith(";"):
            return _ayu_java.clean_path(text[2:-1]) + "[]"
        if text.startswith("L") and text.endswith(";"):
            return _ayu_java.clean_path(text[1:-1])
        return {"String": "java.lang.String", "Object": "java.lang.Object", "CharSequence": "java.lang.CharSequence", "bool": "boolean", "str": "java.lang.String", "None": "void"}.get(text, text if text.rstrip("[]") in _PRIMITIVES or text == "void" else _ayu_java.clean_path(text))
    if (value is None or isinstance(value, type)) and value in _NAMES:
        return _NAMES[value]
    name = getattr(value, "__name__", "")
    if name in _ayu_java.PRIMITIVES:
        return _ayu_java.PRIMITIVES[name]
    if name.startswith("jarray_"):
        inner = name[7:]
        return _ayu_java.PRIMITIVES.get(inner, inner) + "[]"
    return _ayu_java.path_of(value)


def _accepts(name, value):
    if name in _PRIMITIVES:
        wanted = _PRIMITIVES[name]
        if value is None or isinstance(value, bool) is not (wanted is bool):
            return 0
        if wanted is float:
            return 3 if isinstance(value, float) else 2 if isinstance(value, int) else 0
        return 3 if isinstance(value, wanted) else 0
    if value is None or is_phantom(value):
        return 1
    if name == "java.lang.Object":
        return 1
    if name in _BOXES:
        wanted = _BOXES[name]
        if isinstance(value, bool) and wanted is not bool:
            return 0
        return 2 if isinstance(value, wanted) else 1 if wanted is str and name == "java.lang.CharSequence" and hasattr(value, "describe") else 0
    if name.endswith("[]"):
        return 2 if isinstance(value, (list, tuple, bytes, bytearray)) else 0
    if name in _CONTAINERS:
        return 3 if isinstance(value, _CONTAINERS[name]) else 0
    target = phantom(name)
    if is_phantom(target):
        return 1 if not isinstance(value, (str, int, float, list, dict)) else 0
    try:
        return 3 if isinstance(value, target) else 0
    except TypeError:
        return 1


def _score(types, args):
    if types is None:
        return 1
    if len(types) != len(args):
        return 0
    total = 1
    for name, value in zip(types, args):
        found = _accepts(name, value)
        if not found:
            return 0
        total += found
    return total


def _is_name(value):
    return isinstance(value, str) and value.isidentifier() and value not in _PRIMITIVES and value not in ("void", "str", "bool", "None") and not value[:1].isupper()


def _types(value):
    if value is None:
        return None
    if isinstance(value, (str, type, JavaClass)) or callable(value):
        value = (value,)
    return tuple(_type_name(item[-1] if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str) else item) for item in value)


def _signature(signature, arg_types, name):
    values = list(signature)
    if name is None and values and _is_name(values[0]):
        name = values.pop(0)
    if arg_types is None and values:
        arg_types = values[0] if len(values) == 1 and isinstance(values[0], (list, tuple)) else values
    return name, _types(arg_types)


class _ResolvedMethodMetadata:
    def __init__(self, *, kind, python_name, java_name, return_type, arg_types, modifiers, throws=None, implementation="python", code=None, arg_names=None):
        self.kind = kind
        self.python_name = python_name
        self.java_name = java_name
        self.return_type = return_type
        self.arg_types = arg_types
        self.modifiers = modifiers
        self.throws = throws
        self.implementation = implementation
        self.code = code
        self.arg_names = arg_names
        self.signature = (java_name, arg_types)


class _MethodMetadata:
    def __init__(self, kind, return_type, arg_types, modifiers, throws=None, java_name=None, implementation="python", code=None, arg_names=None):
        self.kind = kind
        self.return_type = return_type
        self.arg_types = arg_types
        self.modifiers = modifiers
        self.throws = throws
        self.java_name = java_name
        self.implementation = implementation
        self.code = code
        self.arg_names = arg_names

    def resolve(self, fn, python_name):
        return _ResolvedMethodMetadata(kind=self.kind, python_name=python_name, java_name=self.java_name or python_name, return_type=self.return_type, arg_types=self.arg_types, modifiers=self.modifiers, throws=self.throws, implementation=self.implementation, code=self.code, arg_names=self.arg_names)


class _ResolvedConstructorMetadata:
    def __init__(self, *, python_name, arg_types, phase):
        self.python_name = python_name
        self.arg_types = arg_types
        self.phase = phase
        self.signature = arg_types


class _ConstructorMetadata:
    def __init__(self, arg_types=None, *, phase="post"):
        self.arg_types = arg_types
        self.phase = phase

    def resolve(self, fn, python_name):
        return _ResolvedConstructorMetadata(python_name=python_name, arg_types=self.arg_types, phase=self.phase)


class _ResolvedClassBuildMetadata:
    def __init__(self, *, python_name):
        self.python_name = python_name


class _ClassBuildMetadata:
    def resolve(self, python_name):
        return _ResolvedClassBuildMetadata(python_name=python_name)


class _ResolvedFieldMetadata:
    def __init__(self, *, python_name, field_type, default, modifiers, methods):
        self.python_name = python_name
        self.field_type = field_type
        self.default = default
        self.modifiers = modifiers
        self.methods = methods


class _FieldMetadata:
    def __init__(self, field_type, default=_UNSET, modifiers="public", methods=None):
        self.field_type = _type_name(field_type)
        self.default = default
        self.modifiers = modifiers
        self.methods = [methods] if isinstance(methods, _FieldAccessorMetadata) else list(methods or ())

    def resolve(self, python_name):
        default = self.default
        if default is _UNSET:
            default = {int: 0, float: 0.0, bool: False, str: "\0"}.get(_PRIMITIVES.get(self.field_type))
        return _ResolvedFieldMetadata(python_name=python_name, field_type=self.field_type, default=default, modifiers=self.modifiers, methods=[item.resolve(python_name, self.field_type) for item in self.methods])


class _ResolvedFieldAccessorMetadata:
    def __init__(self, *, kind, name, modifiers):
        self.kind = kind
        self.name = name
        self.modifiers = modifiers


class _FieldAccessorMetadata:
    def __init__(self, kind, name=None, modifiers="public"):
        self.kind = kind
        self.name = name
        self.modifiers = modifiers

    def resolve(self, field_name, field_type):
        prefix = "set" if self.kind == "set" else "is" if field_type == "boolean" else "get"
        name = self.name or (field_name if prefix == "is" and field_name[:2] == "is" else prefix + field_name[:1].upper() + field_name[1:])
        return _ResolvedFieldAccessorMetadata(kind=self.kind, name=str(name), modifiers=self.modifiers)


class JField:
    def __init__(self, field_type, *, default=_UNSET, modifiers="public", methods=None):
        self.__jfield__ = _FieldMetadata(field_type, default, modifiers, methods)
        self.name = None
        self.storage_name = None

    def __set_name__(self, owner, name):
        self.name = name
        self.storage_name = name

    def __get__(self, instance, owner=None):
        return self if instance is None else getattr(instance.java, self.storage_name)

    def __set__(self, instance, value):
        setattr(instance.java, self.storage_name, _coerce(self.__jfield__.field_type, value))


class JMvelMethod:
    def __init__(self, metadata):
        self.__jproxy_method__ = metadata
        self.python_name = None

    def __set_name__(self, owner, name):
        self.python_name = name

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        return lambda *args: getattr(instance.java, self.__jproxy_method__.java_name or self.python_name)(*args)


def _coerce(name, value):
    kind = _PRIMITIVES.get(name)
    if kind in (int, float, bool) and value is not None and not is_phantom(value) and not isinstance(value, str):
        return kind(value)
    return value


def _space(pyclass):
    return pyclass.__jspace__ or _ayu.current()


def _unwrap(value):
    if isinstance(value, str):
        value = phantom(_ayu_java.clean_path(value))
    if isinstance(value, JavaClass):
        value = value.target
    if value is None or value is object:
        return JavaObject
    return value


def _original(base, name):
    for cls in base.__mro__:
        if name in cls.__dict__:
            return cls.__dict__[name]
    return None


def _call_super(base, name, java, args):
    if name == "<init>":
        return base.__init__(java, *args)
    found = _original(base, name)
    if found is None or is_phantom(base) and not callable(found):
        return getattr(base, name)(*args)
    if hasattr(type(found), "__get__"):
        found = found.__get__(java, type(java))
    return found(*args) if callable(found) else found


def _bridge_entry(base, java_name):
    def method(self, *args):
        return _call_super(base, java_name, self.java, args)
    method.__name__ = java_name
    return method


def _bridge_entries(base):
    found = _bridges.get(base)
    if found is None:
        found = {}
        for cls in reversed(base.__mro__):
            if cls in (object, Phantom) or isinstance(cls, PhantomMeta) is False and cls.__module__ == "builtins":
                continue
            for name, value in cls.__dict__.items():
                if name.startswith("_") or isinstance(value, (type, property)):
                    continue
                if callable(value) or isinstance(value, (staticmethod, classmethod)) or hasattr(value, "__get__"):
                    found[name] = _bridge_entry(base, name)
        _bridges[base] = found
    return found


class _ManagedClassBuildHook:
    def __init__(self, pyclass):
        self.pyclass = pyclass

    def apply(self, dex_maker, proxy_type, super_type, interfaces):
        for item in self.pyclass.__jclass_build_hooks_cache__:
            _ayu.unsupported("jclassbuilder " + self.pyclass.__name__ + "." + item.python_name)


class ClassInterceptor:
    def __init__(self, fn=None, pyclass=None, **kwargs):
        self.fn = fn
        self.pyclass = pyclass
        self.kwargs = kwargs

    def run(self, instance, method_name, args):
        if self.fn is not None:
            return self.fn(instance, method_name, args, **self.kwargs)
        return getattr(instance, "SUPER_" + method_name)(*args)


def _limit(fn, count):
    try:
        parameters = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return count
    if any(item.kind is item.VAR_POSITIONAL for item in parameters):
        return count
    return min(count, sum(item.kind in (item.POSITIONAL_ONLY, item.POSITIONAL_OR_KEYWORD) for item in parameters))


class _Scope(dict):
    def __init__(self, base, java, peer, args, names):
        super().__init__({"java": java, "python": peer, "py": peer, "self": peer, "this": java, "args": ArrayList(args), "argc": len(args)})
        for index, value in enumerate(args):
            self["arg" + str(index)] = value
        self.update(zip(names or (), args))
        self.base = base

    def __contains__(self, name):
        return dict.__contains__(self, name) or name.startswith("SUPER_")

    def __missing__(self, name):
        if name.startswith("SUPER_"):
            return lambda *args: _call_super(self.base, name[6:], self["java"], args)
        raise KeyError(name)


class _ManagedClassInterceptor(ClassInterceptor):
    def __init__(self, pyclass):
        self._owner = pyclass
        super().__init__(None, pyclass)
        self.instances = weakref.WeakValueDictionary()
        self.pending = threading.local()

    @property
    def pyclass(self):
        return self._owner

    @pyclass.setter
    def pyclass(self, value):
        self._owner = value

    @property
    def pending_init_args(self):
        return self.pending.__dict__.setdefault("values", [])

    def run(self, instance, method_name, args):
        entry = self.select(method_name, args)
        peer = self.get_peer(instance) if entry is not None else None
        if peer is None:
            return _call_super(self.pyclass.__jproxy_base__, method_name, instance, args)
        with _ayu.using(_space(self.pyclass)):
            if entry.implementation == "mvel":
                import _ayu_mvel
                return _coerce(entry.return_type, _ayu_mvel.compiled(entry.code).run(_Scope(self.pyclass.__jproxy_base__, instance, peer, args, entry.arg_names), instance))
            return getattr(peer, entry.python_name)(*args)

    def select(self, method_name, args):
        entries = self.pyclass.__jmethod_dispatch__.get(method_name, ())
        if len(entries) == 1 and entries[0].kind != "overload":
            return entries[0]
        best = max(entries, key=lambda item: _score(item.arg_types, args), default=None)
        return best if best is not None and _score(best.arg_types, args) else None

    def get_peer(self, instance):
        state = instance.__dict__
        peer = state.get("_ayu_peer")
        if peer is None and not state.get("_ayu_released"):
            peer = self.attach_peer(instance)
        return peer

    def attach_peer(self, instance, *, raw_name=None, args=None):
        with _guard:
            peer = instance.__dict__.get("_ayu_peer")
            if peer is not None:
                return peer
            pyclass = self.pyclass
            peer = instance.__dict__.pop("_ayu_waiting", None) or pyclass.__new__(pyclass)
            peer.__dict__["_java"] = instance
            instance.__dict__["_ayu_peer"] = peer
            instance.__dict__.pop("_ayu_released", None)
            self.instances[id(peer)] = peer
        if peer.__dict__.pop("_early", False):
            return peer
        pending = instance.__dict__.pop("_ayu_init", None)
        values = tuple(args if args is not None else instance.__dict__.get("_ayu_args", ()))
        with _ayu.using(_space(pyclass)):
            if isinstance(pending, dict):
                peer.__init__(**pending)
            elif pending is not None:
                peer.__init__(*(pending if isinstance(pending, (list, tuple)) else (pending,)))
            elif type(peer).__init__ is not Base.__init__:
                peer.__init__(*values[:_limit(peer.__init__, len(values))])
        return peer

    def detach_peer(self, instance, peer):
        with _guard:
            if instance.__dict__.get("_ayu_peer") is peer:
                instance.__dict__.pop("_ayu_peer", None)
                instance.__dict__["_ayu_released"] = True
            self.instances.pop(id(peer), None)

    def push_pending_init_args(self, init_args):
        self.pending_init_args.append(init_args)
        return len(self.pending_init_args)

    def cancel_pending_init_args(self, token):
        del self.pending_init_args[max(0, int(token) - 1):]


def _dispatcher(interceptor, name):
    def method(java, *args):
        return interceptor.run(java, name, args)
    method.__name__ = name
    return method


def _accessor(kind, field, field_type):
    if kind == "set":
        return lambda java, value: setattr(java, field, _coerce(field_type, value))
    return lambda java: getattr(java, field)


def _java_type(name, base, namespace, interfaces=()):
    unknown = is_phantom(base)
    bases = (base, JavaObject) if unknown else (base,)
    maker = JavaMeta if unknown else type(base)
    before = next((cls.__dict__["__getattr__"] for cls in base.__mro__ if "__getattr__" in cls.__dict__), None)

    def fallback(java, item):
        if item.startswith("SUPER_"):
            return lambda *args: _call_super(base, item[6:], java, args)
        if before is None:
            raise AttributeError(item)
        return before(java, item)
    namespace["__getattr__"] = fallback
    namespace["_interfaces"] = tuple(interfaces)
    extra = tuple(item for item in map(_unwrap, interfaces) if isinstance(item, JavaMeta) and item is not JavaObject and not issubclass(base, item))
    for attempt in (extra + bases if base is JavaObject else bases[:1] + extra + bases[1:], bases):
        try:
            return maker(name, attempt, dict(namespace))
        except TypeError:
            continue
    raise TypeError("cannot extend " + str(getattr(base, "_path", base)))


def class_proxy(clazz, *, fn=None, interceptor=None, methods=None, constructors=None, custom_name=None, **kwargs):
    base = _unwrap(clazz)
    interceptor = interceptor or ClassInterceptor(fn, **kwargs)
    if methods is None:
        names = [name for name in _bridge_entries(base) if name not in ("getClass",)]
    else:
        names = [str(getattr(item, "java_name", None) or getattr(item, "name", None) or (item[0] if isinstance(item, (list, tuple)) else item)) for item in methods]
    name = str(custom_name or _ayu_java.path_of(base).rsplit(".", 1)[-1] + "_Proxy")

    def make(method_name):
        return lambda java, *args: interceptor.run(java, method_name, ArrayList(args))
    namespace = {item: make(item) for item in names}
    namespace["_path"] = name if "." in name else "exteragram.proxy." + name
    if is_phantom(base):
        namespace["__init__"] = lambda java, *args: _ayu_java._note(base._path)
    return _java_type(name.rsplit(".", 1)[-1], base, namespace)


class JHelper:
    @staticmethod
    def Override(*signature, arg_types=None, modifiers="public", throws=None, name=None):
        if len(signature) == 1 and inspect.isfunction(signature[0]):
            return JHelper.Override()(signature[0])
        java_name, types = _signature(signature, arg_types, name)
        return _mark(_MethodMetadata("override", None, types, modifiers, throws, java_name))

    @staticmethod
    def Overload(name, arg_types, *, modifiers="public", throws=None):
        return _mark(_MethodMetadata("overload", None, _types(arg_types) or (), modifiers, throws, str(name)))

    @staticmethod
    def Method(*signature, return_type=None, arg_types=None, modifiers="public", throws=None, name=None):
        if len(signature) == 1 and inspect.isfunction(signature[0]):
            return JHelper.Method()(signature[0])
        values = list(signature)
        if name is None and values and _is_name(values[0]):
            name = values.pop(0)
        if return_type is None and values:
            return_type = values.pop(0)
        java_name, types = _signature(values, arg_types, name)
        return _mark(_MethodMetadata("method", _type_name(return_type) if return_type is not None else None, types, modifiers, throws, java_name))

    @staticmethod
    def MVELMethod(*, code, return_type=None, arguments=None, arg_types=None, modifiers="public", throws=None, name=None, override=False):
        arguments = list(arguments.items() if isinstance(arguments, dict) else arguments or ())
        names = [str(item[0]) if isinstance(item, (list, tuple)) else str(item) for item in arguments]
        types = _types(arg_types) if arg_types is not None else _types([item[1] for item in arguments]) if arguments and all(isinstance(item, (list, tuple)) and len(item) > 1 for item in arguments) else None
        return JMvelMethod(_MethodMetadata("override" if override else "method", _type_name(return_type) if return_type is not None else None, types, modifiers, throws, name, "mvel", str(code), names))

    @staticmethod
    def MVELOverride(*signature, code, arguments=None, arg_types=None, modifiers="public", throws=None, name=None):
        java_name, types = _signature(signature, arg_types, name)
        return JHelper.MVELMethod(code=code, arguments=arguments, arg_types=types, modifiers=modifiers, throws=throws, name=java_name, override=True)

    @staticmethod
    def Constructor(*signature, arg_types=None):
        return _mark_constructor(signature, arg_types, "post")

    @staticmethod
    def PreConstructor(*signature, arg_types=None):
        return _mark_constructor(signature, arg_types, "pre")

    @staticmethod
    def Field(field_type, *, default=_UNSET, modifiers="public", methods=None):
        return JField(field_type, default=default, modifiers=modifiers, methods=methods)

    @staticmethod
    def GetMethod(name=None, *, modifiers="public"):
        return _FieldAccessorMetadata("get", name, modifiers)

    @staticmethod
    def SetMethod(name=None, *, modifiers="public"):
        return _FieldAccessorMetadata("set", name, modifiers)

    @staticmethod
    def ClassBuilder():
        def decorate(fn):
            _plain(fn).__jclass_build__ = _ClassBuildMetadata()
            return fn
        return decorate


def _plain(fn):
    return fn.__func__ if isinstance(fn, (staticmethod, classmethod)) else fn


def _mark(metadata):
    def decorate(fn):
        _plain(fn).__jproxy_method__ = metadata
        return fn
    return decorate


def _mark_constructor(signature, arg_types, phase):
    if len(signature) == 1 and inspect.isfunction(signature[0]):
        return _mark_constructor((), None, phase)(signature[0])

    def decorate(fn):
        _plain(fn).__jproxy_constructor__ = _ConstructorMetadata(_types(arg_types if arg_types is not None else (signature[0] if len(signature) == 1 and isinstance(signature[0], (list, tuple)) else signature or None)), phase=phase)
        return fn
    return decorate


class Base:
    __jbaseclass__ = None
    __jinterfaces__ = ()
    __jproxy_class__ = None
    __jproxy_base__ = JavaObject
    __jproxy_interceptor__ = None
    __jproxy_custom_name__ = None
    __jlegacy_methods__ = None
    __jlegacy_constructors__ = None
    __jsuper_bridge_base__ = None
    __jresolved_methods__ = ()
    __jresolved_constructors__ = ()
    __jresolved_fields__ = ()
    __jmethod_dispatch__ = {}
    __jconstructor_dispatch__ = {}
    __jclass_build_hooks_cache__ = ()
    __jowner__ = None
    __jowner_from_caller__ = False
    __jspace__ = None

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.__dict__.get("__jbridge__"):
            return
        cls.__jproxy_class__ = None
        cls.__jspace__ = _ayu.current() if cls.__module__ != __name__ else None
        cls.__jowner__ = cls.__jspace__.id or None if cls.__jspace__ is not None else None
        bridge = cls.__jsuper_bridge_base__
        if bridge is not None:
            _extend_bridge(cls, bridge)

    def __init__(self, *args, **kwargs):
        if "_java" not in self.__dict__:
            self.__dict__["_jargs"] = args

    @classmethod
    def on_pre_init(cls, *args):
        pass

    def on_post_init(self, *args):
        pass

    @property
    def java(self):
        found = self.__dict__.get("_java")
        if found is None and not self.__dict__.get("_jreleased"):
            self.__dict__["_early"] = True
            _create(type(self), self.__dict__.pop("_jargs", ()), None, self)
            found = self.__dict__.get("_java")
        return found

    @property
    def this(self):
        return self.java

    def __getattr__(self, item):
        if item.startswith("__") and item.endswith("__"):
            raise AttributeError(item)
        if item in ("_java", "_jargs", "_jreleased", "_early"):
            raise AttributeError(item)
        return getattr(self.java, item)

    def jrelease(self):
        java = self.__dict__.get("_java")
        if java is None:
            return
        type(self)._interceptor().detach_peer(java, self)
        self.__dict__["_jreleased"] = True
        with _ayu.using(_space(type(self))):
            self.on_release()
        self.__dict__.pop("_java", None)

    def on_release(self):
        pass

    @classmethod
    def extends(cls, java_class, *interfaces, methods=None, constructors=None, custom_name=None):
        base = _unwrap(java_class)
        made = type(cls)(getattr(base, "__name__", "Java") + "Base", (cls,), {"__module__": cls.__module__})
        return made.bind(java_class, *interfaces, methods=methods, constructors=constructors, custom_name=custom_name)

    @classmethod
    def bind(cls, java_class, *interfaces, methods=None, constructors=None, custom_name=None):
        if cls is Base:
            return cls.extends(java_class, *interfaces, methods=methods, constructors=constructors, custom_name=custom_name)
        base = _unwrap(java_class)
        if not isinstance(base, type):
            raise TypeError("java_subclass needs a Java class, got " + str(java_class))
        cls.__jbaseclass__ = java_class
        cls.__jproxy_base__ = base
        cls.__jinterfaces__ = tuple(interfaces)
        cls.__jlegacy_methods__ = methods
        cls.__jlegacy_constructors__ = constructors
        cls.__jproxy_custom_name__ = custom_name
        cls.__jproxy_class__ = None
        bridge = type("Super" + base.__name__, (Base,), dict(_bridge_entries(base), __jbridge__=True, __module__=__name__))
        cls.__jsuper_bridge_base__ = bridge
        bases = tuple(bridge if item is Base else item for item in cls.__bases__)
        cls.__bases__ = bases if bridge in bases else bases + (bridge,)
        _extend_bridge(cls, bridge)
        return cls

    @classmethod
    def _interceptor(cls):
        cls._built()
        return cls.__dict__["__jproxy_interceptor__"]

    @classmethod
    def _built(cls):
        found = cls.__dict__.get("__jproxy_class__")
        if found is None:
            with _guard:
                found = cls.__dict__.get("__jproxy_class__") or _build(cls)
        return found

    @classmethod
    def java_class(cls):
        return class_of(cls._built())

    @classmethod
    def from_java(cls, instance, *, init_args=None):
        if instance is None or isinstance(instance, cls):
            return instance
        if isinstance(instance, Base):
            instance = instance.java
        state = getattr(instance, "__dict__", None)
        if state is None:
            raise TypeError(cls.__name__ + ".from_java needs a Java object")
        peer = state.get("_ayu_peer")
        if isinstance(peer, cls):
            return peer
        peer = state.setdefault("_ayu_peers", {}).get(cls)
        if peer is None:
            peer = cls.__new__(cls)
            peer.__dict__["_java"] = instance
            state["_ayu_peers"][cls] = peer
            if cls.__init__ is not Base.__init__:
                peer.__init__(*(init_args or ()))
        return peer

    @classmethod
    def new_java_instance(cls, *args):
        return _create(cls, args, None, None)

    @classmethod
    def new_instance(cls, *args, init_args=None):
        return cls._interceptor().get_peer(_create(cls, args, init_args, None))


def _create(pyclass, args, init_args, peer):
    made = pyclass._built()
    interceptor = pyclass.__dict__["__jproxy_interceptor__"]
    token = interceptor.push_pending_init_args((init_args, peer))
    try:
        return made(*args)
    finally:
        interceptor.cancel_pending_init_args(token)


def _collect(pyclass):
    methods, constructors, fields, builders = {}, {}, {}, {}
    for cls in reversed(pyclass.__mro__):
        if cls.__dict__.get("__jbridge__") or cls in (Base, object):
            continue
        for name, value in cls.__dict__.items():
            if isinstance(value, JField):
                fields[name] = value.__jfield__.resolve(name)
                continue
            plain = _plain(value)
            own = getattr(plain, "__dict__", None)
            if not own:
                continue
            if "__jproxy_method__" in own:
                methods[name] = own["__jproxy_method__"].resolve(plain, name)
            if "__jproxy_constructor__" in own:
                constructors[name] = own["__jproxy_constructor__"].resolve(plain, name)
            if "__jclass_build__" in own:
                builders[name] = own["__jclass_build__"].resolve(name)
    for item in pyclass.__jlegacy_methods__ or ():
        name = str(getattr(item, "java_name", None) or getattr(item, "name", None) or (item[0] if isinstance(item, (list, tuple)) else item))
        if name not in methods and callable(getattr(pyclass, name, None)):
            methods[name] = _MethodMetadata("override", None, None, "public", None, name).resolve(None, name)
    return methods, constructors, fields, builders


def _extend_bridge(pyclass, bridge):
    base = pyclass.__jproxy_base__
    for item in _collect(pyclass)[0].values():
        if item.python_name != item.java_name:
            if item.java_name in bridge.__dict__ and item.java_name not in pyclass.__dict__:
                delattr(bridge, item.java_name)
            if item.python_name not in bridge.__dict__:
                setattr(bridge, item.python_name, _bridge_entry(base, item.java_name))
        elif item.java_name not in bridge.__dict__:
            setattr(bridge, item.java_name, _bridge_entry(base, item.java_name))


def _build(pyclass):
    import copy
    base = pyclass.__jproxy_base__
    methods, constructors, fields, builders = _collect(pyclass)
    interceptor = _ManagedClassInterceptor(pyclass)
    table = {}
    for item in methods.values():
        table.setdefault(item.java_name, []).append(item)
    name = str(pyclass.__jproxy_custom_name__ or pyclass.__name__)
    namespace = {java_name: _dispatcher(interceptor, java_name) for java_name in table}
    namespace["_path"] = name if "." in name else "exteragram.proxy." + name
    namespace["__module__"] = pyclass.__module__
    defaults = {}
    for item in fields.values():
        defaults[item.python_name] = item.default
        for accessor in item.methods:
            namespace[accessor.name] = _accessor(accessor.kind, item.python_name, item.field_type)
    namespace.update(defaults)
    before = [item for item in constructors.values() if item.phase == "pre"]
    after = [item for item in constructors.values() if item.phase != "pre"]
    plain = is_phantom(base)

    def pick(entries, args):
        best = max(entries, key=lambda item: _score(item.arg_types, args), default=None)
        return best if best is not None and _score(best.arg_types, args) else None

    def changed(value, args):
        return tuple(value) if isinstance(value, (list, tuple)) else args

    def constructor(java, *args, **kwargs):
        state = java.__dict__
        pending = interceptor.pending_init_args
        init_args, waiting = pending.pop() if pending else (None, None)
        if init_args is not None:
            state["_ayu_init"] = init_args
        if waiting is not None:
            state["_ayu_waiting"] = waiting
        for field, value in defaults.items():
            state[field] = copy.copy(value) if isinstance(value, (list, dict, set)) else value
        with _ayu.using(_space(pyclass)):
            args = changed(pyclass.on_pre_init(*args), args)
            early = pick(before, args)
            if early is not None:
                fn = _original(pyclass, early.python_name)
                args = changed(fn.__get__(None, pyclass)(*args) if isinstance(fn, (staticmethod, classmethod)) else fn(pyclass, *args), args)
        state["_ayu_args"] = args
        if plain:
            _ayu_java._note(base._path)
        else:
            base.__init__(java, *args, **kwargs)
        for field, value in defaults.items():
            java.__dict__.setdefault(field, value)
        peer = interceptor.get_peer(java)
        with _ayu.using(_space(pyclass)):
            late = pick(after, args)
            if late is not None:
                getattr(peer, late.python_name)(*args)
            peer.on_post_init(*args[:_limit(peer.on_post_init, len(args))])
    namespace["__init__"] = constructor
    made = _java_type(pyclass.__name__, base, namespace, pyclass.__jinterfaces__)
    pyclass.__jproxy_interceptor__ = interceptor
    pyclass.__jresolved_methods__ = tuple(methods.values())
    pyclass.__jresolved_constructors__ = tuple(constructors.values())
    pyclass.__jresolved_fields__ = tuple(fields.values())
    pyclass.__jmethod_dispatch__ = {key: tuple(value) for key, value in table.items()}
    pyclass.__jconstructor_dispatch__ = {item.python_name: item for item in constructors.values()}
    pyclass.__jclass_build_hooks_cache__ = tuple(builders.values())
    pyclass.__jproxy_class__ = made
    if pyclass.__jspace__ is not None:
        pyclass.__jspace__.state.setdefault("java_classes", []).append(pyclass)
    if builders:
        _ManagedClassBuildHook(pyclass).apply(None, None, None, None)
    return made


def _subclass(java_class, *interfaces, methods=None, constructors=None, custom_name=None):
    def decorate(cls):
        if not issubclass(cls, Base):
            cls = type(cls)(cls.__name__, (cls, Base), {"__module__": cls.__module__, "__qualname__": cls.__qualname__})
        return cls.bind(java_class, *interfaces, methods=methods, constructors=constructors, custom_name=custom_name)
    return decorate


def collect_peers():
    gc.collect()


def _release(space):
    for pyclass in space.state.pop("java_classes", None) or ():
        interceptor = pyclass.__dict__.get("__jproxy_interceptor__")
        for peer in list(interceptor.instances.values()) if interceptor is not None else ():
            _ayu.guard(peer.jrelease)


def release_plugin(plugin_id=None):
    space = _ayu.current() if plugin_id is None else _ayu.spaces.get(str(plugin_id))
    if space is not None:
        _release(space)


_ayu.closers.append(_release)


class PyObj(Base):
    obj = None

    @classmethod
    def create(cls, obj):
        peer = cls.new_instance()
        peer.obj = obj
        return peer


class J:
    __slots__ = ("_obj", "_all", "_accessors", "_ignore")

    def __init__(self, obj, access_all=False, accessors=True, ignore=False):
        for name, value in (("_obj", obj), ("_all", access_all), ("_accessors", accessors), ("_ignore", ignore)):
            object.__setattr__(self, name, value)

    def _with(self, **changes):
        values = {"access_all": self._all, "accessors": self._accessors, "ignore": self._ignore}
        values.update(changes)
        return J(self._obj, **values)

    JAccessAll = property(lambda self: self._with(access_all=True))
    JNotAccessAll = property(lambda self: self._with(access_all=False))
    JUseGetterAndSetter = property(lambda self: self._with(accessors=True))
    JNotUseGetterAndSetter = property(lambda self: self._with(accessors=False))
    JIgnoreResult = property(lambda self: self._with(ignore=True))
    JNotIgnoreResult = property(lambda self: self._with(ignore=False))
    JA = JAccessAll
    JS = JUseGetterAndSetter
    JIR = JIgnoreResult

    def _accessor(self, prefix, name):
        found = getattr(self._obj, prefix + name[:1].upper() + name[1:], None)
        return found if callable(found) and not is_phantom(found) else None

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        subject = self._obj.java if isinstance(self._obj, Base) else self._obj
        value = getattr(subject, name, None)
        if self._accessors and (value is None or is_phantom(value) or not callable(value)):
            for prefix in ("get", "is"):
                getter = self._accessor(prefix, name)
                if getter is not None:
                    return getter()
        if not callable(value) or isinstance(value, type) or not self._ignore:
            return value

        def chain(*args):
            value(*args)
            return self
        return chain

    def __setattr__(self, name, value):
        setter = self._accessor("set", name) if self._accessors else None
        if setter is not None:
            setter(value)
        else:
            setattr(self._obj, name, value)

    def __call__(self, *args):
        found = self._obj(*args)
        return self if self._ignore else found

    def __repr__(self):
        return "J(" + repr(self._obj) + ")"


JavaHelper = J
joverride = JHelper.Override
joverload = JHelper.Overload
jmethod = JHelper.Method
jfield = JHelper.Field
jconstructor = JHelper.Constructor
jpreconstructor = JHelper.PreConstructor
jgetmethod = JHelper.GetMethod
jsetmethod = JHelper.SetMethod
jmvelmethod = JHelper.MVELMethod
jmveloverride = JHelper.MVELOverride
jMVELmethod = JHelper.MVELMethod
jMVELoverride = JHelper.MVELOverride
jclassbuilder = JHelper.ClassBuilder
java_subclass = _subclass
