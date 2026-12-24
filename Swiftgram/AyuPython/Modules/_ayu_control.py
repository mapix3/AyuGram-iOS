import os
import threading
import time
import _ayu
import _ayu_fs
import _ayu_tg as tg
import _ayu_tl
from _ayu_java import ArrayList, HashMap, JavaObject, implements, is_phantom, notify, phantom, provide, register, run_callable
from _ayu_tg import MessageObject, NotificationCenter, chat_of, dialog_id_of, document_kind, input_channel, input_document, input_peer, input_user, invoke, is_channel, make, number, remember, user_of
from _ayu_tgmore import extends, kind_of, media_kind, pack_of, text_of

FOREVER = 2147483647
PART = 524288
PRIVACY = ("StatusTimestamp", "ChatInvite", "PhoneCall", "PhoneP2P", "ProfilePhoto", "Forwards", "PhoneNumber", "AddedByPhone", "VoiceMessages", "About", None, "Birthday", "StarGiftsAutoSave", "NoPaidMessages")
FILTERS = {0: "PhotoVideo", 1: "Document", 2: "RoundVoice", 3: "Url", 4: "Music", 5: "Gif", 6: "Photos", 7: "Video"}
FLAGS = (("contacts", 1), ("non_contacts", 2), ("groups", 4), ("broadcasts", 8), ("bots", 16), ("exclude_muted", 32), ("exclude_read", 64), ("exclude_archived", 128))
_stock = {}
_uploads = {}
_ayu.resetters.append(_stock.clear)


def post(name, *args):
    NotificationCenter.getInstance().postNotificationName(getattr(NotificationCenter, name), *args)


def finish(action, *args):
    if action is not None and not is_phantom(action):
        notify(action, "run", *args)


def request(name, then=None, /, **fields):
    return invoke(make(name, True, **fields), then)


def ask(name, limit=8, /, **fields):
    if _ayu.current().worker("callbacks").current():
        return None
    ready, found = threading.Event(), []

    def done(response, error=None):
        found.append(response)
        ready.set()
    request(name, done, **fields)
    ready.wait(limit)
    return found[0] if found else None


def kept(key, read, age=300):
    entry = _stock.get(key)
    if entry is None or time.monotonic() - entry[0] > age:
        value = read()
        if value is None:
            return entry[1] if entry is not None else None
        entry = _stock[key] = (time.monotonic(), value)
    return entry[1]


def forget(*keys):
    for key in keys:
        _stock.pop(key, None)


def chatty(done):
    def answer(response, error=None):
        if response is not None:
            source = getattr(response, "updates", None) if kind_of(response) == "messages.invitedUsers" else response
            remember(getattr(source, "users", None), getattr(source, "chats", None))
        done(response, error)
    return answer


def outcome(success=None, failure=None):
    def answer(response, error=None):
        if error is None:
            finish(success)
        elif failure is not None and not is_phantom(failure):
            finish(failure, error)
        else:
            _ayu.log("warn", text_of(error.text))
    return answer


def runnables(args):
    return [item for item in args if item is not None and not is_phantom(item) and (implements(item, "run") or callable(item) and not isinstance(item, (JavaObject, _ayu_tl.TLObject)))]


def random_id():
    return int.from_bytes(os.urandom(8), "little", signed=True) or 1


def reply_header(message):
    return make("inputReplyToMessage", reply_to_msg_id=message.getId())


def send_media(peer, media, text="", replies=(), silent=False):
    out = make("messages.sendMedia", True, peer=input_peer(peer), media=media, message=str(text), silent=bool(silent))
    if replies:
        out.reply_to = reply_header(replies[0])
    return invoke(out)


class DialogFilter(provide("org.telegram.messenger.MessagesController.DialogFilter")):
    def __init__(self, source=None):
        super().__init__()
        self.id = number(getattr(source, "id", 0) or 0)
        title = getattr(source, "title", None)
        self.name = text_of(getattr(title, "text", None))
        self.entities = ArrayList(getattr(title, "entities", None) or ())
        self.title_noanimate = bool(getattr(source, "title_noanimate", False))
        self.emoticon = text_of(getattr(source, "emoticon", None))
        self.color = number(getattr(source, "color", -1), -1) if getattr(source, "color", None) is not None else -1
        self.flags = sum(bit for field, bit in FLAGS if getattr(source, field, False))
        self.unreadCount = self.pendingUnreadCount = self.order = 0
        self.locked = False
        if kind_of(source) == "dialogFilterDefault":
            self.flags = 31
        if kind_of(source) == "dialogFilterChatlist":
            self.flags = 1536 if getattr(source, "has_my_invites", False) else 512
        pinned = [dialog_id_of(peer) for peer in getattr(source, "pinned_peers", None) or ()]
        self.pinnedDialogs = HashMap({item: place for place, item in enumerate(pinned)})
        self.alwaysShow = ArrayList(pinned + [item for item in map(dialog_id_of, getattr(source, "include_peers", None) or ()) if item not in pinned])
        self.neverShow = ArrayList(map(dialog_id_of, getattr(source, "exclude_peers", None) or ()))

    def isDefault(self):
        return self.id == 0

    def isChatlist(self):
        return bool(self.flags & 512)

    @property
    def dialogs(self):
        return ArrayList([item for item in tg.MessagesController.getInstance().getDialogs(0) if self.includesDialog(None, dialog_id_of(item.peer), item)])

    def includesDialog(self, account, dialog_id, dialog=None):
        dialog_id = number(dialog_id)
        if self.isDefault() or dialog_id in self.alwaysShow:
            return True
        if dialog_id in self.neverShow:
            return False
        dialog = dialog if dialog is not None and not is_phantom(dialog) else tg.MessagesController.getInstance().getDialog(dialog_id)
        if dialog is None or self.flags & 128 and number(getattr(dialog, "folder_id", 0) or 0) == 1:
            return False
        if self.flags & 32 and number(getattr(getattr(dialog, "notify_settings", None), "mute_until", 0) or 0) > _ayu.now() and not number(getattr(dialog, "unread_mentions_count", 0) or 0):
            return False
        if self.flags & 64 and not number(dialog.unread_count) and not getattr(dialog, "unread_mark", False):
            return False
        if dialog_id > 0:
            user = user_of(dialog_id)
            bit = 16 if tg.UserObject.isBot(user) else 1 if getattr(user, "contact", False) or dialog_id == _ayu.state["me"] else 2
        else:
            bit = 8 if tg.ChatObject.isChannelAndNotMegaGroup(-dialog_id) else 4
        return bool(self.flags & bit)


