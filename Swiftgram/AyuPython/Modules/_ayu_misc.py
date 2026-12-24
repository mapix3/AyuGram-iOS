import math
import struct
import sys
import threading
import time
import traceback

import _ayu
import _ayu_android as droid
import _ayu_graphics as art
import _ayu_java
import _ayu_jlang as jlang
import _ayu_jmore as jmore
import _ayu_threads as threads
import _ayu_ui as ui
from _ayu_java import ArrayList, JavaObject, implements, jarray, notify, phantom, provide, real, register, run_callable
from _ayu_system import Bean

DENSITY = ui.DENSITY


def failure(name, text=""):
    return phantom(name)(text)


class StackTraceElement(JavaObject):
    _path = "java.lang.StackTraceElement"

    def __init__(self, owner="", method="", file=None, line=-1, *args):
        self.owner, self.method, self.file, self.line = str(owner), str(method), file, int(line or -1)

    def getClassName(self):
        return self.owner

    def getMethodName(self):
        return self.method

    def getFileName(self):
        return self.file

    def getLineNumber(self):
        return self.line

    def isNativeMethod(self):
        return False

    def toString(self):
        return self.owner + "." + self.method + "(" + (str(self.file) + (":" + str(self.line) if self.line > 0 else "") if self.file else "Unknown Source") + ")"

    __str__ = toString


def _trace(frames):
    return ArrayList([StackTraceElement(item.filename.rsplit("/", 1)[-1].removesuffix(".py"), item.name, item.filename.rsplit("/", 1)[-1], item.lineno) for item in reversed(frames)])


def _own_trace(self):
    kept = self.__dict__.get("_trace")
    return kept if kept is not None else _trace(traceback.extract_tb(self.__traceback__))


def _keep_trace(self, values):
    self._trace = ArrayList(real(values) or ())


def _thread_trace(self):
    native = getattr(self, "_native", None)
    frame = sys._current_frames().get(native.ident if native is not None and native.ident else threading.get_ident())
    return _trace(traceback.extract_stack(frame)) if frame is not None else ArrayList()


jlang.Throwable.getStackTrace = _own_trace
jlang.Throwable.setStackTrace = _keep_trace
jlang.Throwable.fillInStackTrace = lambda self: self
jlang.Throwable.initCause = lambda self, cause: setattr(self, "__cause__", cause) or self
jlang.Throwable.addSuppressed = lambda self, error: self.__dict__.setdefault("_others", ArrayList()).append(error)
jlang.Throwable.getSuppressed = lambda self: self.__dict__.get("_others") or ArrayList()
threads.Thread.getStackTrace = _thread_trace


class ListIterator(JavaObject):
    _path = "java.util.ListIterator"

    def __init__(self, values=None, start=0):
        self._values = values if values is not None else ArrayList()
        self._at = int(start)
        self._last = -1

    def hasNext(self):
        return self._at < len(self._values)

    def next(self):
        if not self.hasNext():
            raise failure("java.util.NoSuchElementException")
        self._last, self._at = self._at, self._at + 1
        return self._values[self._last]

    def hasPrevious(self):
        return self._at > 0

    def previous(self):
        if not self.hasPrevious():
            raise failure("java.util.NoSuchElementException")
        self._at -= 1
        self._last = self._at
        return self._values[self._at]

    def nextIndex(self):
        return self._at

    def previousIndex(self):
        return self._at - 1

    def _known(self):
        if self._last < 0:
            raise failure("java.lang.IllegalStateException")
        return self._last

    def set(self, value):
        self._values[self._known()] = value

    def remove(self):
        index = self._known()
        del self._values[index]
        self._at -= index < self._at
        self._last = -1

    def add(self, value):
        self._values.insert(self._at, value)
        self._at += 1
        self._last = -1

    def forEachRemaining(self, consumer):
        while self.hasNext():
            notify(consumer, "accept", self.next())

    def __iter__(self):
        while self.hasNext():
            yield self.next()


ArrayList.listIterator = lambda self, start=0: ListIterator(self, start)


class ResourceBundle(JavaObject):
    _path = "java.util.ResourceBundle"

    @staticmethod
    def getBundle(name, *args):
        raise failure("java.util.MissingResourceException", "Can't find bundle for base name " + str(name))


class ServiceLoader(JavaObject):
    _path = "java.util.ServiceLoader"

    @staticmethod
    def load(*args):
        return ArrayList()

    loadInstalled = load


class StreamSupport(JavaObject):
    _path = "java.util.stream.StreamSupport"

    @staticmethod
    def stream(source, *args):
        return jlang.Stream(source)


ArrayList.spliterator = lambda self: self
_ayu_java.HashSet.spliterator = lambda self: ArrayList(self)


class SynchronousQueue(threads.BlockingQueue):
    _path = "java.util.concurrent.SynchronousQueue"

    def __init__(self, *args):
        super().__init__()
        self.waiting = 0
        self.taken = 0

    def _taker(self, limit, unit=None):
        with self.condition:
            self.waiting += 1
            self.condition.notify_all()
            try:
                if not threads.block(self.condition, lambda: len(self) > 0, limit):
                    return None
                value = list.pop(self, 0)
                self.taken += 1
                self.condition.notify_all()
                return value
            finally:
                self.waiting -= 1

    def take(self):
        return self._taker(None)

    def poll(self, limit=0, unit=None):
        return self._taker(threads.seconds(limit, unit))

    def _giver(self, value, limit):
        with self.condition:
            mine = self.taken + len(self) + 1
            if limit is not None and not threads.block(self.condition, lambda: self.waiting > len(self), limit):
                return False
            self.append(value)
            self.condition.notify_all()
            if not threads.block(self.condition, lambda: self.taken >= mine, limit):
                if value in self:
                    list.remove(self, value)
                return False
            return True

    def put(self, value):
        self._giver(value, None)

    def offer(self, value, limit=0, unit=None):
        return self._giver(value, threads.seconds(limit, unit))

    def remainingCapacity(self):
        return 0


