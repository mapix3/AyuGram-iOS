import importlib
import os

import _ayu
import _ayu_java
from _ayu_java import JavaObject, ArrayList, HashMap, implements, notify, phantom, provide, register, run_callable
from _ayu_ui import _NativeScreen


class Plugin(JavaObject):
    _path = "com.exteragram.messenger.plugins.Plugin"

    def __init__(self, data=None, name=None, *args):
        data = data if isinstance(data, dict) else {"id": data, "name": name}
        self.id = str(data.get("id") or "")
        self.name = str(data.get("name") or self.id)
        self.description = str(data.get("description") or "")
        self.author = str(data.get("author") or "")
        self.version = str(data.get("version") or "")
        self.icon = data.get("icon")
        self.min_version = str(data.get("minVersion") or "")
        self.enabled = bool(data.get("enabled"))
        self.error = data.get("error")
        self.pinned = False
        self.engine = "python"

    def getId(self):
        return self.id

    def getName(self):
        return self.name

    def getDescription(self):
        return self.description

    def getAuthor(self):
        return self.author

    def getVersion(self):
        return self.version

    def getIcon(self):
        return self.icon

    def getMinVersion(self):
        return self.min_version

    def getEngine(self):
        return self.engine

    def getError(self):
        return self.error

    def hasError(self):
        return bool(self.error)

    def isEnabled(self):
        return self.enabled

    def isPinned(self):
        return self.pinned

    def setEngine(self, value):
        self.engine = value

    def setIcon(self, value):
        self.icon = value

    def setName(self, value):
        self.name = value

    def setVersion(self, value):
        self.version = value

    def setAuthor(self, value):
        self.author = value

    def setDescription(self, value):
        self.description = value

    def setMinVersion(self, value):
        self.min_version = value

    def setEnabled(self, value):
        self.enabled = bool(value)

    def setError(self, value):
        self.error = value

    def getPack(self):
        return None

    def getIndex(self):
        return 0

    def toString(self):
        return self.name


def _installed():
    out = HashMap()
    for item in _ayu.call_quiet("plugins.list") or []:
        plugin = Plugin(item)
        out[plugin.id] = plugin
    mine = _ayu.state.get("plugin")
    if mine is not None and mine.id not in out:
        out[mine.id] = Plugin({"id": mine.id, "name": mine.name, "version": mine.version, "author": mine.author, "enabled": True})
    return out


class PluginCell(phantom("android.widget.LinearLayout")):
    _path = "com.exteragram.messenger.plugins.ui.components.PluginCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setOrientation(1)
        self._cell = phantom("org.telegram.ui.Cells.TextCheckCell")(context)
        self.addView(self._cell)
        self._about = phantom("org.telegram.ui.Cells.TextInfoPrivacyCell")(context)

    def set(self, plugin, delegate=None, *args):
        self.plugin = plugin
        self.delegate = delegate
        details = " · ".join(str(value) for value in (plugin.version, plugin.author) if value)
        self._cell.setTextAndValueAndCheck(plugin.name, details, plugin.enabled)
        self._cell.setOnClickListener(self._tap)
        self._cell.setOnLongClickListener(lambda view: notify(delegate, "openPluginSettings") or True)
        if plugin.description:
            self._about.setText(plugin.description)
            if self._about.getParent() is None:
                self.addView(self._about)

    def _tap(self, view):
        notify(self.delegate, "togglePlugin", view)


def _plugin_item(plugin, delegate=None, *args):
    cell = PluginCell()
    cell.set(plugin, delegate)
    item = phantom("org.telegram.ui.Components.UItem").asCustom(cell)
    item.object = plugin
    item.object2 = delegate
    return item


class _CellFactory(JavaObject):
    _path = "com.exteragram.messenger.plugins.ui.components.PluginCell.Factory"

    @staticmethod
    def asPlugin(plugin, delegate=None, *args):
        return _plugin_item(plugin, delegate)


