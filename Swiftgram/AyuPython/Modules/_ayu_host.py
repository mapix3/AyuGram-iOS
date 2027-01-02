import builtins
import gc
import importlib
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import threading
import time
import types

import _ayu
import _ayu_codec
import _ayu_fs
import _ayu_native

_PREFIX = "ayu_plugin_"
_ENTRIES = ("main.py", "__init__.py")
_PREFILLED = ("BasePlugin", "HookResult", "HookStrategy", "MenuItemData", "MenuItemType", "AppEvent", "MethodHook", "MethodReplacement")
_NEW_MESSAGES = ("updateNewMessage", "updateNewChannelMessage", "updateShortMessage")
_FOLDERS = ("files", "site-packages")
_expected = set()
_ready = {}
_guard = threading.RLock()


class _Peers:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if path is not None or name not in _expected:
            return None
        return importlib.machinery.ModuleSpec(name, _Peers(name))

    def __init__(self, name):
        self.name = name
        self.spec = None

    def create_module(self, spec):
        event = _ready.get(self.name)
        if event is not None and _ayu.current().id != self.name:
            event.wait(6.0)
        space = _ayu.spaces.get(self.name)
        module = space.state["module"] if space is not None and (space.state["loaded"] or space is _ayu.current()) else None
        if module is None:
            raise ModuleNotFoundError("the plugin " + self.name + " is not loaded", name=self.name)
        self.spec = module.__spec__
        return module

    def exec_module(self, module):
        module.__spec__ = self.spec


class _Owned:
    def __init__(self, name, path, space, scope):
        super().__init__(name, path)
        self.space = space
        self.scope = scope

    def exec_module(self, module):
        module.__dict__["__ayu_space__"] = self.space.id
        module.__dict__["__builtins__"] = self.scope
        super().exec_module(module)


class _Local(_Owned, importlib.machinery.SourceFileLoader):
    pass


class _Compiled(_Owned, importlib.machinery.SourcelessFileLoader):
    pass


class _DataModule(types.ModuleType):
    def __getitem__(self, key):
        return self.__data__[key]

    def get(self, key, default=None):
        return self.__data__.get(key, default) if isinstance(self.__data__, dict) else default

    def __contains__(self, key):
        return key in self.__data__

    def __iter__(self):
        return iter(self.__data__)

    def __len__(self):
        return len(self.__data__)


class _Data:
    def __init__(self, path):
        self.path = path

    def create_module(self, spec):
        return _DataModule(spec.name)

    def exec_module(self, module):
        from elyxcore.assets import load_data_file
        module.__file__ = self.path
        module.__data__ = load_data_file(self.path)
        if isinstance(module.__data__, dict):
            module.__dict__.update({str(key): value for key, value in module.__data__.items() if str(key).isidentifier() and not str(key).startswith("__")})


_CODE = (".py", ".pyc")
_DATA = (".json", ".yml", ".yaml")


def _sources(path):
    return os.path.isdir(path) and any(item.endswith(_CODE) for item in os.listdir(path))