class Exchanger(JavaObject):
    _path = "java.util.concurrent.Exchanger"

    def __init__(self):
        self.condition = threading.Condition()
        self.slot = None

    def exchange(self, value, limit=None, unit=None):
        with self.condition:
            if self.slot is not None:
                mine, self.slot = self.slot, None
                mine[1], mine[2] = value, True
                self.condition.notify_all()
                return mine[0]
            mine = self.slot = [value, None, False]
            if not threads.block(self.condition, lambda: mine[2], None if limit is None else threads.seconds(limit, unit)):
                if self.slot is mine:
                    self.slot = None
                raise failure("java.util.concurrent.TimeoutException")
            return mine[1]


class Phaser(JavaObject):
    _path = "java.util.concurrent.Phaser"

    def __init__(self, parties=0, *args):
        self.condition = threading.Condition()
        self.parties = int(parties) if isinstance(parties, int) else 0
        self.arrived, self.phase, self.ended = 0, 0, False

    def onAdvance(self, phase, parties):
        return parties == 0

    def register(self):
        with self.condition:
            self.parties += 1
            return self.phase

    def bulkRegister(self, count):
        with self.condition:
            self.parties += int(count)
            return self.phase

    def _arrive(self, leaves=0):
        with self.condition:
            phase = self.phase
            self.arrived += 1
            if self.arrived >= self.parties:
                self.arrived, self.parties = 0, self.parties - leaves
                self.ended = self.ended or bool(self.onAdvance(phase, self.parties))
                self.phase += 1
                self.condition.notify_all()
            elif leaves:
                self.arrived -= 1
                self.parties -= leaves
            return phase

    def arrive(self):
        return self._arrive()

    def arriveAndDeregister(self):
        return self._arrive(1)

    def awaitAdvance(self, phase):
        with self.condition:
            threads.block(self.condition, lambda: self.phase != phase or self.ended)
            return self.phase

    awaitAdvanceInterruptibly = awaitAdvance

    def arriveAndAwaitAdvance(self):
        return self.awaitAdvance(self._arrive())

    def getPhase(self):
        return self.phase

    def getRegisteredParties(self):
        return self.parties

    def getArrivedParties(self):
        return self.arrived

    def isTerminated(self):
        return self.ended

    def forceTermination(self):
        with self.condition:
            self.ended = True
            self.condition.notify_all()


class AtomicArray(JavaObject):
    _path = "java.util.concurrent.atomic.AtomicReferenceArray"
    blank = None

    def __init__(self, source=0):
        self.values = [self.blank] * source if isinstance(source, int) else list(source)
        self.guard = threading.RLock()

    def get(self, index):
        return self.values[int(index)]

    getPlain = getAcquire = get

    def set(self, index, value):
        self.values[int(index)] = value

    lazySet = setPlain = setRelease = set

    def length(self):
        return len(self.values)

    def _change(self, index, fn, before=False):
        with self.guard:
            old = self.values[int(index)]
            self.values[int(index)] = fresh = fn(old)
            return old if before else fresh

    def getAndSet(self, index, value):
        return self._change(index, lambda old: value, True)

    def compareAndSet(self, index, expected, value):
        with self.guard:
            old = self.values[int(index)]
            if old is expected or old == expected:
                self.values[int(index)] = value
                return True
            return False

    weakCompareAndSet = compareAndSet

    def updateAndGet(self, index, fn):
        return self._change(index, lambda old: notify(fn, "apply", old))

    def getAndUpdate(self, index, fn):
        return self._change(index, lambda old: notify(fn, "apply", old), True)

    def toString(self):
        return "[" + ", ".join(jlang.String.valueOf(item) for item in self.values) + "]"

    __str__ = toString


class AtomicIntegerArray(AtomicArray):
    _path = "java.util.concurrent.atomic.AtomicIntegerArray"
    blank = 0

    def addAndGet(self, index, amount):
        return self._change(index, lambda old: old + amount)

    def getAndAdd(self, index, amount):
        return self._change(index, lambda old: old + amount, True)

    def incrementAndGet(self, index):
        return self.addAndGet(index, 1)

    def decrementAndGet(self, index):
        return self.addAndGet(index, -1)

    def getAndIncrement(self, index):
        return self.getAndAdd(index, 1)

    def getAndDecrement(self, index):
        return self.getAndAdd(index, -1)


class AtomicLongArray(AtomicIntegerArray):
    _path = "java.util.concurrent.atomic.AtomicLongArray"


class LockSupport(JavaObject):
    _path = "java.util.concurrent.locks.LockSupport"
    _permits = {}
    _condition = threading.Condition()

    @staticmethod
    def _wait(limit):
        identifier = threading.get_ident()
        with LockSupport._condition:
            threads.block(LockSupport._condition, lambda: LockSupport._permits.get(identifier), limit)
            LockSupport._permits.pop(identifier, None)

    @staticmethod
    def park(*args):
        LockSupport._wait(None)

    @staticmethod
    def parkNanos(*args):
        LockSupport._wait(max(0, int(args[-1])) / 1e9)

    @staticmethod
    def parkUntil(*args):
        LockSupport._wait(max(0.0, int(args[-1]) / 1000 - time.time()))

    @staticmethod
    def unpark(thread):
        native = getattr(thread, "_native", None)
        with LockSupport._condition:
            LockSupport._permits[native.ident if native is not None else threading.get_ident()] = True
            LockSupport._condition.notify_all()


