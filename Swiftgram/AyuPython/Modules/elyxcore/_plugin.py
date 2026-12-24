import dataclasses
import os
import pathlib
import shutil
import tempfile
import typing
import zipfile

import _ayu
import _ayu_elyx
import _ayu_inspect
from elyxcore.assets import Assets, load_data_file
from elyxcore.localization import Strings
from elyxcore.settings import SettingsController
from elyxcore.utils import Callback, Callback2, Callback3, CallbackReturn, ELYX_ID, OnClickListener, Runnable, dlog, gen, java_names

__getattr__ = java_names(__name__)
ENGINE_ID = ELYX_ID
REFMAP_FILES = _ayu_elyx.REFMAPS
METAINFO_FILES = _ayu_elyx.METADATA
ALLOWED_METAINFO = ("id", "name", "description", "author", "version", "icon", "app_version", "sdk_version", "elyx_version", "requirements", "requires")
BASE_METAINFO = {"version": "1.0.0", "description": "", "author": "", "icon": "", "requirements": [], "requires": {}}
WHEEL_ROOTS_FILE = ".wheel_roots"


class ArchiveEncryptionError(Exception):
    pass


class SecurityError(Exception):
    pass


class ValidationError(Exception):
    pass


class InvalidPluginError(Exception):
    @classmethod
    def plugin_class_not_found(cls, main_file_path):
        return cls("there is no BasePlugin subclass in " + str(main_file_path))


class RequiredPlugin(Exception):
    def __init__(self, plugin_id, required_version=None, link_to_download=None, current_version=None):
        super().__init__("the plugin " + str(plugin_id) + " is required" + (" " + str(required_version) if required_version else ""))
        self.plugin_id = plugin_id
        self.required_version = required_version
        self.link_to_download = link_to_download
        self.current_version = current_version


class ElyxPlugin:
    instances = {}
    instances_by_id = {}

    @dataclasses.dataclass
    class Structure:
        refmap: dict[str, dict[str, str]] = dataclasses.field(default_factory=dict)
        metainfo: dict[str, typing.Any] = dataclasses.field(default_factory=dict)
        assets: str = ""
        strings: dict[str, dict[str, typing.Any]] = dataclasses.field(default_factory=dict)
        main_file_path: str = ""
        wheels_path: str = ""
        validation_result: typing.Any = None

    def __new__(cls, dir_path=None, plzip=None, pwd=None, raise_errors=True):
        return super().__new__(cls)

    @classmethod
    def from_archive(cls, plzip):
        return cls(plzip=plzip)

    @classmethod
    def read_metainfo(cls, plzip):
        plugin = cls(plzip=plzip)
        return plugin.structure.metainfo, plugin.structure.strings

    @staticmethod
    def is_plugin_dir(dir_path):
        root = str(dir_path)
        return os.path.isdir(root) and _ayu_elyx.metadata(root) is not None and _ayu_elyx.entry(root) is not None

    def __init__(self, dir_path=None, plzip=None, pwd=None, raise_errors=True):
        self.instance = None
        self.plugin_class = None
        self.errors = []
        self.raise_errors = raise_errors
        self.plzip = plzip
        self.is_archive = plzip is not None
        self.id = None
        self._structure = None
        if plzip is not None:
            dir_path = tempfile.mkdtemp(prefix="elyx-")
            _ayu.current().scope.register_cleanup(lambda: shutil.rmtree(dir_path, ignore_errors=True))
            try:
                for item in plzip.infolist():
                    plzip.extract(item, dir_path, str(pwd).encode() if pwd else None)
            except (RuntimeError, NotImplementedError) as error:
                raise ArchiveEncryptionError(str(error)) from error
        self.dir_path = str(dir_path) if dir_path is not None else None
        try:
            self.load_structure()
        except Exception as error:
            self.errors.append((error, type(error).__name__ + ": " + str(error)))
            if raise_errors:
                raise
        self.instances[self.dir_path] = self
        if self.id:
            self.instances_by_id[self.id] = self

    @property
    def structure(self):
        if self._structure is None:
            self.load_structure()
        return self._structure

    @property
    def validation_result(self):
        return self.structure.validation_result

    def init(self):
        self.load_structure()

    def load_structure(self):
        root = self.dir_path
        entry = _ayu_elyx.entry(root)
        self._structure = self.Structure(
            refmap=self.get_refmap(None),
            metainfo=self.get_metainfo(),
            assets=_ayu_elyx.assets(root),
            strings=self.get_strings(),
            main_file_path=os.path.join(root, entry) if entry else "",
            wheels_path=str(_ayu_elyx.reference(_ayu_elyx.refmap(root), "wheels") or "")
        )
        self.id = str(self._structure.metainfo.get("id") or "") or None
        self._structure.validation_result = self.get_validation_result()
        return self._structure

    def get_environment_vars(self):
        return _ayu_elyx.load(self.dir_path, self.id)

    def get_strings(self, files=None):
        return _ayu_elyx.strings(self.dir_path)

    def validate(self, files=None):
        if not self.structure.metainfo.get("id") or not self.structure.metainfo.get("name"):
            raise ValidationError("metainfo has no id or name")
        if not self.structure.main_file_path:
            raise ValidationError("the entry module is not found")
        return True

    def get_file_content(self, f=None, path=None):
        if isinstance(f, zipfile.ZipInfo):
            return self.plzip.read(f).decode("utf-8-sig")
        target = f if f is not None else pathlib.Path(self.dir_path) / str(path)
        return pathlib.Path(target).read_text(encoding="utf-8-sig")

    def get_refmap(self, files=None):
        return _ayu_elyx.refmap(self.dir_path)

    def get_metainfo(self, files=None, with_defaults=True):
        found = dict(_ayu_elyx.load(self.dir_path).metainfo)
        return dict(BASE_METAINFO, **found) if with_defaults else found

    def get_validation_result(self):
        try:
            return _ayu_inspect.folder(self.dir_path)
        except (OSError, ValueError, SyntaxError) as error:
            return {"error": str(error)}

    def is_custom_icon(self):
        return self.get_icon_path() is not None

    def get_icon_path(self):
        icon = str(self.structure.metainfo.get("icon") or "")
        if "." not in icon.rsplit("/", 1)[-1]:
            return None
        for root in (self.structure.assets, self.dir_path):
            path = os.path.join(root, icon)
            if os.path.isfile(path):
                return path
        return None
