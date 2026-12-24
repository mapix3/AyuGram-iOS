import contextlib
import threading

import _ayu
from extera_utils.get_caller import ELYX_PLUGIN_NAMESPACE, get_plugin_id

PluginScope = _ayu.Scope


class ManagedCallback:
    def __init__(self, fn, scope=None, once=False, allow_stopped=False, cleanup_task=False):
        self.fn = fn
        self.scope = scope if scope is not None else capture_scope(fn)
        self.once = once
        self.allow_stopped = allow_stopped
        self.cleanup_task = cleanup_task
        self.space = _ayu.owned(getattr(self.scope, "plugin_id", None)) or _ayu.current()
        self._lock = threading.Lock()
        self._cancel = None
        self._cancelled = False
        self.__name__ = getattr(fn, "__name__", "callback")
        if self.scope is not None and not cleanup_task:
            self.scope.callbacks.add(self)

    @property
    def cancelled(self):
        if self._cancelled:
            return True
        return self.scope is not None and self.scope.stop_event.is_set() and not self.allow_stopped and not self.cleanup_task

    def set_cancel(self, cancel):
        with self._lock:
            late = self._cancelled
            if not late:
                self._cancel = cancel
        if late:
            _ayu.guard(_ayu.dispose, cancel)

    def cancel(self):
        with self._lock:
            if self._cancelled:
                return
            self._cancelled = True
            cancel, self._cancel = self._cancel, None
        _ayu.guard(_ayu.dispose, cancel)

    def __call__(self, *args, **kwargs):
        if self.cancelled:
            return None
        if self.once:
            with self._lock:
                if self._cancelled:
                    return None
                self._cancelled = True
                self._cancel = None
        with _ayu.using(self.space):
            return self.fn(*args, **kwargs)


def begin(plugin_id):
    space = _ayu.owned(plugin_id)
    if space is not None and space is _ayu.current() and space.scope.closed and not space.closed:
        space.scope = PluginScope(space.id)


def stop(plugin_id):
    space = _ayu.owned(plugin_id)
    if space is not None and space is _ayu.current():
        space.scope.close()


def stop_all():
    stop(None)


def capture_scope(fn=None):
    if isinstance(fn, ManagedCallback):
        return fn.scope
    space = _ayu.owned(get_plugin_id(fn))
    return space.scope if space is not None else _ayu.current().scope


def bind(fn, *, once=False):
    if fn is None or isinstance(fn, ManagedCallback):
        return fn
    return ManagedCallback(fn, once=once)


@contextlib.contextmanager
def plugin_context(plugin_id):
    space = _ayu.owned(plugin_id)
    with _ayu.using(space if space is not None else _ayu.current()):
        yield


@contextlib.contextmanager
def cleanup_context(scope=None):
    space = _ayu.owned(getattr(scope, "plugin_id", None))
    with _ayu.using(space if space is not None else _ayu.current()):
        yield


def bind_task(fn, *, once=False, scope=None):
    if fn is None or isinstance(fn, ManagedCallback):
        return fn
    return ManagedCallback(fn, scope, once)


def bind_request(fn):
    return bind_task(fn, once=True)
