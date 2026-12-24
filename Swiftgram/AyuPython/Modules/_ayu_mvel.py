import re
import _ayu_java
from _ayu_java import ArrayList, HashMap, JavaClass, JavaObject, class_of, is_phantom, phantom, register

_TOKEN = re.compile(r"\s+|//[^\n]*|/\*.*?\*/|(?P<number>0[xX][0-9a-fA-F]+[lL]?|\d+\.\d+(?:[eE][+-]?\d+)?[fFdDB]?|\d+(?:[eE][+-]?\d+)?[lLfFdDBI]?)|(?P<name>[A-Za-z_$][\w$]*)|(?P<text>\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')|(?P<mark>>>>=?|<<=|>>=|\*\*|<<|>>|&&|\|\||==|!=|<=|>=|~=|\+\+|--|\+=|-=|\*=|/=|%=|&=|\|=|\^=|->|[-+*/%<>!=~&|^#.,;:?\[\](){}@])", re.S)
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "0": "\0"}
_WORDS = {"instanceof", "is", "contains", "in", "and", "or", "not", "soundslike", "strsim", "convertable_to", "if", "else", "return", "new", "isdef"}
_CONSTANTS = {"null": None, "nil": None, "None": None, "empty": None, "true": True, "false": False, "True": True, "False": False}
_LANG = ("String", "CharSequence", "Integer", "Long", "Boolean", "Short", "Character", "Double", "Float", "Byte", "Number", "Math", "StrictMath", "Object", "Class", "System", "Thread", "StringBuilder", "StringBuffer", "Exception", "RuntimeException", "Runtime")
_UTIL = ("ArrayList", "HashMap", "HashSet", "LinkedHashMap", "LinkedList", "List", "Map", "Set", "Arrays", "Collections", "Date", "Locale", "UUID", "Random", "Objects")
_KINDS = {"int": int, "long": int, "short": int, "byte": int, "char": str, "boolean": bool, "float": float, "double": float}


class MvelError(Exception):
    pass


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    def __init__(self, value):
        self.value = value