provide("java.util.concurrent.locks.Condition")


class ChoiceFormat(JavaObject):
    _path = "java.text.ChoiceFormat"

    def __init__(self, first, second=None):
        if second is None:
            self.limits, self.words = [], []
            for part in str(first).split("|"):
                for mark in ("<", "#", "\u2264"):
                    head, found, tail = part.partition(mark)
                    if found:
                        value = float(head.strip().replace("\u221e", "inf"))
                        self.limits.append(math.nextafter(value, math.inf) if mark == "<" else value)
                        self.words.append(tail)
                        break
        else:
            self.limits, self.words = [float(item) for item in first], [str(item) for item in second]

    def format(self, value, *args):
        index = max((index for index, limit in enumerate(self.limits) if float(value) >= limit), default=0)
        return self.words[index]

    def getLimits(self):
        return jarray(float)(self.limits)

    def getFormats(self):
        return ArrayList(self.words)


class CompactNumberFormat(JavaObject):
    _path = "java.text.CompactNumberFormat"

    def format(self, value, *args):
        value = float(value)
        for limit, mark in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
            if abs(value) >= limit:
                shown = value / limit
                return (str(round(shown)) if abs(shown) >= 10 or round(shown, 0) == round(shown, 1) else str(round(shown, 1))) + mark
        return str(round(value))


class StringCharacterIterator(JavaObject):
    _path = "java.text.StringCharacterIterator"
    DONE = "\uffff"

    def __init__(self, text, *args):
        self.text = str(text)
        self.start, self.end = (int(args[0]), int(args[1])) if len(args) >= 2 else (0, len(self.text))
        self.at = int(args[-1]) if len(args) in (1, 3) else self.start

    def current(self):
        return self.text[self.at] if self.start <= self.at < self.end else self.DONE

    def first(self):
        self.at = self.start
        return self.current()

    def last(self):
        self.at = max(self.start, self.end - 1)
        return self.current()

    def next(self):
        self.at = min(self.end, self.at + 1)
        return self.current()

    def previous(self):
        if self.at <= self.start:
            return self.DONE
        self.at -= 1
        return self.current()

    def setIndex(self, index):
        self.at = int(index)
        return self.current()

    def getIndex(self):
        return self.at

    def getBeginIndex(self):
        return self.start

    def getEndIndex(self):
        return self.end


class SaxAttributes(JavaObject):
    _path = "org.xml.sax.helpers.AttributesImpl"

    def __init__(self, values=()):
        self._pairs = list(dict(values).items())

    def getLength(self):
        return len(self._pairs)

    def getQName(self, index):
        return self._pairs[index][0] if 0 <= index < len(self._pairs) else None

    def getLocalName(self, index):
        name = self.getQName(index)
        return None if name is None else name.rpartition(":")[2]

    def getValue(self, *args):
        key = args[-1]
        if isinstance(key, int):
            return self._pairs[key][1] if 0 <= key < len(self._pairs) else None
        return next((value for name, value in self._pairs if name == str(key) or len(args) == 2 and name.rpartition(":")[2] == str(key)), None)

    def getIndex(self, *args):
        return next((index for index, (name, _) in enumerate(self._pairs) if name == str(args[-1])), -1)


class SaxParser(JavaObject):
    _path = "javax.xml.parsers.SAXParser"

    def __init__(self):
        self.handler = None

    def getXMLReader(self):
        return self

    def setContentHandler(self, handler):
        self.handler = handler

    def _idle(self, *args):
        pass

    setErrorHandler = setDTDHandler = setEntityResolver = setFeature = setProperty = _idle

    def parse(self, source, handler=None):
        from xml.parsers import expat
        handler = real(handler) or self.handler
        reader = expat.ParserCreate()
        reader.buffer_text = True

        def tell(name, *args):
            if implements(handler, name):
                getattr(handler, name)(*args)
        reader.StartElementHandler = lambda name, values: tell("startElement", "", name.rpartition(":")[2], name, SaxAttributes(values))
        reader.EndElementHandler = lambda name: tell("endElement", "", name.rpartition(":")[2], name)
        reader.CharacterDataHandler = lambda text: tell("characters", ArrayList(text), 0, len(text))
        tell("startDocument")
        try:
            reader.Parse(jmore._markup(real(source)), True)
        except expat.ExpatError as error:
            raise failure("org.xml.sax.SAXParseException", str(error)) from None
        tell("endDocument")


class SaxFactory(JavaObject):
    _path = "javax.xml.parsers.SAXParserFactory"

    @staticmethod
    def newInstance(*args):
        return SaxFactory()

    def newSAXParser(self):
        return SaxParser()

    setNamespaceAware = setValidating = setFeature = lambda self, *args: None


class VMRuntime(JavaObject):
    _path = "dalvik.system.VMRuntime"

    @staticmethod
    def getRuntime():
        return VMRuntime()

    def is64Bit(self):
        return True

    def vmInstructionSet(self):
        return "arm64"

    def setHiddenApiExemptions(self, *args):
        pass

    def getTargetSdkVersion(self):
        return 35


