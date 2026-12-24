import calendar
import email.utils
import re
import struct
import threading

import _ayu
import _ayu_fs
import _ayu_jlang
import _ayu_jutil
import _ayu_threads
from _ayu_java import ArrayList, Entry, HashMap, HashSet, JavaClass, JavaObject, implements, is_phantom, java_enum, lookup, notify, phantom, provide, real, register
from _ayu_jlang import EOFException, IOException, InputStream, OutputStream, Reader, Writer, java_format


def ask(target, name, *args):
    value = getattr(target, name, None)
    if value is not None and not is_phantom(value):
        return value(*args)
    if callable(target) and not is_phantom(target):
        return target(*args)
    return notify(target, name, *args)


def _lambda(path, method, **extras):
    def create(self, body=None):
        self._body = body

    def run(self, *args):
        body = self.__dict__.get("_body")
        return None if body is None else ask(body, method, *args)
    return provide(path, None, **{"__init__": create, method: run, "_method": method, **extras})


Function = _lambda("java.util.function.Function", "apply",
    identity=staticmethod(lambda: Function(lambda value: value)),
    andThen=lambda self, after: Function(lambda value: ask(after, "apply", self.apply(value))),
    compose=lambda self, before: Function(lambda value: self.apply(ask(before, "apply", value))))
UnaryOperator = _lambda("java.util.function.UnaryOperator", "apply",
    identity=staticmethod(lambda: UnaryOperator(lambda value: value)),
    andThen=Function.__dict__["andThen"], compose=Function.__dict__["compose"])
BiFunction = _lambda("java.util.function.BiFunction", "apply",
    andThen=lambda self, after: BiFunction(lambda left, right: ask(after, "apply", self.apply(left, right))))
BinaryOperator = _lambda("java.util.function.BinaryOperator", "apply",
    andThen=BiFunction.__dict__["andThen"],
    minBy=staticmethod(lambda order: BinaryOperator(lambda left, right: left if ask(order, "compare", left, right) <= 0 else right)),
    maxBy=staticmethod(lambda order: BinaryOperator(lambda left, right: left if ask(order, "compare", left, right) >= 0 else right)))


def _predicate(name):
    cls = _lambda("java.util.function." + name, "test")
    cls.negate = lambda self: cls(lambda *args: not self.test(*args))
    cls.and_ = lambda self, other: cls(lambda *args: bool(self.test(*args)) and bool(ask(other, "test", *args)))
    cls.or_ = lambda self, other: cls(lambda *args: bool(self.test(*args)) or bool(ask(other, "test", *args)))
    setattr(cls, "and", cls.and_)
    setattr(cls, "or", cls.or_)
    return cls


Predicate = _predicate("Predicate")
Predicate.isEqual = staticmethod(lambda target: Predicate(lambda value: value == target))
setattr(Predicate, "not", staticmethod(lambda target: Predicate(lambda value: not ask(target, "test", value))))
BiPredicate = _predicate("BiPredicate")
for _name in ("IntPredicate", "LongPredicate", "DoublePredicate"):
    _predicate(_name)


def _consumer(name):
    cls = _lambda("java.util.function." + name, "accept")

    def then(self, after):
        def both(*args):
            self.accept(*args)
            ask(after, "accept", *args)
        return cls(both)
    cls.andThen = then
    return cls


for _name in ("Consumer", "BiConsumer", "IntConsumer", "LongConsumer", "DoubleConsumer", "ObjIntConsumer", "ObjLongConsumer"):
    _consumer(_name)
for _name, _method in {"Supplier": "get", "BooleanSupplier": "getAsBoolean", "IntSupplier": "getAsInt", "LongSupplier": "getAsLong", "DoubleSupplier": "getAsDouble", "IntFunction": "apply", "LongFunction": "apply", "DoubleFunction": "apply", "ToIntFunction": "applyAsInt", "ToLongFunction": "applyAsLong", "ToDoubleFunction": "applyAsDouble", "ToIntBiFunction": "applyAsInt", "ToLongBiFunction": "applyAsLong", "ToDoubleBiFunction": "applyAsDouble", "IntUnaryOperator": "applyAsInt", "IntBinaryOperator": "applyAsInt", "LongUnaryOperator": "applyAsLong", "LongBinaryOperator": "applyAsLong", "DoubleUnaryOperator": "applyAsDouble", "DoubleBinaryOperator": "applyAsDouble", "IntToLongFunction": "applyAsLong", "IntToDoubleFunction": "applyAsDouble"}.items():
    _lambda("java.util.function." + _name, _method)
_lambda("java.util.concurrent.Callable", "call")
_lambda("java.util.concurrent.ThreadFactory", "newThread")
_lambda("androidx.core.util.Consumer", "accept")
_lambda("androidx.core.util.Supplier", "get")
_lambda("androidx.core.util.Predicate", "test")
_lambda("java.io.FileFilter", "accept")
_lambda("java.io.FilenameFilter", "accept")


def _order(left, right):
    return (left > right) - (left < right)


class Comparator(JavaObject):
    _path = "java.util.Comparator"

    def __init__(self, body=None):
        self._body = body

    def compare(self, left, right):
        body = self.__dict__.get("_body")
        return _order(left, right) if body is None else int(ask(body, "compare", left, right) or 0)

    @staticmethod
    def comparing(key, order=None):
        def compare(left, right):
            left, right = ask(key, "apply", left), ask(key, "apply", right)
            return _order(left, right) if real(order) is None else ask(order, "compare", left, right)
        return Comparator(compare)

    @staticmethod
    def _numbered(method):
        return staticmethod(lambda key: Comparator(lambda left, right: _order(ask(key, method, left), ask(key, method, right))))

    @staticmethod
    def naturalOrder():
        return Comparator(_order)

    @staticmethod
    def reverseOrder():
        return Comparator(lambda left, right: _order(right, left))

    @staticmethod
    def nullsFirst(order=None):
        return Comparator(lambda left, right: 0 if left is None and right is None else -1 if left is None else 1 if right is None else _order(left, right) if real(order) is None else ask(order, "compare", left, right))

    @staticmethod
    def nullsLast(order=None):
        return Comparator(lambda left, right: 0 if left is None and right is None else 1 if left is None else -1 if right is None else _order(left, right) if real(order) is None else ask(order, "compare", left, right))

    def reversed(self):
        return Comparator(lambda left, right: self.compare(right, left))

    def _then(self, after):
        return Comparator(lambda left, right: self.compare(left, right) or ask(after, "compare", left, right))

    def thenComparing(self, key, order=None):
        if real(order) is not None or not implements(key, "compare") and _arity(key) == 1:
            return self._then(Comparator.comparing(key, order))
        return self._then(key)

    def thenComparingInt(self, key):
        return self._then(Comparator.comparingInt(key))

    def thenComparingLong(self, key):
        return self._then(Comparator.comparingLong(key))

    def thenComparingDouble(self, key):
        return self._then(Comparator.comparingDouble(key))


def _arity(target):
    code = getattr(getattr(target, "__func__", target), "__code__", None)
    if code is None:
        code = getattr(getattr(type(target), "apply", None), "__code__", None)
        return 1 if code is not None else 2
    return code.co_argcount - (1 if getattr(target, "__self__", None) is not None else 0)


Comparator.comparingInt = Comparator._numbered("applyAsInt")
Comparator.comparingLong = Comparator._numbered("applyAsLong")
Comparator.comparingDouble = Comparator._numbered("applyAsDouble")


class EnumMap(HashMap):
    _path = "java.util.EnumMap"

    def __init__(self, source=None, *args):
        super().__init__(source if isinstance(source, dict) else {})


class EnumSet(HashSet):
    _path = "java.util.EnumSet"

    @staticmethod
    def of(*values):
        flat = []
        for value in values:
            flat.extend(value) if isinstance(value, (list, tuple)) else flat.append(value)
        return EnumSet(flat)

    @staticmethod
    def _values(kind):
        cls = lookup(kind.path) if isinstance(kind, JavaClass) else kind
        return list(cls.values()) if cls is not None and not is_phantom(cls) else []

    @staticmethod
    def noneOf(kind):
        return EnumSet()

    @staticmethod
    def allOf(kind):
        return EnumSet(EnumSet._values(kind))

    @staticmethod
    def copyOf(values):
        return EnumSet(values)

    @staticmethod
    def range(first, last):
        return EnumSet([value for value in EnumSet._values(type(first)) if first.ordinal() <= value.ordinal() <= last.ordinal()])

    @staticmethod
    def complementOf(values):
        first = next(iter(values), None)
        return EnumSet() if first is None else EnumSet([value for value in EnumSet._values(type(first)) if value not in values])


class StringJoiner(JavaObject):
    _path = "java.util.StringJoiner"

    def __init__(self, separator="", prefix="", suffix=""):
        self._parts = None
        self._frame = (str(separator), str(prefix), str(suffix))
        self._empty = None

    def add(self, value):
        self._parts = [*(self._parts or []), str(value)]
        return self

    def setEmptyValue(self, value):
        self._empty = str(value)
        return self

    def merge(self, other):
        if other._parts:
            self.add(other._frame[0].join(other._parts))
        return self

    def toString(self):
        if self._parts is None and self._empty is not None:
            return self._empty
        separator, prefix, suffix = self._frame
        return prefix + separator.join(self._parts or []) + suffix

    def length(self):
        return len(self.toString())


