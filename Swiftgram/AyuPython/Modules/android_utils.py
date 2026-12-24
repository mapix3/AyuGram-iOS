import _ayu
import _ayu_java
from _ayu_java import Proxy


class _Listener(Proxy):
    _result = None

    def __init__(self, fn=None, *args, **kwargs):
        self.fn = fn

    def _call(self, *args):
        value = _ayu.guard(self.fn, *_ayu_java._fit(self.fn, args)) if self.fn is not None else None
        return value

    def __call__(self, *args):
        return self._call(*args)


class OnClickListener(_Listener):
    def onClick(self, view=None, *args):
        self._call(view, *args)


class OnLongClickListener(_Listener):
    def onLongClick(self, view=None):
        value = self._call(view)
        return True if value is None else bool(value)


class OnTouchListener(_Listener):
    def onTouch(self, view=None, event=None):
        return bool(self._call(view, event))


class OnKeyListener(_Listener):
    def onKey(self, view=None, code=0, event=None):
        return bool(self._call(view, code, event))


class OnCheckedChangeListener(_Listener):
    def onCheckedChanged(self, view=None, checked=False):
        self._call(view, checked)


class OnSeekBarChangeListener(Proxy):
    def __init__(self, on_progress=None, on_start=None, on_stop=None, **kwargs):
        self.on_progress = on_progress or kwargs.get("on_progress_changed") or kwargs.get("fn")
        self.on_start = on_start or kwargs.get("on_start_tracking")
        self.on_stop = on_stop or kwargs.get("on_stop_tracking")

    def onProgressChanged(self, bar=None, progress=0, user=False):
        if self.on_progress is not None:
            _ayu.guard(self.on_progress, *_ayu_java._fit(self.on_progress, (bar, progress, user)))

    def onStartTrackingTouch(self, bar=None):
        if self.on_start is not None:
            _ayu.guard(self.on_start, *_ayu_java._fit(self.on_start, (bar,)))

    def onStopTrackingTouch(self, bar=None):
        if self.on_stop is not None:
            _ayu.guard(self.on_stop, *_ayu_java._fit(self.on_stop, (bar,)))


class R(_Listener):
    def run(self):
        self._call()

    def __call__(self, *args):
        self.run()


_Runnable = R


def run_on_ui_thread(func, delay=0):
    _ayu_java.phantom("org.telegram.messenger.AndroidUtilities").runOnUIThread(func, int(delay or 0))


def log(data):
    if isinstance(data, (dict, list, tuple)):
        _ayu.log("info", repr(data))
        return
    _ayu.log("info", data)


def copy_to_clipboard(text):
    from ui.bulletin import BulletinHelper
    _ayu.call_quiet("system.clipboardSet", "" if text is None else str(text))
    BulletinHelper.show_copied_to_clipboard()
    return True


def _void_callback(fn):
    def callback(*args):
        _ayu.guard(fn)
    return callback


def dp(value):
    return _ayu_java.phantom("org.telegram.messenger.AndroidUtilities").dp(value)


def get_string(*args):
    return _ayu_java.phantom("org.telegram.messenger.LocaleController").getString(*args)
