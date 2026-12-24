import html
import re
from dataclasses import dataclass
from enum import Enum
from html.parser import HTMLParser
from typing import Any, Optional


def add_surrogates(text):
    out = []
    for char in text:
        code = ord(char)
        if code > 0xFFFF:
            code -= 0x10000
            out.append(chr(0xD800 + (code >> 10)) + chr(0xDC00 + (code & 0x3FF)))
        else:
            out.append(char)
    return "".join(out)


def remove_surrogates(text):
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _units(text):
    return sum(2 if ord(char) > 0xFFFF else 1 for char in text)


class TLEntityType(Enum):
    CODE = "code"
    PRE = "pre"
    STRIKETHROUGH = "strikethrough"
    TEXT_LINK = "text_link"
    BOLD = "bold"
    ITALIC = "italic"
    UNDERLINE = "underline"
    SPOILER = "spoiler"
    CUSTOM_EMOJI = "custom_emoji"
    BLOCKQUOTE = "blockquote"

    @classmethod
    def from_(cls, entity):
        if isinstance(entity, cls):
            return entity
        kind = entity
        if not isinstance(kind, str):
            import client_utils
            kind = client_utils._entity_kind(entity)
        try:
            return cls(kind)
        except ValueError:
            return None


_CLASSES = {
    TLEntityType.CODE: "TL_messageEntityCode",
    TLEntityType.PRE: "TL_messageEntityPre",
    TLEntityType.STRIKETHROUGH: "TL_messageEntityStrike",
    TLEntityType.TEXT_LINK: "TL_messageEntityTextUrl",
    TLEntityType.BOLD: "TL_messageEntityBold",
    TLEntityType.ITALIC: "TL_messageEntityItalic",
    TLEntityType.UNDERLINE: "TL_messageEntityUnderline",
    TLEntityType.SPOILER: "TL_messageEntitySpoiler",
    TLEntityType.CUSTOM_EMOJI: "TL_messageEntityCustomEmoji",
    TLEntityType.BLOCKQUOTE: "TL_messageEntityBlockquote"
}


@dataclass
class RawEntity:
    type: TLEntityType
    offset: int
    length: int
    language: Optional[str] = None
    url: Optional[str] = None
    document_id: Optional[int] = None
    collapsed: Optional[bool] = None

    @property
    def TLRPC_ENTITIES_MAP(self):
        from _ayu_java import phantom
        schema = phantom("org.telegram.tgnet.TLRPC")
        return {kind: getattr(schema, name) for kind, name in _CLASSES.items()}

    def to_dict(self):
        out = {"type": str(getattr(self.type, "value", self.type)), "offset": int(self.offset), "length": int(self.length)}
        if self.url:
            out["url"] = str(self.url)
        if self.language:
            out["language"] = str(self.language)
        if self.document_id:
            out["documentId"] = str(self.document_id)
        if self.collapsed:
            out["collapsed"] = True
        return out

    def to_tlrpc_object(self):
        import _ayu
        if not _ayu.tl_ready():
            return self
        import markdown_utils
        return markdown_utils.entity_tl(self.to_dict())


def _number(value):
    try:
        return int(str(value).strip())
    except ValueError:
        return None


_TAGS = {
    "b": TLEntityType.BOLD, "strong": TLEntityType.BOLD, "i": TLEntityType.ITALIC, "em": TLEntityType.ITALIC,
    "u": TLEntityType.UNDERLINE, "ins": TLEntityType.UNDERLINE, "s": TLEntityType.STRIKETHROUGH, "del": TLEntityType.STRIKETHROUGH,
    "strike": TLEntityType.STRIKETHROUGH, "spoiler": TLEntityType.SPOILER, "tg-spoiler": TLEntityType.SPOILER, "code": TLEntityType.CODE,
    "pre": TLEntityType.PRE, "blockquote": TLEntityType.BLOCKQUOTE, "a": TLEntityType.TEXT_LINK, "emoji": TLEntityType.CUSTOM_EMOJI,
    "tg-emoji": TLEntityType.CUSTOM_EMOJI, "span": None, "br": None
}


