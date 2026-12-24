import os
import sys
import time
import traceback as _traceback
from enum import IntEnum

import _ayu

__all__ = ["LogLevel", "LogRecord", "Logger", "get_logger", "dump"]


class LogLevel(IntEnum):
    VERBOSE = 2
    DEBUG = 3
    INFO = 4
    WARNING = 5
    ERROR = 6
    OFF = 100


_NATIVE = {LogLevel.VERBOSE: "debug", LogLevel.DEBUG: "debug", LogLevel.INFO: "info", LogLevel.WARNING: "warn", LogLevel.ERROR: "error"}
_NAMES = {"V": LogLevel.VERBOSE, "D": LogLevel.DEBUG, "I": LogLevel.INFO, "W": LogLevel.WARNING, "WARN": LogLevel.WARNING, "E": LogLevel.ERROR, "CRITICAL": LogLevel.ERROR, "FATAL": LogLevel.ERROR, "NONE": LogLevel.OFF}


def _level(value):
    if isinstance(value, LogLevel):
        return value
    if isinstance(value, str):
        name = value.strip().upper()
        if name in LogLevel.__members__:
            return LogLevel[name]
        if name in _NAMES:
            return _NAMES[name]
        raise ValueError("Unknown log level: " + value)
    number = int(value)
    return next((item for item in LogLevel if number <= item), LogLevel.OFF)


class LogRecord:
    __slots__ = ("level", "tag", "message", "location", "traceback", "created")

    def __init__(self, level, tag, message, location, tb, created):
        self.level = level
        self.tag = tag
        self.message = message
        self.location = location
        self.traceback = tb
        self.created = created

    @property
    def text(self):
        out = self.message
        if self.location:
            out += " (" + self.location + ")"
        if self.traceback:
            out += "\n" + self.traceback.rstrip("\n")
        return out

    def __repr__(self):
        return "LogRecord(" + self.level.name + ", " + repr(self.tag) + ", " + repr(self.message) + ")"


class _Timer:
    def __init__(self, logger, label, level):
        self.logger = logger
        self.label = label
        self.level = level
        self.started = 0.0
        self.elapsed = 0.0

    def __enter__(self):
        self.started = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.elapsed = time.perf_counter() - self.started
        text = str(self.label) + (" failed after " if exc_type is not None else " took ") + "%.2f ms" % (self.elapsed * 1000.0)
        self.logger.log(self.level, "%s", text, stacklevel=2)
        return False


def _format(message, args):
    text = message if isinstance(message, str) else str(message)
    if not args:
        return text
    values = args[0] if len(args) == 1 and isinstance(args[0], dict) and args[0] else args
    try:
        return text % values
    except Exception:
        pass
    try:
        if "{" in text:
            return text.format(*args)
    except Exception:
        pass
    return " ".join([text] + [str(item) for item in args])


def _trace(value):
    if not value:
        return None
    if isinstance(value, BaseException):
        error = value
    elif isinstance(value, tuple):
        error = value[1] if len(value) > 1 else None
    else:
        error = sys.exc_info()[1]
    if error is None:
        return None
    if isinstance(error, BaseException):
        return "".join(_traceback.format_exception(type(error), error, error.__traceback__))
    return str(error)


def _place(depth):
    try:
        frame = sys._getframe(depth + 1)
    except ValueError:
        return None
    return os.path.basename(frame.f_code.co_filename) + ":" + str(frame.f_lineno)


class Logger:
    def __init__(self, tag, *, show_location=True):
        self._tag = str(tag)
        self._level = None
        self._parent = None
        self._handlers = []
        self._show_location = show_location

    @property
    def tag(self):
        return self._tag

    name = tag

    @property
    def level(self):
        return self._level

    @level.setter
    def level(self, value):
        self._level = None if value is None else _level(value)

    def set_level(self, value):
        self.level = value

    setLevel = set_level

    @property
    def effective_level(self):
        logger = self
        while logger is not None:
            if logger._level is not None:
                return logger._level
            logger = logger._parent
        return LogLevel.VERBOSE

    def is_enabled_for(self, level):
        level = _level(level)
        return level is not LogLevel.OFF and level >= self.effective_level

    def child(self, name):
        found = Logger(self._tag + "/" + str(name), show_location=self._show_location)
        found._parent = self
        return found

    def _write(self, level, message, args, exc_info, depth):
        level = _level(level)
        if not self.is_enabled_for(level):
            return
        record = LogRecord(level, self._tag, _format(message, args), _place(depth + 1) if self._show_location else None, _trace(exc_info), time.time())
        _ayu.log(_NATIVE.get(level, "error"), "[" + self._tag + "] " + record.text)
        logger = self
        while logger is not None:
            for handler in list(logger._handlers):
                _ayu.guard(handler, record)
            logger = logger._parent

    def verbose(self, msg, *args, exc_info=None, stacklevel=1):
        self._write(LogLevel.VERBOSE, msg, args, exc_info, stacklevel)

    def debug(self, msg, *args, exc_info=None, stacklevel=1):
        self._write(LogLevel.DEBUG, msg, args, exc_info, stacklevel)

    def info(self, msg, *args, exc_info=None, stacklevel=1):
        self._write(LogLevel.INFO, msg, args, exc_info, stacklevel)

    def warning(self, msg, *args, exc_info=None, stacklevel=1):
        self._write(LogLevel.WARNING, msg, args, exc_info, stacklevel)

    warn = warning

    def error(self, msg, *args, exc_info=None, stacklevel=1):
        self._write(LogLevel.ERROR, msg, args, exc_info, stacklevel)

    def exception(self, msg, *args, exc_info=True, stacklevel=1):
        self._write(LogLevel.ERROR, msg, args, exc_info, stacklevel)

    def log(self, level, msg, *args, exc_info=None, stacklevel=1):
        self._write(level, msg, args, exc_info, stacklevel)

    def dump(self, obj, label=None, *, level=LogLevel.DEBUG, depth=2, max_items=20, stacklevel=1):
        if self.is_enabled_for(level):
            text = dump(obj, depth, max_items)
            self._write(level, "%s", (str(label) + ": " + text if label is not None else text,), None, stacklevel)

    def timed(self, label, level=LogLevel.DEBUG):
        return _Timer(self, label, _level(level))

    def add_handler(self, handler):
        if handler is not None and handler not in self._handlers:
            self._handlers.append(handler)

    def remove_handler(self, handler):
        if handler not in self._handlers:
            return False
        self._handlers.remove(handler)
        return True


