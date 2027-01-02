import threading
import types
import _ayu
import _ayu_java
from _ayu_java import JavaObject, JavaClass, JavaMethod, JavaConstructor, ArrayList, is_phantom, register, phantom, path_of, class_of

DEFAULT_PRIORITY = 50


class Unhook(JavaObject):
    _path = "de.robv.android.xposed.XC_MethodHook.Unhook"

    def __init__(self, chain=None, entry=None):
        self.chain = chain
        self.entry = entry

    def unhook(self):
        if self.chain is not None:
            self.chain.remove(self.entry)

    remove = unhook

    def getHookedMethod(self):
        return self.chain.member if self.chain is not None else None

    def getCallback(self):
        return self.entry.hook if self.entry is not None else None


class Param(JavaObject):
    _path = "de.robv.android.xposed.XC_MethodHook.MethodHookParam"

    def __init__(self, method=None, this=None, args=()):
        self.method = method
        self.thisObject = this
        self.args = ArrayList(args)
        self.returnEarly = False
        self._result = None
        self._throwable = None
        self._extras = {}

    def getResult(self):
        return self._result

    def setResult(self, value):
        self._result = value
        self._throwable = None
        self.returnEarly = True

    result = property(getResult, setResult)

    def getThrowable(self):
        return self._throwable

    def setThrowable(self, value):
        self._throwable = value
        self._result = None
        self.returnEarly = True

    throwable = property(getThrowable, setThrowable)

    def hasThrowable(self):
        return self._throwable is not None

    def getResultOrThrowable(self):
        if self._throwable is not None:
            raise self._throwable if isinstance(self._throwable, BaseException) else RuntimeError(str(self._throwable))
        return self._result

    def setObjectExtra(self, key, value):
        self._extras[str(key)] = value

    def getObjectExtra(self, key):
        return self._extras.get(str(key))

    def getExtra(self):
        return self._extras


class XC_MethodHook(JavaObject):
    _path = "de.robv.android.xposed.XC_MethodHook"
    MethodHookParam = Param
    Unhook = Unhook

    def __init__(self, priority=DEFAULT_PRIORITY, *args):
        self.priority = priority

    def beforeHookedMethod(self, param):
        pass

    def afterHookedMethod(self, param):
        pass


class XC_MethodReplacement(XC_MethodHook):
    _path = "de.robv.android.xposed.XC_MethodReplacement"

    def replaceHookedMethod(self, param):
        return None

    @staticmethod
    def returnConstant(*args):
        value = args[-1] if args else None

        class Constant(XC_MethodReplacement):
            def replaceHookedMethod(self, param):
                return value
        return Constant()


XC_MethodReplacement.DO_NOTHING = XC_MethodReplacement()


_EMPTY = ("XposedHook", "MethodHook", "MethodReplacement")


class _Entry:
    def __init__(self, hook, priority):
        self.space = _ayu.current()
        self.hook = hook
        self.priority = priority
        self.before = None
        self.after = None
        self.replace = None
        self._resolve(hook)

    def _own(self, hook, name):
        for cls in type(hook).__mro__:
            if name in cls.__dict__:
                empty = cls in (XC_MethodHook, JavaObject) or (cls.__module__ == "base_plugin" and cls.__name__ in _EMPTY)
                return None if empty else getattr(hook, name)
        return None

    def _resolve(self, hook):
        for name in ("replace_hooked_method", "replaceHookedMethod"):
            self.replace = self.replace or self._own(hook, name)
        if isinstance(hook, XC_MethodReplacement) and self.replace is None:
            self.replace = hook.replaceHookedMethod
        for name in ("before_hooked_method", "beforeHookedMethod"):
            self.before = self.before or self._own(hook, name)
        for name in ("after_hooked_method", "afterHookedMethod"):
            self.after = self.after or self._own(hook, name)
        if self.before is None and self.after is None and self.replace is None and callable(hook) and not isinstance(hook, (type, JavaObject)):
            self.before = hook

    def allowed(self, fn, param, done):
        filters = list(getattr(fn, "_ayu_filters", None) or ())
        field = getattr(fn, "_ayu_filter_field", None)
        if field:
            filters += getattr(self.hook, field, None) or ()
            filters += getattr(getattr(self.hook, field[:-8], None), "_ayu_filters", None) or ()
        for item in filters:
            data = getattr(item, "filter_data", item)
            if not check_filter(data, param, done):
                return False
        return True