class _Package:
    def __init__(self, space, name, roots, data=False):
        self.space = space
        self.name = name
        self.roots = roots
        self.data = data
        self.scope = dict(vars(builtins), __import__=self.load)

    def _locate(self, relative):
        parts = relative.split(".")
        for root in self.roots:
            base = os.path.join(root, *parts)
            for kind in _CODE:
                for path, folder in ((os.path.join(base, "__init__" + kind), True), (base + kind, False)):
                    if os.path.isfile(path):
                        return path, folder
            if parts[0] not in _FOLDERS and os.path.isdir(base) and any(item.endswith(_CODE) or _sources(os.path.join(base, item)) for item in os.listdir(base)):
                return base, None
        if self.data:
            for root in self.roots:
                for kind in _DATA:
                    path = os.path.join(root, *parts) + kind
                    if os.path.isfile(path):
                        return path, False
        return None, False

    def holds(self, name):
        return self._locate(name)[0] is not None

    def load(self, name, globals=None, locals=None, fromlist=(), level=0):
        if level == 0 and name and not name.startswith(self.name) and self.holds(name):
            full = self.name + "." + name
            if fromlist:
                return builtins.__import__(full, globals, locals, fromlist, 0)
            builtins.__import__(full)
            return sys.modules[self.name + "." + name.partition(".")[0]]
        return builtins.__import__(name, globals, locals, fromlist, level)

    def find_spec(self, name, path=None, target=None):
        if not name.startswith(self.name + "."):
            return None
        found, folder = self._locate(name[len(self.name) + 1:])
        if found is None:
            return None
        if folder is None:
            spec = importlib.machinery.ModuleSpec(name, None, is_package=True)
            spec.submodule_search_locations = [found]
            return spec
        if found.endswith(_DATA):
            return importlib.machinery.ModuleSpec(name, _Data(found), origin=found)
        loader = (_Compiled if found.endswith(".pyc") else _Local)(name, found, self.space, self.scope)
        return importlib.util.spec_from_file_location(name, found, loader=loader, submodule_search_locations=[os.path.dirname(found)] if folder else None)


def _policy():
    import asyncio

    class Policy(asyncio.DefaultEventLoopPolicy):
        def get_event_loop(self):
            try:
                return super().get_event_loop()
            except RuntimeError:
                loop = self.new_event_loop()
                self.set_event_loop(loop)
                return loop

        def new_event_loop(self):
            loop = super().new_event_loop()
            _ayu.current().loops.add(loop)
            return loop

    def halt(loop):
        for task in asyncio.all_tasks(loop):
            task.cancel()
        loop.call_soon(loop.stop)

    def stop(space):
        for loop in list(space.loops):
            if loop.is_closed():
                continue
            running = loop.is_running()
            for task in asyncio.all_tasks(loop):
                task._log_destroy_pending = False
                if not running:
                    _ayu.guard(task.get_coro().close)
            if running:
                loop.call_soon_threadsafe(halt, loop)
    asyncio.set_event_loop_policy(Policy())
    _ayu.closers.append(stop)


def boot(raw):
    config = _ayu.from_json(raw) or {}
    for name in ("plugins", "storage", "application", "temporary", "cache"):
        os.makedirs(config[name], exist_ok=True)
    _ayu_fs.configure(config["plugins"], config["storage"], config["application"], config["temporary"], config["cache"], *(config.get("readable") or ()))
    _ayu_fs.install()
    os.environ["HOME"] = config["application"]
    os.environ["TMPDIR"] = config["temporary"]
    if config.get("certificates"):
        os.environ["SSL_CERT_FILE"] = config["certificates"]
        os.environ["REQUESTS_CA_BUNDLE"] = config["certificates"]
    _ayu.install()
    _ayu_codec.configure(config.get("schema") or "")
    sys.meta_path.append(_Peers)
    _policy()
    import _ayu_java
    _ayu_java.install()
    _ayu_java.load_all()
    import _ayu_ui
    _ayu_ui.install()
    import base_plugin
    import client_utils
    _ayu.refresh()


def _module_name(identifier):
    name = _PREFIX + "".join(char if char.isalnum() else "_" for char in identifier)
    while name in sys.modules:
        name += "_"
    return name


def _available(name, identifier):
    if not name or name in sys.modules or (name != identifier and name in _expected):
        return False
    if not name.isidentifier():
        return True
    try:
        return not any(finder is not _Peers and finder.find_spec(name, None) is not None for finder in list(sys.meta_path))
    except Exception:
        return True


def _migrate(space, root):
    files = os.path.join(root, "files")
    before = os.path.join(files, "plugins", space.id)
    if not os.path.isdir(before):
        return
    for name in os.listdir(before):
        source = os.path.join(before, name)
        items = [(os.path.join(source, item), os.path.join(files, item)) for item in os.listdir(source)] if name == "files" and os.path.isdir(source) else [(source, os.path.join(files, name))]
        for origin, target in items:
            if name != "cache" and not os.path.exists(target):
                shutil.move(origin, target)
    shutil.rmtree(os.path.join(files, "plugins"), ignore_errors=True)


