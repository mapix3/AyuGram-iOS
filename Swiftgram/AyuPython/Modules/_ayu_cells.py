import re
import time
import _ayu
import _ayu_android as droid
import _ayu_drawables as kit
import _ayu_graphics as art
import _ayu_java
import _ayu_ui as ui
import _ayu_views as views
from _ayu_java import JavaObject, ArrayList, implements, notify, phantom, provide, real, register, run_callable
from _ayu_ui import DENSITY, BottomSheet, Button, CheckBox, CheckCell, Dialog, EditText, FrameLayout, HeaderCell, HorizontalScrollView, ImageView, InfoCell, LayoutHelper, LayoutParams, LinearLayout, ListView, ProgressBar, RadioButton, RelativeLayout, ScrollView, SeekBar, SettingsCell, Switch, TextCell, TextView, Theme, View
from _ayu_views import dp, label_of, plate, word
from _ayu_widgets import bold

_LINK = re.compile(r"(https?://\S+|t\.me/\S+)")


def _idle(self, *args):
    pass


def _tg():
    import _ayu_tg
    return _ayu_tg


def kind_of(value):
    return getattr(type(value), "_type", "")


def dressed(text, entities):
    text = str(text or "")
    entities = real(entities)
    if not entities:
        return text
    return decorate(droid.SpannableStringBuilder(text), entities)


def decorate(out, entities):
    text = str(out)
    units = text.encode("utf-16-le")

    def place(offset):
        return len(units[:max(0, int(offset)) * 2].decode("utf-16-le", "ignore"))
    for item in real(entities) or ():
        name = getattr(type(item), "_name", "").replace("messageEntity", "").replace("inputMessageEntity", "")
        start, end = place(item.offset), place(item.offset + item.length)
        if end <= start:
            continue
        part = text[start:end]
        span = {
            "Bold": lambda: droid.StyleSpan(1),
            "Italic": lambda: droid.StyleSpan(2),
            "Underline": droid.UnderlineSpan,
            "Strike": droid.StrikethroughSpan,
            "Code": lambda: droid.TypefaceSpan("monospace"),
            "Pre": lambda: droid.TypefaceSpan("monospace"),
            "Spoiler": lambda: droid.BackgroundColorSpan(Theme.multAlpha(Theme.getColor("windowBackgroundWhiteGrayText"), 0.35)),
            "TextUrl": lambda: PlainLink(item.url),
            "Url": lambda: PlainLink(part if "://" in part else "https://" + part),
            "Mention": lambda: PlainLink("https://t.me/" + part.lstrip("@")),
            "Email": lambda: PlainLink("mailto:" + part),
            "MentionName": lambda: MentionLink(str(getattr(item, "user_id", 0))),
            "CustomEmoji": lambda: EmojiSpan(item.document_id)
        }.get(name)
        if span is not None:
            out.setSpan(span(), start, end, 33)
    return out


def entities_of(text):
    tg = _tg()
    found = []
    plain = str(text)

    def place(index):
        return len(plain[:index].encode("utf-16-le")) // 2
    for span, start, end in getattr(text, "spans", ()):
        if end <= start:
            continue
        for name, values in _entities(span):
            found.append((place(start), place(end) - place(start), name, values))
    return ArrayList(tg.make(name, offset=offset, length=length, **values) for offset, length, name, values in sorted(found, key=lambda item: (item[0], -item[1])))


def _entities(span):
    if isinstance(span, StyledSpan):
        flags = span.style.flags
        return [(name, {}) for bit, name in ((1, "messageEntityBold"), (2, "messageEntityItalic"), (4, "messageEntityCode"), (8, "messageEntityStrike"), (16, "messageEntityUnderline"), (256, "messageEntitySpoiler")) if flags & bit]
    if isinstance(span, droid.StyleSpan):
        return [(name, {}) for bit, name in ((1, "messageEntityBold"), (2, "messageEntityItalic")) if span.style & bit]
    if isinstance(span, EmojiSpan):
        return [("messageEntityCustomEmoji", {"document_id": span.documentId})]
    if isinstance(span, MentionLink):
        number = int(span.url) if span.url.lstrip("-").isdigit() else 0
        if number > 0:
            return [("inputMessageEntityMentionName", {"user_id": _tg().input_user(number)})]
        return []
    if isinstance(span, droid.URLSpan):
        return [("messageEntityTextUrl", {"url": span.url})]
    if isinstance(span, droid.UnderlineSpan):
        return [("messageEntityUnderline", {})]
    if isinstance(span, droid.StrikethroughSpan):
        return [("messageEntityStrike", {})]
    if isinstance(span, (droid.TypefaceSpan, FaceSpan)):
        return [("messageEntityCode", {})] if span.face.family == "mono" else [("messageEntityBold", {})] if span.face.weight != "regular" else [("messageEntityItalic", {})] if span.face.italic else []
    if isinstance(span, droid.QuoteSpan):
        return [("messageEntityBlockquote", {})]
    return []


class PlainLink(droid.URLSpan):
    _path = "org.telegram.ui.Components.URLSpanNoUnderline"

    def __init__(self, url="", *args):
        super().__init__(url)
        self.label = None
        self._object = None

    def setObject(self, value):
        self._object = value

    def getObject(self):
        return self._object

    def updateDrawState(self, paint):
        super().updateDrawState(paint)
        paint.setUnderlineText(False)


class ReplacedLink(PlainLink):
    _path = "org.telegram.ui.Components.URLSpanReplacement"


class BrowserLink(PlainLink):
    _path = "org.telegram.ui.Components.URLSpanBrowser"


class CommandLink(PlainLink):
    _path = "org.telegram.ui.Components.URLSpanBotCommand"


class MentionLink(PlainLink):
    _path = "org.telegram.ui.Components.URLSpanUserMention"

    def onClick(self, view=None):
        if self.url.lstrip("-").isdigit():
            _ayu.call_quiet("chat.openPeer", self.url)


class CodeLink(droid.ClickableSpan):
    _path = "org.telegram.ui.Components.URLSpanMono"

    def __init__(self, text="", start=0, end=None, *args):
        self._text = str(text)[int(start):None if end is None else int(end)]

    def copyToClipboard(self):
        phantom("org.telegram.messenger.AndroidUtilities").addToClipboard(self._text)

    def onClick(self, view=None):
        self.copyToClipboard()

    def describe(self):
        return dict(super().describe(), mono=True)

    def updateDrawState(self, paint):
        paint.setTypeface(art.Typeface.MONOSPACE)


class StyleRun(JavaObject):
    _path = "org.telegram.ui.Components.TextStyleSpan.TextStyleRun"

    def __init__(self, other=None, *args):
        self.flags = getattr(other, "flags", 0) if isinstance(other, StyleRun) else 0
        self.start = getattr(other, "start", 0) if isinstance(other, StyleRun) else 0
        self.end = getattr(other, "end", 0) if isinstance(other, StyleRun) else 0
        self.urlEntity = getattr(other, "urlEntity", None) if isinstance(other, StyleRun) else None

    def merge(self, other):
        self.flags |= other.flags
        if self.urlEntity is None:
            self.urlEntity = other.urlEntity

    def replace(self, other):
        self.flags, self.urlEntity = other.flags, other.urlEntity


class StyledSpan(droid.MetricSpan):
    _path = "org.telegram.ui.Components.TextStyleSpan"
    TextStyleRun = StyleRun
    FLAG_STYLE_BOLD = 1
    FLAG_STYLE_ITALIC = 2
    FLAG_STYLE_MONO = 4
    FLAG_STYLE_STRIKE = 8
    FLAG_STYLE_UNDERLINE = 16
    FLAG_STYLE_MENTION = 32
    FLAG_STYLE_URL = 64
    FLAG_STYLE_QUOTE = 128
    FLAG_STYLE_SPOILER = 256
    FLAG_STYLE_SPOILER_REVEALED = 512
    FLAG_STYLE_TEXT_URL = 1024
    FLAG_STYLE_CODE = 2048

    def __init__(self, style=None, size=0, color=0):
        self.style = style if isinstance(style, StyleRun) else StyleRun()
        self.textSize = int(size)
        self.color = int(color)

    def getStyleFlags(self):
        return self.style.flags

    def getTextStyleRun(self):
        return self.style

    def setColor(self, value):
        self.color = int(value)

    def isSpoiler(self):
        return bool(self.style.flags & 256)

    isMono = lambda self: bool(self.style.flags & 4)
    isBold = lambda self: bool(self.style.flags & 1)
    isItalic = lambda self: bool(self.style.flags & 2)

    def getTypeface(self):
        flags = self.style.flags
        return art.Typeface("bold" if flags & 1 else "regular", bool(flags & 2), "mono" if flags & 4 else "", None)

    def describe(self):
        flags = self.style.flags
        out = {"bold": bool(flags & 1), "italic": bool(flags & 2), "mono": bool(flags & 4), "strike": bool(flags & 8), "underline": bool(flags & 16)}
        if self.color:
            out["color"] = self.color
        if self.textSize:
            out["size"] = round(self.textSize / DENSITY, 3)
        return out

    def updateDrawState(self, paint):
        flags = self.style.flags
        if self.textSize:
            paint.setTextSize(self.textSize)
        if self.color:
            paint.setColor(self.color)
        if flags & 7:
            paint.setTypeface(self.getTypeface())
        paint.setStrikeThruText(bool(flags & 8))
        paint.setUnderlineText(bool(flags & 16))


class FaceSpan(droid.TypefaceSpan):
    _path = "org.telegram.ui.Components.TypefaceSpan"

    def __init__(self, face=None, size=0, color=0, *args):
        super().__init__(face if isinstance(face, art.Typeface) else art.Typeface.DEFAULT)
        self.textSize = int(size)
        self.color = Theme.getColor(color) if hasattr(color, "name") else int(real(color, 0))

    def setColor(self, value):
        self.color = int(value)

    def isMono(self):
        return self.face.family == "mono"

    def isBold(self):
        return self.face.weight != "regular"

    def isItalic(self):
        return bool(self.face.italic)

    def describe(self):
        out = super().describe()
        if self.color:
            out["color"] = self.color
        if self.textSize:
            out["size"] = round(self.textSize / DENSITY, 3)
        return out

    def updateDrawState(self, paint):
        super().updateDrawState(paint)
        if self.textSize:
            paint.setTextSize(self.textSize)
        if self.color:
            paint.setColor(self.color)


class ThemedSpan(droid.ForegroundColorSpan):
    _path = "org.telegram.ui.Components.ForegroundColorSpanThemable"

    def __init__(self, key=0, *args):
        super().__init__(Theme.getColor(key))


class EmojiPicture(kit.Drawable):
    _path = "org.telegram.messenger.Emoji.EmojiDrawable"

    def __init__(self, code="", big=False):
        super().__init__()
        self._code, self._side = str(code), dp(36 if big else 20)
        self._paint = art.TextPaint(1)
        self._paint.setTextAlign(art.Paint.Align.CENTER)

    def getIntrinsicWidth(self):
        return self._side

    getIntrinsicHeight = getIntrinsicWidth

    def isLoaded(self):
        return True

    def setAlpha(self, value):
        self._paint.setAlpha(value)
        self.invalidateSelf()

    def draw(self, canvas):
        box = self.bounds
        self._paint.setTextSize(min(box.width(), box.height()) * 0.82)
        metrics = self._paint.getFontMetrics()
        canvas.drawText(self._code, box.centerX(), box.centerY() - (metrics.ascent + metrics.descent) / 2, self._paint)


