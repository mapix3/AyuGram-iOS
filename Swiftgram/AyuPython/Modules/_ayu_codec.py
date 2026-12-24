import base64
import re
import threading
from struct import Struct

VECTOR = 0x1cb5c415
TRUE = 0x997275b5
FALSE = 0xbc799737
INT, FLAGS, LONG, DOUBLE, STRING, BYTES, YES, BOOL, FIXED, LIST, BARE, OBJECT = range(12)
KINDS = {"int": INT, "#": FLAGS, "long": LONG, "double": DOUBLE, "string": STRING, "bytes": BYTES, "true": YES, "Bool": BOOL}
NAMES = ("int", "flags", "long", "double", "string", "bytes", "true", "bool", "fixed", "vector", "bare", "object")
_int = Struct("<i")
_uint = Struct("<I")
_long = Struct("<q")
_wide = Struct("<Q")
_double = Struct("<d")
_line = re.compile(r"^([A-Za-z][\w.]*)#([0-9a-fA-F]+)( [^{\n]*?)? = ([^;\n]+);?\s*$")
_path = [""]
_schema = [None]
_lock = threading.Lock()


class CodecError(Exception):
    pass


class Type:
    __slots__ = ("kind", "name", "item", "boxed", "size")

    def __init__(self, text):
        self.name = ""
        self.item = None
        self.boxed = False
        self.size = 0
        self.kind = KINDS.get(text, OBJECT)
        if self.kind != OBJECT:
            return
        if text[:7].lower() == "vector<":
            self.kind = LIST
            self.boxed = text[0] == "V"
            self.item = Type(text[7:-1])
        elif text in ("int128", "int256"):
            self.kind = FIXED
            self.size = 16 if text == "int128" else 32
        elif text[:1] == "%":
            self.kind = BARE
            self.name = text[1:]
        else:
            self.name = text


class Field:
    __slots__ = ("name", "type", "kind", "flag", "mask", "bit")

    def __init__(self, text):
        self.name, kind = text.split(":", 1)
        self.flag = ""
        self.bit = 0
        self.mask = 0
        if "?" in kind:
            condition, kind = kind.split("?", 1)
            self.flag, bit = condition.split(".", 1)
            self.bit = int(bit)
            self.mask = 1 << self.bit
        self.type = Type(kind)
        self.kind = self.type.kind

    def describe(self):
        item = self.type
        while item.kind == LIST:
            item = item.item
        return self.name, NAMES[self.kind], NAMES[item.kind], item.name, self.flag, self.bit


class Entry:
    __slots__ = ("name", "id", "type", "method", "body", "_fields", "_result")

    def __init__(self, name, identifier, kind, method, body):
        self.name = name
        self.id = identifier
        self.type = kind
        self.method = method
        self.body = body
        self._fields = None
        self._result = None

    @property
    def fields(self):
        if self._fields is None:
            self._fields = tuple(Field(part) for part in self.body.split() if part.find(":") > 0)
        return self._fields

    @property
    def result(self):
        if self._result is None:
            self._result = Type(self.type)
        return self._result


class Schema:
    def __init__(self, text):
        self.names = {}
        self.methods = {}
        self.ids = {}
        self.calls = {}
        self.types = {}
        self.shorts = {}
        self.spaces = set()
        functions = False
        for line in text.split("\n"):
            if line.startswith("---"):
                functions = line.startswith("---functions---")
                continue
            match = _line.match(line)
            if match is None:
                continue
            name, identifier, body, kind = match.groups()
            entry = Entry(name, int(identifier, 16), kind.strip(), functions, body or "")
            space, dot, short = name.partition(".")
            if dot:
                self.spaces.add(space)
            if functions:
                self.methods[name] = entry
                self.calls[entry.id] = entry
                self.shorts.setdefault(short or name, []).append(name)
            else:
                self.names[name] = entry
                self.ids[entry.id] = entry
                self.types.setdefault(entry.type, []).append(name)

    def entry(self, name):
        return self.names.get(name) or self.methods.get(name)

    def method(self, name):
        found = self.methods.get(name)
        if found is None:
            raise CodecError("unknown Telegram function " + str(name))
        return found


def configure(path):
    _path[0] = str(path or "")
    _schema[0] = None


def available():
    if _schema[0] is not None:
        return True
    import os
    return bool(_path[0]) and os.path.isfile(_path[0])


def load():
    found = _schema[0]
    if found is None:
        with _lock:
            found = _schema[0]
            if found is None:
                with open(_path[0], encoding="utf-8") as file:
                    found = Schema(file.read())
                _schema[0] = found
    return found


def data(value):
    if value is None:
        return b""
    if isinstance(value, str):
        return base64.b64decode(value)
    return bytes(value)