def _link(space, path, suffix=".plugin"):
    import file_utils
    folder = file_utils.get_plugins_dir()
    link = os.path.join(folder, space.id + suffix)
    try:
        for name in os.listdir(folder):
            item = os.path.join(folder, name)
            if os.path.islink(item) and not os.path.exists(item):
                os.remove(item)
        if not os.path.islink(link) or os.readlink(link) != path:
            if os.path.lexists(link):
                os.remove(link)
            os.symlink(path, link)
        return link
    except OSError:
        return path


def _find_plugin_class(module):
    import base_plugin
    own = (module.__dict__.get("__ayu_module__"), module.__dict__.get("__name__"))
    local = None
    imported = None
    for value in list(vars(module).values()):
        if not isinstance(value, type) or not issubclass(value, base_plugin.BasePlugin) or value is base_plugin.BasePlugin:
            continue
        if getattr(value, "__module__", None) in own:
            if local is None or not issubclass(local, value):
                local = value
        elif imported is None or not issubclass(imported, value):
            imported = value
    return local or imported


def _module(space, path, root):
    import base_plugin
    name = _module_name(space.id)
    module = types.ModuleType(name)
    values = module.__dict__
    for item in _PREFILLED:
        values[item] = getattr(base_plugin, item)
    values["__ayu_space__"] = space.id
    values["__ayu_module__"] = name
    values["__package__"] = ""
    elyx = space.state["elyx"] is not None
    local = elyx or any(item.endswith(_CODE) and item not in _ENTRIES or _sources(os.path.join(root, item)) for item in os.listdir(root) if item not in _FOLDERS)
    if local:
        import _ayu_elyx
        roots = _ayu_elyx.roots(root, path)
        package = _Package(space, name, roots, elyx)
        space.package = package
        sys.meta_path.insert(0, package)
        values["__package__"] = name
        values["__path__"] = roots
        values["__file__"] = path
        values["__builtins__"] = package.scope
        if elyx:
            _link(space, root, "")
    else:
        values["__file__"] = _link(space, path)
    values["__spec__"] = importlib.machinery.ModuleSpec(name, None, origin=values["__file__"], is_package=local)
    space.state["module"] = module
    sys.modules[name] = module
    return module


def _publish(space):
    module = space.state["module"]
    for alias in (space.id, str(space.state["meta"].get("name") or "")):
        if _available(alias, space.id):
            sys.modules[alias] = module


def _site(space, root):
    site = os.path.join(root, "site-packages")
    if os.path.isdir(site):
        space.site = site
        sys.path.append(site)
        importlib.invalidate_caches()


def _requirements(space, root, source):
    import _ayu_elyx
    import _ayu_inspect
    import _ayu_pip
    environment = space.state["elyx"]
    wheels = []
    needed = []
    if environment is not None:
        wheels = _ayu_elyx.wheels(root)
        needed = _ayu_elyx.requirements(environment.metainfo.get("requirements"))
    if not needed and "__requirements__" in source:
        needed = _ayu_inspect.source(source)[0]["requirements"]
    if not needed and not wheels or _ayu_pip.ready(root, needed, wheels):
        return
    try:
        _ayu_pip.install(root, needed, wheels)
    except Exception as error:
        raise ImportError("libraries were not installed: " + (str(error) or type(error).__name__)) from error


def _elyx(root, identifier):
    import _ayu_elyx
    return _ayu_elyx.load(root, identifier) if _ayu_elyx.metadata(root) is not None else None


def _code(path, name, source):
    if path.endswith(".pyc"):
        return importlib.machinery.SourcelessFileLoader(name, path).get_code(name)
    return compile(source, name, "exec", dont_inherit=True)


