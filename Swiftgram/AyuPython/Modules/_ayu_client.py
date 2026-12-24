import math
import random
import time

import _ayu
import _ayu_android as droid
import _ayu_drawables as kit
import _ayu_extera as extera
import _ayu_graphics as art
import _ayu_jlang as jlang
import _ayu_motion as motion
import _ayu_tg as tg
import _ayu_ui as ui
from _ayu_java import ArrayList, JavaMeta, JavaObject, implements, java_enum, notify, phantom, provide, real, register, run_callable
from _ayu_system import Bean

DENSITY = ui.DENSITY
_SWITCHES = {
    "sendReadMessagePackets": ("read", "hideread", True), "sendReadStoryPackets": ("stories", "hidestories", True), "sendOnlinePackets": ("online", "hideonline", True),
    "sendUploadProgress": ("typing", "hidetyping", True), "sendOfflinePacketAfterOnline": ("offline", "offlineaftersending", False), "markReadAfterSend": ("answer", "readonsend", False),
    "markReadAfterAction": ("answer", "readonsend", False), "useScheduledMessages": ("schedule", "scheduleinghost", False), "saveDeletedMessages": ("history", "savehistory", False),
    "saveMessagesHistory": ("history", "savehistory", False)
}


def _privacy():
    found = _ayu.call("ayu.privacy")
    return found if isinstance(found, dict) else {}


def _ask(name, value):
    _ayu.call_quiet("chat.openURL", "ayugram://set/" + name + "/" + ("on" if value else "off"))


class _Live(JavaMeta):
    def __getattr__(cls, name):
        found = _SWITCHES.get(name)
        if found is None:
            return super().__getattr__(name)
        return bool(_privacy().get(found[0])) != found[2]

    def __setattr__(cls, name, value):
        found = _SWITCHES.get(name)
        if found is None:
            super().__setattr__(name, value)
        elif bool(value) != getattr(cls, name):
            _ask(found[1], bool(value) != found[2])


class AyuConfig(JavaObject, metaclass=_Live):
    _path = "com.radolyn.ayugram.AyuConfig"

    @staticmethod
    def isGhostModeActive():
        return bool(_privacy().get("ghost"))

    @staticmethod
    def setGhostMode(value):
        if bool(value) != AyuConfig.isGhostModeActive():
            _ask("ghost", bool(value))

    @staticmethod
    def toggleGhostMode():
        _ask("ghost", not AyuConfig.isGhostModeActive())

    @staticmethod
    def saveDeletedMessageFor(*args):
        return AyuConfig.saveDeletedMessages

    @staticmethod
    def saveEditedMessageFor(*args):
        return AyuConfig.saveMessagesHistory

    @staticmethod
    def loadConfig(*args):
        pass

    reloadConfig = loadConfig


AyuConfig.preferences = phantom("org.telegram.messenger.ApplicationLoader").applicationContext.getSharedPreferences("ayuconfig", 0)
AyuConfig.editor = AyuConfig.preferences.edit()


class AyuState(JavaObject):
    _path = "com.radolyn.ayugram.utils.AyuState"

    @staticmethod
    def getAllowReadPacket(*args):
        return AyuConfig.sendReadMessagePackets

    @staticmethod
    def isAutomaticallyScheduled(*args):
        return AyuConfig.useScheduledMessages and AyuConfig.isGhostModeActive()


class AyuGhostUtils(JavaObject):
    _path = "com.radolyn.ayugram.utils.AyuGhostUtils"

    @staticmethod
    def isGhostModeActive(*args):
        return AyuConfig.isGhostModeActive()

    @staticmethod
    def getAllowReadPacket(*args):
        return AyuConfig.sendReadMessagePackets


class BuildConfig(JavaObject):
    _path = "org.telegram.messenger.BuildConfig"
    DEBUG = False
    DEBUG_VERSION = False
    BUILD_TYPE = "release"
    FLAVOR = ""
    APPLICATION_ID = tg._BuildInfo("bundle", "com.exteragram.messenger")
    VERSION_NAME = tg._BuildInfo("version", "1.0")
    VERSION_CODE = tg._BuildInfo("build", 1)
    BUILD_VERSION = tg._BuildInfo("build", 1)
    BUILD_VERSION_STRING = tg._BuildInfo("version", "1.0")


class ExteraBuild(BuildConfig):
    _path = "com.exteragram.messenger.BuildConfig"


class ExteraUtils(extera.ChatUtils, extera.SystemUtils, extera.LocaleUtils):
    _path = "com.exteragram.messenger.ExteraUtils"


class RemoteUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.network.RemoteUtils"

    @staticmethod
    def getStringConfigValue(name, default=None, *args):
        return default

    getBooleanConfigValue = getStringConfigValue
    getIntConfigValue = getStringConfigValue
    getLongConfigValue = getStringConfigValue
    getFloatConfigValue = getStringConfigValue
    getStringListConfigValue = getStringConfigValue


class MonetUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.MonetUtils"
    _GROUPS = {"a1": "system_accent1_", "a2": "system_accent2_", "a3": "system_accent3_", "n1": "system_neutral1_", "n2": "system_neutral2_"}

    @staticmethod
    def getColor(name, *args):
        import _ayu_rest
        head, _, step = str(name).lower().rpartition("_")
        if head in MonetUtils._GROUPS and step.isdigit():
            return _ayu_rest.color_of(getattr(phantom("android.R").color, MonetUtils._GROUPS[head] + step))
        if head in ("mred", "mgreen", "mred1", "mgreen1") or str(name).startswith(("mRed", "mGreen")):
            return ui.Theme.getColor("text_RedRegular" if "ed" in str(name)[:4] else "windowBackgroundWhiteGreenText")
        return ui.Theme.getColor("windowBackgroundWhiteBlueText")


class CanvasUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.ui.CanvasUtils"

    @staticmethod
    def createFabBackground(*args):
        small = bool(args) and args[0] is True
        return ui.Theme.createSimpleSelectorCircleDrawable(ui_dp(40 if small else 56), ui.Theme.getColor("chats_actionBackground"), ui.Theme.getColor("chats_actionPressedBackground"))

    createSmallFabBackground = staticmethod(lambda *args: CanvasUtils.createFabBackground(True))


class BadgesController(JavaObject):
    _path = "com.exteragram.messenger.badges.BadgesController"
    INSTANCE = None

    @staticmethod
    def getInstance(*args):
        return BadgesController.INSTANCE

    def getBadge(self, *args):
        return None

    def hasBadge(self, *args):
        return False

    isDeveloper = hasBadge
    isExtera = hasBadge
    isTrusted = hasBadge


BadgesController.INSTANCE = BadgesController()


def ui_dp(value):
    return phantom("org.telegram.messenger.AndroidUtilities").dp(value)


class LiteMode(JavaObject):
    _path = "org.telegram.messenger.LiteMode"
    FLAG_STICKERS_KEYBOARD = 1
    FLAG_STICKERS_CHAT = 2
    FLAGS_ANIMATED_STICKERS = 3
    FLAG_ANIMATED_EMOJI_KEYBOARD_PREMIUM = 4
    FLAG_ANIMATED_EMOJI_KEYBOARD_NOT_PREMIUM = 16384
    FLAG_ANIMATED_EMOJI_KEYBOARD = 16388
    FLAG_ANIMATED_EMOJI_REACTIONS_PREMIUM = 8
    FLAG_ANIMATED_EMOJI_REACTIONS_NOT_PREMIUM = 8192
    FLAG_ANIMATED_EMOJI_REACTIONS = 8200
    FLAG_ANIMATED_EMOJI_CHAT_PREMIUM = 16
    FLAG_ANIMATED_EMOJI_CHAT_NOT_PREMIUM = 4096
    FLAG_ANIMATED_EMOJI_CHAT = 4112
    FLAGS_ANIMATED_EMOJI = 28700
    FLAG_CHAT_BACKGROUND = 32
    FLAG_CHAT_FORUM_TWOCOLUMN = 64
    FLAG_CHAT_SPOILER = 128
    FLAG_CHAT_BLUR = 256
    FLAG_CHAT_SCALE = 32768
    FLAG_CHAT_THANOS = 65536
    FLAGS_CHAT = 98784
    FLAG_CALLS_ANIMATIONS = 512
    FLAG_AUTOPLAY_VIDEOS = 1024
    FLAG_AUTOPLAY_GIFS = 2048
    FLAG_PARTICLES = 131072
    ENABLED = 262143
    PRESET_HIGH = 262143
    PRESET_MEDIUM = 199775
    PRESET_LOW = 71778
    PRESET_POWER_SAVER = 0

    @staticmethod
    def isPowerSaverApplied(*args):
        return bool(phantom("android.os.PowerManager")().isPowerSaveMode())

    @staticmethod
    def getValue(*args):
        return LiteMode.PRESET_POWER_SAVER if LiteMode.isPowerSaverApplied() else LiteMode.PRESET_HIGH

    @staticmethod
    def isEnabled(flag, *args):
        return bool(LiteMode.getValue() & int(flag))

    isEnabledSetting = isEnabled

    @staticmethod
    def getPowerSaverLevel(*args):
        return 0

    @staticmethod
    def addOnPowerSaverAppliedListener(*args):
        pass

    removeOnPowerSaverAppliedListener = addOnPowerSaverAppliedListener


class _Language(JavaObject):
    _path = "org.telegram.messenger.TranslateController.Language"

    def __init__(self, code):
        locale = jlang.Locale.forLanguageTag(code)
        self.code = code
        self.displayName = locale.getDisplayLanguage()
        self.ownDisplayName = locale.getDisplayLanguage(locale)
        self.q = (self.displayName + " " + self.ownDisplayName).lower()