class Reader:
    __slots__ = ("buffer", "position", "size", "ids")

    def __init__(self, buffer):
        self.buffer = buffer
        self.position = 0
        self.size = len(buffer)
        self.ids = load().ids

    def take(self, codec, width):
        position = self.position
        if position + width > self.size:
            raise CodecError("unexpected end of Telegram data")
        self.position = position + width
        return codec.unpack_from(self.buffer, position)[0]

    def blob(self):
        position = self.position
        if position >= self.size:
            raise CodecError("unexpected end of Telegram data")
        length = self.buffer[position]
        head = 1
        if length >= 254:
            length = int.from_bytes(self.buffer[position + 1:position + 4], "little")
            head = 4
        start = position + head
        end = start + length
        if end > self.size:
            raise CodecError("unexpected end of Telegram data")
        self.position = min(self.size, end + (-(head + length)) % 4)
        return self.buffer[start:end]

    def value(self, kind):
        code = kind.kind
        if code == OBJECT:
            return self.object()
        if code == LONG:
            return self.take(_long, 8)
        if code == INT or code == FLAGS:
            return self.take(_int, 4)
        if code == STRING:
            return self.blob().decode("utf-8", "replace")
        if code == LIST:
            if kind.boxed and self.take(_uint, 4) != VECTOR:
                raise CodecError("bad Telegram vector")
            return self.items(kind.item)
        if code == BYTES:
            return self.blob()
        if code == BOOL:
            identifier = self.take(_uint, 4)
            if identifier == TRUE:
                return True
            if identifier == FALSE:
                return False
            raise CodecError("bad Telegram boolean")
        if code == DOUBLE:
            return self.take(_double, 8)
        if code == YES:
            return True
        if code == FIXED:
            position = self.position
            if position + kind.size > self.size:
                raise CodecError("unexpected end of Telegram data")
            self.position = position + kind.size
            return self.buffer[position:self.position]
        entry = load().names.get(kind.name)
        if entry is None:
            raise CodecError("unknown Telegram type " + kind.name)
        return self.body(entry)

    def items(self, item):
        count = self.take(_int, 4)
        if count < 0 or count > self.size:
            raise CodecError("bad Telegram vector length")
        if item is None or item.kind == OBJECT:
            return [self.object() for _ in range(count)]
        return [self.value(item) for _ in range(count)]

    def object(self):
        identifier = self.take(_uint, 4)
        entry = self.ids.get(identifier)
        if entry is not None:
            name = entry.name
            if name == "boolTrue":
                return True
            if name == "boolFalse":
                return False
            return self.body(entry)
        if identifier == VECTOR:
            return self.items(None)
        if identifier == TRUE:
            return True
        if identifier == FALSE:
            return False
        raise CodecError("unknown Telegram constructor 0x%08x" % identifier)

    def body(self, entry):
        out = {"_": entry.name}
        for field in entry.fields:
            if field.mask and not out[field.flag] & field.mask:
                continue
            kind = field.kind
            if kind == YES:
                out[field.name] = True
            elif kind == OBJECT:
                out[field.name] = self.object()
            else:
                out[field.name] = self.value(field.type)
        return out


_blanks = {INT: 0, FLAGS: 0, LONG: 0, DOUBLE: 0.0, STRING: "", BYTES: b"", FIXED: b"", BOOL: False, YES: True}


class Writer:
    __slots__ = ("out",)

    def __init__(self):
        self.out = bytearray()

    def blob(self, value):
        length = len(value)
        out = self.out
        if length < 254:
            out.append(length)
            head = 1
        else:
            if length > 0xffffff:
                raise CodecError("the value is too long for Telegram")
            out += b"\xfe" + length.to_bytes(3, "little")
            head = 4
        out += value
        out += b"\0" * ((-(head + length)) % 4)

    def value(self, kind, value, where):
        code = kind.kind
        if code == OBJECT:
            self.object(value, where, kind.name)
        elif code == INT or code == FLAGS:
            self.out += _uint.pack(int(value) & 0xffffffff)
        elif code == LONG:
            self.out += _wide.pack(int(value) & 0xffffffffffffffff)
        elif code == STRING:
            self.blob(text_bytes(value))
        elif code == BYTES:
            self.blob(value if isinstance(value, (bytes, bytearray)) else data(value))
        elif code == LIST:
            if kind.boxed:
                self.out += _uint.pack(VECTOR)
            self.out += _uint.pack(len(value))
            for index, item in enumerate(value):
                self.value(kind.item, item, where + "[" + str(index) + "]")
        elif code == BOOL:
            self.out += _uint.pack(TRUE if value is True or value == 1 or (isinstance(value, dict) and value.get("_") == "boolTrue") else FALSE)
        elif code == DOUBLE:
            self.out += _double.pack(float(value))
        elif code == FIXED:
            self.out += data(value)[:kind.size].ljust(kind.size, b"\0")
        elif code == BARE:
            self.body(load().names[kind.name], value, where)

    def object(self, value, where, expected=""):
        if value is True or value is False:
            self.out += _uint.pack(TRUE if value else FALSE)
            return
        if not isinstance(value, dict) or not value.get("_"):
            raise CodecError(where + " must be a Telegram object" + (" of type " + expected if expected else ""))
        entry = load().entry(value["_"])
        if entry is None:
            raise CodecError("unknown Telegram constructor " + str(value["_"]))
        if expected and not entry.method and entry.type != expected and expected not in ("X", "!X", "Object"):
            raise CodecError(where + " must be " + expected + ", got " + entry.name)
        self.out += _uint.pack(entry.id)
        self.body(entry, value, where)

    def body(self, entry, value, where):
        fields = entry.fields
        flags = {}
        known = {}
        for field in fields:
            if field.kind == FLAGS:
                flags[field.name] = int(value.get(field.name) or 0)
                known[field.name] = 0
            elif field.mask:
                known[field.flag] |= field.mask
        for name in flags:
            flags[name] &= ~known[name]
        for field in fields:
            if field.mask:
                item = value.get(field.name)
                if (item is True or item == 1) if field.kind == YES else item is not None:
                    flags[field.flag] |= field.mask
        for field in fields:
            kind = field.kind
            if kind == FLAGS:
                self.out += _uint.pack(flags[field.name] & 0xffffffff)
                continue
            if kind == YES or (field.mask and not flags[field.flag] & field.mask):
                continue
            item = value.get(field.name)
            if item is None:
                item = [] if kind == LIST else _blanks.get(kind)
                if item is None:
                    raise CodecError(entry.name + "." + field.name + " is required")
            self.value(field.type, item, entry.name + "." + field.name)


