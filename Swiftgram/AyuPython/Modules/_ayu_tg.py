import threading
import _ayu
import _ayu_fs
import _ayu_java
import _ayu_tl
from _ayu_threads import same
from _ayu_java import JavaObject, ArrayList, HashMap, notify, run_callable, is_phantom, provide, register, phantom, real, implements

_users = {}
_chats = {}
_pending_files = {}


def _forget():
    _users.clear()
    _chats.clear()


def _abandon(space):
    for name, owner in list(_pending_files.items()):
        if owner is space:
            _pending_files.pop(name, None)


_ayu.resetters.append(_forget)
_ayu.closers.append(_abandon)


def tl(name):
    return _ayu_tl.class_for(name)


def make(name, method=False, /, **fields):
    cls = _ayu_tl.class_for(name, method)
    if cls is None:
        raise RuntimeError(name + " is missing from the Telegram schema")
    value = cls()
    for key, item in fields.items():
        setattr(value, key, item)
    return value


def remember(users=(), chats=()):
    for user in users or ():
        if user is not None and getattr(user, "id", 0) and not getattr(user, "min", False):
            _users[int(user.id)] = user
    for chat in chats or ():
        if chat is not None and getattr(chat, "id", 0) and not getattr(chat, "min", False):
            _chats[int(chat.id)] = chat
    if len(_users) > 4000:
        _users.clear()
    if len(_chats) > 2000:
        _chats.clear()


def number(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def user_of(user_id):
    user_id = number(user_id)
    if user_id <= 0:
        return None
    found = _users.get(user_id)
    if found is None:
        found = _ayu_tl.native_object("tg.peer", str(user_id))
        if found is not None:
            _users[user_id] = found
    return found


def chat_of(chat_id):
    chat_id = abs(number(chat_id))
    if not chat_id:
        return None
    found = _chats.get(chat_id)
    if found is None:
        found = _ayu_tl.native_object("tg.peer", str(-chat_id))
        if found is not None:
            _chats[chat_id] = found
    return found


def peer_of(dialog_id):
    dialog_id = number(dialog_id)
    return user_of(dialog_id) if dialog_id > 0 else chat_of(-dialog_id)


def named(username):
    wanted = str(username or "").strip().lstrip("@").lower()
    if not wanted:
        return None
    for found in list(_users.values()) + list(_chats.values()):
        names = [getattr(found, "username", None)] + [getattr(item, "username", None) for item in getattr(found, "usernames", None) or ()]
        if wanted in [str(item).lower() for item in names if item]:
            return found
    found = _ayu_tl.native_object("tg.search", wanted)
    if found is not None and getattr(type(found), "_type", "") == "User":
        remember([found])
    elif found is not None:
        remember((), [found])
    return found


def is_channel(chat):
    return getattr(type(chat), "_name", "") in ("channel", "channelForbidden")


def dialog_id_of(value):
    if value is None:
        return 0
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, MessageObject):
        return value.getDialogId()
    for field, sign in (("user_id", 1), ("chat_id", -1), ("channel_id", -1)):
        found = number(getattr(value, field, 0) or 0)
        if found:
            return found * sign
    kind = getattr(type(value), "_type", "")
    if kind == "User":
        return number(value.id)
    if kind == "Chat":
        return -number(value.id)
    if getattr(type(value), "_name", "") == "inputPeerSelf":
        return _ayu.state["me"]
    return number(getattr(value, "id", 0) or 0)


def input_peer(value):
    if value is None:
        return make("inputPeerEmpty")
    kind = getattr(type(value), "_type", "")
    if kind == "InputPeer":
        return value
    dialog_id = dialog_id_of(value)
    if dialog_id == _ayu.state["me"]:
        return make("inputPeerSelf") if not dialog_id else make("inputPeerUser", user_id=dialog_id, access_hash=number(getattr(user_of(dialog_id), "access_hash", 0)))
    source = value if kind in ("User", "Chat") else peer_of(dialog_id)
    if dialog_id > 0:
        return make("inputPeerUser", user_id=dialog_id, access_hash=number(getattr(source, "access_hash", 0)))
    if dialog_id < 0:
        if source is None or is_channel(source):
            return make("inputPeerChannel", channel_id=-dialog_id, access_hash=number(getattr(source, "access_hash", 0)))
        return make("inputPeerChat", chat_id=-dialog_id)
    return make("inputPeerEmpty")


def input_user(value):
    if getattr(type(value), "_type", "") == "InputUser":
        return value
    dialog_id = dialog_id_of(value)
    if dialog_id and dialog_id == _ayu.state["me"]:
        return make("inputUserSelf")
    if dialog_id <= 0:
        return make("inputUserEmpty")
    source = value if getattr(type(value), "_type", "") == "User" else user_of(dialog_id)
    return make("inputUser", user_id=dialog_id, access_hash=number(getattr(source, "access_hash", 0)))


def input_channel(value):
    if getattr(type(value), "_type", "") == "InputChannel":
        return value
    channel_id = abs(dialog_id_of(value))
    if not channel_id:
        return make("inputChannelEmpty")
    source = value if getattr(type(value), "_type", "") == "Chat" else chat_of(channel_id)
    return make("inputChannel", channel_id=channel_id, access_hash=number(getattr(source, "access_hash", 0)))


def peer_tl(dialog_id):
    dialog_id = number(dialog_id)
    if dialog_id > 0:
        return make("peerUser", user_id=dialog_id)
    chat = chat_of(-dialog_id)
    if chat is None or is_channel(chat):
        return make("peerChannel", channel_id=-dialog_id)
    return make("peerChat", chat_id=-dialog_id)


def invoke(request, callback=None):
    import _ayu_net
    return _ayu_net.send(request, callback)


class DialogObject(JavaObject):
    _path = "org.telegram.messenger.DialogObject"

    @staticmethod
    def isUserDialog(value):
        return number(value) > 0

    @staticmethod
    def isChatDialog(value):
        return number(value) < 0

    @staticmethod
    def isEncryptedDialog(value):
        dialog = number(value)
        if dialog <= 0 or dialog >> 32 & 7 != 3:
            return False
        found = user_of(dialog)
        return found is not None and number(getattr(found, "id", 0) or 0) != dialog

    @staticmethod
    def isFolderDialogId(value):
        return False

    isForum = isFolderDialogId

    @staticmethod
    def getPeerDialogId(peer):
        return dialog_id_of(peer)

    @staticmethod
    def isChannel(value):
        return is_channel(chat_of(-dialog_id_of(value))) if dialog_id_of(value) < 0 else False

    @staticmethod
    def getName(*args):
        value = args[-1]
        found = peer_of(value) if isinstance(value, int) else value
        return UserObject.getUserName(found) if getattr(type(found), "_type", "") == "User" else str(getattr(found, "title", "") or "")

    getDialogTitle = getName

    @staticmethod
    def getPublicUsername(value, *args):
        return UserObject.getPublicUsername(value)

    @staticmethod
    def getEncryptedChatId(value):
        return 0


class UserObject(JavaObject):
    _path = "org.telegram.messenger.UserObject"
    REPLY_BOT = 1271266957
    ANONYMOUS = 2666000
    VERIFY = 489000

    @staticmethod
    def getUserName(user, *args):
        user = user_of(user) if isinstance(user, int) else user
        if user is None or is_phantom(user):
            return "Deleted Account"
        if getattr(user, "deleted", False):
            return "Deleted Account"
        return (str(user.first_name or "") + " " + str(user.last_name or "")).strip()

    @staticmethod
    def getFirstName(user, *args):
        return str(getattr(user, "first_name", "") or getattr(user, "last_name", "") or "") if user is not None else "Deleted Account"

    @staticmethod
    def getForcedFirstName(user):
        return UserObject.getFirstName(user)

    @staticmethod
    def getPublicUsername(user, *args):
        if user is None or is_phantom(user):
            return None
        name = getattr(user, "username", None)
        if name:
            return name
        for item in getattr(user, "usernames", None) or ():
            if item.active:
                return item.username
        return None

    @staticmethod
    def hasPublicUsername(user, username):
        return str(username).lower() in [str(item).lower() for item in [getattr(user, "username", None)] + [entry.username for entry in getattr(user, "usernames", None) or ()] if item]

    @staticmethod
    def isUserSelf(user):
        return user is not None and (bool(getattr(user, "self", False)) or number(getattr(user, "id", 0)) == _ayu.state["me"])

    @staticmethod
    def isBot(user):
        return bool(getattr(user, "bot", False))

    @staticmethod
    def isDeleted(user):
        return user is None or bool(getattr(user, "deleted", False))

    @staticmethod
    def isContact(user):
        return bool(getattr(user, "contact", False))

    @staticmethod
    def isReplyUser(user):
        return dialog_id_of(user) in (708513, 1271266957)

    @staticmethod
    def isService(user_id):
        return number(user_id) in (333000, 777000, 42777)

    @staticmethod
    def isAnonymous(user):
        return dialog_id_of(user) == 2666000

    @staticmethod
    def getEmojiStatusDocumentId(user):
        return number(getattr(getattr(user, "emoji_status", None), "document_id", 0) or 0)

    @staticmethod
    def getColorId(user):
        color = getattr(user, "color", None)
        return number(getattr(color, "color", 0)) if color is not None else number(getattr(user, "id", 0)) % 7


class ChatObject(JavaObject):
    _path = "org.telegram.messenger.ChatObject"
    CHAT_TYPE_CHAT = 0
    CHAT_TYPE_CHANNEL = 2
    CHAT_TYPE_USER = 3
    CHAT_TYPE_MEGAGROUP = 4
    ACTION_PIN = 0
    ACTION_CHANGE_INFO = 1
    ACTION_BLOCK_USERS = 2
    ACTION_INVITE = 3
    ACTION_ADD_ADMINS = 4
    ACTION_POST = 5
    ACTION_SEND = 6
    ACTION_SEND_MEDIA = 7
    ACTION_DELETE_MESSAGES = 13
    ACTION_EDIT_MESSAGES = 12
    _rights = {0: "pin_messages", 1: "change_info", 2: "ban_users", 3: "invite_users", 4: "add_admins", 5: "post_messages", 12: "edit_messages", 13: "delete_messages"}

    @staticmethod
    def _chat(value, *args):
        return chat_of(value) if isinstance(value, int) else (None if value is None or is_phantom(value) else value)

    @staticmethod
    def isChannel(value, *args):
        return is_channel(ChatObject._chat(value))

    @staticmethod
    def isMegagroup(*args):
        chat = ChatObject._chat(args[-1])
        return is_channel(chat) and bool(getattr(chat, "megagroup", False))

    @staticmethod
    def isChannelAndNotMegaGroup(value, *args):
        return is_channel(ChatObject._chat(value)) and not ChatObject.isMegagroup(value)

    @staticmethod
    def isForum(*args):
        return bool(getattr(ChatObject._chat(args[-1]), "forum", False))

    @staticmethod
    def isPublic(value):
        return bool(UserObject.getPublicUsername(ChatObject._chat(value)))

    @staticmethod
    def getPublicUsername(value, *args):
        return UserObject.getPublicUsername(ChatObject._chat(value))

    @staticmethod
    def isLeftFromChat(value):
        chat = ChatObject._chat(value)
        return chat is None or bool(getattr(chat, "left", False)) or bool(getattr(chat, "kicked", False))

    isNotInChat = isLeftFromChat

    @staticmethod
    def isInChat(value):
        return not ChatObject.isLeftFromChat(value)

    @staticmethod
    def isKickedFromChat(value):
        chat = ChatObject._chat(value)
        return chat is None or bool(getattr(chat, "kicked", False)) or "Forbidden" in getattr(type(chat), "_name", "")

    @staticmethod
    def hasAdminRights(value):
        chat = ChatObject._chat(value)
        return chat is not None and (bool(getattr(chat, "creator", False)) or getattr(chat, "admin_rights", None) is not None)

    @staticmethod
    def canUserDoAdminAction(value, action):
        chat = ChatObject._chat(value)
        if chat is None:
            return False
        if getattr(chat, "creator", False):
            return True
        rights = getattr(chat, "admin_rights", None)
        return rights is not None and bool(getattr(rights, ChatObject._rights.get(action, ""), False))

    canUserDoAction = canUserDoAdminAction

    @staticmethod
    def canBlockUsers(value):
        return ChatObject.canUserDoAdminAction(value, 2)

    @staticmethod
    def canPinMessages(value):
        return ChatObject.canUserDoAdminAction(value, 0)

    @staticmethod
    def canAddUsers(value):
        return ChatObject.canUserDoAdminAction(value, 3)

    @staticmethod
    def canSendMessages(value):
        chat = ChatObject._chat(value)
        if chat is None or ChatObject.isKickedFromChat(chat):
            return False
        if ChatObject.isChannelAndNotMegaGroup(chat):
            return ChatObject.canUserDoAdminAction(chat, 5)
        if ChatObject.hasAdminRights(chat):
            return True
        for rights in (getattr(chat, "banned_rights", None), getattr(chat, "default_banned_rights", None)):
            if rights is not None and rights.send_messages:
                return False
        return True

    @staticmethod
    def getSendAsPeerId(*args):
        return _ayu.state["me"]


