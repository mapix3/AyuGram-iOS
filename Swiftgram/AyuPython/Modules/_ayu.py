import _thread
import builtins
import heapq
import io
import itertools
import json
import os
import sys
import threading
import time
import weakref

import _ayu_native

_order = itertools.count(1)
_local = threading.local()
_shared = {"language": "en", "account": 0, "me": 0}
_info = [None]
_theme = [None, 0.0]
_MISSING = object()
_STACK = 8 * 1024 * 1024
_BACKGROUND = ("tl.", "tg.", "messages.", "audio.", "speech.")
spaces = {}
closers = []
resetters = []


def _drop(entry):
    dropped = getattr(entry[2], "dropped", None)
    if dropped is not None:
        guard(dropped, *entry[3])


class Worker:
    def __init__(self, space, name):
        self.space = space
        self.name = name
        self.tasks = []
        self.condition = threading.Condition(threading.Lock())
        self.thread = None
        self.busy = 0.0
        self.closed = False

    def post(self, fn, args=(), delay=0.0):
        entry = [time.monotonic() + max(0.0, delay), next(_order), fn, args]
        with self.condition:
            closed = self.closed
            if not closed:
                heapq.heappush(self.tasks, entry)
                if self.thread is None:
                    self.thread = threading.Thread(target=self._run, name=(self.space.id or "plugins") + ":" + self.name, daemon=True)
                    self.thread._ayu_space = self.space
                    self.thread._ayu_worker = self
                    self.thread.start()
                else:
                    self.condition.notify()
        if closed:
            _drop(entry)
        return entry

    def discard(self, matches):
        with self.condition:
            for entry in self.tasks:
                if entry[2] is not None and matches(entry):
                    entry[2] = None

    def current(self):
        return getattr(_local, "worker", None) is self

    def close(self):
        with self.condition:
            self.closed = True
            left = list(self.tasks)
            self.tasks.clear()
            self.condition.notify()
        for entry in left:
            _drop(entry)

    def _next(self):
        with self.condition:
            while True:
                if self.closed:
                    return None
                if not self.tasks:
                    self.condition.wait()
                    continue
                if self.tasks[0][2] is None:
                    heapq.heappop(self.tasks)
                    continue
                left = self.tasks[0][0] - time.monotonic()
                if left > 0:
                    self.condition.wait(left)
                    continue
                return heapq.heappop(self.tasks)

    def _run(self):
        _local.worker = self
        while True:
            entry = self._next()
            if entry is None:
                return
            self.busy = time.monotonic()
            try:
                entry[2](*entry[3])
            except SystemExit:
                if self.closed or self.space.closed:
                    return
            except BaseException as error:
                report(error, self.name)
            finally:
                self.busy = 0.0
                entry = None


def blank():
    return {
        "plugin": None,
        "plugin_class": None,
        "module": None,
        "meta": {},
        "elyx": None,
        "hooks": {},
        "menu": {},
        "actions": [],
        "loaded": False,
        "source": "",
        "tl_hooks": [],
        "tl_observers": [],
        "tl_method_hooks": {},
        "tl_container_hooks": [],
        "send_hooks": [],
        "event_hooks": {},
        "file_hooks": {},
        "intent_hooks": {},
        "link_hooks": [],
        "unsupported": [],
        "forged": [],
        "settings_cache": {},
        "settings_views": {},
        "bridges": {},
        "live": None,
        "window": None,
        "notifications": set(),
        "player": None,
    }


_ENDINGS = ("cancel", "unhook", "unregister", "close", "release", "dispose", "shutdown", "stop", "interrupt", "run")


def dispose(value):
    if value is None:
        return
    if isinstance(value, (list, tuple, set)):
        for item in value:
            guard(dispose, item)
        return
    if hasattr(value, "__code__") or hasattr(value, "__func__") or hasattr(value, "func"):
        value()
        return
    for name in _ENDINGS:
        if any(name in cls.__dict__ for cls in type(value).__mro__) and not (name == "run" and isinstance(value, threading.Thread)):
            getattr(value, name)()
            return
    if callable(value) and not isinstance(value, type):
        value()