class TranslateController(tg.Controller):
    _path = "org.telegram.messenger.TranslateController"
    UNKNOWN_LANGUAGE = "und"
    Language = _Language
    _LANGUAGES = (
        "af sq am ar hy az eu be bn bs bg ca zh co hr cs da nl en eo et fi fr fy gl ka de el gu ht ha he hi hu is ig id ga it ja jv kn kk km ko ku ky lo la lv lt lb mk mg ms ml mt mi mr mn my ne no or ps fa pl pt pa ro ru sm gd sr st sn sd si sk sl so es su sw sv tl tg ta tt te th tr tk uk ur ug uz vi cy xh yi yo zu"
    ).split()

    @staticmethod
    def languageName(code, *args):
        if not code or str(code) == TranslateController.UNKNOWN_LANGUAGE:
            return None
        return jlang.Locale.forLanguageTag(code).getDisplayLanguage() or None

    @staticmethod
    def systemLanguageName(code, *args):
        locale = jlang.Locale.forLanguageTag(code)
        return locale.getDisplayLanguage(locale) if args and args[0] is True else locale.getDisplayLanguage()

    @staticmethod
    def capitalFirst(text):
        return None if text is None else str(text)[:1].upper() + str(text)[1:]

    @staticmethod
    def currentLanguage():
        return jlang.Locale.getDefault().getLanguage()

    @staticmethod
    def getLanguages():
        return ArrayList(sorted((_Language(code) for code in TranslateController._LANGUAGES), key=lambda item: item.displayName))

    getSuggestedLanguages = staticmethod(lambda *args: ArrayList())

    def isFeatureAvailable(self, *args):
        return True

    def isTranslatingDialog(self, *args):
        return False

    isDialogTranslatable = isTranslatingDialog

    def getDialogTranslateTo(self, *args):
        return TranslateController.currentLanguage()


VideoEditedInfo = provide("org.telegram.messenger.VideoEditedInfo", Bean)
MessagePreviewParams = provide("org.telegram.messenger.MessagePreviewParams", Bean)
ForwardingMessagesParams = provide("org.telegram.messenger.ForwardingMessagesParams", Bean)
MessageSuggestionParams = provide("org.telegram.messenger.MessageSuggestionParams", Bean)
provide("org.telegram.messenger.GenericProvider")


class XiaomiUtilities(JavaObject):
    _path = "org.telegram.messenger.XiaomiUtilities"
    OP_SHOW_WHEN_LOCKED = 10020
    OP_BACKGROUND_START_ACTIVITY = 10021
    OP_AUTO_START = 10008

    @staticmethod
    def isMIUI():
        return False

    @staticmethod
    def isCustomPermissionGranted(*args):
        return True

    @staticmethod
    def getMIUIMajorVersion():
        return -1

    @staticmethod
    def getPermissionManagerIntent():
        return droid.Intent("android.settings.APPLICATION_DETAILS_SETTINGS")


class AnimationNotificationsLocker(JavaObject):
    _path = "org.telegram.messenger.AnimationNotificationsLocker"

    def __init__(self, *args):
        self.held = False

    def lock(self):
        self.held = True

    def unlock(self):
        self.held = False


class NativeLoader(JavaObject):
    _path = "org.telegram.messenger.NativeLoader"

    @staticmethod
    def loaded():
        return True

    @staticmethod
    def initNativeLibs(*args):
        pass


class FileRefController(tg.Controller):
    _path = "org.telegram.messenger.FileRefController"

    @staticmethod
    def isFileRefError(text):
        text = str(text or "")
        return text == "FILEREF_EXPIRED" or text.startswith("FILE_REFERENCE_")

    @staticmethod
    def getKeyForParentObject(value):
        if implements(value, "getDialogId") and implements(value, "getId"):
            return "message" + str(value.getId()) + "_" + str(value.getDialogId()) + "_false"
        return str(value) if isinstance(value, str) else None


class VoIPService(JavaObject):
    _path = "org.telegram.messenger.voip.VoIPService"
    STATE_WAIT_INIT = 1
    STATE_WAIT_INIT_ACK = 2
    STATE_ESTABLISHED = 3
    STATE_FAILED = 4
    STATE_RECONNECTING = 5
    STATE_HANGING_UP = 10
    STATE_ENDED = 11
    STATE_WAITING_INCOMING = 15

    @staticmethod
    def getSharedInstance():
        return None

    @staticmethod
    def isAnyKindOfCallActive():
        return False

    hasRtmpStream = isAnyKindOfCallActive


class SecureReason(JavaObject):
    _path = "org.telegram.messenger.FlagSecureReason"

    def __init__(self, window=None, condition=None):
        self.window, self.condition = window, condition

    def attach(self):
        _ayu.unsupported("FlagSecureReason")

    def detach(self):
        pass

    invalidate = detach

    @staticmethod
    def isSecuredNow(*args):
        return False


provide("org.telegram.messenger.FlagSecureReason.FlagSecureCondition")


class LruCache(jlang.LruCache):
    _path = "org.telegram.messenger.LruCache"


_FEELS = {
    "IMPACT_LIGHT": "light", "IMPACT_MEDIUM": "medium", "IMPACT_HEAVY": "heavy", "IMPACT_RIGID": "medium", "IMPACT_SOFT": "light", "NOTIFICATION_ERROR": "error",
    "NOTIFICATION_SUCCESS": "success", "NOTIFICATION_WARNING": "warning", "SELECTION_CHANGE": "selection", "APP_ERROR": "error"
}
VibrationEffect = java_enum("org.telegram.messenger.BotWebViewVibrationEffect", tuple(_FEELS))
VibrationEffect.vibrate = lambda self: _ayu.call_quiet("ui.haptic", _FEELS[self._name])