_chains = {}
_guard = threading.RLock()
_bypassed = threading.local()


class Chain:
    def __init__(self, member):
        self.member = member
        self.entries = ()
        self.changed = None

    def add(self, hook, priority):
        entry = _Entry(hook, priority)
        with _guard:
            self.entries = tuple(sorted(self.entries + (entry,), key=lambda item: -item.priority))
        return Unhook(self, entry)

    def remove(self, entry):
        with _guard:
            self.entries = tuple(item for item in self.entries if item is not entry)
        if self.changed is not None:
            self.changed()

    def release(self, space):
        with _guard:
            self.entries = tuple(item for item in self.entries if item.space is not space)

    def _replace(self, entry, param):
        try:
            param.setResult(entry.replace(param))
        except Exception as error:
            _ayu.report(error, "replace_hooked_method")

    def _before(self, entry, param):
        kept = (param.returnEarly, param._result, param._throwable)
        try:
            entry.before(param)
        except Exception as error:
            _ayu.report(error, "before_hooked_method")
            param.returnEarly, param._result, param._throwable = kept

    def _after(self, entry, param):
        kept = (param._result, param._throwable)
        try:
            entry.after(param)
        except Exception as error:
            _ayu.report(error, "after_hooked_method")
            param._result, param._throwable = kept

    def run(self, this, args, original, space=None):
        param = Param(self.member, this, args)
        done = []
        entries = () if self in getattr(_bypassed, "chains", ()) else self.entries
        for entry in entries:
            if entry.space.closed or (space is not None and entry.space is not space):
                continue
            done.append(entry)
            with _ayu.using(entry.space):
                if entry.replace is not None:
                    if entry.allowed(entry.replace, param, False):
                        self._replace(entry, param)
                elif entry.before is not None and entry.allowed(entry.before, param, False):
                    self._before(entry, param)
            if param.returnEarly:
                break
        early = param.returnEarly
        if not early:
            try:
                param._result = original(this, param.args)
            except Exception as error:
                param._throwable = error
        for entry in reversed(done):
            if entry.after is None:
                continue
            with _ayu.using(entry.space):
                if entry.allowed(entry.after, param, True):
                    self._after(entry, param)
        return param, early


def _member_name(member):
    return "<init>" if isinstance(member, JavaConstructor) else str(getattr(member, "name", member))


def _key(owner, name):
    return (path_of(owner) if is_phantom(owner) or not isinstance(owner, type) else owner, name)


def chain_for(owner, name, member):
    path = path_of(owner)
    key = _key(owner, name)
    with _guard:
        chain = _chains.get(key)
        if chain is None:
            chain = Chain(member)
            chain.wrapped = _wrap(owner, name, chain)
            _chains[key] = chain
    bridges = _ayu.state["bridges"]
    if key not in bridges:
        bridges[key] = _bridge(path, name, chain)
        if not bridges[key] and (not chain.wrapped or _drawn(owner, path)):
            _ayu.unsupported(_ayu_java.java_name(path) + "." + name)
    return chain


def _drawn(owner, path):
    return "_path" in getattr(owner, "__dict__", {}) and path.startswith(("org.telegram.ui.", "com.exteragram."))


def _release(space):
    module = space.state.get("module")
    own = getattr(module, "__name__", None)
    with _guard:
        for key, chain in list(_chains.items()):
            chain.release(space)
            if not chain.entries and own is not None and getattr(key[0], "__module__", None) == own:
                _chains.pop(key, None)


_ayu.closers.append(_release)


def found(cls, name):
    if _chains:
        for owner in cls.__mro__:
            chain = _chains.get((owner, name))
            if chain is not None and chain.entries:
                return chain
    return None


def _find(owner, name):
    for cls in getattr(owner, "__mro__", ()):
        if name in cls.__dict__:
            return cls.__dict__[name]
    return None