def _start(space, payload):
    import _ayu_forgery
    import base_plugin
    state = space.state
    meta = payload.get("meta") or {}
    root = payload["root"]
    path = payload["path"]
    state["meta"] = meta
    _ayu.guard(_migrate, space, root)
    with open(path, "rb") as file:
        source = file.read()
    state["source"] = "" if path.endswith(".pyc") else source.decode("utf-8", "replace")
    forged = _ayu_forgery.folder(root) or _ayu_forgery.source(state["source"])
    if forged:
        raise _ayu_forgery.Forged(forged)
    state["elyx"] = _elyx(root, space.id)
    _requirements(space, root, state["source"])
    _site(space, root)
    module = _module(space, path, root)
    exec(_code(path, module.__file__, source), module.__dict__)
    values = module.__dict__
    cls = _find_plugin_class(module)
    if cls is None:
        raise RuntimeError("no BasePlugin subclass")
    state["plugin_class"] = cls
    plugin = cls.__new__(cls)
    plugin.__dict__["_space"] = space
    for name, value in vars(base_plugin.BasePlugin()).items():
        plugin.__dict__.setdefault(name, value)
    plugin.__init__()
    plugin.id = str(values.get("__id__") or meta.get("id") or space.id)
    declared = values.get("__name__")
    plugin.name = str(declared if declared and declared != values["__ayu_module__"] else meta.get("name") or plugin.id)
    plugin.description = str(values.get("__description__") or meta.get("description") or "")
    plugin.author = str(values.get("__author__") or meta.get("author") or "")
    plugin.version = str(values.get("__version__") or meta.get("version") or "1.0")
    plugin.icon = values.get("__icon__")
    plugin.min_version = str(values.get("__min_version__") or values.get("__app_version__") or "")
    plugin.requirements = values.get("__requirements__") or []
    plugin.enabled = True
    state["plugin"] = plugin
    if state["elyx"] is not None:
        state["elyx"].plugin = plugin
    try:
        plugin.on_plugin_load()
    except Exception as error:
        plugin.error_message = str(error)
        plugin.enabled = False
        raise
    plugin.initialized = True
    state["loaded"] = True
    if state["forged"]:
        state["loaded"] = False
        plugin.enabled = False
        raise _ayu_forgery.Forged(list(state["forged"]))


def _has_settings(space):
    import base_plugin
    state = space.state
    if state["actions"]:
        return True
    if state["plugin_class"].create_settings is base_plugin.BasePlugin.create_settings:
        return False
    return len(state["plugin"].create_settings() or []) > 0


def _load(space, payload, token):
    error = ""
    forged = []
    try:
        _start(space, _ayu.from_json(payload) or {})
    except SystemExit:
        error = "the plugin stopped itself" if not space.closed else "the plugin is stopped"
    except BaseException as reason:
        _ayu.report(reason, "load")
        forged = list(space.state.get("forged") or []) or (getattr(reason, "names", []) if type(reason).__name__ == "Forged" else [])
        error = type(reason).__name__ + (": " + str(reason) if str(reason) else "")
    finally:
        if space.state["loaded"]:
            _publish(space)
        _ready[space.id].set()
    if error:
        _reply(token, {"ok": False, "settings": False, "error": error, "forgery": forged})
        return

    def finish():
        shown = bool(_ayu.guard(_has_settings, space))
        plugin = space.state["plugin"]
        _reply(token, {"ok": True, "settings": shown, "error": str(getattr(plugin, "error_message", None) or "")})
    space.worker().post(finish)


def _finish(space, done):
    state = space.state
    space.scope.stop_event.set()
    try:
        plugin = state["plugin"]
        if plugin is not None:
            _ayu.guard(plugin.on_plugin_unload)
        space.scope.close()
        for hosts in state["settings_views"].values():
            for host in hosts:
                _ayu.guard(host.release)
        if plugin is not None:
            plugin.enabled = False
    finally:
        done.set()


