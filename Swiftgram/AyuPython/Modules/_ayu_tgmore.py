import re
import time
import _ayu
import _ayu_tg as tg
from _ayu_java import ArrayList, implements, is_phantom, phantom, provide
from _ayu_tg import attribute_of, chat_of, dialog_id_of, document_kind, is_channel, number


def extends(target):
    def apply(source):
        for name, value in vars(source).items():
            if not name.startswith("__"):
                setattr(target, name, value)
        return target
    return apply


class Field:
    def __init__(self, read):
        self.read = read

    def __get__(self, instance, owner=None):
        return self if instance is None else self.read(instance)


def kind_of(value):
    return getattr(type(value), "_name", "")


def subject(*args):
    found = next((item for item in args if isinstance(item, tg.MessageObject) or kind_of(item).startswith("message")), None)
    return found if found is None or isinstance(found, tg.MessageObject) else tg.MessageObject(0, found, False, False)


def text_of(value):
    return "" if value is None or is_phantom(value) else str(value)


def russian():
    return _ayu.state["language"] in ("ru", "uk", "be")


def picture_of(value):
    photo = getattr(value, "photo", None)
    return None if photo is None or kind_of(photo).endswith("Empty") else photo


def _color(value, name, field, default):
    found = getattr(getattr(value, name, None), field, None)
    return default if found is None else number(found)


@extends(tg.UserObject)
class UserObject:
    @staticmethod
    def hasPhoto(user):
        return picture_of(user) is not None

    @staticmethod
    def getPhoto(user):
        return picture_of(user)

    @staticmethod
    def hasFallbackPhoto(full):
        photo = getattr(full, "fallback_photo", None)
        return photo is not None and not kind_of(photo).endswith("Empty")

    @staticmethod
    def getColorId(user):
        return _color(user, "color", "color", number(getattr(user, "id", 0)) % 7)

    @staticmethod
    def getEmojiId(user):
        return _color(user, "color", "background_emoji_id", 0)

    @staticmethod
    def getProfileColorId(user):
        return _color(user, "profile_color", "color", -1)

    @staticmethod
    def getProfileEmojiId(user):
        return _color(user, "profile_color", "background_emoji_id", 0)

    @staticmethod
    def isBotForum(user):
        return bool(getattr(user, "bot_forum_view", False))

    @staticmethod
    def areGiftsDisabled(full):
        full = tg.MessagesController.getInstance().getUserFull(full) if isinstance(full, int) else full
        rules = getattr(full, "disallowed_gifts", None)
        return rules is not None and all(getattr(rules, name, False) for name in ("disallow_unlimited_stargifts", "disallow_limited_stargifts", "disallow_unique_stargifts", "disallow_premium_gifts"))


BANS = {0: "pin_messages", 1: "change_info", 3: "invite_users", 6: "send_messages", 7: "send_media", 8: "send_stickers", 9: "embed_links", 10: "send_polls", 11: "view_messages", 15: "manage_topics", 16: "send_photos", 17: "send_videos", 18: "send_audios", 19: "send_docs", 20: "send_voices", 21: "send_roundvideos", 22: "send_plain", 23: "send_gifs"}
RIGHTS = {0: "pin_messages", 1: "change_info", 2: "ban_users", 3: "invite_users", 4: "add_admins", 5: "post_messages", 12: "edit_messages", 13: "delete_messages", 14: "manage_call", 15: "manage_topics"}
ORDER = ("view_messages", "send_messages", "send_media", "send_stickers", "send_gifs", "send_games", "send_inline", "embed_links", "send_polls", "invite_users", "change_info", "pin_messages", "manage_topics", "send_photos", "send_videos", "send_roundvideos", "send_voices", "send_audios", "send_docs", "send_plain")
MEDIA = (8, 10, 16, 17, 18, 19, 20, 21, 23)


def banned(rights, action):
    return rights is not None and not is_phantom(rights) and bool(getattr(rights, BANS.get(number(action, -1), ""), False))


def allowed(value, action):
    chat = tg.ChatObject._chat(value)
    action = number(action, -1)
    if chat is None or tg.ChatObject.canUserDoAdminAction(chat, action):
        return True
    if action not in BANS or banned(getattr(chat, "banned_rights", None), action) or tg.ChatObject.isKickedFromChat(chat):
        return False
    if getattr(chat, "admin_rights", None) is not None and action not in RIGHTS:
        return True
    return not tg.ChatObject.isChannelAndNotMegaGroup(chat) and not banned(getattr(chat, "default_banned_rights", None), action)