class TopicsController(tg.Controller):
    _path = "org.telegram.messenger.TopicsController"

    def _known(self):
        return _ayu.system.state.setdefault("topics", {})

    def loadTopics(self, chat_id, *args):
        chat_id = abs(tg.number(chat_id))
        peer = tg.MessagesController.getInstance().getInputPeer(-chat_id)
        request = tg.make("messages.getForumTopics", True, peer=peer, offset_date=0, offset_id=0, offset_topic=0, limit=100)

        def done(response, error):
            if response is None:
                return
            tg.remember(getattr(response, "users", ()), getattr(response, "chats", ()))
            self._known()[chat_id] = ArrayList([item for item in response.topics if implements(item, "title") or getattr(item, "title", None)])
            center = tg.NotificationCenter.getInstance()
            center.postNotificationName(center.topicsDidLoaded, chat_id, True)
        tg.invoke(request, done)

    reloadTopics = loadTopics
    preloadTopics = loadTopics

    def getTopics(self, chat_id):
        return self._known().get(abs(tg.number(chat_id)))

    def findTopic(self, chat_id, topic_id):
        return next((item for item in self.getTopics(chat_id) or () if tg.number(item.id) == tg.number(topic_id)), None)

    def endIsReached(self, chat_id):
        return self.getTopics(chat_id) is not None

    def isLoading(self, chat_id):
        return False

    def getTopicName(self, chat, message=None):
        header = getattr(getattr(message, "messageOwner", message), "reply_to", None)
        found = self.findTopic(chat.id, getattr(header, "reply_to_top_id", 0) or getattr(header, "reply_to_msg_id", 0) or 1)
        return found.title if found is not None else ""


tg.AccountInstance.getTopicsController = lambda self: TopicsController.getInstance()
tg.Controller.getTopicsController = lambda self: TopicsController.getInstance()
tg.MessagesController.getTranslateController = lambda self: TranslateController.getInstance()


class ThemeDescription(JavaObject):
    _path = "org.telegram.ui.ActionBar.ThemeDescription"
    _FLAGS = (
        "BACKGROUND LINKCOLOR TEXTCOLOR IMAGECOLOR CELLBACKGROUNDCOLOR BACKGROUNDFILTER AB_ITEMSCOLOR AB_TITLECOLOR AB_SELECTORCOLOR AB_AM_ITEMSCOLOR AB_SUBTITLECOLOR PROGRESSBAR SELECTOR CHECKBOX CHECKBOXCHECK LISTGLOWCOLOR "
        "DRAWABLESELECTEDSTATE USEBACKGROUNDDRAWABLE CHECKTAG SECTIONS AB_AM_BACKGROUND AB_AM_TOPBACKGROUND AB_AM_SELECTORCOLOR HINTTEXTCOLOR CURSORCOLOR FASTSCROLL AB_SEARCHPLACEHOLDER AB_SEARCH SELECTORWHITE SERVICEBACKGROUND AB_SUBMENUITEM AB_SUBMENUBACKGROUND"
    ).split()

    def __init__(self, view=None, flags=0, *args):
        values = [real(item) for item in args]
        self.view, self.flags = real(view), int(flags)
        self.key = values[-1] if values and isinstance(values[-1], (int, str)) and not isinstance(values[-1], bool) else None
        self.delegate = next((item for item in values if implements(item, "didSetColor") or callable(item) and not isinstance(item, (type, JavaObject))), None)
        self.paints = [item for item in values if isinstance(item, art.Paint)]
        self.drawables = [part for item in values for part in (item if isinstance(item, (list, tuple)) else (item,)) if isinstance(part, kit.Drawable)]

    def getCurrentKey(self):
        return self.key

    def setDelegateDisabled(self, *args):
        self.delegate = None

    def apply(self):
        if self.delegate is not None:
            notify(self.delegate, "didSetColor")
        if self.key is None:
            return
        color = ui.Theme.getColor(self.key)
        for paint in self.paints:
            paint.setColor(color)
        for drawable in self.drawables:
            drawable.setColorFilter(art.PorterDuffColorFilter(color, art.PorterDuff.Mode.MULTIPLY))
        if not isinstance(self.view, ui.View):
            return
        for flag, name in ((1, "setBackgroundColor"), (4, "setTextColor"), (8388608, "setHintTextColor"), (2, "setLinkTextColor"), (2048, "setProgressColor")):
            if self.flags & flag and implements(self.view, name):
                getattr(self.view, name)(color)
        if self.flags & 8 and isinstance(self.view, ui.ImageView):
            self.view.setColorFilter(art.PorterDuffColorFilter(color, art.PorterDuff.Mode.MULTIPLY))


for _index, _name in enumerate(ThemeDescription._FLAGS):
    setattr(ThemeDescription, "FLAG_" + _name, 1 << _index if _index < 31 else -2147483648)
ThemeDescription.ThemeDescriptionDelegate = provide("org.telegram.ui.ActionBar.ThemeDescription.ThemeDescriptionDelegate")


def _recolor(fragment):
    for item in fragment.getThemeDescriptions() or ():
        if isinstance(item, ThemeDescription):
            item.apply()


def themed():
    for surface in list(ui._surfaces.values()):
        space = getattr(surface, "_space", None)
        if isinstance(surface, ui.Fragment) and space is not None and not space.closed and implements(surface, "getThemeDescriptions"):
            space.worker().post(_recolor, (surface,))
    center = tg.NotificationCenter.getInstance()
    center.postNotificationName(center.didSetNewTheme, False, False)


