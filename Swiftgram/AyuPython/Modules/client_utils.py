import _ayu
import _ayu_java
from _ayu_java import ArrayList, Proxy, is_phantom, phantom, real

Object = phantom("java.lang.Object")
TLObject = phantom("org.telegram.tgnet.TLObject")
DispatchQueue = phantom("org.telegram.messenger.DispatchQueue")

STAGE_QUEUE = "stageQueue"
GLOBAL_QUEUE = "globalQueue"
CACHE_CLEAR_QUEUE = "cacheClearQueue"
SEARCH_QUEUE = "searchQueue"
PHONE_BOOK_QUEUE = "phoneBookQueue"
THEME_QUEUE = "themeQueue"
EXTERNAL_NETWORK_QUEUE = "externalNetworkQueue"
PLUGINS_QUEUE = "pluginsQueue"
UI_QUEUE = "uiQueue"
_queues = {}


def _tl():
    return _ayu.tl_ready()


def get_selected_account():
    return 0


def get_hook_account():
    worker = getattr(_ayu._local, "worker", None)
    return 0 if worker is not None and worker.name in ("main", "hooks") else None


class _Scope:
    def __init__(self, account):
        self.account = account

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def account_scope(account=None):
    return _Scope(account)


def get_queue_by_name(queue_name):
    name = str(queue_name)
    if name not in _queues:
        _queues[name] = phantom("org.telegram.messenger.DispatchQueue")(name)
    return _queues[name]


def run_on_queue(fn, queue_name=PLUGINS_QUEUE, delay=0):
    if isinstance(queue_name, int) and not delay:
        queue_name, delay = PLUGINS_QUEUE, queue_name
    get_queue_by_name(queue_name or PLUGINS_QUEUE).postRunnable(fn, int(delay or 0))


class RequestCallback(Proxy):
    def __init__(self, fn=None, account=None):
        self.fn = fn
        self.account = account

    def run(self, response=None, error=None):
        _ayu.guard(self.fn, response, error)

    def __call__(self, response=None, error=None):
        self.run(response, error)


def send_request(request, fn=None, account=None, **kwargs):
    import _ayu_net
    if isinstance(fn, int) and callable(account):
        fn = account
    return _ayu_net.send(request, fn if fn is None or isinstance(fn, Proxy) else RequestCallback(fn))


def cancel_request(token, *args):
    import _ayu_net
    _ayu_net._requests.pop(token, None)


def get_last_fragment():
    import _ayu_ui
    return _ayu_ui.last_fragment()


def _controller(path):
    return phantom(path).getInstance()


def get_account_instance(account=None):
    return _controller("org.telegram.messenger.AccountInstance")


def get_messages_controller(account=None):
    return _controller("org.telegram.messenger.MessagesController")


def get_contacts_controller(account=None):
    return _controller("org.telegram.messenger.ContactsController")


def get_media_data_controller(account=None):
    return _controller("org.telegram.messenger.MediaDataController")


def get_connections_manager(account=None):
    return _controller("org.telegram.tgnet.ConnectionsManager")


def get_location_controller(account=None):
    return _controller("org.telegram.messenger.LocationController")


def get_notifications_controller(account=None):
    return _controller("org.telegram.messenger.NotificationsController")


def get_messages_storage(account=None):
    return _controller("org.telegram.messenger.MessagesStorage")


def get_send_messages_helper(account=None):
    return _controller("org.telegram.messenger.SendMessagesHelper")


def get_file_loader(account=None):
    return _controller("org.telegram.messenger.FileLoader")


def get_secret_chat_helper(account=None):
    return _controller("org.telegram.messenger.SecretChatHelper")


def get_download_controller(account=None):
    return _controller("org.telegram.messenger.DownloadController")


def get_notifications_settings(account=None):
    return phantom("org.telegram.messenger.MessagesController").getNotificationsSettings(0)


def get_notification_center(account=None):
    return _controller("org.telegram.messenger.NotificationCenter")


def get_media_controller():
    return _controller("org.telegram.messenger.MediaController")