class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = ""
        self.entities = []
        self.tag_entities = {}
        self._offset = 0

    def _entity(self, tag, values):
        kind = _TAGS.get(tag)
        if tag == "span" and "tg-spoiler" in (values.get("class") or "").split():
            kind = TLEntityType.SPOILER
        if kind is None:
            return None
        entity = RawEntity(kind, self._offset, 0)
        if kind is TLEntityType.TEXT_LINK:
            entity.url = values.get("href") or ""
        elif kind is TLEntityType.CUSTOM_EMOJI:
            entity.document_id = _number(values.get("id") or values.get("emoji-id") or "")
        elif kind is TLEntityType.PRE:
            entity.language = values.get("language") or values.get("lang") or ""
        elif kind is TLEntityType.BLOCKQUOTE:
            entity.collapsed = "expandable" in values or "collapsed" in values
        return entity

    def handle_starttag(self, tag, attrs):
        if tag == "br":
            self.handle_data("\n")
            return
        values = dict(attrs)
        opened = self.tag_entities.get("pre")
        if tag == "code" and opened and opened[-1] is not None:
            name = values.get("class") or ""
            if name.startswith("language-"):
                opened[-1].language = name[9:]
            self.tag_entities.setdefault(tag, []).append(None)
            return
        self.tag_entities.setdefault(tag, []).append(self._entity(tag, values))

    def handle_data(self, data):
        self.text += data
        self._offset += _units(data)

    def handle_endtag(self, tag):
        opened = self.tag_entities.get(tag)
        if not opened:
            return
        entity = opened.pop()
        if not opened:
            del self.tag_entities[tag]
        if entity is None:
            return
        entity.length = self._offset - entity.offset
        if entity.length <= 0 or (entity.type is TLEntityType.TEXT_LINK and not entity.url) or (entity.type is TLEntityType.CUSTOM_EMOJI and not entity.document_id):
            return
        if entity.type is TLEntityType.TEXT_LINK and entity.url.startswith(_EMOJI_URL):
            entity.type, entity.document_id, entity.url = TLEntityType.CUSTOM_EMOJI, _number(entity.url[len(_EMOJI_URL):].split("&")[0]), None
        self.entities.append(entity)


def _entities(entities):
    from client_utils import _entities_out
    out = []
    for item in _entities_out(entities) or ():
        kind = TLEntityType.from_(str(item.get("type")))
        if kind is not None:
            out.append(RawEntity(kind, int(item["offset"]), int(item["length"]), item.get("language"), item.get("url"), _number(item.get("documentId") or 0), item.get("collapsed")))
    return sorted(out, key=lambda item: (item.offset, -item.length))


def _pieces(text, entities, marks, escape):
    units = add_surrogates(str(text or ""))
    points = []
    for index, entity in enumerate(entities):
        opening, closing = marks(entity)
        points.append((entity.offset, 1, index, opening, entity))
        points.append((entity.offset + entity.length, 0, -index, closing, entity))
    points.sort(key=lambda item: item[:3])
    out = []
    position = 0
    active = []
    for offset, opens, order, mark, entity in points + [(len(units), 2, 0, "", None)]:
        offset = min(offset, len(units))
        if offset > position:
            out.append(escape(remove_surrogates(units[position:offset]), active))
            position = offset
        out.append(mark)
        if opens == 1:
            active.append(entity)
        elif opens == 0 and entity in active:
            active.remove(entity)
    return "".join(out)