def get_logger(name=None):
    state = _ayu.current().state
    tag = str(getattr(state.get("plugin"), "id", None) or _ayu.current().id or "plugin")
    if name:
        tag = str(name) if str(name).startswith(tag) else tag + "/" + str(name)
    return state.setdefault("loggers", {}).setdefault(tag, Logger(tag))


def log(*args, **kwargs):
    _ayu.log("info", " ".join(str(item) for item in args))


class _Unreadable:
    def __init__(self, error):
        self.error = error

    def __repr__(self):
        return "<unreadable: " + type(self.error).__name__ + ": " + str(self.error) + ">"


class _Dumper:
    def __init__(self, depth, max_items):
        self.depth = max(0, int(depth))
        self.max_items = max(1, int(max_items))
        self.path = []

    def render(self, obj):
        return "\n".join(self._lines(obj, 0))

    def _simple(self, value):
        if value is None or isinstance(value, (bool, int, float, complex, _Unreadable)):
            return repr(value)
        if isinstance(value, str):
            return repr(value) if len(value) <= 300 else repr(value[:300]) + "\u2026 (" + str(len(value)) + ")"
        if isinstance(value, (bytes, bytearray)):
            return type(value).__name__ + "[" + str(len(value)) + "] " + bytes(value[:32]).hex()
        if isinstance(value, type) or callable(value) and hasattr(value, "__qualname__"):
            return "<" + type(value).__name__ + " " + str(getattr(value, "__qualname__", value)) + ">"
        return None

    @staticmethod
    def _title(value):
        from _ayu_java import is_phantom, java_name, path_of
        if is_phantom(value):
            return "<no iOS counterpart: " + java_name(path_of(value)) + ">"
        name = getattr(type(value), "_name", None)
        if isinstance(name, str) and hasattr(type(value), "_fields"):
            return "TL_" + name.replace(".", "_")
        return str(type(value).__name__)

    def _fields(self, value):
        fields = getattr(type(value), "_fields", None)
        names = []
        if isinstance(fields, (list, tuple, dict)):
            names = [str(item[0] if isinstance(item, (list, tuple)) else getattr(item, "name", item)) for item in fields]
        names += [name for name in getattr(value, "__dict__", {}) if not str(name).startswith("_") and name not in names]
        out = []
        for name in names:
            try:
                out.append((name, getattr(value, name)))
            except Exception as error:
                out.append((name, _Unreadable(error)))
        return out

    def _lines(self, value, level):
        simple = self._simple(value)
        if simple is not None:
            return [simple]
        if any(item is value for item in self.path):
            return ["<cycle " + type(value).__name__ + ">"]
        from _ayu_java import is_phantom
        if is_phantom(value):
            return [self._title(value)]
        if isinstance(value, dict):
            title, items = type(value).__name__ + "[" + str(len(value)) + "]", [(repr(key), item) for key, item in list(dict.items(value))]
        elif isinstance(value, (list, tuple, set, frozenset)):
            title, items = type(value).__name__ + "[" + str(len(value)) + "]", [("[" + str(index) + "]", item) for index, item in enumerate(value)]
        else:
            title, items = self._title(value), self._fields(value)
        if level >= self.depth or not items:
            return [title if not isinstance(value, (list, tuple, dict, set, frozenset)) or not items else title + " \u2026"]
        out = [title]
        self.path.append(value)
        try:
            for name, item in items[:self.max_items]:
                lines = self._lines(item, level + 1)
                out.append("  " + name + ": " + lines[0])
                out.extend("  " + line for line in lines[1:])
            if len(items) > self.max_items:
                out.append("  \u2026 " + str(len(items) - self.max_items) + " more")
        finally:
            self.path.pop()
        return out


def dump(obj, depth=2, max_items=20):
    return _Dumper(depth, max_items).render(obj)