def _wrap(owner, name, chain):
    if not isinstance(owner, type) or is_phantom(owner):
        return False
    if name == "<init>":
        original = owner.__init__

        def constructor(self, *args, **kwargs):
            chain.run(self, args, lambda this, values: original(this, *values, **kwargs))
        constructor._ayu_inner = original
        try:
            owner.__init__ = constructor
        except Exception:
            return False
        return True
    current = _find(owner, name)
    if current is None or name.startswith("_"):
        return False
    if getattr(current, "_ayu_hooked", False):
        return True
    if isinstance(current, staticmethod):
        inner = current.__func__

        def static_call(*args):
            param, early = chain.run(None, args, lambda this, values: inner(*values))
            return param.getResultOrThrowable()
        setattr(owner, name, staticmethod(static_call))
        return True
    if isinstance(current, classmethod):
        inner = current.__func__

        def class_call(cls, *args):
            param, early = chain.run(None, args, lambda this, values: inner(cls, *values))
            return param.getResultOrThrowable()
        setattr(owner, name, classmethod(class_call))
        return True
    if not callable(current) or isinstance(current, type):
        return False

    def call(self, *args):
        param, early = chain.run(self, args, lambda this, values: current(this, *values))
        return param.getResultOrThrowable()
    setattr(owner, name, call)
    return True


def honest(owner, name):
    import _ayu_forgery
    if owner is None:
        return
    holder = owner if isinstance(owner, (type, JavaClass, types.ModuleType)) else type(owner)
    found = _ayu_forgery.hooked(path_of(holder), name)
    if not found:
        return
    state = _ayu.current().state
    if found not in state["forged"]:
        state["forged"].append(found)
    if state["loaded"]:
        _ayu.call_quiet("py.forged", found)
    raise _ayu_forgery.Forged([found])


def install(member, hook, priority=None):
    if member is None or is_phantom(member) or hook is None:
        _ayu.log("warn", "hook_method got an empty method")
        return Unhook()
    if priority is None:
        priority = getattr(hook, "priority", None)
        priority = priority if isinstance(priority, int) and not isinstance(priority, bool) else DEFAULT_PRIORITY
    owner = getattr(member, "owner", None)
    if owner is None:
        _ayu.unsupported(str(member))
        return Unhook()
    honest(owner, _member_name(member))
    return chain_for(owner, _member_name(member), member).add(hook, int(priority))


def install_all(target, name, hook, priority=None):
    if target is None or not name:
        return ArrayList()
    owner = target.target if isinstance(target, JavaClass) else target
    return ArrayList([install(JavaMethod(owner, str(name)), hook, priority)])


def install_constructors(target, hook, priority=None):
    owner = target.target if isinstance(target, JavaClass) else target
    if owner is None:
        return ArrayList()
    return ArrayList([install(JavaConstructor(owner), hook, priority)])


class _Returned:
    def __init__(self, param):
        self.param = param
        self.this_object = param.thisObject
        self.caller = param.thisObject
        self.args = [param.getResult()]
        self.thrown = False

    def proceed(self, *args):
        return args[0] if args else self.args[0]

    def throw_to_caller(self, throwable):
        self.thrown = True
        self.param.setThrowable(throwable)


class _ReturnHook(XC_MethodHook):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def afterHookedMethod(self, param):
        if param.hasThrowable():
            return
        from base_plugin import PartialChain
        chain = _Returned(param)
        value = self.callback(PartialChain(chain))
        if not chain.thrown:
            param.setResult(value)


def partial(kind, member, target, callback, priority=None):
    if kind == "hook_return_value":
        return install(member, _ReturnHook(callback), priority)
    owner = getattr(member, "owner", None)
    honest(owner, _member_name(member) if owner is not None else "")
    where = _ayu_java.java_name(path_of(owner)) + "." + _member_name(member) if owner is not None else str(member)
    _ayu.unsupported(kind + "(" + where + ")")
    return Unhook()


def _controller(name):
    return phantom("org.telegram.messenger." + name).getInstance()


def _run(chain, this, args):
    captured = []

    def original(owner, values):
        captured.append(True)
        return None
    param, early = chain.run(this, args, original, _ayu.current())
    return param, not captured