class RadialProgressView(ui.ProgressBar):
    _path = "org.telegram.ui.Components.RadialProgressView"

    def __init__(self, *args):
        super().__init__(*args[:2])
        self._props.update({"indeterminate": True, "max": 1.0, "ring": True, "size": 40.0})
        self._idle = True

    def setNoProgress(self, value):
        self._idle = bool(value)
        self._set("indeterminate", self._idle)

    def setProgress(self, value, *args):
        self._set("progress", max(0.0, min(1.0, float(value))))
        self._set("indeterminate", self._idle)

    def getProgress(self):
        return float(self._props.get("progress") or 0.0)

    def setStrokeWidth(self, value):
        self._set("stroke", float(value))

    def setUseSelfAlpha(self, *args):
        pass

    toCircle = setUseSelfAlpha
    sync = setUseSelfAlpha

    def isCircle(self):
        return not self._idle


class RadialProgress(JavaObject):
    _path = "org.telegram.ui.Components.RadialProgress"

    def __init__(self, parent=None, *args):
        self.parent = real(parent)
        self.box = art.RectF()
        self.value, self.shown, self.moment = 0.0, 0.0, 0.0
        self.angle = 0.0
        self.color = -1
        self.width = 3.0 * DENSITY
        self.inset = 4.0 * DENSITY
        self.back = None
        self.rounded = False
        self.alpha = 1.0

    def setProgressRect(self, left, top, right, bottom):
        self.box.set(left, top, right, bottom)

    def getProgressRect(self):
        return self.box

    def setProgressColor(self, value):
        self.color = int(value)

    def setStrikeWidth(self, value):
        self.width = float(value)

    setStrokeWidth = setStrikeWidth

    def setDiff(self, value):
        self.inset = float(value)

    def setProgress(self, value, animated=False):
        self.value = max(0.0, min(1.0, float(value)))
        if not animated:
            self.shown = self.value
        self.moment = time.monotonic()
        self._again()

    def getAnimatedProgress(self):
        return self.shown

    def getProgress(self):
        return self.value

    def setBackground(self, drawable, rounded=False, *args):
        self.back, self.rounded = real(drawable), bool(rounded)
        self._again()

    def swapBackground(self, drawable):
        if self.back is real(drawable):
            return False
        self.back = real(drawable)
        return True

    def setOverrideAlpha(self, value):
        self.alpha = float(value)

    def _again(self):
        if isinstance(self.parent, ui.View):
            self.parent.invalidate()

    def _step(self):
        moment = time.monotonic()
        passed = min(0.05, moment - self.moment) if self.moment else 0.0
        self.moment = moment
        self.angle = (self.angle + 360 * passed / 2) % 360
        if self.shown != self.value:
            change = passed / 0.2
            self.shown = min(self.value, self.shown + change) if self.value > self.shown else self.value

    def _arc(self, canvas, box, color):
        paint = art.Paint(1)
        paint.setStyle(art.Paint.Style.STROKE)
        paint.setStrokeCap(art.Paint.Cap.ROUND)
        paint.setStrokeWidth(self.width)
        paint.setColor(color)
        paint.setAlpha(int((color >> 24 & 255) * self.alpha))
        canvas.drawArc(box, -90 + self.angle, max(4, 360 * self.shown), False, paint)

    def draw(self, canvas):
        self._step()
        if isinstance(self.back, kit.Drawable):
            self.back.setBounds(int(self.box.left), int(self.box.top), int(self.box.right), int(self.box.bottom))
            self.back.draw(canvas)
        if self.rounded:
            self._arc(canvas, art.RectF(self.box.left + self.inset, self.box.top + self.inset, self.box.right - self.inset, self.box.bottom - self.inset), self.color)
            if isinstance(self.parent, ui.View):
                self.parent.postInvalidateOnAnimation()


_ICONS = {0: "msg_play", 1: "msg_pause", 2: "msg_download", 3: "msg_close", 5: "msg_view_file", 6: "msg_select"}


class RadialProgress2(RadialProgress):
    _path = "org.telegram.ui.Components.RadialProgress2"

    def __init__(self, parent=None, *args):
        super().__init__(parent)
        self.icon = 4
        self.radius = ui_dp(24)
        self.tones = (0x66000000, 0x7f000000, -1, -1)

    def setCircleRadius(self, value):
        self.radius = float(value)

    def getRadius(self):
        return self.radius

    def setColors(self, *values):
        self.tones = tuple(int(item) for item in values[:4])

    def setColorKeys(self, *values):
        self.tones = tuple(ui.Theme.getColor(item) for item in values[:4])

    setColorsKeys = setColorKeys

    def setIcon(self, icon, *args):
        self.icon = int(icon)
        self._again()

    def getIcon(self):
        return self.icon

    def draw(self, canvas):
        self._step()
        if self.icon == 4:
            return
        across, down = self.box.centerX(), self.box.centerY()
        paint = art.Paint(1)
        paint.setColor(self.tones[0])
        canvas.drawCircle(across, down, self.radius, paint)
        tone = self.tones[2]
        sign = _signed(self.icon, tone)
        if sign is not None:
            half = self.radius * 0.5
            sign.setBounds(int(across - half), int(down - half), int(across + half), int(down + half))
            sign.draw(canvas)
        if self.icon in (3, 14):
            reach = self.radius - self.inset
            self._arc(canvas, art.RectF(across - reach, down - reach, across + reach, down + reach), tone)
            if isinstance(self.parent, ui.View):
                self.parent.postInvalidateOnAnimation()


