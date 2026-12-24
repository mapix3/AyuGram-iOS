import struct as _struct
import threading as _threading

import _ayu
import _ayu_native

__version__ = "1.1.0"
DEFAULT_MODE = RTLD_LOCAL = 0
RTLD_GLOBAL = 8


class ArgumentError(Exception):
    pass


def _refuse(what):
    _ayu.unsupported("ctypes." + what)
    raise OSError(what + ": native code cannot be used by plugins on iOS")


_arrays = {}


class _Type(type):
    def __mul__(cls, count):
        if not isinstance(count, int) or count < 0:
            raise ValueError("Array length must be >= 0, not " + str(count))
        if (cls, count) not in _arrays:
            _arrays[cls, count] = _Type(cls.__name__ + "_Array_" + str(count), (Array,), {"_type_": cls, "_length_": count})
        return _arrays[cls, count]

    __rmul__ = __mul__

    def from_buffer_copy(cls, source, offset=0):
        data = bytes(source)[offset:]
        size = sizeof(cls)
        if len(data) < size:
            raise ValueError("Buffer size too small (" + str(len(data)) + " instead of at least " + str(size) + " bytes)")
        found = cls()
        found._load(data[:size])
        return found

    from_buffer = from_buffer_copy

    def from_param(cls, value):
        return value if isinstance(value, cls) else cls(value)

    def from_address(cls, address):
        _refuse(cls.__name__ + ".from_address")

    def in_dll(cls, library, name):
        _refuse(cls.__name__ + ".in_dll")


class _CData(metaclass=_Type):
    _size = 0
    _align = 1
    _b_base_ = None
    _b_needsfree_ = True

    def __bytes__(self):
        return self._dump()


class _SimpleCData(_CData):
    _code = "B"
    _default = 0

    def __init__(self, value=None):
        self._value = self._default if value is None else self._convert(value)

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, value):
        self._value = self._convert(value)

    def _convert(self, value):
        if isinstance(value, _SimpleCData):
            value = value.value
        if not hasattr(value, "__index__"):
            raise TypeError("an integer is required (got type " + type(value).__name__ + ")")
        bits = self._size * 8
        number = value.__index__() & ((1 << bits) - 1)
        return number - (1 << bits) if self._code.islower() and number >> (bits - 1) else number

    def _dump(self):
        return _struct.pack("<" + self._code, self._value)

    def _load(self, data):
        self._value = _struct.unpack("<" + self._code, data)[0]

    def __bool__(self):
        return bool(self._value)

    def __repr__(self):
        return type(self).__name__ + "(" + repr(self._value) + ")"


class _Floating(_SimpleCData):
    _default = 0.0

    def _convert(self, value):
        number = float(value.value if isinstance(value, _SimpleCData) else value)
        return _struct.unpack("<" + self._code, _struct.pack("<" + self._code, number))[0]


def _simple(name, code, base=_SimpleCData):
    size = _struct.calcsize("<" + code)
    return _Type(name, (base,), {"_code": code, "_type_": code, "_size": size, "_align": size})


c_byte = _simple("c_byte", "b")
c_ubyte = _simple("c_ubyte", "B")
c_short = _simple("c_short", "h")
c_ushort = _simple("c_ushort", "H")
c_int = _simple("c_int", "i")
c_uint = _simple("c_uint", "I")
c_long = _simple("c_long", "q")
c_ulong = _simple("c_ulong", "Q")
c_longlong = c_long
c_ulonglong = c_ulong
c_float = _simple("c_float", "f", _Floating)
c_double = _simple("c_double", "d", _Floating)
c_longdouble = c_double
c_int8, c_int16, c_int32, c_int64 = c_byte, c_short, c_int, c_long
c_uint8, c_uint16, c_uint32, c_uint64 = c_ubyte, c_ushort, c_uint, c_ulong
c_size_t, c_ssize_t, c_time_t = c_ulong, c_long, c_long


class c_bool(_SimpleCData):
    _code = "?"
    _size = 1
    _default = False

    def _convert(self, value):
        return bool(value.value if isinstance(value, _SimpleCData) else value)


class c_char(_SimpleCData):
    _code = "c"
    _size = 1
    _default = b"\0"

    def _convert(self, value):
        if isinstance(value, int):
            return bytes([value])
        if not isinstance(value, (bytes, bytearray)) or len(value) != 1:
            raise TypeError("one character bytes, bytearray or integer expected")
        return bytes(value)


class _Reference(_SimpleCData):
    _code = "Q"
    _size = 8
    _align = 8
    _default = None
    _kinds = ()

    def _convert(self, value):
        if isinstance(value, _CData):
            value = getattr(value, "value", value)
        if value is not None and self._kinds and not isinstance(value, self._kinds):
            raise TypeError(self._kinds[0].__name__ + " or integer address expected instead of " + type(value).__name__ + " instance")
        return value

    def _dump(self):
        return _struct.pack("<Q", self._value if isinstance(self._value, int) else 0)

    def _load(self, data):
        self._value = _struct.unpack("<Q", data)[0] or None