class Formatter(JavaObject):
    _path = "java.util.Formatter"

    def __init__(self, target=None, *args):
        self._target = target if implements(target, "append") else None
        self._text = ""

    def format(self, *args):
        args = list(args)
        if args and isinstance(args[0], _ayu_jlang.Locale):
            args.pop(0)
        values = args[1] if len(args) == 2 and isinstance(args[1], (list, tuple)) else args[1:]
        text = java_format(str(args[0]), list(values))
        if self._target is not None:
            self._target.append(text)
        self._text += text
        return self

    def toString(self):
        return self._text

    def out(self):
        return self._target if self._target is not None else self

    def flush(self):
        pass

    close = flush

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class Currency(JavaObject):
    _path = "java.util.Currency"
    _SIGNS = {"USD": "$", "EUR": "\u20ac", "GBP": "\u00a3", "JPY": "\u00a5", "CNY": "CN\u00a5", "RUB": "\u20bd", "UAH": "\u20b4", "KZT": "\u20b8", "INR": "\u20b9", "TRY": "\u20ba", "KRW": "\u20a9", "ILS": "\u20aa", "PLN": "z\u0142", "CZK": "K\u010d", "GEL": "\u20be", "VND": "\u20ab"}

    def __init__(self, code="USD"):
        self._code = str(code).upper()

    @staticmethod
    def getInstance(value):
        if isinstance(value, _ayu_jlang.Locale):
            return Currency({"RU": "RUB", "UA": "UAH", "US": "USD", "GB": "GBP", "JP": "JPY", "CN": "CNY", "KZ": "KZT", "IN": "INR", "TR": "TRY", "PL": "PLN"}.get(str(value.getCountry()).upper(), "EUR"))
        if not re.fullmatch("[A-Za-z]{3}", str(value)):
            raise phantom("java.lang.IllegalArgumentException")(str(value))
        return Currency(value)

    def getCurrencyCode(self):
        return self._code

    toString = getCurrencyCode
    getDisplayName = lambda self, *args: self._code

    def getSymbol(self, *args):
        return self._SIGNS.get(self._code, self._code)

    def getDefaultFractionDigits(self):
        return 0 if self._code in ("JPY", "KRW", "VND", "CLP", "ISK", "UGX", "PYG") else 3 if self._code in ("KWD", "BHD", "OMR", "JOD", "TND") else 2

    def __eq__(self, other):
        return isinstance(other, Currency) and other._code == self._code

    def __hash__(self):
        return hash(self._code)


class OptionalNumber(_ayu_jlang.Optional):
    _path = "java.util.OptionalInt"

    @staticmethod
    def of(value):
        return OptionalNumber(value)

    @staticmethod
    def empty():
        return OptionalNumber()

    def getAsInt(self):
        return self.get()

    getAsLong = getAsDouble = getAsInt


class Observable(JavaObject):
    _path = "java.util.Observable"

    def __init__(self, *args):
        self._watchers = []
        self._altered = False

    def addObserver(self, observer):
        if observer not in self._watchers:
            self._watchers.append(observer)

    def deleteObserver(self, observer):
        self._watchers = [item for item in self._watchers if item is not observer]

    def deleteObservers(self):
        self._watchers = []

    def countObservers(self):
        return len(self._watchers)

    def setChanged(self):
        self._altered = True

    def clearChanged(self):
        self._altered = False

    def hasChanged(self):
        return self._altered

    def notifyObservers(self, value=None):
        if self._altered:
            self._altered = False
            for item in reversed(list(self._watchers)):
                notify(item, "update", self, value)


class SequenceInputStream(InputStream):
    _path = "java.io.SequenceInputStream"

    def __init__(self, *sources):
        parts = list(sources[0]) if len(sources) == 1 and not isinstance(sources[0], InputStream) else sources
        super().__init__(b"".join(_ayu_jlang._source_bytes(item) for item in parts))


class LineNumberReader(Reader):
    _path = "java.io.LineNumberReader"
    _number = 0

    def readLine(self):
        line = super().readLine()
        if line is not None:
            self._number += 1
        return line

    def getLineNumber(self):
        return self._number

    def setLineNumber(self, value):
        self._number = int(value)


class CharArrayReader(Reader):
    _path = "java.io.CharArrayReader"

    def __init__(self, source=(), *args):
        super().__init__(b"")
        self.text = "".join(item if isinstance(item, str) else chr(item) for item in source)


class CharArrayWriter(Writer):
    _path = "java.io.CharArrayWriter"

    def __init__(self, *args):
        super().__init__()

    def toCharArray(self):
        return ArrayList(self.text)

    def size(self):
        return len(self.text)

    def reset(self):
        self.text = ""


class PipedInputStream(InputStream):
    _path = "java.io.PipedInputStream"
    _live = True

    def __init__(self, source=None, *args):
        super().__init__(b"")
        self._ready = threading.Condition()
        self._ended = False
        if isinstance(source, PipedOutputStream):
            source.connect(self)

    def connect(self, source):
        source.connect(self)

    def _wait(self):
        with self._ready:
            self._ready.wait_for(lambda: self.at < len(self.data) or self._ended)

    def _feed(self, data):
        with self._ready:
            self.data = self.data[self.at:] + bytes(data)
            self.at = 0
            self._ready.notify_all()

    def _finish(self):
        with self._ready:
            self._ended = True
            self._ready.notify_all()

    def read(self, *args):
        self._wait()
        return super().read(*args)

    def readAllBytes(self):
        with self._ready:
            self._ready.wait_for(lambda: self._ended)
        return super().readAllBytes()


class PipedOutputStream(OutputStream):
    _path = "java.io.PipedOutputStream"

    def __init__(self, sink=None):
        super().__init__()
        self._sink = None
        if isinstance(sink, PipedInputStream):
            self.connect(sink)

    def connect(self, sink):
        self._sink = sink

    def write(self, *args):
        super().write(*args)
        self.flush()

    def flush(self):
        if self._sink is None:
            raise IOException("Pipe not connected")
        self._sink._feed(self.data)
        self.data = bytearray()

    def close(self):
        if self._sink is not None:
            self._sink._finish()


class ObjectOutputStream(OutputStream):
    _path = "java.io.ObjectOutputStream"

    def writeObject(self, value):
        import pickle
        data = pickle.dumps(value)
        self.write(struct.pack(">I", len(data)) + data)

    writeUnshared = writeObject

    def _packed(kind):
        return lambda self, value: self.write(struct.pack(">" + kind, value))

    writeInt, writeLong, writeShort, writeByte = _packed("i"), _packed("q"), _packed("h"), _packed("b")
    writeFloat, writeDouble, writeBoolean = _packed("f"), _packed("d"), _packed("?")

    def writeUTF(self, text):
        data = str(text).encode("utf-8")
        self.write(struct.pack(">H", len(data)) + data)

    def defaultWriteObject(self):
        pass


class ObjectInputStream(InputStream):
    _path = "java.io.ObjectInputStream"

    def _take(self, size):
        if self.available() < size:
            raise EOFException()
        self.at += size
        return bytes(self.data[self.at - size:self.at])

    def readObject(self):
        import pickle
        return pickle.loads(self._take(struct.unpack(">I", self._take(4))[0]))

    readUnshared = readObject

    def _packed(kind):
        return lambda self: struct.unpack(">" + kind, self._take(struct.calcsize(">" + kind)))[0]

    readInt, readLong, readShort, readByte = _packed("i"), _packed("q"), _packed("h"), _packed("b")
    readFloat, readDouble, readBoolean = _packed("f"), _packed("d"), _packed("?")

    def readUTF(self):
        return self._take(struct.unpack(">H", self._take(2))[0]).decode("utf-8", "replace")

    def defaultReadObject(self):
        pass


def _reads(field, key):
    return lambda self: getattr(self, field)[key]


def _writes(field, key):
    return lambda self, value: getattr(self, field).__setitem__(key, value)


def _socket_fault(error):
    if isinstance(error, TimeoutError):
        return _ayu_jlang.SocketTimeoutException(str(error) or "timed out")
    return _ayu_jlang.SocketException(str(error))


class ServerSocket(JavaObject):
    _path = "java.net.ServerSocket"

    def __init__(self, port=None, backlog=50, address=None):
        self._link = None
        self._wait = None
        self._closed = False
        if port is not None:
            self.bind(_ayu_jutil.InetSocketAddress(address.getHostAddress() if real(address) is not None else "0.0.0.0", int(port)), backlog)

    def bind(self, address, backlog=50):
        import socket
        try:
            self._link = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._link.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._link.bind((address.host or "0.0.0.0", int(address.port or 0)))
            self._link.listen(int(backlog) or 50)
            self._link.settimeout(self._wait)
        except OSError as error:
            raise phantom("java.net.BindException")(str(error)) from None
        _ayu.current().scope.register_cleanup(self.close)

    def accept(self):
        try:
            link, place = self._link.accept()
        except (OSError, AttributeError) as error:
            raise _socket_fault(error) from None
        client = _ayu_jutil.Socket()
        client.link = link
        client.place = _ayu_jutil.InetSocketAddress(place[0], place[1])
        return client

    def getLocalPort(self):
        return self._link.getsockname()[1] if self._link is not None else -1

    def getInetAddress(self):
        return _ayu_jutil.InetAddress.getByName(self._link.getsockname()[0])

    def getLocalSocketAddress(self):
        return _ayu_jutil.InetSocketAddress(*self._link.getsockname()[:2])

    def setSoTimeout(self, value):
        self._wait = int(value) / 1000 or None
        if self._link is not None:
            self._link.settimeout(self._wait)

    def setReuseAddress(self, *args):
        pass

    setReceiveBufferSize = setReuseAddress

    def isBound(self):
        return self._link is not None

    def isClosed(self):
        return self._closed

    def close(self):
        if not self._closed:
            self._closed = True
            if self._link is not None:
                self._link.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class DatagramPacket(JavaObject):
    _path = "java.net.DatagramPacket"

    def __init__(self, data=b"", *args):
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        address = next((item for item in args if not isinstance(item, int)), None)
        if isinstance(address, _ayu_jutil.InetAddress):
            address = _ayu_jutil.InetSocketAddress(address.getHostAddress(), numbers.pop())
        self._data = data
        self._offset = numbers[0] if len(numbers) > 1 else 0
        self._length = numbers[-1] if numbers else len(data)
        self._place = address

    def getData(self):
        return self._data

    def getLength(self):
        return self._length

    def getOffset(self):
        return self._offset

    def setLength(self, value):
        self._length = int(value)

    def setData(self, data, *args):
        self._data = data
        self._offset, self._length = (int(args[0]), int(args[1])) if len(args) == 2 else (0, len(data))

    def getAddress(self):
        return _ayu_jutil.InetAddress.getByName(self._place.host) if self._place is not None else None

    def getPort(self):
        return self._place.port if self._place is not None else -1

    def getSocketAddress(self):
        return self._place

    def setSocketAddress(self, value):
        self._place = value

    def setAddress(self, value):
        self._place = _ayu_jutil.InetSocketAddress(value.getHostAddress(), self.getPort())

    def setPort(self, value):
        self._place = _ayu_jutil.InetSocketAddress(self._place.host if self._place is not None else "0.0.0.0", int(value))


