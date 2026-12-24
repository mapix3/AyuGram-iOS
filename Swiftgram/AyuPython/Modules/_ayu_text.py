import copy
import html
import html.parser
import re

import _ayu_android as droid
import _ayu_graphics as art
from _ayu_java import ArrayList, JavaClass, JavaObject, is_phantom, notify, phantom, provide, real, register

Builder = droid.SpannableStringBuilder
EXCLUSIVE = 33


def _flag(self, span):
    return self.__dict__.setdefault("_flags", {}).get(id(span), EXCLUSIVE)


def _moved(offset, start, end, count, point):
    if offset < start or offset == start and not (point and start == end):
        return offset
    if offset > end or offset == end and (end > start or point):
        return offset + count - (end - start)
    if start == end:
        return offset
    return start + count if point else start


def _edit(self, start, end, text, first=None, last=None):
    start, end = max(0, int(start)), max(0, int(end))
    whole = "" if text is None else str(text)
    first, last = 0 if first is None else int(first), len(whole) if last is None else int(last)
    piece = whole[first:last]
    count, removed = len(piece), end > start
    kept = []
    for span, begin, stop in self.spans:
        flags = _flag(self, span)
        if removed and flags & 51 == EXCLUSIVE and begin >= start and stop <= end and (not count or begin > start or stop < end):
            self._flags.pop(id(span), None)
            continue
        kept.append([span, _moved(begin, start, end, count, flags >> 4 & 15 == 2), _moved(stop, start, end, count, flags & 15 == 2)])
    self.text = self.text[:start] + piece + self.text[end:]
    if isinstance(text, Builder):
        known = {id(item[0]) for item in kept}
        for span, begin, stop in list(text.spans):
            if begin < last and stop > first and id(span) not in known:
                kept.append([span, max(begin, first) - first + start, min(stop, last) - first + start])
                self.__dict__.setdefault("_flags", {})[id(span)] = _flag(text, span)
    self.spans = kept
    return self


def _append(self, text="", span=None, *args):
    size = len(self.text)
    if isinstance(span, int) and not isinstance(span, bool) and args and isinstance(args[0], int):
        return self.replace(size, size, text, span, args[0])
    self.replace(size, size, text)
    if span is not None and not isinstance(span, int):
        self.setSpan(span, size, len(self.text), args[0] if args else EXCLUSIVE)
    return self


def _set_span(self, span, start, end, flags=EXCLUSIVE):
    start, end = int(start), int(end)
    if start < 0 or end < start or end > len(self.text):
        raise phantom("java.lang.IndexOutOfBoundsException")("setSpan (" + str(start) + " ... " + str(end) + ") has end before start or is out of " + str(len(self.text)))
    self.__dict__.setdefault("_flags", {})[id(span)] = int(flags)
    for item in self.spans:
        if item[0] is span:
            item[1], item[2] = start, end
            return
    self.spans.append([span, start, end])


def _asked(kind):
    kind = kind.target if isinstance(kind, JavaClass) else kind
    return None if kind is None or kind is object or is_phantom(kind) and not isinstance(kind, type) or getattr(kind, "_path", "") in ("java.lang.Object", "android.text.ParcelableSpan", "android.text.style.ParagraphStyle") else kind


def _get_spans(self, start, end, kind=None):
    kind, start, end = _asked(kind), int(start), int(end)
    out = ArrayList()
    for span, begin, stop in self.spans:
        if begin > end or stop < start or begin != stop and start != end and (begin == end or stop == start):
            continue
        if kind is None or isinstance(span, kind):
            out.append(span)
    return out


def _next(self, start, limit, kind=None):
    kind, start, limit = _asked(kind), int(start), int(limit)
    places = [place for span, begin, stop in self.spans if kind is None or isinstance(span, kind) for place in (begin, stop) if start < place < limit]
    return min(places, default=limit)


def _clear_spans(self):
    self.spans = []
    self._flags = {}