class Scope:
    def __init__(self, plugin_id=""):
        self.plugin_id = plugin_id
        self.stop_event = threading.Event()
        self.lock = threading.RLock()
        self.cleanups = []
        self.callbacks = weakref.WeakSet()
        self.closed = False

    def register_cleanup(self, cleanup):
        with self.lock:
            late = self.closed
            if not late and cleanup is not None:
                self.cleanups.append(cleanup)
        if late:
            guard(dispose, cleanup)
        return cleanup

    def close(self):
        self.stop_event.set()
        with self.lock:
            self.closed = True
            cleanups = self.cleanups[::-1]
            self.cleanups.clear()
            callbacks = list(self.callbacks)
        for cleanup in cleanups:
            guard(dispose, cleanup)
        for callback in callbacks:
            guard(callback.cancel)


class Space:
    def __init__(self, identifier):
        self.id = identifier
        self.scope = Scope(identifier)
        self.state = blank()
        self.workers = {}
        self.callbacks = {}
        self.threads = weakref.WeakSet()
        self.loops = weakref.WeakSet()
        self.lock = threading.RLock()
        self.closed = False

    def worker(self, name="main"):
        found = self.workers.get(name)
        if found is None:
            with self.lock:
                found = self.workers.get(name)
                if found is None:
                    found = Worker(self, name)
                    if self.closed:
                        found.closed = True
                    self.workers[name] = found
        return found

    def close(self, grace=0.0):
        self.closed = True
        self.scope.stop_event.set()
        with self.lock:
            workers = list(self.workers.values())
            threads = [thread for thread in self.threads if thread.is_alive()]
        for worker in workers:
            worker.close()
        self.callbacks.clear()
        for closer in list(closers):
            guard(closer, self)
        mine = _thread.get_ident()
        busy = lambda thread: thread.ident not in (None, mine) and thread.is_alive() and (getattr(thread, "_ayu_worker", None) is None or thread._ayu_worker.busy)
        limit = time.monotonic() + grace
        while any(map(busy, threads)) and time.monotonic() < limit:
            time.sleep(0.005)
        for thread in filter(busy, threads):
            _ayu_native.interrupt(thread.ident)


system = Space("")


def current():
    space = getattr(_local, "space", None)
    if space is not None:
        return space
    frame = sys._getframe(1)
    while frame is not None:
        found = spaces.get(frame.f_globals.get("__ayu_space__"))
        if found is not None:
            return found
        frame = frame.f_back
    return system


class using:
    def __init__(self, space):
        self.space = space

    def __enter__(self):
        self.before = getattr(_local, "space", None)
        _local.space = self.space
        return self.space

    def __exit__(self, *args):
        _local.space = self.before
        return False


class _State:
    __slots__ = ()

    def __getitem__(self, key):
        value = _shared.get(key, _MISSING)
        return current().state[key] if value is _MISSING else value

    def __setitem__(self, key, value):
        if key in _shared:
            _shared[key] = value
        else:
            current().state[key] = value

    def __contains__(self, key):
        return key in _shared or key in current().state

    def get(self, key, default=None):
        value = _shared.get(key, _MISSING)
        return current().state.get(key, default) if value is _MISSING else value

    def pop(self, key, *default):
        return current().state.pop(key, *default)

    def setdefault(self, key, default=None):
        return current().state.setdefault(key, default)


state = _State()


def plain(value):
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value) if value - value == 0 else None
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in dict.items(value)}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [plain(item) for item in value]
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    return str(value)


def clean(text):
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def to_json(value):
    return clean(json.dumps(plain(value), ensure_ascii=False, separators=(",", ":")))