def _entry():
    import _ayu_ui
    fragment = _ayu_ui.last_fragment()
    found = fragment.getChatActivityEnterView() if isinstance(fragment, _ayu_ui.ChatActivity) else None
    return found if found is not None else _ayu_java.build(_ayu_ui.EnterView, fragment)


def _screen_bridge(kinds, step, fallback=None):
    def bridge(chain):
        import _ayu_live
        if not _ayu_live.enabled():
            return fallback(chain) if fallback is not None else False
        _ayu_live.stages().hook(kinds, step, chain)
        return True
    return bridge


def _option_bridge(chooses):
    def bridge(chain):
        import _ayu_live
        if not _ayu_live.enabled():
            return False
        _ayu_live.stages().fill(chain, chooses)
        return True
    return bridge


def _row_bridge(kind):
    def bridge(chain):
        import _ayu_live
        if not _ayu_live.enabled() or not _ayu.host().get("rows"):
            return False
        _ayu_live.stages().want(kind)
        chain.changed = lambda: _ayu_live.stages().plan()
        return True
    return bridge


def _start_bridge(chain):
    import _ayu_live
    _ayu_live.stages().launch(chain)


def _screens():
    import _ayu_live
    every = tuple(_ayu_live.SCREENS)
    owners = dict({"org.telegram.ui." + name: (kind,) for kind, name in _ayu_live.SCREENS.items()}, **{"org.telegram.ui.ActionBar.BaseFragment": every})
    for path, kinds in owners.items():
        for name in _ayu_live.METHODS:
            BRIDGES[path + "#" + name] = _screen_bridge(kinds, name, BRIDGES.get(path + "#" + name))
    import _ayu_rows
    for path, (kind, names) in _ayu_rows.HOOKS.items():
        for name in names:
            BRIDGES[path + "#" + name] = _row_bridge(kind)


def _send_bridge(style):
    def bridge(chain):
        def handler(params):
            helper = _controller("SendMessagesHelper")
            if style == "text":
                enter = _entry()
                text = params.message if params.message is not None else params.caption
                param, cancelled = _run(chain, enter, [text or "", bool(params.notify), int(params.scheduleDate or 0)])
                if cancelled:
                    return "cancel"
                if param.args and param.args[0] != text:
                    if params.message is not None:
                        params.message = str(param.args[0])
                    else:
                        params.caption = str(param.args[0])
                return params
            param, cancelled = _run(chain, helper, [params])
            if cancelled:
                return "cancel"
            return param.args[0] if param.args else params
        _ayu.state["send_hooks"].append(handler)
        _ayu.call_quiet("intercept.register", "message.beforeSend")
    return bridge


def _request_bridge(names, arguments, apply=None, owner="MessagesController"):
    def bridge(chain):
        def handler(request):
            param, cancelled = _run(chain, _controller(owner), arguments(request))
            if cancelled:
                return "cancel"
            if apply is not None:
                apply(request, param.args)
            return request
        _add_request(names, handler)
    return bridge


def _add_request(names, handler):
    import _ayu_tl
    table = _ayu.state["tl_method_hooks"]
    for name in names:
        table.setdefault(name, []).append(handler)
    _ayu_tl.publish()


class _Delegate(JavaObject):
    _path = "org.telegram.tgnet.RequestDelegate"

    def __init__(self):
        self.answer = None

    def run(self, response=None, error=None, *args):
        self.answer = (response, error)


def _connections_bridge(chain):
    def handler(request):
        delegate = _Delegate()
        param, cancelled = _run(chain, phantom("org.telegram.tgnet.ConnectionsManager").getInstance(), [request, delegate, None, None, None, 0, 2147483647, 1, True, 0])
        if delegate.answer is not None:
            return ("answer", delegate.answer[0], delegate.answer[1])
        if cancelled:
            return "cancel"
        return param.args[0] if param.args else request
    _add_request(("*",), handler)