class EmojiDrawable(kit.Drawable):
    _path = "org.telegram.ui.Components.AnimatedEmojiDrawable"
    CACHE_TYPE_MESSAGES = 0
    CACHE_TYPE_KEYBOARD = 2
    CACHE_TYPE_ALERT_PREVIEW = 4
    CACHE_TYPE_EMOJI_STATUS = 7

    def __init__(self, kind=0, account=0, value=0, *args):
        super().__init__()
        self._document = value if kind_of(value) == "Document" else None
        self._number = int(self._document.id if self._document is not None else real(value, 0) or 0)
        self.sizedp = 24

    @property
    def reference(self):
        return {"emoji": str(self._number)} if self._number else None

    @staticmethod
    def make(*args):
        return EmojiDrawable(0, 0, args[-1] if not isinstance(args[-1], str) else args[-2])

    def getDocumentId(self):
        return self._number

    def getDocument(self):
        return self._document

    def getIntrinsicWidth(self):
        return dp(self.sizedp)

    getIntrinsicHeight = getIntrinsicWidth
    addView = _idle
    removeView = _idle
    addViewListening = _idle
    preload = _idle
    updateAttachState = _idle

    def canOverrideColor(self):
        return False

    def draw(self, canvas):
        pass


class SwapDrawable(EmojiDrawable):
    _path = "org.telegram.ui.Components.AnimatedEmojiDrawable.SwapAnimatedEmojiDrawable"

    def __init__(self, view=None, size=0, *args):
        super().__init__()
        self._view = view
        self._side = int(real(size, 0)) or dp(24)
        self._plain = None

    def set(self, value=None, *args):
        value = real(value)
        self._plain = None
        if isinstance(value, EmojiDrawable):
            self._number = value._number
        elif isinstance(value, kit.Drawable):
            self._number, self._plain = 0, value
        elif kind_of(value) == "Document":
            self._number = int(value.id)
        else:
            self._number = int(value) if isinstance(value, int) and not isinstance(value, bool) else 0
        self.invalidateSelf()
        return True

    def getDrawable(self):
        return self._plain

    def isEmpty(self):
        return not self._number and self._plain is None

    def setColor(self, value):
        if self._plain is not None:
            self._plain.setTint(int(real(value, 0)))

    def getIntrinsicWidth(self):
        return self._side

    getIntrinsicHeight = getIntrinsicWidth
    attach = _idle
    detach = _idle
    play = _idle
    setParticles = _idle

    def draw(self, canvas):
        if self._plain is not None:
            self._plain.setBounds(self.bounds)
            self._plain.draw(canvas)


class EmojiSpan(droid.ReplacementSpan):
    _path = "org.telegram.ui.Components.AnimatedEmojiSpan"

    def __init__(self, value=0, *args):
        self.document = value if kind_of(value) == "Document" else None
        self.documentId = int(self.document.id if self.document is not None else real(value, 0) or 0)
        numbers = [item for item in args if isinstance(item, float)]
        self.size = 20.0 * (numbers[0] if numbers and numbers[0] else 1.0)
        self.documentAbsolutePath = None
        self.standard = False
        self.fromEmojiKeyboard = False

    def getDocumentId(self):
        return self.documentId

    def replaceFontMetrics(self, metrics, size=None, *args):
        if size:
            self.size = float(size) / DENSITY

    def describe(self):
        return {"image": {"media": {"emoji": str(self.documentId)}}, "side": [self.size, self.size], "align": 2}

    def getSize(self, paint, text, start, end, metrics):
        return int(self.size * DENSITY)


class StyleDrawable(kit.Drawable):
    _path = "org.telegram.ui.Components.AnimatedTextView.AnimatedTextDrawable"

    def __init__(self, *args):
        super().__init__()
        self._paint = art.TextPaint(1)
        self._paint.setTextSize(dp(14))
        self._text = ""
        self._gravity = 0
        self._limit = 0

    def _built(self):
        return art.StaticLayoutBuilder(self._text, 0, len(str(self._text)), self._paint, self._limit or 1 << 20).setMaxLines(1).setEllipsize("END" if self._limit else None).build()

    def setText(self, value, *args):
        self._text = value if implements(value, "describe") else label_of(value)
        self.invalidateSelf()
        return True

    def getText(self):
        return ui._Text(str(self._text))

    def isNotEmpty(self, *args):
        return 1.0 if len(str(self._text)) else 0.0

    def isAnimating(self):
        return False

    def getPaint(self):
        return self._paint

    def setTextSize(self, value):
        self._paint.setTextSize(float(value))
        self.invalidateSelf()

    def getTextSize(self):
        return self._paint.getTextSize()

    def setTextColor(self, value, *args):
        self._paint.setColor(int(value))
        self.invalidateSelf()

    def getTextColor(self):
        return self._paint.getColor()

    def setTypeface(self, value):
        self._paint.setTypeface(value)
        self.invalidateSelf()

    def setGravity(self, value):
        self._gravity = int(value)
        self.invalidateSelf()

    def setOverrideFullWidth(self, value):
        self._limit = max(0, int(value))

    def getCurrentWidth(self):
        layout = self._built()
        return max([0.0] + [float(line["width"]) for line in layout.lines]) if len(str(self._text)) else 0.0

    getWidth = getCurrentWidth
    getAnimateToWidth = getCurrentWidth

    def getHeight(self):
        return self._built().getHeight()

    getLineHeight = getHeight
    setAnimationProperties = _idle
    setAllowCancel = _idle
    setEllipsizeByGradient = _idle
    setScaleProperty = _idle
    cancelAnimation = _idle

    def draw(self, canvas):
        box = self.bounds
        layout = self._built()
        spare = box.width() - self.getCurrentWidth()
        canvas.save()
        canvas.translate(box.left + ({1: spare / 2, 5: spare}.get(self._gravity & 7, 0)), box.top + ((box.height() - layout.getHeight()) / 2 if self._gravity & 112 in (0, 16) else 0))
        self._paint.setAlpha(self._alpha)
        layout.draw(canvas)
        canvas.restore()


class DrawnText(JavaObject):
    _path = "org.telegram.ui.Components.Text"

    def __init__(self, text="", size=14.0, *args):
        self._paint = art.TextPaint(1)
        first = next((item for item in args if isinstance(item, art.Typeface)), None)
        if isinstance(size, art.Paint):
            self._paint = art.TextPaint(size)
        else:
            self._paint.setTextSize(dp(real(size, 14.0)))
        if first is not None:
            self._paint.setTypeface(first)
        self._text = text if implements(text, "describe") else label_of(text)
        self._limit = 0
        self._most = 1
        self._side = None
        self._layout = None

    def _built(self):
        if self._layout is None:
            text = self._text
            self._layout = art.StaticLayoutBuilder(text, 0, len(str(text)), self._paint, max(1, int(self._limit)) if self._limit else 1 << 20).setMaxLines(self._most).setEllipsize("END" if self._limit else None).setAlignment(self._side or art.Alignment.ALIGN_NORMAL).build()
        return self._layout

    def _again(self):
        self._layout = None
        return self

    def setText(self, value):
        self._text = value if implements(value, "describe") else label_of(value)
        return self._again()

    def getText(self):
        return ui._Text(str(self._text))

    def ellipsize(self, value):
        self._limit = float(value)
        return self._again()

    setMaxWidth = ellipsize

    def multiline(self, value):
        self._most = max(1, int(value))
        return self._again()

    def align(self, value):
        self._side = value
        return self._again()

    def setTextSizePx(self, value):
        self._paint.setTextSize(float(value))
        return self._again()

    def setColor(self, value):
        self._paint.setColor(int(value))
        return self

    def _same(self, *args):
        return self

    supportAnimatedEmojis = _same
    setEmojiColor = _same
    hackClipBounds = _same
    setVerticalClipPadding = _same
    setShadow = _same
    lineSpacing = _same
    trackMaxWidth = _same

    def getPaint(self):
        return self._paint

    def getLayout(self):
        return self._built()

    def getLineCount(self):
        return self._built().getLineCount()

    def getWidth(self):
        return max([0.0] + [float(line["width"]) for line in self._built().lines]) if len(str(self._text)) else 0.0

    getCurrentWidth = getWidth

    def getHeight(self):
        return self._built().getHeight()

    def getTextSize(self):
        return self._paint.getTextSize()

    def draw(self, canvas, x=0.0, middle=None, color=None, alpha=1.0, *args):
        layout = self._built()
        if color is not None:
            self._paint.setColor(int(color))
        before = self._paint.getAlpha()
        self._paint.setAlpha(int(before * float(alpha)))
        canvas.save()
        canvas.translate(float(x), 0 if middle is None else float(middle) - layout.getHeight() / 2)
        layout.draw(canvas)
        canvas.restore()
        self._paint.setAlpha(before)


_AVATARS = ((0xffff845e, 0xffd45246), (0xfffebb5b, 0xfff68136), (0xffb694f9, 0xff6c61df), (0xff9ad164, 0xff46ba43), (0xff5bcbe3, 0xff359ad4), (0xff5caffa, 0xff408acf), (0xffff8aac, 0xffd95574))


class AvatarDrawable(kit.Drawable):
    _path = "org.telegram.ui.Components.AvatarDrawable"
    AVATAR_TYPE_NORMAL = 0
    AVATAR_TYPE_SAVED = 1
    AVATAR_TYPE_ARCHIVED = 2
    AVATAR_TYPE_REPLIES = 12
    AVATAR_TYPE_OTHER_CHATS = 14
    AVATAR_TYPE_ANONYMOUS = 21
    _marks = {1: "chats_saved", 2: "chats_archive", 12: "chats_replies"}

    def __init__(self, *args):
        super().__init__()
        self._tones = _AVATARS[5]
        self._letters = ""
        self._size = dp(18)
        self._kind = 0
        self._round = -1.0
        self._scale = 1.0
        if args:
            self.setInfo(*args)

    @staticmethod
    def getColorIndex(value):
        return abs(int(value)) % 7

    @staticmethod
    def getColorForId(value):
        return art.signed(_AVATARS[AvatarDrawable.getColorIndex(value)][0])

    getProfileColorForId = getColorForId
    getProfileBackColorForId = getColorForId
    getNameColorForId = getColorForId

    @staticmethod
    def getAvatarSymbols(first, last=None, custom=None, *args):
        if custom:
            return str(custom)
        parts = [str(item).strip() for item in (first, last) if real(item) is not None and str(item).strip()]
        if len(parts) == 1:
            parts = [item for item in parts[0].split(" ") if item]
            parts = [parts[0], parts[-1]] if len(parts) > 1 else parts
        return "".join(item[0] for item in parts[:2]).upper()

    def setInfo(self, *args):
        values = [item for item in args if real(item) is not None]
        owner = next((item for item in values if kind_of(item) in ("User", "Chat")), None)
        texts = [item for item in values if isinstance(item, str)]
        numbers = [item for item in values if isinstance(item, int) and not isinstance(item, bool)]
        if owner is not None:
            tg = _tg()
            number = tg.dialog_id_of(owner)
            names = (getattr(owner, "first_name", ""), getattr(owner, "last_name", "")) if kind_of(owner) == "User" else (getattr(owner, "title", ""), None)
        else:
            number, names = max(numbers, key=abs) if numbers else 0, (texts + [None, None])[:2]
        self._tones = _AVATARS[self.getColorIndex(number)]
        self._letters = self.getAvatarSymbols(*names)
        self._kind = 0
        self.invalidateSelf()

    def setText(self, value):
        self._letters = str(value)
        self.invalidateSelf()

    def setColor(self, first, second=None):
        self._tones = (int(first), int(first if second is None else second))
        self.invalidateSelf()

    def getColor(self):
        return art.signed(int(self._tones[0]))

    def getColor2(self):
        return art.signed(int(self._tones[1]))

    def setTextSize(self, value):
        self._size = float(value)
        self.invalidateSelf()

    def setAvatarType(self, value):
        self._kind = int(value)
        self.invalidateSelf()

    def getAvatarType(self):
        return self._kind

    def setRoundRadius(self, value):
        self._round = float(value)
        self.invalidateSelf()

    def setScaleSize(self, value):
        self._scale = float(value)

    def getIntrinsicWidth(self):
        return 0

    getIntrinsicHeight = getIntrinsicWidth
    setProfile = _idle
    setPeerColor = _idle
    setDrawDeleted = _idle
    setArchivedAvatarHiddenProgress = _idle

    def draw(self, canvas):
        box = self.bounds
        side = min(box.width(), box.height())
        if side <= 0:
            return
        paint = art.Paint(1)
        paint.setShader(art.LinearGradient(0, box.top, 0, box.bottom, art.signed(int(self._tones[0])), art.signed(int(self._tones[1])), art.Shader.TileMode.CLAMP))
        paint.setAlpha(self._alpha)
        radius = side / 2 if self._round < 0 else self._round
        canvas.drawRoundRect(art.RectF(box.left, box.top, box.right, box.bottom), radius, radius, paint)
        mark = self._marks.get(self._kind)
        if mark:
            part = side * 0.28
            canvas.drawIcon(mark, (box.centerX() - part, box.centerY() - part, box.centerX() + part, box.centerY() + part), -1, self._alpha / 255)
        elif self._letters:
            pen = art.TextPaint(1)
            pen.setTypeface(bold())
            pen.setTextSize(self._size * self._scale)
            pen.setColor(-1)
            pen.setAlpha(self._alpha)
            pen.setTextAlign(art.Paint.Align.CENTER)
            canvas.drawText(self._letters, box.centerX(), box.centerY() - (pen.ascent() + pen.descent()) / 2, pen)