class DatagramSocket(JavaObject):
    _path = "java.net.DatagramSocket"

    def __init__(self, port=0, address=None):
        import socket
        host = "0.0.0.0" if real(address) is None else address.getHostAddress()
        if isinstance(port, _ayu_jutil.InetSocketAddress):
            host, port = port.host or "0.0.0.0", port.port
        self._closed = False
        self._target = None
        try:
            self._link = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._link.bind((host, int(real(port, 0) or 0)))
        except OSError as error:
            raise _socket_fault(error) from None
        _ayu.current().scope.register_cleanup(self.close)

    def send(self, packet):
        place = packet._place or self._target
        data = packet._data
        data = bytes(int(item) & 255 for item in data) if isinstance(data, list) else bytes(data)
        try:
            self._link.sendto(data[packet._offset:packet._offset + packet._length], (place.host, int(place.port)))
        except OSError as error:
            raise _socket_fault(error) from None

    def receive(self, packet):
        try:
            data, place = self._link.recvfrom(max(1, len(packet._data) - packet._offset))
        except OSError as error:
            raise _socket_fault(error) from None
        if isinstance(packet._data, (list, bytearray)):
            packet._data[packet._offset:packet._offset + len(data)] = data if isinstance(packet._data, bytearray) else [item - 256 if item > 127 else item for item in data]
        else:
            packet._data = data
        packet._length = len(data)
        packet._place = _ayu_jutil.InetSocketAddress(place[0], place[1])

    def connect(self, address, port=None):
        self._target = address if port is None else _ayu_jutil.InetSocketAddress(address.getHostAddress(), int(port))

    def setSoTimeout(self, value):
        self._link.settimeout(int(value) / 1000 or None)

    def setBroadcast(self, value):
        import socket
        self._link.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1 if value else 0)

    def setReuseAddress(self, *args):
        pass

    def getLocalPort(self):
        return self._link.getsockname()[1] if not self._closed else -1

    def isClosed(self):
        return self._closed

    def close(self):
        if not self._closed:
            self._closed = True
            self._link.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class HttpCookie(JavaObject):
    _path = "java.net.HttpCookie"

    def __init__(self, name="", value=""):
        self._data = {"name": str(name), "value": str(value), "path": None, "domain": None, "maxage": -1, "secure": False, "httponly": False}

    @staticmethod
    def parse(header):
        text = str(header)
        text = text.split(":", 1)[1] if text.lower().startswith(("set-cookie:", "set-cookie2:")) else text
        out = ArrayList()
        for chunk in re.split(r",(?=\s*[^;,=\s]+=)", text):
            parts = [part.strip() for part in chunk.split(";")]
            name, _, value = parts[0].partition("=")
            cookie = HttpCookie(name.strip(), value.strip().strip('"'))
            for part in parts[1:]:
                key, _, value = part.partition("=")
                key = key.strip().lower().replace("-", "")
                if key in ("secure", "httponly"):
                    cookie._data[key] = True
                elif key == "maxage":
                    cookie._data[key] = int(value) if value.strip().lstrip("-").isdigit() else -1
                elif key == "expires" and cookie._data["maxage"] < 0:
                    when = email.utils.parsedate_tz(value)
                    if when is not None:
                        cookie._data["maxage"] = max(0, int(calendar.timegm(when[:6] + (0, 0, 0)) - (when[9] or 0) - _ayu.clock()))
                elif key in ("path", "domain"):
                    cookie._data[key] = value.strip()
            out.append(cookie)
        return out

    def hasExpired(self):
        return self._data["maxage"] == 0

    def toString(self):
        return self._data["name"] + "=" + self._data["value"]


for _name, _key in {"Name": "name", "Value": "value", "Path": "path", "Domain": "domain", "MaxAge": "maxage", "Secure": "secure"}.items():
    setattr(HttpCookie, "get" + _name, _reads("_data", _key))
    setattr(HttpCookie, "set" + _name, _writes("_data", _key))
HttpCookie.isHttpOnly = _reads("_data", "httponly")
HttpCookie.setHttpOnly = _writes("_data", "httponly")


class CookieStore(JavaObject):
    _path = "java.net.CookieStore"

    def __init__(self):
        self._all = []

    def add(self, uri, cookie):
        self._all = [item for item in self._all if (item.getName(), item.getDomain()) != (cookie.getName(), cookie.getDomain())] + [cookie]

    def get(self, uri):
        host = str(getattr(uri, "getHost", lambda: "")() or "")
        return ArrayList([item for item in self._all if not item.getDomain() or host.endswith(item.getDomain().lstrip("."))])

    def getCookies(self):
        return ArrayList(self._all)

    def remove(self, uri, cookie):
        self._all = [item for item in self._all if item is not cookie]
        return True

    def removeAll(self):
        self._all = []
        return True


class CookieManager(JavaObject):
    _path = "java.net.CookieManager"

    def __init__(self, store=None, policy=None):
        self._store = real(store) or CookieStore()

    def getCookieStore(self):
        return self._store

    def setCookiePolicy(self, *args):
        pass


class CookieHandler(JavaObject):
    _path = "java.net.CookieHandler"

    @staticmethod
    def setDefault(value):
        _ayu.current().state["cookies"] = value

    @staticmethod
    def getDefault():
        return _ayu.current().state.get("cookies")


class NetworkInterface(JavaObject):
    _path = "java.net.NetworkInterface"

    @staticmethod
    def getNetworkInterfaces():
        return _ayu_jutil.Enumeration([NetworkInterface()])

    @staticmethod
    def getByName(name):
        return NetworkInterface() if str(name) in ("en0", "wlan0") else None

    def getName(self):
        return "en0"

    getDisplayName = getName

    def getHardwareAddress(self):
        return None

    def getInetAddresses(self):
        import socket
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
                link.connect(("192.0.2.1", 9))
                return _ayu_jutil.Enumeration([_ayu_jutil.InetAddress.getByName(link.getsockname()[0])])
        except OSError:
            return _ayu_jutil.Enumeration([])

    def isUp(self):
        return True

    def isLoopback(self):
        return False

    isVirtual = isPointToPoint = isLoopback


class IDN(JavaObject):
    _path = "java.net.IDN"

    @staticmethod
    def toASCII(text, *args):
        return ".".join(part.encode("idna").decode("ascii") if part else "" for part in str(text).split("."))

    @staticmethod
    def toUnicode(text, *args):
        return ".".join(part.encode("ascii").decode("idna") if part.startswith("xn--") else part for part in str(text).split("."))


class PasswordAuthentication(JavaObject):
    _path = "java.net.PasswordAuthentication"

    def __init__(self, name, password):
        self._pair = (str(name), password)

    def getUserName(self):
        return self._pair[0]

    def getPassword(self):
        return self._pair[1]


class NumberBuffer(JavaObject):
    _path = "java.nio.Buffer"
    _code = "i"

    def __init__(self, values=(), *args):
        self._data = list(values)
        self._at = 0
        self._stop = len(self._data)
        self._mark = 0

    @classmethod
    def allocate(cls, size):
        return cls([cls._zero()] * int(size))

    @classmethod
    def _zero(cls):
        return "\0" if cls._code == "c" else 0.0 if cls._code in "fd" else 0

    @classmethod
    def wrap(cls, values, offset=0, count=None):
        out = cls(values)
        out._at = int(offset)
        out._stop = len(out._data) if count is None else out._at + int(count)
        return out

    def _step(self, count=1):
        if self._at + count > self._stop:
            raise phantom("java.nio.BufferUnderflowException")()
        self._at += count
        return self._at - count

    def get(self, target=None, offset=0, count=None):
        if target is None:
            return self._data[self._step()]
        if isinstance(target, int):
            return self._data[target]
        count = len(target) - offset if count is None else int(count)
        start = self._step(count)
        for index in range(count):
            target[offset + index] = self._data[start + index]
        return self

    def put(self, value, second=None, count=None):
        if isinstance(value, NumberBuffer):
            value = [value.get() for _ in range(value.remaining())]
        if isinstance(value, (list, tuple, bytes, bytearray)) or isinstance(value, str) and self._code == "c" and len(value) != 1:
            value = list(value)[int(second or 0):] if count is None else list(value)[int(second):int(second) + int(count)]
            start = self._step(len(value))
            self._data[start:start + len(value)] = value
        elif second is not None:
            self._data[int(value)] = second
        else:
            self._data[self._step()] = value
        return self

    def array(self):
        return ArrayList(self._data)

    def hasArray(self):
        return True

    def position(self, value=None):
        if value is None:
            return self._at
        self._at = int(value)
        return self

    def limit(self, value=None):
        if value is None:
            return self._stop
        self._stop = int(value)
        self._at = min(self._at, self._stop)
        return self

    def capacity(self):
        return len(self._data)

    def remaining(self):
        return self._stop - self._at

    def hasRemaining(self):
        return self._at < self._stop

    def flip(self):
        self._stop, self._at = self._at, 0
        return self

    def rewind(self):
        self._at = 0
        return self

    def clear(self):
        self._stop, self._at = len(self._data), 0
        return self

    def mark(self):
        self._mark = self._at
        return self

    def reset(self):
        self._at = self._mark
        return self

    def duplicate(self):
        other = type(self)()
        other._data, other._at, other._stop = self._data, self._at, self._stop
        return other

    def slice(self):
        return type(self)(self._data[self._at:self._stop])

    def asReadOnlyBuffer(self):
        return self.duplicate()

    def isDirect(self):
        return False

    def toString(self):
        return "".join(self._data[self._at:self._stop]) if self._code == "c" else super().toString()


for _name, _code in {"CharBuffer": "c", "IntBuffer": "i", "FloatBuffer": "f", "ShortBuffer": "h", "LongBuffer": "q", "DoubleBuffer": "d"}.items():
    globals()[_name] = provide("java.nio." + _name, NumberBuffer, _code=_code)