def _updates_bridge(style):
    def bridge(chain):
        import _ayu_tl

        def handler(container):
            controller = _controller("MessagesController")
            if style == "container":
                param, cancelled = _run(chain, controller, [container, False])
                if cancelled:
                    return "cancel"
                return param.args[0] if param.args else container
            values = container.updates if type(container)._name in ("updates", "updatesCombined") else None
            if values is None:
                if type(container)._name == "updateShort":
                    values = ArrayList([container.update])
                elif type(container)._name in _ayu_tl.SHORT:
                    values = ArrayList([_ayu_tl.expand_short(container)])
                else:
                    return container
            before = list(values)
            param, cancelled = _run(chain, controller, [values, getattr(container, "users", None) or ArrayList(), getattr(container, "chats", None) or ArrayList(), False, int(getattr(container, "date", 0) or 0)])
            if cancelled:
                return "cancel"
            result = param.args[0] if param.args else values
            if type(container)._name in ("updates", "updatesCombined"):
                if list(result) != before:
                    container.updates = result
                return container
            if list(result) != before:
                return "cancel" if not len(result) else _ayu_tl._container(result, getattr(container, "date", 0))
            return container
        _ayu.state["tl_container_hooks"].append(handler)
        _ayu_tl.publish()
    return bridge


def _event_bridge(event, this, arguments=lambda *args: []):
    def bridge(chain):
        def handler(*args):
            _run(chain, this(*args), arguments(*args))
        _ayu.state["event_hooks"].setdefault(event, []).append(handler)
        _ayu.call_quiet("events.subscribe", event)
    return bridge


def _link_bridge(chain):
    def handler(intent):
        param, handled = _run(chain, _launch(), [intent, True, False, False, None, True, False])
        return handled
    _ayu.state["link_hooks"].append(handler)
    import intents
    intents.watch(_ayu.next_id("intent"))


def _peer(request):
    import _ayu_tg
    peer = getattr(request, "peer", None) or getattr(request, "channel", None)
    if peer is None:
        return 0
    if type(peer)._name == "inputPeerSelf":
        return _ayu.state["me"]
    return _ayu_tg.dialog_id_of(peer)


_ACTIONS = {"sendMessageTypingAction": 0, "sendMessageRecordAudioAction": 1, "sendMessageCancelAction": 2, "sendMessageUploadDocumentAction": 3, "sendMessageUploadPhotoAction": 4, "sendMessageUploadVideoAction": 5, "sendMessageRecordRoundAction": 7, "sendMessageUploadRoundAction": 8, "sendMessageUploadAudioAction": 9, "sendMessageChooseStickerAction": 10}
_READ = ("messages.readHistory", "channels.readHistory", "messages.readDiscussion", "messages.readSavedHistory")
_launch = lambda *args: phantom("org.telegram.ui.LaunchActivity").instance
_chat = lambda data=None: phantom("org.telegram.ui.ChatActivity").of(int((data or {}).get("dialogId") or 0))
_deleted = lambda request: [ArrayList(request.id), None, None, _peer(request), 0, bool(getattr(request, "revoke", True)), 0]


def _read_arguments(request):
    limit = int(getattr(request, "max_id", 0) or getattr(request, "read_max_id", 0) or 0)
    return [_peer(request), limit, limit, 0, False, 0, 0, True, 0]


def _delete_bridge(chain):
    def handler(update):
        ids = ArrayList(update.messages)
        dialog = -int(getattr(update, "channel_id", 0) or 0)
        _run(chain, _controller("MessagesStorage"), [dialog, ids, True, True, 0, 0])
    _ayu.state["tl_observers"].append((("updateDeleteMessages", "updateDeleteChannelMessages"), handler))
    import _ayu_tl
    _ayu_tl.publish()


