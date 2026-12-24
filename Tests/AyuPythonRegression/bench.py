import base64
import bisect
import ctypes
import itertools
import json
import os
import pathlib
import queue
import shutil
import sys
import tempfile
import threading
import time
import types

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODULES = pathlib.Path(os.environ.get("AYU_PYTHON_MODULES") or ROOT / "Swiftgram" / "AyuPython" / "Modules")
SCHEMA = ROOT / "submodules" / "TelegramApi" / "swift_scheme.tl"
OPEN = open
QUIET = {"sdk.host", "tl.hooks", "tl.invoke", "ui.theme", "kv.get", "kv.keys", "chat.current", "messages.currentDialog", "tg.peer", "tg.message", "kv.set", "kv.remove", "events.subscribe"}


def plain(value):
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(value).decode()
    raise TypeError(type(value).__name__)


def user(identifier, **extra):
    return dict({"_": "user", "id": identifier, "access_hash": 7700000 + identifier, "first_name": "User" + str(identifier), "username": "u" + str(identifier)}, **extra)


def channel(identifier, **extra):
    return dict({"_": "channel", "id": identifier, "access_hash": 8800000 + identifier, "title": "Chan" + str(identifier), "photo": {"_": "chatPhotoEmpty"}, "date": 1}, **extra)


def peer(dialog):
    return {"_": "peerUser", "user_id": dialog} if dialog > 0 else {"_": "peerChannel", "channel_id": -dialog}


def message(identifier, text, dialog=555, **extra):
    return dict({"_": "message", "id": identifier, "peer_id": peer(dialog), "from_id": peer(dialog if dialog > 0 else 555), "date": 1700000000 + identifier, "message": text}, **extra)


class Failure(Exception):
    pass