def _permits(action):
    return staticmethod(lambda chat, *args: allowed(chat, action))


@extends(tg.ChatObject)
class ChatObject:
    _rights = RIGHTS
    canUserDoAction = staticmethod(allowed)
    getBannedRight = staticmethod(banned)
    canViewAdminLog = staticmethod(tg.ChatObject.hasAdminRights)
    canAccessAdminLog = staticmethod(tg.ChatObject.hasAdminRights)
    hasPhoto = staticmethod(tg.UserObject.hasPhoto)
    getPhoto = staticmethod(picture_of)
    getEmojiId = staticmethod(tg.UserObject.getEmojiId)
    getColorId = staticmethod(tg.UserObject.getColorId)
    getProfileColorId = staticmethod(tg.UserObject.getProfileColorId)
    getProfileEmojiId = staticmethod(tg.UserObject.getProfileEmojiId)

    @staticmethod
    def canSendAnyMedia(chat):
        return any(allowed(chat, action) for action in MEDIA)

    @staticmethod
    def canPinMessages(chat):
        return allowed(chat, 0) or tg.ChatObject.isChannelAndNotMegaGroup(chat) and tg.ChatObject.canUserDoAdminAction(chat, 12)

    @staticmethod
    def canManageTopic(account, chat, topic=None, *args):
        return allowed(chat, 15) or topic is not None and not isinstance(topic, int) and bool(getattr(topic, "my", False))

    @staticmethod
    def canDeleteTopic(account, chat, *args):
        return tg.ChatObject.canUserDoAdminAction(chat, 13)

    @staticmethod
    def canWriteToChat(value):
        chat = tg.ChatObject._chat(value)
        if chat is None or not is_channel(chat) or getattr(chat, "creator", False):
            return True
        if getattr(chat, "gigagroup", False):
            return tg.ChatObject.hasAdminRights(chat)
        return not getattr(chat, "broadcast", False) or bool(getattr(getattr(chat, "admin_rights", None), "post_messages", False))

    @staticmethod
    def isCanWriteToChannel(chat_id, *args):
        return tg.ChatObject.isMegagroup(chat_id) or tg.ChatObject.canUserDoAdminAction(chat_id, 5)

    @staticmethod
    def isActionBannedByDefault(chat, action):
        return not banned(getattr(chat, "banned_rights", None), action) and banned(getattr(chat, "default_banned_rights", None), action)

    @staticmethod
    def isActionBanned(chat, action):
        return chat is not None and (banned(getattr(chat, "banned_rights", None), action) or banned(getattr(chat, "default_banned_rights", None), action))

    @staticmethod
    def getBannedRightsString(rights):
        return "".join(str(int(bool(getattr(rights, name, False)))) for name in ORDER) + str(number(getattr(rights, "until_date", 0) or 0))

    @staticmethod
    def hasPublicUsername(chat, name):
        return tg.UserObject.hasPublicUsername(chat, name)

    @staticmethod
    def isMonoForum(*args):
        return bool(getattr(tg.ChatObject._chat(args[-1]), "monoforum", False))

    @staticmethod
    def isBoostSupported(chat):
        return is_channel(tg.ChatObject._chat(chat))

    @staticmethod
    def isBoosted(*args):
        return False

    isPossibleRemoveChatRestrictionsByBoosts = isBoosted
    isIgnoredChatRestrictionsForBoosters = isBoosted

    @staticmethod
    def shouldSendAnonymously(chat):
        return bool(getattr(getattr(chat, "admin_rights", None), "anonymous", False))

    @staticmethod
    def canSendAsPeers(chat):
        return tg.ChatObject.isMegagroup(chat) and (tg.ChatObject.isPublic(chat) or bool(getattr(chat, "has_geo", False)) or bool(getattr(chat, "has_link", False)))

    @staticmethod
    def getRestrictedErrorText(chat, action=6):
        until = number(getattr(getattr(chat, "banned_rights", None), "until_date", 0) or 0)
        if banned(getattr(chat, "banned_rights", None), action) and _ayu.now() < until < _ayu.now() + 31536000:
            moment = tg.LocaleController.formatDateForBan(until)
            return "Админы ограничили тебя до " + moment if russian() else "The admins restricted you until " + moment
        return "Админы запретили это в чате" if russian() else "The admins do not allow this here"