class Parcel(JavaObject):
    _path = "android.os.Parcel"

    def __init__(self):
        self.items, self.at = [], 0

    @staticmethod
    def obtain(*args):
        return Parcel()

    def recycle(self):
        self.items, self.at = [], 0

    def _write(self, value, *args):
        del self.items[self.at:]
        self.items.append(value)
        self.at += 1

    def _read(self, *args):
        if self.at >= len(self.items):
            return None
        self.at += 1
        return self.items[self.at - 1]

    def _number(self, *args):
        value = self._read()
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else int(value or 0)

    def readByteArray(self, target):
        value = bytes(self._read() or b"")
        target[:len(value)] = value

    def writeBoolean(self, value):
        self._write(1 if value else 0)

    def readBoolean(self):
        return bool(self._read())

    def writeParcelable(self, value, *args):
        self._write(value)

    def dataPosition(self):
        return self.at

    def setDataPosition(self, value):
        self.at = max(0, min(len(self.items), int(value)))

    def dataSize(self):
        return len(self.items)

    def dataAvail(self):
        return len(self.items) - self.at

    def setDataSize(self, value):
        del self.items[int(value):]

    def marshall(self):
        return _pack(self.items)

    def unmarshall(self, data, start=0, count=None):
        data = bytes(item & 255 for item in data)[int(start):]
        self.items, self.at = _unpack(data if count is None else data[:int(count)]), 0


for _name in ("Int", "Long", "Float", "Double", "Byte"):
    setattr(Parcel, "write" + _name, Parcel._write)
    setattr(Parcel, "read" + _name, Parcel._number)
for _name in ("String", "Value", "Bundle", "List", "Map", "StringList", "StringArray", "IntArray", "LongArray", "FloatArray", "Serializable", "TypedList", "StrongBinder", "TypedObject", "SparseArray", "PersistableBundle", "Size", "CharSequence"):
    setattr(Parcel, "write" + _name, Parcel._write)
    setattr(Parcel, "read" + _name, Parcel._read)
Parcel.writeByteArray = Parcel._write
Parcel.createByteArray = Parcel.createStringArray = Parcel.createIntArray = Parcel.createLongArray = Parcel.createStringArrayList = Parcel.createTypedArrayList = Parcel.readParcelable = Parcel.readArrayList = Parcel._read


def _pack(items):
    out = []
    for item in items:
        if isinstance(item, bool) or isinstance(item, int):
            out.append(b"i" + struct.pack("<q", ((int(item) + (1 << 63)) & (1 << 64) - 1) - (1 << 63)))
        elif isinstance(item, float):
            out.append(b"d" + struct.pack("<d", item))
        elif item is None:
            out.append(b"n")
        elif isinstance(item, (bytes, bytearray)):
            out.append(b"b" + struct.pack("<i", len(item)) + bytes(item))
        elif isinstance(item, (list, tuple)):
            inner = _pack(item)
            out.append(b"l" + struct.pack("<i", len(inner)) + inner)
        else:
            text = str(item).encode("utf-8")
            out.append(b"s" + struct.pack("<i", len(text)) + text)
    return b"".join(out)


def _unpack(data):
    out, at = [], 0
    while at < len(data):
        kind, at = data[at:at + 1], at + 1
        if kind == b"n":
            out.append(None)
        elif kind in (b"i", b"d"):
            out.append(struct.unpack_from("<q" if kind == b"i" else "<d", data, at)[0])
            at += 8
        elif kind in (b"b", b"l", b"s"):
            size = struct.unpack_from("<i", data, at)[0]
            part = data[at + 4:at + 4 + size]
            at += 4 + size
            out.append(part if kind == b"b" else ArrayList(_unpack(part)) if kind == b"l" else part.decode("utf-8", "replace"))
        else:
            raise failure("android.os.BadParcelableException", "unknown data")
    return out


class MemoryFile(JavaObject):
    _path = "android.os.MemoryFile"

    def __init__(self, name=None, size=0):
        self.data = bytearray(int(size))

    def length(self):
        return len(self.data)

    def readBytes(self, target, start, place, count):
        part = self.data[int(start):int(start) + int(count)]
        target[int(place):int(place) + len(part)] = [item - 256 if item > 127 else item for item in part] if not isinstance(target, bytearray) else part
        return len(part)

    def writeBytes(self, source, start, place, count):
        part = bytes(int(item) & 255 for item in source[int(start):int(start) + int(count)])
        if int(place) + len(part) > len(self.data):
            raise failure("java.lang.IndexOutOfBoundsException")
        self.data[int(place):int(place) + len(part)] = part

    def getInputStream(self):
        return phantom("java.io.ByteArrayInputStream")(bytes(self.data))

    def close(self):
        self.data = bytearray()


class UriMatcher(JavaObject):
    _path = "android.content.UriMatcher"
    NO_MATCH = -1

    def __init__(self, default=-1):
        self.default, self.routes = int(default), []

    def addURI(self, host, path, code):
        self.routes.append((host, [part for part in str(path or "").strip("/").split("/") if part], int(code)))

    def match(self, uri):
        parts = [part for part in str(uri.getPath() or "").split("/") if part]
        for host, wanted, code in self.routes:
            if host in (uri.getAuthority(), "*") and len(wanted) == len(parts) and all(item == "*" or item == "#" and part.isdigit() or item == part for item, part in zip(wanted, parts)):
                return code
        return self.default


