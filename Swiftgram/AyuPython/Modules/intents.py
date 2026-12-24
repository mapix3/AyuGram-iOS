import inspect
import re
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import parse_qsl, urlsplit
import _ayu

_TELEGRAM = frozenset((
    "resolve", "join", "addstickers", "addemoji", "addtheme", "addlist", "bg", "boost", "bot_command", "botinvite", "call", "confirmphone", "contact", "giftcode", "importstickers", "invoice", "login", "message",
    "msg", "msg_url", "newbot", "nft", "oauth", "passport", "premium_multigift", "premium_offer", "privatepost", "proxy", "restore_purchases", "search_hashtag", "send_gift", "setlanguage", "settings", "share", "socks",
    "stargift_auction", "stars", "stars_topup", "textstyle", "ton", "user", "webproxy", "t.me", "telegram.me", "telegram.dog", "www.t.me"
))
_HOLE = re.compile(r"\{(\w+)\}|<(?:\w+:)?(\w+)>|(?<=/):(\w+)|(\*)")


def _regex(path):
    if path is None:
        return None
    text = str(path)
    if text.startswith("^") or "(?P<" in text:
        return text
    text = text.strip("/")
    out = []
    position = 0
    for match in _HOLE.finditer(text):
        name = match.group(1) or match.group(2) or match.group(3)
        out.append(re.escape(text[position:match.start()]))
        out.append("(?P<" + name + ">[^/]+)" if name else ".*")
        position = match.end()
    out.append(re.escape(text[position:]))
    return "^/?" + "".join(out) + "/?$"


def _split(url):
    text = str(url or "").strip()
    match = re.match(r"^([A-Za-z][A-Za-z0-9+.\-]*):(?!//)(?=[^/])(.*)$", text, re.S)
    if match and match.group(1).lower() in ("tg", "ton", "ayugram"):
        text = match.group(1) + "://" + match.group(2)
    return urlsplit(text)


class IntentsManager:
    @dataclass
    class HandlerInfo:
        callback: Callable
        scheme: str | None = field(default=None)
        host: str | None = field(default=None)
        path: str | None = field(default=None)
        required_path_args_names: list[str] | None = field(default=None)
        priority: int | None = field(default=0)
        action: str | None = field(default=None)
        whitelist_flags: list[int] | None = field(default=None)
        blacklist_flags: list[int] | None = field(default=None)
        type: str | None = field(default=None)
        categories: list[str] | None = field(default=None)

    @dataclass
    class _HandlerInfo:
        handler_id: str
        callback: Callable = field(compare=False, repr=False)
        hook_type: str
        priority: int = 0
        scheme: str | None = None
        host: str | None = None
        path: str | None = None
        path_regex: str | None = None
        required_path_args_names: tuple[str, ...] = field(default_factory=tuple)
        action: str | None = None
        whitelist_flags: tuple[int, ...] = field(default_factory=tuple)
        blacklist_flags: tuple[int, ...] = field(default_factory=tuple)
        type: str | None = None
        categories: tuple[str, ...] = field(default_factory=tuple)

    @dataclass
    class HandlerHandle:
        handler_id: str

        def unhandle(self) -> None:
            IntentsManager.unhandle(self.handler_id)

    class HandlerNotRegistered(Exception):
        def __init__(self, handler_id: str) -> None:
            self.handler_id = handler_id
            super().__init__("Intent handler " + str(handler_id) + " is not registered")

    @staticmethod
    def parse(url: str) -> dict[str, str]:
        return dict(parse_qsl(_split(url).query, keep_blank_values=True))

    @classmethod
    def _add(cls, info, hook_type):
        if not callable(info.callback):
            raise TypeError("callback must be callable")
        entry = cls._HandlerInfo(
            handler_id=_ayu.next_id("intent"),
            callback=info.callback,
            hook_type=hook_type,
            priority=int(info.priority or 0),
            scheme=str(info.scheme).lower() if info.scheme else None,
            host=str(info.host).lower() if info.host else None,
            path=info.path,
            path_regex=_regex(info.path),
            required_path_args_names=tuple(info.required_path_args_names or ()),
            action=info.action,
            whitelist_flags=tuple(int(item) for item in info.whitelist_flags or ()),
            blacklist_flags=tuple(int(item) for item in info.blacklist_flags or ()),
            type=info.type,
            categories=tuple(info.categories or ())
        )
        if entry.path_regex is not None:
            re.compile(entry.path_regex)
        _ayu.state["intent_hooks"][entry.handler_id] = entry
        watch(entry.handler_id, entry.scheme, entry.host, hook_type)
        return cls.HandlerHandle(entry.handler_id)

    @classmethod
    def new_global_before_handler(cls, info: HandlerInfo) -> "IntentsManager.HandlerHandle":
        return cls._add(info, "before")

    @classmethod
    def new_global_after_handler(cls, info: HandlerInfo) -> "IntentsManager.HandlerHandle":
        return cls._add(info, "after")

    @classmethod
    def unhandle(cls, handler_id: str):
        if _ayu.state["intent_hooks"].pop(handler_id, None) is None:
            raise cls.HandlerNotRegistered(handler_id)
        _ayu.call_quiet("links.unregister", handler_id)


