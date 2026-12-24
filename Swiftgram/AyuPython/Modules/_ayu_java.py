import dis
import importlib.machinery
import keyword
import sys
import threading
import types

ROOTS = ("java", "javax", "android", "androidx", "org", "com", "dalvik", "de", "kotlin", "kotlinx", "okhttp3", "okio", "j$")
PROVIDERS = (
    ("org.telegram.tgnet", "_ayu_net"),
    ("org.telegram.messenger.SvgHelper", "_ayu_svg"),
    ("org.telegram.messenger.ImageReceiver", "_ayu_picture"),
    ("org.telegram.messenger.WebFile", "_ayu_picture"),
    ("org.telegram.messenger.Bitmaps", "_ayu_picture"),
    ("org.telegram.messenger.utils.CustomHtml", "_ayu_text"),
    ("org.telegram.messenger.utils.CopyUtilities", "_ayu_text"),
    ("org.telegram.messenger", "_ayu_tg"),
    ("org.telegram.ui.Components.CubicBezierInterpolator", "_ayu_motion"),
    ("org.telegram.ui.Components.AnimatedFloat", "_ayu_motion"),
    ("org.telegram.ui.Components.AnimatedColor", "_ayu_motion"),
    ("org.telegram.ui.Components.AnimationProperties", "_ayu_motion"),
    ("org.telegram.ui.Components.SimpleFloatPropertyCompat", "_ayu_motion"),
    ("org.telegram.ui.Components.Scroller", "_ayu_motion"),
    ("org.telegram.ui.Components.BackupImageView", "_ayu_picture"),
    ("org.telegram.ui.Components.AnimatedFileDrawable", "_ayu_picture"),
    ("org.telegram.ui.SettingsActivity", "_ayu_screens"),
    ("org.telegram.ui.ProfileActivity.ListAdapter", "_ayu_rows"),
    ("org.telegram.ui.Adapters.DialogsAdapter", "_ayu_rows"),
    ("com.radolyn.ayugram.ui.preferences", "_ayu_screens"),
    ("com.exteragram.messenger.preferences", "_ayu_screens"),
    ("org.telegram.ui", "_ayu_ui"),
    ("org.telegram.SQLite", "_ayu_system"),
    ("org.json.JSONTokener", "_ayu_jmore"),
    ("org.json.JSONStringer", "_ayu_jmore"),
    ("org.json", "_ayu_jlang"),
    ("org.xmlpull", "_ayu_jmore"),
    ("org.w3c", "_ayu_jmore"),
    ("org.xml", "_ayu_jmore"),
    ("org.lsposed", "_ayu_jmore"),
    ("dalvik", "_ayu_jmore"),
    ("kotlin", "_ayu_jmore"),
    ("okhttp3", "_ayu_okhttp"),
    ("okio", "_ayu_okhttp"),
    ("com.google.gson.Gson", "_ayu_jlang"),
    ("com.google.gson.GsonBuilder", "_ayu_jlang"),
    ("com.google.gson", "_ayu_jmore"),
    ("com.google.android.exoplayer2", "_ayu_media"),
    ("androidx.media3", "_ayu_media"),
    ("androidx.exifinterface", "_ayu_media"),
    ("android.media", "_ayu_media"),
    ("android.speech", "_ayu_media"),
    ("android.graphics.SurfaceTexture", "_ayu_media"),
    ("android.view.Surface", "_ayu_media"),
    ("android.view.SurfaceView", "_ayu_media"),
    ("android.view.SurfaceHolder", "_ayu_media"),
    ("android.view.TextureView", "_ayu_media"),
    ("android.widget.VideoView", "_ayu_media"),
    ("android.widget.MediaController", "_ayu_media"),
    ("org.telegram.ui.Components.VideoPlayer", "_ayu_media"),
    ("com.google.zxing", "_ayu_zxing"),
    ("com.google", None),
    ("com.exteragram.messenger.BuildConfig", "_ayu_client"),
    ("com.radolyn", "_ayu_client"),
    ("android.os.Parcel", "_ayu_misc"),
    ("com.exteragram", "_ayu_extera"),
    ("com.chaquo", "_ayu_extera"),
    ("org.mvel2", "_ayu_mvel"),
    ("de.robv", "_ayu_hooks"),
    ("java.util.function", "_ayu_jmore"),
    ("java.util.Comparator", "_ayu_jmore"),
    ("java.nio.channels", "_ayu_jmore"),
    ("javax.net", "_ayu_jmore"),
    ("javax.xml", "_ayu_jmore"),
    ("java.util.zip.GZIPInputStream", "_ayu_jlang"),
    ("java.util.zip", "_ayu_jutil"),
    ("java.util.Scanner", "_ayu_jutil"),
    ("java.util.BitSet", "_ayu_jutil"),
    ("java.util.Enumeration", "_ayu_jutil"),
    ("java.util.TreeMap", "_ayu_jutil"),
    ("java.util.SortedMap", "_ayu_jutil"),
    ("java.util.NavigableMap", "_ayu_jutil"),
    ("java.util.PriorityQueue", "_ayu_jutil"),
    ("java.util.concurrent.ConcurrentSkipListMap", "_ayu_jutil"),
    ("java.util.concurrent.PriorityBlockingQueue", "_ayu_jutil"),
    ("java.nio.file", "_ayu_jutil"),
    ("java.math", "_ayu_jutil"),
    ("java.time", "_ayu_jutil"),
    ("java.lang.reflect.Array", "_ayu_jutil"),
    ("java.lang.reflect.Modifier", "_ayu_jutil"),
    ("java.lang.reflect.Proxy", "_ayu_jutil"),
    ("java.lang.ref", "_ayu_jutil"),
    ("java.lang.ProcessBuilder", "_ayu_jutil"),
    ("java.io.RandomAccessFile", "_ayu_jutil"),
    ("java.io.DataInputStream", "_ayu_jutil"),
    ("java.io.DataOutputStream", "_ayu_jutil"),
    ("java.net.InetAddress", "_ayu_jutil"),
    ("java.net.Inet4Address", "_ayu_jutil"),
    ("java.net.Inet6Address", "_ayu_jutil"),
    ("java.net.InetSocketAddress", "_ayu_jutil"),
    ("java.net.SocketAddress", "_ayu_jutil"),
    ("java.net.Socket", "_ayu_jutil"),
    ("java.net.Proxy", "_ayu_jutil"),
    ("java.lang.reflect", "_ayu_jlang"),
    ("java.lang.Thread", "_ayu_threads"),
    ("java.lang.ThreadLocal", "_ayu_threads"),
    ("java.util.Timer", "_ayu_threads"),
    ("java.util.TimerTask", "_ayu_threads"),
    ("java.util.concurrent", "_ayu_threads"),
    ("java.security.MessageDigest", "_ayu_jlang"),
    ("java.security.SecureRandom", "_ayu_jlang"),
    ("java.security.NoSuchAlgorithmException", "_ayu_jlang"),
    ("java.security.GeneralSecurityException", "_ayu_jlang"),
    ("java.security", "_ayu_jcrypto"),
    ("javax.crypto", "_ayu_jcrypto"),
    ("android.security.keystore", "_ayu_jcrypto"),
    ("javax", "_ayu_jlang"),
    ("java", "_ayu_jlang"),
    ("androidx.collection", "_ayu_system"),
    ("android.util.StateSet", "_ayu_drawables"),
    ("android.util.Property", "_ayu_motion"),
    ("android.util.FloatProperty", "_ayu_motion"),
    ("android.util.IntProperty", "_ayu_motion"),
    ("android.util", "_ayu_android"),
    ("android.graphics.drawable", "_ayu_drawables"),
    ("android.graphics", "_ayu_graphics"),
    ("android.content.res.ColorStateList", "_ayu_drawables"),
    ("android.text.Html", "_ayu_text"),
    ("android.text.TextUtils", "_ayu_text"),
    ("android.text.InputFilter", "_ayu_text"),
    ("android.text.SpannableString", "_ayu_text"),
    ("android.text.SpannableStringBuilder", "_ayu_text"),
    ("android.text.util.Rfc822Token", "_ayu_text"),
    ("android.text.util.Rfc822Tokenizer", "_ayu_text"),
    ("android.text.Layout", "_ayu_graphics"),
    ("android.text.StaticLayout", "_ayu_graphics"),
    ("android.text.DynamicLayout", "_ayu_graphics"),
    ("android.text.BoringLayout", "_ayu_graphics"),
    ("android.text.TextPaint", "_ayu_graphics"),
    ("androidx.core.graphics.drawable", "_ayu_drawables"),
    ("androidx.core.graphics.PathParser", "_ayu_svg"),
    ("androidx.core.graphics", "_ayu_graphics"),
    ("android.animation", "_ayu_motion"),
    ("android.transition", "_ayu_motion"),
    ("androidx.transition", "_ayu_motion"),
    ("androidx.interpolator", "_ayu_motion"),
    ("androidx.dynamicanimation", "_ayu_motion"),
    ("androidx.core.view.animation", "_ayu_motion"),
    ("androidx.core.widget.ScrollerCompat", "_ayu_motion"),
    ("android.view.animation", "_ayu_motion"),
    ("android.view.ViewPropertyAnimator", "_ayu_motion"),
    ("android.widget.Scroller", "_ayu_motion"),
    ("android.widget.OverScroller", "_ayu_motion"),
    ("android.database", "_ayu_system"),
    ("android.provider", "_ayu_system"),
    ("android.preference", "_ayu_system"),
    ("android.telephony", "_ayu_system"),
    ("android.net.wifi", "_ayu_system"),
    ("android.net.ConnectivityManager", "_ayu_system"),
    ("android.net.NetworkCapabilities", "_ayu_system"),
    ("android.text.format", "_ayu_system"),
    ("android.text.util", "_ayu_system"),
    ("android.webkit.MimeTypeMap", "_ayu_system"),
    ("android.webkit.URLUtil", "_ayu_system"),
    ("android.view.inputmethod", "_ayu_system"),
    ("android.view.WindowManager", "_ayu_system"),
    ("androidx.localbroadcastmanager", "_ayu_system"),
    ("androidx.preference", "_ayu_system"),
    ("androidx.browser", "_ayu_system"),
    ("android.widget", "_ayu_ui"),
    ("android.view", "_ayu_ui"),
    ("android.app", "_ayu_ui"),
    ("android.webkit", "_ayu_web"),
    ("androidx.webkit", "_ayu_web"),
    ("androidx.recyclerview", "_ayu_ui"),
    ("androidx.core.widget", "_ayu_ui"),
    ("androidx.appcompat", "_ayu_ui"),
    ("androidx.viewpager", "_ayu_ui"),
    ("android.R", "_ayu_rest"),
    ("android", "_ayu_android"),
    ("androidx", "_ayu_android")
)
_classes = {}
_special = {}
_ready = set()
_loader = threading.RLock()
_unknown = set()
_dull = set()
_WORDS = frozenset(keyword.kwlist) | {"print", "exec"}
_NONE = frozenset(("getSuperclass", "getSuperClass", "getParent", "getParentFile", "getDeclaringClass", "getEnclosingClass", "getNextSibling", "getCause", "getOuterClass", "getComponentType", "getGenericSuperclass", "getParentFragment", "getParentLayout", "getRootView", "getNext", "next", "previous", "getPrevious"))