for _name, _action in (("PIN", 0), ("CHANGE_INFO", 1), ("BLOCK_USERS", 2), ("INVITE", 3), ("ADD_ADMINS", 4), ("POST", 5), ("SEND", 6), ("SEND_MEDIA", 7), ("SEND_STICKERS", 8), ("EMBED_LINKS", 9), ("SEND_POLLS", 10), ("VIEW", 11), ("EDIT_MESSAGES", 12), ("DELETE_MESSAGES", 13), ("MANAGE_CALLS", 14), ("MANAGE_TOPICS", 15), ("SEND_PHOTO", 16), ("SEND_VIDEO", 17), ("SEND_MUSIC", 18), ("SEND_DOCUMENTS", 19), ("SEND_VOICE", 20), ("SEND_ROUND", 21), ("SEND_PLAIN", 22), ("SEND_GIFS", 23)):
    setattr(ChatObject, "ACTION_" + _name, _action)
for _name, _action in (("canChangeChatInfo", 1), ("canBlockUsers", 2), ("canAddUsers", 3), ("canAddAdmins", 4), ("canPost", 5), ("canSendMessages", 6), ("canSendStickers", 8), ("canSendEmbed", 9), ("canSendPolls", 10), ("canManageCalls", 14), ("canManageTopics", 15), ("canCreateTopic", 15), ("canSendPhoto", 16), ("canSendVideo", 17), ("canSendMusic", 18), ("canSendDocument", 19), ("canSendVoice", 20), ("canSendRoundVideo", 21), ("canSendPlain", 22)):
    setattr(ChatObject, _name, _permits(_action))

LINK = re.compile(r"(?i)\b(?:https?://|tg://|www\.)[^\s<>\"']+|\b(?:[a-z0-9-]+\.)+(?:com|net|org|ru|me|io|dev|app|info|su|ua|by|kz|рф|tv|gg|xyz|site|online)\b(?:/[^\s<>\"']*)?|(?<![\w/])@[a-z][a-z0-9_]{3,31}\b|(?<![\w/])#\w+")


def links_in(text):
    return list(LINK.finditer(text_of(text)))


def owner_of(message):
    return getattr(message, "messageOwner", message) if isinstance(message, tg.MessageObject) else message


def media_kind(message):
    owner = owner_of(message)
    if owner is None:
        return -1
    media = tg.MessageObject.getMedia(owner)
    name = kind_of(media)
    if name == "messageMediaPhoto":
        return 0
    if name == "messageMediaDocument":
        return {"": -1, "voice": 2, "round": 2, "video": 0, "sticker": -1, "animated": -1, "gif": 5, "music": 4}.get(document_kind(getattr(media, "document", None)), 1)
    if any(kind_of(entity) in ("messageEntityUrl", "messageEntityTextUrl", "messageEntityEmail") for entity in getattr(owner, "entities", None) or ()):
        return 3
    return -1


def pack_of(document):
    found = attribute_of(document, "documentAttributeSticker") or attribute_of(document, "documentAttributeCustomEmoji")
    pack = getattr(found, "stickerset", None)
    return None if kind_of(pack) == "inputStickerSetEmpty" else pack


def topic_of(*args):
    owner = next((owner_of(item) for item in args if kind_of(owner_of(item)).startswith("message")), None)
    if owner is None:
        return 0
    if kind_of(getattr(owner, "action", None)) == "messageActionTopicCreate":
        return number(owner.id)
    header = getattr(owner, "reply_to", None)
    if getattr(header, "forum_topic", False):
        return number(getattr(header, "reply_to_top_id", 0) or 0) or number(getattr(header, "reply_to_msg_id", 0) or 0)
    return 1 if any(item is True for item in args) else 0


def _of(name, check):
    return staticmethod(lambda message, *args: check(tg.MessageObject(0, owner_of(message), False, False)))


def _page(message, name):
    return getattr(getattr(message.getMedia(), "webpage", None), name, None)


def _action(message):
    return kind_of(getattr(message.messageOwner, "action", None))