MEDIA_TYPES = {"photo": 1, "voice": 2, "video": 3, "geo": 4, "gif": 8, "document": 9, "contact": 12, "sticker": 13, "music": 14, "animated": 15, "poll": 17, "round": 5}


def attribute_of(document, name):
    for attribute in getattr(document, "attributes", None) or ():
        if getattr(type(attribute), "_name", "") == name:
            return attribute
    return None


def document_kind(document):
    if document is None:
        return ""
    sticker = attribute_of(document, "documentAttributeSticker")
    mime = str(document.mime_type or "")
    if sticker is not None:
        return "animated" if mime in ("application/x-tgsticker", "video/webm") else "sticker"
    if attribute_of(document, "documentAttributeAnimated") is not None:
        return "gif"
    audio = attribute_of(document, "documentAttributeAudio")
    if audio is not None:
        return "voice" if audio.voice else "music"
    video = attribute_of(document, "documentAttributeVideo")
    if video is not None:
        return "round" if video.round_message else "video"
    return "document"


class MessageObject(JavaObject):
    _path = "org.telegram.messenger.MessageObject"
    MESSAGE_SEND_STATE_SENT = 0
    MESSAGE_SEND_STATE_SENDING = 1
    MESSAGE_SEND_STATE_SEND_ERROR = 2
    MESSAGE_SEND_STATE_EDITING = 3
    TYPE_TEXT = 0
    TYPE_PHOTO = 1
    TYPE_VOICE = 2
    TYPE_VIDEO = 3
    TYPE_GEO = 4
    TYPE_ROUND_VIDEO = 5
    TYPE_LOADING = 6
    TYPE_GIF = 8
    TYPE_FILE = 9
    TYPE_DATE = 10
    TYPE_ACTION_PHOTO = 11
    TYPE_CONTACT = 12
    TYPE_STICKER = 13
    TYPE_MUSIC = 14
    TYPE_ANIMATED_STICKER = 15
    TYPE_PHONE_CALL = 16
    TYPE_POLL = 17
    TYPE_EMOJIS = 19
    TYPE_STORY = 23

    def __init__(self, *args):
        owner = next((item for item in args if isinstance(item, _ayu_tl.TLObject)), None)
        if owner is None and args and isinstance(args[0], dict):
            owner = message_from_data(args[0])
        self.messageOwner = owner if owner is not None else make("messageEmpty")
        self.currentAccount = 0
        self.scheduled = False
        self.replyMessageObject = None
        self.deleted = False
        self.forceUpdate = False
        self.localType = 0
        self.eventId = 0
        self.isSponsored_ = False
        self.preview = False
        self.previousMessage = None
        self.isRestrictedMessage = False
        self.wasJustSent = False
        self._refresh()

    def _refresh(self):
        owner = self.messageOwner
        text = str(getattr(owner, "message", "") or "")
        self.caption = text if text and self.getMedia() is not None and not self._webpage() else None
        self.messageText = text if text else self._label()
        self.type = self._type()
        self.contentType = 0
        self.photoThumbs = self._sizes()

    def _webpage(self):
        return getattr(type(self.getMedia()), "_name", "") in ("messageMediaWebPage", "messageMediaEmpty")

    def _type(self):
        if getattr(type(self.messageOwner), "_name", "") == "messageService":
            return 10
        media = self.getMedia()
        if media is None or self._webpage():
            return 0
        name = getattr(type(media), "_name", "")
        if name == "messageMediaPhoto":
            return 1
        if name == "messageMediaDocument":
            return MEDIA_TYPES.get(document_kind(self.getDocument()), 9)
        return {"messageMediaGeo": 4, "messageMediaGeoLive": 4, "messageMediaVenue": 4, "messageMediaContact": 12, "messageMediaPoll": 17, "messageMediaStory": 23}.get(name, 0)

    def _label(self):
        return {1: "Photo", 2: "Voice message", 3: "Video", 5: "Video message", 8: "GIF", 13: "Sticker", 14: "Music", 15: "Sticker", 4: "Location", 12: "Contact", 17: "Poll"}.get(self._type(), self.getFileName() if self.getDocument() is not None else "")

    def _sizes(self):
        photo = self._photo()
        return photo.sizes if photo is not None else (self.getDocument().thumbs if self.getDocument() is not None else ArrayList())

    def _photo(self):
        media = self.getMedia()
        photo = getattr(media, "photo", None) if media is not None else None
        if photo is None and self._webpage():
            photo = getattr(getattr(media, "webpage", None), "photo", None)
        return photo

    def getMedia(self, *args):
        media = getattr(self.messageOwner, "media", None)
        return None if getattr(type(media), "_name", "") == "messageMediaEmpty" else media

    @staticmethod
    def getMediaStatic(message):
        return getattr(message, "media", None)

    def getId(self):
        return number(self.messageOwner.id)

    getRealId = getId

    def getIdWithChannel(self):
        return self.getId()

    def getDialogId(self):
        return number(getattr(self.messageOwner, "dialog_id", 0) or 0)

    def getFromChatId(self):
        sender = getattr(self.messageOwner, "from_id", None)
        if sender is not None:
            return dialog_id_of(sender)
        return _ayu.state["me"] if self.isOut() else self.getDialogId()

    getSenderId = getFromChatId

    def getFromPeerObject(self):
        return peer_of(self.getFromChatId())

    def getPeerObject(self):
        return peer_of(self.getDialogId())

    def getFromPeer(self):
        return getattr(self.messageOwner, "from_id", None)

    def getChatId(self):
        return -self.getDialogId() if self.getDialogId() < 0 else 0

    def getChannelId(self, *args):
        return number(getattr(getattr(self.messageOwner, "peer_id", None), "channel_id", 0) or 0)

    def isOut(self):
        return bool(getattr(self.messageOwner, "out", False))

    def isOutOwner(self):
        return self.isOut() and not bool(getattr(self.messageOwner, "post", False))

    def isUnread(self):
        return bool(getattr(self.messageOwner, "unread", False))

    def isContentUnread(self):
        return bool(getattr(self.messageOwner, "media_unread", False))

    def isSent(self):
        return number(getattr(self.messageOwner, "send_state", 0)) == 0 or self.getId() > 0

    def isSending(self):
        return number(getattr(self.messageOwner, "send_state", 0)) == 1

    def isSendError(self):
        return number(getattr(self.messageOwner, "send_state", 0)) == 2

    def isEditing(self):
        return False

    def isEdited(self):
        return bool(number(getattr(self.messageOwner, "edit_date", 0)))

    def isFromUser(self):
        return self.getFromChatId() > 0

    def isFromChat(self):
        return self.getDialogId() < 0

    def isFromChannel(self):
        return bool(getattr(self.messageOwner, "post", False)) or self.isFromGroup()

    def isFromGroup(self):
        return ChatObject.isMegagroup(self.getChatId()) if self.getDialogId() < 0 else False

    def isPrivateForward(self):
        return False

    def isForwarded(self):
        return getattr(self.messageOwner, "fwd_from", None) is not None

    def isForwardedChannelPost(self):
        header = getattr(self.messageOwner, "fwd_from", None)
        return header is not None and bool(header.channel_post)

    def getForwardedFromId(self):
        header = getattr(self.messageOwner, "fwd_from", None)
        return dialog_id_of(header.from_id) if header is not None and header.from_id is not None else None

    def getForwardedName(self, *args):
        header = getattr(self.messageOwner, "fwd_from", None)
        if header is None:
            return None
        return header.from_name or DialogObject.getName(dialog_id_of(header.from_id)) or None

    def isReply(self):
        return bool(self.getReplyMsgId())

    hasValidReplyMessageObject = isReply

    def getReplyMsgId(self):
        header = getattr(self.messageOwner, "reply_to", None)
        return number(getattr(header, "reply_to_msg_id", 0) or 0)

    getReplyAnyMsgId = getReplyMsgId

    def getReplyTopMsgId(self, *args):
        header = getattr(self.messageOwner, "reply_to", None)
        return number(getattr(header, "reply_to_top_id", 0) or 0)

    def isThreadMessage(self):
        return bool(self.getReplyTopMsgId())

    def getReplyMessage(self):
        return self.replyMessageObject

    def getGroupId(self):
        return number(getattr(self.messageOwner, "grouped_id", 0) or 0)

    getGroupIdForUse = getGroupId

    def hasValidGroupId(self):
        return self.getGroupId() != 0

    def getDocument(self, *args):
        media = self.getMedia()
        if media is None:
            return None
        document = getattr(media, "document", None)
        if document is None and self._webpage():
            document = getattr(getattr(media, "webpage", None), "document", None)
        return document

    def getPhoto(self):
        return self._photo()

    def isPhoto(self):
        return getattr(type(self.getMedia()), "_name", "") == "messageMediaPhoto"

    def _kind(self):
        return document_kind(self.getDocument()) if getattr(type(self.getMedia()), "_name", "") == "messageMediaDocument" else ""

    def isVideo(self):
        return self._kind() == "video"

    def isVoice(self):
        return self._kind() == "voice"

    def isMusic(self):
        return self._kind() == "music"

    def isGif(self):
        return self._kind() == "gif"

    def isNewGif(self):
        return self.isGif()

    def isRoundVideo(self):
        return self._kind() == "round"

    def isSticker(self):
        return self._kind() == "sticker"

    def isAnimatedSticker(self):
        return self._kind() == "animated" and self.getMimeType() == "application/x-tgsticker"

    def isVideoSticker(self):
        return self._kind() == "animated" and self.getMimeType() == "video/webm"

    def isDocument(self):
        return self._kind() == "document"

    def isAnyKindOfSticker(self):
        return self._kind() in ("sticker", "animated")

    def isAnimatedEmoji(self):
        return False

    def isDice(self):
        return getattr(type(self.getMedia()), "_name", "") == "messageMediaDice"

    def isPoll(self):
        return self.type == 17

    def isLocation(self):
        return self.type == 4

    def isStory(self):
        return self.type == 23

    def isGiveaway(self):
        return "Giveaway" in getattr(type(self.getMedia()), "_name", "")

    def isInvoice(self):
        return getattr(type(self.getMedia()), "_name", "") == "messageMediaInvoice"

    def isGame(self):
        return getattr(type(self.getMedia()), "_name", "") == "messageMediaGame"

    def isWebpage(self):
        return getattr(type(self.getMedia()), "_name", "") == "messageMediaWebPage"

    def isEmojiSet(self):
        return False

    def isSponsored(self):
        return False

    def isSecretMedia(self):
        return bool(number(getattr(self.getMedia(), "ttl_seconds", 0) or 0)) if self.getMedia() is not None else False

    def hasExtendedMediaPreview(self):
        media = self.getMedia()
        return getattr(type(getattr(media, "extended_media", None)), "_name", "") == "messageExtendedMediaPreview" if media is not None else False

    needDrawBluredPreview = isSecretMedia

    def isMediaEmpty(self, *args):
        return self.getMedia() is None or self._webpage()

    def canPreviewDocument(self):
        return self.getMimeType().startswith("image/")

    def getMimeType(self):
        document = self.getDocument()
        if document is not None:
            return str(document.mime_type or "")
        return "image/jpeg" if self._photo() is not None else ""

    def getFileName(self, *args):
        return FileLoader.getAttachFileName(self.getDocument() or self._photo())

    def getDocumentName(self):
        return FileLoader.getDocumentFileName(self.getDocument())

    def getSize(self):
        document = self.getDocument()
        return number(document.size) if document is not None else 0

    def getDuration(self):
        for name in ("documentAttributeVideo", "documentAttributeAudio"):
            attribute = attribute_of(self.getDocument(), name)
            if attribute is not None:
                return float(attribute.duration or 0)
        return 0.0

    def getMusicTitle(self, *args):
        attribute = attribute_of(self.getDocument(), "documentAttributeAudio")
        return (attribute.title if attribute is not None else None) or self.getDocumentName()

    def getMusicAuthor(self, *args):
        attribute = attribute_of(self.getDocument(), "documentAttributeAudio")
        return (attribute.performer if attribute is not None else None) or ""

    def getStickerEmoji(self):
        attribute = attribute_of(self.getDocument(), "documentAttributeSticker")
        return attribute.alt if attribute is not None else None

    def getInputStickerSet(self):
        attribute = attribute_of(self.getDocument(), "documentAttributeSticker")
        return attribute.stickerset if attribute is not None else None

    def getEntities(self):
        return self.messageOwner.entities

    def hasReactions(self):
        return getattr(self.messageOwner, "reactions", None) is not None

    def getChosenReactions(self):
        reactions = getattr(self.messageOwner, "reactions", None)
        return ArrayList([item.reaction for item in getattr(reactions, "results", None) or () if number(item.flags) & 1])

    def canEditMessage(self, *args):
        return self.isOut() and not self.isForwarded()

    def canDeleteMessage(self, *args):
        return True

    def canForwardMessage(self):
        return not bool(getattr(self.messageOwner, "noforwards", False))

    def getDate(self):
        return number(self.messageOwner.date)

    def getTextOrCaption(self):
        return str(getattr(self.messageOwner, "message", "") or "")

    def hasText(self):
        return bool(self.getTextOrCaption())

    def checkMediaExistance(self, *args):
        path = FileLoader.getInstance().getPathToMessage(self.messageOwner)
        self.mediaExists = path.exists()
        self.attachPathExists = False
        return self.mediaExists

    @property
    def mediaExists(self):
        found = self.__dict__.get("_exists")
        return found if found is not None else FileLoader.getInstance().getPathToMessage(self.messageOwner).exists()

    @mediaExists.setter
    def mediaExists(self, value):
        self.__dict__["_exists"] = bool(value)

    attachPathExists = False

    def shouldEncryptPhotoOrVideo(self):
        return False

    def equals(self, other):
        return isinstance(other, MessageObject) and other.getId() == self.getId() and other.getDialogId() == self.getDialogId()

    def toString(self):
        return "MessageObject(" + str(self.getDialogId()) + ", " + str(self.getId()) + ")"

    @staticmethod
    def getPeerId(peer):
        return dialog_id_of(peer)

    @staticmethod
    def isStickerDocument(document):
        return document_kind(document) == "sticker"

    @staticmethod
    def isAnimatedStickerDocument(document, *args):
        return document_kind(document) == "animated"

    @staticmethod
    def isVideoDocument(document):
        return document_kind(document) == "video"

    @staticmethod
    def isVoiceDocument(document):
        return document_kind(document) == "voice"

    @staticmethod
    def isMusicDocument(document):
        return document_kind(document) == "music"

    @staticmethod
    def isRoundVideoDocument(document):
        return document_kind(document) == "round"

    @staticmethod
    def isGifDocument(document, *args):
        return document_kind(document) == "gif"