def _purge(space):
    package = getattr(space, "package", None)
    if package is not None and package in sys.meta_path:
        sys.meta_path.remove(package)
    site = getattr(space, "site", None)
    if site is not None and site in sys.path:
        sys.path.remove(site)
    own = package.name + "." if package is not None else ""
    for name, module in list(sys.modules.items()):
        values = getattr(module, "__dict__", None)
        if not isinstance(values, dict):
            continue
        origin = values.get("__file__")
        if values.get("__ayu_space__") == space.id or (own and name.startswith(own)) or (site is not None and isinstance(origin, str) and origin.startswith(site + "/")):
            sys.modules.pop(name, None)
    space.state.clear()
    space.state.update(_ayu.blank())


def _unload(space, token):
    done = threading.Event()
    space.worker().post(_finish, (space, done))
    done.wait(3.0)
    space.close(0.3)
    with _guard:
        if _ayu.spaces.get(space.id) is space:
            _ayu.spaces.pop(space.id, None)
        _expected.discard(space.id)
        _ready.pop(space.id, None)
        _purge(space)
    gc.collect()
    _reply(token, None)


def _inspect(raw, token):
    import _ayu_inspect
    value = {"error": "the engine is stopped"}
    try:
        data = _ayu.from_json(raw)
        value = {"info": _ayu_inspect.folder(data["root"]) if data.get("root") else _ayu_inspect.file(data["path"])}
    except SyntaxError as error:
        value = {"error": "line " + str(error.lineno) + ": " + str(error.msg)}
    except Exception as error:
        value = {"error": str(error) or type(error).__name__}
    finally:
        _reply(token, value)


def _reply(token, value):
    if token:
        _ayu_native.reply(token, value if isinstance(value, str) else _ayu.to_json(value))


def _event(space, data):
    import base_plugin
    name = data["name"]
    values = data.get("data") or {}
    plugin = space.state["plugin"]
    if plugin is None:
        return
    if name == "app.foreground":
        _ayu.theme_changed()
        _ayu.run_event_hooks(name)
        _ayu.guard(plugin.on_app_event, base_plugin.AppEvent.RESUME)
    elif name == "app.background":
        _ayu.run_event_hooks(name)
        _ayu.guard(plugin.on_app_event, base_plugin.AppEvent.PAUSE)
    elif name == "app.started":
        _ayu.guard(plugin.on_app_event, base_plugin.AppEvent.START)
    elif name == "app.stopped":
        _ayu.guard(plugin.on_app_event, base_plugin.AppEvent.STOP)
    elif name == "message.received":
        if _ayu.tl_ready():
            return
        import client_utils
        update = client_utils._make_update(values)
        for hook in list(space.state["hooks"]):
            if hook == "*" or any(item in hook for item in _NEW_MESSAGES):
                _ayu.guard(plugin.on_update_hook, hook if hook != "*" else "TL_updateNewMessage", _ayu.state["account"], update)
    else:
        _ayu.run_event_hooks(name, values)


def _query(space, data):
    import _ayu_ui
    view = _ayu_ui._views.get(int(data.get("view") or 0))
    value = view._answer(str(data.get("name") or ""), data.get("data") or {}) if view is not None else None
    return value if isinstance(value, _ayu.Later) else [value]


def _view(space, data):
    import _ayu_ui
    _ayu_ui.handle_event(int(data.get("surface") or 0), int(data.get("view") or 0), str(data.get("name") or ""), data.get("data") or {})


def _screen(space, data):
    import _ayu_live
    _ayu_live.stages().event(data)


def _menu(space, data):
    item = str(data.get("item") or "")
    if item.startswith("fill#message/"):
        import _ayu_live
        _ayu_live.stages().chosen(data, int(item.partition("/")[2]))
        return
    entry = space.state["menu"].get(data.get("item"))
    if entry is None:
        return
    import client_utils
    context = client_utils._menu_context(data)
    if data.get("long") and getattr(entry, "on_long_click", None) is not None:
        _ayu.guard(entry.on_long_click, context)
        return
    _ayu.guard(entry.on_click, context)