class FileChannel(JavaObject):
    _path = "java.nio.channels.FileChannel"

    def __init__(self, path=None, mode="rb"):
        self._file = open(_ayu_fs.real(str(path)), mode) if path is not None else None

    @staticmethod
    def open(path, *options):
        names = {str(getattr(item, "_name", item)) for item in options}
        place = _ayu_fs.real(str(path))
        import os
        if "WRITE" in names or "APPEND" in names:
            exists = os.path.exists(place)
            return FileChannel(path, "ab+" if "APPEND" in names else "wb+" if not exists or "TRUNCATE_EXISTING" in names else "rb+")
        return FileChannel(path)

    def size(self):
        at = self._file.tell()
        end = self._file.seek(0, 2)
        self._file.seek(at)
        return end

    def position(self, value=None):
        if value is None:
            return self._file.tell()
        self._file.seek(int(value))
        return self

    def read(self, buffer, at=None):
        back = self._file.tell()
        if at is not None:
            self._file.seek(int(at))
        data = self._file.read(buffer.remaining())
        if at is not None:
            self._file.seek(back)
        if not data:
            return -1
        buffer.put(data)
        return len(data)

    def write(self, buffer, at=None):
        data = buffer._rest()
        back = self._file.tell()
        if at is not None:
            self._file.seek(int(at))
        self._file.write(data)
        if at is not None:
            self._file.seek(back)
        return len(data)

    def map(self, mode, start, size):
        back = self._file.tell()
        self._file.seek(int(start))
        data = self._file.read(int(size))
        self._file.seek(back)
        return _ayu_jlang.ByteBuffer.wrap(data)

    def transferTo(self, start, count, target):
        self._file.seek(int(start))
        data = self._file.read(int(count))
        target.write(_ayu_jlang.ByteBuffer.wrap(data) if isinstance(target, FileChannel) else data)
        return len(data)

    def transferFrom(self, source, start, count):
        data = source._file.read(int(count))
        self._file.seek(int(start))
        self._file.write(data)
        return len(data)

    def truncate(self, size):
        self._file.truncate(int(size))
        return self

    def force(self, *args):
        self._file.flush()

    def lock(self, *args):
        return self

    tryLock = lock

    def release(self):
        pass

    def isOpen(self):
        return not self._file.closed

    def close(self):
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


FileChannel.MapMode = java_enum("java.nio.channels.FileChannel.MapMode", ("READ_ONLY", "READ_WRITE", "PRIVATE"))


class Channels(JavaObject):
    _path = "java.nio.channels.Channels"

    @staticmethod
    def newInputStream(channel):
        return InputStream(channel._file.read())

    @staticmethod
    def newChannel(stream):
        return _StreamChannel(stream)


class _StreamChannel(JavaObject):
    _path = "java.nio.channels.ReadableByteChannel"

    def __init__(self, stream):
        self._stream = stream

    def read(self, buffer):
        chunk = bytearray(buffer.remaining())
        count = self._stream.read(chunk, 0, len(chunk))
        if count > 0:
            buffer.put(bytes(chunk[:count]))
        return count

    def write(self, buffer):
        data = buffer._rest()
        self._stream.write(data)
        return len(data)

    def close(self):
        self._stream.close()

    def isOpen(self):
        return True


class DecimalFormatSymbols(JavaObject):
    _path = "java.text.DecimalFormatSymbols"

    def __init__(self, locale=None):
        language = str(locale.getLanguage() if real(locale) is not None else _ayu.state["language"])[:2]
        self._marks = {"decimal": "." if language in ("en", "zh", "ja", "ko", "he", "th") else ",", "group": "," if language in ("en", "zh", "ja", "ko", "he", "th") else "." if language in ("de", "es", "it", "pt", "tr", "id", "nl") else "\u00a0", "minus": "-", "percent": "%"}

    @staticmethod
    def getInstance(*args):
        return DecimalFormatSymbols(*args)


for _name, _key in {"DecimalSeparator": "decimal", "GroupingSeparator": "group", "MinusSign": "minus", "Percent": "percent", "MonetaryDecimalSeparator": "decimal"}.items():
    setattr(DecimalFormatSymbols, "get" + _name, _reads("_marks", _key))
    setattr(DecimalFormatSymbols, "set" + _name, _writes("_marks", _key))