class HTML:
    @staticmethod
    def parse(text):
        parser = Parser()
        parser.feed(str(text or ""))
        parser.close()
        return {"message": parser.text, "entities": sorted(parser.entities, key=lambda item: (item.offset, -item.length))}

    @staticmethod
    def _marks(entity):
        kind = entity.type
        if kind is TLEntityType.TEXT_LINK:
            return "<a href=\"" + html.escape(entity.url or "") + "\">", "</a>"
        if kind is TLEntityType.CUSTOM_EMOJI:
            return "<emoji id=\"" + str(entity.document_id or 0) + "\">", "</emoji>"
        if kind is TLEntityType.PRE:
            return ("<pre language=\"" + html.escape(entity.language) + "\">" if entity.language else "<pre>"), "</pre>"
        if kind is TLEntityType.BLOCKQUOTE:
            return ("<blockquote expandable>" if entity.collapsed else "<blockquote>"), "</blockquote>"
        name = {TLEntityType.BOLD: "b", TLEntityType.ITALIC: "i", TLEntityType.UNDERLINE: "u", TLEntityType.STRIKETHROUGH: "s", TLEntityType.SPOILER: "spoiler", TLEntityType.CODE: "code"}[kind]
        return "<" + name + ">", "</" + name + ">"

    @staticmethod
    def unparse(text, entities):
        return _pieces(text, _entities(entities), HTML._marks, lambda value, active: html.escape(value, quote=False))


BOLD_DELIM = "*"
ITALIC_DELIM = "_"
UNDERLINE_DELIM = "__"
STRIKE_DELIM = "~"
SPOILER_DELIM = "||"
CODE_DELIM = "`"
PRE_DELIM = "```"
BLOCKQUOTE_DELIM = ">"
BLOCKQUOTE_EXPANDABLE_DELIM = "**>"
BLOCKQUOTE_EXPANDABLE_END_DELIM = "<**"
MARKDOWN_RE = re.compile(r"(```|`|\|\||__|_|\*\*|\*|~~|~)|(!?)\[((?:\\.|[^\]\\])+)\]\(((?:\\.|[^)\\])+)\)")
OPENING_TAG = "<{}>"
CLOSING_TAG = "</{}>"
URL_MARKUP = '<a href="{}">{}</a>'
EMOJI_MARKUP = '<emoji id="{}">{}</emoji>'
FIXED_WIDTH_DELIMS = [CODE_DELIM, PRE_DELIM]
MARKDOWN_ESCAPABLE_CHARS = "_*[]()~`>#+-=|{}.!\\<"
ESCAPED_MARKDOWN_RE = re.compile(r"\\([" + re.escape(MARKDOWN_ESCAPABLE_CHARS) + "])")
_EMOJI_URL = "tg://emoji?id="
_LINK = re.compile(r"(!?)\[((?:\\.|[^\]\\])+)\]\(((?:\\.|[^)\\])+)\)")
_MARKS = (("**", "b"), ("__", "u"), ("~~", "s"), ("||", "spoiler"), ("*", "b"), ("_", "i"), ("~", "s"))
_REFERENCE = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
_TAG = re.compile(r"</?([A-Za-z][\w-]*)(?:\s[^<>]*)?/?>")
_LANGUAGE = re.compile(r"([\w+#.-]+)[ \t]*\n")
_DOUBLED = re.compile(r"(?<!\\)\*\*[^\s*>](?:.*?[^\s\\])?\*\*", re.S)


def replace_once(source, old, new, start):
    return source[:start] + source[start:].replace(old, new, 1)


def _run(text, index):
    end = index
    while end < len(text) and text[end] == text[index]:
        end += 1
    return end - index


def _inside_word(text, start, end):
    return 0 < start and end < len(text) and text[start - 1].isalnum() and text[end].isalnum()


def _closing(text, start, mark):
    index = start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "`":
            fence = PRE_DELIM if text.startswith(PRE_DELIM, index) else CODE_DELIM
            end = text.find(fence, index + len(fence))
            index = end + len(fence) if end != -1 else index + len(fence)
            continue
        if char != mark[0]:
            index += 1
            continue
        run = _run(text, index)
        position = index + run - len(mark)
        if (run == len(mark) or run > 2) and position > start and not text[index - 1].isspace() and not (char == "_" and _inside_word(text, index, index + run)):
            return position
        index += run
    return -1


def _language(body):
    found = _LANGUAGE.match(body)
    if found is None:
        return "", body[1:] if body.startswith("\n") and len(body) > 1 else body
    return found.group(1), body[found.end():]


