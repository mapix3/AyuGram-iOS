import builtins
import io
import os
import shutil
import sys

_mounts = []
_genuine = [()]
_open = io.open
_SINGLE = ("stat", "lstat", "listdir", "scandir", "mkdir", "rmdir", "remove", "unlink", "access", "chmod", "lchmod", "chown", "lchown", "chflags", "lchflags", "utime", "readlink", "truncate", "chdir", "statvfs", "open", "mkfifo", "mknod", "pathconf", "getxattr", "setxattr", "listxattr", "removexattr")
_DOUBLE = ("rename", "replace", "link", "symlink")
places = {"plugins": "", "storage": "", "application": "", "temporary": "", "cache": ""}


def configure(plugins, storage, application, temporary, cache="", *others):
    places.update(plugins=plugins, storage=storage, application=application, temporary=temporary, cache=cache or temporary)
    _genuine[0] = tuple(path for path in (plugins, storage, application, temporary, cache, sys.prefix, sys.exec_prefix) + others if path)
    _mounts[:] = [
        ("storage/emulated/0", storage),
        ("storage/self/primary", storage),
        ("storage/emulated/legacy", storage),
        ("mnt/sdcard", storage),
        ("sdcard", storage),
        ("data/local/tmp", temporary),
        ("tmp", temporary),
        ("plugins", plugins)
    ]


def plain(address):
    text = str(address)
    if text[:7].lower() != "file://":
        return text
    from urllib.parse import unquote
    return unquote(text[7:])


def _translate(path):
    text = path[1:]
    for prefix, target in _mounts:
        if text == prefix:
            return target
        if text.startswith(prefix + "/"):
            return target + text[len(prefix):]
    for prefix in ("data/user/0/", "data/data/", "data/user_de/0/"):
        if text.startswith(prefix):
            rest = text[len(prefix):].partition("/")[2]
            return places["application"] + ("/" + rest if rest else "")
    return path


def real(path):
    if isinstance(path, str):
        if path[:1] == "/" and path[1:5] in ("stor", "mnt/", "sdca", "data", "tmp", "tmp/", "plug"):
            return path if path.startswith(_genuine[0]) else _translate(path)
        if path[:7] == "file://":
            found = real(path[7:])
            return real(plain(path)) if "%" in found and not os.path.exists(found) else found
        return path
    if isinstance(path, bytes):
        return os.fsencode(real(os.fsdecode(path)))
    if hasattr(path, "__fspath__"):
        found = path.__fspath__()
        fixed = real(found)
        return path if fixed is found else fixed
    return path


def norm(path):
    if hasattr(path, "__fspath__"):
        path = path.__fspath__()
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    path = str(path)
    return os.path.abspath(real(path)) if path else ""


def exists(path):
    return os.path.exists(norm(path))


def isdir(path):
    return os.path.isdir(norm(path))


def isfile(path):
    return os.path.isfile(norm(path))


def makedirs(path):
    os.makedirs(norm(path), exist_ok=True)


def listdir(path):
    try:
        return sorted(os.listdir(norm(path)))
    except OSError:
        return []


def walk(path):
    return os.walk(norm(path))


def read_bytes(path):
    with _open(norm(path), "rb") as file:
        return file.read()


def write_bytes(path, data, append=False):
    path = norm(path)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with _open(path, "ab" if append else "wb") as file:
        file.write(data)


def remove(path):
    path = norm(path)
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    else:
        os.remove(path)


class _Mapped:
    def __init__(self, function, count):
        self._function = function
        self._count = count
        self.__name__ = getattr(function, "__name__", "function")
        self.__doc__ = getattr(function, "__doc__", None)
        self.__wrapped__ = function

    def __call__(self, *args, **kwargs):
        if args:
            args = tuple(real(value) for value in args[:self._count]) + args[self._count:]
        for name in ("path", "src", "dst", "file", "database"):
            if name in kwargs:
                kwargs[name] = real(kwargs[name])
        return self._function(*args, **kwargs)

    def __repr__(self):
        return repr(self._function)


def _attach(action, first, second, base, source):
    if action != 24 or first in ("", ":memory:"):
        return 0
    if not isinstance(first, str):
        return 1
    try:
        sys.audit("sqlite3.connect", first)
    except BaseException:
        return 1
    return 0


def _guarded(function):
    def connect(*args, **kwargs):
        found = function(*args, **kwargs)
        found.set_authorizer(_attach)
        return found

    connect.__name__ = getattr(function, "__name__", "connect")
    connect.__doc__ = getattr(function, "__doc__", None)
    return connect


def install():
    shutil._use_fd_functions = False
    for names, count in ((_SINGLE, 1), (_DOUBLE, 2)):
        for name in names:
            function = getattr(os, name, None)
            if function is None:
                continue
            wrapped = _Mapped(function, count)
            setattr(os, name, wrapped)
            for group in (os.supports_dir_fd, os.supports_fd, os.supports_follow_symlinks, os.supports_effective_ids):
                if function in group:
                    group.add(wrapped)
    opener = _Mapped(io.open, 1)
    io.open = opener
    builtins.open = opener
    try:
        import sqlite3
        sqlite3.connect = sqlite3.dbapi2.connect = _Mapped(_guarded(sqlite3.connect), 1)
    except ImportError:
        pass
