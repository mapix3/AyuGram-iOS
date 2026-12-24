import importlib.abc
import pathlib
import sys
import types

import _ayu
import _ayu_elyx
import _ayu_host
from elyxcore._plugin import ElyxPlugin
from elyxcore.assets import load_data_file
from elyxcore.utils import LazyDict

PLUGIN_NAMESPACE = _ayu_host._PREFIX.rstrip("_")
PUBLIC_MODULE = "elyx"
_DataModule = _ayu_host._DataModule


class _ElyxEnvironment(types.ModuleType):
    def __init__(self, owner):
        super().__init__(PUBLIC_MODULE)
        self.__dict__["_owner"] = owner

    def __getattr__(self, name):
        import elyx
        return getattr(elyx, name)

    def import_module(self, name, package=None):
        return _ayu_elyx.import_module(name, package)


class ElyxImporter(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self):
        self.public_environment = _ElyxEnvironment(self)

    def invalidate_caches(self):
        pass

    def get_caller_root(self):
        found = _ayu_elyx.environment().get("dir_path")
        return pathlib.Path(found) if found else None

    def get_caller_plugin(self):
        found = self.get_caller_root()
        return ElyxPlugin(str(found), raise_errors=False) if found is not None else None

    def import_module(self, name, package=None):
        return _ayu_elyx.import_module(name, package)

    def find_spec(self, fullname, path=None, target=None):
        package = _ayu.current().package
        if package is None:
            return None
        name = fullname if fullname.startswith(package.name + ".") else package.name + "." + fullname
        return package.find_spec(name, path, target)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        module.__spec__.loader.exec_module(module)

    def unload_plugin(self, plugin_id):
        space = _ayu.owned(plugin_id)
        if space is None or space.package is None:
            return
        for name in [name for name in sys.modules if name.startswith(space.package.name + ".")]:
            del sys.modules[name]

    def unload_all(self):
        self.unload_plugin(None)


importer = ElyxImporter()


def setup():
    pass


def stop():
    pass