def from_json(text):
    if text is None or text == "":
        return None
    return json.loads(text)


def clock():
    return time.time()


def now():
    return int(time.time())


def refresh():
    _info[0] = None
    _theme[0] = None
    found = host()
    me = int(found.get("me") or 0)
    if me != _shared["me"]:
        for resetter in list(resetters):
            guard(resetter)
    _shared["language"] = str(found.get("language") or "en")
    _shared["me"] = me


def host():
    if _info[0] is None:
        found = call_quiet("sdk.host")
        _info[0] = found if isinstance(found, dict) else {}
    return _info[0]


def theme():
    if _theme[0] is None or time.monotonic() - _theme[1] > 30:
        found = call_quiet("ui.theme") if host().get("views") else None
        _theme[0] = found if isinstance(found, dict) else {}
        _theme[1] = time.monotonic()
    return _theme[0]


def theme_changed():
    _theme[0] = None


def unsupported(what):
    noted = current().state["unsupported"]
    if what in noted:
        return
    noted.append(what)
    log("warn", what + " has no iOS counterpart and is skipped")
    if host().get("tl"):
        call_quiet("py.unsupported", what)


def next_id(prefix):
    return prefix + str(next(_order))


def _value(raw):
    if raw is None or raw == "":
        return None
    data = json.loads(raw)
    if not isinstance(data, dict):
        return None
    if data.get("error"):
        raise RuntimeError(str(data["error"]))
    return data.get("value")


def owned(plugin_id=None):
    mine = current()
    if plugin_id in (None, "", mine.id):
        return mine
    return spaces.get(str(plugin_id))


def _alive():
    space = current()
    if space.closed:
        raise SystemExit("the plugin is stopped")
    return space


def call(method, *args):
    return _value(_ayu_native.call(_alive().id, method, to_json(list(args))))


def call_quiet(method, *args):
    try:
        return call(method, *args)
    except Exception as error:
        log("warn", method + ": " + str(error))
        return None


def call_async(method, args, callback=None):
    space = _alive()
    token = next_id("py")
    if callback is not None:
        space.callbacks[token] = (callback, "callbacks" if method.startswith(_BACKGROUND) else "main")
    _ayu_native.post(space.id, method, to_json(list(args)), token)
    return token


class Later:
    def __init__(self):
        self._lock = threading.Lock()
        self._ready = None
        self.done = False
        self.value = None

    def set(self, value):
        with self._lock:
            if self.done:
                return False
            self.done, self.value = True, value
            ready, self._ready = self._ready, None
        if ready is not None:
            ready(value)
        return True

    def bind(self, ready):
        with self._lock:
            if not self.done:
                self._ready = ready
                return
        ready(self.value)


def _answer(callback, raw):
    value = None
    failure = None
    try:
        value = _value(raw)
    except Exception as error:
        failure = str(error)
    guard(callback, value, failure)


def resolve(space, token, raw):
    entry = space.callbacks.pop(token, None)
    if entry is not None:
        space.worker(entry[1]).post(_answer, (entry[0], raw))


def log(level, text):
    try:
        _ayu_native.log(current().id, str(level), clean(str(text)[:4000]))
    except Exception:
        pass


def describe_error(error):
    text = str(error)
    lines = []
    trace = error.__traceback__
    while trace is not None:
        code = trace.tb_frame.f_code
        name = os.path.basename(code.co_filename)
        lines.append("  " + name + ", line " + str(trace.tb_lineno) + " in " + code.co_name)
        trace = trace.tb_next
    if len(lines) > 12:
        lines = lines[:2] + ["  ..."] + lines[-9:]
    out = type(error).__name__ + (": " + text if text else "")
    if lines:
        out = "Traceback:\n" + "\n".join(lines) + "\n" + out
    return out


def report(error, where=""):
    log("error", (where + ": " if where else "") + describe_error(error))