class MessageFormat(JavaObject):
    _path = "java.text.MessageFormat"

    def __init__(self, pattern="", *args):
        self._pattern = str(pattern)

    @staticmethod
    def _fill(pattern, values):
        out, index, quoted = [], 0, False
        while index < len(pattern):
            char = pattern[index]
            if char == "'":
                if pattern[index + 1:index + 2] == "'":
                    out.append("'")
                    index += 1
                else:
                    quoted = not quoted
            elif char == "{" and not quoted:
                end = pattern.find("}", index)
                if end < 0:
                    raise phantom("java.lang.IllegalArgumentException")("Unmatched braces in the pattern.")
                parts = pattern[index + 1:end].split(",", 2)
                place = int(parts[0])
                out.append(MessageFormat._value(values[place], *[item.strip() for item in parts[1:]]) if place < len(values) else pattern[index:end + 1])
                index = end
            else:
                out.append(char)
            index += 1
        return "".join(out)

    @staticmethod
    def _value(value, kind="", style=""):
        if kind == "number" and style and style not in ("integer", "percent", "currency"):
            return _ayu_jlang.DecimalFormat(style).format(value)
        if kind in ("date", "time"):
            pattern = style if style not in ("", "short", "medium", "long", "full") else "dd.MM.yyyy" if kind == "date" else "HH:mm:ss"
            return _ayu_jlang.SimpleDateFormat(pattern).format(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if style == "percent":
                return "{:,.0f}%".format(value * 100)
            return "{:,.0f}".format(value) if style == "integer" or isinstance(value, int) else "{:,.3f}".format(value).rstrip("0").rstrip(".")
        return "null" if value is None else _ayu_jlang.String.valueOf(value)

    class _Format:
        def __get__(self, instance, owner=None):
            if instance is None:
                return lambda pattern, *values: MessageFormat._fill(str(pattern), values[0] if len(values) == 1 and isinstance(values[0], (list, tuple)) else values)
            return lambda values, *args: MessageFormat._fill(instance._pattern, values if isinstance(values, (list, tuple)) else [values, *args])

    format = _Format()

    def applyPattern(self, pattern):
        self._pattern = str(pattern)

    def toPattern(self):
        return self._pattern


class Normalizer(JavaObject):
    _path = "java.text.Normalizer"
    Form = java_enum("java.text.Normalizer.Form", ("NFC", "NFD", "NFKC", "NFKD"))

    @staticmethod
    def normalize(text, form):
        import unicodedata
        return unicodedata.normalize(str(getattr(form, "_name", form)), str(text))

    @staticmethod
    def isNormalized(text, form):
        import unicodedata
        return unicodedata.is_normalized(str(getattr(form, "_name", form)), str(text))


class Collator(JavaObject):
    _path = "java.text.Collator"
    PRIMARY, SECONDARY, TERTIARY, IDENTICAL = 0, 1, 2, 3
    _strength = 2

    @staticmethod
    def getInstance(*args):
        return Collator()

    def setStrength(self, value):
        self._strength = int(value)

    def setDecomposition(self, *args):
        pass

    def _key(self, text):
        import unicodedata
        plain = "".join(char for char in unicodedata.normalize("NFD", str(text)) if not unicodedata.combining(char)).lower().replace("\u0451", "\u0435")
        return (plain,) if self._strength == 0 else (plain, str(text).lower()) if self._strength == 1 else (plain, str(text).lower(), str(text).swapcase())

    def compare(self, left, right):
        return _order(self._key(left), self._key(right))

    def equals(self, left, right):
        return self.compare(left, right) == 0


class BreakIterator(JavaObject):
    _path = "java.text.BreakIterator"
    DONE = -1
    _RULES = {"character": r"(?s).[\u0300-\u036f\ufe0f\u20e3\U0001f3fb-\U0001f3ff]*(?:\u200d.[\ufe0f\U0001f3fb-\U0001f3ff]*)*", "word": r"\w+|\s+|[^\w\s]", "sentence": r"(?s).+?(?:[.!?\u2026]+[\"'\u00bb)]*\s+|\n+|$)", "line": r"\S*\s*"}

    def __init__(self, kind="word"):
        self._kind = kind
        self.setText("")

    @staticmethod
    def getCharacterInstance(*args):
        return BreakIterator("character")

    @staticmethod
    def getWordInstance(*args):
        return BreakIterator("word")

    @staticmethod
    def getSentenceInstance(*args):
        return BreakIterator("sentence")

    @staticmethod
    def getLineInstance(*args):
        return BreakIterator("line")

    def setText(self, text):
        self._text = str(text)
        self._stops = [0]
        for item in re.finditer(self._RULES[self._kind], self._text):
            if item.end() > self._stops[-1]:
                self._stops.append(item.end())
        self._place = 0

    def first(self):
        self._place = 0
        return 0

    def last(self):
        self._place = len(self._stops) - 1
        return self._stops[-1]

    def current(self):
        return self._stops[self._place]

    def next(self, count=1):
        target = self._place + int(count)
        if not 0 <= target < len(self._stops):
            return -1
        self._place = target
        return self._stops[target]

    def previous(self):
        return self.next(-1)

    def following(self, offset):
        found = next((index for index, stop in enumerate(self._stops) if stop > int(offset)), None)
        if found is None:
            return -1
        self._place = found
        return self._stops[found]

    def preceding(self, offset):
        found = [index for index, stop in enumerate(self._stops) if stop < int(offset)]
        if not found:
            return -1
        self._place = found[-1]
        return self._stops[found[-1]]

    def isBoundary(self, offset):
        return int(offset) in self._stops


class ParsePosition(JavaObject):
    _path = "java.text.ParsePosition"

    def __init__(self, index=0):
        self._index = int(index)
        self._error = -1

    def getIndex(self):
        return self._index

    def setIndex(self, value):
        self._index = int(value)

    def getErrorIndex(self):
        return self._error

    def setErrorIndex(self, value):
        self._error = int(value)


class DateFormatSymbols(JavaObject):
    _path = "java.text.DateFormatSymbols"

    def __init__(self, locale=None):
        self._names = _ayu_jlang._date_names(locale.getLanguage() if real(locale) is not None else None)

    @staticmethod
    def getInstance(*args):
        return DateFormatSymbols(*args)

    def getMonths(self):
        return ArrayList([*self._names[0], ""])

    def getShortMonths(self):
        return ArrayList([*self._names[2], ""])

    def getWeekdays(self):
        return ArrayList(["", self._names[4][6], *self._names[4][:6]])

    def getShortWeekdays(self):
        return ArrayList(["", self._names[5][6], *self._names[5][:6]])

    def getAmPmStrings(self):
        return ArrayList(self._names[6])


class DigestInputStream(InputStream):
    _path = "java.security.DigestInputStream"

    def __init__(self, source, digest):
        super().__init__(source)
        self._digest = digest

    def read(self, *args):
        start = self.at
        out = super().read(*args)
        if self.at > start:
            self._digest.update(bytes(self.data[start:self.at]))
        return out

    def readAllBytes(self):
        out = super().readAllBytes()
        self._digest.update(out)
        return out

    def getMessageDigest(self):
        return self._digest


class DigestOutputStream(OutputStream):
    _path = "java.security.DigestOutputStream"

    def __init__(self, target, digest):
        super().__init__(target)
        self._digest = digest

    def write(self, value, offset=0, count=None):
        before = len(self.data)
        super().write(value, offset, count)
        self._digest.update(bytes(self.data[before:]))

    def getMessageDigest(self):
        return self._digest


class Security(JavaObject):
    _path = "java.security.Security"

    @staticmethod
    def addProvider(*args):
        return -1

    insertProviderAt = removeProvider = setProperty = addProvider

    @staticmethod
    def getProviders(*args):
        return ArrayList()

    @staticmethod
    def getProvider(*args):
        return None

    getProperty = getProvider


class SSLContext(JavaObject):
    _path = "javax.net.ssl.SSLContext"

    def __init__(self, name="TLS"):
        self._name = str(name)

    @staticmethod
    def getInstance(name="TLS", *args):
        return SSLContext(name)

    @staticmethod
    def getDefault():
        return SSLContext()

    def init(self, *args):
        pass

    def getProtocol(self):
        return self._name

    def getSocketFactory(self):
        return SSLSocketFactory()

    getServerSocketFactory = getSocketFactory


class SSLSocketFactory(JavaObject):
    _path = "javax.net.ssl.SSLSocketFactory"

    @staticmethod
    def getDefault():
        return SSLSocketFactory()

    def createSocket(self, *args):
        first = args[0] if args else None
        if isinstance(first, _ayu_jutil.Socket):
            return SSLSocket(first, str(args[1]))
        return SSLSocket(_ayu_jutil.Socket(*args[:2]), str(getattr(first, "getHostName", lambda: first)())) if first is not None else SSLSocket(None, "")


class SSLSocket(_ayu_jutil.Socket):
    _path = "javax.net.ssl.SSLSocket"

    def __init__(self, plain=None, host=""):
        super().__init__()
        self._name = host
        if plain is not None:
            self.place = plain.place
            self._secure(plain.link)

    def connect(self, address, timeout=0):
        super().connect(address, timeout)
        self._name = self._name or address.host
        self._secure(self.link)

    def _secure(self, link):
        import ssl
        try:
            self.link = ssl.create_default_context().wrap_socket(link, server_hostname=self._name)
        except ssl.SSLError as error:
            raise phantom("javax.net.ssl.SSLHandshakeException")(str(error)) from None

    def startHandshake(self):
        pass

    setEnabledProtocols = setEnabledCipherSuites = setUseClientMode = setNeedClientAuth = setSSLParameters = lambda self, *args: None

    def getSession(self):
        return provide("javax.net.ssl.SSLSession")()


class TrustManagerFactory(JavaObject):
    _path = "javax.net.ssl.TrustManagerFactory"

    @staticmethod
    def getInstance(*args):
        return TrustManagerFactory()

    @staticmethod
    def getDefaultAlgorithm():
        return "PKIX"

    def init(self, *args):
        pass

    def getTrustManagers(self):
        return ArrayList([X509TrustManager()])


class X509TrustManager(JavaObject):
    _path = "javax.net.ssl.X509TrustManager"

    def checkClientTrusted(self, *args):
        pass

    checkServerTrusted = checkClientTrusted

    def getAcceptedIssuers(self):
        return ArrayList()


class JSONTokener(JavaObject):
    _path = "org.json.JSONTokener"

    def __init__(self, text=""):
        self._text = str(text)
        self._at = 0

    def nextValue(self):
        import json
        while self._at < len(self._text) and self._text[self._at].isspace():
            self._at += 1
        try:
            value, self._at = json.JSONDecoder().raw_decode(self._text, self._at)
        except ValueError as error:
            raise _ayu_jlang.JSONException(str(error)) from None
        return _ayu_jlang._json_in(value)

    def more(self):
        return self._at < len(self._text)


class JSONStringer(JavaObject):
    _path = "org.json.JSONStringer"

    def __init__(self, *args):
        self._stack = []
        self._keys = []
        self._root = None

    def _add(self, value):
        if not self._stack:
            self._root = value
        elif isinstance(self._stack[-1], dict):
            self._stack[-1][self._keys.pop()] = value
        else:
            self._stack[-1].append(value)

    def object(self):
        value = {}
        self._add(value)
        self._stack.append(value)
        return self

    def array(self):
        value = []
        self._add(value)
        self._stack.append(value)
        return self

    def endObject(self):
        self._stack.pop()
        return self

    endArray = endObject

    def key(self, name):
        self._keys.append(str(name))
        return self

    def value(self, value):
        self._add(_ayu_jlang._json_out(value))
        return self

    def toString(self):
        return _ayu_jlang._dumps(self._root)


class JsonElement(JavaObject):
    _path = "com.google.gson.JsonElement"

    def isJsonNull(self):
        return isinstance(self, JsonNull)

    def isJsonObject(self):
        return isinstance(self, JsonObject)

    def isJsonArray(self):
        return isinstance(self, JsonArray)

    def isJsonPrimitive(self):
        return isinstance(self, JsonPrimitive)

    def _wrong(self, *args):
        raise phantom("java.lang.UnsupportedOperationException")(type(self).__name__)

    getAsString = getAsInt = getAsLong = getAsDouble = getAsFloat = getAsBoolean = getAsNumber = getAsShort = getAsByte = getAsBigDecimal = getAsBigInteger = _wrong

    def _as(self, kind):
        if not isinstance(self, kind):
            raise phantom("java.lang.IllegalStateException")("Not a JSON " + kind.__name__[4:] + ": " + self.toString())
        return self

    def getAsJsonObject(self):
        return self._as(JsonObject)

    def getAsJsonArray(self):
        return self._as(JsonArray)

    def getAsJsonPrimitive(self):
        return self._as(JsonPrimitive)

    def getAsJsonNull(self):
        return self._as(JsonNull)

    def deepCopy(self):
        return tree(self._plain())

    def toString(self):
        return _ayu_jlang._dumps(self._plain())

    def __eq__(self, other):
        return isinstance(other, JsonElement) and self._plain() == other._plain()

    def __hash__(self):
        return hash(self.toString())


class JsonNull(JsonElement):
    _path = "com.google.gson.JsonNull"

    def _plain(self):
        return None


JsonNull.INSTANCE = JsonNull()


class JsonPrimitive(JsonElement):
    _path = "com.google.gson.JsonPrimitive"

    def __init__(self, value=""):
        self._value = value

    def _plain(self):
        return self._value

    def isString(self):
        return isinstance(self._value, str)

    def isBoolean(self):
        return isinstance(self._value, bool)

    def isNumber(self):
        return isinstance(self._value, (int, float)) and not isinstance(self._value, bool)

    def getAsString(self):
        return _ayu_jlang.String.valueOf(self._value)

    def getAsInt(self):
        try:
            return int(self._value) if not isinstance(self._value, str) else int(float(self._value)) if "." in self._value else int(self._value)
        except ValueError as error:
            raise _ayu_jlang.NumberFormatException(str(error)) from None

    getAsLong = getAsShort = getAsByte = getAsInt

    def getAsDouble(self):
        return float(self._value)

    getAsFloat = getAsDouble

    def getAsNumber(self):
        return self._value if self.isNumber() else float(self._value)

    def getAsBoolean(self):
        return self._value if isinstance(self._value, bool) else str(self._value).lower() == "true"

    def getAsBigDecimal(self):
        return _ayu_jutil.BigDecimal(str(self._value))

    def getAsBigInteger(self):
        return _ayu_jutil.BigInteger(str(self._value))


def tree(value):
    if isinstance(value, JsonElement):
        return value
    if value is None or is_phantom(value):
        return JsonNull.INSTANCE
    if isinstance(value, dict):
        out = JsonObject()
        for key, item in value.items():
            out._items[str(key)] = tree(item)
        return out
    if isinstance(value, (list, tuple, set)):
        out = JsonArray()
        out._items = [tree(item) for item in value]
        return out
    return JsonPrimitive(value if isinstance(value, (str, int, float, bool)) else str(value))


class JsonObject(JsonElement):
    _path = "com.google.gson.JsonObject"

    def __init__(self):
        self._items = {}

    def _plain(self):
        return {key: item._plain() for key, item in self._items.items()}

    def add(self, key, value):
        self._items[str(key)] = tree(value)

    addProperty = add

    def get(self, key):
        return self._items.get(str(key))

    def getAsJsonObject(self, key=None):
        return self if key is None else None if self.get(key) is None else self.get(key).getAsJsonObject()

    def getAsJsonArray(self, key=None):
        return self._as(JsonArray) if key is None else None if self.get(key) is None else self.get(key).getAsJsonArray()

    def getAsJsonPrimitive(self, key=None):
        return self._as(JsonPrimitive) if key is None else None if self.get(key) is None else self.get(key).getAsJsonPrimitive()

    def has(self, key):
        return str(key) in self._items

    def remove(self, key):
        return self._items.pop(str(key), None)

    def keySet(self):
        return HashSet(self._items)

    def entrySet(self):
        return ArrayList([Entry(key, item) for key, item in self._items.items()])

    def size(self):
        return len(self._items)

    def isEmpty(self):
        return not self._items

    def asMap(self):
        return HashMap(self._items)

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        return iter(self._items)

    def __contains__(self, key):
        return key in self._items

    def __getitem__(self, key):
        return self._items[key]


class JsonArray(JsonElement):
    _path = "com.google.gson.JsonArray"

    def __init__(self, *args):
        self._items = []

    def _plain(self):
        return [item._plain() for item in self._items]

    def add(self, value):
        self._items.append(tree(value))

    def addAll(self, other):
        self._items.extend(other._items)

    def get(self, index):
        if not 0 <= int(index) < len(self._items):
            raise _ayu_jlang.IndexOutOfBoundsException("Index " + str(index) + " out of bounds for length " + str(len(self._items)))
        return self._items[int(index)]

    def set(self, index, value):
        old, self._items[int(index)] = self._items[int(index)], tree(value)
        return old

    def remove(self, index):
        if isinstance(index, JsonElement):
            found = index in self._items
            if found:
                self._items.remove(index)
            return found
        return self._items.pop(int(index))

    def contains(self, value):
        return tree(value) in self._items

    def size(self):
        return len(self._items)

    def isEmpty(self):
        return not self._items

    def iterator(self):
        return ArrayList(self._items).iterator()

    def asList(self):
        return ArrayList(self._items)

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        return iter(self._items)

    def __getitem__(self, index):
        return self._items[index]


class JsonParser(JavaObject):
    _path = "com.google.gson.JsonParser"

    @staticmethod
    def parseString(text):
        import json
        try:
            return tree(json.loads(str(text)))
        except ValueError as error:
            raise phantom("com.google.gson.JsonSyntaxException")(str(error)) from None

    @staticmethod
    def parseReader(reader):
        return JsonParser.parseString(reader.text[reader.at:] if isinstance(reader, Reader) else str(reader))

    def parse(self, value):
        return JsonParser.parseReader(value) if isinstance(value, Reader) else JsonParser.parseString(value)


class TypeToken(JavaObject):
    _path = "com.google.gson.reflect.TypeToken"

    def __init__(self, kind=None, *args):
        self._kind = kind

    @staticmethod
    def get(kind):
        return TypeToken(kind)

    @staticmethod
    def getParameterized(kind, *args):
        return TypeToken(kind)

    def getType(self):
        return self._kind

    getRawType = getType


def _gson_plain(self, value):
    if isinstance(value, JsonElement):
        return value._plain()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): _gson_plain(self, item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_gson_plain(self, item) for item in value]
    if isinstance(value, (_ayu_jlang.JSONObject, _ayu_jlang.JSONArray)):
        return _ayu_jlang._json_out(value)
    import json
    return json.loads(_plain_json(self, value))