def _none(*args, **kwargs):
    return None


def _note(path):
    base = path.replace("()", "").replace("[]", "")
    if base in _unknown or len(_unknown) > 200:
        return
    _unknown.add(base)
    if base.split(".")[0] not in ROOTS:
        return
    try:
        import _ayu
        _ayu.log("debug", base + " has no iOS counterpart")
    except Exception:
        pass


def _mentions(code):
    return "super" in code.co_names or any(isinstance(value, types.CodeType) and _mentions(value) for value in code.co_consts)


def _after_super(code):
    pending = False
    for item in dis.get_instructions(code):
        if item.opname in ("LOAD_GLOBAL", "LOAD_NAME") and item.argval == "super":
            pending = True
        elif pending and item.opname in ("LOAD_METHOD", "LOAD_ATTR"):
            pending = False
            yield item.argval
    for value in code.co_consts:
        if isinstance(value, types.CodeType):
            yield from _after_super(value)


def _spared(owner, name):
    def call(self, *args, **kwargs):
        return None if name in _NONE else phantom(path_of(owner) + "." + name)()
    call.__name__ = name
    return call


def _spare(bases, space):
    missing = {}
    for value in list(space.values()):
        code = getattr(getattr(value, "__func__", value), "__code__", None)
        if not isinstance(code, types.CodeType) or not _mentions(code):
            continue
        for name in _after_super(code):
            if name.startswith("__") or name in missing or any(name in cls.__dict__ for base in bases for cls in getattr(base, "__mro__", ())):
                continue
            missing[name] = _spared(bases[0], name)
    return missing