def _part(self, start, end):
    start, end = int(start), int(end)
    out = Builder()
    out.text = self.text[start:end]
    for span, begin, stop in self.spans:
        if begin < end and stop > start:
            out.spans.append([span, max(0, begin - start), min(end, stop) - start])
            out.__dict__.setdefault("_flags", {})[id(span)] = _flag(self, span)
    return out


def _chars(self, start, end, target, place):
    target[int(place):int(place) + int(end) - int(start)] = list(self.text[int(start):int(end)])


Builder.append = _append
Builder.replace = _edit
Builder.insert = lambda self, index, text, first=None, last=None: self.replace(index, index, text, first, last)
Builder.delete = lambda self, start, end: self.replace(start, end, "")
Builder.clear = lambda self: self.replace(0, len(self.text), "") and None
Builder.setSpan = _set_span
Builder.getSpans = _get_spans
Builder.getSpanFlags = lambda self, span: _flag(self, span) if any(item[0] is span for item in self.spans) else 0
Builder.nextSpanTransition = _next
Builder.clearSpans = _clear_spans
Builder.subSequence = _part
Builder.getChars = _chars
Builder.getFilters = lambda self: ArrayList()
Builder.setFilters = lambda self, *args: None
Builder.isEmpty = lambda self: not self.text
Builder.getTextWatcherDepth = lambda self: 0
droid.Span.getUnderlying = lambda self: self
droid.Span.wrap = staticmethod(lambda span: copy.copy(span))
for _name, _value in {"SPAN_MARK_MARK": 17, "SPAN_MARK_POINT": 18, "SPAN_POINT_MARK": 33, "SPAN_POINT_POINT": 34, "SPAN_PARAGRAPH": 51, "SPAN_COMPOSING": 256, "SPAN_INTERMEDIATE": 512, "SPAN_PRIORITY": 0xff0000, "SPAN_PRIORITY_SHIFT": 16, "SPAN_USER": -16777216, "SPAN_USER_SHIFT": 24, "SPAN_POINT_MARK_MASK": 51}.items():
    setattr(droid.Spanned, _name, _value)


class LocaleSpan(droid.MetricSpan):
    _path = "android.text.style.LocaleSpan"

    def __init__(self, value=None):
        self.value = real(value)

    def getLocale(self):
        return self.value


class TextAppearanceSpan(droid.MetricSpan):
    _path = "android.text.style.TextAppearanceSpan"

    def __init__(self, *args):
        values = [real(item) for item in args]
        plain = len(values) >= 4 and (values[0] is None or isinstance(values[0], str))
        self.family = values[0] if plain else None
        self.style = int(values[1]) if plain else 0
        self.size = int(values[2]) if plain else -1
        self.color = values[3] if plain else None

    def getFamily(self):
        return self.family

    def getTextStyle(self):
        return self.style

    def getTextSize(self):
        return self.size

    def getTextColor(self):
        return self.color

    def describe(self):
        out = {}
        if self.style:
            out.update({"bold": bool(self.style & 1), "italic": bool(self.style & 2)})
        if self.color is not None:
            out["color"] = _color(self.color)
        if self.size > 0:
            out.update(droid.AbsoluteSizeSpan(self.size).describe() or {})
        return out or None

    def updateDrawState(self, paint):
        if self.style:
            droid.StyleSpan(self.style).updateDrawState(paint)
        if self.size > 0:
            paint.setTextSize(self.size)
        if self.color is not None:
            paint.setColor(_color(self.color))


def _color(value):
    import _ayu_drawables
    return _ayu_drawables.single(value)


class SuggestionSpan(droid.Span):
    _path = "android.text.style.SuggestionSpan"
    FLAG_EASY_CORRECT = 1
    FLAG_MISSPELLED = 2
    SUGGESTIONS_MAX_SIZE = 5

    def __init__(self, *args):
        self.values = next((list(item) for item in args if isinstance(item, (list, tuple))), [])
        self.flags = next((item for item in reversed(args) if isinstance(item, int)), 0)

    def getSuggestions(self):
        return ArrayList(self.values)

    def getFlags(self):
        return self.flags