def get_user_config(account=None):
    return _controller("org.telegram.messenger.UserConfig")


def _send_params(data):
    import _ayu_tg
    return _ayu_tg.SendMessageParams(data)


def _number(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def _message_id(value):
    if value is None or isinstance(value, bool) or is_phantom(value):
        return 0
    if isinstance(value, int):
        return value
    get = getattr(value, "getId", None)
    if callable(get) and not is_phantom(get):
        return _number(get())
    owner = getattr(value, "messageOwner", None)
    return _number(getattr(owner if owner is not None else value, "id", 0) or 0)


def _dialog_of(value):
    get = getattr(value, "getDialogId", None)
    if callable(get) and not is_phantom(get):
        return _number(get())
    owner = getattr(value, "messageOwner", None)
    return _number(getattr(owner if owner is not None else value, "dialog_id", 0) or 0)


def _send_state(params):
    text = getattr(params, "message", None)
    if text is None:
        text = getattr(params, "caption", None)
    return {
        "text": "" if text is None else str(text),
        "entities": _entities_out(getattr(params, "entities", None)),
        "silent": getattr(params, "notify", True) is False,
        "scheduleDate": _number(getattr(params, "scheduleDate", 0) or 0),
        "webPreview": getattr(params, "searchLinks", True) is not False,
        "spoiler": bool(getattr(params, "hasMediaSpoilers", False)),
        "invertMedia": bool(getattr(params, "invert_media", False)),
        "effectId": str(_number(getattr(params, "effect_id", 0) or 0)),
        "replyToMessageId": _message_id(getattr(params, "replyToMsg", None)),
        "ttl": _number(getattr(params, "ttl", 0) or 0),
        "path": _outgoing_path(params)
    }


def _outgoing_path(params):
    import _ayu_fs
    path = getattr(params, "path", None)
    return _ayu_fs.real(str(path)) if path and not is_phantom(path) else ""


def _fit_entities(entities, text):
    import markdown_utils
    limit = markdown_utils.to_utf16_len(str(text or ""))
    out = []
    for item in entities or ():
        if item["offset"] >= limit:
            continue
        item = dict(item)
        item["length"] = min(item["length"], limit - item["offset"])
        if item["length"] > 0:
            out.append(item)
    return out


def _menu_context(data):
    import _ayu_tg
    dialog_id = _number(data.get("dialogId"))
    fragment = get_last_fragment()
    context = {"account": 0, "dialog_id": dialog_id, "context": fragment.getParentActivity(), "fragment": fragment, "message": None, "groupedMessages": None, "user": None, "userId": 0, "userFull": None, "chat": None, "chatId": 0, "chatFull": None, "encryptedChat": None, "botInfo": None}
    controller = get_messages_controller()
    if dialog_id > 0:
        context["userId"] = dialog_id
        context["user"] = _ayu_tg.user_of(dialog_id) or _ayu_tg.make("user", id=dialog_id)
        context["userFull"] = _Lazy(lambda: controller.getUserFull(dialog_id))
    elif dialog_id < 0:
        context["chatId"] = -dialog_id
        context["chat"] = _ayu_tg.chat_of(-dialog_id) or _ayu_tg.make("chat", id=-dialog_id)
        context["chatFull"] = _Lazy(lambda: controller.getChatFull(-dialog_id))
    if data.get("messageId"):
        message = _ayu_tg.MessageObject(data)
        context["message"] = message
        context["text"] = str(data.get("text") or message.messageText or "")
        context["message_id"] = _number(data.get("messageId"))
        ids = data.get("messageIds") or []
        if len(ids) > 1:
            context["groupedMessages"] = ArrayList([_ayu_tg.MessageObject({"dialogId": dialog_id, "messageId": item}) for item in ids])
    return _Context(context)


class _Lazy:
    def __init__(self, make):
        self.make = make


class _Context(dict):
    def __getitem__(self, key):
        value = dict.__getitem__(self, key)
        if isinstance(value, _Lazy):
            value = value.make()
            dict.__setitem__(self, key, value)
        return value

    def get(self, key, default=None):
        return self[key] if key in self else default

    def items(self):
        return [(key, self[key]) for key in self]

    def values(self):
        return [self[key] for key in self]


class _Update:
    def __init__(self, data):
        import _ayu_tg
        self.message = _ayu_tg.message_from_data(data)
        self.pts = 0
        self.pts_count = 0

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return None


def _make_update(data):
    return _Update(data)


_ENTITY_NAMES = {
    "bold": "bold", "italic": "italic", "underline": "underline", "strike": "strikethrough", "strikethrough": "strikethrough",
    "code": "code", "pre": "pre", "texturl": "text_link", "text_link": "text_link", "spoiler": "spoiler",
    "customemoji": "custom_emoji", "custom_emoji": "custom_emoji", "blockquote": "blockquote", "url": "url", "mention": "mention",
    "hashtag": "hashtag", "cashtag": "cashtag", "botcommand": "bot_command", "email": "email", "phone": "phone", "bankcard": "bank_card",
    "mentionname": "mention_name", "mention_name": "mention_name", "text_mention": "mention_name"
}


def _entity_kind(entity):
    kind = getattr(entity, "type", None)
    if kind is not None and not is_phantom(kind):
        kind = str(getattr(kind, "value", kind)).lower()
        return _ENTITY_NAMES.get(kind, kind)
    name = str(getattr(type(entity), "_name", "") or type(entity).__name__)
    name = name.replace("TL_", "").replace("inputMessageEntity", "").replace("messageEntity", "").lower()
    return _ENTITY_NAMES.get(name, name)


def _entities_out(entities):
    if entities is None or is_phantom(entities):
        return None
    try:
        values = list(entities)
    except Exception:
        return None
    out = []
    for entity in values:
        if isinstance(entity, dict):
            out.append(entity)
            continue
        if hasattr(entity, "to_dict"):
            out.append(entity.to_dict())
            continue
        try:
            item = {"type": _entity_kind(entity), "offset": int(entity.offset or 0), "length": int(entity.length or 0)}
        except Exception:
            continue
        url = getattr(entity, "url", None)
        if isinstance(url, str) and url:
            item["url"] = url
        language = getattr(entity, "language", None)
        if isinstance(language, str) and language:
            item["language"] = language
        document = getattr(entity, "document_id", None)
        if isinstance(document, int) and document:
            item["documentId"] = str(document)
        user = getattr(entity, "user_id", None)
        user = getattr(user, "user_id", user)
        if isinstance(user, int) and user:
            item["userId"] = str(user)
        if getattr(entity, "collapsed", False) is True:
            item["collapsed"] = True
        if item["length"] > 0:
            out.append(item)
    return out


def _parsed(text, parse_mode):
    from extera_utils.text_formatting import _parse
    found = _parse(text, parse_mode)
    return found["message"], [entity.to_dict() for entity in found["entities"]]


def parse_html(source):
    return _parsed(source, "html")


def parse_text(text, parse_mode="HTML", is_caption=False):
    from extera_utils import text_formatting
    return text_formatting.parse_text(text, parse_mode, is_caption)


def _options(params):
    options = {"silent": params.get("notify", True) is False, "replyTo": 0}
    reply = params.get("replyToMsg")
    if reply is None:
        reply = params.get("reply_to")
    options["replyTo"] = _message_id(reply)
    thread = _message_id(params.get("replyToTopMsg"))
    if thread:
        options["threadId"] = thread
    quote = real(params.get("replyQuote"))
    if quote is not None and options["replyTo"]:
        text = getattr(quote, "getText", None)
        text = text() if callable(text) and not is_phantom(text) else getattr(quote, "text", None)
        if isinstance(text, str) and text:
            options["quote"] = {"text": text, "offset": _number(getattr(quote, "start", 0) or 0)}
    for source, target in (("scheduleDate", "scheduleDate"), ("ttl", "ttl")):
        value = _number(params.get(source) or 0)
        if value:
            options[target] = value
    if params.get("searchLinks") is False:
        options["webPreview"] = False
    if params.get("hasMediaSpoilers"):
        options["spoiler"] = True
    if params.get("invert_media"):
        options["invertMedia"] = True
    effect = _number(params.get("effect_id") or 0)
    if effect:
        options["effectId"] = str(effect)
    return options


def send_params(params):
    if isinstance(params, dict):
        return send_message(params)
    values = {}
    for name in ("peer", "message", "caption", "entities", "photo", "document", "location", "poll", "user", "replyToMsg", "replyToTopMsg", "replyQuote", "notify", "scheduleDate", "ttl", "searchLinks", "hasMediaSpoilers", "invert_media", "effect_id", "path", "params", "videoEditedInfo"):
        value = getattr(params, name, None)
        if value is not None and not is_phantom(value):
            values[name] = value
    return send_message(values)


def _send_media(peer, media, text, options):
    import _ayu_tg
    request = _ayu_tg.make("messages.sendMedia", True, peer=_ayu_tg.input_peer(peer), media=media, message=str(text or ""))
    if options["silent"]:
        request.silent = True
    if options["replyTo"]:
        request.reply_to = _ayu_tg.make("inputReplyToMessage", reply_to_msg_id=options["replyTo"])
        if options.get("threadId"):
            request.reply_to.top_msg_id = options["threadId"]
    elif options.get("threadId"):
        request.reply_to = _ayu_tg.make("inputReplyToMessage", reply_to_msg_id=options["threadId"], top_msg_id=options["threadId"])
    if options.get("scheduleDate"):
        request.schedule_date = options["scheduleDate"]
    if options.get("entities"):
        import markdown_utils
        request.entities = ArrayList([markdown_utils.entity_tl(item) for item in options["entities"]])

    def done(response, error):
        if error is not None:
            _ayu.log("error", "sendMedia: " + str(error.text))
    _ayu_tg.invoke(request, done)


def _media_of(params):
    import _ayu_tg
    import _ayu_tl
    photo = params.get("photo")
    document = params.get("document")
    if photo is not None and _number(getattr(photo, "id", 0) or 0):
        source = _ayu_tg.make("inputPhoto", id=photo.id, access_hash=photo.access_hash, file_reference=photo.file_reference or b"")
        return _ayu_tg.make("inputMediaPhoto", id=source)
    if document is not None and _number(getattr(document, "id", 0) or 0):
        return _ayu_tg.make("inputMediaDocument", id=_ayu_tg.input_document(document))
    location = params.get("location")
    if location is not None:
        geo = getattr(location, "geo", None) or location
        point = _ayu_tg.make("inputGeoPoint", lat=float(getattr(geo, "lat", 0) or 0), long=float(getattr(geo, "long", 0) or getattr(geo, "_long", 0) or 0))
        if getattr(location, "title", None):
            return _ayu_tg.make("inputMediaVenue", geo_point=point, title=str(location.title), address=str(getattr(location, "address", "") or ""), provider=str(getattr(location, "provider", "") or ""), venue_id=str(getattr(location, "venue_id", "") or ""), venue_type="")
        return _ayu_tg.make("inputMediaGeoPoint", geo_point=point)
    poll = params.get("poll")
    if poll is not None:
        value = getattr(poll, "poll", None) or poll
        if isinstance(value, _ayu_tl.TLObject) and type(value)._name == "poll":
            if not value.id:
                value.id = _ayu_tl.random_long()
            return _ayu_tg.make("inputMediaPoll", poll=value)
    user = params.get("user")
    if user is not None:
        return _ayu_tg.make("inputMediaContact", phone_number=str(getattr(user, "phone", "") or getattr(user, "phone_number", "") or ""), first_name=str(getattr(user, "first_name", "") or ""), last_name=str(getattr(user, "last_name", "") or ""), vcard="")
    return None


def _local_path(params):
    path = params.get("path")
    if isinstance(path, str) and path:
        return path
    for name in ("photo", "document"):
        value = getattr(params.get(name), "localPath", None)
        if isinstance(value, str) and value:
            return value
    return ""


def send_message(params, parse_mode=None, account=None):
    params = dict(params or {})
    mode = parse_mode or params.pop("parse_mode", None)
    captioned = params.get("message") in (None, "") and params.get("caption") is not None
    text = params.get("caption") if captioned else params.get("message")
    text = "" if text is None else str(text)
    entities = _entities_out(params.get("entities"))
    if mode and text:
        text, entities = _parsed(text, mode)
    peer = params.get("peer")
    if not isinstance(peer, int) or isinstance(peer, bool):
        import _ayu_tg
        peer = _ayu_tg.dialog_id_of(peer) if peer is not None else 0
    options = _options(params)
    if entities:
        options["entities"] = entities
    if any(params.get(name) is not None for name in ("photo", "document", "location", "poll", "user")):
        path = _local_path(params)
        if path:
            import _ayu_fs
            _ayu.call_async("messages.sendFile", [str(peer), _ayu_fs.real(path), _file_kind(params, path), text, options], None)
            return None
        if _tl():
            media = _media_of(params)
            if media is not None:
                _send_media(peer, media, text, options)
                return None
        _ayu.log("warn", "This kind of attachment cannot be sent from a plugin")
    if not text:
        return None
    _ayu.call_async("messages.sendDialog", [str(peer), text, options], None)
    return None


def _file_kind(params, path):
    if params.get("photo") is not None:
        return "photo"
    document = params.get("document")
    mime = str(getattr(document, "mime_type", "") or "")
    for attribute in getattr(document, "attributes", None) or ():
        name = str(getattr(type(attribute), "_name", ""))
        if name == "documentAttributeVideo":
            return "round" if getattr(attribute, "round_message", False) else "video"
        if name == "documentAttributeAudio":
            return "voice" if getattr(attribute, "voice", False) else "audio"
        if name == "documentAttributeAnimated":
            return "gif"
    if mime.startswith("audio/"):
        return "audio"
    if mime.startswith("video/"):
        return "video"
    return "document"


def send_text(peer, text, account=None, parse_mode=None, **kwargs):
    params = {"peer": peer, "message": text}
    params.update(kwargs)
    return send_message(params, parse_mode)


def send_file(peer, file_path, kind="document", caption="", parse_mode=None, **kwargs):
    text = "" if caption is None else str(caption)
    options = _options(kwargs)
    entities = _entities_out(kwargs.get("entities"))
    if text and parse_mode:
        text, entities = _parsed(text, parse_mode)
    if entities:
        options["entities"] = entities
    for source, target in (("with_spoiler", "spoiler"), ("spoiler", "spoiler"), ("high_quality", "highQuality"), ("duration", "duration"), ("title", "title"), ("performer", "performer"), ("mime_type", "mime"), ("file_name", "fileName")):
        value = kwargs.get(source)
        if value:
            options[target] = value
    import _ayu_fs
    _ayu.call_async("messages.sendFile", [str(int(peer or 0)), _ayu_fs.real(file_path), kind, text, options], None)
    return None


_send_file = send_file


def send_photo(peer, file_path, caption="", high_quality=False, account=None, parse_mode=None, **kwargs):
    return send_file(peer, file_path, "photo", caption, parse_mode, high_quality=high_quality, **kwargs)


def send_document(peer, file_path, caption="", account=None, parse_mode=None, **kwargs):
    return send_file(peer, file_path, "document", caption, parse_mode, **kwargs)


def send_video(peer, file_path, caption="", account=None, parse_mode=None, **kwargs):
    return send_file(peer, file_path, "video", caption, parse_mode, **kwargs)


def send_audio(peer, file_path, caption="", account=None, parse_mode=None, **kwargs):
    return send_file(peer, file_path, "audio", caption, parse_mode, **kwargs)


def send_voice(peer, file_path, caption="", account=None, parse_mode=None, **kwargs):
    return send_file(peer, file_path, "voice", caption, parse_mode, **kwargs)


def edit_message(message_obj, text=None, file_path=None, with_spoiler=False, account=None, parse_mode=None, **kwargs):
    if message_obj is None or (text is None and not file_path):
        return None
    dialog_id = _dialog_of(message_obj)
    message_id = _message_id(message_obj)
    if not message_id:
        _ayu.log("warn", "edit_message got a message without an id")
        return None
    options = {}
    entities = _entities_out(kwargs.get("entities"))
    if text is None:
        value = str(getattr(getattr(message_obj, "messageOwner", None), "message", "") or "")
        if entities is None:
            entities = _entities_out(getattr(getattr(message_obj, "messageOwner", None), "entities", None))
    else:
        value = str(text)
        if parse_mode:
            value, entities = _parsed(value, parse_mode)
    if entities:
        options["entities"] = entities
    if file_path:
        import _ayu_fs
        options["path"] = _ayu_fs.real(file_path)
        options["spoiler"] = bool(with_spoiler)
    if kwargs.get("searchLinks") is False:
        options["webPreview"] = False
    _ayu.call_async("messages.editDialog", [str(dialog_id), message_id, value, options], None)
    owner = getattr(message_obj, "messageOwner", None)
    if owner is not None and text is not None:
        try:
            owner.message = value
        except Exception:
            pass
    return None


class AccountClient:
    def __init__(self, account=0):
        self.account = account

    def __repr__(self):
        return "AccountClient(" + str(self.account) + ")"

    def __eq__(self, other):
        return isinstance(other, AccountClient) and other.account == self.account

    def __hash__(self):
        return hash(self.account)

    def send_request(self, request, fn=None, **kwargs):
        return send_request(request, fn)

    def send_message(self, params, parse_mode=None):
        return send_message(params, parse_mode)

    def send_text(self, peer, text, parse_mode=None, **kwargs):
        return send_text(peer, text, parse_mode=parse_mode, **kwargs)

    def send_photo(self, peer, file_path, caption="", high_quality=False, parse_mode=None, **kwargs):
        return send_photo(peer, file_path, caption, high_quality, parse_mode=parse_mode, **kwargs)

    def send_document(self, peer, file_path, caption="", parse_mode=None, **kwargs):
        return send_document(peer, file_path, caption, parse_mode=parse_mode, **kwargs)

    def send_video(self, peer, file_path, caption="", parse_mode=None, **kwargs):
        return send_video(peer, file_path, caption, parse_mode=parse_mode, **kwargs)

    def send_audio(self, peer, file_path, caption="", parse_mode=None, **kwargs):
        return send_audio(peer, file_path, caption, parse_mode=parse_mode, **kwargs)

    def edit_message(self, message_obj, text=None, file_path=None, with_spoiler=False, parse_mode=None, **kwargs):
        return edit_message(message_obj, text, file_path, with_spoiler, parse_mode=parse_mode, **kwargs)


def _getter(name):
    source = globals()[name]

    def get(self):
        return source(self.account)
    get.__name__ = name
    get.__qualname__ = "AccountClient." + name
    return get


for _name in ("account_instance", "messages_controller", "contacts_controller", "media_data_controller", "connections_manager", "location_controller", "notifications_controller", "messages_storage", "send_messages_helper", "file_loader", "secret_chat_helper", "download_controller", "notifications_settings", "notification_center", "user_config"):
    setattr(AccountClient, "get_" + _name, _getter("get_" + _name))


def get_client(account=None):
    return AccountClient(account or 0)


class NotificationCenterDelegate(Proxy):
    def __init__(self, fn=None):
        self.fn = fn

    def didReceivedNotification(self, id, account, args=None):
        if self.fn is not None:
            _ayu.guard(self.fn, id, account, args)


def log(*args):
    _ayu.log("info", " ".join(str(a) for a in args))


from android_utils import run_on_ui_thread, copy_to_clipboard


def get_current_dialog_id():
    return _number(_ayu.call_quiet("messages.currentDialog") or 0)


def show_error_bulletin(text, *args):
    from ui.bulletin import BulletinHelper
    BulletinHelper.show_error(str(getattr(text, "text", text)))


def _prepare_document(*args, **kwargs):
    return None


def __getattr__(name):
    if name == "MessageObject" or name == "SendMessageParams":
        import _ayu_tg
        return getattr(_ayu_tg, name)
    raise AttributeError(name)