class PhantomMeta(type):
    def __new__(meta, name, bases, space, **kwargs):
        if bases and not str(space.get("__module__", "_ayu")).startswith("_ayu"):
            missing = _spare(bases, space)
            if missing:
                bases = (*[base for base in bases if base is not object], type("Spare", (), missing))
        return super().__new__(meta, name, bases, space, **kwargs)

    def __str__(cls):
        return ""

    def __repr__(cls):
        return "<" + str(cls._path) + ">"

    def __getattr__(cls, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name == "getClass":
            return lambda *args: class_of(cls)
        if name in _NONE:
            return _none
        if name.endswith("_") and name[:-1] in _WORDS:
            return getattr(cls, name[:-1])
        return phantom(cls._path + "." + name)

    def __bool__(cls):
        return False

    def __len__(cls):
        return 0

    def __iter__(cls):
        return iter(())

    def __int__(cls):
        return 0

    def __index__(cls):
        return 0

    def __float__(cls):
        return 0.0

    def __lt__(cls, other):
        return False

    def __le__(cls, other):
        return False

    def __gt__(cls, other):
        return False

    def __ge__(cls, other):
        return False

    def __or__(cls, other):
        return other

    def __ror__(cls, other):
        return other

    def __and__(cls, other):
        return 0

    def __rand__(cls, other):
        return 0

    def __invert__(cls):
        return -1

    def __add__(cls, other):
        return other

    def __radd__(cls, other):
        return other

    def __sub__(cls, other):
        return 0

    def __rsub__(cls, other):
        return other

    def __mul__(cls, other):
        return 0

    def __rmul__(cls, other):
        return 0

    def __truediv__(cls, other):
        return 0

    def __floordiv__(cls, other):
        return 0

    def __mod__(cls, other):
        return 0

    def __neg__(cls):
        return 0

    def __getitem__(cls, key):
        return phantom(cls._path + "[]")

    def __fspath__(cls):
        return "/tmp/" + str(cls._path).rsplit(".", 1)[-1]


class Phantom(metaclass=PhantomMeta):
    _path = "java"

    def __init__(self, *args, **kwargs):
        _note(type(self)._path)

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name == "getClass":
            return lambda *args: class_of(type(self))
        if name in _NONE:
            return _none
        if name.endswith("_") and name[:-1] in _WORDS:
            return getattr(self, name[:-1])
        return phantom(type(self)._path + "." + name)

    def __call__(self, *args, **kwargs):
        return phantom(type(self)._path + "()")()

    def __bool__(self):
        return False

    def __len__(self):
        return 0

    def __iter__(self):
        return iter(())

    def __contains__(self, item):
        return False

    def __getitem__(self, key):
        return phantom(type(self)._path + "[]")()

    def __setitem__(self, key, value):
        pass

    def __int__(self):
        return 0

    def __index__(self):
        return 0

    def __float__(self):
        return 0.0

    def __str__(self):
        return ""

    def __repr__(self):
        return "<" + type(self)._path + ">"

    def __eq__(self, other):
        return self is other

    def __ne__(self, other):
        return self is not other

    def __hash__(self):
        return id(self)

    def __lt__(self, other):
        return False

    def __le__(self, other):
        return False

    def __gt__(self, other):
        return False

    def __ge__(self, other):
        return False

    def __add__(self, other):
        return other

    def __radd__(self, other):
        return other

    def __sub__(self, other):
        return 0

    def __rsub__(self, other):
        return other

    def __mul__(self, other):
        return 0

    def __rmul__(self, other):
        return 0

    def __truediv__(self, other):
        return 0

    def __floordiv__(self, other):
        return 0

    def __mod__(self, other):
        return 0

    def __or__(self, other):
        return other

    def __ror__(self, other):
        return other

    def __and__(self, other):
        return 0

    def __rand__(self, other):
        return 0

    def __invert__(self):
        return -1

    def __neg__(self):
        return 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __fspath__(self):
        return "/tmp/" + type(self)._path.rsplit(".", 1)[-1]


class JavaMeta(PhantomMeta):
    def __bool__(cls):
        return True

    def __str__(cls):
        return "class " + str(cls._path)

    def __getattr__(cls, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name == "getClass":
            return lambda *args: class_of(cls)
        if name in _NONE:
            return _none
        if name.endswith("_") and name[:-1] in _WORDS:
            return getattr(cls, name[:-1])
        found = _special.get(cls._path + "." + name)
        if found is not None:
            return found
        return phantom(cls._path + "." + name)


class _ClassOf:
    def __get__(self, instance, owner=None):
        target = owner if instance is None else type(instance)
        return lambda *args: class_of(target)


class JavaObject(Phantom, metaclass=JavaMeta):
    _path = "java.lang.Object"

    def __init__(self, *args, **kwargs):
        pass

    def __bool__(self):
        return True

    def __len__(self):
        raise TypeError("object of type '" + type(self).__name__ + "' has no len()")

    def __iter__(self):
        raise TypeError("'" + type(self).__name__ + "' object is not iterable")

    def __str__(self):
        return self.toString()

    def __repr__(self):
        return "<" + type(self)._path + ">"

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError("'" + type(self).__name__ + "' object has no attribute '" + name + "'")
        return super().__getattr__(name)

    def toString(self):
        return type(self)._path + "@" + hex(id(self) & 0xffffff)[2:]

    def equals(self, other):
        return self == other

    def hashCode(self):
        return id(self) & 0x7fffffff

    getClass = _ClassOf()


def implements(value, name):
    if value is None or isinstance(value, (str, int, float)):
        return False
    if name in getattr(value, "__dict__", {}):
        return True
    return any(name in cls.__dict__ for cls in type(value).__mro__ if cls not in (Phantom, JavaObject, object))


def promises(value, interface):
    return isinstance(value, interface) or any(isinstance(item, type) and issubclass(item, interface) for item in getattr(type(value), "_interfaces", ()))


class JavaEnumValue(JavaObject):
    def __init__(self, name, ordinal, path):
        self._name = name
        self._ordinal = ordinal
        self._owner = path

    def name(self):
        return self._name

    def ordinal(self):
        return self._ordinal

    def toString(self):
        return self._name

    def __repr__(self):
        return self._name


def java_enum(path, names):
    cls = JavaMeta(path.rsplit(".", 1)[-1], (JavaEnumValue,), {"_path": path})
    values = []
    for index, name in enumerate(names):
        value = cls(name, index, path)
        setattr(cls, name, value)
        values.append(value)
    cls.values = staticmethod(lambda: ArrayList(values))
    cls.valueOf = staticmethod(lambda name: next((value for value in values if value._name == str(name)), None))
    _set(path, cls)
    return cls


def _provider(path):
    for prefix, module in PROVIDERS:
        if path == prefix or path.startswith(prefix + "."):
            return module
    return None


def _load(path):
    module = _provider(path)
    if module is None or module in _ready:
        return False
    with _loader:
        if module in _ready:
            return False
        _ready.add(module)
        try:
            __import__(module)
            return True
        except Exception as error:
            import _ayu
            _ayu.report(error, module)
            return False


def load_all():
    for prefix, module in PROVIDERS:
        if module is not None:
            _load(prefix)


def lookup(path):
    if path in _special:
        return _special[path]
    if _load(path) and path in _special:
        return _special[path]
    if path.startswith("org.telegram.tgnet."):
        import _ayu_net
        found = _ayu_net.locate(path)
        if found is not None:
            _special[path] = found
            return found
    if "." in path:
        parent, name = path.rsplit(".", 1)
        owner = _special.get(parent)
        if owner is not None and name in getattr(owner, "__dict__", {}):
            return getattr(owner, name)
        if name.endswith(("Exception", "Error")) and name[:1].isupper() and name.isidentifier() and path.partition(".")[0] in ROOTS and "_ayu_jlang" in _ready:
            found = sys.modules["_ayu_jlang"].thrown(path)
            _set(path, found)
            return found
    guess = sys.modules.get("_ayu_cells")
    if guess is None or path in _dull or not hasattr(guess, "guess"):
        return None
    found = guess.guess(path)
    if found is None:
        _dull.add(path)
    else:
        _set(path, found)
    return found


def phantom(path):
    found = lookup(path)
    if found is not None:
        return found
    cls = _classes.get(path)
    if cls is None:
        short = path.rsplit(".", 1)[-1] or "Java"
        cls = PhantomMeta(short.replace("(", "").replace(")", "").replace("[", "").replace("]", "") or "Java", (Phantom,), {"_path": path})
        cls = _classes.setdefault(path, cls)
    return cls


def is_phantom(value):
    if isinstance(value, JavaObject) or isinstance(value, JavaMeta):
        return False
    return isinstance(value, (Phantom, PhantomMeta))


def real(value, default=None):
    return default if value is None or is_phantom(value) else value


def special(path):
    def register(value):
        _special[path] = value
        return value
    return register


class JavaModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        full = self.__name__ + "." + name
        if full in sys.modules:
            return sys.modules[full]
        return phantom(full)


class _Finder:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.partition(".")[0] not in ROOTS:
            return None
        return importlib.machinery.ModuleSpec(name, _Finder, is_package=True)

    @staticmethod
    def create_module(spec):
        return JavaModule(spec.name)

    @staticmethod
    def exec_module(module):
        name = module.__name__
        found = lookup(name) if "." in name else None
        if found is not None:
            sys.modules[name] = found


def _set(path, value):
    _special[path] = value
    if "." not in path:
        return
    module_name, attr = path.rsplit(".", 1)
    if module_name in sys.modules and isinstance(sys.modules[module_name], JavaModule):
        setattr(sys.modules[module_name], attr, value)


def register(classes):
    for path, value in classes.items():
        if isinstance(value, type) and value.__dict__.get("_path") == path:
            name = path.rsplit(".", 1)[-1]
            type.__setattr__(value, "__name__", name)
            type.__setattr__(value, "__qualname__", name)
        _set(path, value)


def provide(path, base=None, **members):
    cls = JavaMeta(path.rsplit(".", 1)[-1], (base or JavaObject,), dict(members, _path=path))
    _set(path, cls)
    return cls


def clean_path(name):
    if isinstance(name, JavaClass):
        return name.path
    text = str(name)
    if text.startswith("L") and text.endswith(";"):
        text = text[1:-1].replace("/", ".")
    return text.replace("$", ".")


def jclass(name):
    if isinstance(name, JavaClass):
        return name.target
    if isinstance(name, type):
        return name
    return phantom(clean_path(name))


def path_of(target):
    if isinstance(target, JavaClass):
        return target.path
    path = getattr(target, "__dict__", {}).get("_path")
    if path is None and isinstance(target, type):
        path = getattr(target, "_path", None)
    if path is None and isinstance(target, types.ModuleType):
        path = target.__name__
    if path is None:
        names = {str: "java.lang.String", int: "java.lang.Integer", bool: "java.lang.Boolean", float: "java.lang.Double", list: "java.util.ArrayList", dict: "java.util.HashMap", bytes: "[B", object: "java.lang.Object"}
        path = names.get(target)
    if path is None:
        path = str(getattr(target, "__name__", target))
    return str(path)


def java_name(path):
    parts = path.split(".")
    out = []
    nested = False
    for part in parts:
        if not out:
            out.append(part)
        else:
            out.append(("$" if nested else ".") + part)
        if part[:1].isupper():
            nested = True
    return "".join(out)


class JavaMember(JavaObject):
    def setAccessible(self, value):
        return True

    def isAccessible(self):
        return True

    def getName(self):
        return self.name

    def getDeclaringClass(self):
        return class_of(self.owner)

    def getModifiers(self):
        return 1

    def getAnnotation(self, *args):
        return None

    def isAnnotationPresent(self, *args):
        return False


def _unwrap(value):
    return value.target if isinstance(value, JavaClass) else value


class JavaMethod(JavaMember):
    _path = "java.lang.reflect.Method"

    def __init__(self, owner, name, types=()):
        self.owner = owner
        self.name = name
        self.types = ArrayList(types)

    def invoke(self, target, *args):
        subject = target if target is not None and not is_phantom(target) else self.owner
        return getattr(subject, self.name)(*args)

    def getParameterTypes(self):
        return self.types

    def getParameterCount(self):
        return len(self.types)

    def getReturnType(self):
        return class_of(object)

    def isVarArgs(self):
        return False

    def toString(self):
        return path_of(self.owner) + "." + self.name

    def __eq__(self, other):
        return isinstance(other, JavaMethod) and other.name == self.name and other.owner is self.owner

    def __hash__(self):
        return hash(self.name)


class JavaConstructor(JavaMember):
    _path = "java.lang.reflect.Constructor"
    name = "<init>"

    def __init__(self, owner, types=()):
        self.owner = owner
        self.types = ArrayList(types)

    def newInstance(self, *args):
        return self.owner(*args)

    def getParameterTypes(self):
        return self.types

    def getParameterCount(self):
        return len(self.types)

    def toString(self):
        return path_of(self.owner) + ".<init>"


class JavaField(JavaMember):
    _path = "java.lang.reflect.Field"

    def __init__(self, owner, name):
        self.owner = owner
        self.name = name

    def _subject(self, target):
        return self.owner if target is None else target

    def get(self, target=None):
        return getattr(self._subject(target), self.name)

    def set(self, target, value):
        setattr(self._subject(target), self.name, value)

    def getInt(self, target=None):
        return int(self.get(target))

    getLong = getInt
    getShort = getInt
    getByte = getInt

    def getBoolean(self, target=None):
        return bool(self.get(target))

    def getFloat(self, target=None):
        return float(self.get(target))

    getDouble = getFloat
    setInt = set
    setLong = set
    setBoolean = set
    setFloat = set
    setDouble = set

    def getType(self):
        kept = next((item.__dict__[self.name] for item in getattr(self.owner, "__mro__", ()) if self.name in item.__dict__), None)
        return jclass("java.lang." + {bool: "Boolean", int: "Integer", float: "Float"}[type(kept)]).TYPE if type(kept) in (bool, int, float) else class_of(object)

    getGenericType = getType

    def toString(self):
        return path_of(self.owner) + "." + self.name


class NoSuchMethodException(Exception):
    pass


class NoSuchFieldException(Exception):
    pass


class ClassNotFoundException(Exception):
    pass


def _members(target, wanted):
    out = []
    seen = set()
    for cls in getattr(target, "__mro__", (target,)):
        if cls in (object, Phantom, JavaObject):
            continue
        for name, value in list(getattr(cls, "__dict__", {}).items()):
            if name.startswith("_") or name in seen:
                continue
            plain = value.__func__ if isinstance(value, (staticmethod, classmethod)) else value
            method = callable(plain) and not isinstance(plain, type)
            if method == wanted:
                seen.add(name)
                out.append(name)
    fields = getattr(target, "_fields", None)
    if not wanted and isinstance(fields, dict):
        for name in fields:
            if name not in seen:
                out.append(name)
    return out


class JavaClass(JavaObject):
    _path = "java.lang.Class"

    def __init__(self, target):
        self.target = target
        self.path = path_of(target)

    def __bool__(self):
        return not is_phantom(self.target)

    def __eq__(self, other):
        return isinstance(other, JavaClass) and other.path == self.path or (isinstance(other, type) and other is self.target)

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash(self.path)

    def __call__(self, *args, **kwargs):
        return self.target(*args, **kwargs)

    def __instancecheck__(self, value):
        return isinstance(value, self.target)

    def __subclasscheck__(self, other):
        return issubclass(_unwrap(other), self.target)

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return getattr(self.target, name)

    @staticmethod
    def forName(name, *args):
        return class_of(phantom(clean_path(name)))

    def getName(self):
        return java_name(self.path)

    getTypeName = getName

    def getCanonicalName(self):
        return self.path

    def getSimpleName(self):
        return self.path.rsplit(".", 1)[-1]

    def toString(self):
        return "class " + self.getName()

    def getPackage(self):
        return phantom("java.lang.Package")()

    def getPackageName(self):
        return self.path.rsplit(".", 1)[0]

    def getClassLoader(self):
        return class_loader

    def getSuperclass(self):
        bases = [base for base in getattr(self.target, "__bases__", ()) if base not in (Phantom, object)]
        return class_of(bases[0]) if bases else None

    def getInterfaces(self):
        return ArrayList()

    def getModifiers(self):
        return 1

    def isInterface(self):
        return False

    def isEnum(self):
        return isinstance(self.target, type) and issubclass(self.target, JavaEnumValue)

    def getEnumConstants(self):
        values = getattr(self.target, "values", None)
        return values() if callable(values) else None

    def isArray(self):
        return self.path.startswith("[")

    def isPrimitive(self):
        return self.path in ("int", "long", "boolean", "float", "double", "short", "byte", "char", "void")

    def isInstance(self, value):
        try:
            return isinstance(value, self.target)
        except TypeError:
            return False

    def isAssignableFrom(self, other):
        try:
            return issubclass(_unwrap(other), self.target)
        except TypeError:
            return False

    def cast(self, value):
        return value

    def newInstance(self, *args):
        return self.target(*args)

    def getDeclaredConstructor(self, *types):
        return JavaConstructor(self.target, types)

    getConstructor = getDeclaredConstructor

    def getDeclaredConstructors(self):
        return ArrayList([JavaConstructor(self.target)])

    getConstructors = getDeclaredConstructors

    def getDeclaredMethod(self, name, *types):
        return JavaMethod(self.target, str(name), types)

    getMethod = getDeclaredMethod

    def getDeclaredMethods(self):
        return ArrayList([JavaMethod(self.target, name) for name in _members(self.target, True)])

    getMethods = getDeclaredMethods

    def getDeclaredField(self, name):
        name = str(name)
        fields = getattr(self.target, "_fields", None)
        if isinstance(fields, dict) and fields and name not in fields and not hasattr(self.target, name):
            raise NoSuchFieldException(name)
        return JavaField(self.target, name)

    getField = getDeclaredField

    def getDeclaredFields(self):
        return ArrayList([JavaField(self.target, name) for name in _members(self.target, False)])

    getFields = getDeclaredFields

    def getDeclaredClasses(self):
        return ArrayList()

    def getResourceAsStream(self, *args):
        return None


class _ClassLoader(JavaObject):
    _path = "java.lang.ClassLoader"

    def loadClass(self, name, *args):
        return class_of(phantom(clean_path(name)))

    def getParent(self):
        return None

    def getResource(self, *args):
        return None


class_loader = _ClassLoader()
_class_cache = {}


def class_of(target):
    if isinstance(target, JavaClass):
        return target
    if not isinstance(target, (type, types.ModuleType)):
        target = type(target)
    path = path_of(target)
    found = _class_cache.get(path)
    if found is None or found.target is not target:
        found = JavaClass(target)
        _class_cache[path] = found
    return found


class Proxy(object):
    _interfaces = ()

    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        for item in type(self)._interfaces:
            item = lookup(item.path) if isinstance(item, JavaClass) else item
            for cls in getattr(item, "__mro__", ()):
                if cls not in (JavaObject, Phantom, object) and name in cls.__dict__:
                    found = cls.__dict__[name]
                    return found.__get__(self, type(self)) if hasattr(type(found), "__get__") else found
        return phantom("proxy." + name)

    def getClass(self):
        return class_of(type(self))

    def equals(self, other):
        return self is other

    def hashCode(self):
        return id(self) & 0x7fffffff

    def toString(self):
        return "Proxy@" + hex(id(self) & 0xffffff)[2:]


def dynamic_proxy(*interfaces):
    return type("DynamicProxy", (Proxy,), {"_interfaces": tuple(interfaces)})


def static_proxy(*bases, **kwargs):
    found = [base for base in bases if isinstance(base, JavaMeta)]
    if found:
        return type("StaticProxy", (found[0],), {"_interfaces": tuple(bases), "_path": found[0]._path})
    return type("StaticProxy", (Proxy,), {"_interfaces": tuple(bases)})


_MANY = frozenset(("beforeTextChanged", "onTextChanged", "afterTextChanged", "onAnimationStart", "onAnimationEnd", "onAnimationCancel", "onAnimationRepeat", "onAnimationPause", "onAnimationResume", "onStartTrackingTouch", "onStopTrackingTouch", "onProgressChanged", "onScrollStateChanged", "onScrolled", "onScroll", "onPageScrolled", "onPageSelected", "onPageScrollStateChanged", "onSamePageSelected", "onTabSelected", "onTabUnselected", "onTabReselected", "onItemSelected", "onNothingSelected", "onViewAttachedToWindow", "onViewDetachedFromWindow", "onScaleBegin", "onScale", "onScaleEnd", "onTransitionStart", "onTransitionEnd", "onSuccess", "onFailed", "onFailure", "onResponse", "onOpen", "onMessage", "onClosing", "onClosed", "onStart", "onDone", "onError", "onStop", "onRangeStart", "onPageStarted", "onPageFinished", "onReceivedError", "onReceivedTitle", "onLoadResource", "onConsoleMessage", "onSensorChanged", "onAccuracyChanged", "onAvailable", "onLost", "onCapabilitiesChanged"))


def notify(listener, method, *args):
    if listener is None or is_phantom(listener):
        return None
    import _ayu
    named = getattr(type(listener), method, None) if not isinstance(listener, type) else None
    if named is not None and not is_phantom(named):
        return _ayu.guard(getattr(listener, method), *args)
    if callable(listener) and not isinstance(listener, Proxy):
        return _ayu.guard(listener, *_fit(listener, args))
    own = [name for name in type(listener).__dict__ if not name.startswith("_") and callable(type(listener).__dict__[name])]
    if len(own) == 1 and method not in _MANY:
        return _ayu.guard(getattr(listener, own[0]), *args)
    bound = getattr(listener, method, None)
    if callable(bound) and not is_phantom(bound):
        return _ayu.guard(bound, *args)
    return None


def _fit(fn, args):
    code = getattr(fn, "__code__", None)
    if code is None:
        inner = getattr(fn, "__func__", None)
        code = getattr(inner, "__code__", None)
        if code is None:
            return args
        count = code.co_argcount - 1
    else:
        count = code.co_argcount
        if getattr(fn, "__self__", None) is not None:
            count -= 1
    if code.co_flags & 4:
        return args
    defaults = getattr(getattr(fn, "__func__", fn), "__defaults__", None) or ()
    if count >= len(args):
        return args
    return args[:max(0, count)]


def run_callable(value):
    if value is None or is_phantom(value):
        return None
    if isinstance(value, Proxy) or not callable(value):
        run = getattr(value, "run", None)
        if callable(run) and not is_phantom(run):
            return run()
        return notify(value, "run")
    run = getattr(type(value), "run", None)
    if run is not None and not is_phantom(run) and callable(run):
        return value.run()
    return value()


_run_callable = run_callable


def hooked(function):
    name = function.__name__

    def call(self, *args):
        hooks = sys.modules.get("_ayu_hooks")
        chain = hooks.found(type(self), name) if hooks is not None else None
        if chain is None:
            return function(self, *args)
        import _ayu
        param, early = chain.run(self, args, lambda this, values: function(this, *values), _ayu.current())
        return param.getResultOrThrowable()
    call.__name__ = name
    call._ayu_inner = function
    call._ayu_hooked = True
    return call


def plain_init(cls):
    found = cls.__init__
    while getattr(found, "_ayu_inner", None) is not None:
        found = found._ayu_inner
    return found


def build(cls, *args):
    item = cls.__new__(cls)
    plain_init(cls)(item, *args)
    return item
PRIMITIVES = {"jint": "int", "jlong": "long", "jshort": "short", "jbyte": "byte", "jchar": "char", "jfloat": "float", "jdouble": "double", "jboolean": "boolean", "jvoid": "void"}


def jarray(element_type):
    name = getattr(element_type, "__name__", str(element_type))

    def make(values=None, *args):
        if values is None:
            return ArrayList()
        if isinstance(values, int) and not isinstance(values, bool):
            blank = 0 if name in ("jint", "jlong", "jshort", "jbyte", "int", "long", "short", "byte") else (0.0 if name in ("jfloat", "jdouble", "float", "double") else (False if name in ("jboolean", "boolean", "bool") else None))
            return ArrayList([blank] * values)
        if isinstance(values, (bytes, bytearray)):
            return ArrayList(list(values)) if name in ("jbyte", "byte") else ArrayList(values)
        return ArrayList(values)
    make.__name__ = "jarray_" + name
    return make


def cast(cls, obj):
    return obj


def _comparator(value):
    import functools
    return functools.cmp_to_key(lambda left, right: int(notify(value, "compare", left, right) or 0))


class ArrayList(list):
    _path = "java.util.ArrayList"

    def __init__(self, values=None, *args):
        if values is None or isinstance(values, int) or is_phantom(values):
            super().__init__()
        else:
            super().__init__(values)

    def add(self, *args):
        if len(args) == 2:
            self.insert(int(args[0]), args[1])
        elif args:
            self.append(args[0])
        return True

    def addAll(self, *args):
        values = list(args[-1] or [])
        if len(args) == 2:
            index = int(args[0])
            self[index:index] = values
        else:
            self.extend(values)
        return len(values) > 0

    def get(self, index):
        return self[int(index)]

    def set(self, index, value):
        old = self[int(index)]
        self[int(index)] = value
        return old

    def size(self):
        return len(self)

    def isEmpty(self):
        return len(self) == 0

    def contains(self, value):
        return value in self

    def containsAll(self, values):
        return all(value in self for value in values)

    def indexOf(self, value):
        return self.index(value) if value in self else -1

    def lastIndexOf(self, value):
        for index in range(len(self) - 1, -1, -1):
            if self[index] == value:
                return index
        return -1

    def clear(self):
        del self[:]

    def remove(self, value=0):
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < len(self):
            return list.pop(self, value)
        if value in self:
            list.remove(self, value)
            return True
        return False

    def removeAll(self, values):
        values = list(values)
        kept = [value for value in self if value not in values]
        changed = len(kept) != len(self)
        self[:] = kept
        return changed

    def retainAll(self, values):
        values = list(values)
        self[:] = [value for value in self if value in values]
        return True

    def removeIf(self, predicate):
        kept = [value for value in self if not notify(predicate, "test", value)]
        changed = len(kept) != len(self)
        self[:] = kept
        return changed

    def forEach(self, consumer):
        for value in list(self):
            notify(consumer, "accept", value)

    def sort(self, *args, **kwargs):
        if args and args[0] is not None:
            list.sort(self, key=_comparator(args[0]))
        else:
            list.sort(self, **kwargs)

    def subList(self, start, end):
        return ArrayList(self[int(start):int(end)])

    def toArray(self, *args):
        return ArrayList(self)

    def iterator(self):
        return _Iterator(self)

    listIterator = iterator

    def stream(self):
        import _ayu_jlang
        return _ayu_jlang.Stream(self)

    def ensureCapacity(self, *args):
        pass

    def trimToSize(self):
        pass

    def clone(self):
        return ArrayList(self)

    def getFirst(self):
        return self[0]

    def getLast(self):
        return self[-1]

    def addFirst(self, value):
        self.insert(0, value)

    def addLast(self, value):
        self.append(value)

    def removeFirst(self):
        return list.pop(self, 0)

    def removeLast(self):
        return list.pop(self)

    def poll(self):
        return list.pop(self, 0) if len(self) else None

    pollFirst = poll

    def pollLast(self):
        return list.pop(self) if len(self) else None

    def peek(self):
        return self[0] if len(self) else None

    peekFirst = peek

    def offer(self, value):
        self.append(value)
        return True

    def push(self, value):
        self.insert(0, value)

    def equals(self, other):
        return self == other

    def hashCode(self):
        return id(self) & 0x7fffffff

    def toString(self):
        return "[" + ", ".join(str(value) for value in self) + "]"

    def getClass(self):
        return class_of(ArrayList)

    @property
    def length(self):
        return len(self)


class _Iterator:
    def __init__(self, values):
        self.source = values
        self.values = list(values)
        self.index = 0
        self.removed = 0

    def hasNext(self):
        return self.index < len(self.values)

    def next(self):
        if self.index >= len(self.values):
            raise phantom("java.util.NoSuchElementException")()
        value = self.values[self.index]
        self.index += 1
        return value

    def remove(self):
        value = self.values[self.index - 1]
        if isinstance(self.source, dict):
            dict.pop(self.source, value, None)
        elif isinstance(self.source, set):
            set.discard(self.source, value)
        else:
            place = self.index - 1 - self.removed
            if 0 <= place < len(self.source):
                del self.source[place]
                self.removed += 1

    def __iter__(self):
        return iter(self.values[self.index:])


class HashMap(dict):
    _path = "java.util.HashMap"

    def __init__(self, values=None, *args):
        if isinstance(values, dict):
            super().__init__(values)
        else:
            super().__init__()

    def put(self, key, value):
        old = dict.get(self, key)
        self[key] = value
        return old

    def get(self, key, default=None):
        return dict.get(self, key, default)

    def getOrDefault(self, key, default):
        return dict.get(self, key, default)

    def putIfAbsent(self, key, value):
        if key not in self:
            self[key] = value
            return None
        return dict.get(self, key)

    def computeIfAbsent(self, key, factory):
        if key not in self:
            self[key] = notify(factory, "apply", key)
        return dict.get(self, key)

    def containsKey(self, key):
        return key in self

    def containsValue(self, value):
        return value in list(dict.values(self))

    def remove(self, key, *args):
        return dict.pop(self, key, None)

    def size(self):
        return len(self)

    def isEmpty(self):
        return len(self) == 0

    def values(self):
        return ArrayList(list(dict.values(self)))

    def keySet(self):
        return ArrayList(list(dict.keys(self)))

    def entrySet(self):
        return ArrayList([Entry(key, value, self) for key, value in dict.items(self)])

    def putAll(self, values):
        self.update(dict(values or {}))

    def forEach(self, consumer):
        for key, value in list(dict.items(self)):
            notify(consumer, "accept", key, value)

    def equals(self, other):
        return self == other

    def toString(self):
        return "{" + ", ".join(str(key) + "=" + str(value) for key, value in dict.items(self)) + "}"

    def getClass(self):
        return class_of(HashMap)


class Entry(JavaObject):
    _path = "java.util.AbstractMap.SimpleEntry"

    def __init__(self, key=None, value=None, owner=None):
        if value is None and implements(key, "getKey"):
            key, value = key.getKey(), key.getValue()
        self.key = key
        self.value = value
        self._owner = owner

    def getKey(self):
        return self.key

    def getValue(self):
        return self.value

    def setValue(self, value):
        old, self.value = self.value, value
        if self._owner is not None:
            self._owner[self.key] = value
        return old

    def toString(self):
        return str(self.key) + "=" + str(self.value)

    def equals(self, other):
        return isinstance(other, Entry) and (other.key, other.value) == (self.key, self.value)

    __eq__ = equals

    def __hash__(self):
        return hash(str(self.key))


HashMap.SimpleEntry = HashMap.SimpleImmutableEntry = HashMap.Entry = Entry


class HashSet(set):
    _path = "java.util.HashSet"

    def __init__(self, values=None, *args):
        if values is None or isinstance(values, int) or is_phantom(values):
            super().__init__()
        else:
            super().__init__(values)

    def add(self, value):
        fresh = value not in self
        set.add(self, value)
        return fresh

    def addAll(self, values):
        before = len(self)
        self.update(values)
        return len(self) != before

    def contains(self, value):
        return value in self

    def remove(self, value):
        found = value in self
        set.discard(self, value)
        return found

    def removeAll(self, values):
        for value in list(values):
            set.discard(self, value)
        return True

    def size(self):
        return len(self)

    def isEmpty(self):
        return len(self) == 0

    def iterator(self):
        return _Iterator(self)

    def toArray(self, *args):
        return ArrayList(self)

    def forEach(self, consumer):
        for value in list(self):
            notify(consumer, "accept", value)

    def getClass(self):
        return class_of(HashSet)


def _primitive(name, convert):
    def make(value=0, *args, **kwargs):
        return convert(value)
    make.__name__ = name
    make._path = PRIMITIVES[name]
    return make


def _jint(value=0):
    try:
        return int(value)
    except Exception:
        return 0


def _jfloat(value=0.0):
    try:
        return float(value)
    except Exception:
        return 0.0


class _Override:
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, fn):
        return fn


def __getattr__(name):
    if name in ("AndroidUtilities", "UserConfig", "LocaleController"):
        return phantom("org.telegram.messenger." + name)
    if name == "Locale":
        return phantom("java.util.Locale")
    raise AttributeError(name)


def install():
    sys.meta_path.insert(0, _Finder)
    java = __import__("java")
    java.jclass = jclass
    java.dynamic_proxy = dynamic_proxy
    java.static_proxy = static_proxy
    java.jarray = jarray
    java.cast = cast
    for name in ("jint", "jlong", "jshort", "jbyte"):
        setattr(java, name, _primitive(name, _jint))
    java.jchar = _primitive("jchar", str)
    java.jfloat = _primitive("jfloat", _jfloat)
    java.jdouble = _primitive("jdouble", _jfloat)
    java.jboolean = _primitive("jboolean", bool)
    java.jvoid = None
    java.Override = _Override
    java.method = _Override
    java.constructor = _Override
    java.detach = lambda *args: None
    java.set_import_enabled = lambda *args: None
    java.chaquopy = phantom("java.chaquopy")