PluginCell.Factory = _CellFactory
phantom("org.telegram.ui.Components.UItem").asPlugin = staticmethod(lambda *args: _plugin_item(*[item for item in args if not isinstance(item, int)]))


class UniversalFragment(phantom("org.telegram.ui.ActionBar.BaseFragment")):
    _path = "com.exteragram.messenger.plugins.ui.components.templates.UniversalFragment"

    def __init__(self, delegate=None, *args):
        super().__init__()
        self.delegate = delegate

    def _ask(self, name, *args):
        method = getattr(type(self.delegate), name, None)
        return None if method is None or _ayu_java.is_phantom(method) else _ayu.guard(getattr(self.delegate, name), *args)

    def onFragmentCreate(self):
        self._ask("onFragmentCreate", self)
        return True

    def createView(self, context):
        fragment = self
        title = self._ask("getTitle")
        if title:
            self.actionBar.setTitle(str(title))

        class Click(phantom("org.telegram.ui.ActionBar.ActionBar.ActionBarMenuOnItemClick")):
            def onItemClick(self, identifier):
                if identifier == -1:
                    if fragment.onBackPressed():
                        fragment.finishFragment()
                    return
                fragment._ask("onMenuItemClick", identifier)
        self.actionBar.setActionBarMenuOnItemClick(Click())
        view = self._ask("beforeCreateView")
        if not isinstance(view, phantom("android.view.View")):
            view = phantom("org.telegram.ui.Components.UniversalRecyclerView")(context, 0, 0, lambda items, adapter: self._ask("fillItems", items, adapter), lambda *args: self._ask("onClick", *args), lambda *args: self._ask("onLongClick", *args))
            self.listView = view
        self.fragmentView = view
        self._ask("afterCreateView", view)
        return view

    def onBackPressed(self, *args):
        method = getattr(type(self.delegate), "onBackPressed", None)
        if method is None or _ayu_java.is_phantom(method):
            return True
        return bool(_ayu.guard(self.delegate.onBackPressed))

    def onFragmentDestroy(self):
        super().onFragmentDestroy()
        self._ask("onFragmentDestroy")


class PluginSettingsActivity(_NativeScreen):
    _path = "com.exteragram.messenger.plugins.ui.PluginSettingsActivity"

    def __init__(self, plugin=None, *args):
        super().__init__()
        self.plugin = plugin

    def open(self):
        own = _ayu.state.get("plugin")
        identifier = self.plugin if isinstance(self.plugin, str) else getattr(self.plugin, "id", None)
        _ayu.call_quiet("plugins.openSettings", str(identifier or (own.id if own is not None else "")))


class PluginsActivity(_NativeScreen):
    _path = "com.exteragram.messenger.plugins.ui.PluginsActivity"

    def open(self):
        _ayu.call_quiet("plugins.openSettings", "")