def _shared(method):
    def call(self, *args):
        return method(self if isinstance(self, MessageObject) else MessageObject(0, self, False, False), *args)
    call.__name__ = method.__name__
    return call


for _name in ("getDialogId", "getFromChatId", "isOut", "isUnread", "getMedia", "getDocument", "getPhoto", "getGroupId", "getReplyMsgId", "getTopicId", "isForwarded", "isMediaEmpty", "canEditMessage", "canDeleteMessage", "getInputStickerSet", "getChosenReactions"):
    if _name in MessageObject.__dict__ and not isinstance(MessageObject.__dict__[_name], (staticmethod, property)):
        setattr(MessageObject, _name, _shared(MessageObject.__dict__[_name]))


def message_from_data(data):
    dialog_id = number(data.get("dialogId"))
    message_id = number(data.get("messageId") or data.get("id"))
    if message_id and dialog_id:
        found = _ayu_tl.native_object("tg.message", str(dialog_id), message_id)
        if found is not None:
            return found
    message = make("message", id=message_id, message=str(data.get("text") or ""), date=number(data.get("date")), out=bool(data.get("isOutgoing")))
    if dialog_id:
        message.peer_id = peer_tl(dialog_id)
        sender = number(data.get("authorDialogId")) or (_ayu.state["me"] if data.get("isOutgoing") else dialog_id)
        message.from_id = peer_tl(sender)
    message.dialog_id = dialog_id
    return message


def message_object(value):
    if value is None:
        return None
    return value if isinstance(value, MessageObject) else MessageObject(value)


class _DialogMap(HashMap):
    def __init__(self, resolver):
        super().__init__()
        self.resolver = resolver

    def get(self, key, default=None):
        value = self.resolver(key)
        return default if value is None else value

    __getitem__ = get

    def containsKey(self, key):
        return self.resolver(key) is not None

    __contains__ = containsKey


class UserNameResolver(JavaObject):
    _path = "org.telegram.messenger.messagerequest.UserNameResolver"

    def resolve(self, username, *args):
        callback = args[-1] if args else None
        username = str(username).lstrip("@")

        def done(response, error):
            if response is None:
                notify(callback, "accept", None)
                return
            remember(response.users, response.chats)
            notify(callback, "accept", dialog_id_of(response.peer))
        found = _ayu_tl.native_object("tg.search", username)
        if found is not None:
            remember([found] if getattr(type(found), "_type", "") == "User" else (), [found] if getattr(type(found), "_type", "") == "Chat" else ())
            value = dialog_id_of(found)
            _ayu.later(lambda: notify(callback, "accept", value), 0)
            return None
        return invoke(make("contacts.resolveUsername", True, username=username), done)


class Controller(JavaObject):
    _path = "org.telegram.messenger.BaseController"
    _single = None
    currentAccount = 0

    @classmethod
    def getInstance(cls, *args):
        found = cls.__dict__.get("_single")
        if found is None:
            found = cls()
            cls._single = found
        return found

    def getMessagesController(self):
        return MessagesController.getInstance()

    def getContactsController(self):
        return ContactsController.getInstance()

    def getMediaDataController(self):
        return MediaDataController.getInstance()

    def getConnectionsManager(self):
        return phantom("org.telegram.tgnet.ConnectionsManager").getInstance()

    def getLocationController(self):
        return LocationController.getInstance()

    def getNotificationsController(self):
        return NotificationsController.getInstance()

    def getMessagesStorage(self):
        return MessagesStorage.getInstance()

    def getSendMessagesHelper(self):
        return SendMessagesHelper.getInstance()

    def getFileLoader(self):
        return FileLoader.getInstance()

    def getSecretChatHelper(self):
        return SecretChatHelper.getInstance()

    def getDownloadController(self):
        return DownloadController.getInstance()

    def getNotificationsSettings(self):
        return MessagesController.getNotificationsSettings()

    def getNotificationCenter(self):
        return NotificationCenter.getInstance()

    def getUserConfig(self):
        return UserConfig.getInstance()

    def getAccountInstance(self):
        return AccountInstance.getInstance()

    def getStoriesController(self):
        return phantom("org.telegram.ui.Stories.StoriesController").getInstance()

    def getCurrentAccount(self):
        return 0


class AccountInstance(Controller):
    _path = "org.telegram.messenger.AccountInstance"


class MessagesController(Controller):
    _path = "org.telegram.messenger.MessagesController"
    UPDATE_MASK_NAME = 1
    UPDATE_MASK_AVATAR = 2
    UPDATE_MASK_STATUS = 4
    UPDATE_MASK_CHAT = 8192
    UPDATE_MASK_ALL = 1535
    DIALOG_FILTER_FLAG_ALL_CHATS = 31
    PROMO_TYPE_PROXY = 0

    def __init__(self):
        self.linkPrefix = "t.me"
        self.maxEditTime = 172800
        self.maxMessageLength = 4096
        self.maxCaptionLength = 4096 if UserConfig.getInstance().isPremium() else 1024
        self.captionLengthLimitDefault = 1024
        self.captionLengthLimitPremium = 4096
        self.aboutLengthLimitDefault = 70
        self.aboutLengthLimitPremium = 140
        self.maxGroupCount = 200
        self.maxMegagroupCount = 200000
        self.premiumLocked = False
        self.dialogs_dict = _DialogMap(lambda key: self.getDialog(key))
        self.dialogMessage = _DialogMap(lambda key: self._top(key))
        self.dialogMessagesByIds = HashMap()
        self.printingStrings = HashMap()
        self.blockePeers = HashMap()
        self.unreadUnmutedDialogs = 0

    def getUser(self, value):
        return user_of(value)

    getUserOrCurrent = getUser

    def getChat(self, value):
        return chat_of(value)

    def getUserOrChat(self, value):
        if isinstance(value, str):
            return named(value)
        return peer_of(value)

    def getEncryptedChat(self, *args):
        return None

    def getUserFull(self, user_id):
        return _ayu_tl.native_object("tg.full", str(number(user_id)))

    def getChatFull(self, chat_id):
        return _ayu_tl.native_object("tg.full", str(-abs(number(chat_id))))

    def getPeerName(self, dialog_id, *args):
        return DialogObject.getName(number(dialog_id))

    getFullName = getPeerName

    def putUser(self, user, *args):
        remember([user])

    def putUsers(self, users, *args):
        remember(users)

    def putChat(self, chat, *args):
        remember((), [chat])

    def putChats(self, chats, *args):
        remember((), chats)

    def getInputPeer(self, value, *args):
        return input_peer(value)

    def getInputUser(self, value, *args):
        return input_user(value)

    def getInputChannel(self, value, *args):
        return input_channel(value)

    def getPeer(self, dialog_id):
        return peer_tl(dialog_id)

    @staticmethod
    def getInputPeerFromDialog(value):
        return input_peer(value)

    def getUsers(self):
        return HashMap(_users)

    def getChats(self):
        return HashMap(_chats)

    def getDialog(self, dialog_id):
        return _ayu_tl.native_object("tg.dialog", str(number(dialog_id)))

    def _top(self, dialog_id):
        dialog = self.getDialog(dialog_id)
        if dialog is None:
            return None
        owner = _ayu_tl.native_object("tg.message", str(number(dialog_id)), number(dialog.top_message))
        return ArrayList([MessageObject(owner)]) if owner is not None else None

    def getDialogs(self, folder=0):
        return _ayu_tl.native_objects("tg.dialogs", {"folder": number(folder), "limit": 500})

    def getAllDialogs(self):
        return self.getDialogs(0)

    @property
    def dialogsServerOnly(self):
        return self.getDialogs(0)

    @property
    def dialogsUsersOnly(self):
        return ArrayList([item for item in self.getDialogs(0) if dialog_id_of(item.peer) > 0 and not UserObject.isBot(user_of(dialog_id_of(item.peer)))])

    @property
    def dialogsGroupsOnly(self):
        return ArrayList([item for item in self.getDialogs(0) if dialog_id_of(item.peer) < 0 and not ChatObject.isChannelAndNotMegaGroup(-dialog_id_of(item.peer))])

    @property
    def dialogsChannelsOnly(self):
        return ArrayList([item for item in self.getDialogs(0) if dialog_id_of(item.peer) < 0 and ChatObject.isChannelAndNotMegaGroup(-dialog_id_of(item.peer))])

    def isDialogMuted(self, dialog_id, *args):
        dialog = self.getDialog(dialog_id)
        settings = getattr(dialog, "notify_settings", None)
        return number(getattr(settings, "mute_until", 0) or 0) > _ayu.now()

    def isDialogPinned(self, dialog_id, *args):
        return bool(getattr(self.getDialog(dialog_id), "pinned", False))

    def isChatNoForwards(self, value):
        chat = chat_of(value) if isinstance(value, int) else value
        return bool(getattr(chat, "noforwards", False))

    def isPeerNoForwards(self, value):
        dialog = number(value) if isinstance(value, int) else dialog_id_of(value)
        return dialog < 0 and self.isChatNoForwards(-dialog)

    def isPremiumUser(self, user):
        return bool(getattr(user, "premium", False))

    def isForum(self, value):
        return ChatObject.isForum(-dialog_id_of(value))

    def isUserPremiumBlocked(self, *args):
        return False

    def isSupportUser(self, user):
        return bool(getattr(user, "support", False))

    def getUserNameResolver(self):
        return UserNameResolver()

    def openByUserName(self, username, fragment=None, *args):
        _ayu.call_quiet("chat.openURL", "https://t.me/" + str(username).lstrip("@"))

    def openChatOrProfileWith(self, user, chat, fragment=None, kind=0, *args):
        _ayu.call_quiet("chat.openPeer", str(number(user.id) if user is not None else -number(chat.id)), {"profile": number(kind) == 0})

    def openApp(self, *args):
        _ayu.log("warn", "Mini apps are opened by link on iOS")

    def loadFullUser(self, user, *args):
        def done(response, error):
            if response is not None:
                remember(response.users, response.chats)
                NotificationCenter.getInstance().postNotificationName(NotificationCenter.userInfoDidLoad, dialog_id_of(user), response.full_user)
        invoke(make("users.getFullUser", True, id=input_user(user)), done)

    def loadFullChat(self, chat_id, *args):
        chat = chat_of(chat_id)

        def done(response, error):
            if response is not None:
                remember(response.users, response.chats)
                NotificationCenter.getInstance().postNotificationName(NotificationCenter.chatInfoDidLoad, response.full_chat, 0, False, False)
        invoke(make("channels.getFullChannel", True, channel=input_channel(chat)) if is_channel(chat) else make("messages.getFullChat", True, chat_id=abs(number(chat_id))), done)

    def loadPeerSettings(self, *args):
        pass

    loadUserPhotos = loadPeerSettings
    loadBlockedPeers = loadPeerSettings
    loadHintDialogs = loadPeerSettings
    checkUnreadReactions = loadPeerSettings
    updateInterfaceWithMessages = loadPeerSettings
    sortDialogs = loadPeerSettings

    def deleteMessages(self, ids, *args):
        dialog_id = next((item for item in args if isinstance(item, int) and not isinstance(item, bool) and item != 0), 0)
        flags = [item for item in args if isinstance(item, bool)]
        _ayu.call_async("tg.delete", [str(dialog_id), [int(item) for item in ids], bool(flags[0]) if flags else False], None)

    def deleteDialog(self, dialog_id, only_history=0, revoke=False, *args):
        _ayu.call_async("tg.deleteDialog", [str(number(dialog_id)), bool(only_history), bool(revoke)], None)

    def deleteParticipantFromChat(self, chat_id, user, *args):
        chat = chat_of(chat_id)
        if UserObject.isUserSelf(user) and is_channel(chat):
            request = make("channels.leaveChannel", True, channel=input_channel(chat))
        elif is_channel(chat):
            rights = make("chatBannedRights", view_messages=True, until_date=0)
            request = make("channels.editBanned", True, channel=input_channel(chat), participant=input_peer(user), banned_rights=rights)
        else:
            request = make("messages.deleteChatUser", True, chat_id=abs(number(chat_id)), user_id=input_user(user))
        invoke(request)

    def addUserToChat(self, chat_id, user, *args):
        chat = chat_of(chat_id)
        if UserObject.isUserSelf(user) and is_channel(chat):
            invoke(make("channels.joinChannel", True, channel=input_channel(chat)))
        elif is_channel(chat):
            invoke(make("channels.inviteToChannel", True, channel=input_channel(chat), users=ArrayList([input_user(user)])))
        else:
            invoke(make("messages.addChatUser", True, chat_id=abs(number(chat_id)), user_id=input_user(user), fwd_limit=50))

    def blockPeer(self, dialog_id):
        invoke(make("contacts.block", True, id=input_peer(number(dialog_id))))

    def unblockPeer(self, dialog_id, *args):
        invoke(make("contacts.unblock", True, id=input_peer(number(dialog_id))))

    def pinMessage(self, chat, user, message_id, unpin=False, one_side=False, silent=False):
        invoke(make("messages.updatePinnedMessage", True, peer=input_peer(chat if chat is not None else user), id=number(message_id), unpin=bool(unpin), pm_oneside=bool(one_side), silent=not silent))

    def pinDialog(self, dialog_id, pin=True, *args):
        peer = make("inputDialogPeer", peer=input_peer(number(dialog_id)))
        invoke(make("messages.toggleDialogPin", True, peer=peer, pinned=bool(pin)))
        return True

    def markDialogAsRead(self, dialog_id, *args):
        _ayu.call_async("tg.markRead", [str(number(dialog_id))], None)

    def markMessageContentAsRead(self, message):
        value = message_object(message)
        if value.getChannelId():
            invoke(make("channels.readMessageContents", True, channel=input_channel(value.getChannelId()), id=ArrayList([value.getId()])))
        else:
            invoke(make("messages.readMessageContents", True, id=ArrayList([value.getId()])))

    def sendTyping(self, dialog_id, thread_id=0, action=0, *args):
        names = {0: "sendMessageTypingAction", 1: "sendMessageRecordAudioAction", 2: "sendMessageCancelAction", 7: "sendMessageRecordRoundAction", 10: "sendMessageChooseStickerAction"}
        request = make("messages.setTyping", True, peer=input_peer(number(dialog_id)), action=make(names.get(number(action), "sendMessageTypingAction")))
        if number(thread_id):
            request.top_msg_id = number(thread_id)
        invoke(request)
        return True

    def processUpdates(self, updates, *args):
        if updates is None:
            return
        _ayu.call_async("tl.process", [_ayu_tl.encode(updates)], None)

    def processUpdateArray(self, updates, users=(), chats=(), *args):
        container = make("updates", date=_ayu.now())
        container.updates.addAll(updates)
        container.users.addAll(users or ())
        container.chats.addAll(chats or ())
        self.processUpdates(container)
        return True

    def processNewDifferenceParams(self, seq, pts, date, pts_count):
        if number(pts, -1) > 0:
            _ayu.call_quiet("tl.pts", number(pts), number(pts_count))

    processNewChannelDifferenceParams = lambda self, pts, pts_count, channel_id: _ayu.call_quiet("tl.pts", number(pts), number(pts_count), str(channel_id))

    def getNextReactionMention(self, *args):
        pass

    @staticmethod
    def getMainSettings(*args):
        return phantom("android.content.SharedPreferences")("mainconfig")

    getGlobalMainSettings = getMainSettings

    @staticmethod
    def getNotificationsSettings(*args):
        return phantom("android.content.SharedPreferences")("Notifications")

    getGlobalNotificationsSettings = getNotificationsSettings

    @staticmethod
    def getEmojiSettings(*args):
        return phantom("android.content.SharedPreferences")("emoji")

    def getSendPaidMessagesStars(self, *args):
        return 0

    def getTopicsController(self):
        return phantom("org.telegram.messenger.TopicsController")()

    def getTranslateController(self):
        return phantom("org.telegram.messenger.TranslateController")()

    def getSelectedPrivacy(self, *args):
        return None

    def isEncryptedChatIsEmpty(self, *args):
        return True

    def getPrintingString(self, *args):
        return None