_plain_json = _ayu_jlang.Gson.toJson
_plain_parse = _ayu_jlang.Gson.fromJson


def _gson_to(self, value, *args):
    text = _ayu_jlang._dumps(_gson_plain(self, value), self.indent)
    target = next((item for item in args if implements(item, "append") or implements(item, "write")), None)
    if target is not None:
        (target.append if implements(target, "append") else target.write)(text)
        return None
    return text


def _gson_from(self, text, kind=None, *args):
    if isinstance(text, Reader):
        text = text.text[text.at:]
    if isinstance(kind, TypeToken):
        kind = kind._kind
    path = kind.path if isinstance(kind, JavaClass) else getattr(kind, "_path", "")
    if str(path).startswith("com.google.gson.Json"):
        return tree(text._plain()) if isinstance(text, JsonElement) else JsonParser.parseString(text)
    value = _plain_parse(self, _ayu_jlang._dumps(text._plain()) if isinstance(text, JsonElement) else text)
    target = lookup(path) if isinstance(kind, JavaClass) else kind
    if isinstance(target, type) and isinstance(value, dict) and not issubclass(target, (dict, list, str, int, float)) and path not in ("java.lang.Object", "java.util.Map") and not is_phantom(target):
        try:
            made = target()
        except TypeError:
            return value
        for key, item in value.items():
            setattr(made, key, item)
        return made
    return value


_ayu_jlang.Gson.toJson = _gson_to
_ayu_jlang.Gson.fromJson = _gson_from
_ayu_jlang.Gson.toJsonTree = lambda self, value, *args: tree(_gson_plain(self, value))
_ayu_jlang.Gson.getAdapter = lambda self, kind: phantom("com.google.gson.TypeAdapter")()


class NodeList(JavaObject):
    _path = "org.w3c.dom.NodeList"

    def __init__(self, items=()):
        self._items = [Node(item) for item in items]

    def getLength(self):
        return len(self._items)

    def item(self, index):
        return self._items[int(index)] if 0 <= int(index) < len(self._items) else None

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        return iter(self._items)


class Attributes(JavaObject):
    _path = "org.w3c.dom.NamedNodeMap"

    def __init__(self, source):
        self._source = source

    def getLength(self):
        return self._source.length if self._source is not None else 0

    def item(self, index):
        return Node(self._source.item(int(index)))

    def getNamedItem(self, name):
        found = self._source.get(str(name)) if self._source is not None else None
        return Node(found) if found is not None else None


class Node(JavaObject):
    _path = "org.w3c.dom.Element"
    ELEMENT_NODE, ATTRIBUTE_NODE, TEXT_NODE, CDATA_SECTION_NODE, COMMENT_NODE, DOCUMENT_NODE = 1, 2, 3, 4, 8, 9

    def __init__(self, source=None):
        self._source = source

    def getNodeName(self):
        return self._source.nodeName

    getTagName = getNodeName

    def getLocalName(self):
        return getattr(self._source, "localName", None)

    def getNodeType(self):
        return self._source.nodeType

    def getNodeValue(self):
        return self._source.nodeValue

    def setNodeValue(self, value):
        self._source.nodeValue = str(value)

    def getName(self):
        return self._source.name

    def getValue(self):
        return self._source.value

    def getChildNodes(self):
        return NodeList(self._source.childNodes)

    def hasChildNodes(self):
        return self._source.hasChildNodes()

    def getElementsByTagName(self, name):
        return NodeList(self._source.getElementsByTagName(str(name)))

    def getElementsByTagNameNS(self, space, name):
        return NodeList(self._source.getElementsByTagNameNS(space, str(name)))

    def getElementById(self, identifier):
        return next((Node(item) for item in self._source.getElementsByTagName("*") if item.getAttribute("id") == str(identifier)), None)

    def getAttribute(self, name):
        return self._source.getAttribute(str(name))

    def hasAttribute(self, name):
        return self._source.hasAttribute(str(name))

    def setAttribute(self, name, value):
        self._source.setAttribute(str(name), str(value))

    def removeAttribute(self, name):
        if self._source.hasAttribute(str(name)):
            self._source.removeAttribute(str(name))

    def getAttributes(self):
        return Attributes(self._source.attributes)

    def getTextContent(self):
        def collect(node):
            return node.data if node.nodeType in (3, 4) else "".join(collect(item) for item in node.childNodes if item.nodeType != 8) if node.nodeType != 2 else node.value
        return collect(self._source)

    def setTextContent(self, text):
        for item in list(self._source.childNodes):
            self._source.removeChild(item)
        self._source.appendChild((self._source.ownerDocument or self._source).createTextNode(str(text)))

    def createElement(self, name):
        return Node(self._source.createElement(str(name)))

    def createTextNode(self, text):
        return Node(self._source.createTextNode(str(text)))

    def appendChild(self, node):
        self._source.appendChild(node._source)
        return node

    def removeChild(self, node):
        self._source.removeChild(node._source)
        return node

    def normalize(self):
        self._source.normalize()

    def toString(self):
        return self._source.toxml()

    def __eq__(self, other):
        return isinstance(other, Node) and other._source is self._source

    def __hash__(self):
        return id(self._source)


def _related(name):
    def found(self):
        value = getattr(self._source, name, None)
        return None if value is None else Node(value)
    return found


for _name, _key in {"getFirstChild": "firstChild", "getLastChild": "lastChild", "getNextSibling": "nextSibling", "getPreviousSibling": "previousSibling", "getParentNode": "parentNode", "getDocumentElement": "documentElement", "getOwnerDocument": "ownerDocument"}.items():
    setattr(Node, _name, _related(_key))


class InputSource(JavaObject):
    _path = "org.xml.sax.InputSource"

    def __init__(self, source=None):
        self._source = source

    def setCharacterStream(self, source):
        self._source = source

    setByteStream = setCharacterStream


def _markup(source):
    source = source._source if isinstance(source, InputSource) else source
    if isinstance(source, Reader):
        return source.text[source.at:].encode("utf-8")
    if isinstance(source, str) and "<" in source:
        return source.encode("utf-8")
    return _ayu_jlang._source_bytes(source)


class DocumentBuilder(JavaObject):
    _path = "javax.xml.parsers.DocumentBuilder"

    def parse(self, source, *args):
        import xml.dom.minidom
        import xml.parsers.expat
        try:
            return Node(xml.dom.minidom.parseString(_markup(source)))
        except xml.parsers.expat.ExpatError as error:
            raise phantom("org.xml.sax.SAXException")(str(error)) from None

    def newDocument(self):
        import xml.dom.minidom
        return Node(xml.dom.minidom.Document())

    def setErrorHandler(self, *args):
        pass

    setEntityResolver = setErrorHandler


class DocumentBuilderFactory(JavaObject):
    _path = "javax.xml.parsers.DocumentBuilderFactory"

    @staticmethod
    def newInstance(*args):
        return DocumentBuilderFactory()

    def newDocumentBuilder(self):
        return DocumentBuilder()

    def _idle(self, *args):
        pass

    setNamespaceAware = setValidating = setFeature = setIgnoringComments = setCoalescing = setExpandEntityReferences = setIgnoringElementContentWhitespace = setAttribute = _idle