@extends(tg.MessageObject)
class MessageObject:
    editingMessage = None
    editingMessageEntities = None
    isDateObject = False
    bufferedProgress = 0.0
    forceSeekTo = -1.0
    loadedFileSize = 0
    wasUnread = False
    layoutCreated = True
    resendAsIs = False
    hideSendersName = False
    isTopicMainMessage = False
    isRepostPreview = False
    linkDescription = None
    videoEditedInfo = None
    customName = None
    customAvatarDrawable = None
    emojiAnimatedSticker = None
    searchType = 0
    query = None
    textLayoutBlocks = None
    isSaved = Field(lambda self: self.getDialogId() == _ayu.state["me"])
    isOutOwnerCached = Field(lambda self: self.isOutOwner())
    stableId = Field(lambda self: self.getId() & 0x7fffffff)
    photoThumbsObject = Field(lambda self: self._photo() or self.getDocument())
    dateKey = Field(lambda self: "%d_%02d_%02d" % self._day())
    monthKey = Field(lambda self: "%d_%02d" % self._day()[:2])
    dateKeyInt = Field(lambda self: self._day()[0] + 1000 * self._day()[1] + 100000 * self._day()[2])
    isStreamingMedia = False

    def _day(self):
        moment = time.localtime(self.getDate())
        return moment.tm_year, moment.tm_mon - 1, moment.tm_yday

    def isQuiz(self):
        return self.isPoll() and bool(getattr(getattr(self.getMedia(), "poll", None), "quiz", False))

    def isVoted(self):
        results = getattr(getattr(self.getMedia(), "results", None), "results", None)
        return any(bool(getattr(item, "chosen", False)) for item in results or ())

    def getVoteCount(self):
        return number(getattr(getattr(self.getMedia(), "results", None), "total_voters", 0) or 0)

    def isLiveLocation(self):
        return kind_of(self.getMedia()) == "messageMediaGeoLive"

    def getGeoPoint(self):
        return getattr(self.getMedia(), "geo", None)

    def isFromGroup(self):
        return self.getDialogId() < 0 and self.getFromChatId() < 0 and tg.ChatObject.isMegagroup(self.getChatId())

    def isFromChannel(self):
        sender = getattr(self.messageOwner, "from_id", None)
        return any(tg.ChatObject.isChannelAndNotMegaGroup(number(getattr(peer, "channel_id", 0) or 0)) for peer in (getattr(self.messageOwner, "peer_id", None), sender) if number(getattr(peer, "channel_id", 0) or 0))

    def isMegagroup(self):
        return self.getDialogId() < 0 and tg.ChatObject.isMegagroup(self.getChatId())

    def isCurrentUser(self):
        return self.getFromChatId() == _ayu.state["me"]

    def isUserMessage(self):
        return kind_of(self.messageOwner) == "message"

    def isServiceMessage(self):
        return kind_of(self.messageOwner) == "messageService"

    def isExpiredStory(self):
        return self.isStory() and kind_of(getattr(self.getMedia(), "story", None)) == "storyItemDeleted"

    def getExtension(self):
        name = text_of(self.getDocumentName())
        return (name.rpartition(".")[2] if "." in name else text_of(self.getMimeType())).upper()

    def getMediaType(self, *args):
        if not isinstance(self, tg.MessageObject):
            return media_kind(self)
        return {3: 2, 2: 1, 9: 3, 1: 0}.get(self.type, 4)

    def getRepliesCount(self):
        return number(getattr(getattr(self.messageOwner, "replies", None), "replies", 0) or 0)

    def hasReplies(self):
        return self.getRepliesCount() > 0

    def getUnreadFlags(self):
        owner = owner_of(self)
        return (0 if getattr(owner, "unread", False) else 1) | (0 if getattr(owner, "media_unread", False) else 2)

    getUnradFlags = getUnreadFlags

    def setIsRead(self):
        self.messageOwner.unread = False

    def setContentIsRead(self):
        self.messageOwner.media_unread = False

    def canEditMessage(*args):
        message = subject(*args)
        if message is None or message.getId() <= 0 or message.isServiceMessage() or message.isForwarded() or number(getattr(message.messageOwner, "via_bot_id", 0) or 0) or message.isAnyKindOfSticker() or message.isRoundVideo() or message.isPoll() or message.isLocation() or message.isDice():
            return False
        if message.getDialogId() == _ayu.state["me"]:
            return True
        chat = chat_of(message.getChatId()) if message.getDialogId() < 0 else None
        if chat is not None and tg.ChatObject.isChannelAndNotMegaGroup(chat):
            return tg.ChatObject.canUserDoAdminAction(chat, 12) or message.isOut() and tg.ChatObject.canUserDoAdminAction(chat, 5)
        if not message.isOut():
            return False
        return _ayu.now() - message.getDate() < tg.MessagesController.getInstance().maxEditTime or chat is not None and tg.ChatObject.canUserDoAdminAction(chat, 0)

    def canEditMessageAnytime(self, *args):
        return self.canEditMessage()

    def canDeleteMessage(*args):
        message = subject(*args)
        return message is not None and (message.getDialogId() >= 0 or message.isOut() or tg.ChatObject.canUserDoAdminAction(message.getChatId(), 13))

    def canStreamVideo(self):
        return self.isVideo() and bool(getattr(attribute_of(self.getDocument(), "documentAttributeVideo"), "supports_streaming", False))

    def hasMediaSpoilers(self):
        return bool(getattr(self.getMedia(), "spoiler", False))

    def hasExtendedMedia(self):
        return bool(getattr(self.getMedia(), "extended_media", None))

    def hasPaidMediaPreview(self):
        return kind_of(self.getMedia()) == "messageMediaPaidMedia" and any(kind_of(item) == "messageExtendedMediaPreview" for item in self.getMedia().extended_media)

    def needDrawAvatar(self):
        return self.isFromUser() or self.isFromGroup() or getattr(getattr(self.messageOwner, "fwd_from", None), "saved_from_peer", None) is not None

    def needDrawForwarded(self):
        header = getattr(self.messageOwner, "fwd_from", None)
        return header is not None and not getattr(header, "imported", False) and self.getDialogId() != _ayu.state["me"]

    def generateCaption(self):
        self._refresh()

    updateMessageText = generateCaption

    def applyNewText(self, *args):
        self._refresh()

    def generateLayout(self, *args):
        droid = phantom("android.text.StaticLayout")
        paint = phantom("org.telegram.ui.ActionBar.Theme").chat_msgTextPaint
        text = self.messageText if self.messageText is not None else ""
        layout = droid(text, paint, max(1, int(tg.AndroidUtilities.getMinTabletSide() * 0.7)), phantom("android.text.Layout.Alignment").ALIGN_NORMAL, 1.0, 0.0, False)
        count = layout.getLineCount()
        self.linesCount = count
        self.textHeight = layout.getHeight()
        self.textWidth = int(max([layout.getLineWidth(index) for index in range(count)] or [0]))
        self.lastLineWidth = int(layout.getLineWidth(count - 1)) if count else 0
        block = TextLayoutBlock()
        block.textLayout, block.charactersOffset, block.charactersEnd, block.height = layout, 0, len(text_of(text)), layout.getHeight()
        self.textLayoutBlocks = ArrayList([block])

    def checkLayout(self):
        if self.textLayoutBlocks is None:
            self.generateLayout()
            return True
        return False

    def resetLayout(self):
        self.textLayoutBlocks = None

    def generateThumbs(self, *args):
        self.photoThumbs = self._sizes()

    def isMask(self):
        return tg.MessageObject.isMaskDocument(self.getDocument())

    def isWallpaper(self):
        return text_of(_page(self, "type")) == "telegram_background"

    def isTheme(self):
        return text_of(_page(self, "type")) == "telegram_theme"

    def isWebpageDocument(self):
        return self.isWebpage() and _page(self, "document") is not None

    def isYouTubeVideo(self):
        return bool(text_of(_page(self, "embed_url"))) and text_of(_page(self, "site_name")).lower() == "youtube"

    def isVideoAvatar(self):
        return bool(getattr(getattr(getattr(self.messageOwner, "action", None), "photo", None), "video_sizes", None))

    def isAnyGift(self):
        return "Gift" in _action(self)

    def isStarGiftAction(self):
        return _action(self).startswith("messageActionStarGift")

    def getMediaTitle(self, media=None):
        return text_of(getattr(media if media is not None else self.getMedia(), "title", None)) or None

    def getMediaDescription(self, media=None):
        return text_of(getattr(media if media is not None else self.getMedia(), "description", None)) or None

    def getEffectId(self):
        return number(getattr(self.messageOwner, "effect", 0) or 0)

    def getEffect(self):
        return None

    def getFactCheck(self):
        return getattr(self.messageOwner, "factcheck", None)

    def isFactCheckable(self):
        return self.getId() >= 0 and self.getDialogId() < 0 and tg.ChatObject.isChannelAndNotMegaGroup(self.getChatId())

    def isActionBarEmoji(self):
        return False

    def getSavedDialogId(self, *args):
        return dialog_id_of(getattr(owner_of(self), "saved_peer_id", None))

    def getTopicId(*args):
        return topic_of(*args)

    getThreadId = getTopicId

    @staticmethod
    def getReplyToDialogId(owner):
        found = dialog_id_of(getattr(getattr(owner, "reply_to", None), "reply_to_peer_id", None))
        return found or number(getattr(owner, "dialog_id", 0) or 0)

    @staticmethod
    def isVideoStickerDocument(document):
        return document_kind(document) == "animated" and text_of(document.mime_type) == "video/webm"

    @staticmethod
    def isWebM(document):
        return text_of(getattr(document, "mime_type", None)) == "video/webm"

    @staticmethod
    def isAnimatedEmoji(document=None):
        return attribute_of(document, "documentAttributeCustomEmoji") is not None if not isinstance(document, tg.MessageObject) else False

    @staticmethod
    def isTextColorEmoji(document):
        return bool(getattr(attribute_of(document, "documentAttributeCustomEmoji"), "text_color", False))

    @staticmethod
    def isFreeEmoji(document):
        return bool(getattr(attribute_of(document, "documentAttributeCustomEmoji"), "free", False))

    @staticmethod
    def isMaskDocument(document):
        return bool(getattr(attribute_of(document, "documentAttributeSticker"), "mask", False))

    @staticmethod
    def isDocumentHasThumb(document):
        return any(not kind_of(item).endswith("Empty") for item in getattr(document, "thumbs", None) or ())

    @staticmethod
    def isDocumentHasAttachedStickers(document):
        return attribute_of(document, "documentAttributeHasStickers") is not None

    @staticmethod
    def isSystemSignUp(message):
        return message is not None and _action(message) == "messageActionContactSignUp"

    @staticmethod
    def isExtendedMediaMessage(owner):
        return bool(getattr(getattr(owner, "media", None), "extended_media", None))

    @staticmethod
    def getStickerSetId(document):
        return number(getattr(pack_of(document), "id", -1), -1) if pack_of(document) is not None else -1

    @staticmethod
    def getStickerSetName(document):
        return text_of(getattr(pack_of(document), "short_name", None)) or None

    @staticmethod
    def findAnimatedEmojiEmoticon(document, fallback="\U0001f600", *args):
        found = attribute_of(document, "documentAttributeCustomEmoji") or attribute_of(document, "documentAttributeSticker")
        return text_of(getattr(found, "alt", None)) or fallback

    @staticmethod
    def addEntitiesToText(text, entities, *args):
        import _ayu_cells
        if isinstance(text, str) or not implements(text, "setSpan"):
            return False
        _ayu_cells.decorate(text, entities)
        return True

    @staticmethod
    def addLinks(is_out, text, *args):
        if isinstance(text, str) or not implements(text, "setSpan"):
            return
        import _ayu_cells
        for match in links_in(text):
            part = match.group()
            target = "https://t.me/" + part[1:] if part.startswith("@") else part if part.startswith("#") or "://" in part else "https://" + part
            text.setSpan(_ayu_cells.PlainLink(target), match.start(), match.end(), 33)

    addUrlsByPattern = addLinks

    @staticmethod
    def containsUrls(text):
        return bool(links_in(text))

    @staticmethod
    def replaceWithLink(source, param, value, *args):
        text = text_of(source)
        place = text.find(str(param))
        if place < 0:
            return source
        out = phantom("android.text.SpannableStringBuilder")(text[:place])
        out.append(tg.DialogObject.getName(value) if kind_of(value) else text_of(value), phantom("android.text.style.StyleSpan")(1))
        return out.append(text[place + len(str(param)):])