class MessagesStorage(Controller):
    _path = "org.telegram.messenger.MessagesStorage"

    def getStorageQueue(self):
        return Utilities.globalQueue

    def getUser(self, value):
        return user_of(value)

    getUserSync = getUser

    def getChat(self, value):
        return chat_of(value)

    getChatSync = getChat

    def getMessage(self, dialog_id, message_id):
        return _ayu_tl.native_object("tg.message", str(number(dialog_id)), number(message_id))

    def putUsersAndChats(self, users, chats, *args):
        remember(users, chats)

    def markMessagesAsDeleted(self, dialog_id, ids, *args):
        _ayu.call_async("tg.deleteLocal", [str(number(dialog_id)), [int(item) for item in ids]], None)
        return ArrayList()

    def getLastPtsValue(self):
        return 0

    def getDatabase(self):
        import _ayu_vault
        return _ayu_vault.database()

    def putMessages(self, *args):
        pass

    @staticmethod
    def _listed(ids):
        return [number(item) for item in str(ids).split(",")] if isinstance(ids, str) else list(ids)

    def getUsersInternal(self, ids, result=None):
        found = ArrayList([item for item in map(user_of, self._listed(ids)) if item is not None])
        if result is None:
            return found
        result.addAll(found)

    def getChatsInternal(self, ids, result=None):
        found = ArrayList([item for item in map(chat_of, self._listed(ids)) if item is not None])
        if result is None:
            return found
        result.addAll(found)

    getUsers = getUsersInternal
    getChats = getChatsInternal

    def getDialogReadMax(self, outbox, dialog_id):
        dialog = MessagesController.getInstance().getDialog(dialog_id)
        return number(getattr(dialog, "read_outbox_max_id" if outbox else "read_inbox_max_id", 0) or 0)

    def getDialogMaxMessageId(self, dialog_id, callback):
        dialog = MessagesController.getInstance().getDialog(dialog_id)
        notify(callback, "run", number(getattr(dialog, "top_message", 0) or 0))

    def getDialogFolderId(self, dialog_id, callback):
        dialog = MessagesController.getInstance().getDialog(dialog_id)
        notify(callback, "run", number(getattr(dialog, "folder_id", 0) or 0) if dialog is not None else -1)


class ContactsController(Controller):
    _path = "org.telegram.messenger.ContactsController"

    @property
    def contacts(self):
        return ArrayList([make("contact", user_id=number(item.id), mutual=bool(getattr(item, "mutual_contact", False))) for item in _ayu_tl.native_objects("tg.contacts")])

    @property
    def contactsDict(self):
        return HashMap({number(item.user_id): item for item in self.contacts})

    def isContact(self, user_id):
        return bool(getattr(user_of(user_id), "contact", False))

    def addContact(self, user, exception=False):
        request = make("contacts.addContact", True, id=input_user(user), first_name=str(user.first_name or ""), last_name=str(user.last_name or ""), phone=str(user.phone or ""), add_phone_privacy_exception=bool(exception))
        invoke(request)

    def deleteContact(self, users, *args):
        invoke(make("contacts.deleteContacts", True, id=ArrayList([input_user(user) for user in users])))

    @staticmethod
    def formatName(*args):
        if len(args) == 1:
            value = args[0]
            return UserObject.getUserName(value) if getattr(type(value), "_type", "") == "User" else str(getattr(value, "title", "") or "")
        return (str(args[0] or "") + " " + str(args[1] or "")).strip()


def _size(path):
    import os
    try:
        return os.path.getsize(path) if path else 0
    except OSError:
        return 0


def _attributes(media, data):
    out = ArrayList()
    name = str(data.get("fileName") or "")
    if name:
        out.append(make("documentAttributeFilename", file_name=name))
    if media in ("video", "round"):
        out.append(make("documentAttributeVideo", round_message=media == "round"))
    elif media in ("audio", "voice"):
        out.append(make("documentAttributeAudio", voice=media == "voice"))
    elif media == "gif":
        out.append(make("documentAttributeAnimated"))
    elif media == "sticker":
        out.append(make("documentAttributeSticker", alt="", stickerset=make("inputStickerSetEmpty")))
    return out


class SendMessageParams(JavaObject):
    _path = "org.telegram.messenger.SendMessagesHelper.SendMessageParams"
    _fields = {}

    def __init__(self, data=None):
        data = data if isinstance(data, dict) else {}
        self.peer = number(data.get("dialogId"))
        media = str(data.get("media") or "")
        text = str(data.get("text") or "")
        self.message = None if media else text
        self.caption = text if media else None
        self.entities = entities_in(data.get("entities")) if data.get("entities") is not None else None
        self.location = None
        self.photo = None
        self.videoEditedInfo = None
        self.user = None
        self.document = None
        self.game = None
        self.poll = None
        self.todo = None
        self.invoice = None
        self.replyToMsg = None
        self.replyToTopMsg = None
        self.replyToStoryItem = None
        self.replyQuote = None
        self.sendingStory = None
        self.webPage = None
        self.mediaWebPage = None
        self.searchLinks = data.get("webPreview") is not False
        self.retryMessageObject = None
        self.path = data.get("path")
        self.replyMarkup = None
        self.params = None
        self.notify = not data.get("silent")
        self.scheduleDate = number(data.get("scheduleDate"))
        self.scheduleRepeatPeriod = 0
        self.ttl = number(data.get("ttl"))
        self.parentObject = None
        self.sendAnimationData = None
        self.updateStickersOrder = False
        self.hasMediaSpoilers = bool(data.get("spoiler"))
        self.invert_media = bool(data.get("invertMedia"))
        self.effect_id = number(data.get("effectId"))
        self.quick_reply_shortcut = None
        self.quick_reply_shortcut_id = 0
        self.stars = 0
        self.payStars = 0
        self.monoForumPeer = 0
        if media == "photo":
            self.photo = make("photo")
        elif media:
            self.document = make("document", mime_type=str(data.get("mime") or ""), size=_size(self.path), attributes=_attributes(media, data))
            self.document.localPath = self.path
        if data.get("replyToMessageId"):
            self.replyToMsg = MessageObject({"dialogId": data.get("replyToDialogId") or self.peer, "messageId": data.get("replyToMessageId")})
        if data.get("threadId"):
            self.replyToTopMsg = MessageObject({"dialogId": self.peer, "messageId": data.get("threadId")})

    @staticmethod
    def of(*args):
        params = SendMessageParams()
        values = list(args)
        if values and isinstance(values[0], str):
            params.message = values.pop(0)
        elif values and isinstance(values[0], _ayu_tl.TLObject):
            kind = getattr(type(values[0]), "_type", "")
            field = {"Photo": "photo", "Document": "document", "User": "user", "MessageMedia": "location"}.get(kind)
            if field:
                setattr(params, field, values.pop(0))
        for value in values:
            if isinstance(value, bool):
                continue
            if isinstance(value, int) and not params.peer:
                params.peer = value
            elif isinstance(value, MessageObject):
                if params.replyToMsg is None:
                    params.replyToMsg = value
                elif params.replyToTopMsg is None:
                    params.replyToTopMsg = value
            elif isinstance(value, str) and params.message is None and params.caption is None:
                params.caption = value
            elif isinstance(value, list) and params.entities is None:
                params.entities = value
        flags = [value for value in values if isinstance(value, bool)]
        if len(flags) >= 2:
            params.notify = flags[1]
        return params

    def to_dict(self):
        return {name: value for name, value in self.__dict__.items() if value is not None}


def entities_in(values):
    import markdown_utils
    return ArrayList([markdown_utils.entity_tl(item) for item in values or ()])