def folders():
    found = kept("folders", lambda: ask("messages.getDialogFilters"))
    return ArrayList([DialogFilter(item) for item in getattr(found, "filters", None) or ()])


def loaded(response, name, *args):
    if response is not None:
        remember(getattr(response, "users", None), getattr(response, "chats", None))
    post(name, *args)


register({"org.telegram.messenger.MessagesController.DialogFilter": DialogFilter})


@extends(tg.MessagesController)
class MessagesController:
    def reportSpam(self, dialog, user=None, chat=None, *args):
        tg.invoke(tg.make("messages.reportSpam", True, peer=tg.input_peer(number(dialog) or (user if user is not None else chat))))

    def getGroupCall(self, *args):
        return None

    DIALOG_FILTER_FLAG_CONTACTS = 1
    DIALOG_FILTER_FLAG_NON_CONTACTS = 2
    DIALOG_FILTER_FLAG_GROUPS = 4
    DIALOG_FILTER_FLAG_CHANNELS = 8
    DIALOG_FILTER_FLAG_BOTS = 16
    DIALOG_FILTER_FLAG_EXCLUDE_MUTED = 32
    DIALOG_FILTER_FLAG_EXCLUDE_READ = 64
    DIALOG_FILTER_FLAG_EXCLUDE_ARCHIVED = 128
    DIALOG_FILTER_FLAG_ONLY_ARCHIVED = 256
    DIALOG_FILTER_FLAG_CHATLIST = 512
    DIALOG_FILTER_FLAG_CHATLIST_ADMIN = 1024
    DialogFilter = DialogFilter
    dialogFilters = property(lambda self: folders())
    dialogFiltersById = property(lambda self: HashMap({item.id: item for item in folders()}))
    dialogs_read_inbox_max = property(lambda self: tg._DialogMap(lambda key: getattr(self.getDialog(key), "read_inbox_max_id", None)))
    dialogs_read_outbox_max = property(lambda self: tg._DialogMap(lambda key: getattr(self.getDialog(key), "read_outbox_max_id", None)))

    @staticmethod
    def getGlobalEmojiSettings(*args):
        return tg.MessagesController.getEmojiSettings()

    def getAllFoldersDialogsCount(self):
        return len(self.getDialogs(0)) + len(self.getDialogs(1))

    getTotalDialogsCount = getAllFoldersDialogsCount

    def isFolderEmpty(self, folder):
        return not self.getDialogs(folder)

    def hasHiddenArchive(self):
        return False

    def isInArchive(self, dialog_id):
        return number(getattr(self.getDialog(dialog_id), "folder_id", 0) or 0) == 1

    def isDialogVisible(self, dialog_id, *args):
        return number((_ayu.call_quiet("chat.current") or {}).get("dialogId")) == number(dialog_id)

    def isPromoDialog(self, *args):
        return False

    isJoiningChannel = isPromoDialog
    isClearingDialog = isPromoDialog
    isLoadingDialogs = isPromoDialog
    premiumFeaturesBlocked = isPromoDialog

    def isDialogsEndReached(self, *args):
        return True

    isServerDialogsEndReached = isDialogsEndReached

    def isMonoForum(self, value):
        return tg.ChatObject.isMonoForum(chat_of(-dialog_id_of(value)))

    def isDialogNotificationsSoundEnabled(self, dialog_id, *args):
        return not getattr(getattr(self.getDialog(dialog_id), "notify_settings", None), "silent", False)

    def getDialogUnreadCount(self, dialog):
        return number(getattr(dialog, "unread_count", 0) or 0)

    def getCaptionMaxLengthLimit(self):
        return self.captionLengthLimitPremium if tg.UserConfig.getInstance().isPremium() else self.captionLengthLimitDefault

    def getAboutLimit(self):
        return self.aboutLengthLimitPremium if tg.UserConfig.getInstance().isPremium() else self.aboutLengthLimitDefault

    def isChannelAdmin(self, chat_id, user_id):
        return self.getAdminInChannel(user_id, chat_id) is not None

    def getAdminInChannel(self, user_id, chat_id):
        chat = chat_of(chat_id)
        if not is_channel(chat):
            return None
        found = kept(("admins", number(chat_id)), lambda: ask("channels.getParticipants", channel=input_channel(chat), filter=make("channelParticipantsAdmins"), offset=0, limit=200, hash=0))
        return next((item for item in getattr(found, "participants", None) or () if number(getattr(item, "user_id", 0) or 0) == number(user_id)), None)

    def loadUserInfo(self, user, *args):
        self.loadFullUser(user)
        return self.getUserFull(dialog_id_of(user))

    def loadChatInfo(self, chat_id, *args):
        self.loadFullChat(chat_id)
        latch = next((item for item in args if implements(item, "countDown")), None)
        if latch is not None:
            latch.countDown()
        return self.getChatFull(chat_id)

    def loadDialogs(self, folder=0, *args):
        for action in runnables(args):
            finish(action)
        post("dialogsNeedReload")

    def loadMessages(self, dialog_id, *args):
        flags = [item for item in args if not isinstance(item, bool)] + [0] * 8
        count, max_id, guid = max(1, min(100, number(flags[1]) or 30)), number(flags[2]), number(flags[5])
        load_type = number(flags[6])

        def done(response, error=None):
            source = getattr(response, "messages", None)
            if response is not None:
                remember(response.users, response.chats)
            else:
                source = [item for item in _ayu_tl.native_objects("tg.history", str(number(dialog_id)), {"limit": 2000 if max_id else count}) if not max_id or number(item.id) < max_id][:count]
            found = ArrayList([MessageObject(item) for item in source or ()])
            post("messagesDidLoad", number(dialog_id), count, found, response is None, 0, 0, 0, 0, load_type, len(found) < count, guid, 0, max_id, 0, 0)
        request("messages.getHistory", done, peer=input_peer(number(dialog_id)), offset_id=max_id, offset_date=0, add_offset=0, limit=count, max_id=0, min_id=0, hash=0)

    def ensureMessagesLoaded(self, dialog_id, message_id=0, callback=None, *args):
        notify(callback, "onMessagesLoaded", True)

    def loadDialogPhotos(self, dialog_id, *args):
        def done(response, error=None):
            found = getattr(response, "photos", None)
            if response is not None:
                remember(response.users)
            post("dialogPhotosUpdate", ArrayList(found or ()))
        if number(dialog_id) > 0:
            request("photos.getUserPhotos", done, user_id=input_user(number(dialog_id)), offset=0, max_id=0, limit=80)

    def reloadUser(self, user_id):
        request("users.getUsers", lambda response, error=None: remember(getattr(response, "objects", None)), id=ArrayList([input_user(number(user_id))]))

    def cancelTyping(self, action, dialog_id, thread_id=0):
        if number(dialog_id):
            self.sendTyping(dialog_id, thread_id, 2)

    def addDialogAction(self, *args):
        pass

    onDialogAnimationFinished = addDialogAction
    loadUnknownDialog = addDialogAction

    def checkCanOpenChat(self, *args):
        return True

    def addUsersToChat(self, chat, fragment, users, count=0, *actions):
        for user in users or ():
            self.addUserToChat(chat.id, user)
            finish(actions[0] if actions else None, user)
        finish(actions[-1] if len(actions) > 1 else None)

    def createChat(self, title, users=None, about="", kind=0, *args):
        def done(response, error=None):
            found = getattr(getattr(response, "updates", None) if kind_of(response) == "messages.invitedUsers" else response, "chats", None)
            if found:
                post("chatDidCreated", number(found[0].id))
            else:
                _ayu.log("warn", text_of(getattr(error, "text", None)))
                post("chatDidFailCreate")
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        if number(kind) == 0:
            return request("messages.createChat", chatty(done), users=ArrayList([input_user(item) for item in users or ()]), title=str(title), ttl_period=number(numbers[0]) if numbers else 0)
        return request("channels.createChannel", chatty(done), broadcast=number(kind) == 2, megagroup=number(kind) != 2, forum=number(kind) == 5, title=str(title), about=str(about or ""))

    def convertToMegaGroup(self, context, chat_id, fragment=None, callback=None, *args):
        def done(response, error=None):
            found = next((item for item in getattr(response, "chats", None) or () if is_channel(item)), None)
            if found is not None:
                finish(callback, number(found.id))
            else:
                finish(callback, 0)
                finish(args[0] if args else None)
        request("messages.migrateChat", chatty(done), chat_id=abs(number(chat_id)))

    def changeChatTitle(self, chat_id, title, *args):
        chat = chat_of(chat_id)
        name, fields = ("channels.editTitle", {"channel": input_channel(chat)}) if is_channel(chat) else ("messages.editChatTitle", {"chat_id": abs(number(chat_id))})
        request(name, outcome(*runnables(args)[:2]), title=str(title), **fields)

    def updateChatAbout(self, chat_id, about, *args):
        request("messages.editChatAbout", outcome(), peer=input_peer(-abs(number(chat_id))), about=str(about or ""))

    def updateChannelUserName(self, *args):
        chat_id = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), 0)
        name = next((item for item in args if isinstance(item, str)), "")
        request("channels.updateUsername", outcome(*runnables(args)[:2]), channel=input_channel(chat_of(chat_id)), username=name)

    def toggleChannelForum(self, chat_id, enabled, tabs=False, *args):
        request("channels.toggleForum", outcome(), channel=input_channel(chat_of(chat_id)), enabled=bool(enabled), tabs=bool(tabs) if isinstance(tabs, bool) else False, sidebar=False)

    def toggleChannelSignatures(self, chat_id, signatures, profiles=False):
        request("channels.toggleSignatures", outcome(), channel=input_channel(chat_of(chat_id)), signatures_enabled=bool(signatures), profiles_enabled=bool(profiles))

    def setDialogHistoryTTL(self, dialog_id, period):
        request("messages.setHistoryTTL", outcome(), peer=input_peer(number(dialog_id)), period=number(period))

    def setDefaultBannedRole(self, chat_id, rights, *args):
        request("messages.editChatDefaultBannedRights", outcome(), peer=input_peer(-abs(number(chat_id))), banned_rights=rights)

    def setParticipantBannedRole(self, chat_id, user, chat=None, rights=None, *args):
        member = user if user is not None else chat
        source = chat_of(chat_id)
        if is_channel(source):
            request("channels.editBanned", outcome(*runnables(args)[:1]), channel=input_channel(source), participant=input_peer(member), banned_rights=rights)
        elif getattr(rights, "view_messages", False):
            self.deleteParticipantFromChat(chat_id, member)

    def setUserAdminRole(self, chat_id, user, rights, rank="", *args):
        chat = chat_of(chat_id)
        done = outcome(*runnables(args)[:2])
        if is_channel(chat):
            request("channels.editAdmin", done, channel=input_channel(chat), user_id=input_user(user), admin_rights=rights, rank=str(rank or ""))
        else:
            request("messages.editChatAdmin", done, chat_id=abs(number(chat_id)), user_id=input_user(user), is_admin=any(getattr(rights, name, False) for name in ("change_info", "delete_messages", "ban_users", "invite_users", "pin_messages", "add_admins", "manage_call")))

    def deleteMessagesRange(self, dialog_id, channel_id=0, first=0, last=0, revoke=False, callback=None):
        def step(response, error=None):
            if number(getattr(response, "offset", 0) or 0) > 0:
                go()
            else:
                finish(callback)

        def go():
            request("messages.deleteHistory", step, peer=input_peer(number(dialog_id)), just_clear=True, revoke=bool(revoke), max_id=0, min_date=number(first), max_date=number(last))
        go()

    def deleteUserChannelHistory(self, chat, user=None, source=None, offset=0):
        def step(response, error=None):
            if number(getattr(response, "offset", 0) or 0) > 0:
                self.deleteUserChannelHistory(chat, user, source, response.offset)
        request("channels.deleteParticipantHistory", step, channel=input_channel(chat), participant=input_peer(user if user is not None else source))

    def deleteUserPhoto(self, photo):
        if photo is None:
            _ayu.log("warn", "Only a given profile photo can be removed")
            return
        found = photo if kind_of(photo) == "inputPhoto" else make("inputPhoto", id=number(photo.id), access_hash=number(photo.access_hash), file_reference=photo.file_reference or b"")
        request("photos.deletePhotos", outcome(), id=ArrayList([found]))

    def markDialogAsReadNow(self, dialog_id, *args):
        self.markDialogAsRead(dialog_id)

    def markDialogAsUnread(self, dialog_id, *args):
        request("messages.markDialogUnread", outcome(), unread=True, peer=make("inputDialogPeer", peer=input_peer(number(dialog_id))))

    def markMessageAsRead(self, dialog_id, *args):
        self.markDialogAsRead(dialog_id)

    def _marked(self, name, dialog_id, topic):
        out = make(name, True, peer=input_peer(number(dialog_id)))
        if number(topic):
            out.top_msg_id = number(topic)
        invoke(out, outcome())

    def markMentionsAsRead(self, dialog_id, topic=0):
        self._marked("messages.readMentions", dialog_id, topic)

    def markReactionsAsRead(self, dialog_id, topic=0):
        self._marked("messages.readReactions", dialog_id, topic)

    def unpinAllMessages(self, chat, user=None):
        request("messages.unpinAllMessages", outcome(), peer=input_peer(chat if chat is not None else user))

    def getBlockedPeers(self, reset=False):
        def done(response, error=None):
            for item in getattr(response, "blocked", None) or ():
                self.blockePeers.put(dialog_id_of(item.peer_id), 1)
            loaded(response, "blockedUsersDidLoad")
        request("contacts.getBlocked", done, offset=0, limit=100)

    def addDialogToFolder(self, dialogs, folder, *args):
        values = dialogs if isinstance(dialogs, list) else [dialogs]
        request("folders.editPeerFolders", outcome(), folder_peers=ArrayList([make("inputFolderPeer", peer=input_peer(number(item)), folder_id=number(folder)) for item in values]))
        return len(values)

    def saveGif(self, source, document=None):
        request("messages.saveGif", outcome(), id=input_document(document if document is not None else source), unsave=False)

    def saveRecentSticker(self, source, document=None, mask=False):
        request("messages.saveRecentSticker", outcome(), id=input_document(document if document is not None else source), unsave=False, attached=bool(mask))

    def updateEmojiStatus(self, *args):
        status = next((item for item in args if isinstance(item, _ayu_tl.TLObject)), None)
        request("account.updateEmojiStatus", outcome(), emoji_status=status if status is not None else make("emojiStatusEmpty"))

    def getSendAsPeers(self, dialog_id):
        return kept(("senders", number(dialog_id)), lambda: ask("channels.getSendAs", peer=input_peer(number(dialog_id))))