class DocumentsContract(JavaObject):
    _path = "android.provider.DocumentsContract"
    EXTRA_INITIAL_URI = "android.provider.extra.INITIAL_URI"
    Document = provide("android.provider.DocumentsContract.Document", COLUMN_DOCUMENT_ID="document_id", COLUMN_DISPLAY_NAME="_display_name", COLUMN_MIME_TYPE="mime_type", COLUMN_SIZE="_size", COLUMN_LAST_MODIFIED="last_modified", COLUMN_FLAGS="flags", MIME_TYPE_DIR="vnd.android.document/directory")

    @staticmethod
    def isDocumentUri(context, uri):
        return uri is not None and uri.getScheme() == "content" and "/document/" in str(uri.getPath() or "")

    @staticmethod
    def getDocumentId(uri):
        path = [part for part in str(uri.getPath() or "").split("/") if part]
        if "document" not in path[:-1]:
            raise failure("java.lang.IllegalArgumentException", "Invalid URI: " + str(uri))
        return "/".join(path[path.index("document") + 1:])

    @staticmethod
    def getTreeDocumentId(uri):
        path = [part for part in str(uri.getPath() or "").split("/") if part]
        return "/".join(path[path.index("tree") + 1:]) if "tree" in path else ""

    @staticmethod
    def buildDocumentUri(host, identifier):
        return phantom("android.net.Uri").parse("content://" + str(host) + "/document/" + phantom("android.net.Uri").encode(str(identifier)))

    @staticmethod
    def deleteDocument(*args):
        return False


class SQLiteQueryBuilder(JavaObject):
    _path = "android.database.sqlite.SQLiteQueryBuilder"

    def __init__(self):
        self.tables, self.where, self.columns, self.once = "", "", None, False

    def setTables(self, value):
        self.tables = str(value)

    def getTables(self):
        return self.tables

    def appendWhere(self, value):
        self.where += str(value)

    def appendWhereEscapeString(self, value):
        self.where += "'" + str(value).replace("'", "''") + "'"

    def setProjectionMap(self, values):
        self.columns = real(values)

    def setDistinct(self, value):
        self.once = bool(value)

    def setStrict(self, *args):
        pass

    @staticmethod
    def buildQueryString(once, tables, columns, where, group, having, order, limit):
        sql = "SELECT " + ("DISTINCT " if once else "") + (", ".join(str(item) for item in real(columns) or ()) or "*") + " FROM " + str(tables)
        for word, part in ((" WHERE ", where), (" GROUP BY ", group), (" HAVING ", having), (" ORDER BY ", order), (" LIMIT ", limit)):
            if real(part):
                sql += word + str(part)
        return sql

    def buildQuery(self, columns, where, group=None, having=None, order=None, limit=None):
        if self.columns and real(columns):
            columns = [self.columns.get(item, item) for item in real(columns)]
        parts = ["(" + str(part) + ")" for part in (self.where, real(where)) if part]
        return self.buildQueryString(self.once, self.tables, columns, " AND ".join(parts), group, having, order, limit)

    def query(self, database, columns, where, values, group=None, having=None, order=None, limit=None, *args):
        return database.rawQuery(self.buildQuery(columns, where, group, having, order, limit), values)