class SendMessagesHelper(Controller):
    _path = "org.telegram.messenger.SendMessagesHelper"
    SendMessageParams = SendMessageParams

    def sendMessage(self, *args):
        import client_utils
        if len(args) >= 2 and isinstance(args[0], list):
            self.forward(args[0], args[1], *args[2:])
            return 0
        params = args[0] if args and isinstance(args[0], SendMessageParams) else SendMessageParams.of(*args)
        client_utils.send_params(params)
        return None

    def forward(self, messages, dialog_id, *args):
        flags = [item for item in args if isinstance(item, bool)]
        by_dialog = {}
        for item in messages:
            by_dialog.setdefault(item.getDialogId(), []).append(item.getId())
        for source, ids in by_dialog.items():
            _ayu.call_async("tg.forward", [str(source), ids, str(number(dialog_id)), {"dropAuthor": bool(flags[0]) if flags else False, "dropCaptions": bool(flags[1]) if len(flags) > 1 else False, "silent": not flags[2] if len(flags) > 2 else False}], None)

    def processForwardFromMyName(self, message, dialog_id, *args):
        self.forward(ArrayList([message]), dialog_id, True)

    def editMessage(self, message, *args):
        import client_utils
        text = next((item for item in args if isinstance(item, str)), None)
        entities = next((item for item in args if isinstance(item, list)), None)
        client_utils.edit_message(message, text, entities=entities)
        return 0

    def sendSticker(self, document, query, peer, *args):
        replies = [item for item in args if isinstance(item, MessageObject)]
        request = make("messages.sendMedia", True, peer=input_peer(number(peer)), media=make("inputMediaDocument", id=input_document(document)), message="")
        if replies:
            request.reply_to = make("inputReplyToMessage", reply_to_msg_id=replies[0].getId())
        invoke(request)

    def sendReaction(self, message, reactions, *args):
        values = reactions if isinstance(reactions, (list, tuple)) else ([] if reactions is None else [reactions])
        out = ArrayList()
        for item in values:
            emoji = getattr(item, "emojicon", None) or (item if isinstance(item, str) else None)
            document = number(getattr(item, "documentId", 0) or 0)
            if emoji:
                out.append(make("reactionEmoji", emoticon=str(emoji)))
            elif document:
                out.append(make("reactionCustomEmoji", document_id=document))
            elif isinstance(item, _ayu_tl.TLObject):
                out.append(item)
        invoke(make("messages.sendReaction", True, peer=input_peer(message.getDialogId()), msg_id=message.getId(), reaction=out))

    def sendCallback(self, cache, message, button, *args):
        request = make("messages.getBotCallbackAnswer", True, peer=input_peer(message.getDialogId()), msg_id=message.getId())
        if getattr(button, "data", None) is not None:
            request.data = button.data

        def done(response, error):
            if response is not None and response.message:
                _ayu.call_quiet("ui.toast", str(response.message))
            if response is not None and response.url:
                _ayu.call_quiet("chat.openURL", str(response.url))
        invoke(request, done)

    def sendVote(self, message, answers, *args):
        options = ArrayList([item.option for item in answers or ()])
        invoke(make("messages.sendVote", True, peer=input_peer(message.getDialogId()), msg_id=message.getId(), options=options))

    def generatePhotoSizes(self, *args):
        path = next((str(item) for item in args if isinstance(item, str) or implements(item, "getAbsolutePath")), "")
        photo = make("photo", date=_ayu.now())
        photo.localPath = path
        return photo

    def cancelSendingMessage(self, message):
        values = message if isinstance(message, list) else [message]
        for item in values:
            _ayu.call_async("tg.deleteLocal", [str(item.getDialogId()), [item.getId()]], None)

    def retrySendMessage(self, *args):
        return False

    def isSendingMessage(self, *args):
        return False

    @staticmethod
    def _dialog(args):
        for item in args:
            if isinstance(item, int) and not isinstance(item, bool) and abs(item) > 10:
                return item
        return 0

    @staticmethod
    def _paths(args):
        out = []
        for item in args:
            if isinstance(item, str) and ("/" in item):
                out.append(item)
            elif implements(item, "getAbsolutePath"):
                out.append(str(item))
            elif isinstance(item, phantom("android.net.Uri")):
                out.append(_ayu_fs.plain(item))
        return out

    @staticmethod
    def _prepare(kind, args):
        import client_utils
        paths = SendMessagesHelper._paths(args)
        if not paths:
            _ayu.log("error", "No file to send")
            return
        index = next((at for at, item in enumerate(args) if isinstance(item, int) and not isinstance(item, bool) and abs(item) > 10), len(args))
        texts = [item for item in args if isinstance(item, str) and item not in paths]
        caption = ""
        mime = ""
        for item in texts:
            if item.count("/") == 1 and " " not in item and item.split("/")[0] in ("image", "video", "audio", "application", "text"):
                mime = item
            elif not caption:
                caption = item
        for item in args:
            if isinstance(item, str) and item in paths[1:] and not _ayu_fs.exists(item) and " " in item and not caption:
                caption = item
        replies = [item for item in args if isinstance(item, MessageObject)]
        flags = [item for item in args if isinstance(item, bool)]
        entities = next((item for item in args if isinstance(item, list) and item and isinstance(item[0], _ayu_tl.TLObject)), None)
        client_utils.send_file(SendMessagesHelper._dialog(args), paths[0], kind, caption, entities=entities, replyToMsg=replies[0] if replies else None, replyToTopMsg=replies[1] if len(replies) > 1 else None, notify=flags[0] if flags else True)

    @staticmethod
    def prepareSendingDocument(*args):
        SendMessagesHelper._prepare("document", args)

    @staticmethod
    def prepareSendingPhoto(*args):
        SendMessagesHelper._prepare("photo", args)

    @staticmethod
    def prepareSendingVideo(*args):
        SendMessagesHelper._prepare("video", args)

    @staticmethod
    def prepareSendingAudioDocuments(*args):
        SendMessagesHelper._prepare("audio", args)

    @staticmethod
    def prepareSendingDocuments(*args):
        import client_utils
        paths = next((list(item) for item in args if isinstance(item, list) and item and isinstance(item[0], str)), [])
        caption = next((item for item in args if isinstance(item, str) and "/" not in item), "")
        for index, path in enumerate(paths):
            client_utils.send_file(SendMessagesHelper._dialog(args), path, "document", caption if index == 0 else "")

    @staticmethod
    def prepareSendingMedia(*args):
        import client_utils
        items = next((list(item) for item in args if isinstance(item, list)), [])
        dialog = SendMessagesHelper._dialog(args)
        for item in items:
            path = getattr(item, "path", None)
            if path:
                client_utils.send_file(dialog, path, "video" if getattr(item, "isVideo", False) is True else "photo", str(real(getattr(item, "caption", None), "") or ""), entities=real(getattr(item, "entities", None)))

    @staticmethod
    def prepareSendingText(*args):
        import client_utils
        text = next((item for item in args if isinstance(item, str)), "")
        client_utils.send_text(SendMessagesHelper._dialog(args), text)


SendMessagesHelper.SendingMediaInfo = provide("org.telegram.messenger.SendMessagesHelper.SendingMediaInfo")


def input_document(document):
    if getattr(type(document), "_type", "") == "InputDocument":
        return document
    return make("inputDocument", id=number(document.id), access_hash=number(document.access_hash), file_reference=document.file_reference or b"")


def media_reference(value):
    if value is None or is_phantom(value):
        return None
    if isinstance(value, MessageObject):
        value = value.messageOwner
    kind = getattr(type(value), "_type", "")
    if kind == "Message":
        if number(value.id) and number(value.dialog_id):
            return {"dialogId": str(number(value.dialog_id)), "messageId": number(value.id)}
        media = getattr(value, "media", None)
        return media_reference(getattr(media, "document", None) or getattr(media, "photo", None))
    if kind == "MessageMedia":
        return media_reference(getattr(value, "document", None) or getattr(value, "photo", None))
    if kind == "Document":
        return {"document": _ayu_tl.encode(value)}
    if kind == "Photo":
        return {"photo": _ayu_tl.encode(value)}
    if isinstance(value, ImageLocation):
        return value.reference
    if kind in ("User", "Chat"):
        return {"avatar": str(dialog_id_of(value))}
    if kind in ("FileLocation", "PhotoSize", "VideoSize", "UserProfilePhoto", "ChatPhoto"):
        found = media_reference(value.__dict__.get("_owner"))
        return dict(found, preview=True) if found and "document" in found and kind != "FileLocation" else found
    return None


class ImageLocation(JavaObject):
    _path = "org.telegram.messenger.ImageLocation"
    TYPE_BIG = 0
    TYPE_SMALL = 1
    TYPE_STRIPPED = 2
    TYPE_VIDEO_SMALL = 3
    TYPE_VIDEO_BIG = 4

    def __init__(self, reference=None, location=None, size=None):
        self.reference = reference
        self.location = location
        self.photoSize = size
        self.imageType = 0
        self.photoId = 0
        self.dc_id = number(getattr(location, "dc_id", 0) or 0) if location is not None else 0

    @staticmethod
    def _placed(args):
        size = next((item for item in args if getattr(type(item), "_type", "") in ("PhotoSize", "VideoSize")), None)
        if size is not None:
            return real(getattr(size, "location", None)), size
        return next((item for item in args if getattr(type(item), "_type", "") == "FileLocation"), None), None

    @staticmethod
    def getForUserOrChat(*args):
        at = next((index for index, item in enumerate(args) if getattr(type(item), "_type", "") in ("User", "Chat")), None)
        if at is None:
            return ImageLocation({"avatar": str(dialog_id_of(args[0] if args else None))})
        value = args[at]
        kind = next((int(item) for item in args[at + 1:] if isinstance(item, int) and not isinstance(item, bool)), ImageLocation.TYPE_BIG)
        photo = real(getattr(value, "photo", None))
        place = None
        if photo is not None and kind in (ImageLocation.TYPE_BIG, ImageLocation.TYPE_SMALL):
            place = real(getattr(photo, "photo_big" if kind == ImageLocation.TYPE_BIG else "photo_small", None))
        found = ImageLocation({"avatar": str(dialog_id_of(value))}, place)
        found.imageType = kind
        found.photoId = number(getattr(photo, "photo_id", 0) or 0) if place is not None else 0
        return found

    getForUser = getForUserOrChat
    getForChat = getForUserOrChat

    @staticmethod
    def getForDocument(*args):
        found = media_reference(args[-1])
        return ImageLocation(dict(found, preview=True) if found and "document" in found and len(args) > 1 else found, *ImageLocation._placed(args))

    @staticmethod
    def getForPhoto(*args):
        return ImageLocation(media_reference(next((item for item in args if getattr(type(item), "_type", "") == "Photo"), None)), *ImageLocation._placed(args))

    @staticmethod
    def getForObject(size, owner=None):
        return ImageLocation(media_reference(size) or media_reference(owner), *ImageLocation._placed((size,)))

    @staticmethod
    def getForLocal(location):
        return ImageLocation(media_reference(location), *ImageLocation._placed((location,)))

    @staticmethod
    def getForPath(path):
        return ImageLocation({"path": str(path)})


