import base64
import json
import keyword
import re
import types
import _ayu
import _ayu_codec
import _ayu_java

_classes = {}
_outer = {}
_unions = {}
_missing = set()
_EXACT = ("Update",)
_JAVA = {"long": "_long", "persistent": "is_persistent", "public": "isPublic", "default": "isDefault", "static": "isStatic", "private": "isPrivate", "final": "isFinal", "short": "isShort", "new": "isNew"}
_LINKED = {"photo", "sizes", "thumbs", "video_sizes", "video_thumbs", "chat_photo", "profile_photo", "personal_photo", "fallback_photo"}


def available():
    return _ayu_codec.available()


def _b64(data):
    return base64.b64encode(bytes(data)).decode("ascii")


def _unb64(text):
    return base64.b64decode(text)


def _default(kind):
    if kind in ("int", "long", "flags"):
        return 0
    if kind == "double":
        return 0.0
    if kind in ("bool", "true"):
        return False
    return None


def _array(raw, item):
    return _ayu_java.ArrayList([_array(value, item) if isinstance(value, (list, tuple)) else _value(value, item) for value in raw])


def _value(raw, kind, item=""):
    if raw is None:
        return None
    if kind == "object":
        return wrap(raw)
    if kind == "vector":
        return _array(raw, item)
    if kind in ("int", "long", "flags"):
        return int(raw)
    if kind == "double":
        return float(raw)
    if kind in ("bool", "true"):
        return raw is True or raw == 1
    if kind in ("bytes", "fixed"):
        return _unb64(raw) if isinstance(raw, str) else bytes(raw)
    return str(raw)


def _renames(fields):
    return {_JAVA.get(name) or name + "_": name for name in fields if name in _JAVA or keyword.iskeyword(name)}


def _link(owner, value):
    for item in value if isinstance(value, list) else (value,):
        if isinstance(item, TLObject):
            item.__dict__["_owner"] = owner