class c_char_p(_Reference):
    _kinds = (bytes, int)


class c_wchar_p(_Reference):
    _kinds = (str, int)


class c_void_p(_Reference):
    _kinds = (int,)


class py_object(_Reference):
    pass


class c_wchar(_SimpleCData):
    _size = 4
    _align = 4
    _default = "\0"

    def _convert(self, value):
        if not isinstance(value, str) or len(value) != 1:
            raise TypeError("unicode string expected instead of " + type(value).__name__ + " instance")
        return value

    def _dump(self):
        return self._value.encode("utf-32-le")

    def _load(self, data):
        self._value = data.decode("utf-32-le")


class Array(_CData):
    _type_ = c_ubyte
    _length_ = 0

    def __init__(self, *values):
        if len(values) > self._length_:
            raise IndexError("invalid index")
        self._items = [self._type_() for _ in range(self._length_)]
        for index, value in enumerate(values):
            self[index] = value

    def _dump(self):
        return b"".join(item._dump() for item in self._items)

    def _load(self, data):
        size = sizeof(self._type_)
        for index, item in enumerate(self._items):
            item._load(data[index * size:(index + 1) * size])

    def __len__(self):
        return self._length_

    def _read(self, item):
        return item._value if isinstance(item, _SimpleCData) else item

    def __getitem__(self, index):
        if isinstance(index, slice):
            found = [self._read(item) for item in self._items[index]]
            if self._type_ is c_char:
                return b"".join(found)
            return "".join(found) if self._type_ is c_wchar else found
        return self._read(self._items[index])

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            places = range(*index.indices(self._length_))
            values = [bytes([item]) for item in value] if isinstance(value, (bytes, bytearray)) and self._type_ is c_char else list(value)
            if len(places) != len(values):
                raise ValueError("Can only assign sequence of same size")
            for place, item in zip(places, values):
                self[place] = item
            return
        if isinstance(value, self._type_):
            self._items[index] = value
        elif isinstance(self._items[index], _SimpleCData):
            self._items[index].value = value
        else:
            self._items[index] = self._type_(*value)

    def __iter__(self):
        return iter([self._read(item) for item in self._items])

    @property
    def raw(self):
        return self._dump()

    @raw.setter
    def raw(self, data):
        if len(data) > sizeof(self):
            raise ValueError("byte string too long")
        self._load(bytes(data) + self._dump()[len(data):])

    @property
    def value(self):
        if self._type_ is c_wchar:
            return "".join(self).partition("\0")[0]
        if self._type_ is not c_char:
            raise AttributeError("value")
        return self._dump().partition(b"\0")[0]

    @value.setter
    def value(self, text):
        if len(text) > self._length_:
            raise ValueError("string too long")
        self[:len(text)] = text
        if len(text) < self._length_:
            self[len(text)] = "\0" if self._type_ is c_wchar else b"\0"


class Structure(_CData):
    _fields_ = ()
    _pack_ = 0

    def __init__(self, *values, **named):
        for name, kind, _ in self._layout()[0]:
            self.__dict__["_" + name] = kind()
        for (name, *_), value in zip(self._layout()[0], values):
            setattr(self, name, value)
        for name, value in named.items():
            setattr(self, name, value)

    @classmethod
    def _layout(cls):
        fields = [field for base in reversed(cls.__mro__) for field in base.__dict__.get("_fields_", ())]
        out, position, widest = [], 0, 1
        for name, kind, *_ in fields:
            step = min(_alignment(kind), cls._pack_ or 16)
            widest = max(widest, step)
            start = 0 if issubclass(cls, Union) else (position + step - 1) // step * step
            out.append((name, kind, start))
            position = max(position, start + sizeof(kind))
        return out, (position + widest - 1) // widest * widest, widest

    def __getattribute__(self, name):
        if not name.startswith("_"):
            item = object.__getattribute__(self, "__dict__").get("_" + name)
            if item is not None:
                return item._value if isinstance(item, _SimpleCData) else item
        return object.__getattribute__(self, name)

    def __setattr__(self, name, value):
        item = self.__dict__.get("_" + name)
        if item is None:
            object.__setattr__(self, name, value)
        elif isinstance(value, type(item)):
            self.__dict__["_" + name] = value
        elif isinstance(item, _SimpleCData):
            item.value = value
        else:
            self.__dict__["_" + name] = type(item)(*value)

    def _dump(self):
        fields, size, _ = self._layout()
        out = bytearray(size)
        for name, kind, start in fields:
            data = self.__dict__["_" + name]._dump()
            out[start:start + len(data)] = data
        return bytes(out)

    def _load(self, data):
        for name, kind, start in self._layout()[0]:
            self.__dict__["_" + name]._load(data[start:start + sizeof(kind)])


