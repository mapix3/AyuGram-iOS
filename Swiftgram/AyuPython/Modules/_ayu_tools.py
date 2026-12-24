import math
import re
import time
import _ayu
import _ayu_fs
import _ayu_tg as tg
from _ayu_java import ArrayList, HashMap, JavaObject, implements, is_phantom, notify, phantom, run_callable
from _ayu_locale import Live, language
from _ayu_tg import number
from _ayu_tgmore import extends, text_of

EMOJI = re.compile("(?:[\U0001f1e6-\U0001f1ff]{2}|[0-9#*]\ufe0f?\u20e3|[\u00a9\u00ae\u203c\u2049\u2122\u2139\u2194-\u21aa\u231a-\u23ff\u24c2\u25aa-\u27bf\u2934\u2935\u2b05-\u2b55\u3030\u303d\u3297\u3299\U0001f004\U0001f0cf\U0001f170-\U0001f251\U0001f300-\U0001faff][\ufe0e\ufe0f\U0001f3fb-\U0001f3ff\U000e0020-\U000e007f]*(?:\u200d(?=.))?)+")


class Step(JavaObject):
    _path = "java.lang.Runnable"

    def __init__(self, action):
        super().__init__()
        self._action = action

    def run(self):
        self._action()

    __call__ = run


def spanned(text):
    return not isinstance(text, str) and implements(text, "setSpan")


def builder(text=""):
    return phantom("android.text.SpannableStringBuilder")(text)


def part(text, start, end):
    return text.subSequence(start, end) if implements(text, "subSequence") and not isinstance(text, str) else str(text)[start:end]


def raw(data):
    import _ayu_jlang
    return data.encode("utf-8") if isinstance(data, str) else _ayu_jlang._source_bytes(data)


def window(data, args):
    data = raw(data)
    if len(args) < 2:
        return data
    return data[number(args[0]):number(args[0]) + number(args[1])]


def device():
    import _ayu_system
    return _ayu_system.device()


def callback_in(args):
    return next((item for item in reversed(args) if item is not None and not is_phantom(item) and not isinstance(item, (str, bytes, int, float, list))), None)


def blurred(bitmap, radius):
    from PIL import ImageFilter
    if bitmap is not None and implements(bitmap, "getPixels") and number(radius) > 0:
        bitmap.image = bitmap.image.filter(ImageFilter.GaussianBlur(max(1, number(radius)) / 2))
    return bitmap


@extends(tg.Utilities)
class Utilities:
    @staticmethod
    def computeSHA1(data, *args):
        import hashlib
        return hashlib.sha1(window(data, args)).digest()

    @staticmethod
    def computeSHA256(data, *args):
        import hashlib
        return hashlib.sha256(window(data, args)).digest()

    @staticmethod
    def computeSHA512(data, *args):
        import hashlib
        return hashlib.sha512(b"".join(raw(item) for item in (data, *args))).digest()

    @staticmethod
    def bytesToLong(data):
        return int.from_bytes(raw(data)[:8], "little", signed=True)

    @staticmethod
    def bytesToInt(data):
        return int.from_bytes(raw(data)[:4], "little", signed=True)

    @staticmethod
    def intToBytes(value):
        return (number(value) & 0xffffffff).to_bytes(4, "big")

    @staticmethod
    def arraysEquals(left, left_offset, right, right_offset):
        left, right = raw(left), raw(right)
        return bool(left) and bool(right) and len(left) - left_offset <= len(right) - right_offset and left[left_offset:] == right[right_offset:right_offset + len(left) - left_offset]

    @staticmethod
    def parseIntToString(value):
        found = re.search(r"-?\d+", str(value if value is not None else ""))
        return found.group(0) if found else None

    @staticmethod
    def clamp01(value):
        return max(0.0, min(1.0, float(value)))

    @staticmethod
    def clampFloat(value, high, low):
        value = float(value)
        return float(low) if value != value else max(min(value, float(high)), float(low))

    @staticmethod
    def stackBlurBitmap(bitmap, radius=7):
        blurred(bitmap, radius)

    @staticmethod
    def blurBitmap(bitmap, radius=7, *args):
        blurred(bitmap, radius)

    @staticmethod
    def getExtension(name):
        head, dot, tail = str(name).rpartition(".")
        return tail.upper() if dot else None

    @staticmethod
    def readlink(path):
        return str(path)

    @staticmethod
    def doCallbacks(*steps):
        steps = list(steps[0]) if len(steps) == 1 and isinstance(steps[0], list) else list(steps)
        if steps:
            notify(steps[0], "run", Step(lambda: Utilities.doCallbacks(*steps[1:])))

    @staticmethod
    def raceCallbacks(finish, *steps):
        steps = list(steps[0]) if len(steps) == 1 and isinstance(steps[0], list) else list(steps)
        left = [len(steps)]

        def done():
            left[0] -= 1
            if left[0] == 0:
                run_callable(finish)
        if not steps:
            run_callable(finish)
        for step in steps:
            notify(step, "run", Step(done))

    @staticmethod
    def getTrimmedString(text):
        return tg.AndroidUtilities.getTrimmedString(text)