TextLayoutBlock = provide("org.telegram.messenger.MessageObject.TextLayoutBlock")
MessageObject.TextLayoutBlock = TextLayoutBlock
for _name, _check in (("isVoiceMessage", MessageObject.isVoice), ("isVideoMessage", MessageObject.isVideo), ("isRoundVideoMessage", MessageObject.isRoundVideo), ("isGifMessage", MessageObject.isGif), ("isNewGifMessage", MessageObject.isGif), ("isStickerMessage", MessageObject.isSticker), ("isAnimatedStickerMessage", MessageObject.isAnyKindOfSticker), ("isMusicMessage", MessageObject.isMusic), ("isPhotoMessage", MessageObject.isPhoto), ("isLocationMessage", MessageObject.isLocation), ("isGameMessage", MessageObject.isGame), ("isInvoiceMessage", MessageObject.isInvoice), ("isLiveLocationMessage", MessageObject.isLiveLocation), ("isSecretPhotoOrVideo", MessageObject.isSecretMedia), ("isSecretMediaMessage", MessageObject.isSecretMedia)):
    setattr(MessageObject, _name, _of(_name, _check))
MessageObject.isForwardedMessage = staticmethod(lambda owner: getattr(owner_of(owner), "fwd_from", None) is not None)
MessageObject.getReplyMarkup = lambda self: getattr(owner_of(self), "reply_markup", None)
