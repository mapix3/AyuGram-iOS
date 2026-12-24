import os
import pathlib
import shutil

import _ayu
import _ayu_java
import client_utils
import file_utils
import plugin_settings
from _ayu_java import notify, phantom
from elyxcore._dev_server import ElyxDevServer
from elyxcore._install import InstallAlert
from elyxcore._plugin import ALLOWED_METAINFO, ArchiveEncryptionError, ElyxPlugin, InvalidPluginError
from elyxcore.utils import Callback, Callback2, Callback3, CallbackReturn, ELYX_ID, OnClickListener, Runnable, dlog, gen, hash_map, java_names, mvel_execute, safe_func, safe_run_on_queue
from extera_utils.classes import Base

__getattr__ = java_names(__name__)


def _controller():
    return phantom("com.exteragram.messenger.plugins.PluginsController").getInstance()


def _identifier(plugin):
    return str(getattr(plugin, "id", None) or plugin)


class ElyxEngine(Base):
    ID = ELYX_ID
    DEFAULT_EXTENSIONS = (".elyx", ".eaf")
    instance = None
    python_engine = None
    inited = True
    plugins_instances = {}
    pending_installs = {}
    temp_file_names = {}

    def __init__(self):
        super().__init__()
        ElyxEngine.instance = self

    @property
    def plugins_dir(self):
        return phantom("java.io.File")(file_utils.get_plugins_dir())

    @property
    def plugins_dir_path(self):
        return pathlib.Path(file_utils.get_plugins_dir())

    def plugin_dir(self, plugin_id):
        return self.plugins_dir_path / str(plugin_id)

    def isPlugin(self, file, message_object=None):
        name = str(file.getName() if _ayu_java.implements(file, "getName") else file or "")
        if not name and message_object is not None:
            document = message_object.getDocument()
            name = str(getattr(document, "file_name", "") or "")
        return name.lower().endswith(self.DEFAULT_EXTENSIONS)

    @safe_func
    def parsePluginMetadata(self, filePath):
        import zipfile
        with zipfile.ZipFile(str(filePath)) as archive:
            return hash_map(ElyxPlugin.read_metainfo(archive)[0])

    def isEngineAvailable(self):
        return True

    @staticmethod
    def get_setting(key, default=None):
        return _ayu.setting(key, default)

    @staticmethod
    def log(message):
        dlog(message)

    def load_from_archive(self, pl, enable_after_install=False, on_complete=None, on_error=None, delegate=None):
        path = getattr(getattr(pl, "plzip", None), "filename", None)
        if not path:
            self.run_callback(on_error, "no archive")
            return

        def done(error=None):
            self.run_callback(on_error, error) if error else self.run_callback(on_complete)
        _controller().loadPluginFromFile(str(path), gen(phantom("org.telegram.messenger.Utilities.Callback"), "run")(done))

    @safe_func
    def clear_py_cache(self, plugin_id=None):
        for folder in [self.plugin_dir(plugin_id)] if plugin_id else [item for item in self.plugins_dir_path.iterdir() if item.is_dir()]:
            self.remove_pycache(folder)

    @classmethod
    def remove_pycache(cls, dir_path):
        for folder, folders, names in os.walk(str(dir_path)):
            if "__pycache__" in folders:
                folders.remove("__pycache__")
                shutil.rmtree(os.path.join(folder, "__pycache__"), ignore_errors=True)

    @safe_func
    def init(self, callback, force=False):
        self.run_callback(callback)

    @staticmethod
    def run_callback(callback, *args, on_ui_thread=False, on_queue=False, **kwargs):
        if callback is None:
            return

        def run():
            if _ayu_java.implements(callback, "run"):
                notify(callback, "run", *args)
            else:
                _ayu.guard(callback, *_ayu_java._fit(callback, args), **kwargs)
        if on_ui_thread:
            phantom("org.telegram.messenger.AndroidUtilities").runOnUIThread(run)
        elif on_queue:
            client_utils.run_on_queue(run)
        else:
            run()

    @safe_func
    def checkDevServer(self):
        pass

    @safe_func
    def shutdown(self, callback):
        self.run_callback(callback)

    @staticmethod
    def notify_plugins_changed():
        pass

    @safe_func
    def unloadPlugins(self, callback=None):
        self.run_callback(callback)

    @safe_func
    def loadPlugins(self, callback):
        self.run_callback(callback)

    def loadPlugin(self, pluginId, filePath, enable_after_install=None, callback=None, delegate=None, callback_on_ui_thread=True):
        _controller().setPluginEnabled(str(pluginId), True, callback)

    @safe_func
    def unloadPlugin(self, pluginId):
        _controller().setPluginEnabled(str(pluginId), False)

    @staticmethod
    def cleanup_plugin(plugin_id, pc=None):
        pass

    @safe_func
    def setPluginEnabled(self, pluginId, enabled, callback, callback_on_ui_thread=True):
        _controller().setPluginEnabled(str(pluginId), bool(enabled), callback)

    @safe_func
    def deletePlugin(self, pluginId, callback):
        _controller().deletePlugin(str(pluginId), callback)

    @safe_func
    def getPluginPath(self, plugin_id):
        return _controller().getPluginPath(str(plugin_id))

    def canOpenInExternalApp(self):
        return False

    @safe_func
    def openInExternalApp(self, plugin_id):
        self.sharePlugin(plugin_id)

    @safe_func
    def sharePlugin(self, plugin_id):
        import shutil as archiver
        source = self.plugin_dir(plugin_id)
        if not source.is_dir():
            return
        folder = pathlib.Path(file_utils.get_cache_dir()) / "elyx"
        folder.mkdir(parents=True, exist_ok=True)
        made = archiver.make_archive(str(folder / str(plugin_id)), "zip", str(source))
        target = folder / (str(plugin_id) + ".elyx")
        os.replace(made, target)
        _ayu.call_async("system.share", [{"text": "", "files": [str(target)]}], None)

    @safe_func
    def loadPluginSettings(self, plugin_id):
        return _controller().getPluginSettingsList(str(plugin_id))

    @staticmethod
    def revert_to_java_settings(settings):
        return _ayu_java.ArrayList(settings or [])

    @safe_func
    def getPluginSetting(self, pluginId, key, defaultValue):
        return plugin_settings.get_setting(str(pluginId), str(key), defaultValue)

    @safe_func
    def setPluginSetting(self, pluginId, key, value):
        plugin_settings.set_setting(str(pluginId), str(key), value)

    @safe_func
    def clearPluginSettings(self, plugin_id):
        plugin_settings.clear_settings(str(plugin_id))

    @safe_func
    def getAllPluginSettings(self, pluginId, to_java_map=True):
        found = plugin_settings.get_all_settings(str(pluginId))
        return hash_map(found) if to_java_map else found

    @safe_func
    def executeOnAppEvent(self, eventType):
        pass

    @safe_func
    def executeHook(self, instance, initial_value, result_key, caller):
        return initial_value

    @safe_func
    def executePreRequestHook(self, requestName, account, request, pluginId):
        return request

    @safe_func
    def executePostRequestHook(self, requestName, account, response, error, pluginId):
        return response

    @safe_func
    def executeUpdateHook(self, updateName, account, update, pluginId):
        return update

    @safe_func
    def executeUpdatesHook(self, containerName, account, updates, pluginId):
        return updates

    @safe_func
    def executeSendMessageHook(self, account, params, pluginId):
        return params

    @safe_func
    def showInstallDialog(self, fragment, params):
        _controller().showInstallDialog(fragment, params)

    @safe_func
    def loadPluginFromFile(self, filePath, pluginMetadata, callback, delegate):
        _controller().loadPluginFromFile(str(filePath), callback)

    @safe_func
    def open_plugin_settings_by_id(self, plugin_id, fragment):
        _controller().openPluginSettings(str(plugin_id))

    @safe_func
    def open_plugin_settings_by_plugin(self, plugin, fragment):
        _controller().openPluginSettings(_identifier(plugin))

    @safe_func
    def open_plugin_setting_by_plugin(self, plugin, link_alias, fragment):
        _controller().openPluginSetting(_identifier(plugin), link_alias)

    @safe_func
    def open_plugin_setting_by_id(self, plugin_id, link_alias, fragment):
        _controller().openPluginSetting(str(plugin_id), link_alias)