@extends(tg.SendMessagesHelper)
class SendMessagesHelper:
    delayedMessages = property(lambda self: HashMap())

    @staticmethod
    def prepareSendingLocation(*args):
        place = next((item for item in args if implements(item, "getLatitude")), None)
        if place is not None:
            send_media(tg.SendMessagesHelper._dialog(args), make("inputMediaGeoPoint", geo_point=make("inputGeoPoint", lat=float(place.getLatitude()), long=float(place.getLongitude()))))

    @staticmethod
    def prepareSendingBotContextResult(*args):
        result = next((item for item in args if getattr(type(item), "_type", "") == "BotInlineResult"), None)
        params = next((item for item in args if isinstance(item, dict)), {})
        if result is None or not params.get("query_id"):
            _ayu.log("warn", "The inline result has no query")
            return
        replies = [item for item in args if isinstance(item, MessageObject)]
        flags = [item for item in args if isinstance(item, bool)]
        out = make("messages.sendInlineBotResult", True, peer=input_peer(tg.SendMessagesHelper._dialog(args)), random_id=random_id(), query_id=number(params.get("query_id")), id=str(result.id), clear_draft=True, silent=not flags[0] if flags else False)
        if replies:
            out.reply_to = reply_header(replies[0])
        invoke(out, outcome())

    @staticmethod
    def checkUpdateStickersOrder(text):
        return bool(getattr(text, "spans", None)) and any(getattr(item, "documentId", 0) or getattr(item, "document", None) for item in text.getSpans(0, len(text), phantom("org.telegram.ui.Components.AnimatedEmojiSpan")))

    def sendCurrentLocation(self, *args):
        _ayu.log("warn", "Plugins cannot read the location")

    def sendNotificationCallback(self, dialog_id, message_id, data):
        request("messages.getBotCallbackAnswer", outcome(), peer=input_peer(number(dialog_id)), msg_id=number(message_id), data=data)

    def sendGame(self, peer, game, *args):
        if peer is None or game is None:
            return False
        send_media(peer, game)
        return True

    def sendScreenshotMessage(self, user, message_id=0, *args):
        request("messages.sendScreenshotNotification", outcome(), peer=input_peer(user), reply_to=make("inputReplyToMessage", reply_to_msg_id=number(message_id)), random_id=random_id())

    def getNextRandomId(self):
        return random_id()


