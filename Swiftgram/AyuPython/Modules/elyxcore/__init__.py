from elyxcore.assets import Asset, AssetNotFoundException, Assets, AssetsDirNotFoundException
from elyxcore.localization import Strings
from elyxcore.settings import SettingsController
from elyxcore.utils import Callback, Callback2, Callback3, CallbackReturn, LazyDict, OnClickListener, Runnable, gen, gen2, mvel_execute

__all__ = ["Asset", "AssetNotFoundException", "Assets", "AssetsDirNotFoundException", "Strings", "SettingsController", "LazyDict", "gen", "gen2", "mvel_execute", "OnClickListener", "Runnable", "Callback", "Callback2", "Callback3", "CallbackReturn", "get_environment", "import_module"]


def get_environment():
    import _ayu_elyx
    return _ayu_elyx.environment()


def import_module(name, package=None):
    import _ayu_elyx
    return _ayu_elyx.import_module(name, package)