BRIDGES = {
    "org.telegram.messenger.SendMessagesHelper#sendMessage": _send_bridge("params"),
    "org.telegram.ui.Components.ChatActivityEnterView#processSendingText": _send_bridge("text"),
    "org.telegram.ui.Components.ChatActivityEnterView#sendMessage": _send_bridge("text"),
    "org.telegram.ui.Components.ChatActivityEnterView#sendMessageInternal": _send_bridge("text"),
    "org.telegram.messenger.SendMessagesHelper#prepareSendingText": _send_bridge("text"),
    "org.telegram.messenger.MessagesController#sendTyping": _request_bridge(("messages.setTyping",), lambda request: [_peer(request), int(getattr(request, "top_msg_id", 0) or 0), _ACTIONS.get(type(request.action)._name, 0), 0]),
    "org.telegram.messenger.MessagesController#markDialogAsRead": _request_bridge(_READ, _read_arguments),
    "org.telegram.messenger.MessagesController#completeReadTask": _request_bridge(_READ, _read_arguments),
    "org.telegram.messenger.MessagesController#markMessageContentAsRead": _request_bridge(("messages.readMessageContents", "channels.readMessageContents"), lambda request: [phantom("org.telegram.messenger.MessageObject")({"dialogId": _peer(request), "messageId": (list(request.id) or [0])[0]})]),
    "org.telegram.messenger.MessagesController#markMentionMessageAsRead": _request_bridge(("messages.readMessageContents", "channels.readMessageContents"), lambda request: [(list(request.id) or [0])[0], 0, _peer(request)]),
    "org.telegram.messenger.MessagesController#deleteMessages": _request_bridge(("messages.deleteMessages", "channels.deleteMessages"), _deleted),
    "org.telegram.messenger.MessagesController#processUpdates": _updates_bridge("container"),
    "org.telegram.messenger.MessagesController#processUpdateArray": _updates_bridge("array"),
    "org.telegram.messenger.MessagesStorage#markMessagesAsDeleted": _delete_bridge,
    "org.telegram.messenger.MessagesStorage#updateDialogsWithDeletedMessages": _delete_bridge,
    "org.telegram.tgnet.ConnectionsManager#sendRequest": _connections_bridge,
    "org.telegram.tgnet.ConnectionsManager#sendRequestInternal": _connections_bridge,
    "org.telegram.tgnet.ConnectionsManager#sendRequestTyped": _connections_bridge,
    "org.telegram.ui.LaunchActivity#handleIntent": _link_bridge,
    "org.telegram.ui.LaunchActivity#onNewIntent": _link_bridge,
    "org.telegram.ui.LaunchActivity#onResume": _event_bridge("app.foreground", _launch),
    "org.telegram.ui.LaunchActivity#onPause": _event_bridge("app.background", _launch),
    "org.telegram.ui.LaunchActivity#onStop": _event_bridge("app.background", _launch),
    "org.telegram.ui.LaunchActivity#onStart": _event_bridge("app.foreground", _launch),
    "org.telegram.ui.ChatActivity#onFragmentCreate": _event_bridge("chat.opened", _chat),
    "org.telegram.ui.ChatActivity#onResume": _event_bridge("chat.opened", _chat),
    "org.telegram.ui.ChatActivity#onPause": _event_bridge("chat.closed", _chat),
    "org.telegram.ui.ChatActivity#onFragmentDestroy": _event_bridge("chat.closed", _chat),
    "org.telegram.ui.ChatActivity#fillMessageMenu": _option_bridge(False),
    "org.telegram.ui.ChatActivity#processSelectedOption": _option_bridge(True),
    "org.telegram.ui.Components.ChatActivityEnterView#<init>": _screen_bridge(("chat",), "enter"),
    "org.telegram.ui.LaunchActivity#onCreate": _start_bridge
}
_screens()


def _bridge(path, name, chain):
    maker = BRIDGES.get(path + "#" + name)
    if maker is None or not _ayu.host().get("tl"):
        return False
    try:
        return maker(chain) is not False
    except Exception as error:
        _ayu.report(error, path + "." + name)
        return False


def check_filter(data, param, done):
    kind = str(getattr(data, "filter_type", "") or "")
    index = getattr(data, "arg_index", None)
    if kind.startswith("RESULT"):
        if not done:
            return True
        value = param._result
    elif kind.startswith("ARGUMENT"):
        value = param.args[index] if index is not None and 0 <= index < len(param.args) else None
    elif kind == "OR":
        return any(check_filter(getattr(item, "filter_data", item), param, done) for item in data.or_filters or ())
    elif kind == "CONDITION":
        return bool(evaluate(data.mvel_expression, {"param": param, "object": data.object, "this": param.thisObject, "args": param.args, "result": param._result}))
    else:
        return True
    rule = kind.split("_", 1)[1] if "_" in kind else ""
    if rule in ("IS_NULL", "NULL"):
        return value is None
    if rule == "NOT_NULL":
        return value is not None
    if rule in ("IS_TRUE", "TRUE"):
        return value is True or (not isinstance(value, bool) and bool(value))
    if rule in ("IS_FALSE", "FALSE"):
        return not value
    if rule == "IS_INSTANCE_OF":
        target = data.instance_of
        target = target.target if isinstance(target, JavaClass) else target
        try:
            return isinstance(value, target)
        except TypeError:
            return False
    if rule == "EQUAL":
        return value == data.object
    if rule == "NOT_EQUAL":
        return value != data.object
    return True