class MediaIcon(kit.Drawable):
    _path = "org.telegram.ui.Components.MediaActionDrawable"
    ICON_PLAY, ICON_PAUSE, ICON_DOWNLOAD, ICON_CANCEL, ICON_NONE, ICON_FILE, ICON_CHECK = range(7)
    ICON_CANCEL_FILL = 14
    ICON_UPDATE = 15

    def __init__(self, *args):
        super().__init__()
        self.icon = 4
        self.color = -1
        self.share = 0.0

    def setIcon(self, value, *args):
        changed, self.icon = self.icon != int(value), int(value)
        self.invalidateSelf()
        return changed

    def getCurrentIcon(self):
        return self.icon

    def setColor(self, value):
        self.color = int(value)
        self.invalidateSelf()

    def setProgress(self, value, *args):
        self.share = float(value)
        self.invalidateSelf()

    def getProgressAlpha(self):
        return 1.0 if self.icon in (3, 14) else 0.0

    setDelegate = setMini = setBackColor = setHasOverlayImage = setBackgroundDrawable = setBackgroundGradientDrawable = lambda self, *args: None

    def getIntrinsicWidth(self):
        return ui_dp(48)

    getIntrinsicHeight = getIntrinsicWidth

    def draw(self, canvas):
        sign = _signed(self.icon, self.color)
        if sign is not None:
            box, half = self.bounds, min(self.bounds.width(), self.bounds.height()) / 4
            sign.setBounds(int(box.centerX() - half), int(box.centerY() - half), int(box.centerX() + half), int(box.centerY() + half))
            sign.draw(canvas)


def _signed(icon, tone):
    name = _ICONS.get(icon)
    if name is None:
        return None
    sign = kit.resource_drawable(getattr(tg.R.drawable, name)).mutate()
    sign.setColorFilter(art.PorterDuffColorFilter(tone, art.PorterDuff.Mode.MULTIPLY))
    return sign


class CloseDrawable(kit.Drawable):
    _path = "org.telegram.ui.Components.CloseProgressDrawable2"

    def __init__(self, *args):
        super().__init__()
        numbers = [float(item) for item in args if isinstance(item, (int, float)) and not isinstance(item, bool)]
        self.thick = numbers[0] if numbers else ui_dp(2)
        self.side = ui_dp(8)
        self.moving = False
        self.angle = 0.0
        self.moment = 0.0
        self.color = -1
        self._waits = False

    def getCurrentColor(self):
        return self.color

    def startAnimation(self):
        self.moving = True
        self.moment = time.monotonic()
        self.invalidateSelf()

    def stopAnimation(self):
        self.moving = False

    def isAnimating(self):
        return self.moving

    def setSide(self, value):
        self.side = float(value)

    def setColor(self, value):
        self.color = int(value)

    def getIntrinsicWidth(self):
        return ui_dp(24)

    getIntrinsicHeight = getIntrinsicWidth

    def _beat(self):
        self._waits = False
        self.invalidateSelf()

    def draw(self, canvas):
        moment = time.monotonic()
        if self.moving or self.angle:
            self.angle += (moment - self.moment) * 360
            self.angle = 0.0 if not self.moving and self.angle >= 360 else self.angle % 720
        self.moment = moment
        color = self.getCurrentColor() or self.color
        paint = art.Paint(1)
        paint.setStyle(art.Paint.Style.STROKE)
        paint.setStrokeCap(art.Paint.Cap.ROUND)
        paint.setStrokeWidth(self.thick)
        paint.setColor(int(color))
        canvas.save()
        canvas.translate(self.bounds.centerX(), self.bounds.centerY())
        canvas.rotate(self.angle)
        canvas.drawLine(-self.side, -self.side, self.side, self.side, paint)
        canvas.drawLine(-self.side, self.side, self.side, -self.side, paint)
        canvas.restore()
        if self.angle and not self._waits and self.getCallback() is not None:
            self._waits = True
            _ayu.later(self._beat, 16)


class LinkPath(art.Path):
    _path = "org.telegram.ui.Components.LinkPath"

    def __init__(self, rounded=False, *args):
        super().__init__()
        self._round = rounded is True
        self._shift = 0.0

    def setCurrentLayout(self, layout, start=0, *args):
        self._shift = float(args[-1]) if args else 0.0

    setUseCornerPathImplementation = setAllowReset = setPadding = lambda self, *args: None

    @staticmethod
    def getRadius():
        return ui_dp(5)

    def addRect(self, *args):
        box, _ = art._edges(args)
        if self._round:
            super().addRoundRect(art.RectF(box[0], box[1] + self._shift, box[2], box[3] + self._shift), ui_dp(4), ui_dp(4), art.Path.Direction.CW)
        else:
            super().addRect(box[0], box[1] + self._shift, box[2], box[3] + self._shift, art.Path.Direction.CW)

    def isUsingRoundRect(self):
        return self._round


class FillLast(phantom("androidx.recyclerview.widget.LinearLayoutManager")):
    _path = "org.telegram.ui.Components.FillLastLinearLayoutManager"

    def __init__(self, context=None, *args):
        super().__init__(context)

    setAdditionalHeight = setSkipFirstItem = setBind = setMinimumLastViewHeight = lambda self, *args: None


class Easings(JavaObject):
    _path = "org.telegram.ui.Components.Easings"