def show(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _plain(value):
    return value.target if isinstance(value, JavaClass) else value


def _number(value):
    if value is None or is_phantom(value):
        return 0
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        try:
            return int(value)
        except (TypeError, ValueError):
            return float(value)
    return value


def _divide(left, right):
    left, right = _number(left), _number(right)
    if isinstance(left, int) and isinstance(right, int):
        if right == 0:
            raise ZeroDivisionError("/ by zero")
        return left // right if left % right == 0 else left / right
    return left / right if right else (float("nan") if not left else float("inf") if left > 0 else float("-inf"))


def _remainder(left, right):
    import math
    left, right = _number(left), _number(right)
    return int(math.fmod(left, right)) if isinstance(left, int) and isinstance(right, int) else math.fmod(left, right)


def _add(left, right):
    if isinstance(left, str) or isinstance(right, str):
        return show(left) + show(right)
    if isinstance(left, list) and isinstance(right, (list, tuple)):
        return ArrayList(list(left) + list(right))
    return _number(left) + _number(right)


def _same(left, right):
    if left is None or right is None:
        return (left is None or is_phantom(left)) and (right is None or is_phantom(right))
    return left == right


def _ordered(left, right, test):
    if left is None or right is None or is_phantom(left) or is_phantom(right):
        return False
    try:
        return bool(test(left, right))
    except TypeError:
        return bool(test(_number(left), _number(right)))


def _instance(value, target):
    target = _plain(target)
    if value is None or target is None:
        return False
    try:
        if isinstance(value, target):
            return True
    except TypeError:
        pass
    path = getattr(target, "_path", "")
    if path in ("java.lang.Object", "java.lang.CharSequence") and isinstance(value, str):
        return True
    kinds = {"java.lang.String": str, "java.lang.Integer": int, "java.lang.Long": int, "java.lang.Boolean": bool, "java.lang.Double": float, "java.lang.Float": float, "java.lang.Number": (int, float), "java.util.List": list, "java.util.Map": dict, "java.util.Set": (set, frozenset), "java.util.Collection": (list, set, tuple)}
    wanted = kinds.get(path)
    if wanted is None:
        return path == "java.lang.Object"
    return isinstance(value, wanted) and (wanted is bool or not isinstance(value, bool))


def _within(value, items):
    if items is None or is_phantom(items):
        return False
    if isinstance(items, str):
        return show(value) in items
    return value in items


def _similar(left, right):
    import difflib
    return difflib.SequenceMatcher(None, show(left), show(right)).ratio()


def _soundex(value):
    codes = {letter: digit for letters, digit in (("BFPV", "1"), ("CGJKQSXZ", "2"), ("DT", "3"), ("L", "4"), ("MN", "5"), ("R", "6")) for letter in letters}
    letters = [letter for letter in show(value).upper() if letter.isalpha()]
    if not letters:
        return ""
    out = letters[0]
    last = codes.get(letters[0])
    for letter in letters[1:]:
        code = codes.get(letter)
        if code is not None and code != last:
            out += code
        if letter not in "HW":
            last = code
    return (out + "000")[:4]


def _index_of(value, other, start=0):
    return value.find(chr(other) if isinstance(other, int) else str(other), int(start))


def _hash(value):
    out = 0
    for unit in value.encode("utf-16-le")[::2] if value.isascii() else [int.from_bytes(value.encode("utf-16-le")[at:at + 2], "little") for at in range(0, len(value.encode("utf-16-le")), 2)]:
        out = (31 * out + unit) & 0xffffffff
    return out - 0x100000000 if out & 0x80000000 else out


def _java_split(value, pattern, limit=0):
    parts = re.split(str(pattern), value, maxsplit=max(0, int(limit) - 1)) if value else [value]
    if not limit:
        while len(parts) > 1 and not parts[-1]:
            parts.pop()
    return ArrayList(parts)


def _swap(replacement):
    return re.sub(r"\$(\d+)", r"\\\1", str(replacement))


TEXT = {
    "equals": lambda value, other: isinstance(other, str) and value == other,
    "contentEquals": lambda value, other: value == str(other),
    "equalsIgnoreCase": lambda value, other: other is not None and value.lower() == str(other).lower(),
    "contains": lambda value, other: str(other) in value,
    "startsWith": lambda value, other, start=0: value.startswith(str(other), int(start)),
    "endsWith": lambda value, other: value.endswith(str(other)),
    "length": len,
    "isEmpty": lambda value: not value,
    "isBlank": lambda value: not value.strip(),
    "toLowerCase": lambda value, *args: value.lower(),
    "toUpperCase": lambda value, *args: value.upper(),
    "trim": lambda value: value.strip(),
    "strip": lambda value: value.strip(),
    "stripLeading": lambda value: value.lstrip(),
    "stripTrailing": lambda value: value.rstrip(),
    "indexOf": _index_of,
    "lastIndexOf": lambda value, other: value.rfind(chr(other) if isinstance(other, int) else str(other)),
    "substring": lambda value, start, end=None: value[int(start):None if end is None else int(end)],
    "subSequence": lambda value, start, end: value[int(start):int(end)],
    "charAt": lambda value, index: value[int(index)],
    "codePointAt": lambda value, index: ord(value[int(index)]),
    "concat": lambda value, other: value + str(other),
    "replace": lambda value, old, new: value.replace(str(old), str(new)),
    "replaceAll": lambda value, old, new: re.sub(str(old), _swap(new), value),
    "replaceFirst": lambda value, old, new: re.sub(str(old), _swap(new), value, count=1),
    "matches": lambda value, other: re.fullmatch(str(other), value) is not None,
    "split": _java_split,
    "toCharArray": lambda value: ArrayList(value),
    "getBytes": lambda value, *args: ArrayList([unit - 256 if unit > 127 else unit for unit in value.encode("utf-8")]),
    "repeat": lambda value, count: value * int(count),
    "compareTo": lambda value, other: (value > other) - (value < other),
    "compareToIgnoreCase": lambda value, other: (value.lower() > other.lower()) - (value.lower() < other.lower()),
    "intern": lambda value: value,
    "toString": lambda value: value,
    "hashCode": _hash
}
NUMBER = {
    "intValue": int,
    "longValue": int,
    "shortValue": int,
    "byteValue": int,
    "floatValue": float,
    "doubleValue": float,
    "booleanValue": bool,
    "charValue": lambda value: value,
    "toString": show,
    "equals": lambda value, other: value == other,
    "compareTo": lambda value, other: (value > other) - (value < other),
    "hashCode": int,
    "isNaN": lambda value: value != value
}
LIST = {
    "size": len,
    "length": len,
    "isEmpty": lambda value: not value,
    "get": lambda value, index: value[int(index)],
    "contains": lambda value, item: item in value,
    "indexOf": lambda value, item: value.index(item) if item in value else -1,
    "toString": lambda value: "[" + ", ".join(show(item) for item in value) + "]",
    "add": lambda value, *args: value.insert(int(args[0]), args[1]) if len(args) == 2 else value.append(args[0]) or True,
    "addAll": lambda value, items: value.extend(items) or True,
    "set": lambda value, index, item: value.__setitem__(int(index), item),
    "remove": lambda value, item: value.pop(item) if isinstance(item, int) and not isinstance(item, bool) else (value.remove(item) or True if item in value else False),
    "clear": lambda value: value.clear()
}
MAP = {
    "size": len,
    "isEmpty": lambda value: not value,
    "get": lambda value, key: value.get(key),
    "getOrDefault": lambda value, key, default: value.get(key, default),
    "put": lambda value, key, item: value.__setitem__(key, item),
    "putAll": lambda value, items: value.update(items),
    "containsKey": lambda value, key: key in value,
    "containsValue": lambda value, item: item in value.values(),
    "remove": lambda value, key: value.pop(key, None),
    "keySet": lambda value: list(value),
    "values": lambda value: list(value.values()),
    "clear": lambda value: value.clear(),
    "toString": lambda value: "{" + ", ".join(show(key) + "=" + show(item) for key, item in value.items()) + "}"
}


def _table(value):
    if isinstance(value, str):
        return TEXT
    if isinstance(value, (bool, int, float)):
        return NUMBER
    if isinstance(value, JavaObject):
        return None
    if isinstance(value, dict):
        return MAP
    if isinstance(value, (list, tuple, set, frozenset, bytes, bytearray)):
        return LIST
    return None


def call(value, name, args):
    if value is None:
        raise MvelError("null has no method " + name)
    found = getattr(value, name, None) if not isinstance(value, (str, int, float)) else None
    if not callable(found) or is_phantom(found):
        table = _table(value)
        if table is not None and name in table:
            return table[name](value, *args)
        if isinstance(value, (str, int, float)):
            found = getattr(value, name, None)
        if name == "equals" and len(args) == 1:
            return value == args[0]
        if name == "getClass":
            return class_of(value)
    if found is None:
        raise MvelError("no method " + name + " in " + str(getattr(value, "_path", type(value).__name__)))
    return found(*args) if callable(found) else None


def read(value, name):
    if value is None:
        raise MvelError("null has no property " + name)
    if isinstance(value, dict) and name in value:
        return value[name]
    if name == "class":
        return class_of(value)
    if name == "length" and isinstance(value, (list, tuple, bytes, bytearray)):
        return len(value)
    found = getattr(value, name, None)
    if found is not None and not is_phantom(found):
        table = _table(value)
        if table is not None and name in table and callable(found) and getattr(found, "__self__", None) is value:
            return call(value, name, [])
        return found
    table = _table(value)
    if table is not None and name in table:
        return table[name](value)
    if not isinstance(value, type):
        for prefix in ("get", "is"):
            getter = getattr(value, prefix + name[:1].upper() + name[1:], None)
            if callable(getter) and not is_phantom(getter):
                return getter()
    return found


def write(value, name, item):
    if value is None:
        raise MvelError("null has no property " + name)
    if isinstance(value, dict) and not isinstance(value, JavaObject):
        value[name] = item
        return
    value = _plain(value)
    if not isinstance(value, type) and name not in getattr(value, "__dict__", {}):
        setter = getattr(value, "set" + name[:1].upper() + name[1:], None)
        if callable(setter) and not is_phantom(setter):
            setter(item)
            return
    setattr(value, name, item)


def item_of(value, key):
    if value is None:
        return None
    if isinstance(value, dict):
        return value.get(key)
    try:
        return value[int(key) if isinstance(key, float) else key]
    except (KeyError, IndexError, TypeError):
        getter = getattr(value, "get", None)
        if callable(getter) and not is_phantom(getter):
            return getter(key)
        raise


def convert(value, target):
    target = _plain(target)
    if value is None or target is None:
        return value
    name = target if isinstance(target, str) else getattr(target, "_path", getattr(target, "__name__", ""))
    name = str(name).rsplit(".", 1)[-1].lower()
    if name in ("str", "string", "charsequence"):
        return show(value)
    if name in ("bool", "boolean", "jboolean"):
        return value.lower() == "true" if isinstance(value, str) else bool(value)
    if name in ("int", "integer", "long", "short", "byte", "jint", "jlong", "jshort", "jbyte"):
        return int(float(value)) if isinstance(value, str) else int(value)
    if name in ("float", "double", "jfloat", "jdouble", "number"):
        return float(value)
    return value


class Scope:
    __slots__ = ("values", "parent", "this", "imports", "lenient")

    def __init__(self, values=None, parent=None, this=None, lenient=False):
        self.values = values if values is not None else {}
        self.parent = parent
        self.this = this if parent is None else parent.this
        self.imports = {} if parent is None else parent.imports
        self.lenient = lenient if parent is None else parent.lenient

    def holder(self, name):
        scope = self
        while scope is not None:
            if name in scope.values:
                return scope.values
            scope = scope.parent
        return None

    def get(self, name):
        holder = self.holder(name)
        if holder is not None:
            return holder[name]
        this = self.this
        if this is not None and not is_phantom(this) and name != "this":
            if isinstance(this, dict) and name in this:
                return this[name]
            if hasattr(this, name) or hasattr(this, "get" + name[:1].upper() + name[1:]):
                found = read(this, name)
                if found is not None and not is_phantom(found) or name in getattr(this, "__dict__", {}):
                    return found
        if name == "this":
            return this
        if name in self.imports:
            return self.imports[name]
        found = known(name)
        if found is not None:
            return found
        if self.lenient:
            return None
        raise MvelError("unresolvable property or identifier: " + name)

    def set(self, name, value, own=False):
        holder = None if own else self.holder(name)
        if holder is None:
            holder = self.values
            this = self.this
            if not own and this is not None and not isinstance(this, dict) and name in getattr(this, "__dict__", {}):
                write(this, name, value)
                return
        holder[name] = value


def known(name):
    if name in _LANG:
        return phantom("java.lang." + name)
    if name in _UTIL:
        return phantom("java.util." + name)
    return None


class _Node:
    __slots__ = ("get", "set", "path")

    def __init__(self, get, set=None, path=None):
        self.get = get
        self.set = set
        self.path = path


def _operator(mark):
    return {
        "+": _add,
        "-": lambda left, right: _number(left) - _number(right),
        "*": lambda left, right: _number(left) * _number(right),
        "/": _divide,
        "%": _remainder,
        "**": lambda left, right: float(_number(left) ** _number(right)),
        "&": lambda left, right: left & right if isinstance(left, bool) and isinstance(right, bool) else int(_number(left)) & int(_number(right)),
        "|": lambda left, right: left | right if isinstance(left, bool) and isinstance(right, bool) else int(_number(left)) | int(_number(right)),
        "^": lambda left, right: left ^ right if isinstance(left, bool) and isinstance(right, bool) else int(_number(left)) ^ int(_number(right)),
        "<<": lambda left, right: int(_number(left)) << int(_number(right)),
        ">>": lambda left, right: int(_number(left)) >> int(_number(right)),
        ">>>": lambda left, right: (int(_number(left)) & (0xffffffff if -0x80000000 <= _number(left) < 0x80000000 else 0xffffffffffffffff)) >> int(_number(right)),
        "#": lambda left, right: show(left) + show(right),
        "==": _same,
        "!=": lambda left, right: not _same(left, right),
        "<": lambda left, right: _ordered(left, right, lambda a, b: a < b),
        ">": lambda left, right: _ordered(left, right, lambda a, b: a > b),
        "<=": lambda left, right: _ordered(left, right, lambda a, b: a <= b),
        ">=": lambda left, right: _ordered(left, right, lambda a, b: a >= b),
        "instanceof": _instance,
        "is": _instance,
        "contains": lambda left, right: _within(right, left),
        "in": _within,
        "~=": lambda left, right: left is not None and re.fullmatch(show(right), show(left)) is not None,
        "strsim": _similar,
        "soundslike": lambda left, right: _soundex(left) == _soundex(right),
        "convertable_to": lambda left, right: True
    }[mark]


_LEVELS = (("|",), ("^",), ("&",), ("==", "!=", "~=", "strsim", "soundslike"), ("<", ">", "<=", ">=", "instanceof", "is", "contains", "in", "convertable_to"), ("<<", ">>", ">>>"), ("+", "-", "#"), ("*", "/", "%"), ("**",))


class _Parser:
    def __init__(self, text):
        self.text = text
        self.tokens = []
        self.position = 0
        at = 0
        while at < len(text):
            match = _TOKEN.match(text, at)
            if match is None:
                raise MvelError("unexpected \"" + text[at:at + 10] + "\" in \"" + text[:120] + "\"")
            if match.lastgroup is not None:
                self.tokens.append((match.lastgroup, match.group()))
            at = match.end()

    def peek(self, offset=0):
        at = self.position + offset
        return self.tokens[at][1] if at < len(self.tokens) and self.tokens[at][0] != "text" else (None if at >= len(self.tokens) else "\"")

    def kind(self, offset=0):
        at = self.position + offset
        return self.tokens[at][0] if at < len(self.tokens) else None

    def take(self):
        if self.position >= len(self.tokens):
            raise MvelError("the expression \"" + self.text[:120] + "\" ends too early")
        value = self.tokens[self.position][1]
        self.position += 1
        return value

    def skip(self, mark):
        if self.peek() == mark:
            self.position += 1
            return True
        return False

    def need(self, mark):
        if not self.skip(mark):
            raise MvelError("expected \"" + mark + "\" in \"" + self.text[:120] + "\"")

    def program(self):
        node = self.statements(None)
        if self.position < len(self.tokens):
            raise MvelError("unexpected \"" + str(self.peek()) + "\" in \"" + self.text[:120] + "\"")
        return node

    def statements(self, closing):
        found = []
        while self.position < len(self.tokens) and self.peek() != closing:
            if self.skip(";"):
                continue
            found.append(self.statement())
        if len(found) == 1:
            return found[0]
        steps = tuple(node.get for node in found)

        def run(scope):
            value = None
            for step in steps:
                value = step(scope)
            return value
        return _Node(run)

    def block(self):
        if self.skip("{"):
            node = self.statements("}")
            self.need("}")
        else:
            node = self.statement()
        return node.get

    def statement(self):
        word = self.peek() if self.kind() == "name" else None
        handler = getattr(self, "_s_" + word, None) if word in ("if", "while", "until", "do", "for", "foreach", "return", "break", "continue", "import", "import_static", "def", "function", "with", "var", "switch", "assert", "throw") else None
        if handler is not None and not (word == "def" and self.peek(1) == "("):
            return handler()
        declared = self.declaration()
        if declared is not None:
            return declared
        node = self.expression()
        self.finish()
        return node

    def finish(self):
        if self.position < len(self.tokens) and self.peek() not in (";", "}"):
            before = self.tokens[self.position - 1][1]
            if before != "}":
                raise MvelError("unexpected \"" + str(self.peek()) + "\" in \"" + self.text[:120] + "\"")
        self.skip(";")

    def type_name(self):
        if self.kind() != "name" or self.peek() in _WORDS:
            return None
        parts = [self.take()]
        while self.peek() == "." and self.kind(1) == "name":
            self.take()
            parts.append(self.take())
        if self.peek() == "<":
            depth = 0
            start = self.position
            while self.position < len(self.tokens):
                mark = self.take()
                if mark == "<":
                    depth += 1
                elif mark in (">", ">>", ">>>"):
                    depth -= len(mark)
                    if depth <= 0:
                        break
                elif self.tokens[self.position - 1][0] != "name" and mark not in (",", ".", "?", "[", "]"):
                    self.position = start
                    return None
        while self.peek() == "[" and self.peek(1) == "]":
            self.position += 2
            parts.append("[]")
        return parts

    def declaration(self):
        start = self.position
        parts = self.type_name()
        if parts is None or self.kind() != "name" or self.peek() in _WORDS or self.peek(1) not in ("=", ";", None, "}"):
            self.position = start
            return None
        name = self.take()
        return self.assigned(name, parts[-1])

    def assigned(self, name, kind=None):
        value = self.expression() if self.skip("=") else None
        self.finish()
        cast = _KINDS.get(kind)

        def run(scope):
            found = value.get(scope) if value is not None else ({int: 0, float: 0.0, bool: False}.get(cast))
            if cast in (int, float) and found is not None and not isinstance(found, str):
                found = cast(_number(found))
            scope.set(name, found, True)
            return found
        return _Node(run)

    def _s_var(self):
        self.take()
        return self.assigned(self.take())

    def _s_if(self):
        self.take()
        self.need("(")
        test = self.expression().get
        self.need(")")
        body = self.block()
        other = None
        self.skip(";") if self.peek(1) == "else" else None
        if self.skip("else"):
            other = self._s_if().get if self.peek() == "if" else self.block()
        return _Node(lambda scope: body(Scope(None, scope)) if test(scope) else (other(Scope(None, scope)) if other is not None else None))

    def loop(self, body, scope):
        try:
            body(Scope(None, scope))
        except _Continue:
            pass

    def _s_while(self):
        wanted = self.take() == "while"
        self.need("(")
        test = self.expression().get
        self.need(")")
        body = self.block()

        def run(scope):
            try:
                while bool(test(scope)) is wanted:
                    self.loop(body, scope)
            except _Break:
                pass
        return _Node(run)

    _s_until = _s_while

    def _s_do(self):
        self.take()
        body = self.block()
        wanted = self.take() == "while"
        self.need("(")
        test = self.expression().get
        self.need(")")
        self.skip(";")

        def run(scope):
            try:
                while True:
                    self.loop(body, scope)
                    if bool(test(scope)) is not wanted:
                        break
            except _Break:
                pass
        return _Node(run)

    def _s_for(self):
        self.take()
        self.need("(")
        start = self.position
        parts = self.type_name()
        name = self.take() if parts is not None and self.kind() == "name" and self.peek(1) in (":", "in") else (parts[0] if parts is not None and len(parts) == 1 and self.peek() in (":", "in") else None)
        if name is not None:
            self.take()
            items = self.expression().get
            self.need(")")
            body = self.block()

            def each(scope):
                source = items(scope)
                source = range(1, source + 1) if isinstance(source, int) else (() if source is None else source)
                try:
                    for item in list(source):
                        self.loop(body, Scope({name: item}, scope))
                except _Break:
                    pass
            return _Node(each)
        self.position = start
        first = None if self.skip(";") else self.statement().get
        test = None if self.peek() == ";" else self.expression().get
        self.need(";")
        steps = []
        while self.peek() != ")":
            steps.append(self.expression().get)
            self.skip(",")
        self.need(")")
        body = self.block()

        def run(scope):
            inner = Scope(None, scope)
            if first is not None:
                first(inner)
            try:
                while test is None or test(inner):
                    self.loop(body, inner)
                    for step in steps:
                        step(inner)
            except _Break:
                pass
        return _Node(run)

    _s_foreach = _s_for

    def _s_return(self):
        self.take()
        value = None if self.peek() in (";", "}", None) else self.expression().get
        self.finish()

        def run(scope):
            raise _Return(value(scope) if value is not None else None)
        return _Node(run)

    def _s_break(self):
        self.take()
        self.skip(";")

        def run(scope):
            raise _Break()
        return _Node(run)

    def _s_continue(self):
        self.take()
        self.skip(";")

        def run(scope):
            raise _Continue()
        return _Node(run)

    def _s_assert(self):
        self.take()
        test = self.expression().get
        self.finish()

        def run(scope):
            if not test(scope):
                raise MvelError("assertion failed")
            return True
        return _Node(run)

    def _s_throw(self):
        self.take()
        value = self.expression().get
        self.finish()

        def run(scope):
            error = value(scope)
            raise error if isinstance(error, BaseException) else MvelError(show(error))
        return _Node(run)

    def _s_import(self):
        self.take()
        self.skip("static")
        parts = [self.take()]
        while self.skip("."):
            parts.append(self.take())
        self.finish()
        path = ".".join(parts)

        def run(scope):
            if not path.endswith(".*"):
                scope.imports[parts[-1]] = phantom(path)
        return _Node(run)

    _s_import_static = _s_import

    def names(self):
        found = []
        self.need("(")
        while not self.skip(")"):
            parts = self.type_name()
            found.append(self.take() if self.kind() == "name" else parts[0])
            self.skip(",")
        return found

    def function(self, name, names, body):
        def make(scope):
            def fn(*args):
                inner = Scope(dict(zip(names, args)), scope)
                try:
                    return body(inner)
                except _Return as found:
                    return found.value
            fn.__name__ = name or "lambda"
            if name is not None:
                scope.set(name, fn, True)
            return fn
        return _Node(make)

    def _s_def(self):
        self.take()
        name = self.take()
        names = self.names() if self.peek() == "(" else []
        return self.function(name, names, self.block())

    _s_function = _s_def

    def _s_with(self):
        self.take()
        self.need("(")
        target = self.expression().get
        self.need(")")
        return _Node(self.inner(target))

    def inner(self, target):
        self.need("{")
        steps = []
        while not self.skip("}"):
            if self.kind() == "name" and self.peek(1) in ("=", "+=", "-="):
                name = self.take()
                mark = self.take()
                value = self.ternary().get
                steps.append((name, mark, value))
            else:
                steps.append((None, None, self.ternary().get))
            self.skip(",") or self.skip(";")

        def run(scope):
            subject = target(scope)
            for name, mark, value in steps:
                if name is None:
                    inner = Scope(None, scope)
                    inner.this = subject
                    value(inner)
                else:
                    found = value(scope)
                    write(subject, name, found if mark == "=" else _operator(mark[0])(read(subject, name), found))
            return subject
        return run

    def expression(self):
        node = self.ternary()
        mark = self.peek()
        if mark in ("=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=", ">>>=") and self.kind() == "mark":
            if node.set is None:
                raise MvelError("cannot assign in \"" + self.text[:120] + "\"")
            self.take()
            value = self.expression().get
            store = node.set
            if mark == "=":
                def assign(scope):
                    found = value(scope)
                    store(scope, found)
                    return found
                return _Node(assign)
            action = _operator(mark[:-1])
            old = node.get

            def change(scope):
                found = action(old(scope), value(scope))
                store(scope, found)
                return found
            return _Node(change)
        return node

    def ternary(self):
        node = self.either()
        if self.peek() == "?" and self.kind() == "mark":
            self.take()
            test = node.get
            left = self.ternary().get
            self.need(":")
            right = self.ternary().get
            return _Node(lambda scope: left(scope) if test(scope) else right(scope))
        return node

    def either(self):
        node = self.both()
        while self.peek() in ("||", "or"):
            word = self.take()
            left, right = node.get, self.both().get
            node = _Node((lambda left, right: lambda scope: bool(left(scope)) or bool(right(scope)))(left, right) if word == "||" else (lambda left, right: lambda scope: self.first(left(scope), right, scope))(left, right))
        return node

    @staticmethod
    def first(value, other, scope):
        if isinstance(value, bool):
            return value or bool(other(scope))
        return value if value not in (None, "", 0) and not is_phantom(value) else other(scope)

    def both(self):
        node = self.level(0)
        while self.peek() in ("&&", "and"):
            self.take()
            left, right = node.get, self.level(0).get
            node = _Node((lambda left, right: lambda scope: bool(left(scope)) and bool(right(scope)))(left, right))
        return node

    def level(self, index):
        if index == len(_LEVELS):
            return self.unary()
        node = self.level(index + 1)
        while self.peek() in _LEVELS[index] and not (self.peek() == "in" and self.kind(1) is None):
            action = _operator(self.take())
            left, right = node.get, self.level(index + 1).get
            node = _Node((lambda left, right, action: lambda scope: action(left(scope), right(scope)))(left, right, action))
        return node

    def unary(self):
        mark = self.peek() if self.kind() in ("mark", "name") else None
        if mark in ("!", "not"):
            self.take()
            value = self.unary().get
            return _Node(lambda scope: not value(scope))
        if mark in ("-", "+", "~"):
            self.take()
            value = self.unary().get
            if mark == "-":
                return _Node(lambda scope: -_number(value(scope)))
            return _Node(value if mark == "+" else lambda scope: ~int(_number(value(scope))))
        if mark in ("++", "--"):
            self.take()
            node = self.unary()
            return self.step(node, 1 if mark == "++" else -1, False)
        node = self.postfix(self.atom())
        if self.peek() in ("++", "--") and node.set is not None:
            return self.step(node, 1 if self.take() == "++" else -1, True)
        return node

    @staticmethod
    def step(node, amount, after):
        if node.set is None:
            raise MvelError("cannot change this value")

        def run(scope):
            old = _number(node.get(scope))
            node.set(scope, old + amount)
            return old if after else old + amount
        return _Node(run)

    def arguments(self, closing):
        out = []
        while not self.skip(closing):
            out.append(self.expression().get)
            if self.peek() != closing:
                self.need(",")
        return tuple(out)

    def postfix(self, node):
        while True:
            mark = self.peek() if self.kind() == "mark" else None
            if mark == ".":
                self.take()
                if self.peek() == "{":
                    node = _Node(self.inner(node.get))
                    continue
                safe = self.skip("?")
                node = self.member(node, self.take(), safe)
            elif mark == "?" and self.peek(1) == "." and self.kind(2) == "name":
                self.position += 2
                node = self.member(node, self.take(), True)
            elif mark == "[":
                self.take()
                node = self.item(node, self.expression().get)
                self.need("]")
            elif mark == "(" and node.path is None:
                self.take()
                node = _Node((lambda target, args: lambda scope: target(scope)(*[arg(scope) for arg in args]))(node.get, self.arguments(")")))
            else:
                return node

    @staticmethod
    def item(node, key):
        target = node.get
        return _Node(lambda scope: item_of(target(scope), key(scope)), lambda scope, value: target(scope).__setitem__(key(scope), value))

    def member(self, node, name, safe):
        target = node.get
        if self.peek() == "(" and self.kind() == "mark":
            self.take()
            args = self.arguments(")")

            def invoke(scope):
                subject = target(scope)
                if subject is None and (safe or scope.lenient):
                    return None
                return call(subject, name, [arg(scope) for arg in args])
            return _Node(invoke)

        def load(scope):
            subject = target(scope)
            if subject is None and (safe or scope.lenient):
                return None
            return read(subject, name)
        return _Node(load, lambda scope, value: write(target(scope), name, value))

    def atom(self):
        kind = self.kind()
        token = self.take()
        if kind == "number":
            value = self.number(token)
            return _Node(lambda scope: value)
        if kind == "text":
            value = re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda match: chr(int(match.group(1)[1:], 16)) if match.group(1)[0] == "u" and len(match.group(1)) == 5 else _ESCAPES.get(match.group(1), match.group(1)), token[1:-1], flags=re.S)
            return _Node(lambda scope: value)
        if token == "(":
            return self.group()
        if token == "[":
            return self.collection()
        if token == "{":
            items = self.arguments("}")
            return _Node(lambda scope: ArrayList([item(scope) for item in items]))
        if token == "@":
            return self.atom()
        if kind != "name":
            raise MvelError("unexpected \"" + token + "\" in \"" + self.text[:120] + "\"")
        if token == "new":
            return self.creation()
        if token in ("def", "function") and self.peek() == "(":
            return self.function(None, self.names(), self.block())
        if token in _CONSTANTS and self.peek() != "(":
            value = _CONSTANTS[token]
            return _Node(lambda scope: value)
        if token == "isdef":
            name = self.take()
            return _Node(lambda scope: scope.holder(name) is not None)
        if token in _ayu_java.ROOTS and self.peek() == ".":
            return self.path(token)
        if self.peek() == "(" and self.kind() == "mark":
            self.take()
            args = self.arguments(")")

            def invoke(scope):
                values = [arg(scope) for arg in args]
                holder = scope.holder(token)
                if holder is None and scope.this is not None and not isinstance(scope.this, dict) and callable(getattr(scope.this, token, None)) and not is_phantom(getattr(scope.this, token)):
                    return getattr(scope.this, token)(*values)
                return scope.get(token)(*values)
            return _Node(invoke)
        return _Node(lambda scope: scope.get(token), lambda scope, value: scope.set(token, value))

    def path(self, root):
        start = self.position
        parts = [root]
        found = None
        while self.peek() == "." and self.kind(1) == "name":
            self.take()
            parts.append(self.take())
            found = _ayu_java.lookup(".".join(parts))
            if found is not None and isinstance(found, type):
                break
            if parts[-1][:1].isupper():
                found = phantom(".".join(parts))
                break
        end = self.position

        def load(scope):
            holder = scope.holder(root)
            if holder is None:
                return found if found is not None else phantom(".".join(parts))
            value = holder[root]
            for name in parts[1:]:
                value = read(value, name)
            return value
        self.position = end if parts[1:] else start
        return _Node(load)

    @staticmethod
    def number(token):
        if token[:2].lower() == "0x":
            return int(token.rstrip("lL"), 16)
        suffix = token[-1].lower() if token[-1].isalpha() else ""
        body = token[:-1] if suffix else token
        if suffix in ("f", "d") or "." in body or "e" in body.lower():
            return float(body)
        return int(body)

    def group(self):
        start = self.position
        kind = self.type_name()
        if kind is not None and self.peek() == ")" and (kind[0] in _KINDS or kind[-1][:1].isupper() or kind[-1] == "[]") and (self.kind(1) in ("name", "number", "text") and self.peek(1) not in _WORDS or self.peek(1) in ("(", "!")):
            self.take()
            value = self.unary().get
            name = kind[-1]
            return _Node(lambda scope: convert(value(scope), name) if name in _KINDS or name in ("String", "Integer", "Long", "Boolean", "Float", "Double") else value(scope))
        self.position = start
        node = self.projection()
        if node is None:
            self.position = start
            node = self.expression()
            self.need(")")
            node = _Node(node.get)
        return node

    def projection(self):
        try:
            value = self.ternary_plain()
        except MvelError:
            return None
        if self.peek() != "in":
            return None
        self.take()
        source = self.either().get
        test = self.ternary().get if self.skip("if") else None
        if not self.skip(")"):
            return None

        def run(scope):
            out = []
            for item in list(source(scope) or ()):
                inner = Scope({"$": item}, scope)
                if test is not None and not test(inner):
                    continue
                if value.path is not None:
                    out.append(item if value.path == "$" else (call(item, value.path[:-2], []) if value.path.endswith("()") else read(item, value.path)))
                    continue
                inner.this = item
                out.append(value.get(inner))
            return ArrayList(out)
        plain = value.path in ("$",) or value.path is not None
        return _Node(run) if plain or test is not None else None

    def ternary_plain(self):
        if self.kind() == "name" and self.peek(1) == "in":
            name = self.take()
            return _Node(lambda scope: scope.get(name), None, name)
        if self.kind() == "name" and self.peek(1) == "(" and self.peek(2) == ")" and self.peek(3) == "in":
            name = self.take()
            self.position += 2
            return _Node(lambda scope: scope.get(name), None, name + "()")
        return self.level(5)

    def collection(self):
        if self.skip(":"):
            self.need("]")
            return _Node(lambda scope: HashMap())
        keys = []
        values = []
        while not self.skip("]"):
            keys.append(self.either().get)
            if self.skip(":"):
                values.append(self.ternary().get)
            elif self.peek() == "?":
                self.take()
                test = keys.pop()
                left = self.ternary().get
                self.need(":")
                right = self.ternary().get
                keys.append((lambda test, left, right: lambda scope: left(scope) if test(scope) else right(scope))(test, left, right))
            if self.peek() != "]":
                self.need(",")
        if values:
            return _Node(lambda scope: HashMap({key(scope): value(scope) for key, value in zip(keys, values)}))
        return _Node(lambda scope: ArrayList([key(scope) for key in keys]))

    def creation(self):
        parts = [self.take()]
        while self.peek() == "." and self.kind(1) == "name":
            self.take()
            parts.append(self.take())
        if self.peek() == "<":
            while self.take() not in (">", ">>"):
                pass
        name = ".".join(parts)

        def resolve(scope):
            return phantom(name) if len(parts) > 1 else scope.get(name)
        if self.skip("["):
            if self.skip("]"):
                self.need("{")
                items = self.arguments("}")
                return _Node(lambda scope: ArrayList([item(scope) for item in items]))
            count = self.expression().get
            self.need("]")
            blank = {int: 0, float: 0.0, bool: False}.get(_KINDS.get(name))
            return _Node(lambda scope: ArrayList([blank] * int(count(scope))))
        self.need("(")
        args = self.arguments(")")
        return _Node(lambda scope: _plain(resolve(scope))(*[arg(scope) for arg in args]))