class EasyEditSpan(droid.Span):
    _path = "android.text.style.EasyEditSpan"

    def __init__(self, *args):
        pass


class Rfc822Token(JavaObject):
    _path = "android.text.util.Rfc822Token"

    def __init__(self, name=None, address=None, comment=None):
        self.name, self.address, self.comment = name, address, comment

    def getName(self):
        return self.name

    def getAddress(self):
        return self.address

    def getComment(self):
        return self.comment

    def __str__(self):
        return self.name + " <" + self.address + ">" if self.name else str(self.address or "")

    toString = __str__


class Rfc822Tokenizer(JavaObject):
    _path = "android.text.util.Rfc822Tokenizer"

    @staticmethod
    def tokenize(text, *args):
        import email.utils
        found = email.utils.getaddresses([str(text).replace(";", ",")])
        return ArrayList([Rfc822Token(name or None, address) for name, address in found if name or address])


_SIZES = (1.5, 1.4, 1.3, 1.2, 1.1, 1.0)
_NAMES = {"darkgray": 0xffa9a9a9, "gray": 0xff808080, "lightgray": 0xffd3d3d3, "darkgrey": 0xffa9a9a9, "grey": 0xff808080, "lightgrey": 0xffd3d3d3, "green": 0xff008000}
_STYLES = {
    "strong": "bold", "b": "bold", "em": "italic", "cite": "italic", "dfn": "italic", "i": "italic", "big": "big", "small": "small", "tt": "mono", "code": "mono", "pre": "mono", "kbd": "mono",
    "u": "underline", "ins": "underline", "del": "strike", "s": "strike", "strike": "strike", "sup": "super", "sub": "sub", "font": "font", "a": "link", "span": "css", "blockquote": "quote"
}
_KNOWN = frozenset(_STYLES) | frozenset(("br", "p", "ul", "ol", "li", "div", "h1", "h2", "h3", "h4", "h5", "h6", "img", "html", "body", "head"))


def _shade(value):
    text = str(value or "").strip()
    found = _NAMES.get(text.lower())
    if found is None and re.fullmatch(r"#[0-9a-fA-F]{3}", text):
        text = "#" + "".join(char * 2 for char in text[1:])
    if found is None:
        rgb = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)[^)]*\)", text)
        if rgb is not None:
            found = 0xff000000 | int(rgb.group(1)) << 16 | int(rgb.group(2)) << 8 | int(rgb.group(3))
    if found is None:
        try:
            found = phantom("android.graphics.Color").parseColor(text)
        except Exception:
            return None
    return art.signed((int(found) & 0xffffff) | 0xff000000)


