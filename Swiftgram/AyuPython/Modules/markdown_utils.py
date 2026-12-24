from dataclasses import dataclass
from enum import Enum
from typing import Optional

__all__ = ["parse_markdown"]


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


@dataclass
class RawEntity:
    type: TLEntityType
    offset: int
    length: int
    language: Optional[str] = None
    url: Optional[str] = None
    document_id: Optional[int] = None

    def to_dict(self):
        out = {"type": str(getattr(self.type, "value", self.type)), "offset": int(self.offset), "length": int(self.length)}
        if self.url:
            out["url"] = str(self.url)
        if self.language:
            out["language"] = str(self.language)
        if self.document_id:
            out["documentId"] = str(self.document_id)
        return out

    def to_tlrpc_object(self):
        import _ayu
        return entity_tl(self.to_dict()) if _ayu.tl_ready() else self


_TL_NAMES = {
    "bold": "messageEntityBold", "italic": "messageEntityItalic", "underline": "messageEntityUnderline", "strikethrough": "messageEntityStrike",
    "code": "messageEntityCode", "pre": "messageEntityPre", "text_link": "messageEntityTextUrl", "spoiler": "messageEntitySpoiler",
    "custom_emoji": "messageEntityCustomEmoji", "blockquote": "messageEntityBlockquote", "url": "messageEntityUrl", "mention": "messageEntityMention",
    "hashtag": "messageEntityHashtag", "cashtag": "messageEntityCashtag", "bot_command": "messageEntityBotCommand", "email": "messageEntityEmail",
    "phone": "messageEntityPhone", "bank_card": "messageEntityBankCard", "mention_name": "messageEntityMentionName"
}


def entity_tl(item):
    import _ayu_tg
    value = _ayu_tg.make(_TL_NAMES.get(str(item.get("type")), "messageEntityUnknown"))
    value.offset = int(item.get("offset") or 0)
    value.length = int(item.get("length") or 0)
    if item.get("url"):
        value.url = str(item["url"])
    if item.get("language") or str(item.get("type")) == "pre":
        value.language = str(item.get("language") or "")
    if item.get("documentId"):
        value.document_id = int(item["documentId"])
    if item.get("userId"):
        value.user_id = int(item["userId"])
    if item.get("collapsed"):
        value.collapsed = True
    return value


@dataclass
class ParsedMessage:
    text: str
    entities: tuple[RawEntity, ...]


def to_utf16_len(s):
    return sum(2 if ord(char) > 0xFFFF else 1 for char in s)


def count_chars_until(string, stop_chars, start_index=0):
    index = start_index
    while index < len(string) and string[index] not in stop_chars:
        index += 1
    return index - start_index


def parse_markdown(markdown):
    from extera_utils.text_formatting import Markdown
    found = Markdown.parse(markdown, quotes=False)
    return ParsedMessage(found["message"], tuple(RawEntity(TLEntityType(entity.type.value), entity.offset, entity.length, entity.language or None, entity.url, entity.document_id) for entity in found["entities"]))