class TimeUtils(JavaObject):
    _path = "android.util.TimeUtils"

    @staticmethod
    def formatDuration(value, *args):
        value = int(value)
        if not value:
            return "0"
        out, rest = "+" if value > 0 else "-", abs(value)
        for size, mark in ((86400000, "d"), (3600000, "h"), (60000, "m"), (1000, "s")):
            if rest >= size or len(out) > 1:
                out += str(rest // size) + mark
                rest %= size
        return out + str(rest) + "ms"

    @staticmethod
    def getTimeZone(*args):
        return phantom("java.util.TimeZone").getDefault()


provide("android.util.EventLog", writeEvent=staticmethod(lambda *args: 0))
provide("android.provider.ContactsContract", AUTHORITY="com.android.contacts", Contacts=provide("android.provider.ContactsContract.Contacts", _ID="_id", DISPLAY_NAME="display_name", HAS_PHONE_NUMBER="has_phone_number", CONTENT_TYPE="vnd.android.cursor.dir/contact", CONTENT_ITEM_TYPE="vnd.android.cursor.item/contact"))
provide("android.provider.CalendarContract", AUTHORITY="com.android.calendar", EXTRA_EVENT_BEGIN_TIME="beginTime", EXTRA_EVENT_END_TIME="endTime", EXTRA_EVENT_ALL_DAY="allDay")
provide("android.provider.Telephony", Sms=provide("android.provider.Telephony.Sms", ADDRESS="address", BODY="body", DATE="date", READ="read", TYPE="type"))


class ActivityOptions(JavaObject):
    _path = "android.app.ActivityOptions"

    @staticmethod
    def makeCustomAnimation(*args):
        return ActivityOptions()

    makeScaleUpAnimation = makeBasic = makeSceneTransitionAnimation = makeThumbnailScaleUpAnimation = makeClipRevealAnimation = makeCustomAnimation

    def toBundle(self):
        return droid.Bundle()


class Lifecycles(JavaObject):
    _path = "android.app.Application.ActivityLifecycleCallbacks"


class Application(droid.Context):
    _path = "android.app.Application"
    ActivityLifecycleCallbacks = Lifecycles

    @staticmethod
    def getProcessName():
        return droid.Context().getPackageName()


def _lifecycle(self, callbacks):
    space = _ayu.current()
    known = space.state.get("lifecycles")
    if known is None:
        known = space.state["lifecycles"] = []

        def told(*names):
            def run(*args):
                activity = phantom("org.telegram.ui.LaunchActivity").instance
                for item in list(known):
                    for name in names:
                        if implements(item, name):
                            notify(item, name, activity)
            return run
        space.state["event_hooks"].setdefault("app.foreground", []).append(told("onActivityStarted", "onActivityResumed"))
        space.state["event_hooks"].setdefault("app.background", []).append(told("onActivityPaused", "onActivityStopped"))
    known.append(callbacks)


def _unlifecycle(self, callbacks):
    known = _ayu.current().state.get("lifecycles") or []
    known[:] = [item for item in known if item is not callbacks]


droid.Context.registerActivityLifecycleCallbacks = _lifecycle
droid.Context.unregisterActivityLifecycleCallbacks = _unlifecycle
droid.Context.registerComponentCallbacks = droid.Context.unregisterComponentCallbacks = lambda self, *args: None
droid.Context.getApplication = lambda self: phantom("org.telegram.messenger.ApplicationLoader").applicationContext


class Instrumentation(JavaObject):
    _path = "android.app.Instrumentation"

    def getTargetContext(self):
        return droid.Context()

    getContext = getTargetContext

    def runOnMainSync(self, task):
        run_callable(task)

    def waitForIdleSync(self):
        pass


class Filter(JavaObject):
    _path = "android.widget.Filter"

    class FilterResults(JavaObject):
        _path = "android.widget.Filter.FilterResults"

        def __init__(self, *args):
            self.values, self.count = None, 0

    def __init__(self, *args):
        self._order = 0

    def performFiltering(self, text):
        return Filter.FilterResults()

    def publishResults(self, text, results):
        pass

    def convertResultToString(self, value):
        return "" if value is None else str(value)

    def filter(self, text, listener=None):
        self._order = order = self.__dict__.get("_order", 0) + 1

        def show(results):
            if order == self._order:
                self.publishResults(text, results)
                notify(listener, "onFilterComplete", results.count if results is not None else -1)

        def work():
            _ayu.later(show, 0, self.performFiltering(text))
        _ayu.spawn(work, name="Filter")


Filter.FilterListener = provide("android.widget.Filter.FilterListener")
provide("android.widget.Filterable")


class _ArrayFilter(Filter):
    _path = "android.widget.ArrayAdapter.ArrayFilter"

    def __init__(self, adapter):
        super().__init__()
        self.adapter = adapter

    def performFiltering(self, text):
        adapter, out = self.adapter, Filter.FilterResults()
        known = adapter.__dict__.setdefault("_originals", ArrayList(adapter._values))
        text = str(text or "").lower()
        out.values = ArrayList([item for item in known if not text or any(part.startswith(text) for part in [str(item).lower()] + str(item).lower().split(" "))])
        out.count = len(out.values)
        return out

    def publishResults(self, text, results):
        self.adapter._values = ArrayList(results.values)
        self.adapter.notifyDataSetChanged()


def _array_filter(self):
    if self.__dict__.get("_sieve") is None:
        self._sieve = _ArrayFilter(self)
    return self._sieve


ui.ArrayAdapter.getFilter = _array_filter


class Toolbar(ui.LinearLayout):
    _path = "androidx.appcompat.widget.Toolbar"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setOrientation(0)
        self.setGravity(16)
        self.setPadding(16 * DENSITY, 0, 16 * DENSITY, 0)
        self.setMinimumHeight(56 * DENSITY)
        self._back = ui.ImageView(context)
        self._back.setVisibility(8)
        self._title, self._subtitle = ui.TextView(context), ui.TextView(context)
        self._title.setTextSize(1, 20)
        self._title.setTypeface(droid.Typeface.DEFAULT_BOLD)
        self._title.setTextColor(ui.Theme.getColor("windowBackgroundWhiteBlackText"))
        self._subtitle.setTextSize(1, 14)
        self._subtitle.setTextColor(ui.Theme.getColor("windowBackgroundWhiteGrayText"))
        self._subtitle.setVisibility(8)
        words = ui.LinearLayout(context)
        words.setOrientation(1)
        words.addView(self._title)
        words.addView(self._subtitle)
        params = phantom("android.widget.LinearLayout").LayoutParams
        self.addView(self._back, params(24 * DENSITY, 24 * DENSITY))
        self.addView(words, params(0, -2, 1.0))

    def _put(self, view, text):
        view.setText("" if text is None else text)
        view.setVisibility(8 if text is None and view is self._subtitle else 0)

    def setTitle(self, text):
        self._put(self._title, text)

    def getTitle(self):
        return self._title.getText()

    def setSubtitle(self, text):
        self._put(self._subtitle, text)

    def getSubtitle(self):
        return self._subtitle.getText()

    def setTitleTextColor(self, value):
        self._title.setTextColor(value)

    def setSubtitleTextColor(self, value):
        self._subtitle.setTextColor(value)

    def setNavigationIcon(self, value):
        if isinstance(real(value), int):
            self._back.setImageResource(value)
        else:
            self._back.setImageDrawable(value)
        self._back.setVisibility(0 if real(value) is not None else 8)

    def setNavigationOnClickListener(self, listener):
        self._back.setOnClickListener(listener)

    setLogo = setNavigationContentDescription = setPopupTheme = setContentInsetsAbsolute = setContentInsetsRelative = lambda self, *args: None


class RemoteViews(Bean):
    _path = "android.widget.RemoteViews"


class EdgeEffect(JavaObject):
    _path = "android.widget.EdgeEffect"

    def __init__(self, *args):
        self.color = 0

    def isFinished(self):
        return True

    def getColor(self):
        return self.color

    def setColor(self, value):
        self.color = int(value)

    def draw(self, *args):
        return False

    def getDistance(self):
        return 0.0

    def onPullDistance(self, *args):
        return 0.0

    setSize = finish = onPull = onRelease = onAbsorb = lambda self, *args: None


class Magnifier(JavaObject):
    _path = "android.widget.Magnifier"

    def __init__(self, *args):
        pass

    show = dismiss = update = lambda self, *args: None

    def getWidth(self):
        return 100 * DENSITY

    def getHeight(self):
        return 48 * DENSITY


class ActionMode(Bean):
    _path = "android.view.ActionMode"
    TYPE_PRIMARY = 0
    TYPE_FLOATING = 1
    Callback = provide("android.view.ActionMode.Callback")
    Callback2 = provide("android.view.ActionMode.Callback2")

    def finish(self):
        pass

    invalidate = finish


class AccessibilityEvent(Bean):
    _path = "android.view.accessibility.AccessibilityEvent"
    TYPE_VIEW_CLICKED = 1
    TYPE_VIEW_FOCUSED = 8
    TYPE_WINDOW_STATE_CHANGED = 32
    TYPE_ANNOUNCEMENT = 16384

    @staticmethod
    def obtain(kind=0, *args):
        out = AccessibilityEvent()
        out._values["eventType"] = kind
        out._values["text"] = ArrayList()
        return out

    def recycle(self):
        pass


class InputConnection(JavaObject):
    _path = "android.view.inputmethod.InputConnection"
    GET_TEXT_WITH_STYLES = 1

    def __init__(self, view=None, *args):
        self.view = real(view)

    def getTextBeforeCursor(self, count, *args):
        at = self.view.getSelectionStart()
        return str(self.view.getText())[max(0, at - int(count)):at]

    def getTextAfterCursor(self, count, *args):
        at = self.view.getSelectionEnd()
        return str(self.view.getText())[at:at + int(count)]

    def getSelectedText(self, *args):
        return str(self.view.getText())[self.view.getSelectionStart():self.view.getSelectionEnd()] or None

    def commitText(self, text, *args):
        self.view.getText().replace(self.view.getSelectionStart(), self.view.getSelectionEnd(), text)
        return True

    setComposingText = commitText

    def deleteSurroundingText(self, before, after):
        first, last = self.view.getSelectionStart(), self.view.getSelectionEnd()
        text = self.view.getText()
        text.delete(last, min(text.length(), last + int(after)))
        text.delete(max(0, first - int(before)), first)
        return True

    def setSelection(self, start, end):
        self.view.setSelection(start, end)
        return True

    def finishComposingText(self):
        return True

    beginBatchEdit = endBatchEdit = finishComposingText


class Camera(JavaObject):
    _path = "android.graphics.Camera"

    def __init__(self):
        self.turn = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0]]
        self.kept = []
        self.place = (0.0, 0.0, -8.0)

    def save(self):
        self.kept.append([list(row) for row in self.turn])

    def restore(self):
        if self.kept:
            self.turn = self.kept.pop()

    def _apply(self, other):
        rows = self.turn + [[0.0, 0.0, 0.0, 1.0]]
        self.turn = [[sum(row[index] * other[index][column] for index in range(4)) for column in range(4)] for row in rows[:3]]

    def translate(self, x, y, z):
        self._apply([[1.0, 0.0, 0.0, float(x)], [0.0, 1.0, 0.0, float(y)], [0.0, 0.0, 1.0, float(z)], [0.0, 0.0, 0.0, 1.0]])

    def rotateX(self, angle):
        sine, cosine = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        self._apply([[1.0, 0.0, 0.0, 0.0], [0.0, cosine, sine, 0.0], [0.0, -sine, cosine, 0.0], [0.0, 0.0, 0.0, 1.0]])

    def rotateY(self, angle):
        sine, cosine = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        self._apply([[cosine, 0.0, sine, 0.0], [0.0, 1.0, 0.0, 0.0], [-sine, 0.0, cosine, 0.0], [0.0, 0.0, 0.0, 1.0]])

    def rotateZ(self, angle):
        sine, cosine = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        self._apply([[cosine, sine, 0.0, 0.0], [-sine, cosine, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]])

    def rotate(self, x, y, z):
        self.rotateX(x)
        self.rotateY(y)
        self.rotateZ(z)

    def setLocation(self, x, y, z):
        self.place = (float(x), float(y), float(z))

    def getLocationZ(self):
        return self.place[2]

    def getMatrix(self, target):
        depth = -self.place[2] * 72.0
        (a, b, _, x), (c, d, _, y), (e, f, _, z) = self.turn
        target.setValues([a, -b, x, -c, d, -y, e / depth, -f / depth, 1.0 + z / depth])

    def applyToCanvas(self, canvas):
        matrix = art.Matrix()
        self.getMatrix(matrix)
        canvas.concat(matrix)