class Bench:
    last = None

    def __init__(self, folder=None, server=None, messages=None, peers=None, handlers=None, actions=None, host=None, latency=0.02, verbose=False, tl=True):
        self.folder = pathlib.Path(folder or tempfile.mkdtemp(prefix="ayu-bench-"))
        self.server = server or {}
        self.messages = messages or {}
        self.peers = peers or {}
        self.latency = latency
        self.verbose = verbose
        self.output = sys.stdout
        self.logs = []
        self.calls = []
        self.invoked = []
        self.turns = []
        self.turn = itertools.count()
        self.pending = []
        self.stores = {}
        self.hooks = {}
        self.stage = None
        self.replies = {}
        self.condition = threading.Condition()
        self.gateway = queue.Queue()
        self.tokens = 0
        self.host = dict({"language": "en", "me": 1001, "tl": tl, "views": tl, "bulletin": tl, "fileHooks": tl, "links": tl, "screens": tl, "rows": tl, "screen": [390, 844], "version": "11.0", "build": "300", "layer": 236}, **(host or {}))
        self.handlers = {
            "sdk.host": lambda plugin: self.host,
            "kv.get": lambda plugin, key: self.store(plugin).get(key),
            "kv.set": lambda plugin, key, value: self.store(plugin).__setitem__(key, value),
            "kv.remove": lambda plugin, key: self.store(plugin).pop(key, None) and None,
            "kv.keys": lambda plugin, prefix="": [key for key in self.store(plugin) if key.startswith(prefix or "")],
            "tl.hooks": lambda plugin, hooks: self.hooks.__setitem__(plugin, hooks),
            "tg.peer": lambda plugin, identifier: self.peer(int(identifier)),
            "tg.message": lambda plugin, dialog, identifier: self.messages.get((int(dialog), int(identifier))),
            "ui.theme": lambda plugin: {"dark": True, "text": 0xffffffff, "background": 0xff000000, "accent": 0xff3e88f7},
            "messages.currentDialog": lambda plugin: 555,
            "chat.current": lambda plugin: self.stage or {"kind": "chat", "dialogId": "555"},
            "ui.watch": lambda plugin, options=None: self.stage
        }
        self.actions = {"tl.invoke": self.invoke, "tl.process": lambda plugin, data: True}
        for table, extra in ((self.handlers, handlers), (self.actions, actions)):
            for name, action in (extra or {}).items():
                table[name] = action
        Bench.last = self
        self.boot()

    def store(self, plugin):
        return self.stores.setdefault(plugin, {})

    def peer(self, identifier):
        found = self.peers.get(identifier)
        if found is not None:
            return found
        return user(identifier, **({"self": True} if identifier == 1001 else {})) if identifier > 0 else channel(-identifier)

    def invoke(self, plugin, method, data, options):
        request = self.codec.decode_request(data)
        turn = getattr(threading.current_thread(), "_ayu_turn", None)
        with self.condition:
            turn = next(self.turn) if turn is None else turn
            place = bisect.bisect(self.turns, turn)
            self.turns.insert(place, turn)
            self.invoked.insert(place, request)
            self.condition.notify_all()
        action = self.server.get(method)
        if action is None:
            return {"code": 400, "text": "NOT_MOCKED"}
        value = action(request)
        if isinstance(value, tuple):
            return {"code": value[0], "text": value[1]}
        return {"data": base64.b64encode(self.codec.encode_result(method, value)).decode()}

    def boot(self):
        native = types.ModuleType("_ayu_native")
        native.call = self._call
        native.post = self._post
        native.reply = self._reply
        native.log = self._log
        native.interrupt = lambda ident: ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(ident), ctypes.py_object(SystemExit))
        sys.modules["_ayu_native"] = native
        sys.path.insert(0, str(MODULES))
        import _ayu_codec
        import _ayu_host
        self.codec = _ayu_codec
        self.python = _ayu_host
        self.plugins = self.folder / "plugins"
        config = {"schema": str(SCHEMA)}
        for name in ("plugins", "storage", "application", "temporary", "cache"):
            config[name] = str(self.folder / name)
        self.started = time.perf_counter()
        _ayu_host.boot(json.dumps(config))
        self.started = time.perf_counter() - self.started
        thread = threading.Thread(target=self._pump, name="gateway", daemon=True)
        thread.start()

    def _pump(self):
        while True:
            entry = self.gateway.get()
            if entry is None:
                return
            self.python.dispatch(*entry)

    def print(self, *values):
        self.output.write(" ".join(str(value) for value in values) + "\n")
        self.output.flush()

    def _call(self, plugin, method, raw):
        args = json.loads(raw)
        self._note(plugin, method, args)
        action = self.handlers.get(method)
        if action is None:
            return '{"value": null}'
        try:
            return json.dumps({"value": action(plugin, *args)}, default=plain)
        except Failure as error:
            return json.dumps({"error": str(error)})

    def _note(self, plugin, method, args):
        with self.condition:
            self.calls.append((plugin, method, args))
            self.condition.notify_all()
        if self.verbose and method not in QUIET:
            self.print("NATIVE", plugin, method, json.dumps(args, ensure_ascii=False)[:1200])

    def _post(self, plugin, method, raw, token):
        args = json.loads(raw)
        self._note(plugin, method, args)
        action = self.actions.get(method)
        if action is None:
            with self.condition:
                self.pending.append((plugin, method, args, token))
                self.condition.notify_all()
            return

        def answer():
            try:
                self.resolve(plugin, token, action(plugin, *args))
            except Failure as error:
                self.gateway.put((plugin, "resolve", json.dumps({"error": str(error)}), token))
        timer = threading.Timer(self.latency, answer)
        timer.daemon = True
        timer._ayu_space = sys.modules["_ayu"].system
        timer._ayu_turn = next(self.turn)
        timer.start()

    def resolve(self, plugin, token, value):
        self.gateway.put((plugin, "resolve", json.dumps({"value": value}, default=plain), token))

    def _reply(self, token, raw):
        with self.condition:
            self.replies[token] = raw
            self.condition.notify_all()

    def _log(self, plugin, level, text):
        with self.condition:
            self.logs.append((plugin, level, text))
            self.condition.notify_all()
        if self.verbose and level != "debug":
            self.print("[" + level + "]", plugin, text)

    def tell(self, plugin, event, data=None):
        self.gateway.put((plugin, event, json.dumps(data), ""))

    def ask(self, plugin, event, data=None, seconds=10.0):
        with self.condition:
            self.tokens += 1
            token = "t" + str(self.tokens)
        self.gateway.put((plugin, event, json.dumps(data), token))
        with self.condition:
            if not self.condition.wait_for(lambda: token in self.replies, seconds):
                raise TimeoutError(event + " was not answered in " + str(seconds) + " s")
            return json.loads(self.replies.pop(token) or "null")

    def wait(self, check, seconds=5.0, what=""):
        end = time.monotonic() + seconds
        with self.condition:
            while not (found := check()) and time.monotonic() < end:
                self.condition.wait(0.05)
        if not found:
            raise TimeoutError("timed out waiting for " + (what or "a condition"))
        return found

    def settle(self, seconds=0.15):
        time.sleep(seconds)

    def write(self, plugin, source, files=None):
        root = self.plugins / plugin
        root.mkdir(parents=True, exist_ok=True)
        (root / "main.py").write_text(source, encoding="utf-8")
        for name, data in (files or {}).items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return root

    def load(self, source, plugin="test", name="Test", files=None, seconds=20.0, **meta):
        if isinstance(source, pathlib.Path):
            with OPEN(source, encoding="utf-8") as stream:
                source = stream.read()
        root = self.write(plugin, source, files)
        return self.ask(plugin, "load", {"meta": dict({"id": plugin, "name": name}, **meta), "root": str(root), "path": str(root / "main.py")}, seconds)

    def unload(self, plugin="test"):
        return self.ask(plugin, "unload")

    def send(self, plugin="test", **data):
        return self.ask(plugin, "send", dict({"text": "", "dialogId": 555, "entities": []}, **data))

    def request(self, method, plugin="test", **fields):
        data = self.codec.encode_request(dict({"_": method}, **fields))
        reply = self.ask(plugin, "request", {"name": method, "data": base64.b64encode(data).decode()})
        if reply["action"] == "replace":
            reply["request"] = self.codec.decode_request(reply["data"])
        elif reply["action"] == "answer":
            reply["response"] = self.codec.decode_result(method, reply["data"])
        return reply

    def response(self, method, value, plugin="test", code=0, text=""):
        data = base64.b64encode(self.codec.encode_result(method, value)).decode() if value is not None else ""
        reply = self.ask(plugin, "response", {"name": method, "data": data, "code": code, "text": text})
        if reply["action"] == "replace":
            reply["response"] = self.codec.decode_result(method, reply["data"])
        return reply

    def updates(self, updates, plugin="test", container=None, **extra):
        value = container or dict({"_": "updates", "updates": updates, "users": [user(555)], "chats": [], "date": 1700000001, "seq": 0}, **extra)
        reply = self.ask(plugin, "updates", {"data": base64.b64encode(self.codec.encode(value)).decode()})
        if reply.get("data"):
            reply["updates"] = self.codec.decode(reply["data"])
        return reply

    def settings(self, plugin="test", path=()):
        return self.ask(plugin, "settings", {"path": list(path)})

    def seen(self, method, plugin=None):
        return [args for owner, name, args in list(self.calls) if name == method and (plugin is None or owner == plugin)]

    def menu(self, index=0, plugin="test", **data):
        items = self.seen("menu.addItem", plugin)
        self.tell(plugin, "menu", dict({"item": items[index][0]["hookName"], "dialogId": 555}, **data))

    def view(self, surface, view, name, data=None, plugin="test"):
        self.tell(plugin, "view", {"surface": surface, "view": view, "name": name, "data": data or {}})

    def presented(self, plugin=None):
        return [args[0] for args in self.seen("ui.present", plugin)]

    def mounted(self, plugin=None):
        return [args[0] for args in self.seen("ui.mount", plugin)]

    def screen(self, state, token=1, kind="chat", dialog=555, plugin="test", **data):
        value = dict({"screen": token, "kind": kind, "dialogId": str(dialog), "threadId": "0", "size": [390.0, 844.0], "area": [390.0, 798.0], "status": 47.0, "bar": 91.0, "covered": 34.0, "keyboard": 0.0}, **({"panel": 747.0} if kind == "chat" else {}))
        value.update(data)
        self.stage = value if state in ("shown", "moved") else None
        self.tell(plugin, "screen", dict(value, state=state) if state != "gone" else {"screen": token, "state": "gone"})

    def errors(self, plugin=None):
        return [text for owner, level, text in list(self.logs) if level == "error" and (plugin is None or owner == plugin)]

    def clean(self):
        shutil.rmtree(self.folder, ignore_errors=True)