@extends(tg.ApplicationLoader)
class ApplicationLoader:
    mainInterfacePausedStageQueue = False
    mainInterfacePausedStageQueueTime = 0
    canDrawOverlays = False

    @staticmethod
    def isNetworkOnline(*args):
        return bool(device().get("connected", True))

    isNetworkOnlineFast = isNetworkOnline
    isNetworkOnlineRealtime = isNetworkOnline

    @staticmethod
    def isConnectedToWiFi(*args):
        state = device()
        return bool(state.get("connected", True)) and bool(state.get("wifi", True))

    isConnectedOrConnectingToWiFi = isConnectedToWiFi

    @staticmethod
    def getCurrentNetworkType(*args):
        return 1 if device().get("wifi", True) else 0

    getAutodownloadNetworkType = getCurrentNetworkType

    @staticmethod
    def isAndroidTestEnvironment():
        return False

    isAndroidTestEnv = isAndroidTestEnvironment

    @staticmethod
    def startPushService():
        pass


@extends(tg.BuildVars)
class BuildVars:
    PLAYSTORE_APP_URL = "https://play.google.com/store/apps/details?id=org.telegram.messenger"
    HUAWEI_STORE_URL = ""
    USE_CLOUD_STRINGS = True
    CHECK_UPDATES = False
    NO_SCOPED_STORAGE = False
    SMS_HASH = ""

    @staticmethod
    def isHuaweiStoreApp():
        return False

    @staticmethod
    def useInvoiceBilling():
        return True


@extends(tg.SharedConfig)
class SharedConfig:
    passcodeHash = ""
    appLocked = False
    useThreeLinesLayout = False
    streamMedia = True
    streamAllVideo = False
    streamMkv = False
    saveStreamMedia = False
    customTabs = True
    inappBrowser = True
    adaptableColorInBrowser = True
    directShare = True
    raiseToSpeak = False
    raiseToListen = False
    suggestStickers = 0
    mapPreviewType = 2
    archiveHidden = False
    allowScreenCapture = True
    showNotificationsForAllAccounts = True
    sortContactsByName = False
    sortFilesByName = False
    roundCamera16to9 = True
    keepMedia = 3
    dontAskManageStorage = True
    lastPauseTime = 0
    proxyList = ArrayList()

    @staticmethod
    def isAutoplayGifs():
        return True

    isAutoplayVideo = isAutoplayGifs
    loopStickers = isAutoplayGifs
    animationsEnabled = isAutoplayGifs
    chatBlurEnabled = isAutoplayGifs
    canBlurChat = isAutoplayGifs

    @staticmethod
    def measureDevicePerformanceClass():
        return 2

    @staticmethod
    def isProxyEnabled():
        return False

    @staticmethod
    def loadProxyList():
        pass

    @staticmethod
    def getChatSwipeAction(*args):
        return 2


@extends(tg.FileLog)
class FileLog:
    @staticmethod
    def getInstance():
        return tg.FileLog

    @staticmethod
    def ensureInitied():
        pass

    cleanupLogs = ensureInitied
    disableGson = staticmethod(lambda *args: None)


def _host(url):
    from urllib.parse import urlsplit
    text = str(url)
    try:
        return (urlsplit(text if "://" in text else "https://" + text).hostname or "").lower()
    except ValueError:
        return ""


