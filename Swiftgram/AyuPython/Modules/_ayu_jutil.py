import datetime
import decimal
import functools
import io
import math
import re
import zlib
import _ayu
import _ayu_java
import _ayu_jlang
from _ayu_java import ArrayList, HashMap, JavaObject, implements, is_phantom, java_enum, notify, register
from _ayu_jlang import ArithmeticException, EOFException, File, FileNotFound, IOException, InputStream, NumberFormatException, OutputStream, Reader, Stream, Throwable, Writer, _source_bytes, date_parse, date_text, zone_of


class Enumeration(JavaObject):
    _path = "java.util.Enumeration"

    def __init__(self, values=()):
        self.values = list(values)
        self.at = 0

    def hasMoreElements(self):
        return self.at < len(self.values)

    hasNext = hasMoreElements

    def nextElement(self):
        self.at += 1
        return self.values[self.at - 1]

    next = nextElement

    def asIterator(self):
        return self

    def __iter__(self):
        while self.at < len(self.values):
            yield self.nextElement()


class ZipException(IOException):
    _path = "java.util.zip.ZipException"


class ZipEntry(JavaObject):
    _path = "java.util.zip.ZipEntry"
    STORED = 0
    DEFLATED = 8

    def __init__(self, name, info=None):
        if isinstance(name, ZipEntry):
            name, info = name.title, name.info
        self.title = str(name)
        self.info = info
        self.method = 8 if info is None else info.compress_type
        self.stamp = None
        self.note = None

    def getName(self):
        return self.title

    toString = getName

    def isDirectory(self):
        return self.title.endswith("/")

    def getSize(self):
        return -1 if self.info is None else self.info.file_size

    def getCompressedSize(self):
        return -1 if self.info is None else self.info.compress_size

    def getCrc(self):
        return -1 if self.info is None else self.info.CRC

    def getTime(self):
        if self.stamp is not None:
            return self.stamp
        return -1 if self.info is None else int(datetime.datetime(*self.info.date_time).timestamp() * 1000)

    def setTime(self, value):
        self.stamp = int(value)

    def getMethod(self):
        return self.method

    def setMethod(self, value):
        self.method = int(value)

    def getComment(self):
        if self.note is None and self.info is not None and self.info.comment:
            return self.info.comment.decode("utf-8", "replace")
        return self.note

    def setComment(self, value):
        self.note = None if value is None else str(value)

    def setSize(self, value):
        pass

    setCompressedSize = setSize
    setCrc = setSize
    setExtra = setSize


def _archive(source):
    import zipfile
    try:
        return zipfile.ZipFile(source)
    except FileNotFoundError:
        raise FileNotFound(str(source))
    except zipfile.BadZipFile as error:
        raise ZipException(str(error))


class ZipFile(JavaObject):
    _path = "java.util.zip.ZipFile"
    OPEN_READ = 1

    def __init__(self, source, *args):
        self.source = str(source)
        self.archive = _archive(self.source)

    def getName(self):
        return self.source

    def size(self):
        return len(self.archive.infolist())

    def _all(self):
        return [ZipEntry(info.filename, info) for info in self.archive.infolist()]

    def entries(self):
        return Enumeration(self._all())

    def stream(self):
        return Stream(self._all())

    def getEntry(self, name):
        try:
            info = self.archive.getinfo(str(name))
        except KeyError:
            return None
        return ZipEntry(info.filename, info)

    def getInputStream(self, entry):
        info = entry.info if isinstance(entry, ZipEntry) and entry.info is not None else str(entry)
        try:
            return InputStream(self.archive.read(info))
        except KeyError:
            return None

    def close(self):
        self.archive.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class ZipInputStream(InputStream):
    _path = "java.util.zip.ZipInputStream"

    def __init__(self, source=b"", *args):
        super().__init__(b"")
        try:
            self.archive = _archive(io.BytesIO(_source_bytes(source)))
            self.queue = self.archive.infolist()
        except ZipException:
            self.archive = None
            self.queue = []

    def getNextEntry(self):
        self.data = b""
        self.at = 0
        if not self.queue:
            return None
        info = self.queue.pop(0)
        self.data = self.archive.read(info)
        return ZipEntry(info.filename, info)

    def closeEntry(self):
        self.at = len(self.data)


class _Packed(OutputStream):
    def __init__(self, target=None, *args):
        super().__init__(target)
        self.isFinished = False

    def _pack(self):
        return bytes(self.data)

    def flush(self):
        pass

    def finish(self):
        if self.isFinished:
            return
        self.isFinished = True
        self.data = bytearray(self._pack())
        super().flush()

    def close(self):
        self.finish()
        if isinstance(self.target, OutputStream):
            self.target.close()


class ZipOutputStream(_Packed):
    _path = "java.util.zip.ZipOutputStream"
    STORED = 0
    DEFLATED = 8

    def __init__(self, target=None, *args):
        import zipfile
        super().__init__(target)
        self.buffer = io.BytesIO()
        self.archive = zipfile.ZipFile(self.buffer, "w", zipfile.ZIP_DEFLATED)
        self.entry = None
        self.method = 8

    def setLevel(self, value):
        self.archive.compresslevel = max(0, min(9, int(value))) if int(value) >= 0 else None

    def setMethod(self, value):
        self.method = int(value)

    def setComment(self, value):
        self.archive.comment = str(value or "").encode("utf-8")

    def putNextEntry(self, entry):
        self.closeEntry()
        if entry.getName() in self.archive.namelist():
            raise ZipException("duplicate entry: " + entry.getName())
        self.entry = entry

    def closeEntry(self):
        import zipfile
        if self.entry is None:
            return
        entry, self.entry = self.entry, None
        moment = datetime.datetime.fromtimestamp(entry.stamp / 1000) if entry.stamp is not None else datetime.datetime.now()
        info = zipfile.ZipInfo(entry.getName(), (max(1980, moment.year), moment.month, moment.day, moment.hour, moment.minute, moment.second))
        info.compress_type = zipfile.ZIP_STORED if 0 in (entry.method, self.method) else zipfile.ZIP_DEFLATED
        info.external_attr = 0o755 << 16 | 16 if entry.isDirectory() else 0o644 << 16
        if entry.note:
            info.comment = entry.note.encode("utf-8")
        self.archive.writestr(info, bytes(self.data))
        self.data = bytearray()

    def _pack(self):
        self.closeEntry()
        self.archive.close()
        return self.buffer.getvalue()


class GZIPOutputStream(_Packed):
    _path = "java.util.zip.GZIPOutputStream"

    def _pack(self):
        import gzip
        return gzip.compress(bytes(self.data))


class DeflaterOutputStream(_Packed):
    _path = "java.util.zip.DeflaterOutputStream"

    def _pack(self):
        return zlib.compress(bytes(self.data))


class InflaterInputStream(InputStream):
    _path = "java.util.zip.InflaterInputStream"

    def __init__(self, source=b"", inflater=None, *args):
        try:
            super().__init__(zlib.decompress(_source_bytes(source), -15 if isinstance(inflater, Inflater) and inflater.raw else 15))
        except zlib.error as error:
            raise ZipException(str(error))


class CRC32(JavaObject):
    _path = "java.util.zip.CRC32"
    _start = 0
    _step = staticmethod(zlib.crc32)

    def __init__(self):
        self.value = self._start

    def update(self, data, offset=0, count=None):
        chunk = bytes([data & 255]) if isinstance(data, int) else _source_bytes(data)
        self.value = self._step(chunk[int(offset):] if count is None else chunk[int(offset):int(offset) + int(count)], self.value)

    def getValue(self):
        return self.value & 0xffffffff

    def reset(self):
        self.value = self._start


class Adler32(CRC32):
    _path = "java.util.zip.Adler32"
    _start = 1
    _step = staticmethod(zlib.adler32)


class Deflater(JavaObject):
    _path = "java.util.zip.Deflater"
    DEFAULT_COMPRESSION = -1
    NO_COMPRESSION = 0
    BEST_SPEED = 1
    BEST_COMPRESSION = 9
    DEFAULT_STRATEGY = 0

    def __init__(self, level=-1, nowrap=False):
        self.level = int(level)
        self.raw = bool(nowrap)
        self.reset()

    def reset(self):
        self.data = b""
        self.out = None
        self.at = 0

    def setLevel(self, value):
        self.level = int(value)

    def setInput(self, data, offset=0, count=None):
        chunk = _source_bytes(data)
        self.data += chunk[int(offset):] if count is None else chunk[int(offset):int(offset) + int(count)]

    def finish(self):
        packer = zlib.compressobj(self.level, zlib.DEFLATED, -15 if self.raw else 15)
        self.out = packer.compress(self.data) + packer.flush()

    def _take(self, target, offset, count):
        room = len(target) - int(offset) if count is None else int(count)
        chunk = self.out[self.at:self.at + room]
        for index, value in enumerate(chunk):
            target[int(offset) + index] = value
        self.at += len(chunk)
        return len(chunk)

    def deflate(self, target, offset=0, count=None, *args):
        return 0 if self.out is None else self._take(target, offset, count)

    def finished(self):
        return self.out is not None and self.at >= len(self.out)

    def needsInput(self):
        return self.out is None

    def getTotalOut(self):
        return self.at

    def end(self):
        self.reset()


class Inflater(Deflater):
    _path = "java.util.zip.Inflater"

    def __init__(self, nowrap=False):
        super().__init__(-1, nowrap)

    def _open(self):
        if self.out is None and self.data:
            worker = zlib.decompressobj(-15 if self.raw else 15)
            try:
                self.out = worker.decompress(self.data)
            except zlib.error as error:
                raise DataFormatException(str(error))
            self.isWhole = worker.eof
            self.rest = len(worker.unused_data)

    def inflate(self, target, offset=0, count=None):
        self._open()
        return 0 if self.out is None else self._take(target, offset, count)

    def finished(self):
        return self.out is not None and self.isWhole and self.at >= len(self.out)

    def needsInput(self):
        return not self.data

    def needsDictionary(self):
        return False

    def getRemaining(self):
        return self.rest if self.out is not None else len(self.data)