class SpinDrawable(kit.Drawable):
    _path = "org.telegram.ui.Components.CircularProgressDrawable"

    def __init__(self, *args):
        super().__init__()
        numbers = [float(item) for item in args if isinstance(item, (int, float)) and not isinstance(item, bool)]
        self.size = numbers[0] if len(numbers) > 1 else dp(18)
        self.thickness = numbers[1] if len(numbers) > 1 else 2.25 * DENSITY
        self.color = int(numbers[-1]) if len(numbers) in (1, 3) else -1
        self._waits = False

    def setColor(self, value):
        self.color = int(value)

    def reset(self):
        pass

    def getIntrinsicWidth(self):
        return int(self.size + self.thickness)

    getIntrinsicHeight = getIntrinsicWidth

    def _beat(self):
        self._waits = False
        self.invalidateSelf()

    def draw(self, canvas):
        box, half = self.bounds, self.size / 2
        paint = art.Paint(1)
        paint.setStyle(art.Paint.Style.STROKE)
        paint.setStrokeCap(art.Paint.Cap.ROUND)
        paint.setStrokeWidth(self.thickness)
        paint.setColor(self.color)
        paint.setAlpha((self.color >> 24 & 255) * self._alpha // 255)
        moment = time.monotonic()
        canvas.drawArc(art.RectF(box.centerX() - half, box.centerY() - half, box.centerX() + half, box.centerY() + half), moment * 360 % 360, 120 + 80 * abs((moment * 0.7) % 2 - 1), False, paint)
        if not self._waits and self.getCallback() is not None:
            self._waits = True
            _ayu.later(self._beat, 40)


class FlowDrawable(kit.Drawable):
    _path = "org.telegram.ui.Components.MotionBackgroundDrawable"

    def __init__(self, *args):
        super().__init__()
        numbers = [int(item) for item in args if isinstance(item, int) and not isinstance(item, bool)]
        self._tones = (numbers + [numbers[-1] if numbers else -1] * 4)[:4]
        self._round = 0

    def setColors(self, *args):
        self._tones = [int(item) for item in args[:4]]
        self.invalidateSelf()

    def getColors(self):
        return ArrayList(self._tones)

    def setRoundRadius(self, value):
        self._round = float(value)

    setPatternBitmap = _idle
    setParentView = _idle
    switchToNextPosition = _idle
    setIndeterminateAnimation = _idle
    setPostInvalidateParent = _idle

    def getBitmap(self):
        return kit.rendered(self, (180, 240))

    def draw(self, canvas):
        box = self.bounds
        paint = art.Paint(1)
        tones = [art.signed(tone or self._tones[0]) for tone in self._tones]
        paint.setShader(art.LinearGradient(box.left, box.top, box.right, box.bottom, tones, None, art.Shader.TileMode.CLAMP))
        paint.setAlpha(self._alpha)
        canvas.drawRoundRect(art.RectF(box.left, box.top, box.right, box.bottom), self._round, self._round, paint)


class LottieDrawable(kit.ResourceDrawable):
    _path = "org.telegram.ui.Components.RLottieDrawable"

    def __init__(self, *args):
        names = [getattr(item, "name", None) for item in args if isinstance(getattr(item, "name", None), str)]
        super().__init__(names[0] if names else "")
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool) and not hasattr(item, "name")]
        self._sides = (numbers[0], numbers[1]) if len(numbers) > 1 else (dp(24), dp(24))
        self._frame = 0
        self._ended = None
        self._runs = False

    def getIntrinsicWidth(self):
        return int(self._sides[0])

    def getIntrinsicHeight(self):
        return int(self._sides[1])

    def start(self, *args):
        self._runs = True
        if self._ended is not None:
            _ayu.later(run_callable, 1000, self._ended)

    def stop(self, *args):
        self._runs = False

    def restart(self, *args):
        self.start()
        return True

    def isRunning(self):
        return self._runs

    def setOnFinishCallback(self, value, *args):
        self._ended = real(value)

    def setCurrentFrame(self, value, *args):
        self._frame = int(value)

    def getCurrentFrame(self):
        return self._frame

    def getFramesCount(self):
        return 60

    def getDuration(self):
        return 1000

    def setCustomEndFrame(self, *args):
        return True

    setAutoRepeat = _idle
    setAutoRepeatCount = _idle
    setProgress = _idle
    setPlayInDirectionOfCustomEndFrame = _idle
    setAllowDecodeSingleFrame = _idle
    setInvalidateOnProgressSet = _idle
    beginApplyLayerColors = _idle
    commitApplyLayerColors = _idle
    addParentView = _idle
    setMasterParent = _idle
    recycle = _idle

    def setLayerColor(self, name, color):
        self.setTint(int(color))


class BlankDrawable(kit.Drawable):
    _path = "org.telegram.ui.Components.BlankDrawable"
    start = _idle
    stop = _idle

    def draw(self, canvas):
        pass


_WORDS = {}
for _part, _names in (
    ("title", "Text Title Name Header Label Link Message Phrase Caption Text1"),
    ("subtitle", "Text2 Subtitle SubText Subtext Status Detail Info Description About Text3 Date DetailText"),
    ("value", "Value Count Counter Price Size Time ValueText"),
    ("checked", "Check Checked Selected Selection"),
    ("icon", "Icon Image Drawable Avatar Sticker Emoji Animation Lottie Photo Thumb Res Resource"),
    ("hint", "Hint Placeholder"),
    ("color", "Color TextColor"),
    ("divider", "Divider NeedDivider")
):
    for _name in _names.split():
        _WORDS[_name] = _part


class AnyCell(TextCell):
    _path = "org.telegram.ui.Cells.AnyCell"

    def __init__(self, context=None, *args):
        super().__init__(context)

    def _picture(self, value):
        value = real(value)
        reference = _tg().media_reference(value) if value is not None and not isinstance(value, (str, int, float, kit.Drawable, art.Bitmap, dict)) else None
        self._set("icon", {"media": reference} if reference else ui.image_out(value))

    def _fill(self, part, value):
        if part == "title":
            if not isinstance(value, bool):
                self.setText(value)
        elif part == "value":
            if not isinstance(value, bool):
                self.setValue(value)
        elif part == "subtitle":
            if not isinstance(value, bool):
                self.setSubtitle(value)
        elif part == "checked":
            self.setChecked(bool(value))
        elif part == "icon":
            self._picture(value)
        elif part == "color":
            self.setTextColor(int(real(value, 0)))
        elif part == "hint":
            if not self._props.get("subtitle"):
                self.setSubtitle(value)
        elif part == "divider":
            self.setNeedDivider(value)

    def _spell(self, words, args):
        left = list(args)
        for word_ in re.split("And(?=[A-Z])", words):
            part = _WORDS.get(word_) or next((_WORDS[word_[at:]] for at in range(1, len(word_)) if word_[at].isupper() and word_[at:] in _WORDS), None)
            if part is None:
                continue
            if not left:
                break
            self._fill(part, left.pop(0))
        flags = [item for item in left if isinstance(item, bool)]
        if flags:
            self.setNeedDivider(flags[-1])
        return None

    def __getattr__(self, name):
        if len(name) > 3 and name.startswith("set") and name[3].isupper():
            words = name[3:]
            pieces = re.split("And(?=[A-Z])", words)
            if any(piece in _WORDS or any(piece[at].isupper() and piece[at:] in _WORDS for at in range(1, len(piece))) for piece in pieces):
                return lambda *args: self._spell(words, args)
        return super().__getattr__(name)

    def setData(self, *args):
        tg = _tg()
        texts, flags = [], []
        for item in args:
            if real(item) is None:
                continue
            if isinstance(item, bool):
                flags.append(item)
            elif isinstance(item, str) or implements(item, "describe") and hasattr(item, "spans"):
                texts.append(item)
            elif kind_of(item) in ("User", "Chat"):
                self._picture(item)
                texts.insert(0, tg.DialogObject.getName(item))
            elif isinstance(item, (kit.Drawable, art.Bitmap)) or hasattr(item, "name") and hasattr(item, "kind") or tg.media_reference(item):
                self._picture(item)
        if texts:
            self.setText(texts[0])
        if len(texts) > 1:
            self.setSubtitle(texts[1])
        if len(flags) > 1:
            self.setChecked(flags[0])
        if flags:
            self.setNeedDivider(flags[-1])

    bind = setData
    set = setData
    setObject = setData


class MarkCell(AnyCell):
    _path = "org.telegram.ui.Cells.MarkCell"

    def setChecked(self, value, *args):
        self._checked = bool(value)
        self._set("mark", self._checked)

    def isChecked(self):
        return self._checked

    def setTextAndCheck(self, text, checked, *args):
        self.setText(text)
        self.setChecked(checked)
        self._divider(args)

    def setTextAndValueAndCheck(self, text, value, checked, *args):
        self.setText(text)
        self.setSubtitle(value)
        self.setChecked(checked)
        self._divider(args)


class RadioColorCell(MarkCell):
    _path = "org.telegram.ui.Cells.RadioColorCell"
    setCheckColor = _idle

    def setTextAndValue(self, text, checked=False, *args):
        self.setText(text)
        self.setChecked(checked)

    def setTextAndText2AndValue(self, text, second, checked=False, *args):
        self.setText(text)
        self.setSubtitle(second)
        self.setChecked(checked)


class RadioButtonCell(MarkCell):
    _path = "org.telegram.ui.Cells.RadioButtonCell"

    def setTextAndValue(self, text, *args):
        self.setText(text)
        texts = [item for item in args if isinstance(item, str) or implements(item, "describe")]
        flags = [item for item in args if isinstance(item, bool)]
        if texts:
            self.setSubtitle(texts[0])
        if flags:
            self.setChecked(flags[-1])
            self.setNeedDivider(flags[0] if len(flags) > 1 else False)

    def setTextAndValueAndCheck(self, text, value, checked, *args):
        MarkCell.setTextAndValueAndCheck(self, text, value, checked, *args)


class TextRadioCell(MarkCell):
    _path = "org.telegram.ui.Cells.TextRadioCell"

    def setTextAndValueAndCheck(self, text, value, checked, *args):
        MarkCell.setTextAndValueAndCheck(self, text, value, checked, *args)


class LanguageCell(MarkCell):
    _path = "org.telegram.ui.Cells.LanguageCell"

    def setLanguage(self, value, text=None, divider=False):
        self._locale = value
        self.setText(real(text) or getattr(value, "name", "") or "")
        self.setSubtitle(getattr(value, "nameEnglish", "") or "")
        self.setNeedDivider(divider)

    def getCurrentLocale(self):
        return self.__dict__.get("_locale")

    def setValue(self, name, english=None, *args):
        self.setText(name)
        self.setSubtitle(english)

    def setLanguageSelected(self, value, *args):
        self.setChecked(value)