for _name, _curve in {
    "easeInSine": (0.12, 0, 0.39, 0), "easeOutSine": (0.61, 1, 0.88, 1), "easeInOutSine": (0.37, 0, 0.63, 1), "easeInQuad": (0.11, 0, 0.5, 0), "easeOutQuad": (0.5, 1, 0.89, 1), "easeInOutQuad": (0.45, 0, 0.55, 1),
    "easeInCubic": (0.32, 0, 0.67, 0), "easeOutCubic": (0.33, 1, 0.68, 1), "easeInOutCubic": (0.65, 0, 0.35, 1), "easeInQuart": (0.5, 0, 0.75, 0), "easeOutQuart": (0.25, 1, 0.5, 1), "easeInOutQuart": (0.76, 0, 0.24, 1),
    "easeInQuint": (0.64, 0, 0.78, 0), "easeOutQuint": (0.22, 1, 0.36, 1), "easeInOutQuint": (0.83, 0, 0.17, 1), "easeInExpo": (0.7, 0, 0.84, 0), "easeOutExpo": (0.16, 1, 0.3, 1), "easeInOutExpo": (0.87, 0, 0.13, 1),
    "easeInCirc": (0.55, 0, 1, 0.45), "easeOutCirc": (0, 0.55, 0.45, 1), "easeInOutCirc": (0.85, 0, 0.15, 1), "easeInBack": (0.36, 0, 0.66, -0.56), "easeOutBack": (0.34, 1.56, 0.64, 1), "easeInOutBack": (0.68, -0.6, 0.32, 1.6)
}.items():
    setattr(Easings, _name, motion.CubicBezierInterpolator(*_curve))


class LoadingSpan(droid.ReplacementSpan):
    _path = "org.telegram.ui.Components.LoadingSpan"

    def __init__(self, view=None, size=0, shift=0, *args):
        self.view, self.size, self.shift = real(view), int(size), float(shift)
        self.scale = 1.0
        self.tones = None

    def setScaleY(self, value):
        self.scale = float(value)

    def setFullWidth(self, *args):
        pass

    def setColors(self, first, second):
        self.tones = (int(first), int(second))

    def getSize(self, paint, text, start, end, metrics=None):
        return self.size

    def draw(self, canvas, text, start, end, x, top, y, bottom, paint):
        color = self.tones[0] if self.tones else (int(paint.getColor()) & 0xffffff | 0x26000000)
        fill = art.Paint(1)
        fill.setColor(color)
        gap = (bottom - top) * (1 - self.scale) / 2 + ui_dp(2)
        canvas.drawRoundRect(art.RectF(x, top + gap + self.shift, x + self.size, bottom - gap + self.shift), ui_dp(4), ui_dp(4), fill)


class Rect(JavaObject):
    _path = "org.telegram.ui.Components.Rect"

    def __init__(self, *args):
        self.x, self.y, self.width, self.height = [float(item) for item in args[:4]] if len(args) >= 4 else (0.0, 0.0, 0.0, 0.0)


class StaticLayoutEx(JavaObject):
    _path = "org.telegram.ui.Components.StaticLayoutEx"

    @staticmethod
    def createStaticLayout(text, *args):
        args = list(args)
        if args and isinstance(args[0], int) and len(args) > 2 and isinstance(args[1], int):
            text, args = text[args[0]:args[1]], args[2:]
        paint, width, align = args[:3]
        spacing, extra, padded = (args[3:6] + [1.0, 0.0, False][len(args[3:6]):])
        ellipsize, limit, lines = (args[6:9] + [None, None, None][len(args[6:9]):])
        out = art.StaticLayout.Builder.obtain(text, 0, len(text), paint, int(width)).setAlignment(align).setLineSpacing(float(extra), float(spacing)).setIncludePad(bool(padded))
        if ellipsize is not None:
            out.setEllipsize(ellipsize)
        if limit is not None:
            out.setEllipsizedWidth(int(limit))
        if lines is not None:
            out.setMaxLines(int(lines))
        return out.build()

    createStaticLayout2 = createStaticLayout


class PositionAnimator(JavaObject):
    _path = "org.telegram.ui.Components.VerticalPositionAutoAnimator"

    @staticmethod
    def attach(view, *args):
        return PositionAnimator()

    def ignoreNextLayout(self):
        pass

    addUpdateListener = removeUpdateListener = lambda self, *args: None


class ViewHelper(JavaObject):
    _path = "org.telegram.ui.Components.ViewHelper"

    @staticmethod
    def setPadding(view, *sides):
        sides = [ui_dp(item) for item in sides]
        view.setPadding(*(sides * 4 if len(sides) == 1 else sides[:4]))

    @staticmethod
    def setPaddingRelative(view, *sides):
        ViewHelper.setPadding(view, *sides)