class _Reader(html.parser.HTMLParser):
    def __init__(self, mode, images, tags):
        super().__init__(convert_charrefs=True)
        self.mode = int(mode)
        self.images = images
        self.tags = tags
        self.out = Builder()
        self.open = []
        self.verbatim = 0

    def room(self, option):
        return 1 if self.mode & option else 2

    def lines(self, count):
        if not self.out.text:
            return
        existing = len(self.out.text) - len(self.out.text.rstrip("\n"))
        for _ in range(existing, count):
            self.out.append("\n")

    def begin(self, kind, value=None):
        self.open.append((kind, value, len(self.out.text)))

    def finish(self, kind):
        for index in range(len(self.open) - 1, -1, -1):
            if self.open[index][0] == kind:
                return self.open.pop(index)[1:]
        return None

    def cover(self, start, *spans):
        if start < len(self.out.text):
            for span in spans:
                self.out.setSpan(span, start, len(self.out.text), EXCLUSIVE)

    def block(self, name, count):
        self.lines(count)
        self.begin("block " + name, count)

    def unblock(self, name):
        found = self.finish("block " + name)
        if found is not None:
            self.lines(found[0])

    def css(self, attributes):
        style = {}
        for item in str(attributes.get("style") or "").split(";"):
            key, _, value = item.partition(":")
            style[key.strip().lower()] = value.strip()
        self.begin("css", style)

    def uncss(self):
        found = self.finish("css")
        if found is None:
            return
        style, start = found
        spans = []
        shade = _shade(style["color"]) if style.get("color") else None
        if shade is not None:
            spans.append(droid.ForegroundColorSpan(shade))
        back = _shade(style.get("background-color") or style.get("background")) if style.get("background-color") or style.get("background") else None
        if back is not None:
            spans.append(droid.BackgroundColorSpan(back))
        line = style.get("text-decoration", "").lower()
        if "line-through" in line:
            spans.append(droid.StrikethroughSpan())
        if "underline" in line:
            spans.append(droid.UnderlineSpan())
        self.cover(start, *spans)

    def handle_starttag(self, tag, attributes):
        attributes = {str(key).lower(): value for key, value in attributes}
        if tag == "br":
            self.out.append("\n")
        elif tag == "p":
            self.block(tag, self.room(1))
            self.css(attributes)
        elif tag in ("ul", "ol"):
            self.block(tag, self.room(8))
        elif tag == "li":
            self.block(tag, self.room(4))
            self.begin("item")
            self.css(attributes)
        elif tag == "div":
            self.block(tag, self.room(16))
        elif re.fullmatch(r"h[1-6]", tag):
            self.block(tag, self.room(2))
            self.begin("heading", int(tag[1]) - 1)
        elif tag == "blockquote":
            self.block(tag, self.room(32))
            self.begin("quote")
        elif tag == "img":
            self.image(attributes)
        elif tag == "span":
            self.css(attributes)
        elif tag in _STYLES:
            self.verbatim += tag == "pre"
            self.begin(_STYLES[tag], attributes)
        elif tag not in _KNOWN and self.tags is not None:
            notify(self.tags, "handleTag", True, tag, self.out, None)

    def handle_startendtag(self, tag, attributes):
        self.handle_starttag(tag, attributes)
        if tag not in ("br", "img"):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "br" or tag == "img":
            return
        if tag == "p":
            self.uncss()
            self.unblock(tag)
        elif tag in ("ul", "ol", "div"):
            self.unblock(tag)
        elif tag == "li":
            self.uncss()
            self.unblock(tag)
            found = self.finish("item")
            if found is not None:
                self.cover(found[1], droid.BulletSpan())
        elif re.fullmatch(r"h[1-6]", tag):
            found = self.finish("heading")
            if found is not None:
                self.cover(found[1], droid.RelativeSizeSpan(_SIZES[found[0]]), droid.StyleSpan(1))
            self.unblock(tag)
        elif tag == "blockquote":
            self.unblock(tag)
            found = self.finish("quote")
            if found is not None:
                self.cover(found[1], droid.QuoteSpan())
        elif tag == "span":
            self.uncss()
        elif tag in _STYLES:
            self.verbatim -= tag == "pre" and self.verbatim > 0
            found = self.finish(_STYLES[tag])
            if found is not None:
                self.cover(found[1], *self.spans(_STYLES[tag], found[0]))
        elif tag not in _KNOWN and self.tags is not None:
            notify(self.tags, "handleTag", False, tag, self.out, None)

    def spans(self, kind, attributes):
        if kind == "font":
            out = []
            shade = _shade(attributes["color"]) if attributes.get("color") else None
            if shade is not None:
                out.append(droid.ForegroundColorSpan(shade))
            if attributes.get("face"):
                out.append(droid.TypefaceSpan(str(attributes["face"])))
            return out
        if kind == "link":
            return [droid.URLSpan(str(attributes["href"]))] if attributes.get("href") else []
        return [{
            "bold": lambda: droid.StyleSpan(1), "italic": lambda: droid.StyleSpan(2), "big": lambda: droid.RelativeSizeSpan(1.25), "small": lambda: droid.RelativeSizeSpan(0.8), "mono": lambda: droid.TypefaceSpan("monospace"),
            "underline": droid.UnderlineSpan, "strike": droid.StrikethroughSpan, "super": phantom("android.text.style.SuperscriptSpan"), "sub": phantom("android.text.style.SubscriptSpan")
        }[kind]()]

    def image(self, attributes):
        source = str(attributes.get("src") or "")
        drawable = notify(self.images, "getDrawable", source) if self.images is not None else None
        start = len(self.out.text)
        self.out.append("\ufffc")
        if drawable is None:
            import _ayu_drawables
            drawable = _ayu_drawables.ColorDrawable(0)
            drawable.setBounds(0, 0, 1, 1)
        self.out.setSpan(phantom("android.text.style.ImageSpan")(drawable, source), start, start + 1, EXCLUSIVE)

    def handle_data(self, data):
        if self.verbatim:
            self.out.append(data)
            return
        last = self.out.text[-1:] or "\n"
        out = []
        for char in data:
            if char in " \n\t\r":
                if last not in " \n":
                    out.append(" ")
                    last = " "
            else:
                out.append(char)
                last = char
        self.out.append("".join(out))