class PluginsController(JavaObject):
    _path = "com.exteragram.messenger.plugins.PluginsController"
    _instance = None

    @classmethod
    def getInstance(cls, *args):
        if PluginsController._instance is None:
            PluginsController._instance = PluginsController()
        return PluginsController._instance

    @staticmethod
    def isPluginEngineSupported(*args):
        return True

    isPluginEngineEnabled = isPluginEngineSupported

    @property
    def plugins(self):
        return _installed()

    @property
    def pluginsDir(self):
        import file_utils
        return phantom("java.io.File")(file_utils.get_plugins_dir())

    @property
    def preferences(self):
        return phantom("org.telegram.messenger.ApplicationLoader").applicationContext.getSharedPreferences("plugin_settings", 0)

    def getPlugins(self):
        return self.plugins

    def getPlugin(self, identifier):
        return self.plugins.get(str(identifier))

    def isPluginEnabled(self, identifier):
        found = self.getPlugin(identifier)
        return found is not None and found.enabled

    def isPluginLoaded(self, identifier):
        return self.isPluginEnabled(identifier)

    def getPluginPath(self, identifier):
        import file_utils
        path = os.path.join(file_utils.get_plugins_dir(), str(identifier))
        return path if os.path.isdir(path) else path + ".plugin"

    def setPluginEnabled(self, identifier, enabled=True, callback=None, *args):
        def done(value, error=None):
            notify(callback, "run", error)
        _ayu.call_async("plugins.setEnabled", [str(identifier), bool(enabled)], done)

    def deletePlugin(self, identifier, callback=None, *args):
        def done(value, error=None):
            notify(callback, "run", error)
        _ayu.call_async("plugins.remove", [str(identifier)], done)

    def loadPluginFromFile(self, path, callback=None, *args):
        callback = next((item for item in (callback,) + args if item is not None and not isinstance(item, (bool, int, str))), None)

        def done(value, error=None):
            notify(callback, "run", error)
        _ayu.call_async("plugins.install", [str(path)], done)

    def showInstallDialog(self, fragment, target, *args):
        path = target if isinstance(target, str) else getattr(target, "filePath", None)
        if path is None and implements(target, "getDialogId"):
            loader = phantom("org.telegram.messenger.FileLoader").getInstance()
            path = str(loader.getPathToMessage(target.messageOwner))
        if path:
            self.loadPluginFromFile(path)

    def openPluginSettings(self, identifier, *args):
        _ayu.call_quiet("plugins.openSettings", str(identifier))

    def openPluginSetting(self, identifier, *args):
        self.openPluginSettings(identifier)

    def hasPluginSettings(self, identifier):
        return bool((_ayu.call_quiet("plugins.info", str(identifier)) or {}).get("settings"))

    def getPluginSettingsList(self, identifier):
        space = _ayu.spaces.get(str(identifier))
        plugin = space.state["plugin"] if space is not None else None
        return ArrayList(_ayu.guard(plugin.create_settings) or []) if plugin is not None else ArrayList()

    def loadPluginSettings(self, *args):
        _ayu.call_quiet("py.settingsAvailable", True)

    def hasPluginSettingsPreferences(self, *args):
        return bool(_ayu.all_settings())

    def getPluginSettingBoolean(self, identifier, key, default=False):
        return bool(self._setting(identifier, key, default))

    def getPluginSettingInt(self, identifier, key, default=0):
        return int(self._setting(identifier, key, default) or 0)

    def getPluginSettingString(self, identifier, key, default=""):
        return str(self._setting(identifier, key, default) or "")

    def _setting(self, identifier, key, default):
        import plugin_settings
        return plugin_settings.get_setting(identifier, key, default)

    def setPluginSetting(self, identifier, key, value):
        import plugin_settings
        plugin_settings.set_setting(identifier, key, value)

    def clearPluginSettings(self, identifier, *args):
        import plugin_settings
        plugin_settings.clear_settings(identifier)

    @staticmethod
    def isPlugin(message):
        document = message.getDocument() if implements(message, "getDocument") else message
        name = getattr(document, "file_name", None)
        return isinstance(name, str) and name.lower().endswith((".plugin", ".py", ".elyx", ".eaf"))

    @staticmethod
    def isPluginPinned(*args):
        return False

    def init(self, callback=None, *args):
        run_callable(callback)

    def shutdown(self, callback=None, *args):
        run_callable(callback)

    def restart(self, *args):
        pass

    invalidatePluginSettings = restart
    notifyPluginsChanged = restart
    addPluginToPack = restart


PluginsController.engines = HashMap()
PluginsController.PluginValidationResult = provide("com.exteragram.messenger.plugins.PluginsController.PluginValidationResult")


class PluginsConstants(JavaObject):
    _path = "com.exteragram.messenger.plugins.PluginsConstants"
    PLUGINS = "plugins"
    PLUGINS_DIR = "plugins"
    PLUGINS_EXT = ".plugin"
    PLUGINS_ENGINE_ENABLED = "pluginsEngine"
    PYTHON = "python"
    SEND_MESSAGE_HOOK = "on_send_message_hook"
    HOOK_STRATEGY_CANCEL = "CANCEL"
    HOOK_STRATEGY_MODIFY = "MODIFY"
    HOOK_STRATEGY_MODIFY_FINAL = "MODIFY_FINAL"
    HOOK_STRATEGY_DEFAULT = "DEFAULT"