class CheckBoxCell(MarkCell):
    _path = "org.telegram.ui.Cells.TextCheckBoxCell"


class ColorCell(AnyCell):
    _path = "org.telegram.ui.Cells.TextColorCell"
    colors = ArrayList(art.signed(value) for value in (0xfff04444, 0xffff8e01, 0xffffce1f, 0xff79d660, 0xff40edf6, 0xff46beff, 0xffd274f9, 0xffff4f96, 0xffbbbbbb))
    colorsToSave = ArrayList(art.signed(value) for value in (0xffff0000, 0xffff8e01, 0xffffff00, 0xff00ff00, 0xff00ffff, 0xff0000ff, 0xffd300ff, 0xffff00ff, 0xffffffff))

    def setTextAndColor(self, text, color, divider=False):
        self.setText(text)
        self._set("icon", ui.image_out(_dot(int(color))) if color else None)
        self.setNeedDivider(divider)


def _dot(color):
    shape = plate(color, dp(12))
    shape.setSize(dp(24), dp(24))
    return shape


class LinkCell(AnyCell):
    _path = "org.telegram.ui.Cells.TextLinkCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._set("accent", True)


class BlockCell(TextView):
    _path = "org.telegram.ui.Cells.TextBlockCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setTextSize(1, 16)
        self.setPadding(dp(23), dp(8), dp(23), dp(8))


class AboutCell(LinearLayout):
    _path = "org.telegram.ui.Cells.AboutLinkCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self.setPadding(dp(23), dp(8), dp(23), dp(8))
        self.valueTextView = TextView(context)
        self.textView = TextView(context)
        for view, size, key in ((self.textView, 16, "windowBackgroundWhiteBlackText"), (self.valueTextView, 13, "windowBackgroundWhiteGrayText")):
            view.setTextSize(1, size)
            view.setTextColor(Theme.getColor(key))
            self.addView(view, LayoutHelper.createLinear(-1, -2))
        self.valueTextView.setVisibility(8)

    def _linked(self, text, parse):
        self.textView.setText(linked(text) if parse and not implements(text, "describe") else text)

    def setText(self, text, parse=False, *args):
        self._linked(text, parse)
        self.valueTextView.setVisibility(8)

    def setTextAndValue(self, text, value, parse=False, *args):
        self._linked(text, parse)
        self.valueTextView.setText(value)
        self.valueTextView.setVisibility(0 if label_of(value) else 8)

    def getText(self):
        return self.textView.getText()


def linked(text):
    text = str(text or "")
    out = droid.SpannableStringBuilder(text)
    for match in _LINK.finditer(text):
        out.setSpan(PlainLink(match.group(0) if "://" in match.group(0) else "https://" + match.group(0)), match.start(), match.end(), 33)
    return out if out.spans else text


class EmptyCell(FrameLayout):
    _path = "org.telegram.ui.Cells.EmptyCell"

    def __init__(self, context=None, height=8, *args):
        super().__init__(context)
        self.setHeight(real(height, 8))

    def setHeight(self, value):
        self._tall = int(value)
        self.setMinimumHeight(self._tall)

    def onMeasure(self, width, height):
        self.setMeasuredDimension(ui._spec_size(width), self._tall)


class LoadingCell(FrameLayout):
    _path = "org.telegram.ui.Cells.LoadingCell"

    def __init__(self, context=None, size=None, height=None, *args):
        super().__init__(context)
        side = int(real(size, 0)) or dp(30)
        self.addView(ProgressBar(context), LayoutParams(side, side, 17))
        self.setMinimumHeight(int(real(height, 0)) or dp(54))


class PersonCell(AnyCell):
    _path = "org.telegram.ui.Cells.UserCell"
    _person = None

    def _show(self, value, name=None, status=None):
        tg = _tg()
        value = real(value)
        if isinstance(value, int) and not isinstance(value, bool):
            value = tg.peer_of(value)
        self._person = value
        self.setText(real(name) or (tg.DialogObject.getName(value) if value is not None else ""))
        self.setSubtitle(real(status) if real(status) is not None else standing(value))
        self._set("icon", {"media": {"avatar": str(tg.dialog_id_of(value))}} if value is not None else None)

    def setData(self, value=None, *args):
        texts = []
        for item in args:
            if isinstance(item, (bool, int, float)) or len(texts) == 2:
                break
            if real(item) is None or isinstance(item, str) or implements(item, "describe") and hasattr(item, "spans"):
                texts.append(real(item))
        flags = [item for item in args if isinstance(item, bool)]
        self._show(value, *texts)
        self.setNeedDivider(flags[-1] if flags else False)

    setObject = setData

    def setUser(self, value, *args):
        flags = [item for item in args if isinstance(item, bool)]
        self._show(value)
        if flags:
            self._mark(flags[0])
        self.setNeedDivider(flags[-1] if len(flags) > 1 else False)

    setChat = setUser

    def _mark(self, value):
        self.setChecked(value)

    def getCurrentUser(self):
        return self._person

    getObject = getCurrentUser
    getUser = getCurrentUser
    getCurrentObject = getCurrentUser

    def getUserId(self):
        return _tg().dialog_id_of(self._person)

    getDialogId = getUserId

    def getName(self):
        return ui._Text(self._text)

    update = _idle
    setCustomName = SettingsCell.setText
    setStatusColors = _idle
    setAvatarPadding = _idle


class SecondPersonCell(PersonCell):
    _path = "org.telegram.ui.Cells.UserCell2"


def standing(value):
    if kind_of(value) == "User":
        if getattr(value, "bot", False):
            return word("Bot")
        return _tg().LocaleController.formatUserStatus(0, value)
    return ""


class PickedUserCell(PersonCell):
    _path = "org.telegram.ui.Cells.CheckBoxUserCell"

    def setChecked(self, value, *args):
        self._checked = bool(value)
        self._set("mark", self._checked)

    def getCheckBox(self):
        return None


class GroupUserCell(PickedUserCell):
    _path = "org.telegram.ui.Cells.GroupCreateUserCell"


class ManagedUserCell(PersonCell):
    _path = "org.telegram.ui.Cells.ManageChatUserCell"

    def setDelegate(self, value):
        self._on["delegate"] = real(value)

    setTitle = SettingsCell.setText


class ManagedTextCell(AnyCell):
    _path = "org.telegram.ui.Cells.ManageChatTextCell"

    def setText(self, text, value=None, icon=None, *args):
        super().setText(text)
        if isinstance(value, str) or implements(value, "describe"):
            self.setValue(value)
        if icon is not None and not isinstance(icon, bool):
            self._picture(icon)
        self._divider(args)


class AccountCell(PersonCell):
    _path = "org.telegram.ui.Cells.AccountSelectCell"

    def setAccount(self, account, *args):
        self._account = int(real(account, 0))
        self._show(_tg().user_of(_ayu.state["me"]))
        self.setSubtitle("")

    def getAccountNumber(self):
        return self.__dict__.get("_account", 0)


class DrawerUserCell(AccountCell):
    _path = "org.telegram.ui.Cells.DrawerUserCell"


class DrawerProfileCell(PersonCell):
    _path = "org.telegram.ui.Cells.DrawerProfileCell"

    def setUser(self, value, *args):
        self._show(value)
        name = _tg().UserObject.getPublicUsername(self._person)
        self.setSubtitle("@" + str(name) if name else "")


class DrawerActionCell(AnyCell):
    _path = "org.telegram.ui.Cells.DrawerActionCell"

    def setTextAndIcon(self, *args):
        values = list(args)
        if values and isinstance(values[0], int) and not hasattr(values[0], "kind"):
            self._android_id = int(values.pop(0))
        super().setTextAndIcon(*values)


class ProfileSearchCell(PersonCell):
    _path = "org.telegram.ui.Cells.ProfileSearchCell"
    useSeparator = False


class DialogCell(PersonCell):
    _path = "org.telegram.ui.Cells.DialogCell"
    useSeparator = False

    def __init__(self, *args):
        super().__init__(next((item for item in args if not isinstance(item, View)), None))
        self._told = None

    def setDialog(self, value, *args):
        tg = _tg()
        value = real(value)
        number = int(value) if isinstance(value, int) else tg.number(getattr(value, "id", 0) or 0)
        name = getattr(value, "name", None) if implements(value, "name") else None
        message = next((item for item in args if isinstance(item, tg.MessageObject)), None)
        if message is None and number:
            messages = getattr(value, "_messages", None)
            message = messages[0] if messages else None
        self._told = message
        self._show(number if number else None, name, label_of(getattr(message, "messageText", None)) or label_of(getattr(value, "message", "") if not isinstance(value, int) else "") or None)
        count = tg.number(getattr(value, "unread_count", 0) or 0) if not isinstance(value, int) else 0
        self.setValue(str(count) if count else "")

    def getMessage(self):
        return self._told


class ShareCell(LinearLayout):
    _path = "org.telegram.ui.Cells.ShareDialogCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self.setGravity(1)
        self.imageView = ImageView(context)
        self.imageView.setRoundRadius(dp(28))
        self.addView(self.imageView, LayoutHelper.createLinear(56, 56, 1, 0, 7, 0, 0))
        self.nameTextView = TextView(context)
        self.nameTextView.setTextSize(1, 12)
        self.nameTextView.setGravity(1)
        self.nameTextView.setMaxLines(2)
        self.addView(self.nameTextView, LayoutHelper.createLinear(-1, -2, 6, 6, 6, 0))
        self._person = 0
        self._checked = False

    def setDialog(self, value, checked=False, name=None, *args):
        tg = _tg()
        self._person = tg.dialog_id_of(value)
        self.imageView.setForUserOrChat(self._person)
        self.nameTextView.setText(real(name) or tg.DialogObject.getName(self._person))
        self.setChecked(bool(checked))

    def setChecked(self, value, *args):
        self._checked = bool(value)
        self.nameTextView.setTextColor(Theme.getColor("dialogTextBlue" if self._checked else "dialogTextBlack"))

    def getCurrentDialog(self):
        return self._person


class DocumentCell(AnyCell):
    _path = "org.telegram.ui.Cells.SharedDocumentCell"

    def setTextAndValueAndTypeAndThumb(self, text, value, kind=None, thumb=None, icon=None, divider=False, *args):
        self.setText(text)
        self.setSubtitle(value)
        self._picture(thumb if real(thumb) else icon)
        self.setNeedDivider(bool(divider))

    def setDocument(self, message, divider=False, *args):
        document = message.getDocument() if implements(message, "getDocument") else message
        self._document = message
        self.setText(message.getFileName() if implements(message, "getFileName") else phantom("org.telegram.messenger.FileLoader").getDocumentFileName(document))
        self.setSubtitle(phantom("org.telegram.messenger.AndroidUtilities").formatFileSize(_tg().number(getattr(document, "size", 0) or 0)))
        self._picture(message)
        self.setNeedDivider(divider)

    def getMessage(self):
        return self.__dict__.get("_document")


class ActionCell(FrameLayout):
    _path = "org.telegram.ui.Cells.ChatActionCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._label = TextView(context)
        self._label.setTextSize(1, 13)
        self._label.setTextColor(-1)
        self._label.setGravity(17)
        self._label.setTypeface(bold())
        self._label.setPadding(dp(10), dp(4), dp(10), dp(4))
        self._label.setBackground(plate(0x66000000, dp(14)))
        self.addView(self._label, LayoutHelper.createFrame(-2, -2, 17, 16, 6, 16, 6))
        self._told = None

    def setMessageObject(self, value, *args):
        self._told = value
        self._label.setText(getattr(value, "messageText", "") or "")

    def getMessageObject(self):
        return self._told

    def setCustomText(self, value):
        self._label.setText(value)

    def setCustomDate(self, value, *args):
        self._label.setText(_tg().LocaleController.formatDate(value))

    def setDelegate(self, *args):
        pass


