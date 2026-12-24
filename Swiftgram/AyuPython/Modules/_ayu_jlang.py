import _ayu
import _ayu_java
from _ayu_java import JavaObject, JavaMeta, ArrayList, HashMap, HashSet, notify, run_callable, class_of, is_phantom, java_enum, register, implements


class _TextMeta(JavaMeta):
    def __instancecheck__(cls, value):
        return isinstance(value, str)


class String(JavaObject, metaclass=_TextMeta):
    _path = "java.lang.String"
    CASE_INSENSITIVE_ORDER = None

    def __new__(cls, value="", *args):
        if isinstance(value, (bytes, bytearray)):
            encoding = next((str(item) for item in args if isinstance(item, (str, Charset))), "utf-8")
            if len(args) >= 2 and isinstance(args[0], int):
                value = bytes(value)[args[0]:args[0] + int(args[1])]
            return bytes(value).decode(encoding, "replace")
        if isinstance(value, (list, tuple)):
            if value and isinstance(value[0], int):
                return bytes([int(item) & 255 for item in value]).decode("utf-8", "replace")
            return "".join(str(item) for item in value)
        return str(value)

    @staticmethod
    def valueOf(value):
        if value is True:
            return "true"
        if value is False:
            return "false"
        return "null" if value is None else str(value)

    copyValueOf = valueOf

    @staticmethod
    def format(*args):
        values = list(args)
        if values and not isinstance(values[0], str):
            values.pop(0)
        template = str(values.pop(0)) if values else ""
        if len(values) == 1 and isinstance(values[0], (list, tuple)):
            values = list(values[0])
        return java_format(template, values)

    @staticmethod
    def join(separator, *values):
        if len(values) == 1 and not isinstance(values[0], str):
            values = list(values[0])
        return str(separator).join(str(value) for value in values)


def java_format(template, values):
    import re
    out = []
    last = 0
    index = 0
    pattern = re.compile(r"%(\d+\$)?([-#+ 0,(]*)(\d+)?(\.\d+)?([a-zA-Z%])")
    for match in pattern.finditer(template):
        out.append(template[last:match.start()])
        last = match.end()
        position, flags, width, precision, kind = match.groups()
        if kind == "%":
            out.append("%")
            continue
        if kind == "n":
            out.append("\n")
            continue
        if position:
            at = int(position[:-1]) - 1
        else:
            at = index
            index += 1
        value = values[at] if 0 <= at < len(values) else None
        comma = "," in flags
        flags = flags.replace(",", "").replace("(", "")
        if kind in ("s", "S"):
            text = String.valueOf(value)
            if precision:
                text = text[:int(precision[1:])]
            if kind == "S":
                text = text.upper()
        elif kind in ("b", "B"):
            text = "true" if value else "false"
        elif kind == "c":
            text = chr(value) if isinstance(value, int) else str(value)
        elif kind == "d":
            number = int(value or 0)
            text = ("{:,}" if comma else "{}").format(number)
            if "+" in flags and number >= 0:
                text = "+" + text
        elif kind in ("f", "e", "g", "E", "G"):
            text = ("%" + (precision or ".6") + kind) % float(value or 0)
            if comma and kind == "f":
                text = ("{:," + (precision or ".6") + "f}").format(float(value or 0))
        elif kind in ("x", "X", "o"):
            number = int(value or 0)
            if number < 0:
                number &= 0xffffffff if number >= -2147483648 else 0xffffffffffffffff
            text = ("%" + kind) % number
        else:
            text = str(value)
        if width:
            size = int(width)
            if "-" in flags:
                text = text.ljust(size)
            elif "0" in flags and kind in ("d", "f", "x", "X"):
                sign = text[:1] if text[:1] in ("-", "+") else ""
                text = sign + text[len(sign):].rjust(size - len(sign), "0")
            else:
                text = text.rjust(size)
        out.append(text)
    out.append(template[last:])
    return "".join(out)


class _IntMeta(JavaMeta):
    def __instancecheck__(cls, value):
        return isinstance(value, int) and not isinstance(value, bool)


class _FloatMeta(JavaMeta):
    def __instancecheck__(cls, value):
        return isinstance(value, float)


class _BoolMeta(JavaMeta):
    def __instancecheck__(cls, value):
        return isinstance(value, bool)


class BoxedInt(int):
    def intValue(self):
        return int(self)

    longValue = intValue
    shortValue = intValue
    byteValue = intValue

    def floatValue(self):
        return float(int(self))

    doubleValue = floatValue

    def toString(self):
        return str(int(self))

    def equals(self, other):
        return int(self) == other

    def compareTo(self, other):
        return (int(self) > int(other)) - (int(self) < int(other))

    def hashCode(self):
        return int(self) & 0x7fffffff


class BoxedFloat(float):
    def doubleValue(self):
        return float(self)

    floatValue = doubleValue

    def intValue(self):
        return int(float(self))

    longValue = intValue

    def toString(self):
        return str(float(self))

    def equals(self, other):
        return float(self) == other


def _wrap_bits(value, bits):
    value = int(value) & ((1 << bits) - 1)
    return value - (1 << bits) if value >> (bits - 1) else value


class NumberFormatException(ValueError):
    pass


def _parse_int(value, radix=10):
    try:
        return int(str(value), int(radix))
    except ValueError:
        raise NumberFormatException("For input string: \"" + str(value) + "\"")


def _integer(name, bits):
    class Boxed(JavaObject, metaclass=_IntMeta):
        _path = "java.lang." + name
        MAX_VALUE = (1 << (bits - 1)) - 1
        MIN_VALUE = -(1 << (bits - 1))
        SIZE = bits
        BYTES = bits // 8

        def __new__(cls, value=0, *args):
            return BoxedInt(_parse_int(value) if isinstance(value, str) else int(value))

        @staticmethod
        def valueOf(value, *args):
            return _parse_int(value, *args) if isinstance(value, str) else int(value)

        @staticmethod
        def toString(value=0, radix=10):
            return str(value) if int(radix) == 10 else _radix(int(value), int(radix))

        @staticmethod
        def compare(left, right):
            return (left > right) - (left < right)

        @staticmethod
        def max(left, right):
            return max(left, right)

        @staticmethod
        def min(left, right):
            return min(left, right)

        @staticmethod
        def sum(left, right):
            return _wrap_bits(left + right, bits)

        @staticmethod
        def signum(value):
            return (value > 0) - (value < 0)

        @staticmethod
        def bitCount(value):
            return bin(int(value) & ((1 << bits) - 1)).count("1")

        @staticmethod
        def hashCode(value=0):
            return _wrap_bits(value ^ (value >> 32), 32) if bits == 64 else int(value)

        @staticmethod
        def toHexString(value):
            return "%x" % (int(value) & ((1 << bits) - 1))

        @staticmethod
        def toBinaryString(value):
            return bin(int(value) & ((1 << bits) - 1))[2:]

        @staticmethod
        def parseUnsignedInt(value, *args):
            return _wrap_bits(_parse_int(value, *args), bits)
    Boxed.__name__ = name
    for prefix in ("Int", "Long", "Short", "Byte"):
        setattr(Boxed, "parse" + prefix, staticmethod(_parse_int))
    Boxed.parseUnsignedLong = Boxed.parseUnsignedInt
    Boxed.TYPE = class_of(Boxed)
    register({"java.lang." + name: Boxed})
    return Boxed


def _radix(value, radix):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    sign = "-" if value < 0 else ""
    value = abs(value)
    out = ""
    while True:
        value, rest = divmod(value, radix)
        out = digits[rest] + out
        if not value:
            return sign + out


Integer = _integer("Integer", 32)
Long = _integer("Long", 64)
Short = _integer("Short", 16)
Byte = _integer("Byte", 8)


def _parse_float(value):
    try:
        return float(str(value))
    except ValueError:
        raise NumberFormatException("For input string: \"" + str(value) + "\"")


def _floating(name, largest, smallest):
    class Boxed(JavaObject, metaclass=_FloatMeta):
        _path = "java.lang." + name
        MAX_VALUE = largest
        MIN_VALUE = smallest
        NaN = float("nan")
        POSITIVE_INFINITY = float("inf")
        NEGATIVE_INFINITY = float("-inf")

        def __new__(cls, value=0.0, *args):
            return BoxedFloat(_parse_float(value))

        valueOf = staticmethod(_parse_float)
        parseFloat = staticmethod(_parse_float)
        parseDouble = staticmethod(_parse_float)

        @staticmethod
        def toString(value=0.0):
            return str(float(value))

        @staticmethod
        def compare(left, right):
            return (left > right) - (left < right)

        @staticmethod
        def isNaN(value):
            return value != value

        @staticmethod
        def isInfinite(value):
            return value in (float("inf"), float("-inf"))

        @staticmethod
        def max(left, right):
            return max(left, right)

        @staticmethod
        def min(left, right):
            return min(left, right)

        @staticmethod
        def floatToIntBits(value):
            import struct
            return struct.unpack("<i", struct.pack("<f", float(value)))[0]

        @staticmethod
        def intBitsToFloat(value):
            import struct
            return struct.unpack("<f", struct.pack("<i", _wrap_bits(value, 32)))[0]
    Boxed.__name__ = name
    Boxed.TYPE = class_of(Boxed)
    register({"java.lang." + name: Boxed})
    return Boxed


Float = _floating("Float", 3.4028234663852886e38, 1.401298464324817e-45)
Double = _floating("Double", 1.7976931348623157e308, 5e-324)


class Boolean(JavaObject, metaclass=_BoolMeta):
    _path = "java.lang.Boolean"
    TRUE = True
    FALSE = False

    def __new__(cls, value=False, *args):
        return Boolean.valueOf(value)

    @staticmethod
    def valueOf(value):
        return value.lower() == "true" if isinstance(value, str) else bool(value)

    @staticmethod
    def parseBoolean(value):
        return str(value).lower() == "true"

    @staticmethod
    def toString(value=False):
        return "true" if value else "false"

    @staticmethod
    def compare(left, right):
        return int(bool(left)) - int(bool(right))


Boolean.TYPE = class_of(Boolean)


class Character(JavaObject):
    _path = "java.lang.Character"

    def __new__(cls, value="", *args):
        return str(value)

    @staticmethod
    def _text(value):
        return chr(value) if isinstance(value, int) else str(value)

    @staticmethod
    def isDigit(value):
        return Character._text(value).isdigit()

    @staticmethod
    def isLetter(value):
        return Character._text(value).isalpha()

    @staticmethod
    def isLetterOrDigit(value):
        return Character._text(value).isalnum()

    @staticmethod
    def isWhitespace(value):
        return Character._text(value).isspace()

    @staticmethod
    def isUpperCase(value):
        return Character._text(value).isupper()

    @staticmethod
    def isLowerCase(value):
        return Character._text(value).islower()

    @staticmethod
    def toUpperCase(value):
        return Character._text(value).upper()

    @staticmethod
    def toLowerCase(value):
        return Character._text(value).lower()

    @staticmethod
    def valueOf(value):
        return Character._text(value)

    toString = valueOf

    @staticmethod
    def getNumericValue(value):
        return int(value) if str(value).isdigit() else -1

    @staticmethod
    def charCount(value):
        return 2 if int(value) >= 65536 else 1

    @staticmethod
    def toChars(value):
        return ArrayList(list(chr(int(value))))


class Number(JavaObject, metaclass=_IntMeta):
    _path = "java.lang.Number"