class FileLoader(Controller):
    _path = "org.telegram.messenger.FileLoader"
    MEDIA_DIR_IMAGE = 0
    MEDIA_DIR_AUDIO = 1
    MEDIA_DIR_VIDEO = 2
    MEDIA_DIR_DOCUMENT = 3
    MEDIA_DIR_CACHE = 4
    MEDIA_DIR_FILES = 5
    PRIORITY_LOW = 0
    PRIORITY_NORMAL = 1
    PRIORITY_HIGH = 2
    PRIORITY_NORMAL_UP = 3

    def getPathToMessage(self, message, *args):
        import _ayu_jlang
        reference = media_reference(message)
        path = _ayu.call_quiet("media.path", reference) if reference else ""
        return _ayu_jlang.File(path or "")

    def getPathToAttach(self, value, *args):
        return self.getPathToMessage(value)

    def getLocalFile(self, value):
        return self.getPathToMessage(value)

    def loadFile(self, value, *args):
        source = value
        parent = next((item for item in args if isinstance(item, MessageObject)), None)
        reference = media_reference(parent if parent is not None and media_reference(parent) else value)
        if reference is None:
            return
        if isinstance(source, ImageLocation):
            name = FileLoader.getAttachFileName(source.location, *[item for item in args if isinstance(item, str)]) or repr(reference)
        else:
            name = FileLoader.getAttachFileName(source) or repr(reference)
        if name in _pending_files:
            return
        _pending_files[name] = _ayu.current()

        def done(path, error=None):
            _pending_files.pop(name, None)
            import _ayu_jlang
            center = NotificationCenter.getInstance()
            if path:
                center.postNotificationName(NotificationCenter.fileLoaded, name, _ayu_jlang.File(path))
            else:
                center.postNotificationName(NotificationCenter.fileLoadFailed, name, 0)
        _ayu.call_async("media.fetch", [reference], done)

    def cancelLoadFile(self, value, *args):
        if isinstance(value, ImageLocation):
            _pending_files.pop(FileLoader.getAttachFileName(value.location, *[item for item in args if isinstance(item, str)]), None)
            return
        _pending_files.pop(FileLoader.getAttachFileName(value), None)

    def isLoadingFile(self, name):
        return str(name) in _pending_files

    def getFileDatabase(self):
        return phantom("org.telegram.messenger.FilePathDatabase")()

    @staticmethod
    def getDocumentFileName(document):
        if document is None:
            return ""
        for attribute in document.attributes:
            if getattr(attribute, "file_name", None):
                return str(attribute.file_name)
        return str(getattr(document, "file_name", None) or "")

    @staticmethod
    def getMimeTypePart(mime):
        return str(mime).split("/")[-1]

    @staticmethod
    def getFileExtension(value):
        name = str(value) if not isinstance(value, _ayu_tl.TLObject) else FileLoader.getDocumentFileName(value)
        return name.rsplit(".", 1)[-1] if "." in name else ""

    @staticmethod
    def getAttachFileName(value, *args):
        kind = getattr(type(value), "_type", "")
        if kind == "Document":
            extension = FileLoader.getFileExtension(value) or {"video/mp4": "mp4", "audio/ogg": "ogg", "audio/mpeg": "mp3", "image/webp": "webp", "video/webm": "webm", "application/x-tgsticker": "tgs", "image/png": "png", "image/jpeg": "jpg"}.get(str(value.mime_type or ""), "")
            return str(value.dc_id or 0) + "_" + str(value.id or 0) + ("." + extension if extension else "")
        if kind == "Photo":
            return str(value.dc_id or 0) + "_" + str(value.id or 0) + ".jpg"
        if kind in ("PhotoSize", "VideoSize"):
            value, kind = value.location, "FileLocation"
        if kind == "FileLocation":
            return str(value.volume_id) + "_" + str(value.local_id) + "." + str(next((item for item in args if isinstance(item, str) and item), "jpg"))
        return ""

    @staticmethod
    def getClosestPhotoSizeWithSize(sizes, side=1280, *args):
        best = None
        for size in sizes or ():
            width = number(getattr(size, "w", 0))
            if not width:
                continue
            if best is None or abs(max(width, number(size.h)) - side) < abs(max(number(best.w), number(best.h)) - side):
                best = size
        return best

    @staticmethod
    def getDirectory(*args):
        import _ayu_jlang
        import file_utils
        return _ayu_jlang.File(file_utils.get_cache_dir())

    checkDirectory = getDirectory

    @staticmethod
    def fixFileName(name):
        import re
        return re.sub(r"[\u0001-\u001f<>\u202E:\"/\\|?*\u007f]+", "", str(name)).strip()


class NotificationIds(int):
    def __new__(cls, value, name):
        out = int.__new__(cls, value)
        out.name = name
        return out


class NotificationCenter(Controller):
    _path = "org.telegram.messenger.NotificationCenter"
    _names = ("didReceiveNewMessages", "updateInterfaces", "dialogsNeedReload", "closeChats", "messagesDeleted", "historyCleared", "messagesRead", "messagesDidLoad", "messageReceivedByAck", "messageReceivedByServer", "messageSendError", "contactsDidLoad", "chatInfoDidLoad", "userInfoDidLoad", "replaceMessagesObjects", "didReceivedWebpages", "didReceiveSmsCode", "fileUploaded", "fileUploadFailed", "fileUploadProgressChanged", "fileLoadProgressChanged", "fileLoaded", "fileLoadFailed", "filePreparingStarted", "messagePlayingDidStart", "messagePlayingDidReset", "messagePlayingPlayStateChanged", "messagePlayingProgressDidChanged", "messagePlayingDidSeek", "stickersDidLoad", "notificationsSettingsUpdated", "mainUserInfoChanged", "privacyRulesUpdated", "blockedUsersDidLoad", "updateMessageMedia", "reloadInterface", "didSetNewTheme", "themeListUpdated", "needSetDayNightTheme", "emojiLoaded", "closeOtherAppActivities", "screenStateChanged", "appDidLogout", "didUpdateConnectionState", "onActivityResultReceived", "onUserRingtonesUpdated", "storiesUpdated", "dialogFiltersUpdated", "topicsDidLoaded", "chatDidCreated", "chatOnlineCountDidLoad", "didUpdateReactions", "pinnedInfoDidLoad", "currentUserPremiumStatusChanged", "currentUserShowLimitReachedDialog", "mediaDidLoad", "recordStarted", "recordStopped", "audioRecordTooShort", "fileNewChunkAvailable", "peerSettingsDidLoad", "wallpapersDidLoad", "configLoaded", "suggestedLangpack", "invalidateMotionBackground", "botInfoDidLoad", "commonChatsLoaded", "channelRightsUpdated", "savedMessagesDialogsUpdate", "liveLocationsChanged", "starBalanceUpdated", "httpFileDidLoad", "httpFileDidFailedLoad", "groupStickersDidLoad", "recentDocumentsDidLoad", "featuredStickersDidLoad", "featuredEmojiDidLoad", "chatDidFailCreate", "chatSearchResultsAvailable", "chatSearchResultsLoading", "dialogPhotosUpdate", "dialogPhotosLoaded", "loadingMessagesFailed", "threadMessagesRead", "monoForumMessagesRead", "commentsRead", "changeRepliesCounter", "scheduledMessagesUpdated", "newDraftReceived", "messagesReadEncrypted", "encryptedChatCreated", "encryptedChatUpdated", "dialogDeleted", "dialogTranslate", "dialogIsTranslatable", "messageTranslated", "messageTranslating", "translationModelDownloaded", "voiceTranscriptionUpdate", "animatedEmojiDocumentLoaded", "reactionsDidLoad", "savedReactionTagsUpdate", "attachMenuBotsDidLoad", "chatThemesUpdated", "chatAvailableReactionsUpdated", "didVerifyMessagesStickers", "didUpdateMessagesViews", "didUpdatePollResults", "didLoadPinnedMessages", "didLoadSendAsPeers", "didLoadSponsoredMessages", "didUpdateExtendedMedia", "didUpdatePremiumGiftStickers", "didUpdatePremiumGiftFieldIcon", "didSetPasscode", "passcodeDismissed", "twoStepPasswordChanged", "didEndCall", "didStartedCall", "groupCallUpdated", "applyGroupCallVisibleParticipants", "activeGroupCallsUpdated", "groupCallTypingsUpdated", "webRtcMicAmplitudeEvent", "webRtcSpeakerAmplitudeEvent", "playerDidStartPlaying", "closeSearchByActiveAction", "messagePlayingSpeedChanged", "messagePlayingGoingToStop", "beforePlayingNextMessage", "recordStartError", "recordProgressChanged", "recordPaused", "recordResumed", "audioDidSent", "audioRouteChanged", "albumsDidLoad", "cameraInitied", "galleryImagesTrashed", "onReceivedChannelDifference", "onDownloadingFilesChanged", "onDatabaseMigration", "onDatabaseOpened", "onDatabaseReset", "onEmojiInteractionsReceived", "emojiPreviewThemesChanged", "emojiKeywordsLoaded", "updateMentionsCount", "updateSearchSettings", "updateTranscriptionLock", "updateAllMessages", "updateDefaultSendAsPeer", "updateBotMenuButton", "updateStories", "storiesListUpdated", "storiesBlocklistUpdate", "storiesEnabledUpdate", "storiesDraftsUpdated", "storiesReadUpdated", "stealthModeChanged", "userEmojiStatusUpdated", "userIsPremiumBlockedUpadted", "uploadStoryProgress", "uploadStoryEnd", "openArticle", "openBoostForUsersDialog", "articleClosed", "goingToPreviewTheme", "locationPermissionGranted", "locationPermissionDenied", "newLocationAvailable", "liveLocationsCacheChanged", "peopleNearbyLoaded", "newPeopleNearbyAvailable", "newSessionReceived", "needShowAlert", "needShowPlayServicesAlert", "needCheckSystemBarColors", "needShareTheme", "needAddArchivedStickers", "archivedStickersCountDidLoad", "stickersImportComplete", "suggestedFiltersLoaded", "historyImportProgressChanged", "walletPendingTransactionsChanged", "walletSyncProgressChanged", "chatWasBoostedByUser", "businessLinksUpdated", "businessLinkCreated", "businessMessagesUpdated", "quickRepliesUpdated", "quickRepliesDeleted", "timezonesUpdated", "customStickerCreated", "factCheckLoaded", "channelRecommendationsLoaded", "channelSuggestedBotsUpdate", "channelConnectedBotsUpdate", "topicsStatusUpdate", "smsJobStatusUpdate", "starOptionsLoaded", "starTransactionsLoaded", "starSubscriptionsLoaded", "starUserGiftsLoaded", "starUserGiftCollectionsLoaded", "starGiftsLoaded", "premiumPromoUpdated", "premiumStickersPreviewLoaded", "billingProductDetailsUpdated", "boostedChannelByUser", "botStarsUpdated", "botStarsTransactionsLoaded", "botDownloadsUpdate", "botForumTopicDidCreate", "botForumDraftUpdate", "botForumDraftDelete", "profileMusicUpdated", "ringtonesChanged", "contactsImported", "contactsPermissionGranted", "storyAlbumsCollectionsUpdate", "appConfigUpdated", "appUpdateAvailable", "appUpdateLoading", "showBulletin", "startAllHeavyOperations", "stopAllHeavyOperations", "startSpoilers", "stopSpoilers", "notificationsCountUpdated", "webViewResultSent", "webViewResolved", "waitingForFirstUnlock", "fileUploadedToStorage")
    _global = None
    _starters = {}

    def __init__(self):
        self.observers = {}
        self.guard = threading.RLock()
        _ayu.closers.append(self._release)

    def _release(self, space):
        with self.guard:
            for identifier, values in list(self.observers.items()):
                self.observers[identifier] = [entry for entry in values if entry[0] is not space]

    @staticmethod
    def getGlobalInstance():
        return NotificationCenter.getInstance()

    def addObserver(self, observer, identifier):
        identifier = int(identifier)
        space = _ayu.current()
        with self.guard:
            values = self.observers.setdefault(identifier, [])
            if not any(same(entry[1], observer) for entry in values):
                self.observers[identifier] = values + [(space, observer)]
        self._subscribe(identifier)

    def removeObserver(self, observer, identifier):
        with self.guard:
            values = self.observers.get(int(identifier)) or []
            self.observers[int(identifier)] = [entry for entry in values if not same(entry[1], observer)]

    def hasObservers(self, identifier):
        return bool(self.observers.get(int(identifier)))

    def _emit(self, identifier, *args, space=None):
        identifier = int(identifier)
        for owner, observer in list(self.observers.get(identifier) or ()):
            if owner.closed or (space is not None and owner is not space):
                continue
            if owner.worker().current():
                with _ayu.using(owner):
                    notify(observer, "didReceivedNotification", identifier, 0, ArrayList(args))
            else:
                owner.worker().post(notify, (observer, "didReceivedNotification", identifier, 0, ArrayList(args)))

    def _tell(self, identifier, *args):
        self._emit(identifier, *args, space=_ayu.current())

    def postNotificationName(self, identifier, *args):
        self._emit(identifier, *args)

    postNotificationNameOnUIThread = postNotificationName

    def listen(self, view, identifier, callback):
        class Observer(object):
            def didReceivedNotification(self, name, account, args):
                notify(callback, "run", args)
        self.addObserver(Observer(), identifier)

    listenGlobal = listen

    def setAnimationInProgress(self, *args):
        return 0

    onAnimationFinish = setAnimationInProgress
    addPostponeNotificationsCallback = setAnimationInProgress
    removePostponeNotificationsCallback = setAnimationInProgress

    def isAnimationInProgress(self):
        return False

    def _subscribe(self, identifier):
        known = _ayu.state["notifications"]
        if identifier in known:
            return
        known.add(identifier)
        starter = NotificationCenter._starters.get(identifier)
        if starter is not None:
            starter()
        name = NotificationCenter._names[identifier - 1] if 0 < identifier <= len(NotificationCenter._names) else ""
        table = {
            "didReceiveNewMessages": (("updateNewMessage", "updateNewChannelMessage"), self._received),
            "messagesDeleted": (("updateDeleteMessages", "updateDeleteChannelMessages"), self._removed),
            "replaceMessagesObjects": (("updateEditMessage", "updateEditChannelMessage"), self._edited),
            "messagesRead": (("updateReadHistoryInbox", "updateReadHistoryOutbox", "updateReadChannelInbox", "updateReadChannelOutbox"), lambda update: self._tell(NotificationCenter.messagesRead)),
            "notificationsSettingsUpdated": (("updateNotifySettings",), lambda update: self._tell(NotificationCenter.notificationsSettingsUpdated)),
            "didUpdateReactions": (("updateMessageReactions",), lambda update: self._tell(NotificationCenter.didUpdateReactions, dialog_id_of(update.peer), number(update.msg_id), update.reactions)),
            "updateInterfaces": (("updateUserStatus", "updateUserName", "updateUser"), lambda update: self._tell(NotificationCenter.updateInterfaces, 4))
        }
        entry = table.get(name)
        if entry is not None:
            _ayu.state["tl_observers"].append((entry[0], entry[1]))
            _ayu_tl.publish()

    def _received(self, update):
        message = MessageObject(update.message)
        self._tell(NotificationCenter.didReceiveNewMessages, message.getDialogId(), ArrayList([message]), False, 0)

    def _removed(self, update):
        self._tell(NotificationCenter.messagesDeleted, ArrayList(update.messages), number(getattr(update, "channel_id", 0) or 0), False)

    def _edited(self, update):
        message = MessageObject(update.message)
        self._tell(NotificationCenter.replaceMessagesObjects, message.getDialogId(), ArrayList([message]), False)