@extends(tg.Browser)
class Browser:
    @staticmethod
    def isTMe(url):
        host = _host(url)
        return host in ("t.me", "telegram.me", "telegram.dog") or host.endswith(".t.me")

    @staticmethod
    def isInternalUrl(url, *args):
        text = str(url).strip().lower()
        return text.startswith(("tg:", "tonsite:")) or Browser.isTMe(text) or _host(text) in ("telegram.org", "telegra.ph", "graph.org")

    isInternalUri = isInternalUrl

    @staticmethod
    def isTelegraphUrl(url, *args):
        return _host(url) in ("telegra.ph", "te.legra.ph", "graph.org")

    @staticmethod
    def isPassportUrl(url):
        text = str(url).strip().lower()
        return text.startswith(("tg:passport", "tg://passport", "tg:secureid")) or "resolve" in text and "domain=telegrampassport" in text

    @staticmethod
    def isTonsite(url):
        host = _host(url)
        return str(url).lower().startswith("tonsite:") or host.endswith((".ton", ".adnl"))

    @staticmethod
    def urlMustNotHaveConfirmation(url):
        return Browser.isTelegraphUrl(url) or Browser.isInternalUrl(url)

    @staticmethod
    def extractUsername(link):
        text = str(link or "").strip()
        if text.startswith("@"):
            return text[1:]
        found = re.search(r"[?&]domain=([a-z0-9_]{4,})", text, re.I)
        if found:
            return found.group(1)
        host = _host(text)
        if host.endswith(".t.me"):
            return host[:-5]
        found = re.match(r"(?:https?://)?(?:t\.me|telegram\.me|telegram\.dog)/([a-z][a-z0-9_]{3,})/?(?:[?#].*)?$", text, re.I)
        return found.group(1) if found else None

    @staticmethod
    def openInExternalBrowser(context, url, *args):
        tg.Browser.openUrl(context, url)
        return True

    @staticmethod
    def getBrowserPackageName(*args):
        return None


def _emoji_drawable(code, big=False):
    import _ayu_cells
    return _ayu_cells.EmojiPicture(code, big) if tg.Emoji.isValidEmoji(code) else None


@extends(tg.Emoji)
class Emoji:
    recentEmoji = ArrayList()
    emojiColor = HashMap()

    @staticmethod
    def isValidEmoji(code):
        return EMOJI.fullmatch(text_of(code)) is not None

    fullyConsistsOfEmojis = isValidEmoji

    @staticmethod
    def getEmojiDrawable(code, *args):
        return _emoji_drawable(code)

    @staticmethod
    def getEmojiBigDrawable(code, *args):
        return _emoji_drawable(code, True)

    @staticmethod
    def fixEmoji(code):
        text = str(code)
        return text + "\ufe0f" if len(text) == 1 and "\u203c" <= text <= "\u3299" else text

    @staticmethod
    def invalidateAll(*args):
        pass

    preloadEmoji = invalidateAll


def _web_file(url, extension="jpg"):
    name = tg.ImageLoader.getHttpUrlExtension(url, str(extension))
    return phantom("java.io.File")(tg.FileLoader.getDirectory(4), tg.Utilities.MD5(str(url)) + "." + (name if name.isalnum() and len(name) <= 4 else str(extension)))


@extends(tg.ImageLoader)
class ImageLoader:
    @staticmethod
    def getHttpFilePath(url, extension="jpg"):
        return _web_file(url, extension)

    def loadHttpFile(self, url, extension="jpg", *args):
        place = str(_web_file(url, extension))
        space = _ayu.current()

        def load():
            import urllib.request
            try:
                with urllib.request.urlopen(str(url), timeout=30) as answer:
                    _ayu_fs.write_bytes(place, answer.read())
                failed = None
            except Exception as error:
                failed = error
            center = tg.NotificationCenter.getInstance()
            if failed is None:
                space.worker().post(center.postNotificationName, (tg.NotificationCenter.httpFileDidLoad, str(url), place))
            else:
                _ayu.log("warn", "%s: %s" % (url, failed))
                space.worker().post(center.postNotificationName, (tg.NotificationCenter.httpFileDidFailedLoad, str(url), 0))
        _ayu.spawn(load, name="http-file")

    def isInMemCache(self, *args):
        return False

    def getImageFromMemory(self, *args):
        return None

    getAnyImageFromMemory = getImageFromMemory

    def putImageToCache(self, *args):
        pass

    clearMemory = putImageToCache
    removeImage = putImageToCache
    cancelLoadingForImageReceiver = putImageToCache
    checkMediaPaths = putImageToCache