def _visible(space, data):
    import _ayu_ui
    current = data.get("current")
    if current is not None and not current.get("kind"):
        dialog = data.get("dialogId")
        current = {"kind": "chat", "dialogId": dialog} if dialog else {}
    with _ayu_ui.standing(current):
        return _shown(space, data)


def _shown(space, data):
    import client_utils
    import _ayu_hooks
    context = None
    out = {}
    for item in data.get("ids") or ():
        if item == "fill#message":
            import _ayu_live
            out[item] = _ayu.guard(_ayu_live.stages().filled, data) or []
            continue
        entry = space.state["menu"].get(item)
        if entry is None:
            continue
        condition = getattr(entry, "condition", None)
        if not condition:
            out[item] = True
            continue
        if context is None:
            context = client_utils._menu_context(data)
        out[item] = bool(_ayu_hooks.evaluate(condition, context))
    return out


def _tl(name, *keys):
    def handler(space, data):
        if space.state["plugin"] is None:
            return '{"action": "keep"}'
        import _ayu_tl
        return getattr(_ayu_tl, name)(*(data.get(key) for key in keys))
    return handler


def _send(space, data):
    import base_plugin
    import client_utils
    state = space.state
    plugin = state["plugin"]
    if plugin is None:
        return {"cancel": False, "data": data}
    params = client_utils._send_params(data)
    before = client_utils._send_state(params)
    for callback in list(state["send_hooks"]):
        verdict = _ayu.guard(callback, params)
        if verdict == "cancel":
            return {"cancel": True}
        if verdict is not None and hasattr(verdict, "peer"):
            params = verdict
    if "on_send_message_hook" in state["hooks"]:
        result = _ayu.guard(plugin.on_send_message_hook, _ayu.state["account"], params)
        strategy = getattr(result, "strategy", None)
        strategy = getattr(strategy, "value", strategy)
        if strategy == base_plugin.HookStrategy.CANCEL.value:
            return {"cancel": True}
        if strategy in (base_plugin.HookStrategy.MODIFY.value, base_plugin.HookStrategy.MODIFY_FINAL.value):
            params = getattr(result, "params", None) or params
    out = dict(data)
    after = client_utils._send_state(params)
    for key, value in after.items():
        if before.get(key) != value:
            out[key] = value
    if after.get("text") != before.get("text") and after.get("entities") == before.get("entities"):
        out["entities"] = client_utils._fit_entities(before.get("entities"), after.get("text")) if before.get("entities") else after.get("entities") or []
    return {"cancel": False, "data": out}


def _settings_list(space, path, fresh=True):
    plugin = space.state["plugin"]
    if plugin is None:
        return []
    key = tuple(int(index) for index in path)
    cache = space.state["settings_cache"]
    if not fresh and key in cache:
        return cache[key]
    if not key:
        items = plugin.create_settings() or []
    else:
        parent = _settings_list(space, key[:-1], False)
        maker = getattr(parent[key[-1]], "create_sub_fragment", None) if 0 <= key[-1] < len(parent) else None
        items = maker() if maker is not None else []
    cache[key] = list(items or [])
    return cache[key]


def _custom(entry, item):
    import _ayu_ui
    view = item.build() if _ayu_ui.supported() and hasattr(item, "build") else None
    if view is None:
        return None
    host = _ayu_ui.Inline(view)
    entry["surface"] = host.identifier
    entry["view"] = host.tree
    return host


_FIELDS = {"key": str, "text": str, "subtext": str, "hint": str, "default": None, "items": lambda value: [str(item) for item in value], "accent": bool, "red": bool, "multiline": bool, "max_length": int, "mask": str}
_DEFAULTS = {"switch": bool, "selector": lambda value: int(value or 0), "input": str, "edit_text": str}