PluginsConstants.MenuItemTypes = provide("com.exteragram.messenger.plugins.PluginsConstants.MenuItemTypes", MESSAGE_CONTEXT_MENU="message_context_menu", DRAWER_MENU="drawer_menu", CHAT_ACTION_MENU="chat_action_menu", PROFILE_ACTION_MENU="profile_action_menu")
PluginsConstants.Settings = provide("com.exteragram.messenger.plugins.PluginsConstants.Settings", TYPE_SWITCH="switch", TYPE_SELECTOR="selector", TYPE_INPUT="input", TYPE_TEXT="text", TYPE_HEADER="header", TYPE_DIVIDER="divider", TYPE_EDIT_TEXT="edit_text", TYPE_CUSTOM="custom")
PluginsConstants.Strategy = provide("com.exteragram.messenger.plugins.PluginsConstants.Strategy", CANCEL="CANCEL", MODIFY="MODIFY", MODIFY_FINAL="MODIFY_FINAL", DEFAULT="DEFAULT")


class ExteraConfig(JavaObject):
    _path = "com.exteragram.messenger.ExteraConfig"
    avatarCorners = 28.0
    singleCornerRadius = False
    hideActionBarStatus = False
    useSolarIcons = True
    useGoogleEmojis = False
    springAnimations = True
    inAppVibration = True
    disableNumberRounding = False
    formatTimeWithSeconds = False
    tabIcons = 0
    tabletMode = 0
    stickerSize = 12.0
    pluginsEngine = True
    pluginsSafeMode = False
    pluginsDevMode = False

    @staticmethod
    def getAvatarCorners(size, *args):
        size = float(size)
        return int(size * phantom("org.telegram.messenger.AndroidUtilities").density / 2) if not (args and args[0] is True) else int(size / 2)

    @staticmethod
    def getPreferences():
        return ExteraConfig.preferences

    @staticmethod
    def reloadConfig(*args):
        pass

    loadConfig = reloadConfig
    saveConfig = reloadConfig


ExteraConfig.preferences = phantom("org.telegram.messenger.ApplicationLoader").applicationContext.getSharedPreferences("exteraconfig", 0)
ExteraConfig.editor = ExteraConfig.preferences.edit()


class ChatUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.chats.ChatUtils"
    _instance = None

    @classmethod
    def getInstance(cls, *args):
        if ChatUtils._instance is None:
            ChatUtils._instance = ChatUtils()
        return ChatUtils._instance

    @staticmethod
    def getMessageText(message, *args):
        return str(message.messageText or "") if message is not None else ""

    @staticmethod
    def getPathToMessage(message):
        return str(phantom("org.telegram.messenger.FileLoader").getInstance().getPathToMessage(message.messageOwner) or "")

    @staticmethod
    def getDC(value, *args):
        photo = getattr(value, "photo", None)
        return int(getattr(photo, "dc_id", 0) or 0)

    @staticmethod
    def searchUserById(user_id, callback, *args):
        _ayu.later(notify, 0, callback, "accept", phantom("org.telegram.messenger.MessagesController").getInstance().getUser(int(user_id)))

    @staticmethod
    def searchChatById(chat_id, callback, *args):
        _ayu.later(notify, 0, callback, "accept", phantom("org.telegram.messenger.MessagesController").getInstance().getChat(int(chat_id)))

    def addMessageToClipboard(self, message, callback=None, *args):
        _ayu.call_quiet("system.clipboardSet", self.getMessageText(message))
        run_callable(callback)


class SystemUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.system.SystemUtils"

    @staticmethod
    def getAppName():
        return "AyuGram"

    @staticmethod
    def addToClipboard(text, *args):
        _ayu.call_quiet("system.clipboardSet", str(text))
        return True

    @staticmethod
    def runOnUiThread(task, *args):
        _ayu.later(run_callable, 0, task)

    @staticmethod
    def isInstalled(*args):
        return False

    @staticmethod
    def getVersionName(*args):
        return str(_ayu.host().get("version") or "")


class VibratorUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.system.VibratorUtils"

    @staticmethod
    def vibrate(*args):
        _ayu.call_quiet("ui.haptic", "light")

    vibrateEffect = vibrate
    disableHapticFeedback = vibrate


class TranslatorUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.text.TranslatorUtils"

    @staticmethod
    def translate(text, *args):
        callback = next((item for item in reversed(args) if item is not None and not isinstance(item, (str, int, bool))), None)
        target = next((item for item in args if isinstance(item, str) and 1 < len(item) <= 5), None) or _ayu.state["language"]
        import _ayu_tg
        request = _ayu_tg.make("messages.translateText", True, to_lang=str(target))
        request.text = ArrayList([_ayu_tg.make("textWithEntities", text=str(text), entities=ArrayList())])

        def done(response, error):
            if response is not None and len(response.result):
                value = str(response.result[0].text)
                if implements(callback, "onSuccess"):
                    notify(callback, "onSuccess", value)
                else:
                    notify(callback, "run", value)
            elif implements(callback, "onFailed"):
                notify(callback, "onFailed")
        _ayu_tg.invoke(request, done)


class LocaleUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.text.LocaleUtils"

    @staticmethod
    def formatWithUsernames(text, *args):
        return text

    formatWithURLs = formatWithUsernames
    fullyFormatText = formatWithUsernames

    @staticmethod
    def getAppName():
        return "AyuGram"

    @staticmethod
    def capitalize(text):
        text = str(text)
        return text[:1].upper() + text[1:]

    @staticmethod
    def filter(text):
        return str(text)


class Python(JavaObject):
    _path = "com.chaquo.python.Python"

    @staticmethod
    def getInstance():
        return Python()

    @staticmethod
    def isStarted():
        return True

    @staticmethod
    def start(*args):
        pass

    def getModule(self, name):
        return importlib.import_module(str(name))

    def getBuiltins(self):
        import builtins
        return builtins


for _class in (Plugin, PluginsController, PluginsConstants, ExteraConfig, ChatUtils, SystemUtils, VibratorUtils, TranslatorUtils, LocaleUtils, Python):
    register({_class._path: _class})

HookFilter = provide("com.exteragram.messenger.plugins.hooks.HookFilter")
register({
    "com.exteragram.messenger.utils.ChatUtils": ChatUtils,
    "com.exteragram.messenger.utils.AppUtils": SystemUtils,
    "com.exteragram.messenger.utils.SystemUtils": SystemUtils,
    "com.exteragram.messenger.utils.VibratorUtils": VibratorUtils,
    "com.exteragram.messenger.utils.TranslatorUtils": TranslatorUtils,
    "com.exteragram.messenger.utils.LocaleUtils": LocaleUtils,
    "com.exteragram.messenger.plugins.hooks.PluginsHooks": provide("com.exteragram.messenger.plugins.hooks.PluginsHooks"),
    "com.exteragram.messenger.plugins.ui.components.PluginCell": PluginCell,
    "com.exteragram.messenger.plugins.ui.components.PluginCell.Factory": _CellFactory,
    "com.exteragram.messenger.plugins.ui.components.templates.UniversalFragment": UniversalFragment,
    "com.chaquo.python.PyObject": provide("com.chaquo.python.PyObject"),
    "com.chaquo.python.PyException": provide("com.chaquo.python.PyException"),
    "com.exteragram.messenger.plugins.ui.PluginSettingsActivity": PluginSettingsActivity,
    "com.exteragram.messenger.plugins.ui.PluginsActivity": PluginsActivity,
    "com.exteragram.messenger.preferences.BasePreferencesActivity": provide("com.exteragram.messenger.preferences.BasePreferencesActivity", phantom("org.telegram.ui.ActionBar.BaseFragment"))
})