def watch(key, scheme=None, host=None, stage="before"):
    if _ayu.host().get("links"):
        _ayu.call_quiet("links.register", key, {"scheme": scheme or "", "host": host or "", "stage": stage})
    else:
        _ayu.unsupported("IntentsManager")


def _intent(url, external):
    from _ayu_android import Intent, Uri
    intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
    intent.addCategory(Intent.CATEGORY_DEFAULT)
    intent.addCategory(Intent.CATEGORY_BROWSABLE)
    if external:
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    return intent


def _match(entry, intent, parts):
    if entry.action and entry.action != intent.getAction():
        return None
    if entry.type and entry.type != intent.getType():
        return None
    if entry.scheme and entry.scheme != parts.scheme.lower():
        return None
    if entry.host and entry.host != (parts.hostname or "").lower():
        return None
    flags = intent.getFlags()
    if entry.whitelist_flags and not any(flags & item for item in entry.whitelist_flags):
        return None
    if any(flags & item for item in entry.blacklist_flags):
        return None
    if any(not intent.hasCategory(item) for item in entry.categories):
        return None
    params = dict(parse_qsl(parts.query, keep_blank_values=True))
    if entry.path_regex is not None:
        from urllib.parse import unquote
        found = re.search(entry.path_regex, unquote(parts.path)) or re.search(entry.path_regex, unquote(parts.path).strip("/"))
        if found is None:
            return None
        params.update({name: value for name, value in found.groupdict().items() if value is not None})
    if any(name not in params for name in entry.required_path_args_names):
        return None
    return params


def _arguments(callback, intent, url, params):
    from _ayu_java import phantom
    activity = phantom("org.telegram.ui.LaunchActivity").instance
    known = {
        "intent": intent, "uri": intent.getData(), "data": intent.getData(), "url": url, "link": url, "deeplink": url, "deep_link": url, "activity": activity, "context": activity,
        "params": params, "args": params, "query": params, "path_args": params, "kwargs": params, "arguments": params, "values": params, "query_params": params, "path_params": params
    }
    order = [intent, params, activity]
    try:
        parameters = list(inspect.signature(callback).parameters.values())
    except (TypeError, ValueError):
        return order[:2], {}
    names = [item.name for item in parameters if item.kind in (item.POSITIONAL_ONLY, item.POSITIONAL_OR_KEYWORD)]
    taken = [known[name] for name in names if name in known and name not in params]
    rest = [item for item in order if not any(item is used for used in taken)]
    values = []
    for item in parameters:
        if item.kind not in (item.POSITIONAL_ONLY, item.POSITIONAL_OR_KEYWORD):
            continue
        if item.name in params:
            values.append(params[item.name])
        elif item.name in known:
            values.append(known[item.name])
        elif item.default is not item.empty:
            values.append(item.default)
        elif rest:
            values.append(rest.pop(0))
        else:
            values.append(None)
    if any(item.kind == item.VAR_POSITIONAL for item in parameters):
        values.extend(rest)
    extra = {}
    if any(item.kind == item.VAR_KEYWORD for item in parameters):
        extra = {name: value for name, value in params.items() if name.isidentifier() and name not in names}
    for item in parameters:
        if item.kind == item.KEYWORD_ONLY and item.name not in extra:
            if item.name in params or item.name in known:
                extra[item.name] = params.get(item.name, known.get(item.name))
            elif item.default is item.empty:
                extra[item.name] = None
    return values, extra


def _consumes(entry, result):
    if isinstance(result, bool):
        return result
    if result is None:
        return bool(entry.host) and entry.host not in _TELEGRAM
    strategy = getattr(result, "strategy", None)
    if strategy is not None:
        return str(getattr(strategy, "name", strategy)).upper().rsplit(".", 1)[-1] != "DEFAULT"
    return bool(result)


def receive(url, external=False, stage="before"):
    intent = _intent(url, external)
    parts = _split(url)
    for entry in sorted(_ayu.state["intent_hooks"].values(), key=lambda item: -item.priority):
        if entry.hook_type != stage:
            continue
        params = _match(entry, intent, parts)
        if params is None:
            continue
        try:
            values, extra = _arguments(entry.callback, intent, url, params)
            result = entry.callback(*values, **extra)
        except Exception as error:
            _ayu.report(error, "intent handler")
            continue
        if stage == "before" and _consumes(entry, result):
            return True
    if stage == "before":
        for handler in list(_ayu.state["link_hooks"]):
            if handler(intent):
                return True
    return False