class RenderNode(JavaObject):
    _path = "android.graphics.RenderNode"

    def __init__(self, name=None, *args):
        self.box = (0, 0, 0, 0)
        self.picture = art.Picture()
        self.alpha = 1.0
        self.place = {"translationX": 0.0, "translationY": 0.0, "scaleX": 1.0, "scaleY": 1.0, "rotationZ": 0.0, "pivotX": None, "pivotY": None}

    def setPosition(self, *args):
        box = art._edges(args)[0]
        changed, self.box = box != self.box, tuple(int(item) for item in box)
        return changed

    def getWidth(self):
        return self.box[2] - self.box[0]

    def getHeight(self):
        return self.box[3] - self.box[1]

    def beginRecording(self, *args):
        return self.picture.beginRecording(*(args[:2] if len(args) >= 2 else (self.getWidth(), self.getHeight())))

    def endRecording(self):
        self.picture.endRecording()

    def hasDisplayList(self):
        return bool(self.picture.commands)

    def discardDisplayList(self):
        self.picture = art.Picture()

    def setAlpha(self, value):
        self.alpha = float(value)
        return True

    def getAlpha(self):
        return self.alpha

    def _draw(self, canvas):
        place = self.place
        canvas.save()
        canvas.translate(self.box[0] + place["translationX"], self.box[1] + place["translationY"])
        across = self.getWidth() / 2 if place["pivotX"] is None else place["pivotX"]
        down = self.getHeight() / 2 if place["pivotY"] is None else place["pivotY"]
        if place["rotationZ"]:
            canvas.rotate(place["rotationZ"], across, down)
        if (place["scaleX"], place["scaleY"]) != (1.0, 1.0):
            canvas.scale(place["scaleX"], place["scaleY"], across, down)
        if self.alpha < 1.0:
            canvas.saveLayerAlpha(0, 0, self.getWidth(), self.getHeight(), int(255 * self.alpha))
        self.picture.draw(canvas)
        if self.alpha < 1.0:
            canvas.restore()
        canvas.restore()

    setClipToBounds = setClipToOutline = setOutline = setRenderEffect = setUseCompositingLayer = setElevation = setHasOverlappingRendering = setProjectBackwards = lambda self, *args: True