class Script:
    __slots__ = ("text", "body")

    def __init__(self, text):
        self.text = str(text)
        self.body = _Parser(self.text).program().get

    def run(self, values=None, this=None, lenient=False):
        try:
            return self.body(Scope(values, None, this, lenient))
        except _Return as found:
            return found.value
        except (_Break, _Continue):
            return None


_scripts = {}


def compiled(text):
    if isinstance(text, Script):
        return text
    text = str(text)
    found = _scripts.get(text)
    if found is None:
        if len(_scripts) > 512:
            _scripts.clear()
        found = _scripts[text] = Script(text)
    return found


def execute(text, values=None, this=None, to_type=None):
    return convert(compiled(text).run(values, this), to_type)


def condition(text, values):
    import _ayu
    try:
        return compiled(text).run(dict(values), None, True)
    except Exception as error:
        _ayu.log("warn", "Condition \"" + str(text)[:200] + "\": " + str(error))
        return True


def _split(args):
    this = None
    values = None
    target = None
    for item in args:
        if isinstance(item, _Factory):
            values = item.values
        elif isinstance(item, dict):
            values = item
        elif isinstance(item, (JavaClass, type)):
            target = item
        elif item is not None:
            this = item
    return this, values, target


class _Factory(JavaObject):
    _path = "org.mvel2.integration.impl.MapVariableResolverFactory"

    def __init__(self, values=None, *args):
        self.values = values if values is not None else HashMap()

    def createVariable(self, name, value, *args):
        self.values[str(name)] = value

    def isResolveable(self, name):
        return str(name) in self.values

    def getVariableResolver(self, name):
        return self.values.get(str(name))