def _saved(name, field, **fields):
    found = kept((name, tuple(fields.items())), lambda: ask(name, hash=0, **fields))
    return ArrayList(getattr(found, field, None) or ())


def _box(source):
    base = _ayu_tl.class_for("messages.stickerSet")

    class Box(base):
        def __getattr__(self, name):
            if name in ("documents", "packs", "keywords"):
                found = kept(("pack", number(source.id)), lambda: ask("messages.getStickerSet", stickerset=make("inputStickerSetID", id=source.id, access_hash=source.access_hash), hash=0), 3600)
                for field in ("documents", "packs", "keywords"):
                    self.__dict__[field] = getattr(found, field, None) or ArrayList()
                return self.__dict__[name]
            return super().__getattr__(name)
    Box.__name__ = base.__name__
    out = Box()
    out.set = source
    return out


SETS = {0: "messages.getAllStickers", 1: "messages.getMaskStickers", 5: "messages.getEmojiStickers"}


def _packs(kind):
    return ArrayList([_box(item) for item in _saved(SETS[number(kind)], "sets")]) if number(kind) in SETS else ArrayList()


def _reaction(value):
    return text_of(getattr(value, "emoticon", None)) or (("animated_" + str(value.document_id)) if getattr(value, "document_id", None) else "")


@extends(tg.MediaDataController)
class MediaDataController:
    TYPE_FEATURED = 3
    TYPE_FEATURED_EMOJIPACKS = 6
    TYPE_PREMIUM_STICKERS = 7
    TYPE_GREETINGS = 3
    MEDIA_PHOTOVIDEO = 0
    MEDIA_FILE = 1
    MEDIA_AUDIO = 2
    MEDIA_URL = 3
    MEDIA_MUSIC = 4
    MEDIA_GIF = 5
    MEDIA_PHOTOS_ONLY = 6
    MEDIA_VIDEOS_ONLY = 7
    getMediaType = staticmethod(media_kind)
    getInputStickerSet = staticmethod(pack_of)

    @staticmethod
    def calcHash(value, item):
        size = 0xffffffffffffffff
        value = number(value) & size
        value ^= value >> 21
        value ^= value << 35 & size
        value ^= value >> 4
        value = value + number(item) & size
        return value - (1 << 64) if value >> 63 else value

    @staticmethod
    def getStickerSetId(document):
        pack = pack_of(document)
        return number(getattr(pack, "id", 0) or 0) or -1 if pack is not None else -1

    @staticmethod
    def canCreateAttachedMenuBot(*args):
        return False

    def getStickerSets(self, kind=0):
        return _packs(kind)

    def getStickerSet(self, value, *args):
        callback = next((item for item in args if item is not None and not isinstance(item, (bool, int))), None)
        name = text_of(getattr(value, "short_name", None)).lower()
        key = ("pack", number(getattr(value, "id", 0) or 0)) if number(getattr(value, "id", 0) or 0) else ("named", name or kind_of(value))
        entry = _stock.get(key)
        if entry is not None:
            notify(callback, "run", entry[1])
            return entry[1]
        if value is None or any(item is True for item in args):
            notify(callback, "run", None)
            return None

        def done(response, error=None):
            if response is not None:
                _stock[key] = _stock[("pack", number(response.set.id))] = (time.monotonic(), response)
                post("groupStickersDidLoad", number(response.set.id), response)
            notify(callback, "run", response)
        request("messages.getStickerSet", done, stickerset=value, hash=0)
        return None

    def _installed(self, check):
        return next((item for kind in SETS for item in _packs(kind) if check(item.set)), None)

    def getStickerSetById(self, identifier):
        entry = _stock.get(("pack", number(identifier)))
        return entry[1] if entry is not None else self._installed(lambda item: number(item.id) == number(identifier))

    def getStickerSetByName(self, name):
        return self._installed(lambda item: text_of(item.short_name).lower() == text_of(name).lower())

    getStickerSetByEmojiOrName = getStickerSetByName

    def isStickerPackInstalled(self, value, *args):
        return (self.getStickerSetByName(value) if isinstance(value, str) else self._installed(lambda item: number(item.id) == number(value))) is not None

    def toggleStickerSet(self, context, value, action=2, *args):
        source = getattr(value, "set", None) or value
        pack = make("inputStickerSetID", id=number(source.id), access_hash=number(source.access_hash))

        def done(response, error=None):
            for name in SETS.values():
                forget((name, ()))
            outcome()(response, error)
            post("stickersDidLoad", 0, True)
        if number(action) == 0:
            request("messages.uninstallStickerSet", done, stickerset=pack)
        else:
            request("messages.installStickerSet", done, stickerset=pack, archived=number(action) == 1)

    def loadStickers(self, kind=0, *args):
        forget((SETS.get(number(kind)), ()))
        post("stickersDidLoad", number(kind), True)

    def getAllStickers(self):
        out = HashMap()
        for item in _packs(0):
            documents = {number(value.id): value for value in item.documents}
            for pack in item.packs:
                out.setdefault(text_of(pack.emoticon), ArrayList()).extend(documents[number(value)] for value in pack.documents if number(value) in documents)
        return out

    def getRecentStickers(self, kind=0, *args):
        if number(kind) == 2:
            return _saved("messages.getFavedStickers", "stickers")
        return _saved("messages.getRecentStickers", "stickers", attached=number(kind) == 1)

    getRecentStickersNoCopy = getRecentStickers

    def getRecentGifs(self):
        return _saved("messages.getSavedGifs", "gifs")

    def isStickerInFavorites(self, document):
        return document is not None and any(number(item.id) == number(document.id) for item in self.getRecentStickers(2))

    def addRecentSticker(self, kind, source, document, date=0, remove=False):
        forget(("messages.getFavedStickers", ()), ("messages.getRecentStickers", (("attached", number(kind) == 1),)))
        if number(kind) == 2:
            request("messages.faveSticker", outcome(), id=input_document(document), unfave=bool(remove))
        else:
            request("messages.saveRecentSticker", outcome(), id=input_document(document), unsave=bool(remove), attached=number(kind) == 1)

    def addRecentGif(self, document, *args):
        forget(("messages.getSavedGifs", ()))
        request("messages.saveGif", outcome(), id=input_document(document), unsave=False)

    def removeRecentGif(self, document):
        forget(("messages.getSavedGifs", ()))
        request("messages.saveGif", outcome(), id=input_document(document), unsave=True)

    def hasRecentGif(self, document):
        return any(number(item.id) == number(document.id) for item in self.getRecentGifs())

    def loadRecents(self, kind=0, gif=False, *args):
        post("recentDocumentsDidLoad", bool(gif), number(kind))

    def getReactionsList(self):
        return _saved("messages.getAvailableReactions", "reactions")

    def getEnabledReactionsList(self):
        return ArrayList([item for item in self.getReactionsList() if not getattr(item, "inactive", False)])

    def getReactionsMap(self):
        return HashMap({text_of(item.reaction): item for item in self.getReactionsList()})

    def getTopReactions(self):
        return _saved("messages.getTopReactions", "reactions", limit=100)

    def getRecentReactions(self):
        return _saved("messages.getRecentReactions", "reactions", limit=50)

    def getDoubleTapReaction(self):
        found = kept("config", lambda: ask("help.getConfig"), 3600)
        return _reaction(getattr(found, "reactions_default", None)) or None

    def setDoubleTapReaction(self, value):
        text = str(value)
        forget("config")
        request("messages.setDefaultReaction", outcome(), reaction=make("reactionCustomEmoji", document_id=number(text[9:])) if text.startswith("animated_") else make("reactionEmoji", emoticon=text))

    def _found(self, dialog_id, text, kind, count, before, done, topic=0):
        out = make("messages.search", True, peer=input_peer(number(dialog_id)), q=str(text or ""), filter=make("inputMessagesFilter" + (FILTERS.get(kind) or "Empty")), min_date=0, max_date=0, offset_id=number(before), add_offset=0, limit=count, max_id=0, min_id=0, hash=0)
        if number(topic):
            out.top_msg_id = number(topic)

        def answer(response, error=None):
            if response is not None:
                remember(response.users, response.chats)
            found = ArrayList([MessageObject(item) for item in getattr(response, "messages", None) or ()])
            done(found, max(len(found), number(getattr(response, "count", 0) or 0)))
        invoke(out, answer)

    def searchMessagesInChat(self, query, dialog_id, merge=0, guid=0, *args):
        def done(found, total):
            self._results = found
            post("chatSearchResultsAvailable", number(guid), found[0].getId() if found else 0, 0, number(dialog_id), 0, total, True)
        self._found(dialog_id, query, None, 100, 0, done)

    def getFoundMessageObjects(self):
        return ArrayList(self.__dict__.get("_results") or ())

    def loadMedia(self, dialog_id, count=50, max_id=0, min_id=0, kind=0, topic=0, cached=0, guid=0, *args):
        def done(found, total):
            post("mediaDidLoad", number(dialog_id), total, found, number(guid), number(kind), len(found) < number(count), False, 0)
        self._found(dialog_id, "", number(kind), max(1, min(100, number(count))), max_id, done, topic)

    def loadPinnedMessages(self, dialog_id, before=0, *args):
        def done(found, total):
            post("pinnedInfoDidLoad", number(dialog_id), ArrayList([item.getId() for item in found]), HashMap({item.getId(): item for item in found}), total, len(found) >= total)
        self._found(dialog_id, "", "pinned", 40, before, done)

    def getEmojiAnimatedSticker(self, text):
        found = kept("animated-emoji", lambda: ask("messages.getStickerSet", stickerset=make("inputStickerSetAnimatedEmoji"), hash=0), 3600)
        wanted = str(text).replace("\ufe0f", "")
        place = next((item.documents[0] for item in getattr(found, "packs", None) or () if text_of(item.emoticon).replace("\ufe0f", "") == wanted and item.documents), None)
        return next((item for item in getattr(found, "documents", None) or () if number(item.id) == number(place)), None) if place is not None else None