for _index, _name in enumerate(NotificationCenter._names):
    setattr(NotificationCenter, _name, NotificationIds(_index + 1, _name))
NotificationCenter.NotificationCenterDelegate = provide("org.telegram.messenger.NotificationCenter.NotificationCenterDelegate")


class MediaDataController(Controller):
    _path = "org.telegram.messenger.MediaDataController"
    TYPE_IMAGE = 0
    TYPE_MASK = 1
    TYPE_FAVE = 2
    TYPE_EMOJI = 4
    TYPE_EMOJIPACKS = 5

    def getEntities(self, holder, *args):
        import markdown_utils
        text = holder[0] if isinstance(holder, list) and holder else holder
        if getattr(text, "spans", None):
            import _ayu_cells
            found = _ayu_cells.entities_of(text)
            if found:
                if isinstance(holder, list) and holder:
                    holder[0] = str(text)
                return found
        parsed = markdown_utils.parse_markdown(str(text))
        if isinstance(holder, list) and holder:
            holder[0] = parsed.text
        return ArrayList([entity.to_tlrpc_object() for entity in parsed.entities])

    def loadReplyMessagesForMessages(self, messages, *args):
        for item in messages or ():
            if item.getReplyMsgId():
                owner = _ayu_tl.native_object("tg.message", str(item.getDialogId()), item.getReplyMsgId())
                if owner is not None:
                    item.replyMessageObject = MessageObject(owner)

    def getStickerSets(self, *args):
        return ArrayList()

    getRecentStickers = getStickerSets
    getRecentGifs = getStickerSets

    def getStickerSet(self, value, *args):
        return None

    def getDraft(self, dialog_id, *args):
        text = _ayu.call_quiet("chat.draft", str(number(dialog_id)))
        return make("draftMessage", message=str(text), date=_ayu.now()) if text else None

    def saveDraft(self, dialog_id, *args):
        text = next((item for item in args if isinstance(item, str)), "")
        _ayu.call_quiet("chat.setDraft", str(number(dialog_id)), text)

    def cleanDraft(self, dialog_id, *args):
        _ayu.call_quiet("chat.setDraft", str(number(dialog_id)), "")

    def loadStickers(self, *args):
        pass

    def addRecentSticker(self, *args):
        pass


class MediaController(Controller):
    _path = "org.telegram.messenger.MediaController"

    @staticmethod
    def saveFile(path, context=None, kind=0, name=None, mime=None, callback=None, *args):
        def done(value, error=None):
            if error:
                _ayu.call_quiet("ui.toast", str(error))
            elif callback is not None:
                notify(callback, "run", path)
        _ayu.call_async("media.save", [_ayu_fs.real(str(path)), {"kind": {0: "photo", 1: "video", 2: "document", 3: "audio"}.get(number(kind), "document"), "name": str(name or "")}], done)


class NotificationsController(Controller):
    _path = "org.telegram.messenger.NotificationsController"

    def getTotalUnreadCount(self):
        return number(_ayu.call_quiet("tg.unread"))

    def showNotifications(self):
        pass

    def removeNotificationsForDialog(self, *args):
        pass

    def cleanup(self):
        pass


class DownloadController(Controller):
    _path = "org.telegram.messenger.DownloadController"
    AUTODOWNLOAD_TYPE_PHOTO = 1
    AUTODOWNLOAD_TYPE_AUDIO = 2
    AUTODOWNLOAD_TYPE_VIDEO = 4
    AUTODOWNLOAD_TYPE_DOCUMENT = 8

    def canDownloadMedia(self, *args):
        return True

    def startDownloadFile(self, document, message=None):
        FileLoader.getInstance().loadFile(document, message)

    def generateObserverTag(self):
        return 1

    def removeLoadingFileObserver(self, *args):
        pass

    addLoadingFileObserver = removeLoadingFileObserver


class LocationController(Controller):
    _path = "org.telegram.messenger.LocationController"

    def getLastKnownLocation(self):
        return None

    def isSharingLocation(self, *args):
        return False


class SecretChatHelper(Controller):
    _path = "org.telegram.messenger.SecretChatHelper"


class UserConfig(Controller):
    _path = "org.telegram.messenger.UserConfig"
    selectedAccount = 0
    MAX_ACCOUNT_COUNT = 1
    MAX_ACCOUNT_DEFAULT_COUNT = 1

    def getClientUserId(self):
        return _ayu.state["me"]

    @property
    def clientUserId(self):
        return _ayu.state["me"]

    def getCurrentUser(self):
        return user_of(_ayu.state["me"]) or make("user", id=_ayu.state["me"], self=True)

    def isClientActivated(self):
        return True

    def isPremium(self):
        return bool(getattr(self.getCurrentUser(), "premium", False))

    hasPremiumOnAccounts = isPremium

    def getClientPhone(self):
        return str(self.getCurrentUser().phone or "")

    def setCurrentUser(self, *args):
        pass

    def saveConfig(self, *args):
        pass

    loadConfig = saveConfig

    def getPreferences(self):
        return phantom("android.content.SharedPreferences")("userconfig")

    def getEmojiStatus(self):
        return UserObject.getEmojiStatusDocumentId(self.getCurrentUser()) or None

    @staticmethod
    def getActivatedAccountsCount(*args):
        return 1

    @staticmethod
    def isValidAccount(account):
        return number(account, -1) == 0


def _deliver(queue, task):
    run_callable(task)


class DispatchQueue(JavaObject):
    _path = "org.telegram.messenger.DispatchQueue"

    def __init__(self, name="queue", *args):
        self.name = str(name)

    def _worker(self):
        return _ayu.current().worker("queue:" + self.name if self.name != "uiQueue" else "main")

    def postRunnable(self, task, delay=0, *args):
        self._worker().post(_deliver, (self, task), number(delay) / 1000)
        return True

    post = postRunnable

    def cancelRunnable(self, task):
        self._worker().discard(lambda entry: entry[2] is _deliver and same(entry[3][1], task))

    def cancelRunnables(self, tasks):
        for task in tasks:
            self.cancelRunnable(task)

    def getHandler(self):
        return phantom("android.os.Handler")(phantom("android.os.Looper")(self._worker()))

    def isReady(self):
        return True

    def cleanupQueue(self):
        self._worker().discard(lambda entry: True)

    def recycle(self):
        self.cleanupQueue()

    def getName(self):
        return self.name

    setName = lambda self, name: setattr(self, "name", str(name))

    def start(self):
        pass


class Utilities(JavaObject):
    _path = "org.telegram.messenger.Utilities"
    stageQueue = DispatchQueue("stageQueue")
    globalQueue = DispatchQueue("globalQueue")
    cacheClearQueue = DispatchQueue("cacheClearQueue")
    searchQueue = DispatchQueue("searchQueue")
    phoneBookQueue = DispatchQueue("phoneBookQueue")
    themeQueue = DispatchQueue("themeQueue")
    externalNetworkQueue = DispatchQueue("externalNetworkQueue")
    videoPlayerQueue = DispatchQueue("videoPlayerQueue")
    pluginsQueue = DispatchQueue("pluginsQueue")

    @staticmethod
    def MD5(text):
        import hashlib
        return hashlib.md5(str(text).encode("utf-8")).hexdigest() if text is not None else None

    @staticmethod
    def SHA256(data):
        import hashlib
        return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else bytes(data)).hexdigest()

    @staticmethod
    def parseInt(value):
        import re
        found = re.search(r"-?\d+", str(value if value is not None else ""))
        return int(found.group(0)) if found else 0

    parseLong = parseInt

    @staticmethod
    def parseIntToInt(value):
        return Utilities.parseInt(value)

    @staticmethod
    def bytesToHex(data):
        return bytes(data).hex().upper() if data is not None else ""

    @staticmethod
    def hexToBytes(text):
        return bytes.fromhex(str(text)) if text is not None else None

    @staticmethod
    def clamp(value, high, low):
        return max(min(value, high), low)

    @staticmethod
    def generateRandomString(size=16):
        import random
        return "".join(random.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(number(size, 16)))

    @staticmethod
    def getRootCause(error):
        return error


class _Random(JavaObject):
    def nextLong(self):
        return _ayu_tl.random_long()

    def nextInt(self, *args):
        import random
        return random.randrange(number(args[0])) if args else random.getrandbits(31)


Utilities.random = _Random()
Utilities.fastRandom = Utilities.random
for _name in ("Callback", "Callback0Return", "CallbackReturn", "Callback2", "Callback3", "Callback2Return", "CallbackVoidReturn", "IndexedConsumer"):
    setattr(Utilities, _name, provide("org.telegram.messenger.Utilities." + _name))


class ApplicationLoader(JavaObject):
    _path = "org.telegram.messenger.ApplicationLoader"
    mainInterfacePaused = False
    externalInterfacePaused = False
    isScreenOn = True
    mainInterfaceStopped = False
    startTime = 0

    @staticmethod
    def isNetworkOnline(*args):
        return True

    isConnectedToWiFi = isNetworkOnline
    isConnectedOrConnectingToWiFi = isNetworkOnline
    isNetworkOnlineFast = isNetworkOnline
    isNetworkOnlineRealtime = isNetworkOnline

    @staticmethod
    def isRoaming(*args):
        return False

    isConnectionSlow = isRoaming

    @staticmethod
    def isStandaloneBuild(*args):
        return True

    @staticmethod
    def isBetaBuild(*args):
        return False

    isHuaweiStoreBuild = isBetaBuild

    @staticmethod
    def getApplicationId():
        return ApplicationLoader.applicationContext.getPackageName()

    @staticmethod
    def getFilesDirFixed(*args):
        return ApplicationLoader.applicationContext.getFilesDir()

    @staticmethod
    def postInitApplication():
        pass


def _install_loader():
    context = phantom("android.content.Context")
    ApplicationLoader.applicationContext = context()
    ApplicationLoader.applicationLoaderInstance = ApplicationLoader.applicationContext
    ApplicationLoader.applicationHandler = phantom("android.os.Handler")()


class LocaleInfo(JavaObject):
    _path = "org.telegram.messenger.LocaleController.LocaleInfo"

    def __init__(self):
        self.shortName = _ayu.state["language"]
        self.pluralLangCode = self.shortName
        self.baseLangCode = ""
        self.name = self.shortName
        self.nameEnglish = self.shortName
        self.isRtl = self.shortName in ("ar", "fa", "he", "ur")

    def getLangCode(self):
        return self.shortName

    def isRemote(self):
        return True

    def isLocal(self):
        return False


class Resource(int):
    def __new__(cls, kind, name):
        value = 5381
        for char in kind + "/" + name:
            value = (value * 33 + ord(char)) & 0x3fffffff
        out = int.__new__(cls, 0x40000000 | value)
        out.kind = kind
        out.name = name
        return out


class _ResourceGroup(JavaObject):
    def __init__(self, kind):
        self._kind = kind

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        value = Resource(self._kind, name)
        setattr(self, name, value)
        return value


class R(JavaObject):
    _path = "org.telegram.messenger.R"


for _name in ("drawable", "string", "raw", "color", "id", "layout", "attr", "style", "dimen", "font", "xml", "anim", "bool", "integer", "array", "plurals", "mipmap"):
    _group = _ResourceGroup(_name)
    setattr(R, _name, _group)
    register({"org.telegram.messenger.R." + _name: _group})