def _clocked(seconds, padded=False):
    hours, minutes, rest = seconds // 3600, seconds // 60 % 60, seconds % 60
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, rest)
    return ("%02d:%02d" if padded else "%d:%02d") % (minutes, rest)


def _progress(done, total, padded):
    if total == 0:
        return _clocked(done, padded) + " / -:--"
    if done < 3600 <= total:
        return "0:" + _clocked(done, True) + " / " + _clocked(total, padded)
    return _clocked(done, padded) + " / " + _clocked(total, padded)


def _sized(value, unit, digits, tidy):
    return ("%d %s" if tidy and value == int(value) else "%." + str(digits) + "f %s") % (value, unit)


def _linking(text, action=None):
    base = phantom("android.text.style.ClickableSpan")

    class Link(base):
        def onClick(self, view=None):
            run_callable(action)
    out = builder()
    for index, piece in enumerate(str(text).split("**")):
        out.append(piece, Link() if index % 2 and piece and action is not None else None)
    return out


def _replaced(what, source, value, every):
    out = source if spanned(source) else builder(source)
    what = str(what)
    place = str(out).find(what) if what else -1
    while place >= 0:
        out.replace(place, place + len(what), value)
        place = str(out).find(what, place + len(str(value))) if every else -1
    return out


def _settled(view, action):
    if action is None:
        return
    if view is None or view.getWidth() > 0 and view.isAttachedToWindow():
        _ayu.later(run_callable, 0, action)
        return

    class Listener:
        def onLayoutChange(self, *args):
            view.removeOnLayoutChangeListener(self)
            run_callable(action)
    view.addOnLayoutChangeListener(Listener())


