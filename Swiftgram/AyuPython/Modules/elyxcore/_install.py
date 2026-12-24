import _ayu_java
from elyxcore._plugin import ArchiveEncryptionError, ElyxPlugin, RequiredPlugin, ValidationError
from elyxcore.localization import strings
from elyxcore.utils import Callback, OnClickListener, Runnable, gen, gen2, resize_image


class InstallAlert:
    @classmethod
    def show_password_dialog(cls, lib, fragment, params):
        cls.show(lib, fragment, None, params)

    @classmethod
    def show(cls, lib, fragment, plugin, params):
        path = getattr(getattr(plugin, "plzip", None), "filename", None)
        _ayu_java.phantom("com.exteragram.messenger.plugins.PluginsController").getInstance().showInstallDialog(fragment, str(path) if path else params)