def _link(found, strict, single):
    label = _inline(found.group(2), strict, single)
    target = ESCAPED_MARKDOWN_RE.sub(r"\1", found.group(3)).strip()
    if target.startswith(_EMOJI_URL):
        return EMOJI_MARKUP.format(html.escape(target[len(_EMOJI_URL):].split("&")[0]), label)
    if target.isdigit() and len(target) > 9:
        return EMOJI_MARKUP.format(target, label)
    return URL_MARKUP.format(html.escape(target), label)


def _inline(text, strict, single):
    out = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in MARKDOWN_ESCAPABLE_CHARS:
            out.append("&#" + str(ord(text[index + 1])) + ";")
            index += 2
            continue
        if char == "`":
            fence = PRE_DELIM if text.startswith(PRE_DELIM, index) else CODE_DELIM
            start = index + len(fence)
            end = text.find(fence, start)
            if end > start:
                body = text[start:end]
                if fence == PRE_DELIM:
                    language, body = _language(body)
                    out.append(("<pre language=\"" + html.escape(language) + "\">" if language else "<pre>") + html.escape(body) + "</pre>")
                else:
                    out.append("<code>" + html.escape(body) + "</code>")
                index = end + len(fence)
                continue
            out.append(fence)
            index = start
            continue
        if char in "![":
            found = _LINK.match(text, index)
            if found is not None:
                out.append(_link(found, strict, single))
                index = found.end()
                continue
        elif char in "*_~|":
            mark = next((item for item in _MARKS if text.startswith(item[0], index)), None)
            if mark is not None:
                start = index + len(mark[0])
                usable = start < len(text) and not text[start].isspace() and not (char == "_" and _inside_word(text, index, index + _run(text, index)))
                end = _closing(text, start, mark[0]) if usable else -1
                if end != -1:
                    tag = single if mark[0] == "*" else mark[1]
                    out.append(OPENING_TAG.format(tag) + _inline(text[start:end], strict, single) + CLOSING_TAG.format(tag))
                    index = end + len(mark[0])
                    continue
                out.append(mark[0])
                index = start
                continue
        elif char == "<":
            found = None if strict else _TAG.match(text, index)
            if found is not None and found.group(1).lower() in _TAGS:
                out.append(found.group(0))
                index = found.end()
                continue
            out.append("&lt;")
            index += 1
            continue
        elif char == "&":
            found = None if strict else _REFERENCE.match(text, index)
            out.append(found.group(0) if found is not None else "&amp;")
            index = found.end() if found is not None else index + 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _without(line, mark):
    line = line[len(mark):]
    return line[1:] if line.startswith(" ") else line


def _blocks(text):
    out = []
    kind = None
    lines = []
    closing = False
    fenced = False

    def flush():
        if lines:
            out.append((kind, "\n".join(lines)))
        lines.clear()

    for line in text.split("\n"):
        found = None
        if not fenced:
            if closing:
                found = "expandable"
                value = _without(line, BLOCKQUOTE_DELIM) if line.startswith(BLOCKQUOTE_DELIM) else line
                if line.endswith(BLOCKQUOTE_EXPANDABLE_END_DELIM):
                    value = value[:-len(BLOCKQUOTE_EXPANDABLE_END_DELIM)]
                    closing = False
            elif line.startswith(BLOCKQUOTE_EXPANDABLE_DELIM):
                flush()
                kind = found = "expandable"
                value = _without(line, BLOCKQUOTE_EXPANDABLE_DELIM)
                if value.endswith(BLOCKQUOTE_EXPANDABLE_END_DELIM):
                    value = value[:-len(BLOCKQUOTE_EXPANDABLE_END_DELIM)]
                else:
                    rest = text.split(line, 1)[1]
                    closing = any(item.endswith(BLOCKQUOTE_EXPANDABLE_END_DELIM) for item in rest.split("\n"))
            elif line.startswith(BLOCKQUOTE_DELIM):
                found = kind if kind is not None else "quote"
                value = _without(line, BLOCKQUOTE_DELIM)
        if found is None:
            value = line
            if line.count(PRE_DELIM) % 2:
                fenced = not fenced
        if found != kind:
            flush()
            kind = found
        lines.append(value)
    flush()
    return out