class MessageCell(FrameLayout):
    _path = "org.telegram.ui.Cells.ChatMessageCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.isChat = False
        self._told = None
        self._delegate = None
        self._bubble = LinearLayout(context)
        self._bubble.setOrientation(1)
        self._bubble.setPadding(dp(11), dp(6), dp(11), dp(6))
        self._name = self._line(14, "windowBackgroundWhiteBlueText")
        self._name.setTypeface(bold())
        self._name.setSingleLine(True)
        self._picture = ImageView(context)
        self._picture.setScaleType("FIT_CENTER")
        self._picture.setRoundRadius(dp(10))
        self._words = self._line(16, "chat_messageTextIn")
        self._time = self._line(11, "windowBackgroundWhiteGrayText")
        self._time.setGravity(5)
        self._bubble.addView(self._name, LayoutHelper.createLinear(-2, -2))
        self._bubble.addView(self._picture, LayoutHelper.createLinear(220, 160, 0, 2, 0, 4))
        self._bubble.addView(self._words, LayoutHelper.createLinear(-2, -2))
        self._bubble.addView(self._time, LayoutHelper.createLinear(-2, -2, 5))
        self.addView(self._bubble, LayoutHelper.createFrame(-2, -2, 3, 8, 3, 56, 3))

    def _line(self, size, key):
        view = TextView(self._context)
        view.setTextSize(1, size)
        view.setTextColor(Theme.getColor(key))
        return view

    def setMessageObject(self, message, *args):
        tg = _tg()
        self._told = message
        owner = getattr(message, "messageOwner", None)
        outgoing = bool(message.isOut()) if implements(message, "isOut") else False
        self._bubble.setBackground(plate(Theme.getColor("chat_outBubble" if outgoing else "chat_inBubble"), dp(16)))
        params = LayoutHelper.createFrame(-2, -2, 5 if outgoing else 3, 56 if outgoing else 8, 3, 8 if outgoing else 56, 3)
        self._bubble.setLayoutParams(params)
        sender = tg.DialogObject.getName(message.getFromChatId()) if self.isChat and not outgoing and implements(message, "getFromChatId") else ""
        self._name.setText(sender or "")
        self._name.setVisibility(0 if sender else 8)
        media = tg.media_reference(getattr(message, "messageOwner", message)) if getattr(message, "type", 0) in (1, 3, 5, 8, 13, 15) else None
        self._picture._show({"media": media} if media else None)
        self._picture.setVisibility(0 if media else 8)
        text = str(getattr(owner, "message", "") or "") or ("" if media else label_of(getattr(message, "messageText", "")))
        self._words.setText(dressed(text, getattr(owner, "entities", None)))
        self._words.setVisibility(0 if text else 8)
        moment = tg.number(getattr(owner, "date", 0) or 0)
        self._time.setText(tg.LocaleController.getInstance().getFormatterDay().format(moment * 1000) if moment else "")

    def getMessageObject(self):
        return self._told

    def getCurrentMessagesGroup(self):
        return None

    def getPhotoImage(self):
        return self._picture

    def setDelegate(self, value):
        self._delegate = real(value)

    def getDelegate(self):
        return self._delegate

    setFullyDraw = _idle
    setCheckPressed = _idle
    setHighlighted = _idle
    setParentViewSize = _idle
    setVisiblePart = _idle
    setInvalidatesParent = _idle


class PreviewCell(LinearLayout):
    _path = "org.telegram.ui.Cells.ThemePreviewMessagesCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self.setPadding(0, dp(11), 0, dp(11))
        self.setBackgroundColor(Theme.getColor("windowBackgroundGray"))
        self._cells = []
        tg = _tg()
        now = _ayu.now()
        for text, outgoing in ((word("Appearance.PreviewIncomingText"), False), (word("Appearance.PreviewOutgoingText"), True)):
            cell = MessageCell(context)
            cell.setMessageObject(tg.MessageObject(0, tg.make("message", id=1, message=text, date=now, out=outgoing, peer_id=tg.make("peerUser", user_id=0))))
            self._cells.append(cell)
            self.addView(cell, LayoutHelper.createLinear(-1, -2))

    def getCells(self):
        return ArrayList(self._cells)


class StickerCell(FrameLayout):
    _path = "org.telegram.ui.Cells.StickerEmojiCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.imageView = ImageView(context)
        self.addView(self.imageView, LayoutHelper.createFrame(66, 66, 17))
        self.setMinimumHeight(dp(82))
        self._document = None
        self._parent_object = None

    def setSticker(self, value=None, parent=None, *args):
        self._document = value
        self._parent_object = parent
        self.imageView._show({"media": _tg().media_reference(value)} if _tg().media_reference(value) else None)

    def getSticker(self):
        return self._document

    def getParentObject(self):
        return self._parent_object

    def getImageView(self):
        return self.imageView

    def isDisabled(self):
        return False


class SetCell(AnyCell):
    _path = "org.telegram.ui.Cells.StickerSetCell"

    def setStickersSet(self, value, divider=False, *args):
        self._pack = value
        found = getattr(value, "set", value)
        self.setText(getattr(found, "title", "") or "")
        self.setSubtitle(str(_tg().number(getattr(found, "count", 0) or 0)))
        documents = getattr(value, "documents", None)
        self._picture(documents[0] if documents else None)
        self.setNeedDivider(divider)

    def getStickersSet(self):
        return self.__dict__.get("_pack")


class SessionCell(AnyCell):
    _path = "org.telegram.ui.Cells.SessionCell"

    def setSession(self, value, divider=False, *args):
        self.setText(" ".join(str(item) for item in (getattr(value, "app_name", "") or getattr(value, "domain", ""), getattr(value, "app_version", "")) if item))
        self.setSubtitle(", ".join(str(item) for item in (getattr(value, "device_model", ""), getattr(value, "platform", ""), getattr(value, "country", "")) if item))
        self.setNeedDivider(divider)


class FoundCell(AnyCell):
    _path = "org.telegram.ui.Cells.SettingsSearchCell"

    def setTextAndValueAndIcon(self, text, value, icon=None, divider=False, *args):
        self.setText(text)
        self.setSubtitle(" > ".join(str(item) for item in value) if isinstance(value, (list, tuple)) else value)
        self._picture(icon)
        self.setNeedDivider(bool(divider))


class FieldCell(FrameLayout):
    _path = "org.telegram.ui.Cells.EditTextCell"

    def __init__(self, context=None, hint="", multiline=False, focusable=False, limit=-1, *args):
        super().__init__(context)
        self.editText = EditText(context)
        self.editText.setTextSize(1, 17)
        self.editText.setTextColor(Theme.getColor("windowBackgroundWhiteBlackText"))
        self.editText.setHintTextColor(Theme.getColor("windowBackgroundWhiteHintText"))
        self.editText.setPadding(dp(21), dp(15), dp(21), dp(15))
        self.editText.setBackground(None)
        if isinstance(hint, str) or implements(hint, "describe"):
            self.editText.setHint(hint)
        self.editText.setSingleLine(multiline is not True)
        if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
            self.editText._set("maxLength", limit)
        self.editText.addTextChangedListener(self._typed)
        self.addView(self.editText, LayoutHelper.createFrame(-1, -2, 48))
        self._calmly = False

    def _typed(self, text):
        if not self._calmly:
            self.onTextChanged(self.editText.getText())
            for watcher in self._on.get("texts", ()):
                notify(watcher, "afterTextChanged", self.editText.getText())

    def onTextChanged(self, text):
        pass

    def getTextView(self):
        return self.editText

    def getText(self):
        return ui._Text(self.editText._text)

    def length(self):
        return len(self.editText._text)

    def validate(self):
        return True

    def setText(self, value, *args):
        self._calmly = True
        self.editText.setText(value)
        self._calmly = False
        if args and isinstance(args[-1], bool):
            self.setDivider(args[-1])

    def setTextAndHint(self, text, hint, divider=False, *args):
        self.setText(text)
        self.editText.setHint(hint)
        self.setDivider(divider)

    def setHint(self, value):
        self.editText.setHint(value)

    def addTextWatcher(self, value):
        self._on.setdefault("texts", []).append(value)

    def setDivider(self, value, *args):
        self._set("divider", bool(value))

    setNeedDivider = setDivider
    setShowLimitWhenEmpty = _idle
    setShowLimitOnFocus = _idle
    hideKeyboardOnEnter = _idle
    autofocus = _idle


class CollapseCell(AnyCell):
    _path = "org.telegram.ui.Cells.CollapseTextCell"

    def set(self, text, collapsed=False, *args):
        self.setText(text)
        self._set("accent", True)


class MentionCell(PersonCell):
    _path = "org.telegram.ui.Cells.MentionCell"

    def setUser(self, value, *args):
        self._show(value)
        name = _tg().UserObject.getPublicUsername(self._person)
        self.setSubtitle("@" + str(name) if name else "")

    def setBotCommand(self, command, text=None, user=None, *args):
        self.setText(command)
        self.setSubtitle(text)

    def setIsDarkTheme(self, *args):
        pass


class PlaceCell(AnyCell):
    _path = "org.telegram.ui.Cells.LocationCell"

    def setLocation(self, value, *args):
        flags = [item for item in args if isinstance(item, bool)]
        self.setText(getattr(value, "title", "") or "")
        self.setSubtitle(getattr(value, "address", "") or "")
        self._icon("location")
        self.setNeedDivider(flags[-1] if flags else False)


class LightCell(FrameLayout):
    _path = "org.telegram.ui.Cells.BrightnessControlCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.seekBarView = ui.SeekBarView(context)
        self.seekBarView.setDelegate(lambda stop, value: self.didChangedValue(value))
        self.addView(self.seekBarView, LayoutHelper.createFrame(-1, 44, 16, 18, 2, 18, 2))

    def didChangedValue(self, value):
        pass

    def setProgress(self, value):
        self.seekBarView.setProgress(float(value))


class PickCell(ImageView):
    _path = "org.telegram.ui.Cells.PhotoAttachPhotoCell"

    def setPhotoEntry(self, value, *args):
        self._entry = value
        path = getattr(value, "path", None)
        self._show(str(path) if path else None)

    def getPhotoEntry(self):
        return self.__dict__.get("_entry")

    def getImageView(self):
        return self


class BotHelpCell(LinearLayout):
    _path = "org.telegram.ui.Cells.BotHelpCell"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setPadding(dp(16), dp(12), dp(16), dp(12))
        self._label = TextView(context)
        self._label.setTextSize(1, 16)
        self.addView(self._label, LayoutHelper.createLinear(-1, -2))

    def setText(self, *args):
        text = next((item for item in reversed(args) if isinstance(item, str)), "")
        self._label.setText(linked(text))

    setDelegate = _idle


class MenuCell(AnyCell):
    _path = "org.telegram.ui.ActionBar.ActionBarMenuSubItem"

    def setText(self, text, *args):
        super().setText(text)

    def setTextAndIcon(self, text, icon=None, *args):
        self.setText(text)
        self._picture(next((item for item in (icon,) + args if real(item) is not None and not isinstance(item, bool)), None))

    def setSubtext(self, text, *args):
        self.setSubtitle(text)

    def setChecked(self, value, *args):
        self._checked = bool(value)
        self._set("mark", self._checked)

    def setIconColor(self, value):
        self._set("iconTint", int(value))

    setSelectorColor = _idle
    setItemHeight = _idle
    setMultiline = _idle
    setRightIcon = _idle
    updateSelectorBackground = _idle
    openSwipeBack = _idle


class PopupLayout(LinearLayout):
    _path = "org.telegram.ui.ActionBar.ActionBarPopupWindow.ActionBarPopupWindowLayout"
    FLAG_USE_SWIPEBACK = 1
    FLAG_SHOWN_FROM_BOTTOM = 2

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self.linearLayout = self

    def getItemsCount(self):
        return self.getChildCount()

    def getItemAt(self, index):
        return self.getChildAt(index)

    def getSwipeBack(self):
        return None

    removeInnerViews = LinearLayout.removeAllViews
    setDispatchKeyEventListener = _idle
    setShownFromBottom = _idle
    setAnimationEnabled = _idle
    setBackgroundDrawable = _idle
    setupRadialSelectors = _idle
    updateRadialSelectors = _idle
    setFitItems = _idle
    setTopMargin = _idle