def parse(source, mode=0, images=None, tags=None):
    reader = _Reader(mode, images, tags)
    reader.feed(str(source))
    reader.close()
    return reader.out


def _wrapped(span):
    if isinstance(span, droid.StyleSpan):
        return ("<b>" if span.style & 1 else "") + ("<i>" if span.style & 2 else ""), ("</i>" if span.style & 2 else "") + ("</b>" if span.style & 1 else "")
    if isinstance(span, droid.UnderlineSpan):
        return "<u>", "</u>"
    if isinstance(span, droid.StrikethroughSpan):
        return '<span style="text-decoration:line-through;">', "</span>"
    if isinstance(span, droid.URLSpan):
        return '<a href="' + html.escape(span.getURL()) + '">', "</a>"
    if isinstance(span, droid.TypefaceSpan) and span.getFamily() == "monospace":
        return "<tt>", "</tt>"
    if isinstance(span, droid.ForegroundColorSpan):
        return '<span style="color:#%06X;">' % (span.color & 0xffffff), "</span>"
    if isinstance(span, droid.BackgroundColorSpan):
        return '<span style="background-color:#%06X;">' % (span.color & 0xffffff), "</span>"
    if isinstance(span, droid.RelativeSizeSpan):
        return '<span style="font-size:%.2fem;">' % span.scale, "</span>"
    if isinstance(span, phantom("android.text.style.SuperscriptSpan")):
        return "<sup>", "</sup>"
    if isinstance(span, phantom("android.text.style.SubscriptSpan")):
        return "<sub>", "</sub>"
    return "", ""


def _escaped(text):
    out = []
    for index, char in enumerate(text):
        if char in "<>&":
            out.append({"<": "&lt;", ">": "&gt;", "&": "&amp;"}[char])
        elif ord(char) > 126 or ord(char) < 32:
            out.append("&#" + str(ord(char)) + ";")
        elif char == " " and text[index + 1:index + 2] == " ":
            out.append("&nbsp;")
        else:
            out.append(char)
    return "".join(out)


def _inline(text, start, end):
    out = []
    place = start
    while place < end:
        stop = text.nextSpanTransition(place, end)
        spans = [_wrapped(item) for item in text.getSpans(place, stop) if text.getSpanStart(item) < stop and text.getSpanEnd(item) > place]
        out.append("".join(item[0] for item in spans) + _escaped(text.text[place:stop]) + "".join(item[1] for item in reversed(spans)))
        place = stop
    return "".join(out)