def guard(fn, *args, **kwargs):
    if fn is None:
        return None
    try:
        return fn(*args, **kwargs)
    except Exception as error:
        report(error, getattr(fn, "__name__", "callback"))
        return None


def later(fn, ms=0, *args):
    return current().worker().post(guard, (fn,) + args, float(ms or 0) / 1000.0)


def cancel(entry):
    if entry is not None:
        entry[2] = None


def spawn(fn, *args, name=None):
    thread = threading.Thread(target=guard, args=(fn,) + args, name=name, daemon=True)
    thread.start()
    return thread


_sleep = time.sleep


def sleep(seconds):
    space = getattr(_local, "space", None)
    if space is None or space is system or seconds <= 1:
        _sleep(seconds)
        return
    end = time.monotonic() + seconds
    while True:
        left = end - time.monotonic()
        if left <= 0:
            return
        _sleep(min(left, 1.0))
        if space.closed:
            raise SystemExit("the plugin is stopped")


def setting(key, default=None):
    value = call_quiet("kv.get", "s:" + str(key))
    return default if value is None else value


def set_setting(key, value):
    call_quiet("kv.set", "s:" + str(key), value)


def all_settings():
    out = {}
    for key in call_quiet("kv.keys", "s:") or []:
        out[key[2:]] = call_quiet("kv.get", key)
    return out


def run_event_hooks(name, *args):
    for callback in list(current().state["event_hooks"].get(name) or []):
        guard(callback, *args)


def tl_ready():
    if not host().get("tl"):
        return False
    import _ayu_tl
    return _ayu_tl.available()


class _Output(io.TextIOBase):
    encoding = "utf-8"
    errors = "replace"

    def __init__(self, level):
        self.level = level

    def writable(self):
        return True

    def write(self, text):
        text = str(text)
        pending = _local.__dict__.setdefault("output", {})
        buffer = pending.get(self.level, "") + text
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            if line.strip():
                log(self.level, line)
        if len(buffer) > 4000:
            log(self.level, buffer)
            buffer = ""
        pending[self.level] = buffer
        return len(text)

    def flush(self):
        pending = _local.__dict__.get("output") or {}
        buffer = pending.pop(self.level, "")
        if buffer.strip():
            log(self.level, buffer)


def _thread_failed(args):
    if args.exc_type is SystemExit or args.exc_value is None:
        return
    report(args.exc_value, args.thread.name if args.thread is not None else "thread")


def _failed(kind, value, trace):
    report(value.with_traceback(trace), "exception")


def _unraisable(args):
    if args.exc_value is not None and not isinstance(args.exc_value, SystemExit):
        report(args.exc_value, str(args.err_msg or "ignored"))


def _patch_threads():
    start = threading.Thread.start
    bootstrap = threading.Thread._bootstrap_inner
    launch = _thread.start_new_thread

    def patched_start(self):
        space = self.__dict__.get("_ayu_space")
        if space is None:
            space = current()
            self._ayu_space = space
        with space.lock:
            space.threads.add(self)
        return start(self)

    def patched_bootstrap(self):
        _local.space = self.__dict__.get("_ayu_space") or system
        return bootstrap(self)

    def patched_launch(function, args=(), kwargs=None):
        space = current()

        def entry():
            _local.space = space
            function(*args, **(kwargs or {}))
        return launch(entry, ())

    threading.Thread.start = patched_start
    threading.Thread._bootstrap_inner = patched_bootstrap
    _thread.start_new_thread = patched_launch
    threading.stack_size(_STACK)


def _leave(status=0):
    raise SystemExit(status)


def install():
    _patch_threads()
    time.sleep = sleep
    sys.stdout = _Output("info")
    sys.stderr = _Output("warn")
    sys.excepthook = _failed
    sys.unraisablehook = _unraisable
    threading.excepthook = _thread_failed
    builtins.exit = builtins.quit = sys.exit
    os._exit = _leave
    os.abort = _leave