class XmlPullParser(JavaObject):
    _path = "org.xmlpull.v1.XmlPullParser"
    START_DOCUMENT, END_DOCUMENT, START_TAG, END_TAG, TEXT, CDSECT = 0, 1, 2, 3, 4, 5
    IGNORABLE_WHITESPACE, PROCESSING_INSTRUCTION, COMMENT, DOCDECL = 7, 8, 9, 10
    FEATURE_PROCESS_NAMESPACES = "http://xmlpull.org/v1/doc/features.html#process-namespaces"
    NO_NAMESPACE = ""

    def __init__(self):
        self._events = [(0, None, [], 0, 1)]
        self._place = 0

    def setFeature(self, *args):
        pass

    setProperty = setFeature

    def setInput(self, source, *args):
        import xml.parsers.expat
        events = [(0, None, [], 0, 1)]
        depth = [0]
        parser = xml.parsers.expat.ParserCreate()
        parser.ordered_attributes = True
        parser.buffer_text = True

        def start(name, attributes):
            depth[0] += 1
            events.append((2, name, list(zip(attributes[::2], attributes[1::2])), depth[0], parser.CurrentLineNumber))

        def end(name):
            events.append((3, name, [], depth[0], parser.CurrentLineNumber))
            depth[0] -= 1

        def text(data):
            events.append((4, data, [], depth[0], parser.CurrentLineNumber))
        parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, text
        self._fault = None
        try:
            parser.Parse(_markup(source), True)
            events.append((1, None, [], 0, parser.CurrentLineNumber))
        except xml.parsers.expat.ExpatError as error:
            self._fault = str(error)
        self._events = events
        self._place = 0

    _fault = None

    def getEventType(self):
        return self._events[self._place][0]

    def next(self):
        if self._place + 1 >= len(self._events):
            if self._fault is not None:
                raise phantom("org.xmlpull.v1.XmlPullParserException")(self._fault)
            return 1
        self._place += 1
        return self.getEventType()

    nextToken = next

    def nextTag(self):
        kind = self.next()
        if kind == 4 and not self.getText().strip():
            kind = self.next()
        if kind not in (2, 3):
            raise phantom("org.xmlpull.v1.XmlPullParserException")("expected start or end tag")
        return kind

    def nextText(self):
        text = ""
        while self.next() == 4:
            text += self.getText()
        if self.getEventType() != 3:
            raise phantom("org.xmlpull.v1.XmlPullParserException")("nextText() must return END_TAG")
        return text

    def require(self, kind, space, name):
        if self.getEventType() != kind or name is not None and self.getName() != str(name):
            raise phantom("org.xmlpull.v1.XmlPullParserException")("expected " + str(name))

    def getName(self):
        kind, name = self._events[self._place][:2]
        return name.rsplit(":", 1)[-1] if kind in (2, 3) else None

    def getText(self):
        return self._events[self._place][1] if self.getEventType() == 4 else None

    def isWhitespace(self):
        return not (self.getText() or "").strip()

    def getDepth(self):
        return self._events[self._place][3]

    def getLineNumber(self):
        return self._events[self._place][4]

    def isEmptyElementTag(self):
        return self.getEventType() == 2 and self._events[self._place + 1][0] == 3

    def getAttributeCount(self):
        return len(self._events[self._place][2]) if self.getEventType() == 2 else -1

    def getAttributeName(self, index):
        return self._events[self._place][2][int(index)][0].rsplit(":", 1)[-1]

    def getAttributeValue(self, *args):
        attributes = self._events[self._place][2]
        if len(args) == 1:
            return attributes[int(args[0])][1]
        return next((value for name, value in attributes if name.rsplit(":", 1)[-1] == str(args[1])), None)


class XmlPullParserFactory(JavaObject):
    _path = "org.xmlpull.v1.XmlPullParserFactory"

    @staticmethod
    def newInstance(*args):
        return XmlPullParserFactory()

    def newPullParser(self):
        return XmlPullParser()

    def setNamespaceAware(self, *args):
        pass

    setFeature = setValidating = setNamespaceAware


class Xml(JavaObject):
    _path = "android.util.Xml"

    @staticmethod
    def newPullParser():
        return XmlPullParser()


class JsonReader(JavaObject):
    _path = "android.util.JsonReader"

    def __init__(self, reader):
        import json
        text = reader.text[reader.at:] if isinstance(reader, Reader) else str(reader)
        self._frames = [["root", iter([json.loads(text)]), None]]
        self._ahead = []

    def setLenient(self, *args):
        pass

    def _peeked(self):
        if not self._ahead:
            kind, items, _ = self._frames[-1]
            item = next(items, StopIteration)
            self._ahead.append(item)
        return self._ahead[0]

    def hasNext(self):
        return self._peeked() is not StopIteration

    def _open(self, kind):
        value = self._take()
        if not isinstance(value, dict if kind == "object" else list):
            raise phantom("java.lang.IllegalStateException")("Expected BEGIN_" + kind.upper())
        self._frames.append([kind, iter([part for pair in value.items() for part in pair] if kind == "object" else value), None])

    def _take(self):
        value = self._peeked()
        if value is StopIteration:
            raise phantom("java.lang.IllegalStateException")("Expected a value")
        self._ahead.clear()
        return value

    def beginObject(self):
        self._open("object")

    def beginArray(self):
        self._open("array")

    def endObject(self):
        self._ahead.clear()
        self._frames.pop()

    endArray = endObject

    def nextName(self):
        return self._take()

    def nextString(self):
        return _ayu_jlang.String.valueOf(self._take())

    def nextInt(self):
        return int(self._take())

    nextLong = nextInt

    def nextDouble(self):
        return float(self._take())

    def nextBoolean(self):
        return bool(self._take())

    def nextNull(self):
        self._take()

    skipValue = nextNull

    def peek(self):
        value = self._peeked()
        kind = self._frames[-1][0]
        if value is StopIteration:
            return JsonToken.END_DOCUMENT if kind == "root" else JsonToken.END_OBJECT if kind == "object" else JsonToken.END_ARRAY
        return JsonToken.NULL if value is None else JsonToken.BOOLEAN if isinstance(value, bool) else JsonToken.NUMBER if isinstance(value, (int, float)) else JsonToken.BEGIN_OBJECT if isinstance(value, dict) else JsonToken.BEGIN_ARRAY if isinstance(value, list) else JsonToken.STRING

    def close(self):
        pass


JsonToken = java_enum("android.util.JsonToken", ("BEGIN_ARRAY", "END_ARRAY", "BEGIN_OBJECT", "END_OBJECT", "NAME", "STRING", "NUMBER", "BOOLEAN", "NULL", "END_DOCUMENT"))


class JsonWriter(JSONStringer):
    _path = "android.util.JsonWriter"

    def __init__(self, target=None):
        super().__init__()
        self._target = target
        self._space = None

    def setIndent(self, value):
        self._space = len(str(value)) or None

    beginObject = JSONStringer.object
    beginArray = JSONStringer.array
    name = JSONStringer.key

    def _finish(self):
        self._stack.pop()
        if not self._stack and self._target is not None:
            self._target.write(_ayu_jlang._dumps(self._root, self._space))
        return self

    endObject = endArray = _finish

    def nullValue(self):
        return self.value(None)

    def flush(self):
        if self._target is not None:
            self._target.flush()

    def close(self):
        if self._target is not None:
            self._target.close()


class KotlinUnit(JavaObject):
    _path = "kotlin.Unit"

    def toString(self):
        return "kotlin.Unit"


KotlinUnit.INSTANCE = KotlinUnit()


class KotlinPair(JavaObject):
    _path = "kotlin.Pair"
    _count = 2

    def __init__(self, *values):
        self._values = tuple(values)
        for name, value in zip(("first", "second", "third"), values):
            setattr(self, name, value)

    def component1(self):
        return self._values[0]

    getFirst = component1

    def component2(self):
        return self._values[1]

    getSecond = component2

    def toString(self):
        return "(" + ", ".join(str(item) for item in self._values) + ")"

    def toList(self):
        return ArrayList(self._values)

    def __eq__(self, other):
        return type(other) is type(self) and other._values == self._values

    def __hash__(self):
        return hash(self._values)

    def __iter__(self):
        return iter(self._values)


class KotlinTriple(KotlinPair):
    _path = "kotlin.Triple"

    def component3(self):
        return self._values[2]

    getThird = component3


class KotlinLazy(JavaObject):
    _path = "kotlin.Lazy"

    def __init__(self, body=None):
        self._body = body
        self._made = False
        self._guard = threading.RLock()

    def getValue(self):
        with self._guard:
            if not self._made:
                self._kept = ask(self._body, "invoke")
                self._made = True
        return self._kept

    value = property(getValue)

    def isInitialized(self):
        return self._made


for _count in range(8):
    _lambda("kotlin.jvm.functions.Function" + str(_count), "invoke")
provide("kotlin.LazyKt", None, lazy=staticmethod(lambda *args: KotlinLazy(args[-1])))
provide("kotlin.TuplesKt", None, to=staticmethod(lambda left, right: KotlinPair(left, right)))


class KotlinRegex(JavaObject):
    _path = "kotlin.text.Regex"

    def __init__(self, source, *args):
        self._pattern = _ayu_jlang.Pattern(source, 2 if any(getattr(item, "_name", "") == "IGNORE_CASE" for item in args) else 0)

    def matches(self, text):
        return self._pattern.regex.fullmatch(str(text)) is not None

    def containsMatchIn(self, text):
        return self._pattern.regex.search(str(text)) is not None

    def find(self, text, start=0):
        found = self._pattern.regex.search(str(text), int(start))
        return KotlinMatch(found) if found else None

    def findAll(self, text, start=0):
        return ArrayList([KotlinMatch(item) for item in self._pattern.regex.finditer(str(text), int(start))])

    def matchEntire(self, text):
        found = self._pattern.regex.fullmatch(str(text))
        return KotlinMatch(found) if found else None

    def replace(self, text, value):
        if callable(value) and not isinstance(value, str) or implements(value, "invoke"):
            return self._pattern.regex.sub(lambda item: str(ask(value, "invoke", KotlinMatch(item))), str(text))
        return self._pattern.matcher(text).replaceAll(value)

    def split(self, text, limit=0):
        return ArrayList(self._pattern.regex.split(str(text), max(0, int(limit) - 1) if limit else 0))

    def getPattern(self):
        return self._pattern.source

    toString = getPattern


class KotlinMatch(JavaObject):
    _path = "kotlin.text.MatchResult"

    def __init__(self, found):
        self._found = found

    def getValue(self):
        return self._found.group()

    value = property(getValue)

    def getGroupValues(self):
        return ArrayList([self._found.group(), *[item or "" for item in self._found.groups()]])

    groupValues = property(getGroupValues)

    def getRange(self):
        return IntRange(self._found.start(), self._found.end() - 1)


class IntRange(JavaObject):
    _path = "kotlin.ranges.IntRange"

    def __init__(self, first, last):
        self.first, self.last = int(first), int(last)

    def getFirst(self):
        return self.first

    getStart = getFirst

    def getLast(self):
        return self.last

    getEndInclusive = getLast

    def contains(self, value):
        return self.first <= value <= self.last

    def __iter__(self):
        return iter(range(self.first, self.last + 1))

    def toString(self):
        return str(self.first) + ".." + str(self.last)