class AndroidUtilities(JavaObject):
    _path = "org.telegram.messenger.AndroidUtilities"
    density = 3.0
    statusBarHeight = 141
    navigationBarHeight = 102
    touchSlop = 24.0
    bigScreen = False
    isInMultiwindow = False
    usingHardwareInput = False
    leftBaseline = 72

    @staticmethod
    def runOnUIThread(task, delay=0):
        _ayu.current().worker().post(_deliver, (None, task), number(delay) / 1000)

    @staticmethod
    def cancelRunOnUIThread(task):
        _ayu.current().worker().discard(lambda entry: entry[2] is _deliver and same(entry[3][1], task))

    @staticmethod
    def dp(value=0):
        value = float(value or 0) * 3
        return int(-(-value // 1)) if value else 0

    dpr = dp
    dp2 = dp

    @staticmethod
    def dpf2(value=0):
        return float(value or 0) * 3

    @staticmethod
    def lerp(left, right, ratio):
        return left + (right - left) * ratio

    @staticmethod
    def addToClipboard(text):
        _ayu.call_quiet("system.clipboardSet", str(text))
        return True

    @staticmethod
    def getStringFromClipboard(*args):
        return _ayu.call_quiet("system.clipboardGet") or ""

    @staticmethod
    def isTablet():
        return bool(_ayu.host().get("tablet"))

    isTabletInternal = isTablet

    @staticmethod
    def isSmallTablet():
        return False

    @staticmethod
    def getTypeface(name=""):
        return phantom("android.graphics.Typeface").createFromAsset(None, name)

    @staticmethod
    def bold():
        return phantom("android.graphics.Typeface")("medium")

    @staticmethod
    def getRealScreenSize():
        metrics = phantom("android.util.DisplayMetrics")()
        return phantom("android.graphics.Point")(metrics.widthPixels, metrics.heightPixels)

    @staticmethod
    def getMinTabletSide():
        return AndroidUtilities.getRealScreenSize().x

    @staticmethod
    def formatFileSize(value, *args):
        value = float(number(value))
        for unit in ("B", "KB", "MB"):
            if value < 1024:
                return str(int(value)) + " " + unit if unit == "B" else ("%.1f" % value).rstrip("0").rstrip(".") + " " + unit
            value /= 1024
        return "%.2f GB" % value

    @staticmethod
    def formatShortDuration(value, *args):
        value = number(value)
        hours, rest = divmod(value, 3600)
        return "%d:%02d:%02d" % (hours, rest // 60, rest % 60) if hours else "%d:%02d" % (rest // 60, rest % 60)

    formatDuration = formatShortDuration
    formatLongDuration = formatShortDuration

    @staticmethod
    def replaceTags(text, *args):
        out = phantom("android.text.SpannableStringBuilder")()
        style = phantom("org.telegram.ui.Components.TypefaceSpan")
        text = str(text).replace("<br>", "\n").replace("<br/>", "\n").replace("<b>", "**").replace("</b>", "**")
        for index, part in enumerate(text.split("**")):
            out.append(part, style(AndroidUtilities.bold()) if index % 2 and part else None)
        return out

    @staticmethod
    def replaceSingleTag(text, *args):
        callback = next((item for item in reversed(args) if item is not None and not isinstance(item, (int, float))), None)
        out = phantom("android.text.SpannableStringBuilder")()
        base = phantom("android.text.style.ClickableSpan")

        class Link(base):
            def onClick(self, view=None):
                run_callable(callback)
        for index, part in enumerate(str(text).split("**")):
            out.append(part, Link() if index % 2 and part else None)
        return out

    @staticmethod
    def replaceCharSequence(what, text, value):
        return str(text).replace(str(what), str(value))

    @staticmethod
    def getTrimmedString(text):
        return str(text).strip()

    @staticmethod
    def isEmoji(text):
        return bool(str(text)) and all(ord(char) > 0x2190 for char in str(text))

    @staticmethod
    def removeDiacritics(text):
        import unicodedata
        return "".join(char for char in unicodedata.normalize("NFD", str(text)) if not unicodedata.combining(char))

    @staticmethod
    def showKeyboard(view=None):
        import _ayu_ui
        return _ayu_ui.focus(view, True)

    @staticmethod
    def hideKeyboard(view=None):
        import _ayu_ui
        return _ayu_ui.focus(view, False)

    @staticmethod
    def shakeView(view=None, *args):
        _ayu.call_quiet("ui.haptic", "error")

    shakeViewSpring = shakeView

    @staticmethod
    def vibrateCursor(*args):
        _ayu.call_quiet("ui.haptic", "light")

    @staticmethod
    def openForView(*args):
        path = next((str(item) for item in args if implements(item, "getAbsolutePath")), None)
        message = next((item for item in args if isinstance(item, MessageObject)), None)
        if path is None and message is not None:
            path = str(FileLoader.getInstance().getPathToMessage(message.messageOwner))
        if path:
            _ayu.call_async("system.share", [{"text": "", "files": [_ayu_fs.real(path)]}], None)
            return True
        return False

    openDocument = openForView

    @staticmethod
    def openSharing(fragment, text):
        _ayu.call_async("system.share", [{"text": str(text), "files": []}], None)

    @staticmethod
    def getCacheDir():
        return FileLoader.getDirectory()

    getSharingDirectory = getCacheDir
    getLogsDir = getCacheDir

    @staticmethod
    def generatePicturePath(*args):
        import time
        return phantom("java.io.File")(FileLoader.getDirectory(), "IMG_" + str(int(time.time() * 1000)) + ".jpg")

    @staticmethod
    def generateFileName(kind=0, extension="jpg"):
        import time
        return ("IMG_" if number(kind) == 0 else "VID_") + str(int(time.time() * 1000)) + "." + str(extension)

    @staticmethod
    def copyFile(source, target, *args):
        import _ayu_jlang
        data = _ayu_jlang._source_bytes(source)
        if isinstance(target, _ayu_jlang.OutputStream):
            target.write(data)
        else:
            _ayu_fs.write_bytes(str(target), data)
        return True

    @staticmethod
    def readRes(*args):
        return ""

    @staticmethod
    def getPath(uri):
        return _ayu_fs.plain(uri)

    @staticmethod
    def doCallback(callback):
        run_callable(callback)

    @staticmethod
    def forEachViews(parent, consumer):
        for index in range(parent.getChildCount()):
            notify(consumer, "accept", parent.getChildAt(index))

    @staticmethod
    def updateViewVisibilityAnimated(view, show=True, *args):
        view.setVisibility(0 if show else 8)

    @staticmethod
    def computePerceivedBrightness(color):
        color = number(color)
        return ((color >> 16 & 255) * 0.2126 + (color >> 8 & 255) * 0.7152 + (color & 255) * 0.0722) / 255

    @staticmethod
    def getOffsetColor(left, right, offset, alpha=1.0):
        return phantom("androidx.core.graphics.ColorUtils").blendARGB(left, right, offset)

    @staticmethod
    def getActivity(*args):
        return phantom("org.telegram.ui.LaunchActivity").instance

    findActivity = getActivity

    @staticmethod
    def makeAccessibilityAnnouncement(*args):
        pass

    lockOrientation = makeAccessibilityAnnouncement
    unlockOrientation = makeAccessibilityAnnouncement
    requestAdjustResize = makeAccessibilityAnnouncement
    checkDisplaySize = makeAccessibilityAnnouncement
    setLightStatusBar = makeAccessibilityAnnouncement
    setLightNavigationBar = makeAccessibilityAnnouncement
    setNavigationBarColor = makeAccessibilityAnnouncement
    clearDrawableAnimation = makeAccessibilityAnnouncement
    appCenterLog = makeAccessibilityAnnouncement

    @staticmethod
    def isAccessibilityScreenReaderEnabled():
        return False

    isAccessibilityTouchExplorationEnabled = isAccessibilityScreenReaderEnabled

    @staticmethod
    def getCurrentActionBarHeight():
        return 132


class _DisplaySize:
    def __get__(self, instance, owner):
        return AndroidUtilities.getRealScreenSize()


class _Metrics:
    def __get__(self, instance, owner):
        return phantom("android.util.DisplayMetrics")()


AndroidUtilities.displaySize = _DisplaySize()
AndroidUtilities.displayMetrics = _Metrics()
AndroidUtilities.TYPEFACE_ROBOTO_MEDIUM = "fonts/rmedium.ttf"
AndroidUtilities.TYPEFACE_ROBOTO_MONO = "fonts/rmono.ttf"
AndroidUtilities.TYPEFACE_ROBOTO_MEDIUM_ITALIC = "fonts/rmediumitalic.ttf"


class FileLog(JavaObject):
    _path = "org.telegram.messenger.FileLog"

    @staticmethod
    def d(*args):
        _ayu.log("info", " ".join(str(item) for item in args))

    @staticmethod
    def w(*args):
        _ayu.log("warn", " ".join(str(item) for item in args))

    @staticmethod
    def e(*args):
        for item in args:
            if isinstance(item, BaseException):
                _ayu.report(item)
            elif not isinstance(item, bool):
                _ayu.log("error", item)

    fatal = e


class _BuildInfo:
    def __init__(self, key, default):
        self.key = key
        self.default = default

    def __get__(self, instance, owner):
        return _ayu.host().get(self.key) or self.default


class BuildVars(JavaObject):
    _path = "org.telegram.messenger.BuildVars"
    DEBUG_VERSION = False
    LOGS_ENABLED = False
    DEBUG_PRIVATE_VERSION = False
    BUILD_VERSION = _BuildInfo("build", 1)
    BUILD_VERSION_STRING = _BuildInfo("version", "1.0")
    APP_ID = 0
    APP_HASH = ""

    @staticmethod
    def isBetaApp():
        return False

    @staticmethod
    def isMainApp():
        return False


BuildVars.BuildVersion = BuildVars.BUILD_VERSION


class SharedConfig(JavaObject):
    _path = "org.telegram.messenger.SharedConfig"
    PERFORMANCE_CLASS_LOW = 0
    PERFORMANCE_CLASS_AVERAGE = 1
    PERFORMANCE_CLASS_HIGH = 2
    fontSize = 16
    bubbleRadius = 17
    ivFontSize = 16
    noStatusBar = True
    chatBubbles = False
    useSystemEmoji = True
    debugWebView = False
    inappCamera = True
    currentProxy = None

    @staticmethod
    def getDevicePerformanceClass():
        return 2

    @staticmethod
    def deviceIsHigh():
        return True

    deviceIsAboveAverage = deviceIsHigh

    @staticmethod
    def deviceIsLow():
        return False

    @staticmethod
    def saveConfig():
        pass

    loadConfig = saveConfig

    @staticmethod
    def getPreferences():
        return phantom("android.content.SharedPreferences")("mainconfig")

    @staticmethod
    def isAppUpdateAvailable():
        return False


class Browser(JavaObject):
    _path = "org.telegram.messenger.browser.Browser"

    @staticmethod
    def openUrl(context=None, url="", *args):
        if url is not None and str(url):
            _ayu.call_quiet("chat.openURL", str(url))

    openAsInternalIntent = openUrl
    openUrlInSystemBrowser = openUrl
    openInTelegramBrowser = openUrl

    @staticmethod
    def isInternalUrl(url, *args):
        text = str(url)
        return text.startswith("tg:") or any(host in text for host in ("t.me/", "telegram.me/", "telegram.dog/"))

    isInternalUri = isInternalUrl
    isTelegraphUrl = staticmethod(lambda url, *args: "telegra.ph" in str(url) or "graph.org" in str(url))


class Emoji(JavaObject):
    _path = "org.telegram.messenger.Emoji"

    @staticmethod
    def replaceEmoji(text, *args):
        return text

    @staticmethod
    def getEmojiDrawable(*args):
        return None

    @staticmethod
    def fullyConsistsOfEmojis(text):
        return AndroidUtilities.isEmoji(text)


class ImageLoader(Controller):
    _path = "org.telegram.messenger.ImageLoader"

    @staticmethod
    def loadBitmap(path, *args):
        return phantom("android.graphics.BitmapFactory").decodeFile(str(path))

    @staticmethod
    def getHttpUrlExtension(url, default=""):
        name = str(url).split("?")[0].rsplit("/", 1)[-1]
        return name.rsplit(".", 1)[-1] if "." in name else default

    @staticmethod
    def scaleAndSaveImage(*args):
        return None


_install_loader()
for _class in (DialogObject, UserObject, ChatObject, MessageObject, UserNameResolver, Controller, AccountInstance, MessagesController, MessagesStorage, ContactsController, SendMessageParams, SendMessagesHelper, ImageLocation, FileLoader, NotificationCenter, MediaDataController, MediaController, NotificationsController, DownloadController, LocationController, SecretChatHelper, UserConfig, DispatchQueue, Utilities, ApplicationLoader, LocaleInfo, R, AndroidUtilities, FileLog, BuildVars, SharedConfig, Browser, Emoji, ImageLoader):
    register({_class._path: _class})
register({"org.telegram.messenger.ApplicationLoaderImpl": ApplicationLoader, "org.telegram.messenger.regular.R": R, "org.telegram.messenger.web.R": R})
from _ayu_locale import LocaleController
import _ayu_tgmore
import _ayu_tools
import _ayu_control
import _ayu_player