FILTERS["pinned"] = "Pinned"


def _silence(until):
    return make("inputPeerNotifySettings", flags=4, mute_until=until)


def _rules(value):
    kind = number(value, -1)
    return make({0: "inputNotifyChats", 1: "inputNotifyUsers", 2: "inputNotifyBroadcasts"}[kind])


@extends(tg.NotificationsController)
class NotificationsController:
    SETTING_SOUND_ON = 0
    SETTING_SOUND_OFF = 1
    SETTING_MUTE_HOUR = 0
    SETTING_MUTE_8_HOURS = 1
    SETTING_MUTE_2_DAYS = 2
    SETTING_MUTE_FOREVER = 3
    SETTING_MUTE_UNMUTE = 4
    SETTING_MUTE_CUSTOM = 5
    TYPE_GROUP = 0
    TYPE_PRIVATE = 1
    TYPE_CHANNEL = 2
    OTHER_NOTIFICATIONS_CHANNEL = "Other3"
    notificationsQueue = tg.DispatchQueue("notificationsQueue")

    @staticmethod
    def checkOtherNotificationsChannel():
        pass

    @staticmethod
    def getSharedPrefKey(dialog_id, topic=0, *args):
        return str(number(dialog_id)) + ("_" + str(number(topic)) if number(topic) else "")

    def _mute(self, dialog_id, until, topic=0):
        peer = make("inputNotifyForumTopic", peer=input_peer(number(dialog_id)), top_msg_id=number(topic)) if number(topic) else make("inputNotifyPeer", peer=input_peer(number(dialog_id)))
        request("account.updateNotifySettings", outcome(lambda: post("notificationsSettingsUpdated")), peer=peer, settings=_silence(until))

    def setDialogNotificationsSettings(self, dialog_id, *args):
        setting = number(args[-1]) if args else 3
        delay = {0: 3600, 1: 28800, 2: 172800}.get(setting)
        self._mute(dialog_id, 0 if setting == 4 else FOREVER if delay is None else _ayu.now() + delay, args[0] if len(args) > 1 else 0)

    def muteUntil(self, dialog_id, *args):
        delay = number(args[-1]) if args else 0
        self._mute(dialog_id, 0 if delay == 0 else FOREVER if delay >= FOREVER else _ayu.now() + delay, args[0] if len(args) > 1 else 0)

    def muteDialog(self, dialog_id, topic=0, mute=True):
        self._mute(dialog_id, FOREVER if mute else 0, topic if not isinstance(topic, bool) else 0)

    def isGlobalNotificationsEnabled(self, value, *args):
        kind = number(value)
        if kind not in (0, 1, 2):
            kind = 1 if kind > 0 else 2 if tg.ChatObject.isChannelAndNotMegaGroup(-kind) else 0
        found = kept(("alerts", kind), lambda: ask("account.getNotifySettings", peer=_rules(kind)), 60)
        return number(getattr(found, "mute_until", 0) or 0) < _ayu.now()

    def setGlobalNotificationsEnabled(self, kind, until):
        forget(("alerts", number(kind)))
        request("account.updateNotifySettings", outcome(lambda: post("notificationsSettingsUpdated")), peer=_rules(kind), settings=_silence(min(FOREVER, number(until))))

    def updateServerNotificationsSettings(self, *args):
        pass

    setOpenedDialogId = updateServerNotificationsSettings
    updateBadge = updateServerNotificationsSettings
    playOutChatSound = updateServerNotificationsSettings
    processNewMessages = updateServerNotificationsSettings
    loadTopicsNotificationsExceptions = updateServerNotificationsSettings