def _placed(name):
    def store(self, value):
        self.place[name] = float(value)
        return True
    return store


for _name in ("translationX", "translationY", "scaleX", "scaleY", "rotationZ", "pivotX", "pivotY"):
    setattr(RenderNode, "set" + _name[0].upper() + _name[1:], _placed(_name))
    setattr(RenderNode, "get" + _name[0].upper() + _name[1:], lambda self, name=_name: self.place[name] or 0.0)
art.Canvas.drawRenderNode = lambda self, node: node._draw(self)


class PathDashPathEffect(art.PathEffect):
    _path = "android.graphics.PathDashPathEffect"
    Style = _ayu_java.java_enum("android.graphics.PathDashPathEffect.Style", ("TRANSLATE", "ROTATE", "MORPH"))

    def __init__(self, shape, advance, phase=0.0, style=None):
        box = art.RectF()
        shape.computeBounds(box, True)
        self.advance, self.phase = max(0.1, float(advance)), float(phase)
        self.mark = max(0.1, min(self.advance, box.width()))

    def _dash(self):
        return [[art.number(self.mark), art.number(max(0.0, self.advance - self.mark))], art.number(self.phase)]


class EmbossMaskFilter(JavaObject):
    _path = "android.graphics.EmbossMaskFilter"

    def __init__(self, *args):
        pass


class Movie(JavaObject):
    _path = "android.graphics.Movie"

    def __init__(self, bitmap):
        self.bitmap = bitmap

    @staticmethod
    def _opened(bitmap):
        return Movie(bitmap) if bitmap is not None else None

    @staticmethod
    def decodeFile(path):
        return Movie._opened(phantom("android.graphics.BitmapFactory").decodeFile(path))

    @staticmethod
    def decodeStream(stream):
        return Movie._opened(phantom("android.graphics.BitmapFactory").decodeStream(stream))

    @staticmethod
    def decodeByteArray(data, start, count):
        return Movie._opened(phantom("android.graphics.BitmapFactory").decodeByteArray(data, start, count))

    def width(self):
        return self.bitmap.getWidth()

    def height(self):
        return self.bitmap.getHeight()

    def duration(self):
        return 0

    def isOpaque(self):
        return not self.bitmap.hasAlpha()

    def setTime(self, *args):
        return False

    def draw(self, canvas, x, y, paint=None):
        canvas.drawBitmap(self.bitmap, x, y, paint)


provide("android.media.MediaMetadata", Bean)
provide("android.media.MediaMetadata.Builder", Bean)
for _name, _value in {"TITLE": "TITLE", "ARTIST": "ARTIST", "ALBUM": "ALBUM", "DURATION": "DURATION", "ALBUM_ART": "ALBUM_ART", "ART": "ART", "ART_URI": "ART_URI", "DISPLAY_TITLE": "DISPLAY_TITLE", "ALBUM_ARTIST": "ALBUM_ARTIST", "GENRE": "GENRE", "YEAR": "YEAR"}.items():
    setattr(phantom("android.media.MediaMetadata"), "METADATA_KEY_" + _name, "android.media.metadata." + _value)


class TextUtilsCompat(JavaObject):
    _path = "androidx.core.text.TextUtilsCompat"

    @staticmethod
    def htmlEncode(text):
        import html
        return html.escape(str(text)).replace("&#x27;", "&#39;")

    @staticmethod
    def getLayoutDirectionFromLocale(locale=None):
        return 1 if locale is not None and locale.getLanguage() in ("ar", "fa", "he", "iw", "ur", "yi") else 0


class MotionEventCompat(JavaObject):
    _path = "androidx.core.view.MotionEventCompat"
    ACTION_MASK = 255
    ACTION_POINTER_INDEX_MASK = 65280
    ACTION_POINTER_INDEX_SHIFT = 8

    @staticmethod
    def getActionMasked(event):
        return event.getActionMasked()

    @staticmethod
    def getActionIndex(event):
        return event.getActionIndex()


class RSAKeyGenParameterSpec(JavaObject):
    _path = "java.security.spec.RSAKeyGenParameterSpec"
    F0 = 3
    F4 = 65537

    def __init__(self, size, exponent=65537):
        self.size, self.exponent = int(size), exponent

    def getKeysize(self):
        return self.size

    def getPublicExponent(self):
        return self.exponent


register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
register({"android.widget.Toolbar": Toolbar, "android.view.inputmethod.BaseInputConnection": InputConnection})