@extends(tg.AndroidUtilities)
class AndroidUtilities:
    accelerateInterpolator = Live(lambda: phantom("android.view.animation.AccelerateInterpolator")())
    decelerateInterpolator = Live(lambda: phantom("android.view.animation.DecelerateInterpolator")())
    overshootInterpolator = Live(lambda: phantom("android.view.animation.OvershootInterpolator")())
    rectTmp = Live(lambda: phantom("android.graphics.RectF")())
    rectTmp2 = Live(lambda: phantom("android.graphics.Rect")())
    roundMessageSize = Live(lambda: int(tg.AndroidUtilities.getMinTabletSide() * 0.6))
    roundPlayingMessageSize = Live(lambda: tg.AndroidUtilities.getMinTabletSide() - tg.AndroidUtilities.dp(28))
    screenRefreshRate = Live(lambda: float(_ayu.host().get("frames") or 60))
    screenMaxRefreshRate = screenRefreshRate
    screenRefreshTime = Live(lambda: 1000 / float(_ayu.host().get("frames") or 60))
    firstConfigurationWas = False
    shouldEnableAnimation = staticmethod(lambda: True)

    @staticmethod
    def getPhotoSize(quality=False, *args):
        return 2560 if quality is True else 1280

    @staticmethod
    def isDarkColor(color):
        return tg.AndroidUtilities.computePerceivedBrightness(color) < 0.721

    @staticmethod
    def formatCount(value):
        return phantom("org.telegram.messenger.LocaleController").formatShortNumber(value, None)

    @staticmethod
    def fillStatusBarHeight(*args):
        return None

    @staticmethod
    def lerp(left, right, ratio, target=None):
        if target is not None:
            for name in ("left", "top", "right", "bottom"):
                setattr(target, name, tg.AndroidUtilities.lerp(getattr(left, name), getattr(right, name), ratio))
            return None
        if isinstance(left, bool):
            left, right = float(left), float(right)
        value = left + (right - left) * ratio
        return int(value) if isinstance(left, int) and isinstance(right, int) else value

    @staticmethod
    def lerpColor(left, right, ratio):
        return phantom("androidx.core.graphics.ColorUtils").blendARGB(left, right, ratio)

    @staticmethod
    def ilerp(value, left, right):
        return (value - left) / (right - left)

    @staticmethod
    def lerpAngle(left, right, ratio):
        delta = math.fmod(right - left + 540, 360) - 180
        return math.fmod(left + delta * ratio + 360, 360)

    @staticmethod
    def cascade(progress, position, count, length):
        if count <= 0:
            return progress
        duration = 1 / count * min(length, count)
        return max(0.0, min(1.0, (progress - position / count * (1 - duration)) / duration))

    @staticmethod
    def distance(*args):
        if len(args) == 2:
            args = (args[0].x, args[0].y, args[1].x, args[1].y)
        return math.hypot(args[0] - args[2], args[1] - args[3])

    @staticmethod
    def compare(left, right):
        return (left > right) - (left < right)

    @staticmethod
    def RGBtoHSB(red, green, blue):
        import colorsys
        return list(colorsys.rgb_to_hsv(number(red) / 255, number(green) / 255, number(blue) / 255))

    @staticmethod
    def HSBtoRGB(hue, saturation, brightness):
        return phantom("android.graphics.Color").HSVToColor([float(hue) * 360, float(saturation), float(brightness)])

    @staticmethod
    def getDominantColor(bitmap):
        if bitmap is None or is_phantom(bitmap):
            return -1
        small = phantom("android.graphics.Bitmap").createScaledBitmap(bitmap, 1, 1, True)
        return small.getPixel(0, 0)

    @staticmethod
    def isValidWallChar(char):
        return char in ("-", "~")

    @staticmethod
    def setFlagSecure(*args):
        pass

    @staticmethod
    def scaleRect(rect, scale, x=None, y=None):
        x = (rect.left + rect.right) / 2 if x is None else x
        y = (rect.top + rect.bottom) / 2 if y is None else y
        rect.set(x + (rect.left - x) * scale, y + (rect.top - y) * scale, x + (rect.right - x) * scale, y + (rect.bottom - y) * scale)

    @staticmethod
    def getPixelsInCM(value, across=True):
        metrics = phantom("android.util.DisplayMetrics")()
        return int(value / 2.54 * (metrics.xdpi if across else metrics.ydpi))

    @staticmethod
    def formatFileSize(value, tidy=False, *args):
        value = number(value)
        if value == 0:
            return "0 KB"
        if value < 1024:
            return "%d B" % value
        if value < 1048576:
            return _sized(value / 1024, "KB", 1, tidy)
        if value < 1048576000:
            return _sized(value / 1048576, "MB", 1, tidy)
        return _sized(value // 1048576 / 1000, "GB", 2, tidy)

    @staticmethod
    def formatDuration(value, *args):
        padded = any(item is True for item in args)
        others = [item for item in args if not isinstance(item, bool)]
        return _progress(number(value), number(others[0]), padded) if others else _clocked(number(value), padded)

    @staticmethod
    def formatShortDuration(value, total=None):
        return _clocked(number(value)) if total is None else _progress(number(value), number(total), False)

    @staticmethod
    def formatLongDuration(value, total=None):
        return _clocked(number(value), True) if total is None else _progress(number(value), number(total), True)

    @staticmethod
    def formatVideoDuration(value, total):
        return _clocked(number(value), True) + " / " + _clocked(number(total), True)

    @staticmethod
    def formatFullDuration(value):
        value = number(value)
        size = abs(value)
        return ("-" if value < 0 else "") + "%02d:%02d:%02d" % (size // 3600, size // 60 % 60, size % 60)

    @staticmethod
    def formatDurationNoHours(value, padded=False):
        value = number(value)
        return ("%02d:%02d" if padded else "%d:%02d") % (value // 60, value % 60)

    @staticmethod
    def formatTimestamp(value):
        value = number(value)
        hours, minutes, rest = value // 3600, value // 60 % 60, value % 60
        return ("%dh" % hours if hours else "") + ("%02dm" % minutes if hours else "%dm" % minutes if minutes else "") + ("%02ds" % rest if hours or minutes else "%ds" % rest)

    @staticmethod
    def isEmoji(text):
        return tg.Emoji.isValidEmoji(text)

    @staticmethod
    def isNumeric(text):
        return bool(text_of(text)) and all("0" <= char <= "9" for char in text_of(text))

    @staticmethod
    def isPunctuationCharacter(char):
        import unicodedata
        return str(char) in "$+<=>^`|~" or unicodedata.category(str(char)[:1] or " ").startswith("P")

    @staticmethod
    def getTrimmedString(text):
        return tg.AndroidUtilities.trim(text, None)

    @staticmethod
    def trim(text, start=None):
        if text is None:
            return None
        plain = str(text)
        head = len(plain) - len(plain.lstrip(" \n"))
        tail = len(plain.rstrip(" \n"))
        if isinstance(start, list) and start:
            start[0] = head
        return text if head == 0 and tail == len(plain) else part(text, head, max(head, tail))

    @staticmethod
    def replaceNewLines(text):
        if not spanned(text):
            return str(text).replace("\n", " ")
        return _replaced("\n", text, " ", True)

    @staticmethod
    def replaceCharSequence(what, source, value):
        return _replaced(what, source, value, False)

    @staticmethod
    def replaceMultipleCharSequence(what, source, value):
        return _replaced(what, source, value, True)

    @staticmethod
    def replaceSingleTag(text, *args):
        return _linking(text, callback_in(args))

    replaceSingleLink = replaceSingleTag
    premiumText = replaceSingleTag

    @staticmethod
    def replaceLinks(text, *args):
        import _ayu_cells
        source = text if spanned(text) else builder(text)
        out = builder()
        last = 0
        for match in re.finditer(r"\[(.+?)\]\((.+?)\)", str(source)):
            out.append(part(source, last, match.start()))
            out.append(match.group(1), _ayu_cells.PlainLink(match.group(2)))
            last = match.end()
        return out.append(part(source, last, len(str(source))))

    @staticmethod
    def withLearnMore(text, action=None):
        out = builder(text)
        out.append(" ")
        return out.append(_linking("**" + {"ru": "Подробнее", "uk": "Докладніше"}.get(language(), "Learn more") + "**", action))

    @staticmethod
    def charSequenceIndexOf(text, what, start=0):
        return str(text).find(str(what), number(start))

    @staticmethod
    def charSequenceContains(text, what):
        return str(what) in str(text)

    @staticmethod
    def indexOfIgnoreCase(text, what):
        return str(text).lower().find(str(what).lower())

    @staticmethod
    def highlightText(text, query, *args):
        words = [str(item).lower() for item in (query if isinstance(query, list) else [query]) if text_of(item)]
        if not words or not text_of(text):
            return None
        out = builder(text)
        color = phantom("org.telegram.ui.ActionBar.Theme").getColor("windowBackgroundWhiteBlueText4")
        for item in words:
            for match in re.finditer(re.escape(item), str(text).lower()):
                out.setSpan(phantom("android.text.style.ForegroundColorSpan")(color), match.start(), match.end(), 33)
        return out

    @staticmethod
    def ellipsizeCenterEnd(text, query, width, paint, most=0):
        tools = phantom("android.text.TextUtils")
        plain = str(text)
        most = number(most) or len(plain)
        place = plain.lower().find(str(query or "").lower())
        start = 0
        while place > start and paint.measureText(plain[start:place + len(str(query))]) > width * 0.8:
            start = plain.find(" ", start, place) + 1 or place
        found = part(text, start, min(len(plain), start + most))
        return tools.ellipsize(builder("\u2026").append(found) if start else found, paint, width, tools.TruncateAt.END)

    @staticmethod
    def getHostAuthority(address, strip=False):
        from urllib.parse import urlsplit
        text = str(address)
        try:
            found = urlsplit(text if "://" in text else "https://" + text).netloc.lower()
        except ValueError:
            return None
        return found[4:] if strip is True and found.startswith("www.") else found or None

    @staticmethod
    def checkHostForPunycode(host):
        text = text_of(host)
        return "xn--" in text or any(ord(char) > 127 for char in text) and any("a" <= char.lower() <= "z" for char in text.rpartition(".")[0])

    @staticmethod
    def shouldShowUrlInAlert(url):
        return tg.AndroidUtilities.checkHostForPunycode(_host(url))

    @staticmethod
    def isWebAppLink(url):
        return tg.Browser.isTMe(url) and re.search(r"[?&]startapp\b|/[a-z][a-z0-9_]{3,}/[a-z][a-z0-9_]{2,}(?:[?#]|$)", str(url), re.I) is not None

    @staticmethod
    def getCurrentKeyboardLanguage():
        return ArrayList([language()])

    @staticmethod
    def quietSleep(value):
        time.sleep(max(0, number(value)) / 1000)

    @staticmethod
    def getVibrator():
        return phantom("android.os.Vibrator")()

    @staticmethod
    def generateVideoPath(*args):
        return phantom("java.io.File")(tg.FileLoader.getDirectory(), "VID_" + str(int(time.time() * 1000)) + ".mp4")

    @staticmethod
    def addMediaToGallery(path, *args):
        name = str(path).lower()
        tg.MediaController.saveFile(str(_ayu_fs.plain(path)), None, 1 if name.endswith((".mp4", ".mov", ".m4v", ".webm", ".mkv")) else 0, None, None)

    @staticmethod
    def removeFromParent(view):
        parent = view.getParent() if view is not None else None
        if implements(parent, "removeView"):
            parent.removeView(view)

    @staticmethod
    def doOnLayout(view, action):
        _settled(view, action)

    doOnPreDraw = doOnLayout

    @staticmethod
    def snapshotView(view):
        art = phantom("android.graphics.Bitmap")
        bitmap = art.createBitmap(max(1, view.getWidth()), max(1, view.getHeight()), art.Config.ARGB_8888)
        view.draw(phantom("android.graphics.Canvas")(bitmap))
        return bitmap

    @staticmethod
    def makeBlurBitmap(view, scale=8.0, radius=7, *args):
        if view is None or view.getWidth() <= 0:
            return None
        picture = tg.AndroidUtilities.snapshotView(view)
        small = phantom("android.graphics.Bitmap").createScaledBitmap(picture, max(1, int(view.getWidth() / scale)), max(1, int(view.getHeight() / scale)), True)
        return blurred(small, max(1, min(number(radius) or 7, 25)))

    @staticmethod
    def recycleBitmaps(values, *args):
        for item in values if isinstance(values, list) else [values]:
            item = item.get() if implements(item, "get") and not implements(item, "recycle") else item
            if implements(item, "recycle"):
                item.recycle()

    @staticmethod
    def updateViewVisibilityAnimated(view, show=True, *args):
        if view is None:
            return
        scale = next((float(item) for item in args if isinstance(item, (int, float)) and not isinstance(item, bool)), 1.0)
        shown = view.getVisibility() == 0
        view.animate().cancel()

        def rest(state):
            view.setVisibility(state)
            view.setAlpha(1.0)
            view.setScaleX(1.0)
            view.setScaleY(1.0)
        if bool(show) == shown or any(item is False for item in args) or not view.isAttachedToWindow():
            rest(0 if show else 8)
        elif show:
            view.setAlpha(0.0)
            view.setScaleX(scale)
            view.setScaleY(scale)
            view.setVisibility(0)
            view.animate().alpha(1.0).scaleX(1.0).scaleY(1.0).setDuration(150).start()
        else:
            view.animate().alpha(0.0).scaleX(scale).scaleY(scale).setDuration(150).withEndAction(lambda: rest(8)).start()

    @staticmethod
    def updateViewShow(view, show=True, *args):
        flags = [item for item in args if isinstance(item, bool)]
        tg.AndroidUtilities.updateViewVisibilityAnimated(view, show, 0.5 if not flags or flags[0] else 1.0, flags[1] if len(flags) > 1 else True)

    @staticmethod
    def isMapsInstalled(*args):
        return True

    @staticmethod
    def isInternalUri(*args):
        return False

    hasFlagSecureFragment = isInternalUri
    isKeyboardShowed = isInternalUri
    isAirplaneModeOn = staticmethod(lambda: not device().get("connected", True))

    @staticmethod
    def setWaitingForSms(*args):
        pass

    setWaitingForCall = setWaitingForSms
    fixGoogleMapsBug = setWaitingForSms