def _header(path):
    try:
        with open(_ayu_fs.real(_ayu_fs.plain(path)), "rb") as source:
            return source.read(36)
    except OSError:
        return b""


@extends(tg.MediaController)
class MediaController:
    @staticmethod
    def isGif(path):
        return _header(path).startswith(b"GIF")

    @staticmethod
    def isWebp(path):
        found = _header(path)
        return found[:4] == b"RIFF" and found[8:12] == b"WEBP"

    @staticmethod
    def getStickerExt(path):
        found = _header(path)
        return "webp" if MediaController.isWebp(path) else "tgs" if found[:2] == b"\x1f\x8b" else "webm" if found[:4] == b"\x1aE\xdf\xa3" else None

    @staticmethod
    def isOpusFile(path):
        return int(_header(path)[:4] == b"OggS" and b"OpusHead" in _header(path))

    @staticmethod
    def getFileName(path):
        return str(_ayu_fs.plain(path)).rstrip("/").rsplit("/", 1)[-1] or None

    @staticmethod
    def getVideoBitrate(path):
        found = _ayu.call_quiet("media.info", _ayu_fs.real(_ayu_fs.plain(path))) or {}
        return number(found.get("bitrate")) or -1

    @staticmethod
    def copyFileToCache(path, extension="", limit=-1, *args):
        import shutil
        source = _ayu_fs.real(_ayu_fs.plain(path))
        if not os.path.isfile(source) or 0 <= number(limit) < os.path.getsize(source):
            return None
        name = tg.FileLoader.fixFileName(MediaController.getFileName(path) or "") or str(random_id() & FOREVER) + "." + str(extension)
        target = str(phantom("java.io.File")(tg.FileLoader.getDirectory(4), name))
        if _ayu_fs.real(target) != source:
            shutil.copyfile(source, _ayu_fs.real(target))
        return target

    @staticmethod
    def saveFilesFromMessages(context, account, messages, done=None):
        items, count = list(messages or ()), [0]

        def step():
            if not items:
                finish(done, count[0])
                return
            item = items.pop(0)

            def ready(path, error=None):
                if path:
                    kind = document_kind(item.getDocument()) if item.getDocument() is not None else "photo"
                    tg.MediaController.saveFile(path, None, {"photo": 0, "video": 1, "gif": 1, "round": 1, "music": 3, "voice": 3}.get(kind, 2), item.getDocumentName())
                    count[0] += 1
                step()
            _ayu.call_async("media.fetch", [tg.media_reference(item)], ready)
        step()

    @staticmethod
    def loadGalleryPhotosAlbums(*args):
        _ayu.log("warn", "Plugins cannot list the photo library, use the photo picker")

    @staticmethod
    def findTrack(*args):
        return -5