def _describe(item, index):
    kind = getattr(item, "type", None) or type(item).__name__.lower()
    entry = {"index": index, "type": str(kind)}
    for field, convert in _FIELDS.items():
        value = getattr(item, field, None)
        if value is not None:
            value = _ayu.plain(value)
            convert = convert or _DEFAULTS.get(entry["type"])
            entry[field] = _ayu.guard(convert, value) if convert is not None else value
    icon = getattr(item, "icon", None)
    if icon is not None and _ayu.host().get("views"):
        import _ayu_ui
        described = {"icon": icon} if isinstance(icon, str) else _ayu_ui.image_out(icon)
        if described:
            entry["icon"] = described
    for field, name in (("create_sub_fragment", "sub"), ("on_click", "clickable"), ("on_long_click", "holdable")):
        if getattr(item, field, None) is not None:
            entry[name] = True
    key = getattr(item, "key", None)
    if key:
        entry["value"] = _ayu.plain(_ayu.setting(key, getattr(item, "default", None)))
    return entry


def _settings(space, data):
    path = data.get("path") or []
    state = space.state
    key = tuple(int(index) for index in path)
    items = _ayu.guard(_settings_list, space, path) or []
    for host in state["settings_views"].pop(key, []):
        host.release()
    hosts = []
    out = []
    for index, item in enumerate(items):
        entry = _describe(item, index)
        if entry["type"] == "custom":
            host = _ayu.guard(_custom, entry, item)
            if host is not None:
                hosts.append(host)
            elif getattr(item, "view", None) is not None:
                entry["clickable"] = True
        out.append(entry)
    state["settings_views"][key] = hosts
    if not path:
        for identifier, action in state["actions"]:
            out.append({"index": -1, "type": "action", "id": identifier, "text": str(action.text), "subtext": getattr(action, "subtext", None)})
    return out


def _settings_closed(space, data):
    gone = {int(item) for item in data.get("surfaces") or ()}
    views = space.state["settings_views"]
    for key, hosts in list(views.items()):
        for host in hosts:
            if host.identifier in gone:
                _ayu.guard(host.release)
        left = [host for host in hosts if host.identifier not in gone]
        if left:
            views[key] = left
        else:
            views.pop(key)


def _setting_item(space, key):
    lists = list(reversed(list(space.state["settings_cache"].values()))) or [_settings_list(space, [])]
    for items in lists:
        for item in items:
            if getattr(item, "key", None) == key:
                return item
    pending = [(items, 0) for items in lists]
    while pending:
        items, depth = pending.pop(0)
        for item in items:
            if getattr(item, "key", None) == key:
                return item
            maker = getattr(item, "create_sub_fragment", None)
            if maker is not None and depth < 6:
                pending.append((_ayu.guard(maker) or [], depth + 1))
    return None


def _setting_changed(space, data):
    key = data.get("key")
    value = data.get("value")
    item = _ayu.guard(_setting_item, space, key)
    _ayu.set_setting(key, value)
    handler = getattr(item, "on_change", None)
    if handler is not None:
        _ayu.guard(handler, value)


def _setting_clicked(space, data):
    path = data.get("path") or []
    held = bool(data.get("held"))
    if not path:
        return
    items = _settings_list(space, path[:-1], False)
    index = int(path[-1])
    if not 0 <= index < len(items):
        return
    item = items[index]
    handler = getattr(item, "on_long_click" if held else "on_click", None)
    if handler is not None:
        import _ayu_java
        _ayu.guard(handler, *_ayu_java._fit(handler, (_ayu_java.phantom("android.view.View")(),)))
    elif getattr(item, "type", None) == "custom" and not held and getattr(item, "view", None) is not None:
        from ui.alert import AlertDialogBuilder
        AlertDialogBuilder().set_title(item.text).set_view(item.view).show()


def _action(space, data):
    for identifier, action in list(space.state["actions"]):
        if identifier == data.get("id"):
            import client_utils
            context = client_utils._menu_context({"dialogId": _ayu.call_quiet("messages.currentDialog") or 0})
            _ayu.guard(action.on_click, context)
            return