class Math(JavaObject):
    _path = "java.lang.Math"
    PI = 3.141592653589793
    E = 2.718281828459045
    abs = staticmethod(abs)
    max = staticmethod(max)
    min = staticmethod(min)
    pow = staticmethod(lambda left, right: float(left) ** right)
    random = staticmethod(lambda: __import__("random").random())
    signum = staticmethod(lambda value: float((value > 0) - (value < 0)))
    toRadians = staticmethod(lambda value: value * 3.141592653589793 / 180)
    toDegrees = staticmethod(lambda value: value * 180 / 3.141592653589793)
    floorMod = staticmethod(lambda left, right: left % right)
    floorDiv = staticmethod(lambda left, right: left // right)
    addExact = staticmethod(lambda left, right: left + right)
    multiplyExact = staticmethod(lambda left, right: left * right)
    subtractExact = staticmethod(lambda left, right: left - right)
    toIntExact = staticmethod(lambda value: int(value))
    rint = staticmethod(lambda value: float(round(value)))
    cbrt = staticmethod(lambda value: (abs(value) ** (1 / 3)) * (1 if value >= 0 else -1))

    @staticmethod
    def round(value):
        import math
        return int(math.floor(value + 0.5))

    @staticmethod
    def floor(value):
        import math
        return float(math.floor(value))

    @staticmethod
    def ceil(value):
        import math
        return float(math.ceil(value))

    @staticmethod
    def clamp(value, low, high):
        return max(low, min(high, value))


def _install_math():
    import math
    for name in ("sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "exp", "log", "log10", "hypot", "sinh", "cosh", "tanh"):
        setattr(Math, name, staticmethod(getattr(math, name)))


_install_math()


class System(JavaObject):
    _path = "java.lang.System"
    _properties = {"line.separator": "\n", "file.separator": "/", "path.separator": ":", "java.io.tmpdir": "/tmp", "user.dir": "/", "os.name": "Linux", "java.vm.version": "2.1.0", "java.vm.name": "Dalvik", "http.agent": "Dalvik/2.1.0"}

    @staticmethod
    def currentTimeMillis():
        import time
        return int(time.time() * 1000)

    @staticmethod
    def nanoTime():
        import time
        return int(time.time() * 1000000000)

    @staticmethod
    def getProperty(name, default=None):
        return System._properties.get(str(name), default)

    @staticmethod
    def setProperty(name, value):
        old = System._properties.get(str(name))
        System._properties[str(name)] = value
        return old

    @staticmethod
    def getenv(name=None):
        return HashMap() if name is None else None

    @staticmethod
    def lineSeparator():
        return "\n"

    @staticmethod
    def identityHashCode(value):
        return id(value) & 0x7fffffff

    @staticmethod
    def arraycopy(source, start, target, offset, count):
        target[offset:offset + count] = list(source[start:start + count])

    @staticmethod
    def gc():
        pass

    @staticmethod
    def load(*args):
        raise UnsatisfiedLinkError("native Android libraries cannot run on iOS")

    loadLibrary = load

    @staticmethod
    def exit(code=0):
        _ayu.log("warn", "System.exit was ignored")


class StringBuilder(JavaObject):
    _path = "java.lang.StringBuilder"

    def __init__(self, value="", *args):
        self.text = "" if isinstance(value, int) else str(value)

    def append(self, value="", *args):
        value = String.valueOf(value)
        self.text += value[int(args[0]):int(args[1])] if len(args) == 2 else value
        return self

    def insert(self, index, value):
        self.text = self.text[:int(index)] + String.valueOf(value) + self.text[int(index):]
        return self

    def deleteCharAt(self, index):
        self.text = self.text[:int(index)] + self.text[int(index) + 1:]
        return self

    def delete(self, start, end):
        self.text = self.text[:int(start)] + self.text[int(end):]
        return self

    def replace(self, start, end, value):
        self.text = self.text[:int(start)] + str(value) + self.text[int(end):]
        return self

    def reverse(self):
        self.text = self.text[::-1]
        return self

    def setLength(self, size):
        self.text = self.text[:int(size)]

    def length(self):
        return len(self.text)

    def charAt(self, index):
        return self.text[int(index)]

    def indexOf(self, value, *args):
        return self.text.find(str(value), *args)

    def substring(self, start, end=None):
        return self.text[int(start):] if end is None else self.text[int(start):int(end)]

    def isEmpty(self):
        return not self.text

    def toString(self):
        return self.text

    def __len__(self):
        return len(self.text)


class Throwable(Exception):
    _path = "java.lang.Throwable"

    def getMessage(self):
        return str(self.args[0]) if self.args else None

    getLocalizedMessage = getMessage

    def getCause(self):
        return self.__cause__

    def toString(self):
        text = self.getLocalizedMessage()
        return type(self)._path + (": " + str(text) if text is not None else "")

    def printStackTrace(self, *args):
        target = args[0] if args else None
        if target is None or target is System.err or target is System.out:
            _ayu.report(self)
            return
        lines = [self.toString()] + ["\tat " + str(item) for item in self.getStackTrace()]
        cause = self.getCause()
        if cause is not None:
            lines.append("Caused by: " + (cause.toString() if isinstance(cause, Throwable) else repr(cause)))
        for line in lines:
            target.println(line)

    def getStackTrace(self):
        return ArrayList()

    def getClass(self):
        return class_of(type(self))


def thrown(path):
    base = {"java.io": IOException, "java.net": IOException, "java.nio": IOException, "javax.net": IOException, "okhttp3": IOException}.get(path.rsplit(".", 1)[0].removesuffix(".ssl"), Throwable)
    bases = (base,) if path.endswith("Error") or base is IOException else (base, RuntimeError)
    return type(path.rsplit(".", 1)[-1], bases, {"_path": path})


class UnsatisfiedLinkError(Throwable):
    _path = "java.lang.UnsatisfiedLinkError"


class Runnable(JavaObject):
    _path = "java.lang.Runnable"

    def run(self):
        pass


class Runtime(JavaObject):
    _path = "java.lang.Runtime"

    @staticmethod
    def getRuntime():
        return Runtime()

    def availableProcessors(self):
        return 6

    def maxMemory(self):
        return 536870912

    def totalMemory(self):
        return 268435456

    def freeMemory(self):
        return 134217728

    def gc(self):
        pass

    def exec(self, *args):
        raise IOException("processes cannot be started on iOS")


class Locale(JavaObject):
    _path = "java.util.Locale"
    _known = {}

    def __init__(self, language=None, country="", variant="", script=""):
        self.language = None if language is None else str(language).lower()
        self.country = None if language is None else str(country or "").upper()
        self.variant, self.script = str(variant or ""), str(script or "")

    def getLanguage(self):
        return self.language if self.language is not None else _ayu.state["language"]

    def getCountry(self):
        return self.country if self.country is not None else str(_ayu.host().get("region") or "")

    def getVariant(self):
        return self.variant

    def getScript(self):
        return self.script

    def _named(self, kind, target=None):
        key = (self.toLanguageTag(), target.toLanguageTag() if isinstance(target, Locale) else _ayu.state["language"])
        found = Locale._known.get(key)
        if found is None:
            found = _ayu.call_quiet("device.names", *key)
            found = Locale._known[key] = found if isinstance(found, dict) else {}
        return str(found.get(kind) or "")

    def getDisplayLanguage(self, target=None):
        return self._named("language", target) or self.getLanguage()

    def getDisplayCountry(self, target=None):
        return self._named("country", target) or self.getCountry()

    def getDisplayScript(self, target=None):
        return self._named("script", target) or self.script

    def getDisplayName(self, target=None):
        return self._named("name", target) or self.getLanguage()

    def toLanguageTag(self):
        return "-".join(item for item in (self.getLanguage() or "und", self.script, self.getCountry()) if item)

    def toString(self):
        country = self.getCountry()
        out = self.getLanguage() + ("_" + country if country or self.variant or self.script else "") + ("_" + self.variant if self.variant else "")
        return out + ("_#" + self.script if self.script else "")

    __str__ = toString

    def stripExtensions(self):
        return self

    def hasExtensions(self):
        return False

    def clone(self):
        return self

    def __eq__(self, other):
        return isinstance(other, Locale) and other.toString() == self.toString()

    equals = __eq__

    def __hash__(self):
        return hash(self.toString())

    hashCode = __hash__

    @staticmethod
    def getDefault(*args):
        return Locale()

    @staticmethod
    def setDefault(*args):
        pass

    @staticmethod
    def forLanguageTag(tag):
        parts = str(tag or "").replace("_", "-").split("-")
        script = next((item for item in parts[1:] if len(item) == 4 and item.isalpha()), "")
        country = next((item for item in parts[1:] if len(item) == 2 and item.isalpha() or len(item) == 3 and item.isdigit()), "")
        return Locale("" if parts[0] == "und" else parts[0], country, "", script.title())

    @staticmethod
    def getAvailableLocales():
        return ArrayList([Locale(*item) for item in (
            ("ar",), ("az",), ("be",), ("bg",), ("ca",), ("cs",), ("da",), ("de",), ("de", "DE"), ("el",), ("en",), ("en", "GB"), ("en", "US"), ("es",), ("es", "ES"), ("es", "MX"), ("et",), ("fa",), ("fi",), ("fr",), ("fr", "FR"),
            ("he",), ("hi",), ("hr",), ("hu",), ("hy",), ("id",), ("it",), ("it", "IT"), ("ja",), ("ja", "JP"), ("ka",), ("kk",), ("ko",), ("ko", "KR"), ("lt",), ("lv",), ("ms",), ("nb",), ("nl",), ("pl",), ("pl", "PL"), ("pt",), ("pt", "BR"),
            ("pt", "PT"), ("ro",), ("ru",), ("ru", "RU"), ("sk",), ("sl",), ("sr",), ("sv",), ("th",), ("tr",), ("tr", "TR"), ("uk",), ("uk", "UA"), ("uz",), ("vi",), ("zh",), ("zh", "CN"), ("zh", "TW")
        )])


class LocaleBuilder(JavaObject):
    _path = "java.util.Locale.Builder"

    def __init__(self):
        self.parts = {"language": "", "country": "", "variant": "", "script": ""}

    def _kept(self, name, value):
        self.parts[name] = str(value or "")
        return self

    def setLanguage(self, value):
        return self._kept("language", value)

    def setRegion(self, value):
        return self._kept("country", value)

    def setScript(self, value):
        return self._kept("script", value)

    def setVariant(self, value):
        return self._kept("variant", value)

    def setLanguageTag(self, value):
        return self.setLocale(Locale.forLanguageTag(value))

    def setLocale(self, value):
        self.parts = {"language": value.getLanguage(), "country": value.getCountry(), "variant": value.getVariant(), "script": value.getScript()}
        return self

    def build(self):
        return Locale(**self.parts)


Locale.Builder = LocaleBuilder
for _name, _parts in {
    "ENGLISH": ("en",), "US": ("en", "US"), "UK": ("en", "GB"), "CANADA": ("en", "CA"), "FRENCH": ("fr",), "FRANCE": ("fr", "FR"), "CANADA_FRENCH": ("fr", "CA"), "GERMAN": ("de",), "GERMANY": ("de", "DE"), "ITALIAN": ("it",),
    "ITALY": ("it", "IT"), "JAPANESE": ("ja",), "JAPAN": ("ja", "JP"), "KOREAN": ("ko",), "KOREA": ("ko", "KR"), "CHINESE": ("zh",), "CHINA": ("zh", "CN"), "PRC": ("zh", "CN"), "SIMPLIFIED_CHINESE": ("zh", "CN"),
    "TAIWAN": ("zh", "TW"), "TRADITIONAL_CHINESE": ("zh", "TW"), "ROOT": ("",)
}.items():
    setattr(Locale, _name, Locale(*_parts))


class Arrays(JavaObject):
    _path = "java.util.Arrays"

    @staticmethod
    def asList(*values):
        if len(values) == 1 and isinstance(values[0], (list, tuple)):
            return ArrayList(values[0])
        return ArrayList(values)

    @staticmethod
    def toString(values):
        return "null" if values is None else "[" + ", ".join(String.valueOf(value) for value in values) + "]"

    deepToString = toString

    @staticmethod
    def fill(values, *args):
        start, end, value = (0, len(values), args[0]) if len(args) == 1 else args
        for index in range(start, end):
            values[index] = value

    @staticmethod
    def equals(left, right):
        return list(left or []) == list(right or [])

    @staticmethod
    def copyOf(values, size):
        out = ArrayList(list(values)[:int(size)])
        while len(out) < size:
            out.append(0 if out and isinstance(out[0], int) else None)
        return bytes(out) if isinstance(values, bytes) else out

    @staticmethod
    def copyOfRange(values, start, end):
        out = values[int(start):int(end)]
        return out if isinstance(values, bytes) else ArrayList(out)

    @staticmethod
    def sort(values, *args):
        ArrayList.sort(values, *args) if isinstance(values, ArrayList) else values.sort()

    @staticmethod
    def stream(values, *args):
        return Stream(values)

    @staticmethod
    def hashCode(values):
        return hash(tuple(values)) & 0x7fffffff


class Collections(JavaObject):
    _path = "java.util.Collections"
    EMPTY_LIST = ArrayList()

    @staticmethod
    def sort(values, comparator=None):
        ArrayList.sort(values, comparator) if isinstance(values, ArrayList) else values.sort()

    @staticmethod
    def reverse(values):
        values.reverse()

    @staticmethod
    def shuffle(values, *args):
        import random
        random.shuffle(values)

    @staticmethod
    def emptyList():
        return ArrayList()

    @staticmethod
    def emptyMap():
        return HashMap()

    @staticmethod
    def emptySet():
        return HashSet()

    @staticmethod
    def singletonList(value):
        return ArrayList([value])

    @staticmethod
    def singleton(value):
        return HashSet([value])

    @staticmethod
    def singletonMap(key, value):
        return HashMap({key: value})

    @staticmethod
    def unmodifiableList(values):
        return values

    unmodifiableMap = unmodifiableList
    unmodifiableSet = unmodifiableList
    unmodifiableCollection = unmodifiableList
    synchronizedList = unmodifiableList
    synchronizedMap = unmodifiableList
    synchronizedSet = unmodifiableList

    @staticmethod
    def newSetFromMap(*args):
        return HashSet()

    @staticmethod
    def max(values, *args):
        return max(values)

    @staticmethod
    def min(values, *args):
        return min(values)

    @staticmethod
    def addAll(target, *values):
        for value in values:
            target.add(value)
        return True

    @staticmethod
    def swap(values, left, right):
        values[left], values[right] = values[right], values[left]

    @staticmethod
    def frequency(values, value):
        return list(values).count(value)

    @staticmethod
    def reverseOrder(*args):
        return lambda left, right: (left < right) - (left > right)


class Objects(JavaObject):
    _path = "java.util.Objects"

    @staticmethod
    def equals(left, right=None):
        return left == right

    @staticmethod
    def hash(*values):
        return hash(tuple(str(value) for value in values)) & 0x7fffffff

    @staticmethod
    def hashCode(value=None):
        return 0 if value is None else hash(value) & 0x7fffffff

    @staticmethod
    def requireNonNull(value, message="", *args):
        if value is None:
            raise NullPointerException(str(message))
        return value

    @staticmethod
    def requireNonNullElse(value, default):
        return default if value is None else value

    @staticmethod
    def toString(value=None, default="null"):
        return default if value is None else str(value)

    @staticmethod
    def isNull(value):
        return value is None

    @staticmethod
    def nonNull(value):
        return value is not None


class Optional(JavaObject):
    _path = "java.util.Optional"

    def __init__(self, value=None):
        self.value = value

    @staticmethod
    def of(value):
        return Optional(value)

    ofNullable = of

    @staticmethod
    def empty():
        return Optional()

    def isPresent(self):
        return self.value is not None

    def isEmpty(self):
        return self.value is None

    def get(self):
        if self.value is None:
            raise NoSuchElementException("No value present")
        return self.value

    def orElse(self, default):
        return default if self.value is None else self.value

    def _ask(self, target, method, *args):
        found = getattr(target, method, None)
        return found(*args) if found is not None and not is_phantom(found) else target(*args)

    def orElseGet(self, supplier):
        return self._ask(supplier, "get") if self.value is None else self.value

    def orElseThrow(self, supplier=None):
        if self.value is None:
            raise NoSuchElementException("No value present") if supplier is None else self._ask(supplier, "get")
        return self.value

    def map(self, change):
        return self if self.value is None else type(self)(self._ask(change, "apply", self.value))

    def flatMap(self, change):
        return self if self.value is None else self._ask(change, "apply", self.value)

    def filter(self, test):
        return self if self.value is None or self._ask(test, "test", self.value) else type(self)()

    def ifPresent(self, consumer):
        if self.value is not None:
            notify(consumer, "accept", self.value)

    def ifPresentOrElse(self, consumer, other):
        self.ifPresent(consumer) if self.value is not None else run_callable(other)

    def toString(self):
        return "Optional.empty" if self.value is None else "Optional[" + str(self.value) + "]"

    def __eq__(self, other):
        return isinstance(other, Optional) and other.value == self.value

    def __hash__(self):
        return hash(self.value)


class UUID(JavaObject):
    _path = "java.util.UUID"

    def __init__(self, high=0, low=0):
        import uuid
        self.value = high if isinstance(high, uuid.UUID) else uuid.UUID(int=((int(high) & 0xffffffffffffffff) << 64) | (int(low) & 0xffffffffffffffff))

    @staticmethod
    def randomUUID():
        import random
        import uuid
        return UUID(uuid.UUID(int=random.getrandbits(128), version=4))

    @staticmethod
    def fromString(text):
        import uuid
        return UUID(uuid.UUID(str(text)))

    @staticmethod
    def nameUUIDFromBytes(data):
        import hashlib
        import uuid
        return UUID(uuid.UUID(bytes=hashlib.md5(bytes(data)).digest(), version=3))

    def getMostSignificantBits(self):
        return _wrap_bits(self.value.int >> 64, 64)

    def getLeastSignificantBits(self):
        return _wrap_bits(self.value.int, 64)

    def toString(self):
        return str(self.value)

    def __eq__(self, other):
        return isinstance(other, UUID) and other.value == self.value

    def __hash__(self):
        return hash(self.value)


class Random(JavaObject):
    _path = "java.util.Random"

    def __init__(self, seed=None):
        import random
        self.random = random.Random(seed)

    def nextInt(self, *args):
        if len(args) == 2:
            return self.random.randrange(int(args[0]), int(args[1]))
        if args:
            return self.random.randrange(int(args[0]))
        return _wrap_bits(self.random.getrandbits(32), 32)

    def nextLong(self, *args):
        return _wrap_bits(self.random.getrandbits(64), 64)

    def nextBoolean(self):
        return self.random.random() < 0.5

    def nextFloat(self):
        return self.random.random()

    nextDouble = nextFloat

    def nextGaussian(self):
        return self.random.gauss(0, 1)

    def nextBytes(self, target):
        for index in range(len(target)):
            target[index] = self.random.getrandbits(8)

    def setSeed(self, seed):
        self.random.seed(seed)


class SecureRandom(Random):
    _path = "java.security.SecureRandom"

    @staticmethod
    def getInstanceStrong(*args):
        return SecureRandom()


class Date(JavaObject):
    _path = "java.util.Date"

    def __init__(self, milliseconds=None, *args):
        if args:
            import datetime
            values = [int(milliseconds) + 1900, int(args[0]) + 1] + [int(item) for item in args[1:]]
            self.milliseconds = int(datetime.datetime(*values).timestamp() * 1000)
        else:
            self.milliseconds = System.currentTimeMillis() if milliseconds is None else int(milliseconds)

    def getTime(self):
        return self.milliseconds

    def setTime(self, value):
        self.milliseconds = int(value)

    def before(self, other):
        return self.milliseconds < other.getTime()

    def after(self, other):
        return self.milliseconds > other.getTime()

    def compareTo(self, other):
        return (self.milliseconds > other.getTime()) - (self.milliseconds < other.getTime())

    def __eq__(self, other):
        return isinstance(other, Date) and other.milliseconds == self.milliseconds

    def __lt__(self, other):
        return self.milliseconds < other.getTime()

    def __hash__(self):
        return hash(self.milliseconds)

    def equals(self, other):
        return self == other

    def hashCode(self):
        return hash(self.milliseconds) & 0x7fffffff

    def clone(self):
        return Date(self.milliseconds)

    def _local(self):
        import datetime
        return datetime.datetime.fromtimestamp(self.milliseconds / 1000)

    def getYear(self):
        return self._local().year - 1900

    def getMonth(self):
        return self._local().month - 1

    def getDate(self):
        return self._local().day

    def getDay(self):
        return self._local().isoweekday() % 7

    def getHours(self):
        return self._local().hour

    def getMinutes(self):
        return self._local().minute

    def getSeconds(self):
        return self._local().second

    def toInstant(self):
        return _ayu_java.phantom("java.time.Instant").ofEpochMilli(self.milliseconds)

    def toString(self):
        return date_text("EEE MMM dd HH:mm:ss zzz yyyy", self._local(), "en")


setattr(Date, "from", staticmethod(lambda instant: Date(instant.toEpochMilli())))


class Calendar(JavaObject):
    _path = "java.util.Calendar"
    ERA, YEAR, MONTH, WEEK_OF_YEAR, WEEK_OF_MONTH, DATE, DAY_OF_YEAR, DAY_OF_WEEK, DAY_OF_WEEK_IN_MONTH = range(9)
    AM_PM, HOUR, HOUR_OF_DAY, MINUTE, SECOND, MILLISECOND, ZONE_OFFSET, DST_OFFSET = range(9, 17)
    DAY_OF_MONTH = 5
    AM, PM = 0, 1
    ALL_STYLES, SHORT, LONG = 0, 1, 2
    SUNDAY, MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY = 1, 2, 3, 4, 5, 6, 7
    JANUARY, FEBRUARY, MARCH, APRIL, MAY, JUNE, JULY, AUGUST, SEPTEMBER, OCTOBER, NOVEMBER, DECEMBER = range(12)

    def __init__(self, *args):
        import datetime
        self.zone = next((item for item in args if isinstance(item, TimeZone)), None)
        self.first = 1 if _ayu.state["language"] == "en" else 2
        self.value = datetime.datetime.now(self._info())
        numbers = [item for item in args if isinstance(item, int)]
        if len(numbers) >= 3:
            self.set(*numbers)

    def _info(self):
        return None if self.zone is None else self.zone.zone

    @staticmethod
    def getInstance(*args):
        return Calendar(*args)

    def getTimeInMillis(self):
        return round(self.value.timestamp() * 1000)

    def setTimeInMillis(self, value):
        import datetime
        self.value = datetime.datetime.fromtimestamp(int(value) / 1000, self._info())

    def getTime(self):
        return Date(self.getTimeInMillis())

    def setTime(self, date):
        self.setTimeInMillis(date.getTime())

    def get(self, field):
        value = self.value
        if field in (15, 16):
            aware = value if value.tzinfo is not None else value.astimezone()
            saving = int((aware.dst().total_seconds() if aware.dst() is not None else 0) * 1000)
            return saving if field == 16 else int(aware.utcoffset().total_seconds() * 1000) - saving
        if field == 4:
            return (value.day + (value.replace(day=1).isoweekday() % 7 + 1 - self.first) % 7 - 1) // 7 + 1
        return {0: 1, 1: value.year, 2: value.month - 1, 3: value.isocalendar()[1], 5: value.day, 6: value.timetuple().tm_yday, 7: value.isoweekday() % 7 + 1, 8: (value.day - 1) // 7 + 1, 9: int(value.hour >= 12), 10: value.hour % 12, 11: value.hour, 12: value.minute, 13: value.second, 14: value.microsecond // 1000}.get(field, 0)

    def set(self, *args):
        import datetime
        if len(args) == 2:
            field, value = int(args[0]), int(args[1])
            if field == 7:
                self.value += datetime.timedelta(days=(value - self.first) % 7 - (self.get(7) - self.first) % 7)
            elif field in (1, 2):
                self.add(field, value - self.get(field))
            else:
                self._shift(field, value - self.get(field))
        else:
            values = [int(item) for item in args]
            year, month = divmod(values[0] * 12 + values[1], 12)
            rest = values[3:] + [self.value.hour, self.value.minute, self.value.second][len(values) - 3:]
            self.value = datetime.datetime(year, month + 1, 1, 0, 0, 0, self.value.microsecond, self._info()) + datetime.timedelta(days=values[2] - 1, hours=rest[0], minutes=rest[1], seconds=rest[2])

    def _shift(self, field, amount):
        import datetime
        unit = {3: 604800, 4: 604800, 5: 86400, 6: 86400, 7: 86400, 8: 604800, 9: 43200, 10: 3600, 11: 3600, 12: 60, 13: 1, 14: 0.001}.get(field, 0)
        self.value += datetime.timedelta(seconds=unit * int(amount))

    def add(self, field, amount):
        import calendar
        import datetime
        field, amount = int(field), int(amount)
        if field in (1, 2):
            months = self.value.year * 12 + self.value.month - 1 + amount * (12 if field == 1 else 1)
            year, month = divmod(months, 12)
            day = min(self.value.day, calendar.monthrange(year, month + 1)[1])
            self.value = self.value.replace(year=year, month=month + 1, day=day)
        elif field in (3, 4, 5, 6, 7, 8):
            self._shift(field, amount)
        else:
            unit = {9: 43200000, 10: 3600000, 11: 3600000, 12: 60000, 13: 1000, 14: 1}.get(field, 0)
            self.setTimeInMillis(self.getTimeInMillis() + unit * amount)

    def roll(self, field, amount):
        amount = (1 if amount else -1) if isinstance(amount, bool) else int(amount)
        low, high = self.getActualMinimum(field), self.getActualMaximum(field)
        self.set(field, low + (self.get(field) + amount - low) % (high - low + 1))

    def clear(self, field=None):
        import datetime
        if field is None:
            self.value = datetime.datetime(1970, 1, 1, tzinfo=self._info())
        else:
            self.set(field, self.getActualMinimum(field))

    def isSet(self, field):
        return True

    def before(self, other):
        return self.getTimeInMillis() < other.getTimeInMillis()

    def after(self, other):
        return self.getTimeInMillis() > other.getTimeInMillis()

    def compareTo(self, other):
        return self.after(other) - self.before(other)

    def equals(self, other):
        return isinstance(other, Calendar) and self.getTimeInMillis() == other.getTimeInMillis()

    def getActualMinimum(self, field):
        return 1 if field in (1, 3, 4, 5, 6, 7, 8) else 0

    getMinimum = getActualMinimum

    def getActualMaximum(self, field):
        import calendar
        import datetime
        year = self.value.year
        return {1: 9999, 2: 11, 3: datetime.date(year, 12, 28).isocalendar()[1], 4: 6, 5: calendar.monthrange(year, self.value.month)[1], 6: 366 if calendar.isleap(year) else 365, 7: 7, 8: 5, 9: 1, 10: 11, 11: 23, 12: 59, 13: 59, 14: 999}.get(field, 0)

    getMaximum = getActualMaximum

    def getFirstDayOfWeek(self):
        return self.first

    def setFirstDayOfWeek(self, value):
        self.first = int(value)

    def getDisplayName(self, field, style=2, locale=None):
        count = 4 if int(style) & 2 else 3
        letter = {2: "L" if int(style) & 32768 else "M", 7: "E", 9: "a", 0: "G"}.get(field)
        return None if letter is None else date_text(letter * count, self.value, locale.getLanguage() if locale is not None else None)

    def setLenient(self, *args):
        pass

    def getTimeZone(self):
        return self.zone or TimeZone.getDefault()

    def setTimeZone(self, zone):
        stamp = self.getTimeInMillis()
        self.zone = zone
        self.setTimeInMillis(stamp)

    def toInstant(self):
        return self.getTime().toInstant()

    def clone(self):
        other = Calendar(*([self.zone] if self.zone is not None else []))
        other.value = self.value
        other.first = self.first
        return other


class TimeZone(JavaObject):
    _path = "java.util.TimeZone"
    SHORT, LONG = 0, 1

    def __init__(self, name="GMT"):
        import datetime
        self.name = str(name)
        self.zone = zone_of(self.name)
        if self.zone is None:
            self.name = "GMT"
            self.zone = datetime.timezone.utc

    @staticmethod
    def getDefault():
        import time
        return TimeZone(_ayu.host().get("zone") or (time.strftime("%z") or "GMT"))

    @staticmethod
    def getTimeZone(name):
        return TimeZone(name.getId() if implements(name, "getId") else str(name))

    @staticmethod
    def getAvailableIDs(*args):
        import zoneinfo
        return ArrayList(sorted(zoneinfo.available_timezones()))

    def getID(self):
        return self.name

    def _at(self, milliseconds=None):
        import datetime
        return datetime.datetime.now(self.zone) if milliseconds is None else datetime.datetime.fromtimestamp(int(milliseconds) / 1000, self.zone)

    def getDisplayName(self, *args):
        return date_text("z", self._at())

    def getDSTSavings(self):
        return 3600000 if self.useDaylightTime() else 0

    def useDaylightTime(self):
        import datetime
        year = datetime.datetime.now().year
        return len({datetime.datetime(year, month, 1, tzinfo=self.zone).utcoffset() for month in range(1, 13)}) > 1

    def inDaylightTime(self, date):
        return bool(self._at(date.getTime()).dst())

    def getRawOffset(self):
        moment = self._at()
        return int((moment.utcoffset().total_seconds() - (moment.dst().total_seconds() if moment.dst() else 0)) * 1000)

    def getOffset(self, *args):
        return int(self._at(args[0] if len(args) == 1 else None).utcoffset().total_seconds() * 1000)

    def toZoneId(self):
        return _ayu_java.phantom("java.time.ZoneId").of(self.name)

    def toString(self):
        return self.name


class StringTokenizer(JavaObject):
    _path = "java.util.StringTokenizer"

    def __init__(self, text, delimiters=" \t\n\r\f", *args):
        out = []
        current = ""
        for char in str(text):
            if char in delimiters:
                if current:
                    out.append(current)
                current = ""
            else:
                current += char
        if current:
            out.append(current)
        self.tokens = out

    def hasMoreTokens(self):
        return bool(self.tokens)

    hasMoreElements = hasMoreTokens

    def nextToken(self, *args):
        return self.tokens.pop(0)

    def countTokens(self):
        return len(self.tokens)


class Stream(JavaObject):
    _path = "java.util.stream.Stream"

    def __init__(self, values=()):
        self.values = list(values)

    @staticmethod
    def of(*values):
        return Stream(values)

    @staticmethod
    def range(start, end):
        return Stream(range(int(start), int(end)))

    def __iter__(self):
        return iter(self.values)

    def filter(self, fn):
        return Stream([value for value in self.values if notify(fn, "test", value)])

    def map(self, fn):
        return Stream([notify(fn, "apply", value) for value in self.values])

    mapToObj = map
    mapToInt = map
    mapToLong = map
    mapToDouble = map

    def boxed(self):
        return self

    def flatMap(self, fn):
        return Stream([item for value in self.values for item in notify(fn, "apply", value)])

    def forEach(self, fn):
        for value in self.values:
            notify(fn, "accept", value)

    def collect(self, collector=None, *args):
        return collector(self.values) if callable(collector) and not is_phantom(collector) else ArrayList(self.values)

    def toList(self):
        return ArrayList(self.values)

    def toArray(self, *args):
        return ArrayList(self.values)

    def sorted(self, comparator=None):
        out = ArrayList(self.values)
        out.sort(comparator)
        return Stream(out)

    def distinct(self):
        out = []
        for value in self.values:
            if value not in out:
                out.append(value)
        return Stream(out)

    def limit(self, count):
        return Stream(self.values[:int(count)])

    def skip(self, count):
        return Stream(self.values[int(count):])

    def count(self):
        return len(self.values)

    def sum(self):
        return sum(self.values)

    def anyMatch(self, fn):
        return any(notify(fn, "test", value) for value in self.values)

    def allMatch(self, fn):
        return all(notify(fn, "test", value) for value in self.values)

    def noneMatch(self, fn):
        return not self.anyMatch(fn)

    def findFirst(self):
        return Optional(self.values[0] if self.values else None)

    findAny = findFirst

    def max(self, *args):
        return Optional(max(self.values) if self.values else None)

    def min(self, *args):
        return Optional(min(self.values) if self.values else None)

    def reduce(self, start, fn):
        for value in self.values:
            start = notify(fn, "apply", start, value)
        return start


class Collectors(JavaObject):
    _path = "java.util.stream.Collectors"

    @staticmethod
    def toList():
        return lambda values: ArrayList(values)

    @staticmethod
    def toSet():
        return lambda values: HashSet(values)

    @staticmethod
    def joining(separator="", prefix="", suffix=""):
        return lambda values: prefix + separator.join(str(value) for value in values) + suffix


class Pattern(JavaObject):
    _path = "java.util.regex.Pattern"
    UNIX_LINES, CASE_INSENSITIVE, COMMENTS, MULTILINE, LITERAL, DOTALL, UNICODE_CASE = 1, 2, 4, 8, 16, 32, 64

    def __init__(self, source, flags=0):
        import re
        self.source = str(source)
        value = 0
        if flags & 2:
            value |= re.IGNORECASE
        if flags & 8:
            value |= re.MULTILINE
        if flags & 32:
            value |= re.DOTALL
        text = re.escape(self.source) if flags & 16 else _java_regex(self.source)
        self.regex = re.compile(text, value)

    @staticmethod
    def compile(source, flags=0):
        return Pattern(source, int(flags or 0))

    @staticmethod
    def quote(text):
        import re
        return re.escape(str(text))

    @staticmethod
    def matches(source, text):
        return Pattern(source).matcher(text).matches()

    def matcher(self, text):
        return Matcher(self, str(text))

    def pattern(self):
        return self.source

    toString = pattern

    def split(self, text, *args):
        return ArrayList(self.regex.split(str(text)))


def _java_regex(source):
    return source.replace("(?<", "(?P<").replace("(?P<=", "(?<=").replace("(?P<!", "(?<!").replace("\\p{L}", "a-zA-Z\u00c0-\u024f\u0400-\u04ff" if "[" in source else "[a-zA-Z\u00c0-\u024f\u0400-\u04ff]").replace("\\h", "[ \\t]").replace("\\z", "\\Z")


class Matcher(JavaObject):
    _path = "java.util.regex.Matcher"

    def __init__(self, pattern, text):
        self.owner = pattern
        self.text = text
        self.position = 0
        self.match = None

    def find(self, *args):
        if args:
            self.position = int(args[0])
        if self.position > len(self.text):
            self.match = None
            return False
        self.match = self.owner.regex.search(self.text, self.position)
        if self.match is None:
            return False
        self.position = self.match.end() + (1 if self.match.end() == self.match.start() else 0)
        return True

    def matches(self):
        self.match = self.owner.regex.fullmatch(self.text)
        return self.match is not None

    def lookingAt(self):
        self.match = self.owner.regex.match(self.text)
        return self.match is not None

    def group(self, *args):
        if self.match is None:
            raise IllegalStateException("No match found")
        return self.match.group(*args)

    def groupCount(self):
        return self.owner.regex.groups

    def start(self, *args):
        return self.match.start(*args)

    def end(self, *args):
        return self.match.end(*args)

    def reset(self, *args):
        self.position = 0
        if args:
            self.text = str(args[0])
        return self

    def _replacement(self, value):
        import re
        return re.sub(r"\$(\d+)", r"\\g<\1>", str(value))

    def replaceAll(self, value):
        return self.owner.regex.sub(self._replacement(value), self.text)

    def replaceFirst(self, value):
        return self.owner.regex.sub(self._replacement(value), self.text, count=1)


class Charset(JavaObject):
    _path = "java.nio.charset.Charset"

    def __init__(self, name="utf-8"):
        self.title = str(name)

    @staticmethod
    def forName(name):
        return Charset(name)

    @staticmethod
    def defaultCharset():
        return Charset()

    def name(self):
        return self.title.upper()

    def toString(self):
        return self.title


class StandardCharsets(JavaObject):
    _path = "java.nio.charset.StandardCharsets"
    UTF_8 = Charset("utf-8")
    UTF_16 = Charset("utf-16")
    US_ASCII = Charset("ascii")
    ISO_8859_1 = Charset("latin-1")


class ByteBuffer(JavaObject):
    _path = "java.nio.ByteBuffer"
    _KINDS = {"Int": "i", "Long": "q", "Short": "h", "Float": "f", "Double": "d", "Char": "H"}

    def __init__(self, data=b"", *args):
        self.data = data if isinstance(data, bytearray) else bytearray(data)
        self.at = 0
        self.stop = len(self.data)
        self.kept = 0
        self.little = False

    @staticmethod
    def allocate(size):
        return ByteBuffer(bytearray(int(size)))

    allocateDirect = allocate

    @staticmethod
    def wrap(data, offset=0, count=None):
        out = ByteBuffer(bytes([int(value) & 255 for value in data]) if isinstance(data, list) else data)
        out.at = int(offset)
        out.stop = len(out.data) if count is None else out.at + int(count)
        return out

    def order(self, value=None):
        if value is None:
            return ByteOrder.LITTLE_ENDIAN if self.little else ByteOrder.BIG_ENDIAN
        self.little = getattr(value, "_name", "") == "LITTLE_ENDIAN"
        return self

    def _step(self, size, writes=False):
        if self.at + size > self.stop:
            raise _ayu_java.phantom("java.nio.BufferOverflowException" if writes else "java.nio.BufferUnderflowException")()
        self.at += size
        return self.at - size

    def _place(self, index, size):
        if not 0 <= int(index) <= self.stop - size:
            raise IndexOutOfBoundsException("index=" + str(index))
        return int(index)

    def _rest(self):
        data = bytes(self.data[self.at:self.stop])
        self.at = self.stop
        return data

    def _number(self, kind, place):
        import struct
        value = struct.unpack_from(("<" if self.little else ">") + kind, self.data, place)[0]
        return chr(value) if kind == "H" else value

    def _save(self, kind, place, value):
        import struct
        if kind == "H":
            value = ord(value) if isinstance(value, str) else int(value) & 65535
        elif kind in "iqh":
            value = _wrap_bits(value, struct.calcsize(kind) * 8)
        struct.pack_into(("<" if self.little else ">") + kind, self.data, place, value)
        return self

    def put(self, value, *args):
        if isinstance(value, ByteBuffer):
            value = value._rest()
        elif isinstance(value, int):
            if args:
                self.data[self._place(value, 1)] = int(args[0]) & 255
            else:
                self.data[self._step(1, True)] = value & 255
            return self
        data = bytes([int(item) & 255 for item in value]) if isinstance(value, list) else bytes(value)
        if args:
            data = data[int(args[0]):int(args[0]) + int(args[1])] if len(args) > 1 else data[int(args[0]):]
        start = self._step(len(data), True)
        self.data[start:start + len(data)] = data
        return self

    def get(self, target=None, offset=0, count=None):
        if target is None or isinstance(target, int):
            value = self.data[self._step(1) if target is None else self._place(target, 1)]
            return value - 256 if value > 127 else value
        count = len(target) - int(offset) if count is None else int(count)
        start = self._step(count)
        if isinstance(target, bytearray):
            target[offset:offset + count] = self.data[start:start + count]
        else:
            target[offset:offset + count] = [value - 256 if value > 127 else value for value in self.data[start:start + count]]
        return self

    def array(self):
        return bytes(self.data)

    def hasArray(self):
        return True

    def arrayOffset(self):
        return 0

    def isDirect(self):
        return False

    isReadOnly = isDirect

    def flip(self):
        self.stop, self.at = self.at, 0
        return self

    def rewind(self):
        self.at = 0
        return self

    def clear(self):
        self.at, self.stop = 0, len(self.data)
        return self

    def compact(self):
        rest = self.data[self.at:self.stop]
        self.data[:len(rest)] = rest
        self.at, self.stop = len(rest), len(self.data)
        return self

    def mark(self):
        self.kept = self.at
        return self

    def reset(self):
        self.at = self.kept
        return self

    def position(self, *args):
        if args:
            self.at = int(args[0])
            return self
        return self.at

    def limit(self, *args):
        if args:
            self.stop = int(args[0])
            self.at = min(self.at, self.stop)
            return self
        return self.stop

    def remaining(self):
        return self.stop - self.at

    def hasRemaining(self):
        return self.at < self.stop

    def capacity(self):
        return len(self.data)

    def slice(self):
        out = ByteBuffer(bytes(self.data[self.at:self.stop]))
        return out

    def duplicate(self):
        out = ByteBuffer(self.data)
        out.at, out.stop, out.kept = self.at, self.stop, self.kept
        return out

    asReadOnlyBuffer = duplicate

    def _typed(self, name):
        import struct
        kind = self._KINDS[name]
        size = struct.calcsize(kind)
        return _ayu_java.phantom("java.nio." + name + "Buffer")([self._number(kind, place) for place in range(self.at, self.stop - size + 1, size)])

    def __eq__(self, other):
        return isinstance(other, ByteBuffer) and self.data[self.at:self.stop] == other.data[other.at:other.stop]

    def __hash__(self):
        return hash(bytes(self.data[self.at:self.stop]))


def _install_buffer():
    import struct

    def install(name, kind):
        size = struct.calcsize(kind)

        def read(self, index=None):
            return self._number(kind, self._step(size) if index is None else self._place(index, size))

        def write(self, first, *second):
            if second:
                return self._save(kind, self._place(first, size), second[0])
            return self._save(kind, self._step(size, True), first)
        setattr(ByteBuffer, "get" + name, read)
        setattr(ByteBuffer, "put" + name, write)
        setattr(ByteBuffer, "as" + name + "Buffer", lambda self: self._typed(name))
    for name, kind in ByteBuffer._KINDS.items():
        install(name, kind)


_install_buffer()


ByteOrder = java_enum("java.nio.ByteOrder", ("BIG_ENDIAN", "LITTLE_ENDIAN"))
ByteOrder.nativeOrder = staticmethod(lambda: ByteOrder.LITTLE_ENDIAN)


class IOException(Throwable, OSError):
    _path = "java.io.IOException"


class FileNotFound(IOException, FileNotFoundError):
    _path = "java.io.FileNotFoundException"


class File(JavaObject):
    _path = "java.io.File"
    separator = "/"
    separatorChar = "/"
    pathSeparator = ":"

    def __init__(self, parent="", child=None):
        base = "" if parent is None else str(parent)
        self.path = base if child is None else (base.rstrip("/") + "/" + str(child).lstrip("/") if base else str(child))

    def __fspath__(self):
        return self.path

    def __eq__(self, other):
        return isinstance(other, File) and other.path == self.path

    def __hash__(self):
        return hash(self.path)

    def _fs(self):
        import _ayu_fs
        return _ayu_fs

    def getPath(self):
        return self.path

    getAbsolutePath = getPath
    getCanonicalPath = getPath
    toString = getPath

    def getAbsoluteFile(self):
        return self

    getCanonicalFile = getAbsoluteFile

    def getName(self):
        return self.path.rstrip("/").rsplit("/", 1)[-1]

    def getParent(self):
        head = self.path.rstrip("/").rsplit("/", 1)
        return head[0] or "/" if len(head) == 2 else None

    def getParentFile(self):
        parent = self.getParent()
        return None if parent is None else File(parent)

    def exists(self):
        return self._fs().exists(self.path)

    def isFile(self):
        return self._fs().isfile(self.path)

    def isDirectory(self):
        return self._fs().isdir(self.path)

    def _stat(self):
        import os
        try:
            return os.stat(self.path)
        except OSError:
            return None

    def length(self):
        found = self._stat()
        return found.st_size if found is not None else 0

    def lastModified(self):
        found = self._stat()
        return int(found.st_mtime * 1000) if found is not None else 0

    def setLastModified(self, value):
        import os
        try:
            os.utime(self.path, (float(value) / 1000, float(value) / 1000))
            return True
        except OSError:
            return False

    def canRead(self):
        return self.exists()

    canWrite = canRead

    def canExecute(self):
        return False

    def isHidden(self):
        return self.getName().startswith(".")

    def isAbsolute(self):
        return self.path.startswith("/")

    def delete(self):
        import os
        try:
            os.rmdir(self.path) if self.isDirectory() else os.remove(self.path)
            return True
        except OSError:
            return False

    def deleteOnExit(self):
        pass

    def mkdir(self):
        if self.exists():
            return False
        self._fs().makedirs(self.path)
        return True

    mkdirs = mkdir

    def createNewFile(self):
        if self.exists():
            return False
        self._fs().write_bytes(self.path, b"")
        return True

    def renameTo(self, target):
        import os
        try:
            os.replace(self.path, str(target))
            return True
        except OSError:
            return False

    def list(self, *args):
        return ArrayList(self._fs().listdir(self.path)) if self.isDirectory() else None

    def listFiles(self, selector=None):
        names = self.list()
        if names is None:
            return None
        out = ArrayList([File(self.path, name) for name in names])
        if selector is not None:
            out = ArrayList([item for item in out if notify(selector, "accept", *((File(self.path), item.getName()) if implements(selector, "accept") and _arity(selector.accept) == 2 else (item,)))])
        return out

    def compareTo(self, other):
        return (self.path > other.path) - (self.path < other.path)

    def toURI(self):
        return URI("file://" + self.path)

    def toPath(self):
        return _ayu_java.phantom("java.nio.file.Paths").get(self.path)

    @staticmethod
    def createTempFile(prefix, suffix=None, directory=None):
        import random
        base = str(directory) if directory is not None else "/tmp"
        return File(base, str(prefix) + str(random.getrandbits(48)) + (suffix or ".tmp"))


def _arity(fn):
    code = getattr(getattr(fn, "__func__", fn), "__code__", None)
    return 1 if code is None else code.co_argcount - (1 if getattr(fn, "__self__", None) is not None else 0)


class FileDescriptor(JavaObject):
    _path = "java.io.FileDescriptor"

    def __init__(self, path=""):
        self._origin = str(path)

    def valid(self):
        return bool(self._origin)

    def sync(self):
        pass

    def __str__(self):
        return self._origin


class InputStream(JavaObject):
    _path = "java.io.InputStream"
    _origin = ""

    def __init__(self, source=b"", *args):
        if isinstance(source, (str, File, FileDescriptor)):
            self._origin = str(source)
        else:
            self._origin = getattr(source, "_origin", "") or ""
        self.data = _source_bytes(source)
        self.at = 0

    def getFD(self):
        return FileDescriptor(self._origin)

    def available(self):
        return len(self.data) - self.at

    def read(self, target=None, offset=0, count=None):
        if target is None:
            if self.at >= len(self.data):
                return -1
            self.at += 1
            return self.data[self.at - 1]
        size = min(len(target) - offset if count is None else int(count), len(self.data) - self.at)
        if size <= 0:
            return -1
        for index in range(size):
            target[offset + index] = self.data[self.at + index]
        self.at += size
        return size

    def readAllBytes(self):
        out = self.data[self.at:]
        self.at = len(self.data)
        return out

    def readNBytes(self, count):
        out = self.data[self.at:self.at + int(count)]
        self.at += len(out)
        return out

    def readFully(self, target, *args):
        self.read(target)

    def skip(self, count):
        self.at = min(len(self.data), self.at + int(count))
        return count

    def reset(self):
        self.at = 0

    def mark(self, *args):
        pass

    def markSupported(self):
        return True

    def transferTo(self, target):
        data = self.readAllBytes()
        target.write(data)
        return len(data)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _source_bytes(source):
    if isinstance(source, InputStream):
        return source.readAllBytes()
    if isinstance(source, (bytes, bytearray)):
        return bytes(source)
    if isinstance(source, list):
        return bytes([int(value) & 255 for value in source])
    if source is None or is_phantom(source):
        return b""
    if isinstance(source, (File, str, FileDescriptor)):
        import _ayu_fs
        try:
            return _ayu_fs.read_bytes(str(source))
        except FileNotFoundError:
            raise FileNotFound(str(source))
    return b""


class GZIPInputStream(InputStream):
    _path = "java.util.zip.GZIPInputStream"

    def __init__(self, source=b"", *args):
        import gzip
        super().__init__(gzip.decompress(_source_bytes(source)))


class OutputStream(JavaObject):
    _path = "java.io.OutputStream"

    def __init__(self, target=None, *args):
        self.target = target if not isinstance(target, int) else None
        self.data = bytearray()

    def write(self, value, offset=0, count=None):
        if isinstance(value, int):
            self.data.append(value & 255)
            return
        if isinstance(value, str):
            value = value.encode("utf-8")
        chunk = bytes([int(item) & 255 for item in value]) if isinstance(value, list) else bytes(value)
        self.data.extend(chunk[offset:] if count is None else chunk[offset:offset + int(count)])

    def flush(self):
        if isinstance(self.target, OutputStream):
            self.target.write(bytes(self.data))
            self.data = bytearray()
            self.target.flush()

    def close(self):
        if isinstance(self.target, OutputStream):
            self.flush()
            self.target.close()

    def toByteArray(self):
        return bytes(self.data)

    def size(self):
        return len(self.data)

    def reset(self):
        self.data = bytearray()

    def toString(self, *args):
        return bytes(self.data).decode("utf-8", "replace")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class FileOutputStream(OutputStream):
    _path = "java.io.FileOutputStream"

    def __init__(self, target, append=False):
        super().__init__(None)
        self.path = self._origin = str(target)
        import _ayu_fs
        if append and _ayu_fs.exists(self.path):
            self.data = bytearray(_ayu_fs.read_bytes(self.path))
        self.saved = False

    def getFD(self):
        return FileDescriptor(self.path)

    def flush(self):
        import _ayu_fs
        _ayu_fs.write_bytes(self.path, bytes(self.data))
        self.saved = True

    def close(self):
        self.flush()


class PrintStream(OutputStream):
    _path = "java.io.PrintStream"

    def __init__(self, target=None, *args):
        super().__init__(FileOutputStream(target) if isinstance(target, (str, File)) else target)
        self.level = None

    def write(self, value, offset=0, count=None):
        super().write(value, offset, count)
        if self.level is None:
            if isinstance(self.target, OutputStream):
                self.target.write(bytes(self.data))
                self.data = bytearray()
            return
        *lines, rest = bytes(self.data).split(b"\n")
        self.data = bytearray(rest)
        for line in lines:
            _ayu.log(self.level, line.decode("utf-8", "replace"))

    def print(self, value=""):
        self.write(String.valueOf(value))

    def println(self, value=""):
        self.write(String.valueOf(value) + "\n")

    def printf(self, template, *args):
        self.write(String.format(template, *args))
        return self

    format = printf

    def append(self, value, *args):
        value = String.valueOf(value)
        self.write(value[int(args[0]):int(args[1])] if len(args) == 2 else value)
        return self

    def flush(self):
        if self.level is not None and self.data:
            self.write("\n")
        elif isinstance(self.target, OutputStream):
            self.target.flush()

    def close(self):
        self.flush()
        if isinstance(self.target, OutputStream):
            self.target.close()

    def checkError(self):
        return False


def _console(level):
    out = PrintStream()
    out.level = level
    return out


System.out = _console("info")
System.err = _console("warn")
System.setOut = System.setErr = System.setIn = staticmethod(lambda *args: None)
setattr(System, "in", InputStream(b""))


class Reader(JavaObject):
    _path = "java.io.Reader"
    _live = None

    def __init__(self, source=None, *args):
        if isinstance(source, Reader):
            self.text = source.text[source.at:]
            self._live = source._live
        elif isinstance(source, str) and type(self) is StringReader:
            self.text = source
        elif getattr(type(source), "_live", False):
            import codecs
            self.text = ""
            self._live = (source, codecs.getincrementaldecoder("utf-8")("replace"))
        else:
            self.text = _source_bytes(source).decode("utf-8", "replace")
        self.at = 0

    def _more(self):
        if self._live is None:
            return False
        source, decoder = self._live
        chunk = bytearray(8192)
        count = source.read(chunk, 0, len(chunk))
        if count <= 0:
            self._live = None
            tail = decoder.decode(b"", True)
        else:
            tail = decoder.decode(bytes(chunk[:count]))
        self.text = self.text[self.at:] + tail
        self.at = 0
        return True

    def readLine(self):
        while True:
            end = self.text.find("\n", self.at)
            if end >= 0 or not self._more():
                break
        if self.at >= len(self.text):
            return None
        stop = len(self.text) if end == -1 else end
        line = self.text[self.at:stop]
        self.at = stop + 1
        return line[:-1] if line.endswith("\r") else line

    def lines(self):
        out = []
        while True:
            line = self.readLine()
            if line is None:
                return Stream(out)
            out.append(line)

    def read(self, target=None, offset=0, count=None):
        while self.at >= len(self.text):
            if not self._more():
                return -1
        if isinstance(target, list):
            size = min(len(target) - offset if count is None else int(count), len(self.text) - self.at)
            target[offset:offset + size] = list(self.text[self.at:self.at + size])
            self.at += size
            return size
        self.at += 1
        return ord(self.text[self.at - 1])

    def ready(self):
        return self.at < len(self.text)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class StringReader(Reader):
    _path = "java.io.StringReader"


class Writer(JavaObject):
    _path = "java.io.Writer"

    def __init__(self, target=None, *args):
        if isinstance(target, (str, File)):
            target = FileOutputStream(target, *[item for item in args if isinstance(item, bool)])
        self.target = target
        self.text = ""

    def write(self, value, *args):
        value = chr(value) if isinstance(value, int) else "".join(value) if isinstance(value, list) else str(value)
        if len(args) == 2:
            value = value[int(args[0]):int(args[0]) + int(args[1])]
        if self.target is not None:
            self.target.write(value)
        else:
            self.text += value

    def append(self, value, *args):
        value = String.valueOf(value)
        self.write(value[int(args[0]):int(args[1])] if len(args) == 2 else value)
        return self

    def newLine(self):
        self.write("\n")

    def println(self, value=""):
        self.write(String.valueOf(value) + "\n")

    def print(self, value=""):
        self.write(String.valueOf(value))

    def printf(self, template, *args):
        self.write(String.format(template, *args))
        return self

    format = printf

    def checkError(self):
        return False

    def getBuffer(self):
        return StringBuilder(self.text)

    def flush(self):
        if self.target is not None:
            self.target.flush()

    def close(self):
        if self.target is not None:
            self.target.close()

    def toString(self):
        return self.text

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class URI(JavaObject):
    _path = "java.net.URI"

    def __init__(self, text, *args):
        from urllib.parse import urlsplit
        self.text = str(text)
        self.parts = urlsplit(self.text)

    @staticmethod
    def create(text):
        return URI(text)

    def getHost(self):
        return self.parts.hostname

    def getPath(self):
        return self.parts.path

    def getQuery(self):
        return self.parts.query or None

    getRawQuery = getQuery

    def getScheme(self):
        return self.parts.scheme or None

    getProtocol = getScheme

    def getPort(self):
        return self.parts.port or -1

    def getFragment(self):
        return self.parts.fragment or None

    getRef = getFragment

    def toString(self):
        return self.text

    toExternalForm = toString
    toASCIIString = toString

    def toURL(self):
        return URL(self.text)

    def toURI(self):
        return self


class URL(URI):
    _path = "java.net.URL"

    def openConnection(self, *args):
        return HttpURLConnection(self)

    def openStream(self):
        return self.openConnection().getInputStream()

    def getFile(self):
        return self.parts.path + ("?" + self.parts.query if self.parts.query else "")


class HttpURLConnection(JavaObject):
    _path = "java.net.HttpURLConnection"
    HTTP_OK = 200
    HTTP_CREATED = 201
    HTTP_NO_CONTENT = 204
    HTTP_MOVED_PERM = 301
    HTTP_MOVED_TEMP = 302
    HTTP_NOT_MODIFIED = 304
    HTTP_BAD_REQUEST = 400
    HTTP_UNAUTHORIZED = 401
    HTTP_FORBIDDEN = 403
    HTTP_NOT_FOUND = 404
    HTTP_INTERNAL_ERROR = 500

    def __init__(self, url):
        self.url = url
        self.method = "GET"
        self.headers = {}
        self.output = None
        self.waits = [30.0, 60.0]
        self.redirects = True
        self.response = None

    def setRequestMethod(self, method):
        self.method = str(method).upper()

    def getRequestMethod(self):
        return self.method

    def setRequestProperty(self, key, value):
        self.headers[str(key)] = str(value)

    def addRequestProperty(self, key, value):
        key = str(key)
        self.headers[key] = self.headers[key] + "," + str(value) if key in self.headers else str(value)

    def getRequestProperty(self, key):
        return self.headers.get(str(key))

    def setConnectTimeout(self, value):
        self.waits[0] = float(value) / 1000 or 60.0

    def setReadTimeout(self, value):
        self.waits[1] = float(value) / 1000 or 600.0

    def setInstanceFollowRedirects(self, value):
        self.redirects = bool(value)

    def setDoOutput(self, value):
        if value and self.method == "GET":
            self.method = "POST"

    def _ignore(self, *args):
        pass

    setDoInput = _ignore
    setUseCaches = _ignore
    setDefaultUseCaches = _ignore
    setChunkedStreamingMode = _ignore
    setFixedLengthStreamingMode = _ignore

    def disconnect(self):
        if self.response is not None:
            self.response.close()

    def getOutputStream(self):
        if self.method == "GET":
            self.method = "POST"
        if self.output is None:
            self.output = OutputStream()
        return self.output

    def connect(self):
        if self.response is None:
            import requests
            data = self.output.toByteArray() if self.output is not None else None
            if data is not None and not any(key.lower() == "content-type" for key in self.headers):
                self.headers["Content-Type"] = "application/x-www-form-urlencoded"
            try:
                self.response = requests.request(self.method, self.url.toString(), headers=self.headers, data=data, timeout=tuple(self.waits), allow_redirects=self.redirects)
            except requests.exceptions.Timeout as error:
                raise SocketTimeoutException(str(error)) from error
            except requests.exceptions.ConnectionError as error:
                raise (UnknownHostException if "resolve" in str(error) or "nodename" in str(error) else ConnectException)(str(error)) from error
            except requests.exceptions.RequestException as error:
                raise IOException(str(error)) from error
        return self.response

    def getResponseCode(self):
        return self.connect().status_code

    def getResponseMessage(self):
        return str(self.connect().reason or "")

    def getInputStream(self):
        code = self.getResponseCode()
        if code >= 400:
            raise FileNotFound(self.url.toString()) if code in (404, 410) else IOException("Server returned HTTP response code: " + str(code) + " for URL: " + self.url.toString())
        return InputStream(self.connect().content)

    def getErrorStream(self):
        return InputStream(self.connect().content) if self.getResponseCode() >= 400 else None

    def getContentLength(self):
        return int(self.connect().headers.get("content-length") or len(self.connect().content))

    getContentLengthLong = getContentLength

    def getHeaderField(self, name):
        return self.connect().headers.get(str(name))

    def getHeaderFields(self):
        return HashMap({key: ArrayList([value]) for key, value in self.connect().headers.items()})

    def getContentType(self):
        return self.getHeaderField("content-type")

    def getContentEncoding(self):
        return self.getHeaderField("content-encoding")

    def getURL(self):
        return URL(self.response.url) if self.response is not None else self.url


class URLEncoder(JavaObject):
    _path = "java.net.URLEncoder"

    @staticmethod
    def encode(text, *args):
        from urllib.parse import quote_plus
        return quote_plus(str(text), safe="*-._")


class URLDecoder(JavaObject):
    _path = "java.net.URLDecoder"

    @staticmethod
    def decode(text, *args):
        from urllib.parse import unquote_plus
        return unquote_plus(str(text))


class _Encoder(JavaObject):
    def __init__(self, safe=False, padding=True):
        self.safe = safe
        self.padding = padding

    def withoutPadding(self):
        return _Encoder(self.safe, False)

    def encodeToString(self, data):
        import base64
        data = bytes([int(value) & 255 for value in data]) if isinstance(data, list) else bytes(data)
        text = (base64.urlsafe_b64encode(data) if self.safe else base64.b64encode(data)).decode("ascii")
        return text if self.padding else text.rstrip("=")

    def encode(self, data):
        return self.encodeToString(data).encode("ascii")

    def decode(self, data):
        import base64
        text = data if isinstance(data, str) else bytes(data).decode("ascii")
        text = "".join(text.split()).replace("-", "+").replace("_", "/").rstrip("=")
        return base64.b64decode(text + "=" * (-len(text) % 4))


class Base64(JavaObject):
    _path = "java.util.Base64"

    @staticmethod
    def getEncoder():
        return _Encoder()

    getDecoder = getEncoder
    getMimeEncoder = getEncoder
    getMimeDecoder = getEncoder

    @staticmethod
    def getUrlEncoder():
        return _Encoder(True)

    getUrlDecoder = getUrlEncoder


class MessageDigest(JavaObject):
    _path = "java.security.MessageDigest"

    def __init__(self, name):
        import hashlib
        self.title = str(name).lower().replace("-", "")
        self.value = hashlib.new(self.title)

    @staticmethod
    def getInstance(name, *args):
        return MessageDigest(name)

    def update(self, data, *args):
        self.value.update(_source_bytes(data) if not isinstance(data, str) else data.encode("utf-8"))

    def digest(self, data=None):
        import hashlib
        if data is not None:
            self.update(data)
        out = self.value.digest()
        self.value = hashlib.new(self.title)
        return out

    def reset(self):
        self.__init__(self.title)


_MONTHS_EN = "January February March April May June July August September October November December".split()
_DAYS_EN = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
_NAMES = {
    "en": (_MONTHS_EN, _MONTHS_EN, [name[:3] for name in _MONTHS_EN], [name[:3] for name in _MONTHS_EN], _DAYS_EN, [name[:3] for name in _DAYS_EN], ("AM", "PM"), "AD"),
    "ru": ("января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split(), "янв. февр. мар. апр. мая июн. июл. авг. сент. окт. нояб. дек.".split(), "янв. февр. март апр. май июнь июль авг. сент. окт. нояб. дек.".split(), "понедельник вторник среда четверг пятница суббота воскресенье".split(), "пн вт ср чт пт сб вс".split(), ("AM", "PM"), "н. э."),
    "uk": ("січня лютого березня квітня травня червня липня серпня вересня жовтня листопада грудня".split(), "січень лютий березень квітень травень червень липень серпень вересень жовтень листопад грудень".split(), "січ. лют. бер. квіт. трав. черв. лип. серп. вер. жовт. лист. груд.".split(), "січ лют бер кві тра чер лип сер вер жов лис гру".split(), "понеділок вівторок середа четвер пʼятниця субота неділя".split(), "пн вт ср чт пт сб нд".split(), ("дп", "пп"), "н. е.")
}


def _date_names(language):
    return _NAMES.get(str(language or _ayu.state["language"]).replace("_", "-").split("-")[0].lower(), _NAMES["en"])


def zone_of(name):
    import datetime
    import re
    text = str(name or "").strip()
    if text.upper() in ("Z", "UTC", "GMT", "UT", "UCT", "ZULU", "ETC/UTC", "ETC/GMT"):
        return datetime.timezone.utc
    found = re.fullmatch(r"(?:GMT|UTC|UT)?([-+])(\d{1,2})(?::?(\d{2}))?(?::?(\d{2}))?", text)
    if found is not None:
        seconds = int(found.group(2)) * 3600 + int(found.group(3) or 0) * 60 + int(found.group(4) or 0)
        return datetime.timezone(datetime.timedelta(seconds=-seconds if found.group(1) == "-" else seconds))
    try:
        import zoneinfo
        return zoneinfo.ZoneInfo(text)
    except Exception:
        return datetime.datetime.now().astimezone().tzinfo if text and text == _ayu.host().get("zone") else None


def _date_tokens(pattern):
    out = []
    index = 0
    while index < len(pattern):
        letter = pattern[index]
        if letter == "'":
            text = ""
            index += 1
            if pattern[index:index + 1] == "'":
                out.append((None, "'"))
                index += 1
                continue
            while index < len(pattern):
                if pattern[index] == "'":
                    if pattern[index + 1:index + 2] != "'":
                        break
                    index += 1
                text += pattern[index]
                index += 1
            index += 1
            out.append((None, text))
            continue
        run = index
        while run < len(pattern) and pattern[run] == letter:
            run += 1
        out.append((letter, run - index) if letter.isascii() and letter.isalpha() else (None, pattern[index:run]))
        index = run
    return out


def _offset_text(moment, letter, count):
    shift = moment.utcoffset() if moment.tzinfo is not None else moment.astimezone().utcoffset()
    minutes = int(shift.total_seconds() // 60)
    if letter == "X" and not minutes:
        return "Z"
    sign = "-" if minutes < 0 else "+"
    hours, rest = divmod(abs(minutes), 60)
    if letter in "Oz" or letter == "Z" and count == 4:
        return "GMT" + ("%s%d" % (sign, hours) if count < 4 else "%s%02d" % (sign, hours)) + (":%02d" % rest if rest or count == 4 else "") if minutes else "GMT"
    if letter in "Xx" and count == 1:
        return "%s%02d" % (sign, hours) + ("%02d" % rest if rest else "")
    return "%s%02d%s%02d" % (sign, hours, ":" if count in (3, 5) and letter != "Z" or count == 5 else "", rest)


def date_text(pattern, moment, language=None, legacy=False):
    names = _date_names(language)
    out = []
    for letter, count in _date_tokens(pattern):
        if letter is None:
            out.append(count)
            continue
        if letter in "yY" or letter == "u" and not legacy:
            year = moment.isocalendar()[0] if letter == "Y" else moment.year
            out.append("%02d" % (year % 100) if count == 2 else str(year).rjust(count, "0"))
        elif letter in "ML":
            offset = 1 if letter == "L" else 0
            text = str(moment.month).rjust(count, "0") if count < 3 else names[(2 if count == 3 else 0) + offset][moment.month - 1]
            out.append(text[:1].upper() if count == 5 else text)
        elif letter == "E" or letter in "ec" and count > 2:
            text = names[4 if count == 4 else 5][moment.weekday()]
            out.append(text[:1].upper() if count == 5 else text)
        elif letter == "a":
            out.append(names[6][moment.hour >= 12])
        elif letter == "G":
            out.append(names[7])
        elif letter in "zO":
            title = (moment if moment.tzinfo is not None else moment.astimezone()).tzname() or ""
            out.append(title if letter == "z" and title[:1].isalpha() and title != "UTC" else _offset_text(moment, letter, 1 if count < 4 else 4))
        elif letter in "ZXx":
            out.append(_offset_text(moment, letter, count))
        elif letter == "V":
            out.append(getattr(moment.tzinfo, "key", None) or _ayu.host().get("zone") or _offset_text(moment, "O", 1))
        elif letter == "S":
            out.append(str(moment.microsecond // 1000).rjust(count, "0") if legacy else ("%06d" % moment.microsecond).ljust(count, "0")[:count])
        elif letter == "n":
            out.append(str(moment.microsecond * 1000).rjust(count, "0"))
        else:
            value = {"d": moment.day, "H": moment.hour, "h": moment.hour % 12 or 12, "k": moment.hour or 24, "K": moment.hour % 12, "m": moment.minute, "s": moment.second, "D": moment.timetuple().tm_yday, "u": moment.isoweekday(), "e": moment.isoweekday(), "c": moment.isoweekday(), "w": moment.isocalendar()[1], "W": (moment.day + moment.replace(day=1).weekday() - 1) // 7 + 1, "F": (moment.day - 1) // 7 + 1}.get(letter)
            out.append(letter * count if value is None else str(value).rjust(count, "0"))
    return "".join(out)


def date_parse(pattern, text, language=None, legacy=False):
    import datetime
    import re
    names = _date_names(language)
    tokens = _date_tokens(pattern)
    fields = []
    source = ""
    for index, (letter, count) in enumerate(tokens):
        if letter is None:
            source += re.escape(count).replace("\\ ", r"\s*" if legacy else r"\ ")
            continue
        joined = index + 1 < len(tokens) and tokens[index + 1][0] is not None and tokens[index + 1][0] in "yMdHhkKmsSDu" and (tokens[index + 1][0] not in "M" or tokens[index + 1][1] < 3)
        if letter in "ML" and count > 2:
            options = {}
            for table in (_NAMES["en"], names):
                for group in table[:4]:
                    options.update((name.lower(), at + 1) for at, name in enumerate(group))
            part, fill = "|".join(re.escape(name) for name in sorted(options, key=len, reverse=True)), options
        elif letter == "E" or letter in "ec" and count > 2:
            part, fill = "|".join(re.escape(name) for name in sorted(set(names[4] + names[5] + _NAMES["en"][4] + _NAMES["en"][5]), key=len, reverse=True)), None
        elif letter == "a":
            options = {name.lower(): at for table in (_NAMES["en"], names) for at, name in enumerate(table[6])}
            part, fill = "|".join(re.escape(name) for name in options), options
        elif letter == "G":
            part, fill = r"\D+?", None
        elif letter in "ZXxOzV":
            part, fill = r"Z|(?:GMT|UTC)?[-+]\d{1,2}(?::?\d{2})?|[A-Za-z][A-Za-z_]*(?:/[A-Za-z_/+-]+)?", str
            letter = "z"
        elif letter == "S":
            part, fill = r"\d{%d}" % count if joined else r"\d+", str
        else:
            part, fill = r"\d{%d}" % count if joined else (r"\d{1,2}" if letter not in "yYuDn" else r"[-+]?\d+"), int
        source += "(" + part + ")"
        fields.append((letter, count, fill))
    found = (re.match if legacy else re.fullmatch)(source, str(text).strip() if legacy else str(text), re.I)
    if found is None:
        raise ValueError("Unparseable date: \"" + str(text) + "\"")
    data = {}
    for (letter, count, fill), part in zip(fields, found.groups()):
        if fill is None:
            continue
        value = fill[part.lower()] if isinstance(fill, dict) else fill(part)
        if letter in "yY" and count == 2 and len(part) == 2:
            now = datetime.datetime.now().year
            value += now // 100 * 100
            value -= 100 if value > now + 20 else 0
        data["M" if letter == "L" else ("y" if letter in "Yu" and not (legacy and letter == "u") else letter)] = value
    hour = data.get("H", data.get("k", 0) % 24)
    if "h" in data or "K" in data:
        hour = data.get("h", data.get("K", 0)) % 12 + 12 * data.get("a", 0)
    if "S" in data:
        micros = int(data["S"]) * 1000 if legacy else int(data["S"].ljust(6, "0")[:6])
    else:
        micros = data.get("n", 0) // 1000
    moment = datetime.datetime(data.get("y", 1970), 1, 1)
    if "D" in data and "M" not in data:
        moment += datetime.timedelta(days=data["D"] - 1)
    elif legacy:
        months = moment.year * 12 + data.get("M", 1) - 1
        moment = moment.replace(year=months // 12, month=months % 12 + 1) + datetime.timedelta(days=data.get("d", 1) - 1)
    else:
        moment = moment.replace(month=data.get("M", 1), day=data.get("d", 1))
    moment += datetime.timedelta(hours=hour, minutes=data.get("m", 0), seconds=data.get("s", 0), microseconds=micros)
    if "z" in data:
        zone = zone_of(data["z"])
        if zone is None:
            raise ValueError("Unparseable date: \"" + str(text) + "\"")
        moment = moment.replace(tzinfo=zone)
    return moment


def _style(value, options):
    return options[value] if isinstance(value, int) and 0 <= value < len(options) else options[2]


class SimpleDateFormat(JavaObject):
    _path = "java.text.SimpleDateFormat"
    FULL, LONG, MEDIUM, SHORT = range(4)
    DEFAULT = 2
    _dates = ("EEEE, d MMMM yyyy", "d MMMM yyyy", "d MMM yyyy", "dd.MM.yy")
    _times = ("HH:mm:ss zzzz", "HH:mm:ss z", "HH:mm:ss", "HH:mm")

    def __init__(self, pattern="yyyy-MM-dd HH:mm:ss", locale=None, *args):
        self.pattern = str(pattern)
        self.zone = None
        self.lenient = True
        self.language = locale.getLanguage() if implements(locale, "getLanguage") else None

    @staticmethod
    def getDateInstance(style=2, locale=None):
        return SimpleDateFormat(_style(style, SimpleDateFormat._dates), locale)

    @staticmethod
    def getTimeInstance(style=2, locale=None):
        return SimpleDateFormat(_style(style, SimpleDateFormat._times), locale)

    @staticmethod
    def getDateTimeInstance(style=2, other=2, locale=None):
        return SimpleDateFormat(_style(style, SimpleDateFormat._dates) + ", " + _style(other, SimpleDateFormat._times), locale)

    @staticmethod
    def getInstance():
        return SimpleDateFormat.getDateTimeInstance(3, 3)

    def format(self, value, *args):
        import datetime
        if implements(value, "getTimeInMillis"):
            stamp = value.getTimeInMillis()
        else:
            stamp = value.getTime() if implements(value, "getTime") and not isinstance(value, (int, float)) else int(value)
        text = date_text(self.pattern, datetime.datetime.fromtimestamp(stamp / 1000, None if self.zone is None else self.zone.zone), self.language, True)
        if args and isinstance(args[0], StringBuilder):
            return args[0].append(text)
        return text

    def parse(self, text, *args):
        try:
            moment = date_parse(self.pattern, text, self.language, True)
        except (ValueError, OverflowError) as error:
            if args:
                return None
            raise ParseException(str(error))
        if moment.tzinfo is None and self.zone is not None:
            moment = moment.replace(tzinfo=self.zone.zone)
        return Date(round(moment.timestamp() * 1000))

    def setTimeZone(self, zone):
        self.zone = zone if isinstance(zone, TimeZone) else TimeZone(str(zone))

    def getTimeZone(self):
        return self.zone or TimeZone.getDefault()

    def setLenient(self, value):
        self.lenient = bool(value)

    def applyPattern(self, pattern):
        self.pattern = str(pattern)

    def toPattern(self):
        return self.pattern


class DecimalFormat(JavaObject):
    _path = "java.text.DecimalFormat"

    def __init__(self, pattern="#,##0.###", *args):
        self.pattern = str(pattern)

    @staticmethod
    def getInstance(*args):
        return DecimalFormat()

    getNumberInstance = getInstance
    getIntegerInstance = getInstance

    def format(self, value, *args):
        import re
        body = re.search(r"[#0,.]+", self.pattern)
        core = body.group(0) if body else "0"
        whole, _, fraction = core.partition(".")
        least = fraction.count("0")
        most = len(fraction)
        percent = "%" in self.pattern
        text = "{:.{}f}".format(abs(float(value)) * (100 if percent else 1), most)
        left, _, right = text.partition(".")
        while len(right) > least and right.endswith("0"):
            right = right[:-1]
        left = left.rjust(whole.count("0"), "0")
        if "," in whole:
            left = re.sub(r"(?<=\d)(?=(\d{3})+$)", ",", left)
        sign = "-" if float(value) < 0 and (left.strip("0,") or right.strip("0")) else ""
        head = self.pattern[:body.start()] if body else ""
        tail = self.pattern[body.end():] if body else ""
        return sign + head + left + ("." + right if right else "") + tail

    def setMaximumFractionDigits(self, count):
        self.pattern = self.pattern.partition(".")[0] + ("." + "#" * int(count) if count else "")

    def setGroupingUsed(self, value):
        if not value:
            self.pattern = self.pattern.replace(",", "")

    def setRoundingMode(self, *args):
        pass


class JSONException(Throwable, ValueError):
    _path = "org.json.JSONException"


class _Null(JavaObject):
    _path = "org.json.JSONObject.1"

    def toString(self):
        return "null"

    def __eq__(self, other):
        return other is None or isinstance(other, _Null)

    def __hash__(self):
        return 0

    def __bool__(self):
        return False


_null = _Null()


def _json_in(value):
    if value is None:
        return _null
    if isinstance(value, dict):
        return JSONObject(value)
    if isinstance(value, (list, tuple)):
        return JSONArray(value)
    return value


def _json_out(value):
    if isinstance(value, JSONObject):
        return {key: _json_out(item) for key, item in value.data.items()}
    if isinstance(value, JSONArray):
        return [_json_out(item) for item in value.data]
    if isinstance(value, dict):
        return {str(key): _json_out(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_out(item) for item in value]
    if value is _null or type(value).__module__ == "_ayu_jmore" and hasattr(value, "_plain"):
        return None if value is _null else value._plain()
    return value if value is None or isinstance(value, (bool, int, float, str)) else str(value)


def _dumps(value, indent=None):
    import json
    return json.dumps(_json_out(value), ensure_ascii=False, indent=indent, separators=(",", ": " if indent else ":"))


class _JSONBase(JavaObject):
    def _missing(self, key):
        raise JSONException("No value for " + str(key))

    def get(self, key):
        value = self._find(key)
        return self._missing(key) if value is None else value

    def opt(self, key, default=None):
        value = self._find(key)
        return default if value is None else value

    def isNull(self, key):
        found = self._find(key)
        return found is None or found is _null

    def getString(self, key):
        return String.valueOf(self.get(key)) if not isinstance(self.get(key), _JSONBase) else self.get(key).toString()

    def getInt(self, key):
        return int(float(self.get(key)))

    getLong = getInt

    def getDouble(self, key):
        return float(self.get(key))

    def getBoolean(self, key):
        return Boolean.valueOf(self.get(key))

    def getJSONObject(self, key):
        value = self.get(key)
        if not isinstance(value, JSONObject):
            raise JSONException("Value at " + str(key) + " is not a JSONObject")
        return value

    def getJSONArray(self, key):
        value = self.get(key)
        if not isinstance(value, JSONArray):
            raise JSONException("Value at " + str(key) + " is not a JSONArray")
        return value

    def _soft(self, fn, key, default):
        try:
            return fn(key)
        except (ValueError, TypeError):
            return default

    def optString(self, key, default=""):
        return self._soft(self.getString, key, default)

    def optInt(self, key, default=0):
        return self._soft(self.getInt, key, default)

    optLong = optInt

    def optDouble(self, key, default=float("nan")):
        return self._soft(self.getDouble, key, default)

    def optBoolean(self, key, default=False):
        return self._soft(self.getBoolean, key, default)

    def optJSONObject(self, key):
        return self._soft(self.getJSONObject, key, None)

    def optJSONArray(self, key):
        return self._soft(self.getJSONArray, key, None)

    def length(self):
        return len(self.data)

    def __len__(self):
        return len(self.data)

    def toString(self, indent=None):
        return _dumps(self, indent)


class JSONObject(_JSONBase):
    _path = "org.json.JSONObject"
    NULL = _null

    def __init__(self, source=None, *args):
        import json
        if isinstance(source, str):
            try:
                source = json.loads(source)
            except ValueError as error:
                raise JSONException(str(error))
            if not isinstance(source, dict):
                raise JSONException("Value is not a JSONObject")
        elif isinstance(source, JSONObject):
            source = source.data
        self.data = {str(key): _json_in(value) for key, value in dict(source or {}).items()}

    def _find(self, key):
        return self.data.get(str(key))

    def put(self, key, value):
        if value is None:
            self.data.pop(str(key), None)
        else:
            self.data[str(key)] = _json_in(value)
        return self

    putOpt = put

    def has(self, key):
        return str(key) in self.data

    def remove(self, key):
        return self.data.pop(str(key), None)

    def keys(self):
        return ArrayList(list(self.data)).iterator()

    def keySet(self):
        return HashSet(list(self.data))

    def names(self):
        return JSONArray(list(self.data)) if self.data else None

    def __iter__(self):
        return iter(self.data)

    @staticmethod
    def quote(text):
        return _dumps(str(text))


class JSONArray(_JSONBase):
    _path = "org.json.JSONArray"

    def __init__(self, source=None, *args):
        import json
        if isinstance(source, str):
            try:
                source = json.loads(source)
            except ValueError as error:
                raise JSONException(str(error))
            if not isinstance(source, list):
                raise JSONException("Value is not a JSONArray")
        elif isinstance(source, JSONArray):
            source = source.data
        self.data = [_json_in(value) for value in (source or [])]

    def _find(self, index):
        index = int(index)
        return self.data[index] if 0 <= index < len(self.data) else None

    def put(self, *args):
        if len(args) == 2:
            while len(self.data) <= int(args[0]):
                self.data.append(None)
            self.data[int(args[0])] = _json_in(args[1])
        else:
            self.data.append(_json_in(args[0]))
        return self

    def remove(self, index):
        return self.data.pop(int(index)) if 0 <= int(index) < len(self.data) else None

    def join(self, separator):
        return str(separator).join(_dumps(value) for value in self.data)

    def __iter__(self):
        return iter(self.data)


class Gson(JavaObject):
    _path = "com.google.gson.Gson"

    def __init__(self, indent=None):
        self.indent = indent

    def toJson(self, value, *args):
        import _ayu_tl
        if isinstance(value, _ayu_tl.TLObject):
            value = {name: item for name, item in _ayu_tl.to_dict(value).items() if name != "_"}
        elif not isinstance(value, (dict, list, tuple, str, int, float, bool, _JSONBase, type(None))):
            value = {name: item for name, item in vars(value).items() if not name.startswith("_")}
        return _dumps(value, self.indent)

    def fromJson(self, text, *args):
        import json
        value = json.loads(str(text)) if not isinstance(text, _JSONBase) else _json_out(text)
        return HashMap(value) if isinstance(value, dict) else (ArrayList(value) if isinstance(value, list) else value)

    def toJsonTree(self, value, *args):
        return _json_in(value)


class GsonBuilder(JavaObject):
    _path = "com.google.gson.GsonBuilder"

    def __init__(self):
        self.indent = None

    def setPrettyPrinting(self):
        self.indent = 2
        return self

    def disableHtmlEscaping(self):
        return self

    serializeNulls = disableHtmlEscaping
    setLenient = disableHtmlEscaping
    excludeFieldsWithoutExposeAnnotation = disableHtmlEscaping

    def registerTypeAdapter(self, *args):
        return self

    def create(self):
        return Gson(self.indent)


class JsonParser(JavaObject):
    _path = "com.google.gson.JsonParser"

    @staticmethod
    def parseString(text):
        import json
        return _json_in(json.loads(str(text)))

    def parse(self, text):
        return JsonParser.parseString(text)


class SparseArray(HashMap):
    _path = "android.util.SparseArray"

    def append(self, key, value):
        self[key] = value

    def delete(self, key):
        dict.pop(self, key, None)

    def keyAt(self, index):
        return list(dict.keys(self))[int(index)]

    def valueAt(self, index):
        return list(dict.values(self))[int(index)]

    def indexOfKey(self, key):
        keys = list(dict.keys(self))
        return keys.index(key) if key in keys else -1

    def clear(self):
        dict.clear(self)


class LruCache(HashMap):
    _path = "android.util.LruCache"

    def __init__(self, limit=0, *args):
        super().__init__()
        self.limit = int(limit) if isinstance(limit, int) else 0
        self.sizes = {}
        self.counts = [0, 0, 0, 0]

    def sizeOf(self, key, value):
        return 1

    def create(self, key):
        return None

    def entryRemoved(self, evicted, key, old, value):
        pass

    def get(self, key, *args):
        if dict.__contains__(self, key):
            value = dict.pop(self, key)
            dict.__setitem__(self, key, value)
            self.counts[0] += 1
            return value
        self.counts[1] += 1
        value = self.create(key)
        if value is None:
            return args[0] if args else None
        self.put(key, value)
        return value

    def put(self, key, value):
        old = dict.pop(self, key, None)
        dict.__setitem__(self, key, value)
        self.sizes[key] = int(self.sizeOf(key, value) or 0)
        self.counts[2] += 1
        if old is not None:
            self.entryRemoved(False, key, old, value)
        if self.limit:
            self.trimToSize(self.limit)
        return old

    def remove(self, key, *args):
        old = dict.pop(self, key, None)
        self.sizes.pop(key, None)
        if old is not None:
            self.entryRemoved(False, key, old, None)
        return old

    def trimToSize(self, limit):
        while dict.__len__(self) and self.size() > int(limit):
            key = next(iter(self))
            old = dict.pop(self, key)
            self.sizes.pop(key, None)
            self.counts[3] += 1
            self.entryRemoved(True, key, old, None)

    def evictAll(self):
        self.trimToSize(-1)

    def resize(self, limit):
        self.limit = int(limit)
        self.trimToSize(self.limit)

    def size(self):
        return sum(self.sizes.get(key, 1) for key in self)

    def maxSize(self):
        return self.limit

    def snapshot(self):
        return HashMap(self)

    def hitCount(self):
        return self.counts[0]

    def missCount(self):
        return self.counts[1]

    def putCount(self):
        return self.counts[2]

    def evictionCount(self):
        return self.counts[3]


class Iterator(JavaObject):
    _path = "java.util.Iterator"


def _errors():
    groups = {
        "java.lang": (("RuntimeException", (Throwable, RuntimeError)), ("IllegalArgumentException", (Throwable, ValueError)), ("IllegalStateException", (Throwable, RuntimeError)), ("IllegalThreadStateException", (Throwable, RuntimeError)), ("NullPointerException", (Throwable, AttributeError)), ("IndexOutOfBoundsException", (Throwable, IndexError)), ("ArrayIndexOutOfBoundsException", (Throwable, IndexError)), ("UnsupportedOperationException", (Throwable, RuntimeError)), ("ClassCastException", (Throwable, TypeError)), ("InterruptedException", (Throwable,)), ("SecurityException", (Throwable,)), ("ArithmeticException", (Throwable, ArithmeticError)), ("OutOfMemoryError", (Throwable,)), ("Error", (Throwable,)), ("AssertionError", (Throwable,)), ("CloneNotSupportedException", (Throwable,))),
        "java.util": (("NoSuchElementException", (Throwable, LookupError)), ("ConcurrentModificationException", (Throwable,)), ("InputMismatchException", (Throwable,)),),
        "java.util.concurrent": (("TimeoutException", (Throwable, TimeoutError)), ("ExecutionException", (Throwable,)), ("CancellationException", (Throwable,)), ("RejectedExecutionException", (Throwable, RuntimeError))),
        "java.net": (("SocketTimeoutException", (IOException, TimeoutError)), ("UnknownHostException", (IOException,)), ("ConnectException", (IOException,)), ("SocketException", (IOException,)), ("MalformedURLException", (IOException,)), ("URISyntaxException", (Throwable,)), ("ProtocolException", (IOException,))),
        "java.text": (("ParseException", (Throwable, ValueError)),),
        "java.security": (("NoSuchAlgorithmException", (Throwable,)), ("GeneralSecurityException", (Throwable,))),
        "java.io": (("EOFException", (IOException,)), ("UnsupportedEncodingException", (IOException,)))
    }
    for package, items in groups.items():
        for name, bases in items:
            cls = type(name, bases, {"_path": package + "." + name})
            globals()[name] = cls
            register({package + "." + name: cls})


_errors()
register({
    "java.lang.Exception": Exception,
    "java.lang.Throwable": Exception,
    "java.lang.NumberFormatException": NumberFormatException,
    "java.lang.UnsatisfiedLinkError": UnsatisfiedLinkError,
    "java.lang.ClassNotFoundException": _ayu_java.ClassNotFoundException,
    "java.lang.NoSuchMethodException": _ayu_java.NoSuchMethodException,
    "java.lang.NoSuchFieldException": _ayu_java.NoSuchFieldException,
    "java.lang.Object": object,
    "java.lang.String": String,
    "java.lang.CharSequence": String,
    "java.lang.Boolean": Boolean,
    "java.lang.Character": Character,
    "java.lang.Number": Number,
    "java.lang.Math": Math,
    "java.lang.StrictMath": Math,
    "java.lang.System": System,
    "java.lang.StringBuilder": StringBuilder,
    "java.lang.StringBuffer": StringBuilder,
    "java.lang.Runnable": Runnable,
    "java.lang.Runtime": Runtime,
    "java.lang.Class": _ayu_java.JavaClass,
    "java.lang.ClassLoader": _ayu_java._ClassLoader,
    "java.lang.reflect.Method": _ayu_java.JavaMethod,
    "java.lang.reflect.Field": _ayu_java.JavaField,
    "java.lang.reflect.Constructor": _ayu_java.JavaConstructor,
    "java.lang.reflect.Member": _ayu_java.JavaMember,
    "java.util.ArrayList": ArrayList,
    "java.util.List": ArrayList,
    "java.util.Collection": ArrayList,
    "java.util.AbstractList": ArrayList,
    "java.util.LinkedList": ArrayList,
    "java.util.Vector": ArrayList,
    "java.util.Stack": ArrayList,
    "java.util.ArrayDeque": ArrayList,
    "java.util.Deque": ArrayList,
    "java.util.Queue": ArrayList,
    "java.util.HashMap": HashMap,
    "java.util.Map": HashMap,
    "java.util.LinkedHashMap": HashMap,
    "java.util.Hashtable": HashMap,
    "java.util.WeakHashMap": HashMap,
    "java.util.Properties": HashMap,
    "java.util.HashSet": HashSet,
    "java.util.Set": HashSet,
    "java.util.LinkedHashSet": HashSet,
    "java.util.TreeSet": HashSet,
    "java.util.Iterator": Iterator,
    "java.util.Locale": Locale,
    "java.util.Locale.Builder": LocaleBuilder,
    "java.util.Arrays": Arrays,
    "java.util.Collections": Collections,
    "java.util.Objects": Objects,
    "java.util.Optional": Optional,
    "java.util.UUID": UUID,
    "java.util.Random": Random,
    "java.util.concurrent.ThreadLocalRandom": Random,
    "java.util.Date": Date,
    "java.util.Calendar": Calendar,
    "java.util.GregorianCalendar": Calendar,
    "java.util.TimeZone": TimeZone,
    "java.util.StringTokenizer": StringTokenizer,
    "java.util.Base64": Base64,
    "java.util.stream.Stream": Stream,
    "java.util.stream.IntStream": Stream,
    "java.util.stream.Collectors": Collectors,
    "java.util.regex.Pattern": Pattern,
    "java.util.regex.Matcher": Matcher,
    "java.util.zip.GZIPInputStream": GZIPInputStream,
    "java.nio.charset.Charset": Charset,
    "java.nio.charset.StandardCharsets": StandardCharsets,
    "java.nio.ByteBuffer": ByteBuffer,
    "java.nio.ByteOrder": ByteOrder,
    "java.io.File": File,
    "java.io.IOException": IOException,
    "java.io.FileNotFoundException": FileNotFound,
    "java.io.InputStream": InputStream,
    "java.io.FileInputStream": InputStream,
    "java.io.ByteArrayInputStream": InputStream,
    "java.io.BufferedInputStream": InputStream,
    "java.io.OutputStream": OutputStream,
    "java.io.ByteArrayOutputStream": OutputStream,
    "java.io.BufferedOutputStream": OutputStream,
    "java.io.FileOutputStream": FileOutputStream,
    "java.io.PrintStream": PrintStream,
    "java.io.Reader": Reader,
    "java.io.InputStreamReader": Reader,
    "java.io.BufferedReader": Reader,
    "java.io.FileReader": Reader,
    "java.io.StringReader": StringReader,
    "java.io.Writer": Writer,
    "java.io.OutputStreamWriter": Writer,
    "java.io.BufferedWriter": Writer,
    "java.io.FileWriter": Writer,
    "java.io.PrintWriter": Writer,
    "java.io.StringWriter": Writer,
    "java.net.URI": URI,
    "java.net.URL": URL,
    "java.net.HttpURLConnection": HttpURLConnection,
    "java.net.URLConnection": HttpURLConnection,
    "javax.net.ssl.HttpsURLConnection": HttpURLConnection,
    "java.net.URLEncoder": URLEncoder,
    "java.net.URLDecoder": URLDecoder,
    "java.security.MessageDigest": MessageDigest,
    "java.security.SecureRandom": SecureRandom,
    "java.text.SimpleDateFormat": SimpleDateFormat,
    "java.text.DateFormat": SimpleDateFormat,
    "java.text.DecimalFormat": DecimalFormat,
    "java.text.NumberFormat": DecimalFormat,
    "org.json.JSONObject": JSONObject,
    "org.json.JSONArray": JSONArray,
    "org.json.JSONException": JSONException,
    "com.google.gson.Gson": Gson,
    "com.google.gson.GsonBuilder": GsonBuilder,
    "com.google.gson.JsonParser": JsonParser,
    "com.google.gson.JsonObject": JSONObject,
    "com.google.gson.JsonArray": JSONArray,
    "androidx.collection.LongSparseArray": SparseArray,
    "androidx.collection.LruCache": LruCache,
    "android.util.SparseArray": SparseArray,
    "android.util.LongSparseArray": SparseArray,
    "android.util.SparseIntArray": SparseArray,
    "android.util.SparseBooleanArray": SparseArray,
    "android.util.LruCache": LruCache
})