def evaluate(text, scope):
    import _ayu_mvel
    return _ayu_mvel.condition(text, scope)


def _find_class(name, *args):
    found = phantom(_ayu_java.clean_path(name))
    return class_of(found)


class XposedHelpers(JavaObject):
    _path = "de.robv.android.xposed.XposedHelpers"
    findClass = staticmethod(_find_class)
    findClassIfExists = staticmethod(_find_class)

    @staticmethod
    def findAndHookMethod(target, *args):
        values = list(args)
        if isinstance(target, str):
            target = _find_class(target)
            if values and not isinstance(values[0], str):
                values.pop(0)
        return install_all(target, values[0], values[-1])[0]

    @staticmethod
    def findAndHookConstructor(target, *args):
        return install_constructors(_find_class(target) if isinstance(target, str) else target, args[-1])[0]

    @staticmethod
    def findMethodExact(target, name, *types):
        return JavaMethod(target.target if isinstance(target, JavaClass) else target, str(name), types)

    findMethodBestMatch = findMethodExact
    findMethodExactIfExists = findMethodExact

    @staticmethod
    def findField(target, name):
        return class_of(target.target if isinstance(target, JavaClass) else target).getDeclaredField(name)

    @staticmethod
    def getObjectField(target, name):
        return getattr(target, str(name), None)

    getIntField = getObjectField
    getLongField = getObjectField
    getBooleanField = getObjectField
    getFloatField = getObjectField
    getStaticObjectField = getObjectField
    getStaticIntField = getObjectField
    getStaticBooleanField = getObjectField

    @staticmethod
    def setObjectField(target, name, value):
        owner = target.target if isinstance(target, JavaClass) else target
        honest(owner, str(name))
        setattr(owner, str(name), value)

    setIntField = setObjectField
    setLongField = setObjectField
    setBooleanField = setObjectField
    setFloatField = setObjectField
    setStaticObjectField = setObjectField
    setStaticIntField = setObjectField
    setStaticBooleanField = setObjectField

    @staticmethod
    def callMethod(target, name, *args):
        return getattr(target, str(name))(*args)

    callStaticMethod = callMethod

    @staticmethod
    def newInstance(target, *args):
        return target(*args)

    _extra = {}

    @staticmethod
    def _extras(target):
        try:
            return target.__dict__.setdefault("_ayu_extra", {})
        except AttributeError:
            return XposedHelpers._extra.setdefault(id(target), (target, {}))[1]

    @staticmethod
    def setAdditionalInstanceField(target, name, value):
        XposedHelpers._extras(target)[str(name)] = value

    @staticmethod
    def getAdditionalInstanceField(target, name):
        return XposedHelpers._extras(target).get(str(name))


class XposedBridge(JavaObject):
    _path = "de.robv.android.xposed.XposedBridge"

    @staticmethod
    def hookMethod(member, hook):
        return install(member, hook)

    @staticmethod
    def hookAllMethods(target, name, hook):
        return install_all(target, name, hook)

    @staticmethod
    def hookAllConstructors(target, hook):
        return install_constructors(target, hook)

    @staticmethod
    def invokeOriginalMethod(member, this, args):
        chain = _chains.get(_key(member.owner, _member_name(member)))
        before = getattr(_bypassed, "chains", ())
        _bypassed.chains = before + (chain,)
        try:
            return member.invoke(this, *(args or ()))
        finally:
            _bypassed.chains = before

    @staticmethod
    def log(value):
        _ayu.log("info", str(value))

    @staticmethod
    def deoptimizeMethod(*args):
        pass

    unhookMethod = deoptimizeMethod


register({item._path: item for item in (Unhook, Param, XC_MethodHook, XC_MethodReplacement, XposedHelpers, XposedBridge)})