class Markdown:
    @staticmethod
    def protect_escaped_chars(text):
        kept = {}

        def protect(found):
            key = "\ue000" + str(len(kept)) + "\ue001"
            kept[key] = found.group(1)
            return key
        return ESCAPED_MARKDOWN_RE.sub(protect, text), kept

    @staticmethod
    def restore_escaped_chars(text, escaped_chars):
        for key, char in escaped_chars.items():
            text = text.replace(key, char)
        return text

    @staticmethod
    def escape_and_create_quotes(text, strict):
        out = []
        for kind, value in _blocks(text):
            value = html.escape(value) if strict else value
            if kind is not None:
                value = "<blockquote" + (" expandable" if kind == "expandable" else "") + ">" + value + "</blockquote>"
            out.append(value)
        return "\n".join(out)

    @classmethod
    def _html(cls, text, strict, quotes):
        out = []
        single = "i" if _DOUBLED.search(text) else "b"
        for kind, value in _blocks(text) if quotes else ((None, text),):
            if kind == "expandable" and value.endswith(SPOILER_DELIM) and value.count(SPOILER_DELIM) % 2:
                value = value[:-len(SPOILER_DELIM)]
            value = _inline(value, strict, single)
            if kind is not None:
                value = "<blockquote" + (" expandable" if kind == "expandable" else "") + ">" + value + "</blockquote>"
            out.append(value)
        return "\n".join(out)

    @classmethod
    def parse(cls, text, strict=False, quotes=True):
        return HTML.parse(cls._html(str(text or ""), strict, quotes))

    @staticmethod
    def _marks(entity):
        kind = entity.type
        if kind is TLEntityType.TEXT_LINK:
            return "[", "](" + (entity.url or "").replace(")", "\\)") + ")"
        if kind is TLEntityType.CUSTOM_EMOJI:
            return "![", "](" + _EMOJI_URL + str(entity.document_id or 0) + ")"
        if kind is TLEntityType.PRE:
            return PRE_DELIM + (entity.language or "") + "\n", PRE_DELIM
        if kind is TLEntityType.BLOCKQUOTE:
            return (BLOCKQUOTE_EXPANDABLE_DELIM if entity.collapsed else BLOCKQUOTE_DELIM) + " ", ""
        mark = {TLEntityType.BOLD: BOLD_DELIM, TLEntityType.ITALIC: ITALIC_DELIM, TLEntityType.UNDERLINE: UNDERLINE_DELIM, TLEntityType.STRIKETHROUGH: STRIKE_DELIM, TLEntityType.SPOILER: SPOILER_DELIM, TLEntityType.CODE: CODE_DELIM}[kind]
        return mark, mark

    @staticmethod
    def _escape(value, active):
        kinds = [entity.type for entity in active]
        if TLEntityType.CODE not in kinds and TLEntityType.PRE not in kinds:
            value = re.sub(r"([_*\[\]~`|\\<])", r"\\\1", value)
        return value.replace("\n", "\n" + BLOCKQUOTE_DELIM + " ") if TLEntityType.BLOCKQUOTE in kinds else value

    @staticmethod
    def unparse(text, entities):
        return _pieces(text, _entities(entities), Markdown._marks, Markdown._escape)


def _parse(text, parse_mode):
    mode = str(getattr(parse_mode, "value", parse_mode) or "").lower()
    if not mode or mode in ("none", "disabled"):
        return {"message": str(text or ""), "entities": []}
    if mode == "html":
        return HTML.parse(text)
    if mode in ("markdown", "md", "markdownv2"):
        return Markdown.parse(text)
    raise ValueError("Unsupported parse_mode: " + str(parse_mode))


def parse_text(text, parse_mode="HTML", is_caption=False) -> dict[str, Any]:
    from _ayu_java import ArrayList
    found = _parse(text, parse_mode)
    return {"caption" if is_caption else "message": found["message"], "entities": ArrayList([entity.to_tlrpc_object() for entity in found["entities"]])}