class Snowflakes(JavaObject):
    _path = "org.telegram.ui.Components.SnowflakesEffect"

    def __init__(self, *args):
        self.flakes = []
        self.moment = 0.0
        self.color = -1

    def setColorKey(self, value):
        self.color = ui.Theme.getColor(value)

    def updateColors(self, *args):
        pass

    def onDraw(self, parent, canvas):
        parent = real(parent)
        moment = time.monotonic()
        passed = min(0.05, moment - self.moment) if self.moment else 0.0
        self.moment = moment
        width, height = parent.getMeasuredWidth(), parent.getMeasuredHeight()
        paint = art.Paint(1)
        alive = []
        for flake in self.flakes:
            flake["age"] += passed
            flake["x"] += flake["across"] * passed
            flake["y"] += flake["down"] * passed
            if flake["age"] < flake["life"]:
                alive.append(flake)
                share = flake["age"] / flake["life"]
                paint.setColor(self.color & 0xffffff | int(255 * min(1.0, share * 5, (1 - share) * 5) * flake["alpha"]) << 24)
                canvas.drawCircle(flake["x"], flake["y"], flake["size"], paint)
        if width and height and len(alive) < 100 and random.random() < 0.7:
            angle = math.radians(random.uniform(70, 110))
            speed = random.uniform(24, 46) * DENSITY
            alive.append({"x": random.uniform(0, width), "y": random.uniform(-0.1, 0.8) * height, "across": math.cos(angle) * speed, "down": math.sin(angle) * speed, "life": random.uniform(2.0, 4.0), "age": 0.0, "alpha": random.uniform(0.4, 0.9), "size": random.uniform(0.8, 2.2) * DENSITY})
        self.flakes = alive
        parent.postInvalidateOnAnimation()


class GradientTools(JavaObject):
    _path = "org.telegram.ui.Components.Premium.PremiumGradient.PremiumGradientTools"
    _TONES = (0xff6b93ff, 0xff976fff, 0xffe46ace, 0xffe46ace)

    def __init__(self, *args):
        tones = [ui.Theme.getColor(item) for item in args if isinstance(item, (int, str)) and not isinstance(item, bool) and item not in (0, -1)]
        self.tones = [art.signed(item) for item in (tones if len(tones) > 1 and any(tones) else self._TONES)]
        self.paint = art.Paint(1)
        self.x1, self.y1, self.x2, self.y2 = 0.0, 1.0, 1.5, 0.0
        self.gradientMatrix(0, 0, 100 * DENSITY, 100 * DENSITY, 0, 0)

    def gradientMatrix(self, left, top, right, bottom, across=0, down=0):
        width, height = right - left, bottom - top
        self.paint.setShader(art.LinearGradient(left + self.x1 * width - across, top + self.y1 * height - down, left + self.x2 * width - across, top + self.y2 * height - down, self.tones, None, art.Shader.TileMode.CLAMP))

    def gradientMatrixLinear(self, height, shift=0):
        self.gradientMatrix(0, shift, height, height + shift)


class PremiumGradient(JavaObject):
    _path = "org.telegram.ui.Components.Premium.PremiumGradient"
    PremiumGradientTools = GradientTools
    _instance = None

    def __init__(self, *args):
        self.mainGradient = GradientTools()

    @classmethod
    def getInstance(cls):
        if PremiumGradient._instance is None:
            PremiumGradient._instance = PremiumGradient()
        return PremiumGradient._instance

    def getMainGradientPaint(self):
        return self.mainGradient.paint

    def updateMainGradientMatrix(self, *args):
        self.mainGradient.gradientMatrix(*args)


class PremiumSheet(JavaObject):
    _path = "org.telegram.ui.Components.Premium.PremiumFeatureBottomSheet"

    def __init__(self, *args):
        self._shown = False

    def show(self):
        self._shown = True
        _ayu.call_quiet("chat.openURL", "tg://premium_offer")

    def dismiss(self, *args):
        self._shown = False

    def isShowing(self):
        return self._shown


class StarsAmount(JavaObject):
    _path = "org.telegram.tgnet.tl.TL_stars.StarsAmount"

    def __init__(self, amount=0, nanos=0):
        self.amount, self.nanos = int(amount), int(nanos)


class StarsController(tg.Controller):
    _path = "org.telegram.ui.Stars.StarsController"

    def _slot(self):
        return _ayu.system.state.setdefault("stars", {"value": None, "asked": False})

    def getBalance(self, *args):
        slot = self._slot()
        ready = next((item for item in args if callable(item) or implements(item, "run")), None)
        if slot["value"] is None and not slot["asked"] or ready is not None:
            slot["asked"] = True

            def done(response, error):
                slot["asked"] = False
                found = getattr(response, "balance", None)
                if found is not None:
                    slot["value"] = StarsAmount(getattr(found, "amount", 0), getattr(found, "nanos", 0))
                    center = tg.NotificationCenter.getInstance()
                    center.postNotificationName(center.starBalanceUpdated)
                run_callable(ready)
            tg.invoke(tg.make("payments.getStarsStatus", True, peer=tg.make("inputPeerSelf")), done)
        return slot["value"] or StarsAmount()

    def balanceAvailable(self):
        return self._slot()["value"] is not None

    def invalidateBalance(self, *args):
        self._slot()["value"] = None


def _models():
    from ui import settings
    names = {"SwitchSetting": "Switch", "SelectorSetting": "Selector", "InputSetting": "Input", "TextSetting": "Text", "HeaderSetting": "Header", "DividerSetting": "Divider", "EditTextSetting": "EditText", "CustomSetting": "Custom"}
    register({"com.exteragram.messenger.plugins.models." + name: getattr(settings, short) for name, short in names.items()})


provide("com.exteragram.messenger.plugins.models.SettingItem")
_models()
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
register({
    "com.radolyn.ayugram.AyuState": AyuState,
    "com.radolyn.ayugram.AyuGhostUtils": AyuGhostUtils,
    "org.telegram.messenger.UserNameResolver": tg.UserNameResolver
})