def render(text, plain=False):
    text = text if isinstance(text, Builder) else Builder(text)
    if plain:
        return _inline(text, 0, len(text.text)).replace("&#10;", "<br>")
    out = []
    place = 0
    while place <= len(text.text) and text.text:
        stop = text.text.find("\n\n", place)
        stop = len(text.text) if stop < 0 else stop
        out.append('<p dir="ltr">' + _inline(text, place, stop).replace("&#10;", "<br>\n") + "</p>\n")
        place = stop + 2
        while place < len(text.text) and text.text[place] == "\n":
            place += 1
        if stop == len(text.text):
            break
    return "".join(out)


class Html(JavaObject):
    _path = "android.text.Html"
    FROM_HTML_MODE_LEGACY = 0
    FROM_HTML_MODE_COMPACT = 63
    FROM_HTML_SEPARATOR_LINE_BREAK_PARAGRAPH = 1
    FROM_HTML_SEPARATOR_LINE_BREAK_HEADING = 2
    FROM_HTML_SEPARATOR_LINE_BREAK_LIST_ITEM = 4
    FROM_HTML_SEPARATOR_LINE_BREAK_LIST = 8
    FROM_HTML_SEPARATOR_LINE_BREAK_DIV = 16
    FROM_HTML_SEPARATOR_LINE_BREAK_BLOCKQUOTE = 32
    FROM_HTML_OPTION_USE_CSS_COLORS = 256
    TO_HTML_PARAGRAPH_LINES_CONSECUTIVE = 0
    TO_HTML_PARAGRAPH_LINES_INDIVIDUAL = 1
    ImageGetter = provide("android.text.Html.ImageGetter")
    TagHandler = provide("android.text.Html.TagHandler")

    @staticmethod
    def fromHtml(source, *args):
        values = [real(item) for item in args]
        mode = values.pop(0) if values and isinstance(values[0], int) else 0
        return parse(source, mode, values[0] if values else None, values[1] if len(values) > 1 else None)

    @staticmethod
    def toHtml(text, *args):
        return render(text)

    @staticmethod
    def escapeHtml(text):
        return _escaped(str(text))


class HtmlCompat(Html):
    _path = "androidx.core.text.HtmlCompat"


class CustomHtml(JavaObject):
    _path = "org.telegram.messenger.utils.CustomHtml"

    @staticmethod
    def toHtml(text):
        return render(text, True)

    @staticmethod
    def fromHtml(text):
        return parse(text, 63)


class CopyUtilities(JavaObject):
    _path = "org.telegram.messenger.utils.CopyUtilities"

    @staticmethod
    def fromHTML(text):
        return parse(text, 63)


TextUtils = droid.TextUtils


def _static(owner, **members):
    for name, value in members.items():
        setattr(owner, name, staticmethod(value))


def _expand(template, *values):
    out = Builder(template)
    index = 0
    while index < len(out.text):
        if out.text[index] == "^" and index + 1 < len(out.text):
            following = out.text[index + 1]
            if following == "^":
                out.delete(index + 1, index + 2)
            elif following.isdigit() and 1 <= int(following) <= len(values):
                value = values[int(following) - 1]
                out.replace(index, index + 2, value)
                index += len(str(value)) - 1
        index += 1
    return out


def _copy_spans(source, start, end, kind, target, place):
    if not isinstance(source, Builder):
        return
    for span in source.getSpans(start, end, kind):
        first, last = max(source.getSpanStart(span), start), min(source.getSpanEnd(span), end)
        target.setSpan(span, first - start + place, last - start + place, source.getSpanFlags(span))


class Splitter(JavaObject):
    _path = "android.text.TextUtils.SimpleStringSplitter"

    def __init__(self, separator=","):
        self.separator = str(separator)
        self.parts = []

    def setString(self, text):
        text = str(text)
        self.parts = text.split(self.separator) if text else []
        if self.parts and not self.parts[-1]:
            self.parts.pop()

    def hasNext(self):
        return bool(self.parts)

    def next(self):
        return self.parts.pop(0)

    def iterator(self):
        return self

    def __iter__(self):
        while self.parts:
            yield self.parts.pop(0)