class DataFormatException(Throwable):
    _path = "java.util.zip.DataFormatException"


class Path(File):
    _path = "java.nio.file.Path"

    @staticmethod
    def of(first, *more):
        return Paths.get(first, *more)

    def toFile(self):
        return File(self.path)

    def toPath(self):
        return self

    def getFileName(self):
        return Path(self.getName())

    def getParent(self):
        parent = File.getParent(self)
        return None if parent is None else Path(parent)

    def getRoot(self):
        return Path("/") if self.path.startswith("/") else None

    def getNameCount(self):
        return len([part for part in self.path.split("/") if part])

    def getName(self, index=None):
        parts = [part for part in self.path.split("/") if part]
        if index is not None:
            return Path(parts[int(index)])
        return parts[-1] if parts else ""

    def resolve(self, other):
        text = str(other)
        return Path(text) if text.startswith("/") else Path(self.path, text)

    def resolveSibling(self, other):
        parent = self.getParent()
        return Path(str(other)) if parent is None else parent.resolve(other)

    def relativize(self, other):
        import os
        return Path(os.path.relpath(str(other), self.path))

    def normalize(self):
        import os
        return Path(os.path.normpath(self.path))

    def toAbsolutePath(self):
        return self

    toRealPath = toAbsolutePath

    def startsWith(self, other):
        text = str(other).rstrip("/")
        return self.path == text or self.path.startswith(text + "/")

    def endsWith(self, other):
        text = str(other)
        return self.path == text or self.path.endswith("/" + text.lstrip("/"))

    def iterator(self):
        return ArrayList([Path(part) for part in self.path.split("/") if part]).iterator()

    def toUri(self):
        return self.toURI()


class Paths(JavaObject):
    _path = "java.nio.file.Paths"

    @staticmethod
    def get(first, *more):
        text = str(first)
        if text.startswith("file://"):
            import _ayu_fs
            text = _ayu_fs.plain(text)
        for part in more[0] if len(more) == 1 and isinstance(more[0], (list, tuple)) else more:
            text = text.rstrip("/") + "/" + str(part).strip("/") if text else str(part)
        return Path(text)


class NoSuchFileException(FileNotFound):
    _path = "java.nio.file.NoSuchFileException"


class FileAlreadyExistsException(IOException, FileExistsError):
    _path = "java.nio.file.FileAlreadyExistsException"


StandardCopyOption = java_enum("java.nio.file.StandardCopyOption", ("REPLACE_EXISTING", "COPY_ATTRIBUTES", "ATOMIC_MOVE"))
StandardOpenOption = java_enum("java.nio.file.StandardOpenOption", ("READ", "WRITE", "APPEND", "TRUNCATE_EXISTING", "CREATE", "CREATE_NEW", "DELETE_ON_CLOSE", "SPARSE", "SYNC", "DSYNC"))
LinkOption = java_enum("java.nio.file.LinkOption", ("NOFOLLOW_LINKS",))


class FileTime(JavaObject):
    _path = "java.nio.file.attribute.FileTime"

    def __init__(self, stamp):
        self.stamp = int(stamp)

    @staticmethod
    def fromMillis(value):
        return FileTime(value)

    def toMillis(self):
        return self.stamp

    def toInstant(self):
        return Instant.ofEpochMilli(self.stamp)


def _files():
    import _ayu_fs
    return _ayu_fs


class Files(JavaObject):
    _path = "java.nio.file.Files"

    @staticmethod
    def exists(path, *args):
        return _files().exists(str(path))

    @staticmethod
    def notExists(path, *args):
        return not _files().exists(str(path))

    @staticmethod
    def isDirectory(path, *args):
        return _files().isdir(str(path))

    @staticmethod
    def isRegularFile(path, *args):
        return _files().isfile(str(path))

    isReadable = exists
    isWritable = exists

    @staticmethod
    def size(path):
        return len(Files.readAllBytes(path)) if not isinstance(path, (File, str)) else File(str(path)).length()

    @staticmethod
    def readAllBytes(path):
        try:
            return _files().read_bytes(str(path))
        except FileNotFoundError:
            raise NoSuchFileException(str(path))

    @staticmethod
    def readString(path, *args):
        return Files.readAllBytes(path).decode("utf-8", "replace")

    @staticmethod
    def readAllLines(path, *args):
        return ArrayList(Files.readString(path).splitlines())

    @staticmethod
    def lines(path, *args):
        return Stream(Files.readAllLines(path))

    @staticmethod
    def write(path, data, *options):
        if isinstance(data, (list, tuple)) and data and not isinstance(data[0], int):
            data = "".join(str(line) + "\n" for line in data).encode("utf-8")
        elif isinstance(data, str):
            data = data.encode("utf-8")
        else:
            data = _source_bytes(data)
        if any(option is StandardOpenOption.CREATE_NEW for option in options) and Files.exists(path):
            raise FileAlreadyExistsException(str(path))
        if any(option is StandardOpenOption.APPEND for option in options) and Files.exists(path):
            data = Files.readAllBytes(path) + data
        _files().write_bytes(str(path), data)
        return path if isinstance(path, Path) else Path(str(path))

    @staticmethod
    def writeString(path, text, *options):
        return Files.write(path, str(text), *options)

    @staticmethod
    def _room(target, options):
        if not any(option is StandardCopyOption.REPLACE_EXISTING for option in options) and Files.exists(target):
            raise FileAlreadyExistsException(str(target))

    @staticmethod
    def copy(source, target, *options):
        if isinstance(target, OutputStream):
            data = Files.readAllBytes(source)
            target.write(data)
            return len(data)
        Files._room(target, options)
        if isinstance(source, InputStream):
            data = source.readAllBytes()
            _files().write_bytes(str(target), data)
            return len(data)
        if Files.isDirectory(source):
            return Files.createDirectories(target)
        _files().write_bytes(str(target), Files.readAllBytes(source))
        return target if isinstance(target, Path) else Path(str(target))

    @staticmethod
    def move(source, target, *options):
        import os
        if not Files.exists(source):
            raise NoSuchFileException(str(source))
        if not any(option is StandardCopyOption.ATOMIC_MOVE for option in options):
            Files._room(target, options)
        os.replace(str(source), str(target))
        return target if isinstance(target, Path) else Path(str(target))

    @staticmethod
    def delete(path):
        if not Files.exists(path):
            raise NoSuchFileException(str(path))
        if not File(str(path)).delete():
            raise IOException(str(path))

    @staticmethod
    def deleteIfExists(path):
        return File(str(path)).delete()

    @staticmethod
    def createDirectories(path, *args):
        _files().makedirs(str(path))
        return path if isinstance(path, Path) else Path(str(path))

    @staticmethod
    def createDirectory(path, *args):
        if Files.exists(path):
            raise FileAlreadyExistsException(str(path))
        return Files.createDirectories(path)

    @staticmethod
    def createFile(path, *args):
        return Files.write(path, b"", StandardOpenOption.CREATE_NEW)

    @staticmethod
    def createTempFile(*args):
        names = [None if item is None else str(item) for item in args if item is None or isinstance(item, (str, File))]
        folder = names.pop(0) if len(names) == 3 else None
        prefix, suffix = (names + [None, None])[:2]
        made = File.createTempFile(prefix or "", suffix, folder)
        made.createNewFile()
        return Path(made.path)

    @staticmethod
    def createTempDirectory(*args):
        made = File.createTempFile(str(args[-1] if args and isinstance(args[-1], str) else "dir"), "")
        return Files.createDirectories(Path(made.path))

    @staticmethod
    def _walk(path, depth):
        yield Path(str(path))
        if depth > 0 and Files.isDirectory(path):
            for name in sorted(_files().listdir(str(path))):
                yield from Files._walk(Path(str(path), name), depth - 1)

    @staticmethod
    def walk(path, *args):
        return Stream(Files._walk(path, next((item for item in args if isinstance(item, int)), 1 << 30)))

    @staticmethod
    def list(path):
        return Stream([Path(str(path), name) for name in _files().listdir(str(path))])

    @staticmethod
    def newDirectoryStream(path, *args):
        return Files.list(path)

    @staticmethod
    def newInputStream(path, *args):
        return InputStream(Files.readAllBytes(path))

    @staticmethod
    def newOutputStream(path, *options):
        return _ayu_jlang.FileOutputStream(str(path), any(option is StandardOpenOption.APPEND for option in options))

    @staticmethod
    def newBufferedReader(path, *args):
        return Reader(Files.newInputStream(path))

    @staticmethod
    def newBufferedWriter(path, *options):
        return Writer(Files.newOutputStream(path, *options))

    @staticmethod
    def getLastModifiedTime(path, *args):
        return FileTime(File(str(path)).lastModified())

    @staticmethod
    def setLastModifiedTime(path, value):
        File(str(path)).setLastModified(value.toMillis())
        return path

    @staticmethod
    def probeContentType(path):
        import mimetypes
        return mimetypes.guess_type(str(path))[0]

    @staticmethod
    def isHidden(path):
        return File(str(path)).isHidden()

    @staticmethod
    def isSameFile(left, right):
        return str(left) == str(right)