class Popup(views.PopupWindow):
    _path = "org.telegram.ui.ActionBar.ActionBarPopupWindow"
    ActionBarPopupWindowLayout = PopupLayout


class SlideChooser(LinearLayout):
    _path = "org.telegram.ui.Components.SlideChooseView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self.setPadding(0, dp(11), 0, dp(4))
        self._row = LinearLayout(context)
        self.addView(self._row, LayoutHelper.createLinear(-1, -2, 22, 0, 22, 0))
        self._bar = SeekBar(context)
        self.addView(self._bar, LayoutHelper.createLinear(-1, 38, 16, 0, 16, 0))
        self._bar.setOnSeekBarChangeListener(self)
        self._options = []
        self._picked = 0
        self._least = -2147483648
        self._callback = None

    def setCallback(self, value):
        self._callback = real(value)

    def getSelectedIndex(self):
        return self._picked

    def setMinAllowedIndex(self, value):
        self._least = int(value)
        if self._picked < self._least:
            self.setSelectedIndex(self._least)

    def setSelectedIndex(self, value, *args):
        self._picked = max(0, min(len(self._options) - 1, int(value))) if self._options else 0
        self._paint_labels()
        self._bar._props["progress"] = None
        self._bar._progress = self._picked
        self._bar._set("progress", float(self._picked))

    def setOptions(self, selected, *args):
        values = []
        for item in args:
            values.extend(item if isinstance(item, (list, tuple)) else [item])
        self._options = [item for item in values if isinstance(item, str) or implements(item, "describe") and hasattr(item, "spans")]
        self._row.removeAllViews()
        count = len(self._options)
        for index, item in enumerate(self._options):
            view = TextView(self._context)
            view.setTextSize(1, 13)
            view.setSingleLine(True)
            view.setGravity(3 if index == 0 else 5 if index == count - 1 else 1)
            view.setText(item)
            view.setOnClickListener(lambda target, at=index: self._choose(at, True))
            self._row.addView(view, LayoutParams(0, -2, 0.5 if index in (0, count - 1) and count > 2 else 1.0))
        self._bar.setMax(max(1, count - 1))
        self.setSelectedIndex(selected)

    def _paint_labels(self):
        for index, view in enumerate(self._row._children):
            view.setTextColor(Theme.getColor("windowBackgroundWhiteBlueText" if index == self._picked else "windowBackgroundWhiteGrayText"))

    def _choose(self, index, final):
        index = max(self._least, index)
        if index != self._picked:
            self._picked = index
            self._paint_labels()
            _ayu.call_quiet("ui.haptic", "selection")
            notify(self._callback, "onOptionSelected", index)
        if final:
            self.setSelectedIndex(self._picked)
            if implements(self._callback, "onTouchEnd"):
                notify(self._callback, "onTouchEnd")

    def onProgressChanged(self, bar, value, own):
        if own:
            self._choose(int(value), False)

    def onStartTrackingTouch(self, bar):
        pass

    def onStopTrackingTouch(self, bar):
        self._choose(self._picked, True)

    setDashedFrom = _idle
    setNeedDivider = _idle


SlideChooser.Callback = provide("org.telegram.ui.Components.SlideChooseView.Callback")


class ColorPicker(LinearLayout):
    _path = "org.telegram.ui.Components.ColorPicker"

    def __init__(self, context=None, menu=False, delegate=None, *args):
        super().__init__(context)
        self._delegate = real(delegate)
        self._tones = [-1]
        self.setGravity(16)
        self.setPadding(dp(16), dp(10), dp(16), dp(10))
        self._well = views.ColorWell(context, -1, self._picked)
        self.addView(self._well, LayoutHelper.createLinear(44, 44, 16))
        self._field = EditText(context)
        self._field.setSingleLine(True)
        self._field.setTextSize(1, 17)
        self._field.setHint("RRGGBB")
        self._field.setTypeface(art.Typeface.MONOSPACE)
        self._field.addTextChangedListener(self._typed)
        self.addView(self._field, LayoutHelper.createLinear(-1, -2, 1.0, 16, 12, 0, 0, 0))
        self._quiet = False

    def _show(self):
        self._quiet = True
        self._well.setColor(self._tones[0])
        self._field.setText("%06X" % (self._tones[0] & 0xffffff))
        self._quiet = False

    def _tell(self, color):
        self._tones[0] = art.signed(color)
        notify(self._delegate, "setColor", self._tones[0], 0, True)

    def _picked(self, color):
        self._tell(int(color) | -0x1000000)
        self._show()

    def _typed(self, text):
        value = str(text).strip().lstrip("#")
        if not self._quiet and re.fullmatch("[0-9a-fA-F]{6}", value):
            self._well.setColor(art.signed(int(value, 16) | 0xff000000))
            self._tell(int(value, 16) | 0xff000000)

    def setColor(self, color, index=0, *args):
        index = int(real(index, 0))
        self._tones += [-1] * (index + 1 - len(self._tones))
        self._tones[index] = art.signed(int(color) & 0xffffffff)
        self._show()

    def getColor(self, index=0, *args):
        return self._tones[int(index)] if int(index) < len(self._tones) else 0

    setType = _idle
    setMinBrightness = _idle
    setMaxBrightness = _idle
    setHasChanges = _idle


ColorPicker.ColorPickerDelegate = provide("org.telegram.ui.Components.ColorPicker.ColorPickerDelegate")


class Hint(TextView):
    _path = "org.telegram.ui.Stories.recorder.HintView2"
    DIRECTION_LEFT = 0
    DIRECTION_TOP = 1
    DIRECTION_RIGHT = 2
    DIRECTION_BOTTOM = 3

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._pause = 3500
        self._gone = None
        self._turn = 0
        self.setTextSize(1, 14)
        self.setTextColor(-1)
        self.setPadding(dp(11), dp(7), dp(11), dp(7))
        self.setBackground(plate(0xe6202020, dp(10)))
        self.setVisibility(8)

    def __getattr__(self, name):
        if name.startswith(("set", "use", "allow", "hide", "bounds")) and not name.startswith("_"):
            return lambda *args: self
        return super().__getattr__(name)

    def setText(self, value, *args):
        super().setText(value)
        return self

    def setTextColor(self, value):
        super().setTextColor(value)
        return self

    def setTextSize(self, *args):
        super().setTextSize(1, args[-1])
        return self

    def setBgColor(self, value):
        self.setBackground(plate(int(value), dp(10)))
        return self

    def setDuration(self, value):
        self._pause = int(value)
        return self

    setShowingDuration = setDuration

    def setOnHiddenListener(self, value):
        self._gone = value
        return self

    def shown(self):
        return self.getVisibility() == 0

    def show(self, *args):
        self.setVisibility(0)
        self._turn += 1
        if self._pause > 0:
            _ayu.later(self._away, self._pause, self._turn)
        return self

    def showForView(self, *args):
        self.show()
        return True

    showForMessageCell = showForView

    def _away(self, turn):
        if turn == self._turn and self.shown():
            self.hide()

    def hide(self, *args):
        self.setVisibility(8)
        run_callable(self._gone)


class Undo(FrameLayout):
    _path = "org.telegram.ui.Components.UndoView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setVisibility(8)

    def showWithAction(self, *args):
        texts = [item for item in args if isinstance(item, str) or implements(item, "describe") and hasattr(item, "spans")]
        actions = [item for item in args if real(item) is not None and not isinstance(item, (int, str, list)) and not hasattr(item, "spans")]
        done = actions[0] if actions else None
        cancel = actions[1] if len(actions) > 1 else None
        ui.show_bulletin(texts[0] if texts else "", texts[1] if len(texts) > 1 else "", None, word("Undo") if cancel is not None else None, cancel, 5000 if cancel is not None else 0, done)

    def hide(self, *args):
        pass


class Flicker(FrameLayout):
    _path = "org.telegram.ui.Components.FlickerLoadingView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.addView(ProgressBar(context), LayoutHelper.createFrame(28, 28, 17))
        self.setMinimumHeight(dp(56))

    setViewType = _idle
    setIsSingleCell = _idle
    setColors = _idle
    showDate = _idle


class EmptyView(LinearLayout):
    _path = "org.telegram.ui.Components.StickerEmptyView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._props["vertical"] = True
        self.setGravity(17)
        self.stickerView = ImageView(context)
        self.stickerView.setImageDrawable(phantom("org.telegram.messenger.R.drawable").msg_search)
        self.stickerView.setColorFilter(Theme.getColor("windowBackgroundWhiteGrayText"))
        self.addView(self.stickerView, LayoutHelper.createLinear(64, 64, 1))
        self.title = self._line(18, "windowBackgroundWhiteBlackText")
        self.title.setTypeface(bold())
        self.subtitle = self._line(14, "windowBackgroundWhiteGrayText")
        self._bar = ProgressBar(context)
        self.addView(self._bar, LayoutHelper.createLinear(28, 28, 1, 0, 12, 0, 0))
        self._bar.setVisibility(8)

    def _line(self, size, key):
        view = TextView(self._context)
        view.setTextSize(1, size)
        view.setTextColor(Theme.getColor(key))
        view.setGravity(17)
        self.addView(view, LayoutHelper.createLinear(-2, -2, 1, 24, 10, 24, 0))
        return view

    def showProgress(self, value, *args):
        for view in (self.stickerView, self.title, self.subtitle):
            view.setVisibility(8 if value else 0)
        self._bar.setVisibility(0 if value else 8)

    setKeyboardHeight = _idle
    setAnimateLayoutChange = _idle
    setPreventMoving = _idle
    setStickerType = _idle


class EmptyText(FrameLayout):
    _path = "org.telegram.ui.Components.EmptyTextProgressView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._label = TextView(context)
        self._label.setTextSize(1, 20)
        self._label.setTextColor(Theme.getColor("windowBackgroundWhiteGrayText"))
        self._label.setGravity(1)
        self._bar = ProgressBar(context)
        self.addView(self._bar, LayoutHelper.createFrame(28, 28, 17))
        self.addView(self._label, LayoutHelper.createFrame(-1, -2, 17, 20, 0, 20, 0))
        self._bar.setVisibility(8)

    def setText(self, value):
        self._label.setText(value)

    def setTextColor(self, value):
        self._label.setTextColor(value)

    def setTextSize(self, value):
        self._label.setTextSize(1, value)

    def showProgress(self):
        self._bar.setVisibility(0)
        self._label.setVisibility(8)

    def showTextView(self):
        self._bar.setVisibility(8)
        self._label.setVisibility(0)

    setShowAtCenter = _idle
    setTopImage = _idle
    setProgressBarColor = _idle


class NumberText(TextView):
    _path = "org.telegram.ui.Components.NumberTextView"

    def setNumber(self, value, *args):
        self.setText(str(int(value)))

    def setTextSize(self, *args):
        super().setTextSize(1, args[-1])

    setCenterAlign = _idle
    setAddNumber = _idle
    setOnTextWidthProgressChangedListener = _idle


class MovingText(TextView):
    _path = "org.telegram.ui.Components.AnimatedTextView"
    AnimatedTextDrawable = StyleDrawable
    adaptWidth = True

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setSingleLine(True)

    def setText(self, value, *args):
        super().setText(value)

    def setTextSize(self, *args):
        super().setTextSize(0, args[-1])

    def isAnimating(self):
        return False

    def width(self):
        return self.getMeasuredWidth()

    def getDrawable(self):
        found = StyleDrawable()
        found.setText(self.getText())
        found.setTextSize(self.getTextSize())
        found.setTextColor(self.getCurrentTextColor())
        found.setTypeface(self.getTypeface())
        return found

    setAnimationProperties = _idle
    setScaleProperty = _idle
    setAllowCancel = _idle
    setIgnoreRTL = _idle
    setSizeableText = _idle
    setEllipsizeByGradient = _idle
    cancelAnimation = _idle
    setOnWidthUpdatedListener = _idle