class MVEL(JavaObject):
    _path = "org.mvel2.MVEL"

    @staticmethod
    def eval(text, *args):
        this, values, target = _split(args)
        return execute(text, values, this, target)

    @staticmethod
    def evalToBoolean(text, *args):
        return bool(MVEL.eval(text, *args))

    @staticmethod
    def evalToString(text, *args):
        return show(MVEL.eval(text, *args))

    @staticmethod
    def compileExpression(text, *args):
        return Script("".join(text) if isinstance(text, (list, tuple)) else text)

    compileGetExpression = compileExpression

    @staticmethod
    def executeExpression(script, *args):
        return MVEL.eval(script, *args)

    @staticmethod
    def executeSetExpression(script, this, *args):
        return MVEL.eval(script, this, *args)

    @staticmethod
    def getProperty(name, this):
        return execute(name, None, this)

    @staticmethod
    def setProperty(this, name, value):
        execute(str(name) + " = __value", {"__value": value}, this)

    @staticmethod
    def analyze(text, *args):
        Script(text)


class _Context(JavaObject):
    _path = "org.mvel2.ParserContext"

    def __init__(self, *args):
        self.imports = HashMap()

    def addImport(self, name, value=None):
        value = name if value is None else value
        self.imports[str(name) if value is not name else getattr(_plain(name), "__name__", str(name))] = value

    def addPackageImport(self, *args):
        pass

    addInput = addPackageImport
    addVariable = addPackageImport
    setStrictTypeEnforcement = addPackageImport
    setStrongTyping = addPackageImport


def template(text, values=None, this=None):
    out = []
    at = 0
    text = str(text)
    for match in re.finditer(r"@\{((?:[^{}\"']|\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|\{[^{}]*\})*)\}", text):
        out.append(text[at:match.start()])
        out.append(show(execute(match.group(1), values, this)))
        at = match.end()
    return "".join(out) + text[at:]


class _Templates(JavaObject):
    _path = "org.mvel2.templates.TemplateRuntime"

    @staticmethod
    def eval(text, *args):
        this, values, target = _split(args)
        return template(text, values, this)


class _TemplateCompiler(JavaObject):
    _path = "org.mvel2.templates.TemplateCompiler"

    @staticmethod
    def compileTemplate(text, *args):
        return str(text)


_Templates.execute = _Templates.eval

register({
    "org.mvel2.MVEL": MVEL,
    "org.mvel2.ParserContext": _Context,
    "org.mvel2.integration.impl.MapVariableResolverFactory": _Factory,
    "org.mvel2.templates.TemplateRuntime": _Templates,
    "org.mvel2.templates.TemplateCompiler": _TemplateCompiler
})
for name in ("CompileException", "PropertyAccessException", "UnresolveablePropertyException"):
    register({"org.mvel2." + name: MvelError})