class TLMeta(type):
    def __getattr__(cls, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name == "constructor":
            value = cls.__dict__.get("_id", 0)
            return value - 4294967296 if value > 2147483647 else value
        if name == "TLdeserialize":
            return deserialize
        if name in ("getClass", "class_"):
            return lambda *args: _ayu_java.class_of(cls)
        found = _nested(cls.__name__, name)
        if found is not None:
            return found
        raise AttributeError("type object '" + cls.__name__ + "' has no attribute '" + name + "'")

    def __repr__(cls):
        return "<class '" + str(cls.__dict__.get("_path") or cls.__name__) + "'>"


class TLObject(metaclass=TLMeta):
    _path = "org.telegram.tgnet.TLObject"
    _name = ""
    _type = ""
    _id = 0
    _abstract = True
    _method = False
    _fields = {}
    _renamed = {}

    def __init__(self, *args, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)

    def __getattr__(self, name):
        if name.startswith("_") or name in ("getClass",):
            if name == "getClass":
                return lambda: _ayu_java.class_of(type(self))
            if name != "_long":
                raise AttributeError(name)
        cls = type(self)
        info = cls._fields.get(name)
        raw = self.__dict__.get("_raw")
        if info is not None:
            if raw is not None:
                value = raw.get(name)
                if value is not None:
                    value = _value(value, info[0], info[1])
                    if name in _LINKED:
                        _link(self, value)
                    self.__dict__[name] = value
                    return value
            if info[0] == "vector":
                value = _ayu_java.ArrayList()
                self.__dict__[name] = value
                return value
            if info[0] == "string" and raw is not None and not info[3]:
                return ""
            return _default(info[0])
        if name in cls._renamed:
            return getattr(self, cls._renamed[name])
        extra = _extras(cls._type).get(name, _MISSING)
        if extra is not _MISSING:
            if callable(extra):
                return extra(self)
            return extra
        if not cls._method and cls._type and cls._type not in _EXACT:
            info = union(cls._type).get(name)
            if info is not None:
                if info[0] == "vector":
                    value = _ayu_java.ArrayList()
                    self.__dict__[name] = value
                    return value
                return _default(info[0])
        raise AttributeError("'" + cls.__name__ + "' object has no attribute '" + name + "'")

    def getObjectSize(self):
        return len(serialize(self))

    def serializeToStream(self, stream):
        stream.writeBytes(serialize(self))

    def freeResources(self):
        pass

    def hashCode(self):
        return id(self) & 0x7fffffff

    def equals(self, other):
        return self is other

    def toString(self):
        return str(self)

    def __repr__(self):
        return type(self).__name__ + "(" + _short(self) + ")"

    def __str__(self):
        return self.__repr__()


_MISSING = object()


def _short(value):
    parts = []
    size = 0
    for key, item in to_dict(value, 2).items():
        if key == "_":
            continue
        text = key + "=" + repr(item)
        size += len(text)
        if size > 1500:
            parts.append("...")
            break
        parts.append(text)
    return ", ".join(parts)


def _message_dialog(message):
    return _peer_dialog(message.peer_id)


def _peer_dialog(peer):
    if peer is None:
        return 0
    if getattr(peer, "channel_id", 0):
        return -peer.channel_id
    if getattr(peer, "chat_id", 0):
        return -peer.chat_id
    return getattr(peer, "user_id", 0) or 0


def _unread(message):
    dialog = native_object("tg.dialog", str(message.dialog_id))
    return dialog is not None and message.id > (dialog.read_outbox_max_id if message.out else dialog.read_inbox_max_id)


def _given(value, name):
    return (value.__dict__.get("_raw") or {}).get(name)


def _last_seen(status):
    return {"userStatusOffline": lambda: status.was_online, "userStatusRecently": lambda: -100, "userStatusLastWeek": lambda: -101, "userStatusLastMonth": lambda: -102}.get(status._name, lambda: 0)()


def _dialog(dialog):
    folder = getattr(dialog, "folder", None)
    return 0x2000000000000000 | folder.id if folder is not None else _peer_dialog(dialog.peer)


def _participant(value):
    peer = class_for("peerUser")()
    peer.user_id = value.user_id
    return peer


def _placed(size):
    owner = size.__dict__.get("_owner")
    return FileLocation(size, -int(getattr(owner, "id", 0) or 0), ord((size.type or "x")[0]), getattr(owner, "dc_id", 0))


def _portrait(letter):
    return lambda photo: FileLocation(photo, -photo.photo_id, ord(letter), photo.dc_id) if photo.photo_id else None


_PORTRAIT = {"photo_small": _portrait("a"), "photo_big": _portrait("c"), "strippedBitmap": None}
_MESSAGE_EXTRAS = {
    "dialog_id": _message_dialog,
    "unread": _unread,
    "notified": False,
    "via_bot_name": None,
    "videoEditedInfo": None,
    "quick_reply_shortcut": None,
    "send_state": 0,
    "fwd_msg_id": 0,
    "attachPath": "",
    "params": None,
    "random_id": 0,
    "local_id": 0,
    "ttl": lambda message: message.ttl_period or 0,
    "destroyTime": 0,
    "destroyTimeMillis": 0,
    "layer": 0,
    "seq_in": 0,
    "seq_out": 0,
    "with_my_score": False,
    "replyMessage": None,
    "reqId": 0,
    "realId": lambda message: message.id,
    "stickerVerified": 1,
    "isThreadMessage": False,
    "voiceTranscription": None,
    "voiceTranscriptionOpen": False,
    "voiceTranscriptionRated": False,
    "voiceTranscriptionFinal": False,
    "voiceTranscriptionForce": False,
    "voiceTranscriptionId": 0,
    "premiumEffectWasPlayed": False,
    "originalLanguage": None,
    "translatedToLanguage": None,
    "translatedText": None,
    "send_params": None,
    "errorAllowedPriceStars": 0,
    "errorNewPriceStars": 0
}


def _file_reference(document):
    return document.__dict__.get("localPath")


_EXTRAS = {
    "Message": _MESSAGE_EXTRAS,
    "Document": {"localPath": _file_reference, "file_name": lambda document: _document_name(document), "key": None, "iv": None, "version": 0, "user_id": 0, "file_name_fixed": lambda document: _document_name(document)},
    "WebPage": {"displayedText": None},
    "MessageMedia": {"bytes": None, "file": None, "captionLegacy": "", "storyItem": None},
    "UserProfilePhoto": _PORTRAIT,
    "ChatPhoto": _PORTRAIT,
    "Dialog": {"id": _dialog, "last_message_date": lambda dialog: int(_given(dialog, "last_message_date") or 0), "pinnedNum": lambda dialog: int(dialog.pinned), "isFolder": lambda dialog: dialog._name == "dialogFolder"},
    "UserStatus": {"expires": _last_seen},
    "UserFull": {"user": lambda full: native_object("tg.peer", str(full.id))},
    "Chat": {"kicked": False},
    "ReactionCount": {"chosen": lambda count: _given(count, "chosen_order") is not None or "chosen_order" in count.__dict__, "lastDrawnPosition": 0},
    "ChannelParticipant": {"peer": _participant},
    "PhotoSize": {"size": lambda size: max(getattr(size, "sizes", None) or [len(size.bytes or b"")]), "location": _placed},
    "VideoSize": {"location": _placed},
    "StickerSet": {"installed": lambda pack: bool(pack.installed_date)},
    "ForumTopic": {"topMessage": None, "topicStartMessage": None},
    "StoryItem": {"dialogId": 0}
}


def _document_name(document):
    for attribute in document.attributes:
        name = getattr(attribute, "file_name", None)
        if name:
            return name
    return None


def _extras(type_name):
    return _EXTRAS.get(type_name) or {}


def union(type_name):
    found = _unions.get(type_name)
    if found is None:
        found = {name: info for name, *info in _ayu_codec.type_fields(type_name)}
        _unions[type_name] = found
    return found


def _type_class(type_name):
    key = "t:" + type_name
    cls = _classes.get(key)
    if cls is None:
        java = type_name.replace(".", "_")
        cls = TLMeta(java, (TLObject,), {"_path": "org.telegram.tgnet.TLRPC." + java, "_name": "", "_type": type_name, "_abstract": True, "__module__": "org.telegram.tgnet"})
        cls = _classes.setdefault(key, cls)
    return cls


def class_for(name, method=False):
    key = ("m:" if method else "c:") + name
    cls = _classes.get(key)
    if cls is None:
        schema = _ayu_codec.load()
        entry = schema.methods.get(name) if method else schema.entry(name)
        if entry is None:
            return None
        java = "TL_" + name.replace(".", "_")
        fields = {field: tuple(info) for field, *info in (item.describe() for item in entry.fields)}
        base = TLObject if entry.method else _type_class(entry.type)
        cls = TLMeta(java, (base,), {"_path": "org.telegram.tgnet.TLRPC." + java, "_name": name, "_type": "" if entry.method else entry.type, "_result": entry.type, "_id": entry.id, "_abstract": False, "_method": entry.method, "_fields": fields, "_renamed": _renames(fields), "__module__": "org.telegram.tgnet"})
        cls = _classes.setdefault(key, cls)
    return cls


def _legacy(java):
    key = "l:" + java
    cls = _classes.get(key)
    if cls is None:
        cls = TLMeta(java, (TLObject,), {"_path": "org.telegram.tgnet.TLRPC." + java, "_name": "", "__module__": "org.telegram.tgnet"})
        cls = _classes.setdefault(key, cls)
    return cls


class FileLocation(TLObject):
    _path = "org.telegram.tgnet.TLRPC.TL_fileLocationToBeDeprecated"
    _type = "FileLocation"
    _abstract = False

    def __init__(self, owner=None, volume=0, local=0, center=0):
        self._owner = owner
        self.volume_id, self.local_id, self.dc_id = volume, local, center
        self.secret, self.file_reference, self.key, self.iv = 0, None, None, None


_outer["TLRPC.TL_fileLocationToBeDeprecated"] = _outer["TLRPC.FileLocation"] = _outer["TLRPC.TL_fileLocation"] = FileLocation


class Vector(TLObject):
    _path = "org.telegram.tgnet.Vector"

    def __init__(self, objects=None):
        self.objects = _ayu_java.ArrayList(objects or [])

    def toIntArray(self):
        return _ayu_java.ArrayList([int(getattr(item, "value", item)) for item in self.objects])

    toLongArray = toIntArray


def _nested(outer, name):
    if not available() or name.startswith("_"):
        return None
    key = outer + "." + name
    if key in _outer:
        return _outer[key]
    found = None
    if name in ("Vector", "TL_vector"):
        found = Vector
    elif name == "TLObject":
        found = TLObject
    else:
        known = _ayu_codec.find(name, "" if outer in ("TLRPC", "") else outer)
        if known is not None:
            full, abstract, legacy = known
            if legacy:
                found = _legacy(name)
            elif abstract:
                found = _type_class(full)
            else:
                found = class_for(full, _ayu_codec.is_method(full))
    if found is not None:
        _outer[key] = found
    return found


class _Namespace(types.ModuleType):
    def __init__(self, path):
        super().__init__(path)
        self.__path__ = []
        self._short = path.rsplit(".", 1)[-1]

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name == "LAYER":
            return int(_ayu.host().get("layer") or 0)
        found = _nested(self._short, name)
        if found is not None:
            return found
        label = self._short + "." + name
        if label not in _missing:
            _missing.add(label)
            _ayu.log("warn", label + " is not in the Telegram API of this build")
        return _ayu_java.phantom(self.__name__ + "." + name)

    def getClass(self):
        return _ayu_java.class_of(self)


_namespaces = {}


def namespace(path):
    found = _namespaces.get(path)
    if found is None:
        found = _Namespace(path)
        _namespaces[path] = found
    return found


def wrap(raw):
    if raw is None:
        return None
    if raw is True:
        return class_for("boolTrue")()
    if raw is False:
        return class_for("boolFalse")()
    if isinstance(raw, (list, tuple)):
        return Vector([item if isinstance(item, (int, str, float, bytes)) else wrap(item) for item in raw])
    if not isinstance(raw, dict):
        return raw
    name = str(raw.get("_") or "")
    cls = class_for(name)
    if cls is None:
        cls = class_for(name, True)
    if cls is None:
        raise RuntimeError("unknown TL object " + name)
    value = cls.__new__(cls)
    value.__dict__["_raw"] = raw
    return value


def build(data):
    return wrap(data)


def _out(value, kind, item):
    if kind == "vector":
        if isinstance(value, Vector):
            value = value.objects
        return [_out(entry, "vector", item) if isinstance(entry, (list, tuple)) and item != "object" else _out(entry, item, item) for entry in value]
    if isinstance(value, TLObject):
        if kind == "bool":
            return value._name == "boolTrue"
        return value._plain()
    if kind in ("int", "long", "flags"):
        return int(value)
    if kind == "double":
        return float(value)
    if kind in ("bool", "true"):
        return bool(value)
    if kind == "string":
        if isinstance(value, (bytes, bytearray)):
            return bytes(value).decode("utf-8", "replace")
        return str(value)
    if kind in ("bytes", "fixed"):
        if isinstance(value, str):
            value = value.encode("utf-8")
        if hasattr(value, "array"):
            value = value.array()
        if isinstance(value, (list, tuple)):
            value = bytes([int(entry) & 255 for entry in value])
        return bytes(value)
    if value is True or value is False:
        return value
    raise RuntimeError("expected a TL object, got " + type(value).__name__)


def _plain(self):
    cls = type(self)
    if cls._abstract:
        raise RuntimeError(cls.__name__ + " is abstract and cannot be sent")
    data = self.__dict__
    for alias, name in cls._renamed.items():
        if alias in data:
            data[name] = data.pop(alias)
    raw = data.get("_raw")
    fields = cls._fields
    old = {}
    new = {}
    touched = False
    for name, info in fields.items():
        if name in data:
            touched = True
        if info[0] == "flags":
            before = int(raw.get(name) or 0) if raw is not None else 0
            old[name] = before
            new[name] = int(data.get(name, before) or 0)
    if raw is not None and not touched:
        return raw
    out = dict(raw) if raw is not None else {}
    for name, info in fields.items():
        kind, item, inner, flag, bit = info
        mask = 1 << bit if flag else 0
        forced = bool(flag) and bool(new.get(flag, 0) & mask) and not (old.get(flag, 0) & mask)
        dropped = bool(flag) and kind != "true" and bool(old.get(flag, 0) & mask) and not (new.get(flag, 0) & mask)
        present = raw is not None and raw.get(name) is not None
        if dropped:
            if name in data and data[name] not in (None, 0, "") and not present:
                out[name] = _out(data[name], kind, item)
            else:
                out.pop(name, None)
            continue
        if name not in data:
            if forced and not present and kind not in ("object", "true"):
                out[name] = {"vector": [], "string": "", "bytes": b"", "fixed": b""}.get(kind, _default(kind))
            continue
        value = data[name]
        if value is None or _phantom(value):
            out.pop(name, None)
            continue
        if flag:
            keep = forced or present or bool(new.get(flag, 0) & mask)
            if kind == "true":
                if value:
                    out[name] = True
                else:
                    out.pop(name, None)
                continue
            if kind == "vector":
                if not keep and len(value) == 0:
                    continue
            elif kind != "object" and not keep and value in (0, "", b"", False):
                continue
        out[name] = _out(value, kind, item)
    out["_"] = cls._name
    return out


TLObject._plain = _plain


def _phantom(value):
    return isinstance(value, (_ayu_java.Phantom, _ayu_java.PhantomMeta))


def _fill_random(request):
    info = type(request)._fields.get("random_id")
    if info is None:
        return
    if info[0] == "long":
        if not request.random_id:
            request.random_id = random_long()
    elif info[0] == "vector" and info[1] == "long" and "id" in type(request)._fields:
        while len(request.random_id) < len(request.id):
            request.random_id.add(random_long())


def random_long():
    import random
    return random.getrandbits(62) + 1


def _request_bytes(request):
    if not isinstance(request, TLObject) or not type(request)._method:
        raise RuntimeError(type(request).__name__ + " is not a Telegram request")
    return _ayu_codec.encode_request(_plain(request))


def encode_request(request):
    return _b64(_request_bytes(request))


def encode(value):
    return _b64(_ayu_codec.encode(value._plain()))


def encode_result(method, value):
    if isinstance(value, Vector):
        result = _ayu_codec.load().method(method).result
        kind = _ayu_codec.NAMES[result.item.kind] if result.item is not None else "object"
        plain = [_out(item, kind, kind) for item in value.objects]
    elif value is True or value is False:
        plain = value
    elif value._name in ("boolTrue", "boolFalse"):
        plain = value._name == "boolTrue"
    else:
        plain = value._plain()
    return _b64(_ayu_codec.encode_result(method, plain))


def decode_request(data):
    return wrap_method(_ayu_codec.decode_request(data))


def wrap_method(raw):
    cls = class_for(raw["_"], True)
    value = cls.__new__(cls)
    value.__dict__["_raw"] = raw
    return value


def decode_result(method, data):
    return wrap(_ayu_codec.decode_result(method, data))


def decode(data):
    return wrap(_ayu_codec.decode(data))


def serialize(value):
    if type(value)._method:
        return _request_bytes(value)
    return _ayu_codec.encode(value._plain())


def deserialize(stream, constructor=None, exception=False):
    data = stream.remaining_bytes() if hasattr(stream, "remaining_bytes") else bytes(stream)
    if constructor is not None:
        data = (int(constructor) & 0xffffffff).to_bytes(4, "little") + bytes(data)
    try:
        value = decode(bytes(data))
    except Exception:
        if exception:
            raise
        return None
    if hasattr(stream, "advance"):
        stream.advance(len(serialize(value)) - (4 if constructor is not None else 0))
    return value


def native_object(method, *args):
    try:
        return wrap(_ayu.call(method, *args))
    except Exception as error:
        _ayu.log("warn", method + ": " + str(error))
        return None


def native_objects(method, *args):
    try:
        value = _ayu.call(method, *args)
    except Exception as error:
        _ayu.log("warn", method + ": " + str(error))
        return _ayu_java.ArrayList()
    out = _ayu_java.ArrayList()
    for item in value or ():
        if item is not None:
            out.append(wrap(item))
    return out


def error(code, text):
    value = class_for("error")()
    value.code = int(code or 0)
    value.text = str(text or "")
    return value


_DELETIONS = ("messages.deleteMessages", "channels.deleteMessages")


def _effects(method, request):
    out = {}
    if "channel" in type(request)._fields:
        channel = getattr(request.channel, "channel_id", 0) or 0
        if channel:
            out["channelId"] = str(channel)
    if method in _DELETIONS:
        out["deleted"] = [int(item) for item in request.id]
    return out


def _sent(request, short):
    message = class_for("message")()
    me = _ayu.state["me"]
    peer = request.peer
    name = type(peer)._name
    own = class_for("peerUser")(user_id=me)
    if name in ("inputPeerChannel", "inputPeerChat"):
        kind = "channel" if name == "inputPeerChannel" else "chat"
        message.peer_id = class_for("peerChannel" if kind == "channel" else "peerChat")(**{kind + "_id": getattr(peer, kind + "_id")})
    else:
        message.peer_id = own if name == "inputPeerSelf" else class_for("peerUser")(user_id=peer.user_id)
    message.from_id = own
    message.out = True
    message.id = short.id
    message.date = short.date
    message.message = getattr(request, "message", None) or ""
    message.silent = bool(getattr(request, "silent", False))
    message.noforwards = bool(getattr(request, "noforwards", False))
    message.invert_media = bool(getattr(request, "invert_media", False))
    for entity in short.entities or getattr(request, "entities", None) or ():
        if type(entity)._name != "inputMessageEntityMentionName":
            message.entities.add(entity)
    if short.media is not None:
        message.media = short.media
    if short.ttl_period:
        message.ttl_period = short.ttl_period
    reply = getattr(request, "reply_to", None)
    if reply is not None and type(reply)._name == "inputReplyToMessage":
        header = class_for("messageReplyHeader")()
        header.reply_to_msg_id = reply.reply_to_msg_id
        if reply.top_msg_id:
            header.reply_to_top_id = reply.top_msg_id
            header.forum_topic = name == "inputPeerChannel"
        if reply.quote_text:
            header.quote = True
            header.quote_text = reply.quote_text
            header.quote_offset = reply.quote_offset or 0
        message.reply_to = header
    update = class_for("updateNewChannelMessage" if name == "inputPeerChannel" else "updateNewMessage")()
    update.message = message
    update.pts = short.pts
    update.pts_count = short.pts_count
    return _container([update], short.date)


def _apply_sent(request, response):
    if type(response)._name != "updateShortSentMessage" or "peer" not in type(request)._fields:
        return
    _ayu.call_async("tl.process", [encode(_sent(request, response))])


def invoke(request, callback=None, options=None):
    if not available():
        raise RuntimeError("Telegram API schema is missing from this build")
    _fill_random(request)
    method = type(request)._name
    data = encode_request(request)
    options = dict(options or {})
    options.update(_effects(method, request))

    def done(value, failure=None):
        response = None
        problem = None
        if failure:
            problem = error(-1000, failure)
        elif isinstance(value, dict) and value.get("data") is not None:
            try:
                response = decode_result(method, value["data"])
                _apply_sent(request, response)
            except Exception as reason:
                _ayu.report(reason, method)
                problem = error(-1000, str(reason))
        else:
            value = value if isinstance(value, dict) else {}
            problem = error(value.get("code") or -1000, value.get("text") or "UNKNOWN_ERROR")
        if callback is not None:
            _ayu.guard(callback, response, problem)
    return _ayu.call_async("tl.invoke", [method, data, options], done)


def to_dict(value, depth=16):
    if isinstance(value, Vector):
        return [to_dict(item, depth - 1) for item in value.objects]
    if isinstance(value, TLObject):
        out = {"_": type(value).__name__}
        if depth <= 0:
            return out
        raw = value.__dict__.get("_raw")
        for name, info in type(value)._fields.items():
            if info[0] == "flags":
                continue
            if name not in value.__dict__ and (raw is None or raw.get(name) is None):
                continue
            item = getattr(value, name)
            if item is None or item is False or (info[0] == "vector" and len(item) == 0):
                continue
            out[name] = to_dict(item, depth - 1)
        return out
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, dict):
        return {str(key): to_dict(item, depth - 1) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_dict(item, depth - 1) for item in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


class SerializedData:
    _path = "org.telegram.tgnet.SerializedData"

    def __init__(self, value=None, *args):
        self.buffer = bytearray()
        self.position_ = 0
        if isinstance(value, (bytes, bytearray)):
            self.buffer = bytearray(value)
        elif isinstance(value, (list, tuple)):
            self.buffer = bytearray([int(item) & 255 for item in value])

    def writeBytes(self, data, *args):
        self.buffer.extend(bytes(data))

    def writeInt32(self, value, *args):
        self.buffer.extend((int(value) & 0xffffffff).to_bytes(4, "little"))

    def writeInt64(self, value, *args):
        self.buffer.extend((int(value) & 0xffffffffffffffff).to_bytes(8, "little"))

    def writeBool(self, value, *args):
        self.writeInt32(0x997275b5 if value else 0xbc799737)

    def writeByte(self, value, *args):
        self.buffer.append(int(value) & 255)

    def writeDouble(self, value, *args):
        import struct
        self.buffer.extend(struct.pack("<d", float(value)))

    def writeString(self, value, *args):
        self.writeByteArray(str(value or "").encode("utf-8"))

    def writeByteArray(self, value, *args):
        value = bytes(value)
        head = bytes([len(value)]) if len(value) < 254 else b"\xfe" + len(value).to_bytes(3, "little")
        self.buffer.extend(head + value + b"\0" * ((4 - (len(head) + len(value)) % 4) % 4))

    def _take(self, count):
        if self.position_ + count > len(self.buffer):
            raise RuntimeError("read past the end of data")
        value = bytes(self.buffer[self.position_:self.position_ + count])
        self.position_ += count
        return value

    def readInt32(self, *args):
        value = int.from_bytes(self._take(4), "little")
        return value - 4294967296 if value > 2147483647 else value

    def readInt64(self, *args):
        value = int.from_bytes(self._take(8), "little")
        return value - 18446744073709551616 if value > 9223372036854775807 else value

    def readBool(self, *args):
        return (self.readInt32() & 0xffffffff) == 0x997275b5

    def readByte(self, *args):
        return self._take(1)[0]

    def readDouble(self, *args):
        import struct
        return struct.unpack("<d", self._take(8))[0]

    def readByteArray(self, *args):
        length = self._take(1)[0]
        head = 1
        if length >= 254:
            length = int.from_bytes(self._take(3), "little")
            head = 4
        value = self._take(length)
        self._take(min((4 - (head + length) % 4) % 4, len(self.buffer) - self.position_))
        return value

    def readString(self, *args):
        return self.readByteArray().decode("utf-8", "replace")

    def readBytes(self, target, *args):
        value = self._take(len(target))
        for index in range(len(target)):
            target[index] = value[index]

    def readData(self, count, *args):
        return self._take(int(count))

    def remaining(self):
        return len(self.buffer) - self.position_

    def remaining_bytes(self):
        return bytes(self.buffer[self.position_:])

    def advance(self, count):
        self.position_ = min(len(self.buffer), self.position_ + int(count))

    def length(self):
        return len(self.buffer)

    limit = length

    def position(self, *args):
        if args:
            self.position_ = int(args[0])
        return self.position_

    getPosition = position

    def rewind(self):
        self.position_ = 0

    def skip(self, count):
        self.advance(count)

    def toByteArray(self):
        return bytes(self.buffer)

    def cleanup(self):
        self.buffer = bytearray()

    reuse = cleanup


NativeByteBuffer = SerializedData


def _strategy(result):
    value = getattr(result, "strategy", None)
    return str(getattr(value, "value", value) or "default").lower()


def matches(kind, name):
    found = None
    priority = None
    for hook in _ayu.state["tl_hooks"]:
        names = hook[kind]
        if name in names and (priority is None or hook["priority"] > priority):
            found = hook
            priority = hook["priority"]
    return found


def hook_name(hook, name):
    java = "TL_" + name.replace(".", "_")
    if hook is None or hook["substring"]:
        return java
    return hook["name"]


def register_hook(name, match_substring=False, priority=0):
    if not available():
        return False
    entry = {
        "name": str(name),
        "substring": bool(match_substring),
        "priority": int(priority or 0),
        "requests": set(_ayu_codec.match_methods(str(name), bool(match_substring))),
        "updates": set(_ayu_codec.match_types(str(name), bool(match_substring), ("Update",))),
        "containers": set(_ayu_codec.match_types(str(name), bool(match_substring), ("Updates",)))
    }
    hooks = [hook for hook in _ayu.state["tl_hooks"] if hook["name"] != entry["name"]]
    hooks.append(entry)
    _ayu.state["tl_hooks"] = hooks
    publish()
    return bool(entry["requests"] or entry["updates"] or entry["containers"])


def remove_hook(name):
    _ayu.state["tl_hooks"] = [hook for hook in _ayu.state["tl_hooks"] if hook["name"] != str(name)]
    publish()


def _overrides(name):
    import base_plugin
    plugin = _ayu.state.get("plugin_class")
    if plugin is None:
        return True
    return getattr(plugin, name, None) is not getattr(base_plugin.BasePlugin, name, None)


SHORT = {"updateShortMessage": "updateNewMessage", "updateShortChatMessage": "updateNewMessage"}


HEAVY = ("upload.saveFilePart", "upload.saveBigFilePart", "upload.getFile", "upload.getCdnFile", "upload.getWebFile", "upload.getFileHashes", "updates.getDifference", "updates.getChannelDifference", "updates.getState")


def mentioned(kind):
    names = set()
    source = _ayu.state.get("source") or ""
    for found in set(re.findall(r"TL_(?:[a-z]+\.TL_)?\w+", source)):
        parts = found.split(".")
        for text in (found, parts[-1]):
            names |= set(_ayu_codec.match_methods(text) if kind == "requests" else _ayu_codec.match_types(text, False, ("Update",)))
        if len(parts) == 2 and kind == "requests":
            found = _ayu_codec.find(parts[1], parts[0])
            if found is not None and _ayu_codec.is_method(found[0]):
                names.add(found[0])
    return names


def publish():
    if not _ayu.host().get("tl") or not available():
        return
    requests = set()
    updates = set()
    for hook in _ayu.state["tl_hooks"]:
        requests |= hook["requests"]
        updates |= hook["updates"]
        updates |= hook["containers"]
    for observer in _ayu.state["tl_observers"]:
        updates |= set(observer[0])
    if _ayu.state["tl_container_hooks"]:
        wanted = mentioned("updates")
        updates |= wanted if wanted else set(("*",))
    if "updateNewMessage" in updates:
        updates |= set(SHORT)
    extra = set(_ayu.state["tl_method_hooks"])
    if "*" in extra:
        wanted = mentioned("requests")
        if wanted:
            extra |= wanted
            extra.discard("*")
    _ayu.call_quiet("tl.hooks", {
        "pre": sorted(requests | extra) if _overrides("pre_request_hook") else sorted(extra),
        "post": sorted(requests) if _overrides("post_request_hook") else [],
        "skip": list(HEAVY) if "*" in extra else [],
        "updates": sorted(updates)
    })


def _reply(action, data=None, **extra):
    out = {"action": action}
    if data is not None:
        out["data"] = data
    out.update(extra)
    return json.dumps(out)


def dispatch_request(name, data):
    plugin = _ayu.state.get("plugin")
    if plugin is None:
        return _reply("keep")
    request = decode_request(data)
    callbacks = _ayu.state["tl_method_hooks"]
    for hook in list(callbacks.get(name) or []) + list(callbacks.get("*") or []):
        verdict = _ayu.guard(hook, request)
        if verdict == "cancel":
            return _reply("cancel")
        if isinstance(verdict, tuple) and verdict[0] == "answer":
            response, problem = verdict[1], verdict[2]
            if isinstance(response, TLObject):
                return _reply("answer", encode_result(name, response))
            return _reply("error", code=int(getattr(problem, "code", 0) or 400), text=str(getattr(problem, "text", "") or "CANCELLED"))
        if isinstance(verdict, TLObject):
            request = verdict
    hook = matches("requests", name)
    if hook is not None and _overrides("pre_request_hook"):
        result = _ayu.guard(plugin.pre_request_hook, hook_name(hook, name), _ayu.state["account"], request)
        if result is not None:
            strategy = _strategy(result)
            if strategy == "cancel":
                return _reply("cancel")
            if strategy in ("modify", "modify_final") and isinstance(getattr(result, "request", None), TLObject):
                request = result.request
    if "_raw" in request.__dict__ and len(request.__dict__) == 1:
        return _reply("keep")
    updated = encode_request(request)
    if updated == data:
        return _reply("keep")
    return _reply("replace", updated)


def dispatch_response(name, data, code, text):
    plugin = _ayu.state.get("plugin")
    hook = matches("requests", name)
    if plugin is None or hook is None or not _overrides("post_request_hook"):
        return _reply("keep")
    response = decode_result(name, data) if data else None
    problem = error(code, text) if not data else None
    result = _ayu.guard(plugin.post_request_hook, hook_name(hook, name), _ayu.state["account"], response, problem)
    if result is not None:
        strategy = _strategy(result)
        if strategy == "cancel":
            return _reply("cancel")
        if strategy in ("modify", "modify_final"):
            changed = getattr(result, "response", None)
            failure = getattr(result, "error", None)
            if isinstance(changed, TLObject):
                response = changed
            elif failure is not None:
                return _reply("error", code=int(getattr(failure, "code", 0) or 0), text=str(getattr(failure, "text", "") or ""))
    if response is None or ("_raw" in response.__dict__ and len(response.__dict__) == 1):
        return _reply("keep")
    updated = encode_result(name, response)
    if updated == data:
        return _reply("keep")
    return _reply("replace", updated)


def _neutral(update):
    fields = type(update)._fields
    if "pts" not in fields or "pts_count" not in fields:
        return None
    channel = 0
    if "channel_id" in fields:
        channel = update.channel_id
    elif "Channel" in type(update)._name:
        message = getattr(update, "message", None)
        channel = getattr(getattr(message, "peer_id", None), "channel_id", 0) or 0
    value = class_for("updateDeleteChannelMessages" if channel else "updateDeleteMessages")()
    if channel:
        value.channel_id = channel
    value.pts = update.pts
    value.pts_count = update.pts_count
    return value


def _position(update):
    neutral = _neutral(update)
    return None if neutral is None else (getattr(neutral, "channel_id", 0) or 0, neutral.pts, neutral.pts_count)


def _preserve(before, container):
    if type(container)._name not in ("updates", "updatesCombined"):
        return
    current = container.updates
    if len(current) == len(before) and all(left is right for left, right in zip(before, current)):
        return
    alive = set(id(update) for update in current)
    known = set(_position(update) for update in current)
    for index, update in enumerate(before):
        if id(update) in alive:
            continue
        position = _position(update)
        if position is None or position in known:
            continue
        current.insert(min(index, len(current)), _neutral(update))


def expand_short(container):
    name = type(container)._name
    message = class_for("message")()
    me = _ayu.state["me"]
    message.flags = container.flags
    for field in ("out", "mentioned", "media_unread", "silent", "id", "message", "date", "fwd_from", "via_bot_id", "reply_to", "ttl_period"):
        value = getattr(container, field)
        if value not in (None, 0, False):
            setattr(message, field, value)
    message.message = container.message
    for entity in container.entities:
        message.entities.add(entity)
    peer = class_for("peerUser")
    if name == "updateShortMessage":
        message.peer_id = peer(user_id=container.user_id)
        message.from_id = peer(user_id=me if container.out else container.user_id)
    else:
        message.peer_id = class_for("peerChat")(chat_id=container.chat_id)
        message.from_id = peer(user_id=container.from_id)
    message.flags = 0
    update = class_for("updateNewMessage")()
    update.message = message
    update.pts = container.pts
    update.pts_count = container.pts_count
    return update


def _observe(name, update):
    for names, callback in list(_ayu.state["tl_observers"]):
        if name in names:
            _ayu.guard(callback, update)


def _run_update(plugin, update):
    name = type(update)._name
    hook = matches("updates", name)
    if hook is None or not _overrides("on_update_hook"):
        return update, False
    result = _ayu.guard(plugin.on_update_hook, hook_name(hook, name), _ayu.state["account"], update)
    if result is None:
        return update, False
    strategy = _strategy(result)
    if strategy == "cancel":
        return None, True
    if strategy in ("modify", "modify_final") and isinstance(getattr(result, "update", None), TLObject):
        return result.update, result.update is not update
    return update, False


def dispatch_updates(data):
    plugin = _ayu.state.get("plugin")
    if plugin is None:
        return _reply("keep")
    container = decode(data)
    name = type(container)._name
    observers = list(_ayu.state["tl_container_hooks"])
    before = list(container.updates) if observers and name in ("updates", "updatesCombined") else []
    for callback in observers:
        verdict = _ayu.guard(callback, container)
        if verdict == "cancel":
            replacement = _cancelled(container)
            return _reply("drop") if replacement is None else _reply("replace", encode(replacement))
        if isinstance(verdict, TLObject):
            container = verdict
            name = type(container)._name
    if before:
        _preserve(before, container)
    hook = matches("containers", name)
    if hook is not None:
        handler = None
        if _overrides("on_updates_hook"):
            handler = plugin.on_updates_hook
        elif _overrides("on_update_hook") and name in SHORT:
            handler = plugin.on_update_hook
        if handler is not None:
            result = _ayu.guard(handler, hook_name(hook, name), _ayu.state["account"], container)
            if result is not None:
                strategy = _strategy(result)
                if strategy == "cancel":
                    replacement = _cancelled(container)
                    return _reply("drop") if replacement is None else _reply("replace", encode(replacement))
                if strategy in ("modify", "modify_final"):
                    changed = getattr(result, "updates", None) or getattr(result, "update", None)
                    if isinstance(changed, TLObject) and type(changed)._type == "Updates":
                        container = changed
                        name = type(container)._name
    forced = False
    if name in SHORT:
        wanted = matches("updates", SHORT[name]) is not None or any(SHORT[name] in item[0] for item in _ayu.state["tl_observers"])
        if wanted:
            update = expand_short(container)
            before = encode(update)
            changed, forced = _run_update(plugin, update)
            if changed is None:
                container = _container([_neutral(update)], container.date)
            else:
                _observe(SHORT[name], changed)
                if encode(changed) != before:
                    container = _container([changed], container.date)
            forced = True
    elif name == "updateShort":
        update = container.update
        changed, forced = _run_update(plugin, update)
        if changed is None:
            replacement = _neutral(update)
            if replacement is None:
                return _reply("drop")
            container.update = replacement
        else:
            _observe(type(changed)._name, changed)
            if changed is not update:
                container.update = changed
    elif name in ("updates", "updatesCombined"):
        _remember(container)
        kept = _ayu_java.ArrayList()
        for update in container.updates:
            changed, moved = _run_update(plugin, update)
            forced = forced or moved
            if changed is None:
                changed = _neutral(update)
                if changed is None:
                    continue
            else:
                _observe(type(changed)._name, changed)
            kept.append(changed)
        if forced:
            container.updates = kept
    if "_raw" in container.__dict__ and len(container.__dict__) == 1:
        return _reply("keep")
    updated = encode(container)
    if updated == data:
        return _reply("keep")
    return _reply("replace", updated)


def _remember(container):
    try:
        import _ayu_tg
        _ayu_tg.remember(container.users, container.chats)
    except Exception as reason:
        _ayu.log("warn", str(reason))


def _container(updates, date):
    value = class_for("updates")()
    value.updates = _ayu_java.ArrayList([update for update in updates if update is not None])
    value.date = date or 0
    return value


def _cancelled(container):
    name = type(container)._name
    if name in SHORT:
        return _container([_neutral(expand_short(container))], container.date)
    if name == "updateShort":
        replacement = _neutral(container.update)
        if replacement is None:
            return None
        return _container([replacement], container.date)
    if name in ("updates", "updatesCombined"):
        container.updates = _ayu_java.ArrayList([item for item in (_neutral(update) for update in container.updates) if item is not None])
        return container
    return container