class CounterView(TextView):
    _path = "org.telegram.ui.Components.CounterView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._keys = ("chats_unreadCounterText", "featuredStickers_addButton")
        self.setTextSize(1, 13)
        self.setTypeface(bold())
        self.setGravity(17)
        self.setMinimumWidth(dp(22))
        self.setMinimumHeight(dp(22))
        self.setPadding(dp(6), dp(2), dp(6), dp(2))
        self._look()
        self.setVisibility(8)

    def _look(self):
        self.setTextColor(-1)
        self.setBackground(plate(Theme.getColor(self._keys[1]), dp(11)))

    def setColors(self, text, back, *args):
        self._keys = (text, back)
        self._look()

    def setCount(self, value, *args):
        self.setText(str(int(value)))
        self.setVisibility(0 if int(value) else 8)

    setReverse = _idle


class SearchField(FrameLayout):
    _path = "org.telegram.ui.Components.SearchField"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.searchEditText = EditText(context)
        self.searchEditText.setSingleLine(True)
        self.searchEditText.setTextSize(1, 16)
        self.searchEditText.setHint(word("Search"))
        self.searchEditText.setImeOptions(3)
        self.searchEditText.setPadding(dp(14), dp(8), dp(14), dp(8))
        self.searchEditText.setBackground(plate(Theme.getColor("dialogBackgroundGray"), dp(18)))
        self.searchEditText.addTextChangedListener(lambda text: self.onTextChange(str(text)))
        self.addView(self.searchEditText, LayoutHelper.createFrame(-1, 36, 16, 14, 8, 14, 8))

    def onTextChange(self, text):
        pass

    def setHint(self, value):
        self.searchEditText.setHint(value)

    def getSearchBackground(self):
        return self.searchEditText

    def setText(self, value):
        self.searchEditText.setText(value)

    def getText(self):
        return ui._Text(self.searchEditText._text)

    def hideKeyboard(self):
        self.searchEditText.clearFocus()


class FloatingButton(FrameLayout):
    _path = "org.telegram.ui.Components.FragmentFloatingButton"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.imageView = ImageView(context)
        self.imageView.setScaleType("CENTER")
        self.imageView.setColorFilter(-1)
        self.addView(self.imageView, LayoutHelper.createFrame(-1, -1))
        self.setBackground(plate(Theme.getColor("chats_actionBackground"), dp(28)))
        self.setElevation(dp(4))

    @staticmethod
    def createDefaultLayoutParams(*args):
        return LayoutHelper.createFrame(56, 56, 85, 0, 0, 16, 16)

    def setImageResource(self, value):
        self.imageView.setImageResource(value)

    def setImageDrawable(self, value):
        self.imageView.setImageDrawable(value)

    def setAnimation(self, value, *args):
        self.imageView.setAnimation(value)

    def getImageView(self):
        return self.imageView

    updateColors = _idle
    setAnimatedVisibility = lambda self, value, *args: self.setVisibility(0 if value else 8)