def _side(size):
    return number(getattr(size, "w", 0) or 0), number(getattr(size, "h", 0) or 0)


@extends(tg.FileLoader)
class FileLoader:
    @staticmethod
    def getClosestPhotoSizeWithSize(sizes, side=1280, by_min=False, ignore=None, no_stripped=False):
        best, last = None, 0
        for size in sizes or ():
            if size is None or size is ignore or kind_of(size) in ("photoSizeEmpty", "photoPathSize") or no_stripped and kind_of(size) == "photoStrippedSize":
                continue
            current = min(_side(size)) if by_min else max(_side(size))
            if best is None or kind_of(best) == "photoCachedSize" or kind_of(best) == "photoStrippedSize" or last < current <= number(side):
                best, last = size, current
        return best

    @staticmethod
    def getClosestVideoSizeWithSize(sizes, side=1280, by_min=False, *args):
        best, last = None, 0
        for size in sizes or ():
            if kind_of(size) != "videoSize":
                continue
            current = min(_side(size)) if by_min else max(_side(size))
            if best is None or last < current <= number(side):
                best, last = size, current
        return best

    def getPathToPhotoSize(self, size, *args):
        return self.getPathToAttach(size)

    @staticmethod
    def getInternalCacheDir():
        return tg.FileLoader.getDirectory(4)

    @staticmethod
    def isVideoMimeType(mime):
        return text_of(mime) == "video/mp4"

    @staticmethod
    def getMessageFileName(message):
        media = tg.MessageObject.getMedia(message)
        document = getattr(media, "document", None)
        if document is not None:
            return tg.FileLoader.getAttachFileName(document)
        sizes = getattr(getattr(media, "photo", None), "sizes", None)
        return tg.FileLoader.getAttachFileName(FileLoader.getClosestPhotoSizeWithSize(sizes, 1280)) if sizes else ""

    @staticmethod
    def getDialogPhotoId(value):
        return number(getattr(getattr(value, "photo", None), "photo_id", 0) or 0)

    @staticmethod
    def getDialogIdFromParent(value):
        return dialog_id_of(value)

    @staticmethod
    def isSamePhoto(left, right):
        first, second = tg.FileLoader.getAttachFileName(left), tg.FileLoader.getAttachFileName(right)
        return bool(first) and first == second or number(getattr(left, "photo_id", -1) or -1, -1) == number(getattr(right, "photo_id", -2) or -2, -2)

    def deleteFiles(self, files, kind=0):
        for item in files or ():
            place = _ayu_fs.real(str(item))
            if os.path.isfile(place):
                os.remove(place)

    def isLoadingVideo(self, document, *args):
        return self.isLoadingFile(tg.FileLoader.getAttachFileName(document))

    def setLoadingVideo(self, *args):
        pass

    removeLoadingVideo = setLoadingVideo
    checkCurrentDownloadsFiles = setLoadingVideo

    def getCurrentLoadingFiles(self, result=None):
        return ArrayList()

    getRecentLoadingFiles = getCurrentLoadingFiles

    def uploadFile(self, path, *args):
        import hashlib
        key = str(path)
        if key in _uploads:
            return
        try:
            source = open(_ayu_fs.real(_ayu_fs.plain(path)), "rb")
        except OSError as error:
            _ayu.log("warn", str(error))
            post("fileUploadFailed", key, False)
            return
        total = os.fstat(source.fileno()).st_size
        big, count, identifier = total > 10485760, max(1, (total + PART - 1) // PART), random_id()
        digest = hashlib.md5()
        _uploads[key] = identifier

        def end(name, *values):
            source.close()
            _uploads.pop(key, None)
            post(name, key, *values)

        def step(index):
            if _uploads.get(key) != identifier:
                source.close()
                return
            data = source.read(PART)
            digest.update(data)

            def done(response, error=None):
                if error is not None:
                    _ayu.log("warn", text_of(error.text))
                    end("fileUploadFailed", False)
                    return
                post("fileUploadProgressChanged", key, min(total, (index + 1) * PART), total, False)
                if index + 1 < count:
                    step(index + 1)
                    return
                name = key.rsplit("/", 1)[-1]
                file = make("inputFileBig", id=identifier, parts=count, name=name) if big else make("inputFile", id=identifier, parts=count, name=name, md5_checksum=digest.hexdigest())
                end("fileUploaded", file, None, None, None, total)
            if big:
                request("upload.saveBigFilePart", done, file_id=identifier, file_part=index, file_total_parts=count, bytes=data)
            else:
                request("upload.saveFilePart", done, file_id=identifier, file_part=index, bytes=data)
        step(0)

    def cancelFileUpload(self, path, *args):
        _uploads.pop(str(path), None)


@extends(NotificationCenter)
class Center:
    def doOnIdle(self, action, *args):
        run_callable(action)

    def listenOnce(self, identifier, callback):
        center = self

        class Observer:
            def didReceivedNotification(self, name, account, args):
                center.removeObserver(self, identifier)
                finish(callback)
        observer = Observer()
        self.addObserver(observer, identifier)
        return lambda: center.removeObserver(observer, identifier)

    def postNotificationDebounced(self, identifier, *args):
        waiting = self.__dict__.setdefault("_waiting", {})
        key = int(identifier)
        if key in waiting:
            _ayu.cancel(waiting[key])
        waiting[key] = _ayu.later(lambda: (waiting.pop(key, None), self.postNotificationName(identifier, *args)), 250)


@extends(tg.ContactsController)
class ContactsController:
    contactsLoaded = True
    contactsBook = property(lambda self: HashMap())
    phoneBookContacts = property(lambda self: ArrayList())

    def loadContacts(self, *args):
        post("contactsDidLoad")

    def isLoadingContacts(self):
        return False

    hasContactsPermission = isLoadingContacts

    def checkContacts(self):
        pass

    readContacts = checkContacts
    forceImportContacts = checkContacts

    def loadPrivacySettings(self):
        for key in [key for key in _stock if isinstance(key, tuple) and key[0] == "privacy"]:
            _stock.pop(key, None)
        post("privacyRulesUpdated")

    def getPrivacyRules(self, kind):
        name = PRIVACY[number(kind)] if 0 <= number(kind, -1) < len(PRIVACY) else None
        if name is None:
            return None
        found = kept(("privacy", name), lambda: ask("account.getPrivacy", key=make("inputPrivacyKey" + name)))
        return ArrayList(found.rules) if found is not None else None


for _index, _name in enumerate(("LASTSEEN", "INVITE", "CALLS", "P2P", "PHOTO", "FORWARDS", "PHONE", "ADDED_BY_PHONE", "VOICE_MESSAGES", "BIO", "MESSAGES", "BIRTHDAY", "GIFTS", "NO_PAID_MESSAGES")):
    setattr(tg.ContactsController, "PRIVACY_RULES_TYPE_" + _name, _index)


@extends(tg.DownloadController)
class DownloadController:
    downloadingFiles = property(lambda self: ArrayList())
    recentDownloadingFiles = property(lambda self: ArrayList())

    def onDownloadComplete(self, *args):
        pass

    checkAutodownloadSettings = onDownloadComplete
    loadDownloadingFiles = onDownloadComplete


@extends(tg.UserConfig)
class UserConfig:
    lastSendMessageId = -210000

    @staticmethod
    def getMaxAccountCount(*args):
        return 1

    def getNewMessageId(self):
        self.lastSendMessageId -= 1
        return self.lastSendMessageId