class Union(Structure):
    pass


LittleEndianStructure = Structure
LittleEndianUnion = Union


def _alignment(kind):
    kind = kind if isinstance(kind, type) else type(kind)
    if issubclass(kind, Array):
        return _alignment(kind._type_)
    return kind._layout()[2] if issubclass(kind, Structure) else kind._align


def alignment(kind):
    return _alignment(kind)


def sizeof(kind):
    kind = kind if isinstance(kind, type) else type(kind)
    if not issubclass(kind, _CData):
        raise TypeError("this type has no size")
    if issubclass(kind, Array):
        return sizeof(kind._type_) * kind._length_
    return kind._layout()[1] if issubclass(kind, Structure) else kind._size


class _Pointer(_CData):
    _size = 8
    _align = 8
    _type_ = None

    def __init__(self, contents=None):
        self.contents = contents

    def __getitem__(self, index):
        if index != 0 or self.contents is None:
            _refuse("pointer")
        return self.contents._value if isinstance(self.contents, _SimpleCData) else self.contents

    def __setitem__(self, index, value):
        if index != 0 or self.contents is None:
            _refuse("pointer")
        self.contents.value = value

    def __bool__(self):
        return self.contents is not None

    def _dump(self):
        return bytes(8)

    def _load(self, data):
        self.contents = None


_pointers = {}


def POINTER(kind):
    if kind not in _pointers:
        _pointers[kind] = _Type("LP_" + getattr(kind, "__name__", str(kind)), (_Pointer,), {"_type_": kind})
    return _pointers[kind]


def pointer(value):
    return POINTER(type(value))(value)


class _Reached:
    def __init__(self, value):
        self._obj = value


def byref(value, offset=0):
    return _Reached(value)


def create_string_buffer(source, size=None):
    if isinstance(source, int):
        return (c_char * source)()
    found = (c_char * (len(source) + 1 if size is None else size))()
    found.value = source
    return found


c_buffer = create_string_buffer


def create_unicode_buffer(source, size=None):
    if isinstance(source, int):
        return (c_wchar * source)()
    found = (c_wchar * (len(source) + 1 if size is None else size))()
    found.value = source
    return found


def cast(value, kind):
    if isinstance(value, _CData) and isinstance(kind, type) and issubclass(kind, c_void_p):
        return kind(None)
    _refuse("cast")


def _missing(name):
    def refused(*args, **kwargs):
        _refuse(name)

    refused.__name__ = name
    return refused


addressof, memmove, memset, string_at, wstring_at = map(_missing, ("addressof", "memmove", "memset", "string_at", "wstring_at"))


def resize(value, size):
    _refuse("resize")


_errors = _threading.local()


def get_errno():
    return getattr(_errors, "value", 0)


def set_errno(value):
    before = get_errno()
    _errors.value = int(value)
    return before


class _FuncPtr(_CData):
    _size = 8
    _align = 8

    def __init__(self, function=None, *args):
        self.function = function

    def __call__(self, *args):
        if not callable(self.function):
            _refuse("function")
        return self.function(*args)

    def _dump(self):
        return bytes(8)

    def _load(self, data):
        self.function = None


def CFUNCTYPE(restype, *argtypes, **flags):
    return _Type("CFunctionType", (_FuncPtr,), {"_restype_": restype, "_argtypes_": argtypes})


PYFUNCTYPE = CFUNCTYPE


def _interrupt(thread, error):
    ident = int(getattr(thread, "value", thread))
    error = getattr(error, "value", error)
    mine = any(item.ident == ident for item in list(_ayu.current().threads))
    if mine and error:
        _ayu_native.interrupt(ident)
    return 1 if mine else 0


class _PythonApi:
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _missing("pythonapi." + name)


pythonapi = _PythonApi()


class _Function:
    argtypes = None
    restype = c_int

    def __init__(self, function):
        self.function = function

    def __call__(self, *args):
        return self.function(*args)


pythonapi.PyThreadState_SetAsyncExc = _Function(_interrupt)


class CDLL:
    def __init__(self, name=None, *args, **kwargs):
        _refuse("CDLL(" + str(name) + ")")


PyDLL = CDLL


class LibraryLoader:
    def __init__(self, kind):
        self._kind = kind

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return self._kind(name)

    def __getitem__(self, name):
        return self._kind(name)

    def LoadLibrary(self, name):
        return self._kind(name)


cdll = LibraryLoader(CDLL)
pydll = LibraryLoader(PyDLL)