class AvatarsRow(LinearLayout):
    _path = "org.telegram.ui.Components.AvatarsImageView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.setGravity(16)
        self._people = {}
        self._side = dp(24)

    def setSize(self, value):
        self._side = int(value)
        self.commitTransition()

    def setObject(self, index, account=None, value=None, *args):
        self._people[int(index)] = real(value)

    def setCount(self, value):
        self._people = {index: item for index, item in self._people.items() if index < int(value)}
        self.commitTransition()

    def commitTransition(self, *args):
        self.removeAllViews()
        for order, index in enumerate(sorted(index for index, item in self._people.items() if item is not None)):
            view = ImageView(self._context)
            view.setRoundRadius(self._side // 2)
            view.setForUserOrChat(self._people[index])
            params = LayoutParams(self._side, self._side)
            params.leftMargin = -self._side // 3 if order else 0
            self.addView(view, params)

    reset = lambda self: (self._people.clear(), self.commitTransition()) and None
    setStyle = _idle
    setCentered = _idle
    setAvatarsTextSize = _idle
    setDelegate = _idle
    updateAfterTransitionEnd = _idle


class ChatHead(PersonCell):
    _path = "org.telegram.ui.Components.ChatAvatarContainer"

    def setUserAvatar(self, value, *args):
        self._set("icon", {"media": {"avatar": str(_tg().dialog_id_of(value))}})

    setChatAvatar = setUserAvatar
    setTitle = SettingsCell.setText

    def getAvatarImageView(self):
        return self.imageView

    getTitleTextView = SettingsCell.getTextView


class OutlineBox(FrameLayout):
    _path = "org.telegram.ui.Components.OutlineTextContainerView"

    def __init__(self, context=None, *args):
        super().__init__(context)
        self._edge()
        self._title = TextView(context)
        self._title.setTextSize(1, 12)
        self._title.setTextColor(Theme.getColor("windowBackgroundWhiteGrayText"))
        super().addView(self._title, LayoutHelper.createFrame(-2, -2, 51, 14, 6, 14, 0))
        self.setPadding(0, 0, 0, 0)

    def _edge(self, key="windowBackgroundWhiteInputField", width=1.0):
        self.setBackground(plate(0, dp(6), Theme.getColor(key), max(1, dp(width))))

    def setText(self, value):
        self._title.setText(value)

    def attachEditText(self, value):
        self._field = value

    def getAttachedEditText(self):
        return self.__dict__.get("_field")

    def animateSelection(self, value, *args):
        chosen = bool(value) and value != 0.0
        self._edge("windowBackgroundWhiteInputFieldActivated" if not chosen else "featuredStickers_addButton", 1.0 if not chosen else 1.6)

    setSelection = animateSelection

    def animateError(self, value, *args):
        self._edge("text_RedRegular" if value else "windowBackgroundWhiteInputField", 1.6 if value else 1.0)

    setForceUseCenter = _idle
    updateColor = _idle


class LinksText(TextView):
    _path = "org.telegram.ui.Components.LinkSpanDrawable.LinksTextView"

    def setOnLinkPressListener(self, value):
        self._on["link"] = real(value)

    def setOnLinkLongPressListener(self, value):
        self._on["linkLong"] = real(value)

    def _event(self, name, data):
        if name == "span" and self._on.get("link") is not None:
            span = ui._spans.get(int(data.get("span") or 0))
            if span is not None:
                notify(self._on["link"], "run", span)
            return
        super()._event(name, data)

    setDisablePaddingsOffset = _idle
    setDisablePaddingsOffsetX = _idle
    setDisablePaddingsOffsetY = _idle


class Bouncer(JavaObject):
    _path = "org.telegram.ui.Components.ButtonBounce"

    def __init__(self, view=None, *args):
        self._down = False

    def setPressed(self, value):
        self._down = bool(value)

    def isPressed(self):
        return self._down

    def getScale(self, value=0.0, *args):
        return 1.0 - float(value) if self._down else 1.0

    setView = _idle

    def setReleaseDelay(self, value):
        return self


class Shrink(JavaObject):
    _path = "org.telegram.ui.Components.ScaleStateListAnimator"

    @staticmethod
    def apply(view=None, *args):
        pass

    reset = apply


class PagesAdapter(JavaObject):
    _path = "org.telegram.ui.Components.ViewPagerFixed.Adapter"

    def getItemCount(self):
        return 0

    def createView(self, kind):
        return None

    def bindView(self, view, position, kind):
        pass

    def getItemViewType(self, position):
        return 0

    def getItemId(self, position):
        return int(position)

    def getItemTitle(self, position):
        return ""


class PagesTabs(views.TabStrip):
    _path = "org.telegram.ui.Components.ViewPagerFixed.TabsView"

    def addTab(self, key, text, *args):
        self._add(int(key), text)

    def selectTab(self, key, *args):
        self._select(int(key))


class Pages(views.ViewPager):
    _path = "org.telegram.ui.Components.ViewPagerFixed"
    Adapter = PagesAdapter
    TabsView = PagesTabs

    def __init__(self, context=None, *args):
        super().__init__(context)
        self.tabsView = None

    def setAdapter(self, adapter):
        self._adapter = real(adapter)
        if self._adapter is not None:
            self._adapter.__dict__["_list"] = self
        self.rebuild()

    def rebuild(self):
        adapter = self._adapter
        self.removeAllViews()
        if adapter is None:
            return
        for position in range(max(0, min(100, int(_ayu.guard(adapter.getItemCount) or 0)))):
            kind = _ayu.guard(adapter.getItemViewType, position) or 0
            view = _ayu.guard(adapter.createView, kind)
            if isinstance(view, View):
                _ayu.guard(adapter.bindView, view, position, kind)
                self.addView(view, LayoutParams(-1, -1))
        self._page = min(self._page, max(0, len(self._children) - 1))
        self.fillTabs()

    def createTabsView(self, *args):
        self.tabsView = PagesTabs(self._context)
        self.tabsView.setDelegate(_Turner(self))
        self.fillTabs()
        return self.tabsView

    def fillTabs(self, *args):
        if self.tabsView is None or self._adapter is None:
            return
        self.tabsView.removeTabs()
        for position in range(len(self._children)):
            self.tabsView.addTab(position, _ayu.guard(self._adapter.getItemTitle, position))
        self.tabsView._select(self._page)

    updateTabs = fillTabs

    def setPosition(self, value):
        self._go(value, False)

    def scrollToPosition(self, value, *args):
        self._go(value)
        return True

    def getCurrentPosition(self):
        return self._page

    def getCurrentView(self):
        return self.getChildAt(self._page)

    def onItemSelected(self, *args):
        pass

    def onTabPageSelected(self, position):
        pass

    def _paged(self, value):
        super()._paged(value)
        if self.tabsView is not None:
            self.tabsView._select(value)
        self.onTabPageSelected(value)

    onTabAnimationUpdate = _idle
    onTabScrollEnd = _idle
    onStartTracking = _idle


class _Turner(JavaObject):
    def __init__(self, pages):
        self._pages = pages

    def onPageSelected(self, key, forward):
        self._pages._go(key)

    def onSamePageSelected(self):
        pass


class FilterTabs(views.TabStrip):
    _path = "org.telegram.ui.Components.FilterTabsView"

    def addTab(self, key, *args):
        self._add(int(key), next((item for item in args if isinstance(item, str) or implements(item, "describe")), ""))

    def selectFirstTab(self):
        if self._entries:
            self._tapped(self._entries[0][0])

    setIsEditing = _idle
    checkTabsCounter = _idle
    notifyTabCounterChanged = _idle


class Wheel(views.NumberPicker):
    _path = "org.telegram.ui.Components.NumberPicker"

    def __init__(self, context=None, *args):
        super().__init__(context)
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        if numbers:
            self._props["textSize"] = numbers[0]

    setItemCount = _idle
    setDrawDividers = _idle
    setTextOffset = _idle
    setAllItemsCount = _idle
    setSelectorColor = _idle
    finishScroll = _idle


class ShareSheet(BottomSheet):
    _path = "org.telegram.ui.Components.ShareAlert"

    def __init__(self, context=None, *args):
        super().__init__(context)
        tg = _tg()
        messages = next((item for item in args if isinstance(item, (list, tuple))), None) or [item for item in args if isinstance(item, tg.MessageObject)]
        texts = [item for item in args if isinstance(item, str) and item]
        links = [item for item in texts if "://" in item]
        if messages and not texts:
            texts = [str(getattr(messages[0].messageOwner, "message", "") or "")]
        self._link = links[0] if links else ""
        self._words = next((item for item in texts if item != self._link), "")

    @staticmethod
    def createShareAlert(context=None, message=None, text=None, *args):
        return ShareSheet(context, *([message] if message is not None else []), *([text] if text is not None else []), *args)

    def show(self, *args):
        from urllib.parse import quote
        if self._link:
            _ayu.call_quiet("chat.openURL", "tg://msg_url?url=" + quote(self._link, safe="") + ("&text=" + quote(self._words, safe="") if self._words else ""))
        elif self._words:
            _ayu.call_quiet("chat.openURL", "tg://msg?text=" + quote(self._words, safe=""))
        else:
            _ayu.unsupported("org.telegram.ui.Components.ShareAlert.show")
        return self


class PackSheet(BottomSheet):
    _path = "org.telegram.ui.Components.StickersAlert"
    _route = "addstickers"

    def __init__(self, context=None, *args):
        super().__init__(context)
        found = []
        for item in args:
            found.extend(item if isinstance(item, (list, tuple)) else [item])
        self._name = next((str(getattr(item, "short_name", "") or getattr(getattr(item, "set", None), "short_name", "") or "") for item in found if real(item) is not None and not isinstance(item, (str, int)) and (getattr(item, "short_name", None) or getattr(getattr(item, "set", None), "short_name", None))), "")

    def show(self, *args):
        if self._name:
            _ayu.call_quiet("chat.openURL", "tg://" + self._route + "?set=" + self._name)
        else:
            _ayu.unsupported(type(self)._path + ".show")
        return self


class EmojiSheet(PackSheet):
    _path = "org.telegram.ui.Components.EmojiPacksAlert"
    _route = "addemoji"


class PhotoViewer(JavaObject):
    _path = "org.telegram.ui.PhotoViewer"
    _shared = None

    @staticmethod
    def getInstance(*args):
        if PhotoViewer._shared is None:
            PhotoViewer._shared = PhotoViewer()
        return PhotoViewer._shared

    @staticmethod
    def hasInstance():
        return True

    @staticmethod
    def isShowingImage(*args):
        return False

    isPlayingMessage = isShowingImage

    def isVisible(self):
        return False

    def openPhoto(self, value=None, *args):
        tg = _tg()
        if isinstance(value, (list, tuple)) and value:
            index = next((item for item in args if isinstance(item, int) and not isinstance(item, bool)), 0)
            value = value[min(len(value) - 1, max(0, index))]
        if isinstance(value, tg.MessageObject) and value.getId() and value.getDialogId():
            _ayu.call_quiet("chat.openMessage", str(value.getDialogId()), value.getId())
            return True
        view = ImageView(None)
        view.setAdjustViewBounds(True)
        view.setImage(value)
        if not view._props.get("image"):
            return False
        Dialog(None).set_view(view).show()
        return True

    openPhotoForSelect = openPhoto

    setParentActivity = _idle
    setParentAlert = _idle
    closePhoto = _idle
    destroyPhotoViewer = _idle


class PhotoSource(JavaObject):
    _path = "org.telegram.ui.PhotoViewer.EmptyPhotoViewerProvider"

    def getPlaceForPhoto(self, *args):
        return None

    getThumbForPhoto = getPlaceForPhoto
    willSwitchFromPhoto = _idle
    willHidePhotoViewer = _idle

    def cancelButtonPressed(self):
        return True


PhotoViewer.EmptyPhotoViewerProvider = PhotoSource
PhotoViewer.PhotoViewerProvider = PhotoSource


class ArticleViewer(JavaObject):
    _path = "org.telegram.ui.ArticleViewer"
    _shared = None

    @staticmethod
    def getInstance(*args):
        if ArticleViewer._shared is None:
            ArticleViewer._shared = ArticleViewer()
        return ArticleViewer._shared

    @staticmethod
    def hasInstance():
        return True

    def isVisible(self):
        return False

    def open(self, value=None, *args):
        media = getattr(getattr(value, "messageOwner", None), "media", None)
        page = getattr(media, "webpage", None) if media is not None else value
        link = value if isinstance(value, str) else getattr(page, "url", None)
        if not link:
            return False
        _ayu.call_quiet("chat.openURL", str(link))
        return True

    setParentActivity = _idle
    close = _idle


class TranslateSheet(BottomSheet):
    _path = "org.telegram.ui.Components.TranslateAlert2"

    def __init__(self, context=None, *args):
        super().__init__(context)
        texts = [item for item in args if isinstance(item, str) or implements(item, "describe") and hasattr(item, "spans")]
        self._codes = [str(item) for item in texts if re.fullmatch("[a-z]{2,3}(-[A-Za-z]+)?", str(item))]
        self._source = next((str(item) for item in texts if str(item) not in self._codes), "")

    @staticmethod
    def showAlert(context=None, *args):
        return TranslateSheet(context, *args).show()

    def show(self, *args):
        helper = phantom("com.exteragram.messenger.utils.text.TranslatorUtils")

        def done(text):
            Dialog(None).set_message(str(text)).set_positive_button(word("OK"), None).show()
        if self._source:
            helper.translate(self._source, *(self._codes[-1:]), done)
        return self


class PopupUtils(JavaObject):
    _path = "com.exteragram.messenger.utils.ui.PopupUtils"

    @staticmethod
    def showDialog(items, title=None, selected=-1, context=None, listener=None, *args):
        chosen = next((item for item in (listener,) + args if real(item) is not None and not isinstance(item, (int, str))), None)
        return views.choose(label_of(title), [str(item) for item in items or []], int(real(selected, -1)), lambda index: notify(chosen, "onClick", index))

    @staticmethod
    def showPopup(items, title=None, selected=-1, *args):
        chosen = next((item for item in reversed(args) if real(item) is not None and not isinstance(item, (int, float, str, View))), None)
        return views.choose(label_of(title), [str(item) for item in items or []], int(real(selected, -1)), lambda index: notify(chosen, "onClick", index))


_CLASSES = (PlainLink, ReplacedLink, BrowserLink, CommandLink, MentionLink, CodeLink, StyleRun, StyledSpan, FaceSpan, ThemedSpan, EmojiDrawable, SwapDrawable, EmojiSpan, StyleDrawable, DrawnText, AvatarDrawable, SpinDrawable, FlowDrawable, LottieDrawable, RadioColorCell, RadioButtonCell, TextRadioCell, LanguageCell, CheckBoxCell, ColorCell, LinkCell, BlockCell, AboutCell, EmptyCell, LoadingCell, PersonCell, SecondPersonCell, PickedUserCell, GroupUserCell, ManagedUserCell, ManagedTextCell, AccountCell, DrawerUserCell, DrawerProfileCell, DrawerActionCell, ProfileSearchCell, DialogCell, ShareCell, DocumentCell, ActionCell, MessageCell, PreviewCell, StickerCell, SetCell, SessionCell, FoundCell, FieldCell, CollapseCell, MentionCell, PlaceCell, LightCell, PickCell, BotHelpCell, MenuCell, PopupLayout, Popup, SlideChooser, ColorPicker, Hint, Undo, Flicker, EmptyView, EmptyText, NumberText, MovingText, CounterView, SearchField, FloatingButton, AvatarsRow, ChatHead, OutlineBox, LinksText, Bouncer, Shrink, PagesAdapter, PagesTabs, Pages, FilterTabs, Wheel, ShareSheet, PackSheet, EmojiSheet, PhotoViewer, PhotoSource, ArticleViewer, TranslateSheet, PopupUtils)
for _class in _CLASSES:
    register({_class._path: _class})
register({
    "org.telegram.ui.Cells.TextCheckCell2": CheckCell,
    "org.telegram.ui.Cells.TextInfoCell": InfoCell,
    "org.telegram.ui.Cells.CreationTextCell": AnyCell,
    "org.telegram.ui.Cells.InviteTextCell": AnyCell,
    "org.telegram.ui.Cells.SharedMediaSectionCell": HeaderCell,
    "org.telegram.ui.Cells.StickerSetNameCell": HeaderCell,
    "org.telegram.ui.Cells.StickerCell": StickerCell,
    "org.telegram.ui.Cells.EditTextSettingsCell": FieldCell,
    "org.telegram.ui.Cells.PollEditTextCell": FieldCell,
    "org.telegram.ui.Cells.InviteUserCell": PickedUserCell,
    "org.telegram.ui.Cells.GroupCallUserCell": PersonCell,
    "org.telegram.ui.Cells.HintDialogCell": ShareCell,
    "org.telegram.ui.Cells.ProportionalLinearLayout": LinearLayout,
    "org.telegram.ui.Components.EditTextCell": FieldCell,
    "org.telegram.ui.Components.HintView": Hint,
    "org.telegram.ui.Components.HintView2": Hint,
    "org.telegram.ui.Components.ContextProgressView": ProgressBar,
    "org.telegram.ui.Components.QuoteSpan": droid.QuoteSpan,
    "org.telegram.ui.Components.LinkSpanDrawable.LinksSimpleTextView": LinksText,
    "org.telegram.ui.Components.TranslateAlert": TranslateSheet,
    "org.telegram.ui.Components.LoadingDrawable": BlankDrawable
})

_ROOMS = ("org.telegram.ui.", "android.widget.", "android.view.", "androidx.", "com.google.android.material.", "com.exteragram.messenger.")
_PACKAGES = {"org.telegram.ui." + name for name in ("ActionBar", "Adapters", "Business", "Cells", "Charts", "Charts.view_data", "Components", "Components.Crop", "Components.Forum", "Components.Paint", "Components.Paint.Views", "Components.Premium", "Components.Premium.boosts", "Components.Premium.boosts.cells", "Components.Reactions", "Components.blur3", "Components.chat", "Components.inset", "Components.poll", "Components.quickforward", "Components.spoilers", "Components.voip", "Delegates", "Gifts", "Stars", "Storage", "Stories", "Stories.recorder", "TON", "bots", "iv", "web")}
_NEVER = re.compile(r"(Alert|Sheet|Dialog|Activity|Fragment|Listener|Delegate|Callbacks?|Provider|Controller|Helper|Utils|Factory|Builder|Params|Adapter|Holder|Manager|Animator|Animation|Type|Style|State|Info|Config|Options|Spec|Policy|Span|Compat|Behavior|Transformation)$")
_SHAPES = (
    (r"Cell$", AnyCell),
    (r"EditText\w*$", EditText),
    (r"(TextView|Label|TextViewEmojis|TextViewSwitcher)$", TextView),
    (r"(ImageView|ImageButton)$", ImageView),
    (r"RadioButton$", RadioButton),
    (r"CheckBox\w*$", CheckBox),
    (r"Switch$", Switch),
    (r"ButtonsLayout$", LinearLayout),
    (r"Button(View)?$", Button),
    (r"(Progress(Bar|View|Indicator)|LoadingView)$", ProgressBar),
    (r"(SeekBar(View)?|Slider(View)?)$", SeekBar),
    (r"HorizontalScrollView$", HorizontalScrollView),
    (r"ScrollView$", ScrollView),
    (r"(RecyclerView|ListView|GridView|RecyclerListView)$", ListView),
    (r"LinearLayout$", LinearLayout),
    (r"RelativeLayout$", RelativeLayout),
    (r"Divider(View)?$", View),
    (r"Drawable$", BlankDrawable),
    (r"(Layout|View|Container|Strip|Panel|Bar|Header|Footer|Page|Overlay|Frame|Placeholder|Preview)$", FrameLayout)
)


def guess(path):
    if not path.startswith(_ROOMS) or path in _PACKAGES or "." not in path:
        return None
    package, name = path.rsplit(".", 1)
    if not name[:1].isupper() or _NEVER.search(name):
        return None
    if package.rsplit(".", 1)[-1][:1].isupper() and package not in _PACKAGES and not name.endswith(("Cell", "View", "Layout", "Drawable")):
        return None
    base = next((base for shape, base in _SHAPES if re.search(shape, name)), None)
    if base is None:
        return None
    _ayu.log("debug", path + " is shown as a plain " + base._path.rsplit(".", 1)[-1])
    return _ayu_java.JavaMeta(name, (base,), {"_path": path})