class CollectionsKt(JavaObject):
    _path = "kotlin.collections.CollectionsKt"

    @staticmethod
    def listOf(*values):
        return ArrayList(values[0] if len(values) == 1 and isinstance(values[0], (list, tuple)) else values)

    mutableListOf = arrayListOf = listOf

    @staticmethod
    def emptyList():
        return ArrayList()

    @staticmethod
    def toList(values):
        return ArrayList(values)

    toMutableList = toList

    @staticmethod
    def firstOrNull(values):
        return next(iter(values), None)

    @staticmethod
    def lastOrNull(values):
        return list(values)[-1] if len(values) else None

    @staticmethod
    def reversed(values):
        return ArrayList(reversed(list(values)))

    @staticmethod
    def sorted(values):
        return ArrayList(sorted(values))

    @staticmethod
    def joinToString(values, separator=", ", prefix="", suffix="", limit=-1, cut="...", change=None, *args):
        items = [str(ask(change, "invoke", item) if real(change) is not None else item) for item in values]
        if int(limit) >= 0 and len(items) > int(limit):
            items = [*items[:int(limit)], str(cut)]
        return str(prefix) + str(separator).join(items) + str(suffix)


class StringsKt(JavaObject):
    _path = "kotlin.text.StringsKt"

    trim = staticmethod(lambda text, *args: str(text).strip())
    isBlank = staticmethod(lambda text: not str(text).strip())
    contains = staticmethod(lambda text, part, fold=False, *args: str(part).lower() in str(text).lower() if fold is True else str(part) in str(text))
    startsWith = staticmethod(lambda text, part, fold=False, *args: str(text).lower().startswith(str(part).lower()) if fold is True else str(text).startswith(str(part)))
    endsWith = staticmethod(lambda text, part, fold=False, *args: str(text).lower().endswith(str(part).lower()) if fold is True else str(text).endswith(str(part)))
    replace = staticmethod(lambda text, old, new, *args: str(text).replace(str(old), str(new)))
    equals = staticmethod(lambda left, right, fold=False, *args: str(left).lower() == str(right).lower() if fold is True else left == right)
    lines = staticmethod(lambda text: ArrayList(str(text).splitlines() or [""]))
    repeat = staticmethod(lambda text, count: str(text) * int(count))
    capitalize = staticmethod(lambda text, *args: str(text)[:1].upper() + str(text)[1:])
    removePrefix = staticmethod(lambda text, part: str(text).removeprefix(str(part)))
    removeSuffix = staticmethod(lambda text, part: str(text).removesuffix(str(part)))
    substringBefore = staticmethod(lambda text, mark, missing=None, *args: str(text).split(str(mark), 1)[0] if str(mark) in str(text) else str(text) if real(missing) is None else missing)
    substringAfter = staticmethod(lambda text, mark, missing=None, *args: str(text).split(str(mark), 1)[1] if str(mark) in str(text) else str(text) if real(missing) is None else missing)
    substringAfterLast = staticmethod(lambda text, mark, missing=None, *args: str(text).rsplit(str(mark), 1)[1] if str(mark) in str(text) else str(text) if real(missing) is None else missing)
    substringBeforeLast = staticmethod(lambda text, mark, missing=None, *args: str(text).rsplit(str(mark), 1)[0] if str(mark) in str(text) else str(text) if real(missing) is None else missing)

    @staticmethod
    def toIntOrNull(text, *args):
        try:
            return int(str(text))
        except ValueError:
            return None

    toLongOrNull = toIntOrNull

    @staticmethod
    def toDoubleOrNull(text):
        try:
            return float(str(text))
        except ValueError:
            return None

    toFloatOrNull = toDoubleOrNull

    @staticmethod
    def split(text, marks, *args):
        marks = marks if isinstance(marks, (list, tuple)) else [marks]
        return ArrayList(re.split("|".join(re.escape(str(item)) for item in marks), str(text)))


class FilesKt(JavaObject):
    _path = "kotlin.io.FilesKt"

    @staticmethod
    def readText(file, *args):
        return _ayu_fs.read_bytes(str(file)).decode("utf-8", "replace")

    @staticmethod
    def readBytes(file):
        return _ayu_fs.read_bytes(str(file))

    @staticmethod
    def readLines(file, *args):
        return ArrayList(FilesKt.readText(file).splitlines())

    @staticmethod
    def writeText(file, text, *args):
        _ayu_fs.write_bytes(str(file), str(text).encode("utf-8"))

    @staticmethod
    def appendText(file, text, *args):
        _ayu_fs.write_bytes(str(file), str(text).encode("utf-8"), True)

    @staticmethod
    def writeBytes(file, data):
        _ayu_fs.write_bytes(str(file), bytes(int(item) & 255 for item in data) if isinstance(data, list) else bytes(data))

    @staticmethod
    def copyTo(file, target, *args):
        _ayu_fs.write_bytes(str(target), _ayu_fs.read_bytes(str(file)))
        return target

    @staticmethod
    def deleteRecursively(file):
        import os
        import shutil
        place = _ayu_fs.real(str(file))
        shutil.rmtree(place, ignore_errors=True) if os.path.isdir(place) else os.path.exists(place) and os.remove(place)
        return True

    @staticmethod
    def getExtension(file):
        name = str(file).rsplit("/", 1)[-1]
        return name.rsplit(".", 1)[-1] if "." in name else ""

    @staticmethod
    def getNameWithoutExtension(file):
        return str(file).rsplit("/", 1)[-1].rsplit(".", 1)[0]


class HiddenApiBypass(JavaObject):
    _path = "org.lsposed.hiddenapibypass.HiddenApiBypass"

    @staticmethod
    def addHiddenApiExemptions(*args):
        return True

    setHiddenApiExemptions = clearHiddenApiExemptions = addHiddenApiExemptions

    @staticmethod
    def invoke(kind, target, name, *args):
        return getattr(target if target is not None else lookup(kind.path) if isinstance(kind, JavaClass) else kind, str(name))(*args)

    @staticmethod
    def newInstance(kind, *args):
        return (kind.newInstance if isinstance(kind, JavaClass) else kind)(*args)


class DexClassLoader(JavaObject):
    _path = "dalvik.system.DexClassLoader"

    def __init__(self, *args):
        _ayu.unsupported("DexClassLoader")

    def loadClass(self, name, *args):
        found = lookup(str(name))
        if found is None or is_phantom(found):
            raise phantom("java.lang.ClassNotFoundException")(str(name))
        return phantom("java.lang.Class").forName(str(name))

    findClass = loadClass

    def getParent(self):
        return None


class DateFormatFast(JavaObject):
    _path = "org.telegram.messenger.time.FastDateFormat"

    def __init__(self, pattern="", *args):
        self._pattern = str(pattern)

    @staticmethod
    def getInstance(pattern="dd.MM.yyyy", *args):
        return DateFormatFast(pattern)

    def format(self, value, *args):
        if isinstance(value, _ayu_jlang.Calendar):
            value = value.getTime()
        return _ayu_jlang.SimpleDateFormat(self._pattern).format(value)

    def parse(self, text):
        return _ayu_jlang.SimpleDateFormat(self._pattern).parse(text)

    def getPattern(self):
        return self._pattern


for _path in ("java.lang.Iterable", "java.lang.Comparable", "java.lang.Enum", "java.lang.Void", "java.lang.Process", "java.lang.AutoCloseable", "java.lang.Cloneable", "java.lang.Package", "java.lang.Override", "java.lang.Deprecated", "java.lang.FunctionalInterface", "java.lang.SafeVarargs", "java.lang.SuppressWarnings", "java.io.Serializable", "java.io.Closeable", "java.io.FileDescriptor", "java.util.Observer", "java.util.EventListener", "java.util.EventObject", "java.util.RandomAccess", "java.util.Spliterator", "java.net.Authenticator", "java.net.ProxySelector", "java.net.CookiePolicy", "java.security.Provider", "java.security.cert.X509Certificate", "java.security.cert.Certificate", "javax.net.ssl.TrustManager", "javax.net.ssl.KeyManager", "javax.net.ssl.HostnameVerifier", "javax.net.ssl.SSLSession", "com.google.gson.annotations.SerializedName", "com.google.gson.annotations.Expose", "com.google.gson.TypeAdapter", "com.google.gson.JsonDeserializer", "com.google.gson.JsonSerializer", "kotlin.coroutines.Continuation", "org.xml.sax.helpers.DefaultHandler", "org.xml.sax.Attributes"):
    if lookup(_path) is None:
        provide(_path)
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
register({
    "java.util.IdentityHashMap": HashMap,
    "java.util.Dictionary": HashMap,
    "java.util.AbstractMap": HashMap,
    "java.util.AbstractMap.SimpleEntry": Entry,
    "java.util.AbstractMap.SimpleImmutableEntry": Entry,
    "java.util.Map.Entry": Entry,
    "java.util.OptionalLong": OptionalNumber,
    "java.util.OptionalDouble": OptionalNumber,
    "java.util.SplittableRandom": _ayu_jlang.Random,
    "java.util.stream.LongStream": _ayu_jlang.Stream,
    "java.util.stream.DoubleStream": _ayu_jlang.Stream,
    "java.util.regex.MatchResult": _ayu_jlang.Matcher,
    "java.lang.InheritableThreadLocal": lookup("java.lang.ThreadLocal"),
    "java.io.FilterInputStream": InputStream,
    "java.io.FilterOutputStream": OutputStream,
    "java.io.PushbackInputStream": InputStream,
    "java.nio.MappedByteBuffer": _ayu_jlang.ByteBuffer,
    "java.nio.channels.ReadableByteChannel": _StreamChannel,
    "java.nio.channels.WritableByteChannel": _StreamChannel,
    "java.net.MulticastSocket": DatagramSocket,
    "javax.net.ssl.SSLServerSocketFactory": SSLSocketFactory,
    "javax.net.SocketFactory": SSLSocketFactory,
    "org.json.JSONWriter": JSONStringer,
    "org.w3c.dom.Node": Node,
    "org.w3c.dom.Document": Node,
    "org.w3c.dom.Attr": Node,
    "org.w3c.dom.Text": Node,
    "android.util.JsonToken": JsonToken,
    "com.google.gson.stream.JsonReader": JsonReader,
    "com.google.gson.stream.JsonWriter": JsonWriter,
    "com.google.gson.stream.JsonToken": JsonToken,
    "kotlin.text.Charsets": _ayu_jlang.StandardCharsets,
    "dalvik.system.PathClassLoader": DexClassLoader,
    "dalvik.system.InMemoryDexClassLoader": DexClassLoader,
    "dalvik.system.BaseDexClassLoader": DexClassLoader
})