@functools.total_ordering
class _Numeric(JavaObject):
    def __init__(self, value):
        self.value = value

    def _make(self, value):
        return type(self)(value)

    def _other(self, other):
        return other.value if isinstance(other, _Numeric) else other

    def __int__(self):
        return int(self.value)

    def __float__(self):
        return float(self.value)

    def __bool__(self):
        return bool(self.value)

    def __hash__(self):
        return hash(self.value)

    def __eq__(self, other):
        return isinstance(other, (_Numeric, int, float, decimal.Decimal)) and self.value == self._other(other)

    def __lt__(self, other):
        return self.value < self._other(other)

    def __neg__(self):
        return self.negate()

    def __add__(self, other):
        return self.add(self._make(self._other(other)))

    def __sub__(self, other):
        return self.subtract(self._make(self._other(other)))

    def __mul__(self, other):
        return self.multiply(self._make(self._other(other)))

    __radd__ = __add__
    __rmul__ = __mul__

    def __rsub__(self, other):
        return self._make(other).subtract(self)

    def add(self, other):
        return self._make(self.value + self._other(other))

    def subtract(self, other):
        return self._make(self.value - self._other(other))

    def multiply(self, other):
        return self._make(self.value * self._other(other))

    def negate(self):
        return self._make(-self.value)

    def abs(self):
        return self._make(abs(self.value))

    def signum(self):
        return (self.value > 0) - (self.value < 0)

    def compareTo(self, other):
        other = self._other(other)
        return (self.value > other) - (self.value < other)

    def equals(self, other):
        return isinstance(other, type(self)) and self == other

    def hashCode(self):
        return hash(self.value) & 0x7fffffff

    def max(self, other):
        return self if self.compareTo(other) >= 0 else other

    def min(self, other):
        return self if self.compareTo(other) <= 0 else other

    def _wrapped(self, bits):
        value = int(self.value) & (1 << bits) - 1
        return value - (1 << bits) if value >> bits - 1 else value

    def longValue(self):
        return self._wrapped(64)

    def intValue(self):
        return self._wrapped(32)

    def doubleValue(self):
        return float(self.value)

    floatValue = doubleValue

    def _exact(self, bits):
        value = int(self.value)
        if value != self.value or not -(1 << bits - 1) <= value < 1 << bits - 1:
            raise ArithmeticException("out of range")
        return value

    def longValueExact(self):
        return self._exact(64)

    def intValueExact(self):
        return self._exact(32)

    def toString(self, *args):
        return str(self.value)


