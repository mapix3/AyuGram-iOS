import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable
import _ayu
import _ayu_fs


def _own(name, group="plugins"):
    base = os.path.join(_ayu_fs.places[group], str(_ayu.current().id or "shared"))
    path = os.path.join(base, "files", name) if group == "plugins" else base
    os.makedirs(path, exist_ok=True)
    return path.rstrip("/")


def get_plugins_dir() -> str:
    path = os.path.join(_ayu_fs.places["application"], "files", "plugins")
    os.makedirs(path, exist_ok=True)
    return path


def get_cache_dir() -> str:
    return _own("", "cache")


def get_files_dir() -> str:
    return _own("")


def get_images_dir() -> str:
    return _own("images")


def get_videos_dir() -> str:
    return _own("videos")


def get_audios_dir() -> str:
    return _own("audios")


def get_documents_dir() -> str:
    return _own("documents")


def ensure_dir_exists(dir_path: str):
    os.makedirs(dir_path, exist_ok=True)
    return dir_path


def list_dir(path: str, recursive: bool = False, include_files: bool = True, include_dirs: bool = False, extensions: list[str] | None = None) -> list[str]:
    out = []
    endings = tuple(str(item).lower() for item in extensions) if extensions else None
    for name in _ayu_fs.listdir(path):
        full = os.path.join(str(path), name)
        if os.path.isdir(full):
            if include_dirs:
                out.append(full)
            if recursive:
                out.extend(list_dir(full, True, include_files, include_dirs, extensions))
        elif include_files and (endings is None or name.lower().endswith(endings)):
            out.append(full)
    return out


def read_file_bytes(file_path: str) -> bytes | None:
    try:
        return _ayu_fs.read_bytes(file_path)
    except OSError as error:
        _ayu.report(error, "read_file")
        return None


def read_file(file_path: str) -> str | None:
    data = read_file_bytes(file_path)
    return None if data is None else data.decode("utf-8", "replace")


def write_file_bytes(file_path: str, content: bytes):
    folder = os.path.dirname(str(file_path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    _ayu_fs.write_bytes(file_path, bytes(content))
    return True


def write_file(file_path: str, content: str):
    return write_file_bytes(file_path, content if isinstance(content, (bytes, bytearray)) else str(content).encode("utf-8"))


def delete_file(file_path: str) -> bool:
    try:
        _ayu_fs.remove(file_path)
        return True
    except OSError:
        return False


class staticproperty:
    def __init__(self, fget) -> None:
        self.fget = fget.__func__ if isinstance(fget, staticmethod) else fget

    def __get__(self, obj, owner):
        return self.fget()


def _extension(value):
    return str(value or "").lower().lstrip("*").lstrip(".")


class FilesController:
    @staticproperty
    @staticmethod
    def DIRECT_FILE_ICONS() -> bool:
        return False

    @staticproperty
    @staticmethod
    def SUPPORT_ICONS() -> bool:
        return False

    class Place(Enum):
        UNKNOWN = 1
        ChatActivity = 2
        FilteredSearchView = 3
        SharedMediaLayout = 4
        SearchDownloadsContainer = 5
        ChannelAdminLogActivity = 6

    @dataclass
    class FileInfo:
        ext: str
        on_click: Callable[["FilesController.OnClickArgs"], None] = field(compare=False, repr=False)
        whitelist_places: list["FilesController.Place"] = field(default_factory=list, kw_only=True)
        blacklist_places: list["FilesController.Place"] = field(default_factory=list, kw_only=True)
        get_icon: Callable[[], Any] | None = field(default=None, compare=False, repr=False, kw_only=True)

        def __post_init__(self) -> None:
            if self.whitelist_places and self.blacklist_places:
                raise ValueError("whitelist_places and blacklist_places cannot be used together")
            if not _extension(self.ext):
                raise ValueError("ext cannot be empty")

    @dataclass
    class OnClickArgs:
        place: "FilesController.Place"
        file: Any = field(compare=False, repr=False)
        file_name: str
        message: Any = field(compare=False, repr=False)
        activity: Any = field(compare=False, repr=False)
        parent_fragment: Any = field(default=None, compare=False, repr=False)

    class ExtensionAlreadyRegistered(Exception):
        def __init__(self, ext: str) -> None:
            self.ext = ext
            super().__init__("The extension " + str(ext) + " is already registered")

    class ExtensionNotRegistered(Exception):
        def __init__(self, ext: str) -> None:
            self.ext = ext
            super().__init__("The extension " + str(ext) + " is not registered")

    class SecretInvalid(Exception):
        def __init__(self, ext: str, secret: str) -> None:
            self.ext = ext
            self.secret = secret
            super().__init__("The secret for the extension " + str(ext) + " is not valid")

    @classmethod
    def register(cls, file_info: "FilesController.FileInfo") -> str:
        extension = _extension(file_info.ext)
        with _ayu.system.lock:
            for space in [_ayu.current()] + list(_ayu.spaces.values()):
                if any(entry[0] == extension for entry in space.state["file_hooks"].values()):
                    raise cls.ExtensionAlreadyRegistered(file_info.ext)
            key = _ayu.next_id("file")
            _ayu.state["file_hooks"][key] = (extension, file_info)
        if _ayu.host().get("fileHooks"):
            _ayu.call_quiet("files.register", key, extension)
        else:
            _ayu.unsupported("FilesController")
        return key

    @classmethod
    def unregister(cls, ext: str, secret: str):
        hooks = _ayu.state["file_hooks"]
        extension = _extension(ext)
        if not any(entry[0] == extension for entry in hooks.values()):
            raise cls.ExtensionNotRegistered(ext)
        if hooks.get(secret, (None,))[0] != extension:
            raise cls.SecretInvalid(ext, secret)
        del hooks[secret]
        _ayu.call_quiet("files.unregister", secret)


ExtensionAlreadyRegistered = FilesController.ExtensionAlreadyRegistered
ExtensionNotRegistered = FilesController.ExtensionNotRegistered
SecretInvalid = FilesController.SecretInvalid


def opened(key, place, name, path, message, activity, fragment):
    entry = _ayu.state["file_hooks"].get(key)
    if entry is None or not callable(entry[1].on_click):
        return False
    info = entry[1]
    place = FilesController.Place.__members__.get(str(place), FilesController.Place.UNKNOWN)
    if info.whitelist_places and place not in info.whitelist_places or place in info.blacklist_places:
        return False
    from _ayu_jlang import File
    args = FilesController.OnClickArgs(place, File(path), name, message, activity, fragment)
    _ayu.guard(info.on_click, args)
    return True