_static(
    TextUtils,
    isGraphic=lambda text: any(not char.isspace() and char.isprintable() for char in str(text)),
    isWhitespace=lambda text: not str(text).strip(),
    lastIndexOf=lambda text, value, last=None, *args: str(text).rfind(str(value)) if last is None else str(text).rfind(str(value), 0, int(last) + 1),
    regionMatches=lambda first, at, second, place, count: str(first)[int(at):int(at) + int(count)] == str(second)[int(place):int(place) + int(count)],
    getReverse=lambda text, start, end: str(text)[int(start):int(end)][::-1],
    expandTemplate=_expand,
    copySpansFrom=_copy_spans,
    stringOrSpannedString=lambda text: None if text is None else text if isinstance(text, Builder) else str(text),
    getLayoutDirectionFromLocale=lambda *args: 0,
    delimitedStringContains=lambda text, separator, item: str(item) in str(text or "").split(str(separator)),
    emptyIfNull=lambda text: "" if text is None else text,
    nullIfEmpty=lambda text: text if text is not None and str(text) else None,
    getChars=lambda text, start, end, target, place: _chars(Builder(text), start, end, target, place),
    getOffsetBefore=lambda text, offset: max(0, int(offset) - 1),
    getOffsetAfter=lambda text, offset: min(len(str(text)), int(offset) + 1),
    commaEllipsize=lambda text, paint, room, one, more: _commas(str(text), paint, float(room), str(one), str(more)),
    getCapsMode=lambda text, offset, mode: int(mode) if int(offset) == 0 or str(text)[:int(offset)].rstrip()[-1:] in ("", ".", "!", "?") and str(text)[int(offset) - 1:int(offset)].isspace() else int(mode) & 4096,
    makeSafeForPresentation=lambda text, limit=0, room=0, flags=0: str(parse(text)).strip()[:int(limit) or None],
    dumpSpans=lambda *args: None
)
TextUtils.CAP_MODE_CHARACTERS = 4096
TextUtils.CAP_MODE_WORDS = 8192
TextUtils.CAP_MODE_SENTENCES = 16384
TextUtils.SAFE_STRING_FLAG_TRIM = 1
TextUtils.SAFE_STRING_FLAG_SINGLE_LINE = 2
TextUtils.SAFE_STRING_FLAG_FIRST_LINE = 4
TextUtils.SimpleStringSplitter = Splitter
TextUtils.StringSplitter = provide("android.text.TextUtils.StringSplitter")
TextUtils.EllipsizeCallback = provide("android.text.TextUtils.EllipsizeCallback")


def _commas(text, paint, room, one, more):
    if paint.measureText(text) <= room:
        return text
    parts = text.split(",")
    for count in range(len(parts) - 1, 0, -1):
        left = len(parts) - count
        found = ",".join(parts[:count]) + (" " + one if left == 1 else " " + more.replace("%d", str(left)))
        if paint.measureText(found) <= room:
            return found
    return ""


class LengthFilter(droid.LengthFilter):
    _path = "android.text.InputFilter.LengthFilter"

    def getMax(self):
        return self.limit

    def filter(self, source, start, end, target="", first=0, last=0):
        room = self.limit - (len(str(target)) - (int(last) - int(first)))
        if room <= 0:
            return ""
        return None if room >= int(end) - int(start) else source[int(start):int(start) + room]


class AllCaps(JavaObject):
    _path = "android.text.InputFilter.AllCaps"

    def __init__(self, *args):
        pass

    def filter(self, source, start, end, *args):
        part = str(source)[int(start):int(end)]
        return None if part == part.upper() else part.upper()


droid.InputFilter.LengthFilter = LengthFilter
droid.InputFilter.AllCaps = AllCaps
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