class BigInteger(_Numeric):
    _path = "java.math.BigInteger"

    def __init__(self, value=0, extra=None):
        if isinstance(value, str):
            try:
                value = int(value, int(extra) if extra is not None else 10)
            except ValueError:
                raise NumberFormatException("For input string: \"" + value + "\"")
        elif isinstance(value, (bytes, bytearray, list)):
            value = int.from_bytes(_source_bytes(value), "big", signed=True)
        elif isinstance(value, int) and isinstance(extra, (bytes, bytearray, list)):
            value = value * int.from_bytes(_source_bytes(extra), "big")
        elif isinstance(value, int) and extra is not None:
            import random
            value = random.SystemRandom().getrandbits(value) if value > 0 else 0
        super().__init__(int(value))

    def _make(self, value):
        return BigInteger(int(value))

    def __index__(self):
        return self.value

    @staticmethod
    def valueOf(value):
        return BigInteger(int(value))

    def _divisor(self, other):
        other = self._other(other)
        if other == 0:
            raise ArithmeticException("BigInteger divide by zero")
        return other

    def divide(self, other):
        other = self._divisor(other)
        value = abs(self.value) // abs(other)
        return BigInteger(-value if (self.value < 0) != (other < 0) else value)

    def remainder(self, other):
        return BigInteger(self.value - self.divide(other).value * self._divisor(other))

    def divideAndRemainder(self, other):
        return ArrayList([self.divide(other), self.remainder(other)])

    def mod(self, other):
        if self._divisor(other) < 0:
            raise ArithmeticException("BigInteger: modulus not positive")
        return BigInteger(self.value % self._other(other))

    def pow(self, exponent):
        return BigInteger(self.value ** int(exponent))

    def modPow(self, exponent, modulus):
        return BigInteger(pow(self.value, self._other(exponent), self._divisor(modulus)))

    def modInverse(self, modulus):
        try:
            return BigInteger(pow(self.value, -1, self._divisor(modulus)))
        except ValueError:
            raise ArithmeticException("BigInteger not invertible.")

    def gcd(self, other):
        return BigInteger(math.gcd(self.value, self._other(other)))

    def sqrt(self):
        return BigInteger(math.isqrt(self.value))

    def and_(self, other):
        return BigInteger(self.value & self._other(other))

    def or_(self, other):
        return BigInteger(self.value | self._other(other))

    def not_(self):
        return BigInteger(~self.value)

    def xor(self, other):
        return BigInteger(self.value ^ self._other(other))

    def shiftLeft(self, count):
        return BigInteger(self.value << int(count) if int(count) >= 0 else self.value >> -int(count))

    def shiftRight(self, count):
        return self.shiftLeft(-int(count))

    def testBit(self, index):
        return bool(self.value >> int(index) & 1)

    def setBit(self, index):
        return BigInteger(self.value | 1 << int(index))

    def clearBit(self, index):
        return BigInteger(self.value & ~(1 << int(index)))

    def bitLength(self):
        return (self.value if self.value >= 0 else ~self.value).bit_length()

    def bitCount(self):
        return bin(self.value if self.value >= 0 else ~self.value).count("1")

    def toByteArray(self):
        return self.value.to_bytes(self.bitLength() // 8 + 1, "big", signed=True)

    def isProbablePrime(self, *args):
        value = abs(self.value)
        small = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
        if value < 2 or any(value % item == 0 for item in small):
            return value in small
        shift = (value - 1 & 1 - value).bit_length() - 1
        for base in small:
            current = pow(base, value - 1 >> shift, value)
            if current in (1, value - 1):
                continue
            for _ in range(shift - 1):
                current = current * current % value
                if current == value - 1:
                    break
            else:
                return False
        return True

    def nextProbablePrime(self):
        value = self.value + 1
        while not BigInteger(value).isProbablePrime():
            value += 1
        return BigInteger(value)

    @staticmethod
    def probablePrime(bits, *args):
        import random
        source = random.SystemRandom()
        while True:
            value = BigInteger(source.getrandbits(int(bits)) | 1 << int(bits) - 1 | 1)
            if value.isProbablePrime():
                return value

    def toString(self, radix=10):
        radix = int(radix)
        if radix == 10:
            return str(self.value)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        value = abs(self.value)
        out = ""
        while value:
            value, index = divmod(value, radix)
            out = digits[index] + out
        return ("-" if self.value < 0 else "") + (out or "0")


setattr(BigInteger, "and", BigInteger.and_)
setattr(BigInteger, "or", BigInteger.or_)
setattr(BigInteger, "not", BigInteger.not_)
for _name, _value in (("ZERO", 0), ("ONE", 1), ("TWO", 2), ("TEN", 10)):
    setattr(BigInteger, _name, BigInteger(_value))


RoundingMode = java_enum("java.math.RoundingMode", ("UP", "DOWN", "CEILING", "FLOOR", "HALF_UP", "HALF_DOWN", "HALF_EVEN", "UNNECESSARY"))
_CONTEXT = decimal.Context(prec=400, Emax=999999, Emin=-999999)


def _rounding(value):
    if isinstance(value, int):
        value = RoundingMode.values()[value]
    name = str(value) if value is not None and not is_phantom(value) else "UNNECESSARY"
    return None if name == "UNNECESSARY" else "ROUND_" + name


class MathContext(JavaObject):
    _path = "java.math.MathContext"

    def __init__(self, precision=0, rounding=None):
        self.precision = int(precision)
        self.rounding = rounding if rounding is not None else RoundingMode.HALF_UP

    def getPrecision(self):
        return self.precision

    def apply(self, value):
        if not self.precision:
            return value
        return decimal.Context(prec=self.precision, rounding=_rounding(self.rounding) or decimal.ROUND_HALF_UP, Emax=999999, Emin=-999999).plus(value)


MathContext.UNLIMITED = MathContext(0)
MathContext.DECIMAL32 = MathContext(7, RoundingMode.HALF_EVEN)
MathContext.DECIMAL64 = MathContext(16, RoundingMode.HALF_EVEN)
MathContext.DECIMAL128 = MathContext(34, RoundingMode.HALF_EVEN)


class BigDecimal(_Numeric):
    _path = "java.math.BigDecimal"
    ROUND_UP, ROUND_DOWN, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, ROUND_HALF_DOWN, ROUND_HALF_EVEN, ROUND_UNNECESSARY = range(8)

    def __init__(self, value=0, extra=None):
        if isinstance(value, _Numeric):
            value = value.value
        try:
            value = value if isinstance(value, decimal.Decimal) else decimal.Decimal(value)
        except (decimal.InvalidOperation, ValueError, TypeError):
            raise NumberFormatException(str(value))
        if isinstance(extra, int):
            value = value.scaleb(-extra, _CONTEXT)
        elif isinstance(extra, MathContext):
            value = extra.apply(value)
        super().__init__(value)

    @staticmethod
    def valueOf(value, scale=None):
        return BigDecimal(repr(value) if isinstance(value, float) else value, scale)

    def _round(self, value, args):
        return BigDecimal(args[0].apply(value) if args and isinstance(args[0], MathContext) else value)

    def add(self, other, *args):
        return self._round(_CONTEXT.add(self.value, decimal.Decimal(self._other(other))), args)

    def subtract(self, other, *args):
        return self._round(_CONTEXT.subtract(self.value, decimal.Decimal(self._other(other))), args)

    def multiply(self, other, *args):
        return self._round(_CONTEXT.multiply(self.value, decimal.Decimal(self._other(other))), args)

    def divide(self, other, *args):
        other = decimal.Decimal(self._other(other))
        if other == 0:
            raise ArithmeticException("/ by zero")
        value = _CONTEXT.divide(self.value, other)
        if args and isinstance(args[0], MathContext):
            return BigDecimal(args[0].apply(value))
        if args:
            scale = int(args[0]) if len(args) == 2 else self.scale()
            return BigDecimal(value).setScale(scale, args[-1])
        if _CONTEXT.multiply(value, other) != self.value:
            raise ArithmeticException("Non-terminating decimal expansion; no exact representable decimal result.")
        short = value.normalize(_CONTEXT)
        return BigDecimal(short).setScale(max(self.scale() - BigDecimal(other).scale(), -short.as_tuple().exponent))

    def remainder(self, other, *args):
        return BigDecimal(_CONTEXT.remainder(self.value, decimal.Decimal(self._other(other))))

    def divideToIntegralValue(self, other, *args):
        return BigDecimal(_CONTEXT.divide_int(self.value, decimal.Decimal(self._other(other))))

    def pow(self, exponent, *args):
        return self._round(_CONTEXT.power(self.value, int(exponent)), args)

    def sqrt(self, *args):
        return self._round(_CONTEXT.sqrt(self.value), args)

    def round(self, context):
        return BigDecimal(context.apply(self.value))

    def scale(self):
        return -self.value.as_tuple().exponent

    def precision(self):
        return len(self.value.as_tuple().digits)

    def unscaledValue(self):
        return BigInteger(int(self.value.scaleb(self.scale(), _CONTEXT)))

    def setScale(self, scale, rounding=None):
        mode = _rounding(rounding)
        value = self.value.quantize(decimal.Decimal((0, (1,), -int(scale))), mode or decimal.ROUND_HALF_UP, _CONTEXT)
        if mode is None and value != self.value:
            raise ArithmeticException("Rounding necessary")
        return BigDecimal(value)

    def stripTrailingZeros(self):
        return BigDecimal(self.value.normalize(_CONTEXT))

    def movePointLeft(self, count):
        return BigDecimal(self.value.scaleb(-int(count), _CONTEXT))

    def movePointRight(self, count):
        return BigDecimal(self.value.scaleb(int(count), _CONTEXT))

    def toBigInteger(self):
        return BigInteger(int(self.value))

    def toPlainString(self):
        return format(self.value, "f")

    toEngineeringString = toPlainString

    def toString(self):
        return str(self.value)


for _name, _value in (("ZERO", 0), ("ONE", 1), ("TEN", 10)):
    setattr(BigDecimal, _name, BigDecimal(_value))


ChronoUnit = java_enum("java.time.temporal.ChronoUnit", ("NANOS", "MICROS", "MILLIS", "SECONDS", "MINUTES", "HOURS", "HALF_DAYS", "DAYS", "WEEKS", "MONTHS", "YEARS", "DECADES", "CENTURIES"))
_SECONDS = {"NANOS": 1e-9, "MICROS": 1e-6, "MILLIS": 1e-3, "SECONDS": 1, "MINUTES": 60, "HOURS": 3600, "HALF_DAYS": 43200, "DAYS": 86400, "WEEKS": 604800}
_MONTHS = {"MONTHS": 1, "YEARS": 12, "DECADES": 120, "CENTURIES": 1200}


def _between(unit, start, end):
    name = str(unit)
    left, right = start._moment(), end._moment()
    if (left.tzinfo is None) != (right.tzinfo is None):
        left, right = left.replace(tzinfo=None), right.replace(tzinfo=None)
    if name in _MONTHS:
        months = (right.year - left.year) * 12 + right.month - left.month
        if months > 0 and (right.day, right.time()) < (left.day, left.time()):
            months -= 1
        elif months < 0 and (right.day, right.time()) > (left.day, left.time()):
            months += 1
        return int(months / _MONTHS[name])
    span = right - left
    micros = (span.days * 86400 + span.seconds) * 1000000 + span.microseconds
    if name in ("NANOS", "MICROS"):
        return micros * (1000 if name == "NANOS" else 1)
    size = int(_SECONDS[name] * 1000000)
    return abs(micros) // size * (1 if micros >= 0 else -1)


ChronoUnit.between = _between
ChronoUnit.getDuration = lambda self: Duration.ofSeconds(int(_SECONDS.get(str(self), 86400 * 30.44 * _MONTHS.get(str(self), 1))))
TextStyle = java_enum("java.time.format.TextStyle", ("FULL", "FULL_STANDALONE", "SHORT", "SHORT_STANDALONE", "NARROW", "NARROW_STANDALONE"))
FormatStyle = java_enum("java.time.format.FormatStyle", ("FULL", "LONG", "MEDIUM", "SHORT"))
DayOfWeek = java_enum("java.time.DayOfWeek", ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"))
Month = java_enum("java.time.Month", ("JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"))


def _named(kind, letter, sample):
    count = len(kind.values())
    kind.getValue = lambda self: self._ordinal + 1
    kind.of = staticmethod(lambda value: kind.values()[int(value) - 1])
    kind.plus = lambda self, amount: kind.values()[(self._ordinal + int(amount)) % count]
    kind.minus = lambda self, amount: self.plus(-int(amount))

    def display(self, style=None, locale=None):
        name = str(style or "FULL")
        text = date_text((letter[1] if "STANDALONE" in name else letter[0]) * (4 if name.startswith("FULL") else 3), sample(self._ordinal), None if locale is None else locale.getLanguage())
        return text[:1] if name.startswith("NARROW") else text
    kind.getDisplayName = display


_named(DayOfWeek, "EE", lambda index: datetime.datetime(2024, 1, 1 + index))
_named(Month, "ML", lambda index: datetime.datetime(2024, 1 + index, 1))


class DateTimeException(Throwable, ValueError):
    _path = "java.time.DateTimeException"


class DateTimeParseException(DateTimeException):
    _path = "java.time.format.DateTimeParseException"


class ZoneId(JavaObject):
    _path = "java.time.ZoneId"

    def __init__(self, name="Z", zone=None):
        self.title = str(name)
        self.zone = zone if zone is not None else zone_of(name)
        if self.zone is None:
            raise DateTimeException("Unknown time-zone ID: " + self.title)

    @staticmethod
    def of(name, *args):
        return ZoneId(name)

    @staticmethod
    def systemDefault():
        return ZoneId(_ayu_jlang.TimeZone.getDefault().getID())

    @staticmethod
    def getAvailableZoneIds():
        import zoneinfo
        return _ayu_java.HashSet(zoneinfo.available_timezones())

    def getId(self):
        return self.title

    toString = getId

    def normalized(self):
        return self

    def getTotalSeconds(self):
        return int(datetime.datetime.now(self.zone).utcoffset().total_seconds())


class ZoneOffset(ZoneId):
    _path = "java.time.ZoneOffset"

    @staticmethod
    def of(name):
        return ZoneOffset(name)

    @staticmethod
    def ofTotalSeconds(value):
        value = int(value)
        text = "%s%02d:%02d" % ("-" if value < 0 else "+", abs(value) // 3600, abs(value) // 60 % 60)
        return ZoneOffset(text if value else "Z", datetime.timezone(datetime.timedelta(seconds=value)))

    @staticmethod
    def ofHours(value):
        return ZoneOffset.ofTotalSeconds(int(value) * 3600)

    @staticmethod
    def ofHoursMinutes(hours, minutes):
        return ZoneOffset.ofTotalSeconds(int(hours) * 3600 + int(minutes) * 60)


ZoneOffset.UTC = ZoneOffset("Z", datetime.timezone.utc)


@functools.total_ordering
class Duration(JavaObject):
    _path = "java.time.Duration"

    def __init__(self, micros=0):
        self.micros = int(micros)

    @staticmethod
    def between(start, end):
        return Duration(ChronoUnit.MICROS.between(start, end))

    @staticmethod
    def of(amount, unit):
        return Duration(int(amount) * int(_SECONDS[str(unit)] * 1000000))

    @staticmethod
    def parse(text):
        found = re.fullmatch(r"([-+]?)P(?:([-+]?\d+)D)?(?:T(?:([-+]?\d+)H)?(?:([-+]?\d+)M)?(?:([-+]?\d+(?:\.\d+)?)S)?)?", str(text).strip(), re.I)
        if found is None:
            raise DateTimeParseException("Text cannot be parsed to a Duration")
        total = sum(float(value) * size for value, size in zip(found.groups()[1:], (86400, 3600, 60, 1)) if value)
        return Duration(round(total * 1000000) * (-1 if found.group(1) == "-" else 1))

    def getSeconds(self):
        return self.micros // 1000000

    toSeconds = getSeconds

    def getNano(self):
        return self.micros % 1000000 * 1000

    def toMillis(self):
        return self.micros // 1000

    def toNanos(self):
        return self.micros * 1000

    def toMinutes(self):
        return self.getSeconds() // 60

    def toHours(self):
        return self.getSeconds() // 3600

    def toDays(self):
        return self.getSeconds() // 86400

    toDaysPart = toDays

    def toHoursPart(self):
        return self.toHours() % 24

    def toMinutesPart(self):
        return self.toMinutes() % 60

    def toSecondsPart(self):
        return self.getSeconds() % 60

    def toMillisPart(self):
        return self.toMillis() % 1000

    def plus(self, other, unit=None):
        return Duration(self.micros + (other.micros if unit is None else Duration.of(other, unit).micros))

    def minus(self, other, unit=None):
        return Duration(self.micros - (other.micros if unit is None else Duration.of(other, unit).micros))

    def multipliedBy(self, value):
        return Duration(self.micros * int(value))

    def dividedBy(self, value):
        return self.micros // value.micros if isinstance(value, Duration) else Duration(self.micros // int(value))

    def negated(self):
        return Duration(-self.micros)

    def abs(self):
        return Duration(abs(self.micros))

    def isNegative(self):
        return self.micros < 0

    def isZero(self):
        return self.micros == 0

    def compareTo(self, other):
        return (self.micros > other.micros) - (self.micros < other.micros)

    def __eq__(self, other):
        return isinstance(other, Duration) and self.micros == other.micros

    def __lt__(self, other):
        return self.micros < other.micros

    def __hash__(self):
        return hash(self.micros)

    def toString(self):
        if not self.micros:
            return "PT0S"
        sign = "-" if self.micros < 0 else ""
        total, micros = divmod(abs(self.micros), 1000000)
        out = "PT"
        for size, letter in ((3600, "H"), (60, "M")):
            count, total = divmod(total, size)
            if count:
                out += sign + str(count) + letter
        if total or micros:
            out += sign + str(total) + (("." + "%06d" % micros).rstrip("0") if micros else "") + "S"
        return out


Duration.ZERO = Duration()
for _name, _unit in (("Days", "DAYS"), ("Hours", "HOURS"), ("Minutes", "MINUTES"), ("Seconds", "SECONDS"), ("Millis", "MILLIS")):
    setattr(Duration, "of" + _name, staticmethod(functools.partial(lambda size, amount, *args: Duration(int(amount) * size + (int(args[0]) // 1000 if args else 0)), int(_SECONDS[_unit] * 1000000))))
    setattr(Duration, "plus" + _name, functools.partialmethod(lambda self, size, amount: Duration(self.micros + int(amount) * size), int(_SECONDS[_unit] * 1000000)))
    setattr(Duration, "minus" + _name, functools.partialmethod(lambda self, size, amount: Duration(self.micros - int(amount) * size), int(_SECONDS[_unit] * 1000000)))


class Period(JavaObject):
    _path = "java.time.Period"

    def __init__(self, years=0, months=0, days=0):
        self.years, self.months, self.days = int(years), int(months), int(days)

    @staticmethod
    def of(years, months, days):
        return Period(years, months, days)

    @staticmethod
    def ofDays(value):
        return Period(0, 0, value)

    @staticmethod
    def ofWeeks(value):
        return Period(0, 0, int(value) * 7)

    @staticmethod
    def ofMonths(value):
        return Period(0, value, 0)

    @staticmethod
    def ofYears(value):
        return Period(value, 0, 0)

    @staticmethod
    def between(start, end):
        months = ChronoUnit.MONTHS.between(start, end)
        rest = ChronoUnit.DAYS.between(start.plusMonths(months), end)
        return Period(int(months / 12), int(math.fmod(months, 12)), rest)

    def getYears(self):
        return self.years

    def getMonths(self):
        return self.months

    def getDays(self):
        return self.days

    def toTotalMonths(self):
        return self.years * 12 + self.months

    def isZero(self):
        return not (self.years or self.months or self.days)

    def isNegative(self):
        return self.years < 0 or self.months < 0 or self.days < 0

    def toString(self):
        return "P" + ("".join(str(value) + letter for value, letter in ((self.years, "Y"), (self.months, "M"), (self.days, "D")) if value) or "0D")


def _shifted(moment, months):
    import calendar
    year, month = divmod(moment.year * 12 + moment.month - 1 + months, 12)
    return moment.replace(year=year, month=month + 1, day=min(moment.day, calendar.monthrange(year, month + 1)[1]))


@functools.total_ordering
class _Temporal(JavaObject):
    def __init__(self, value):
        self.value = value

    def _moment(self):
        return self.value

    def _with(self, moment):
        return type(self)(moment)

    @classmethod
    def now(cls, *args):
        zone = args[0].zone if args and isinstance(args[0], ZoneId) else None
        return cls._from(datetime.datetime.now(zone))

    @classmethod
    def _from(cls, moment):
        return cls(moment)

    @classmethod
    def parse(cls, text, formatter=None):
        text = str(text).strip()
        try:
            if formatter is not None:
                return cls._from(formatter._parse(text))
            if cls is LocalTime:
                return cls(datetime.time.fromisoformat(text))
            name = re.search(r"\[([^\]]+)\]$", text)
            text = re.sub(r"(\.\d{6})\d+", r"\1", text[:name.start()] if name else text)
            moment = datetime.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text)
            return cls._from(moment.astimezone(zone_of(name.group(1))) if name and moment.tzinfo is not None else moment)
        except (ValueError, TypeError):
            raise DateTimeParseException("Text '" + text + "' could not be parsed")

    def getYear(self):
        return self._moment().year

    def getMonthValue(self):
        return self._moment().month

    def getMonth(self):
        return Month.of(self._moment().month)

    def getDayOfMonth(self):
        return self._moment().day

    def getDayOfWeek(self):
        return DayOfWeek.of(self._moment().isoweekday())

    def getDayOfYear(self):
        return self._moment().timetuple().tm_yday

    def getHour(self):
        return self._moment().hour

    def getMinute(self):
        return self._moment().minute

    def getSecond(self):
        return self._moment().second

    def getNano(self):
        return self._moment().microsecond * 1000

    def lengthOfMonth(self):
        import calendar
        return calendar.monthrange(self.getYear(), self.getMonthValue())[1]

    def isLeapYear(self):
        import calendar
        return calendar.isleap(self.getYear())

    def lengthOfYear(self):
        return 366 if self.isLeapYear() else 365

    def plus(self, amount, unit=None):
        if isinstance(amount, Period):
            return self._with(_shifted(self._moment(), amount.toTotalMonths()) + datetime.timedelta(days=amount.days))
        if isinstance(amount, Duration):
            return self._with(self._moment() + datetime.timedelta(microseconds=amount.micros))
        name = str(unit)
        if name in _MONTHS:
            return self._with(_shifted(self._moment(), int(amount) * _MONTHS[name]))
        return self._with(self._moment() + datetime.timedelta(seconds=int(amount) * _SECONDS[name]))

    def minus(self, amount, unit=None):
        if isinstance(amount, Period):
            return self.plus(Period(-amount.years, -amount.months, -amount.days))
        return self.plus(amount.negated()) if isinstance(amount, Duration) else self.plus(-int(amount), unit)

    def _changed(self, **fields):
        return self._with(self._moment().replace(**fields))

    def withYear(self, value):
        return self._with(_shifted(self._moment(), (int(value) - self.getYear()) * 12))

    def withMonth(self, value):
        return self._with(_shifted(self._moment(), int(value) - self.getMonthValue()))

    def withDayOfMonth(self, value):
        return self._changed(day=int(value))

    def withDayOfYear(self, value):
        return self._with(self._moment().replace(month=1, day=1) + datetime.timedelta(days=int(value) - 1))

    def withHour(self, value):
        return self._changed(hour=int(value))

    def withMinute(self, value):
        return self._changed(minute=int(value))

    def withSecond(self, value):
        return self._changed(second=int(value))

    def withNano(self, value):
        return self._changed(microsecond=int(value) // 1000)

    def truncatedTo(self, unit):
        order = ("DAYS", "HOURS", "MINUTES", "SECONDS")
        name = str(unit)
        if name in ("NANOS", "MICROS"):
            return self
        moment = self._moment()
        if name == "MILLIS":
            return self._changed(microsecond=moment.microsecond // 1000 * 1000)
        fields = ("hour", "minute", "second", "microsecond")[order.index(name):]
        return self._changed(**{field: 0 for field in fields})

    def until(self, other, unit=None):
        return Period.between(self, other) if unit is None else ChronoUnit.valueOf(str(unit)).between(self, other)

    def _pair(self, other):
        left, right = self._moment(), other._moment()
        if (left.tzinfo is None) != (right.tzinfo is None):
            return left.replace(tzinfo=None), right.replace(tzinfo=None)
        return left, right

    def isBefore(self, other):
        left, right = self._pair(other)
        return left < right

    def isAfter(self, other):
        left, right = self._pair(other)
        return left > right

    def isEqual(self, other):
        left, right = self._pair(other)
        return left == right

    def compareTo(self, other):
        return self.isAfter(other) - self.isBefore(other)

    def __eq__(self, other):
        return isinstance(other, _Temporal) and type(self) is type(other) and self._moment() == other._moment()

    def __lt__(self, other):
        return self.isBefore(other)

    def __hash__(self):
        return hash(self._moment())

    def format(self, formatter):
        return formatter.format(self)

    def toLocalDate(self):
        return LocalDate(self._moment().date())

    def toLocalTime(self):
        return LocalTime(self._moment().time())

    def toLocalDateTime(self):
        return LocalDateTime(self._moment().replace(tzinfo=None))

    def _aware(self, zone=None):
        moment = self._moment()
        if zone is not None and moment.tzinfo is None:
            return moment.replace(tzinfo=zone.zone)
        return moment

    def toInstant(self, zone=None):
        return Instant(self._aware(zone).astimezone(datetime.timezone.utc))

    def toEpochSecond(self, zone=None):
        return math.floor(self._aware(zone).timestamp())


for _name, _unit in (("Years", "YEARS"), ("Months", "MONTHS"), ("Weeks", "WEEKS"), ("Days", "DAYS"), ("Hours", "HOURS"), ("Minutes", "MINUTES"), ("Seconds", "SECONDS"), ("Millis", "MILLIS"), ("Nanos", "NANOS")):
    setattr(_Temporal, "plus" + _name, functools.partialmethod(lambda self, unit, amount: self.plus(int(amount), unit), _unit))
    setattr(_Temporal, "minus" + _name, functools.partialmethod(lambda self, unit, amount: self.plus(-int(amount), unit), _unit))


class LocalDate(_Temporal):
    _path = "java.time.LocalDate"

    def _moment(self):
        return datetime.datetime(self.value.year, self.value.month, self.value.day)

    @classmethod
    def _from(cls, moment):
        return cls(moment.date())

    _with = _from

    @staticmethod
    def of(year, month, day):
        return LocalDate(datetime.date(int(year), month.getValue() if implements(month, "getValue") else int(month), int(day)))

    @staticmethod
    def ofEpochDay(value):
        return LocalDate(datetime.date(1970, 1, 1) + datetime.timedelta(days=int(value)))

    @staticmethod
    def ofYearDay(year, day):
        return LocalDate(datetime.date(int(year), 1, 1) + datetime.timedelta(days=int(day) - 1))

    def toEpochDay(self):
        return (self.value - datetime.date(1970, 1, 1)).days

    def atStartOfDay(self, zone=None):
        moment = self._moment()
        return LocalDateTime(moment) if zone is None else ZonedDateTime(moment.replace(tzinfo=zone.zone), zone)

    def atTime(self, *args):
        value = args[0].value if isinstance(args[0], LocalTime) else datetime.time(*[int(item) for item in args])
        return LocalDateTime(datetime.datetime.combine(self.value, value))

    def toString(self):
        return self.value.isoformat()


class LocalTime(_Temporal):
    _path = "java.time.LocalTime"

    def _moment(self):
        return datetime.datetime.combine(datetime.date(1970, 1, 1), self.value)

    @classmethod
    def _from(cls, moment):
        return cls(moment.time())

    _with = _from

    @staticmethod
    def of(hour, minute=0, second=0, nano=0):
        return LocalTime(datetime.time(int(hour), int(minute), int(second), int(nano) // 1000))

    @staticmethod
    def ofSecondOfDay(value):
        return LocalTime((datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=int(value))).time())

    def toSecondOfDay(self):
        return self.value.hour * 3600 + self.value.minute * 60 + self.value.second

    def atDate(self, day):
        return day.atTime(self)

    def toString(self):
        return self.value.isoformat("minutes") if not self.value.second and not self.value.microsecond else self.value.isoformat()


LocalTime.MIDNIGHT = LocalTime.MIN = LocalTime.of(0)
LocalTime.NOON = LocalTime.of(12)
LocalTime.MAX = LocalTime.of(23, 59, 59, 999999000)


class LocalDateTime(_Temporal):
    _path = "java.time.LocalDateTime"

    @classmethod
    def _from(cls, moment):
        return cls(moment.replace(tzinfo=None))

    @staticmethod
    def of(first, second, *args):
        if isinstance(first, LocalDate):
            return first.atTime(second)
        month = second.getValue() if implements(second, "getValue") else int(second)
        values = [int(item) for item in args]
        if len(values) == 5:
            values[4] //= 1000
        return LocalDateTime(datetime.datetime(int(first), month, *values))

    @staticmethod
    def ofEpochSecond(value, nano=0, zone=None):
        return LocalDateTime(datetime.datetime.fromtimestamp(int(value), zone.zone if zone is not None else datetime.timezone.utc).replace(tzinfo=None, microsecond=int(nano) // 1000))

    @staticmethod
    def ofInstant(instant, zone):
        return instant.atZone(zone).toLocalDateTime()

    def atZone(self, zone):
        return ZonedDateTime(self.value.replace(tzinfo=zone.zone), zone)

    atOffset = atZone

    def toString(self):
        return self.value.isoformat("T", "minutes") if not self.value.second and not self.value.microsecond else self.value.isoformat()


class ZonedDateTime(_Temporal):
    _path = "java.time.ZonedDateTime"

    def __init__(self, value, zone=None):
        super().__init__(value)
        self.zone = zone

    def _with(self, moment):
        return type(self)(moment, self.zone)

    @classmethod
    def now(cls, zone=None):
        zone = zone if isinstance(zone, ZoneId) else ZoneId.systemDefault()
        return cls(datetime.datetime.now(zone.zone), zone)

    @classmethod
    def _from(cls, moment):
        if moment.tzinfo is None:
            raise ValueError("a time zone is missing")
        return cls(moment)

    @classmethod
    def of(cls, *args):
        zone = args[-1]
        return cls(LocalDateTime.of(*args[:-1]).value.replace(tzinfo=zone.zone), zone) if not isinstance(args[0], LocalDateTime) else cls(args[0].value.replace(tzinfo=zone.zone), zone)

    @classmethod
    def ofInstant(cls, instant, zone):
        return cls(instant.value.astimezone(zone.zone), zone)

    def getZone(self):
        return self.zone if self.zone is not None else self.getOffset()

    def getOffset(self):
        return ZoneOffset.ofTotalSeconds(self.value.utcoffset().total_seconds())

    def withZoneSameInstant(self, zone):
        return type(self)(self.value.astimezone(zone.zone), zone)

    withOffsetSameInstant = withZoneSameInstant

    def withZoneSameLocal(self, zone):
        return type(self)(self.value.replace(tzinfo=zone.zone), zone)

    def toOffsetDateTime(self):
        return OffsetDateTime(self.value, self.getOffset())

    def toZonedDateTime(self):
        return ZonedDateTime(self.value, self.zone)

    def toString(self):
        offset = self.getOffset().getId()
        name = self.getZone().getId()
        return self.toLocalDateTime().toString() + offset + ("" if type(self) is OffsetDateTime or name == offset else "[" + name + "]")


class OffsetDateTime(ZonedDateTime):
    _path = "java.time.OffsetDateTime"


class Instant(_Temporal):
    _path = "java.time.Instant"

    @classmethod
    def now(cls, *args):
        return cls(datetime.datetime.now(datetime.timezone.utc))

    @classmethod
    def _from(cls, moment):
        return cls((moment if moment.tzinfo is not None else moment.replace(tzinfo=datetime.timezone.utc)).astimezone(datetime.timezone.utc))

    @staticmethod
    def ofEpochMilli(value):
        return Instant(datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(milliseconds=int(value)))

    @staticmethod
    def ofEpochSecond(value, nano=0):
        return Instant(datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(seconds=int(value), microseconds=int(nano) // 1000))

    def toEpochMilli(self):
        return (self.value - datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)) // datetime.timedelta(milliseconds=1)

    def getEpochSecond(self):
        return self.toEpochMilli() // 1000

    def atZone(self, zone):
        return ZonedDateTime(self.value.astimezone(zone.zone), zone)

    def atOffset(self, zone):
        return OffsetDateTime(self.value.astimezone(zone.zone), zone)

    def toString(self):
        moment = self.value.replace(tzinfo=None)
        return moment.isoformat() + "Z"


Instant.EPOCH = Instant.ofEpochMilli(0)


class DateTimeFormatter(JavaObject):
    _path = "java.time.format.DateTimeFormatter"

    def __init__(self, pattern, language=None, zone=None, style=None):
        self.pattern = pattern
        self.language = language
        self.zone = zone
        self.style = style

    @staticmethod
    def ofPattern(pattern, locale=None):
        return DateTimeFormatter(str(pattern), None if locale is None else locale.getLanguage())

    @staticmethod
    def ofLocalizedDate(style):
        return DateTimeFormatter({"FULL": "EEEE, d MMMM yyyy", "LONG": "d MMMM yyyy", "MEDIUM": "d MMM yyyy"}.get(str(style), "dd.MM.yy"))

    @staticmethod
    def ofLocalizedTime(style):
        return DateTimeFormatter("HH:mm" if str(style) == "SHORT" else "HH:mm:ss")

    @staticmethod
    def ofLocalizedDateTime(style, other=None):
        return DateTimeFormatter(DateTimeFormatter.ofLocalizedDate(style).pattern + ", " + DateTimeFormatter.ofLocalizedTime(other or style).pattern)

    def withZone(self, zone):
        return DateTimeFormatter(self.pattern, self.language, zone, self.style)

    def withLocale(self, locale):
        return DateTimeFormatter(self.pattern, locale.getLanguage(), self.zone, self.style)

    localizedBy = withLocale

    def format(self, value):
        moment = value._moment()
        if self.zone is not None and moment.tzinfo is not None:
            moment = moment.astimezone(self.zone.zone)
        if self.style == "INSTANT":
            return Instant._from(moment).toString()
        if self.style is not None:
            kind = {"DATE": LocalDate, "TIME": LocalTime, "DATETIME": LocalDateTime}.get(self.style)
            return kind._from(moment).toString() if kind is not None else ZonedDateTime(moment, getattr(value, "zone", None)).toString()
        return date_text(self.pattern, moment, self.language)

    def _parse(self, text):
        if self.style is not None:
            return datetime.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text) if self.style != "TIME" else datetime.datetime.combine(datetime.date(1970, 1, 1), datetime.time.fromisoformat(text))
        moment = date_parse(self.pattern, text, self.language)
        return moment.replace(tzinfo=self.zone.zone) if self.zone is not None and moment.tzinfo is None else moment

    def parse(self, text, query=None):
        moment = self._parse(str(text))
        return LocalDateTime(moment) if moment.tzinfo is None else ZonedDateTime(moment)

    def toString(self):
        return self.pattern or str(self.style)


for _name, _style in (("ISO_LOCAL_DATE", "DATE"), ("ISO_DATE", "DATE"), ("ISO_LOCAL_TIME", "TIME"), ("ISO_TIME", "TIME"), ("ISO_LOCAL_DATE_TIME", "DATETIME"), ("ISO_DATE_TIME", "ZONED"), ("ISO_OFFSET_DATE_TIME", "ZONED"), ("ISO_ZONED_DATE_TIME", "ZONED"), ("ISO_INSTANT", "INSTANT")):
    setattr(DateTimeFormatter, _name, DateTimeFormatter("", None, None, _style))
DateTimeFormatter.BASIC_ISO_DATE = DateTimeFormatter("yyyyMMdd")
DateTimeFormatter.RFC_1123_DATE_TIME = DateTimeFormatter("EEE, d MMM yyyy HH:mm:ss 'GMT'", "en", ZoneOffset.UTC)


class Scanner(JavaObject):
    _path = "java.util.Scanner"

    def __init__(self, source="", *args):
        self.text = source if isinstance(source, str) else (source.text[source.at:] if isinstance(source, Reader) else _source_bytes(source).decode("utf-8", "replace"))
        self.at = 0
        self.gap = re.compile(r"\s+")

    def useDelimiter(self, pattern):
        self.gap = re.compile(str(pattern).replace("\\A", "(?!)").replace("\\Z", "(?!)").replace("\\z", "(?!)"))
        return self

    def useLocale(self, *args):
        return self

    def _peek(self):
        start = self.at
        while True:
            found = self.gap.match(self.text, start)
            if found is None or found.end() == start:
                break
            start = found.end()
        if start >= len(self.text):
            return None
        found = self.gap.search(self.text, start)
        while found is not None and found.end() == found.start():
            found = self.gap.search(self.text, found.end() + 1) if found.end() < len(self.text) else None
        return start, len(self.text) if found is None else found.start()

    def hasNext(self, *args):
        return self._peek() is not None

    def next(self, *args):
        found = self._peek()
        if found is None:
            raise _ayu_jlang.NoSuchElementException("no more tokens")
        self.at = found[1]
        return self.text[found[0]:found[1]]

    def hasNextLine(self):
        return self.at < len(self.text)

    def nextLine(self):
        if self.at >= len(self.text):
            raise _ayu_jlang.NoSuchElementException("No line found")
        end = self.text.find("\n", self.at)
        line = self.text[self.at:] if end == -1 else self.text[self.at:end]
        self.at = len(self.text) if end == -1 else end + 1
        return line[:-1] if line.endswith("\r") else line

    def _fits(self, convert):
        found = self._peek()
        try:
            return found is not None and convert(self.text[found[0]:found[1]]) is not None
        except ValueError:
            return False

    def hasNextInt(self, *args):
        return self._fits(int)

    hasNextLong = hasNextInt

    def hasNextDouble(self):
        return self._fits(float)

    hasNextFloat = hasNextDouble

    def _convert(self, convert):
        start = self.at
        text = self.next()
        try:
            return convert(text)
        except ValueError:
            self.at = start
            raise _ayu_jlang.InputMismatchException("For input string: \"" + text + "\"")

    def nextInt(self, *args):
        return self._convert(int)

    nextLong = nextInt

    def nextDouble(self):
        return self._convert(float)

    nextFloat = nextDouble

    def nextBoolean(self):
        return self.next().lower() == "true"

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class BitSet(JavaObject):
    _path = "java.util.BitSet"

    def __init__(self, size=0):
        self.bits = 0

    def set(self, start, end=None, value=True):
        if isinstance(end, bool):
            end, value = None, end
        mask = ((1 << (int(start) + 1 if end is None else int(end))) - 1) & ~((1 << int(start)) - 1)
        self.bits = self.bits | mask if value else self.bits & ~mask

    def clear(self, start=None, end=None):
        if start is None:
            self.bits = 0
        else:
            self.set(start, end, False)

    def flip(self, index):
        self.bits ^= 1 << int(index)

    def get(self, index):
        return bool(self.bits >> int(index) & 1)

    def cardinality(self):
        return bin(self.bits).count("1")

    def length(self):
        return self.bits.bit_length()

    def isEmpty(self):
        return not self.bits

    def nextSetBit(self, start):
        rest = self.bits >> int(start)
        return int(start) + (rest & -rest).bit_length() - 1 if rest else -1

    def nextClearBit(self, start):
        index = int(start)
        while self.bits >> index & 1:
            index += 1
        return index

    def toString(self):
        return "{" + ", ".join(str(index) for index in range(self.length()) if self.get(index)) + "}"


class SortedMap(HashMap):
    _path = "java.util.TreeMap"

    def __init__(self, values=None, *args):
        self.order = None if values is None or isinstance(values, dict) else _ayu_java._comparator(values)
        super().__init__(values)

    def _keys(self):
        return sorted(dict.keys(self), key=self.order)

    def __iter__(self):
        return iter(self._keys())

    def keys(self):
        return self._keys()

    def items(self):
        return [(key, self[key]) for key in self._keys()]

    def values(self):
        return ArrayList([self[key] for key in self._keys()])

    def keySet(self):
        return ArrayList(self._keys())

    navigableKeySet = keySet

    def entrySet(self):
        return ArrayList([_ayu_java.Entry(key, self[key]) for key in self._keys()])

    def forEach(self, consumer):
        for key in self._keys():
            notify(consumer, "accept", key, self[key])

    def _entry(self, keys):
        return _ayu_java.Entry(keys[0], self[keys[0]]) if keys else None

    def firstKey(self):
        keys = self._keys()
        if not keys:
            raise _ayu_jlang.NoSuchElementException("the map is empty")
        return keys[0]

    def lastKey(self):
        keys = self._keys()
        if not keys:
            raise _ayu_jlang.NoSuchElementException("the map is empty")
        return keys[-1]

    def firstEntry(self):
        return self._entry(self._keys())

    def lastEntry(self):
        return self._entry(self._keys()[::-1])

    def pollFirstEntry(self):
        entry = self.firstEntry()
        if entry is not None:
            dict.pop(self, entry.key)
        return entry

    def pollLastEntry(self):
        entry = self.lastEntry()
        if entry is not None:
            dict.pop(self, entry.key)
        return entry

    def _near(self, key, isAbove, isStrict):
        rank = self.order or (lambda value: value)
        found = [item for item in self._keys() if (rank(item) > rank(key) if isAbove else rank(item) < rank(key)) or not isStrict and item == key]
        return found if isAbove else found[::-1]

    def ceilingKey(self, key):
        return next(iter(self._near(key, True, False)), None)

    def higherKey(self, key):
        return next(iter(self._near(key, True, True)), None)

    def floorKey(self, key):
        return next(iter(self._near(key, False, False)), None)

    def lowerKey(self, key):
        return next(iter(self._near(key, False, True)), None)

    def ceilingEntry(self, key):
        return self._entry(self._near(key, True, False))

    def floorEntry(self, key):
        return self._entry(self._near(key, False, False))

    def higherEntry(self, key):
        return self._entry(self._near(key, True, True))

    def lowerEntry(self, key):
        return self._entry(self._near(key, False, True))

    def descendingMap(self):
        out = HashMap()
        for key in self._keys()[::-1]:
            out[key] = self[key]
        return out

    def toString(self):
        return "{" + ", ".join(str(key) + "=" + str(value) for key, value in self.items()) + "}"


class PriorityQueue(ArrayList):
    _path = "java.util.PriorityQueue"

    def __init__(self, *args):
        ranks = [item for item in args if not isinstance(item, (int, list, tuple, set)) and item is not None]
        self.order = _ayu_java._comparator(ranks[0]) if ranks else None
        super().__init__(next((item for item in args if isinstance(item, (list, tuple, set))), None))
        self._arrange()

    def _arrange(self):
        list.sort(self, key=self.order)

    def add(self, value):
        self.append(value)
        self._arrange()
        return True

    offer = add
    push = add

    def addAll(self, values):
        self.extend(values)
        self._arrange()
        return True


class ArrayTool(JavaObject):
    _path = "java.lang.reflect.Array"

    @staticmethod
    def newInstance(kind, *sizes):
        sizes = list(sizes[0]) if len(sizes) == 1 and isinstance(sizes[0], (list, tuple)) else [int(size) for size in sizes]
        name = str(_ayu_java.clean_path(kind) if isinstance(kind, _ayu_java.JavaClass) else getattr(kind, "_path", getattr(kind, "__name__", kind))).rsplit(".", 1)[-1]

        def build(rest):
            if len(rest) == 1:
                return _ayu_java.jarray(type("j" + name, (), {}) if name in ("int", "long", "short", "byte", "float", "double", "boolean") else object)(rest[0])
            return ArrayList([build(rest[1:]) for _ in range(rest[0])])
        return build(sizes)

    @staticmethod
    def getLength(array):
        return len(array)

    @staticmethod
    def get(array, index):
        return array[int(index)]

    getInt = getLong = getFloat = getDouble = getByte = getBoolean = get

    @staticmethod
    def set(array, index, value):
        array[int(index)] = value

    setInt = setLong = setFloat = setDouble = setByte = setBoolean = set


class Modifier(JavaObject):
    _path = "java.lang.reflect.Modifier"
    PUBLIC, PRIVATE, PROTECTED, STATIC, FINAL, SYNCHRONIZED, VOLATILE, TRANSIENT, NATIVE, INTERFACE, ABSTRACT = [1 << index for index in range(11)]


for _name in ("PUBLIC", "PRIVATE", "PROTECTED", "STATIC", "FINAL", "SYNCHRONIZED", "VOLATILE", "TRANSIENT", "NATIVE", "INTERFACE", "ABSTRACT"):
    setattr(Modifier, "is" + _name.capitalize(), staticmethod(functools.partial(lambda bit, value: bool(int(value) & bit), getattr(Modifier, _name))))


class ReflectProxy(JavaObject):
    _path = "java.lang.reflect.Proxy"

    @staticmethod
    def newProxyInstance(loader, interfaces, handler):
        class Generated(_ayu_java.Proxy):
            _interfaces = tuple(interfaces or ())

            def __getattr__(self, name):
                if name.startswith("__") and name.endswith("__"):
                    raise AttributeError(name)
                return lambda *args: handler.invoke(self, _ayu_java.JavaMethod(Generated, name), ArrayList(args) if args else None)
        return Generated()

    @staticmethod
    def isProxyClass(value):
        return False


class WeakReference(JavaObject):
    _path = "java.lang.ref.WeakReference"

    def __init__(self, value=None, *args):
        import weakref
        try:
            self.target = weakref.ref(value) if value is not None else (lambda: None)
        except TypeError:
            self.target = lambda: value

    def get(self):
        return self.target()

    def clear(self):
        self.target = lambda: None

    def refersTo(self, value):
        return self.target() is value


class SoftReference(WeakReference):
    _path = "java.lang.ref.SoftReference"

    def __init__(self, value=None, *args):
        self.target = lambda: value


class ProcessBuilder(JavaObject):
    _path = "java.lang.ProcessBuilder"

    def __init__(self, *command):
        self.command = command

    def redirectErrorStream(self, *args):
        return self

    def directory(self, *args):
        return self

    def start(self):
        raise IOException("processes cannot be started on iOS")


class RandomAccessFile(JavaObject):
    _path = "java.io.RandomAccessFile"

    def __init__(self, source, mode="r"):
        path = str(source)
        try:
            self.file = open(path, "rb" if mode == "r" else ("r+b" if _files().exists(path) else "w+b"))
        except FileNotFoundError:
            raise FileNotFound(path)

    def length(self):
        at = self.file.tell()
        size = self.file.seek(0, 2)
        self.file.seek(at)
        return size

    def seek(self, position):
        self.file.seek(int(position))

    def getFilePointer(self):
        return self.file.tell()

    def setLength(self, size):
        self.file.truncate(int(size))

    def skipBytes(self, count):
        self.file.seek(int(count), 1)
        return int(count)

    def read(self, target=None, offset=0, count=None):
        if target is None:
            chunk = self.file.read(1)
            return chunk[0] if chunk else -1
        chunk = self.file.read(len(target) - int(offset) if count is None else int(count))
        for index, value in enumerate(chunk):
            target[int(offset) + index] = value
        return len(chunk) or -1

    def readFully(self, target, *args):
        if self.read(target, *args) < (int(args[1]) if len(args) == 2 else len(target)):
            raise EOFException("end of file")

    def readLine(self):
        line = self.file.readline()
        return line.decode("utf-8", "replace").rstrip("\r\n") if line else None

    def write(self, value, offset=0, count=None):
        chunk = bytes([value & 255]) if isinstance(value, int) else _source_bytes(value)
        self.file.write(chunk[int(offset):] if count is None else chunk[int(offset):int(offset) + int(count)])

    def writeBytes(self, text):
        self.file.write(str(text).encode("latin-1", "replace"))

    def close(self):
        self.file.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class DataInputStream(InputStream):
    _path = "java.io.DataInputStream"


class DataOutputStream(OutputStream):
    _path = "java.io.DataOutputStream"

    def writeBytes(self, text):
        self.write(str(text).encode("latin-1", "replace"))

    def writeChars(self, text):
        self.write(str(text).encode("utf-16-be"))


def _numbers():
    import struct
    for name, code in (("Byte", ">b"), ("UnsignedByte", ">B"), ("Short", ">h"), ("UnsignedShort", ">H"), ("Char", ">H"), ("Int", ">i"), ("Long", ">q"), ("Float", ">f"), ("Double", ">d")):
        size = struct.calcsize(code)

        def read(self, code=code, size=size, name=name):
            chunk = self.readNBytes(size) if isinstance(self, InputStream) else self.file.read(size)
            if len(chunk) < size:
                raise EOFException("end of data")
            value = struct.unpack(code, chunk)[0]
            return chr(value) if name == "Char" else value

        def write(self, value, code=code, size=size, name=name):
            if name == "Char" and isinstance(value, str):
                value = ord(value)
            self.write(struct.pack(code, float(value)) if name in ("Float", "Double") else (int(value) & (1 << size * 8) - 1).to_bytes(size, "big"))
        for owner in (DataInputStream, RandomAccessFile):
            setattr(owner, "read" + name, read)
        for owner in (DataOutputStream, RandomAccessFile):
            setattr(owner, "write" + name, write)

    def boolean(self):
        return self.readByte() != 0

    def text(self):
        size = self.readUnsignedShort()
        return (self.readNBytes(size) if isinstance(self, InputStream) else self.file.read(size)).decode("utf-8", "replace")

    def put_boolean(self, value):
        self.write(1 if value else 0)

    def put_text(self, value):
        data = str(value).encode("utf-8")
        self.writeShort(len(data))
        self.write(data)
    for owner in (DataInputStream, RandomAccessFile):
        owner.readBoolean = boolean
        owner.readUTF = text
    for owner in (DataOutputStream, RandomAccessFile):
        owner.writeBoolean = put_boolean
        owner.writeUTF = put_text


_numbers()


def _strict(self, target, offset=0, count=None):
    size = len(target) if count is None else int(count)
    if max(0, self.read(target, int(offset), size)) < size:
        raise EOFException("end of data")


DataInputStream.readFully = _strict


class InetAddress(JavaObject):
    _path = "java.net.InetAddress"

    def __init__(self, host, address):
        self.host = host
        self.address = address

    @staticmethod
    def _all(name):
        import socket
        text = str(name or "127.0.0.1")
        try:
            found = socket.getaddrinfo(text, None, 0, socket.SOCK_STREAM)
        except OSError:
            raise _ayu_jlang.UnknownHostException("Unable to resolve host \"" + text + "\"")
        return [InetAddress(text, address) for address in dict.fromkeys(item[4][0] for item in found)]

    @staticmethod
    def getByName(name):
        found = InetAddress._all(name)
        return next((item for item in found if ":" not in item.address), found[0])

    @staticmethod
    def getAllByName(name):
        return ArrayList(InetAddress._all(name))

    @staticmethod
    def getLoopbackAddress():
        return InetAddress("localhost", "127.0.0.1")

    getLocalHost = getLoopbackAddress

    def getHostAddress(self):
        return self.address

    def getHostName(self):
        return self.host

    getCanonicalHostName = getHostName

    def getAddress(self):
        import socket
        return socket.inet_pton(socket.AF_INET6 if ":" in self.address else socket.AF_INET, self.address)

    def isReachable(self, *args):
        import socket
        limit = next((int(item) for item in args[::-1] if isinstance(item, int)), 3000) / 1000
        for port in (443, 80):
            try:
                socket.create_connection((self.address, port), max(0.1, limit)).close()
                return True
            except ConnectionRefusedError:
                return True
            except OSError:
                continue
        return False

    def isLoopbackAddress(self):
        return self.address.startswith("127.") or self.address == "::1"

    def toString(self):
        return self.host + "/" + self.address


class InetSocketAddress(JavaObject):
    _path = "java.net.InetSocketAddress"

    def __init__(self, host, port=None):
        self.host = host.address if isinstance(host, InetAddress) else ("0.0.0.0" if port is None else str(host))
        self.port = int(host if port is None else port)

    @staticmethod
    def createUnresolved(host, port):
        return InetSocketAddress(host, port)

    def getHostName(self):
        return self.host

    getHostString = getHostName

    def getPort(self):
        return self.port

    def getAddress(self):
        try:
            return InetAddress.getByName(self.host)
        except IOException:
            return None

    def toString(self):
        return self.host + ":" + str(self.port)


class NetProxy(JavaObject):
    _path = "java.net.Proxy"
    Type = java_enum("java.net.Proxy.Type", ("DIRECT", "HTTP", "SOCKS"))

    def __init__(self, kind, address):
        self.kind = kind
        self.place = address

    def type(self):
        return self.kind

    def address(self):
        return self.place


NetProxy.NO_PROXY = NetProxy(NetProxy.Type.DIRECT, None)


class _SocketInput(InputStream):
    _live = True

    def __init__(self, owner):
        super().__init__(b"")
        self.owner = owner

    def _fill(self, size):
        while len(self.data) - self.at < size:
            chunk = self.owner._receive()
            if not chunk:
                break
            self.data = self.data[self.at:] + chunk
            self.at = 0

    def read(self, target=None, offset=0, count=None):
        self._fill(1)
        return super().read(target, offset, count)

    def readAllBytes(self):
        self._fill(1 << 62)
        return super().readAllBytes()

    def readNBytes(self, count):
        self._fill(int(count))
        return super().readNBytes(count)


class _SocketOutput(OutputStream):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def write(self, value, offset=0, count=None):
        super().write(value, offset, count)
        self.flush()

    def flush(self):
        data, self.data = bytes(self.data), bytearray()
        if data:
            self.owner._send(data)


class Socket(JavaObject):
    _path = "java.net.Socket"

    def __init__(self, host=None, port=None, *args):
        self.link = None
        self.timeout = None
        self.closed = False
        if isinstance(host, NetProxy):
            host = None
        if host is not None:
            self.connect(InetSocketAddress(host, port))

    def connect(self, address, timeout=0):
        import socket
        try:
            self.link = socket.create_connection((address.host, address.port), int(timeout) / 1000 if timeout else self.timeout or 60)
            self.link.settimeout(self.timeout)
        except socket.gaierror:
            raise _ayu_jlang.UnknownHostException(address.host)
        except TimeoutError:
            raise _ayu_jlang.SocketTimeoutException("connect timed out")
        except OSError as error:
            raise _ayu_jlang.ConnectException(str(error))
        self.place = address

    def _receive(self):
        try:
            return self.link.recv(65536)
        except TimeoutError:
            raise _ayu_jlang.SocketTimeoutException("Read timed out")
        except OSError as error:
            raise _ayu_jlang.SocketException(str(error))

    def _send(self, data):
        try:
            self.link.sendall(data)
        except OSError as error:
            raise _ayu_jlang.SocketException(str(error))

    def setSoTimeout(self, value):
        self.timeout = int(value) / 1000 or None
        if self.link is not None:
            self.link.settimeout(self.timeout)

    def getInputStream(self):
        return _SocketInput(self)

    def getOutputStream(self):
        return _SocketOutput(self)

    def isConnected(self):
        return self.link is not None

    def isClosed(self):
        return self.closed

    def getInetAddress(self):
        return self.place.getAddress()

    def getPort(self):
        return self.place.port

    def setTcpNoDelay(self, *args):
        pass

    setKeepAlive = setTcpNoDelay
    setReuseAddress = setTcpNoDelay

    def close(self):
        self.closed = True
        if self.link is not None:
            self.link.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


for _class in (Enumeration, ZipException, ZipEntry, ZipFile, ZipInputStream, ZipOutputStream, GZIPOutputStream, DeflaterOutputStream, InflaterInputStream, CRC32, Adler32, Deflater, Inflater, DataFormatException, Path, Paths, NoSuchFileException, FileAlreadyExistsException, StandardCopyOption, StandardOpenOption, LinkOption, FileTime, Files, BigInteger, RoundingMode, MathContext, BigDecimal, ChronoUnit, TextStyle, FormatStyle, DayOfWeek, Month, DateTimeException, DateTimeParseException, ZoneId, ZoneOffset, Duration, Period, LocalDate, LocalTime, LocalDateTime, ZonedDateTime, OffsetDateTime, Instant, DateTimeFormatter, Scanner, BitSet, SortedMap, PriorityQueue, ArrayTool, Modifier, ReflectProxy, WeakReference, SoftReference, ProcessBuilder, RandomAccessFile, DataInputStream, DataOutputStream, InetAddress, InetSocketAddress, NetProxy, Socket):
    register({_class._path: _class})

register({
    "java.net.Inet4Address": InetAddress,
    "java.net.Inet6Address": InetAddress,
    "java.net.SocketAddress": InetSocketAddress,
    "java.util.NavigableMap": SortedMap,
    "java.util.SortedMap": SortedMap,
    "java.util.concurrent.ConcurrentSkipListMap": SortedMap,
    "java.util.concurrent.PriorityBlockingQueue": PriorityQueue
})