def _file(space, data):
    import file_utils
    from _ayu_java import phantom
    message = None
    if data.get("messageId"):
        import _ayu_tg
        message = _ayu_tg.MessageObject(data)
    path = str(data.get("path") or "")
    launch = phantom("org.telegram.ui.LaunchActivity")
    return file_utils.opened(data.get("key"), data.get("place"), str(data.get("name") or os.path.basename(path)), path, message, launch.instance, launch.getLastFragment())


def _intent(space, data):
    import intents
    return intents.receive(str(data.get("url") or ""), bool(data.get("external")), str(data.get("stage") or "before"))


def _audio(space, payload):
    media = sys.modules.get("_ayu_media")
    if media is not None:
        media.handle(space, payload)


def _player(space, payload):
    player = sys.modules.get("_ayu_player")
    if player is not None:
        player.handle(payload)


def _motion(space, payload):
    rest = sys.modules.get("_ayu_rest")
    if rest is not None:
        rest.moved(space, payload["name"], payload["values"])


_HANDLERS = {
    "event": ("main", _event, 0),
    "view": ("main", _view, 0),
    "query": ("main", _query, 0),
    "bridge": ("web", _query, 0),
    "menu": ("main", _menu, 0),
    "screen": ("main", _screen, 0),
    "visible": ("hooks", _visible, 2),
    "send": ("main", _send, 0),
    "request": ("hooks", _tl("dispatch_request", "name", "data"), 4),
    "response": ("hooks", _tl("dispatch_response", "name", "data", "code", "text"), 4),
    "updates": ("hooks", _tl("dispatch_updates", "data"), 4),
    "settings": ("main", _settings, 0),
    "settingsClosed": ("main", _settings_closed, 0),
    "settingChanged": ("main", _setting_changed, 0),
    "settingClicked": ("main", _setting_clicked, 0),
    "action": ("main", _action, 0),
    "file": ("main", _file, 0),
    "link": ("main", _intent, 0),
    "audio": ("main", _audio, 0),
    "motion": ("main", _motion, 0),
    "player": ("main", _player, 0)
}


def _perform(space, event, payload, token, deadline):
    value = None
    try:
        if deadline is None or time.monotonic() < deadline:
            value = _HANDLERS[event][1](space, _ayu.from_json(payload) or {})
    except Exception as error:
        _ayu.report(error, event)
    finally:
        if isinstance(value, _ayu.Later):
            value.bind(lambda result: _reply(token, [result]))
        else:
            _reply(token, value)


_perform.dropped = lambda space, event, payload, token, deadline: _reply(token, None)


def dispatch(plugin, event, payload, token):
    if event == "load":
        with _guard:
            space = _ayu.Space(plugin)
            space.package = None
            space.site = None
            _ayu.spaces[plugin] = space
            _expected.add(plugin)
            waiting = _ready.get(plugin)
            if waiting is None or waiting.is_set():
                _ready[plugin] = threading.Event()
        space.worker("load").post(_load, (space, payload, token))
        return
    if event == "expect":
        with _guard:
            for name in _ayu.from_json(payload) or ():
                _expected.add(name)
                _ready.setdefault(name, threading.Event())
        return
    if event == "inspect":
        _ayu.system.worker("inspect").post(_inspect, (payload, token))
        return
    if event == "refresh":
        _ayu.system.worker().post(_ayu.refresh)
        return
    if event == "theme":
        _ayu.theme_changed()
        import _ayu_client
        _ayu.system.worker().post(_ayu_client.themed)
        return
    space = _ayu.spaces.get(plugin)
    if space is None:
        _reply(token, None)
    elif event == "unload":
        _ayu.system.worker("unload:" + plugin).post(_unload, (space, token))
    elif event == "resolve":
        _ayu.resolve(space, token, payload)
    else:
        worker, handler, limit = _HANDLERS[event]
        space.worker(worker).post(_perform, (space, event, payload, token, time.monotonic() + limit if limit else None))