def text_bytes(value):
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    value = str(value)
    try:
        return value.encode("utf-8")
    except UnicodeEncodeError:
        return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace").encode("utf-8")


def decode(buffer):
    return Reader(data(buffer)).object()


def decode_request(buffer):
    reader = Reader(data(buffer))
    identifier = reader.take(_uint, 4)
    entry = load().calls.get(identifier)
    if entry is None:
        raise CodecError("unknown Telegram function 0x%08x" % identifier)
    return reader.body(entry)


def decode_result(method, buffer):
    return Reader(data(buffer)).value(load().method(method).result)


def encode(value):
    writer = Writer()
    writer.object(value, value.get("_") if isinstance(value, dict) else "value")
    return bytes(writer.out)


def encode_request(value):
    entry = load().method(value.get("_"))
    writer = Writer()
    writer.out += _uint.pack(entry.id)
    writer.body(entry, value, entry.name)
    return bytes(writer.out)


def encode_result(method, value):
    writer = Writer()
    writer.value(load().method(method).result, value, method)
    return bytes(writer.out)


def peek(buffer):
    head = data(buffer[:8] if isinstance(buffer, str) else buffer[:4])
    if len(head) < 4:
        return ""
    entry = load().ids.get(_uint.unpack_from(head)[0])
    return entry.name if entry is not None else ""


_layered = re.compile(r"_(layer\d+\w*|old\d*|oldlayer\d*)$", re.I)


def find(java, outer=""):
    schema = load()
    name = str(java or "")
    concrete = name.startswith("TL_")
    if concrete:
        name = name[3:]
    space = outer[3:] if outer.startswith("TL_") else outer
    space = space.lower()
    tries = [name]
    bare = _layered.sub("", name)
    if bare != name:
        tries.append(bare)
    for index, item in enumerate(tries):
        legacy = index > 0
        head, under, rest = item.partition("_")
        candidates = []
        if under and head in schema.spaces:
            candidates.append(head + "." + rest)
        if space in schema.spaces:
            candidates.append(space + "." + item)
        for full in candidates:
            if schema.entry(full) is not None:
                return full, False, legacy
            if full in schema.types:
                return full, True, legacy
        if schema.entry(item) is not None:
            return item, False, legacy
        if not concrete and item in schema.types:
            return item, True, legacy
        if space and len(schema.shorts.get(item, ())) == 1:
            return schema.shorts[item][0], False, legacy
    return None


def java_name(name):
    return "TL_" + name.replace(".", "_")


def is_method(name):
    return name in load().methods


def match_methods(pattern, substring=False):
    schema = load()
    text = str(pattern or "")
    if not text:
        return []
    if substring:
        return [name for name in schema.methods if text in java_name(name) or text in name]
    direct = find(text)
    if direct is not None and direct[0] in schema.methods:
        return [direct[0]]
    short = text[3:] if text.startswith("TL_") else text
    if short in schema.shorts:
        return list(schema.shorts[short])
    parts = re.split(r"[.$]", text)
    if len(parts) > 1:
        nested = find(parts[-1], parts[-2])
        if nested is not None and nested[0] in schema.methods:
            return [nested[0]]
    return []


def match_types(pattern, substring, types):
    schema = load()
    text = str(pattern or "")
    if not text:
        return []
    names = [name for kind in types for name in schema.types.get(kind, ())]
    if substring:
        return [name for name in names if text in java_name(name)]
    return [name for name in names if text in (java_name(name), name)]


def type_fields(kind):
    schema = load()
    out = {}
    for name in schema.types.get(kind, ()):
        for field in schema.names[name].fields:
            if field.name not in out:
                out[field.name] = field.describe()
    return list(out.values())
