import re
from urllib.parse import urljoin

from lxml import etree
from lxml.etree import ParserError

XHTML_NAMESPACE = "http://www.w3.org/1999/xhtml"
_LINKS = {"a": ("href",), "img": ("src", "srcset", "longdesc", "usemap"), "link": ("href",), "script": ("src",), "iframe": ("src",), "form": ("action",), "source": ("src", "srcset"), "video": ("src", "poster"), "audio": ("src",), "area": ("href",), "body": ("background",), "blockquote": ("cite",), "q": ("cite",), "input": ("src",), "object": ("data",), "embed": ("src",), "track": ("src",)}
_DOCUMENT = re.compile(r"^\s*(?:<\?xml[^>]*>\s*)?(?:<!--.*?-->\s*)*<(?:!doctype|html)", re.I | re.S)


class Classes:
    def __init__(self, element):
        self.element = element

    def _values(self):
        return (self.element.get("class") or "").split()

    def _store(self, values):
        if values:
            self.element.set("class", " ".join(values))
        else:
            self.element.attrib.pop("class", None)

    def add(self, name):
        values = self._values()
        if name not in values:
            self._store(values + [name])

    def discard(self, name):
        self._store([value for value in self._values() if value != name])

    remove = discard

    def toggle(self, name):
        if name in self:
            self.discard(name)
            return False
        self.add(name)
        return True

    def update(self, names):
        for name in names:
            self.add(name)

    def __contains__(self, name):
        return name in self._values()

    def __iter__(self):
        return iter(self._values())

    def __len__(self):
        return len(self._values())


class HtmlElement(etree._Element):
    @property
    def classes(self):
        return Classes(self)

    @property
    def body(self):
        return self.xpath("//body")[0]

    @property
    def head(self):
        return self.xpath("//head")[0]

    @property
    def forms(self):
        return list(self.iter("form"))

    @property
    def label(self):
        name = self.get("id")
        root = self.getroottree().getroot()
        return next((node for node in root.iter("label") if name and node.get("for") == name), None)

    @property
    def base_url(self):
        return None

    def text_content(self):
        return etree._ElementUnicodeResult("".join(self.itertext(with_tail=False)))

    def find_class(self, name):
        return [node for node in self.iter() if isinstance(node.tag, str) and name in (node.get("class") or "").split()]

    def find_rel_links(self, rel):
        return [node for node in self.iter("a") if rel.lower() in (node.get("rel") or "").lower().split()]

    def get_element_by_id(self, identifier, *default):
        for node in self.iter():
            if isinstance(node.tag, str) and node.get("id") == identifier:
                return node
        if default:
            return default[0]
        raise KeyError(identifier)

    def drop_tree(self):
        etree._discard(self)

    def drop_tag(self):
        etree._unwrap(self)

    def iterlinks(self):
        for node in self.iter():
            for name in _LINKS.get(node.tag, ()) if isinstance(node.tag, str) else ():
                value = node.get(name)
                if value:
                    yield node, name, value.strip(), 0

    def rewrite_links(self, change, resolve_base_href=True, base_href=None):
        for node, name, value, position in list(self.iterlinks()):
            found = change(urljoin(base_href, value) if base_href else value)
            if found is None:
                node.attrib.pop(name, None)
            else:
                node.set(name, found)

    def make_links_absolute(self, base_url=None, resolve_base_href=True, handle_failures=None):
        base = next((node.get("href") for node in self.iter("base") if node.get("href")), None) if resolve_base_href else None
        base = urljoin(base_url or "", base) if base else base_url
        self.rewrite_links(lambda link: urljoin(base or "", link))

    def set(self, key, value=None):
        super().set(key, "" if value is None else value)

    def cssselect(self, expression, translator="html"):
        return super().cssselect(expression, translator)


class HTMLParser(etree.HTMLParser):
    factory = HtmlElement


class XHTMLParser(etree.XHTMLParser):
    factory = HtmlElement


html_parser = HTMLParser()
xhtml_parser = XHTMLParser()


def _text(html):
    return etree._decode(html)


def document_fromstring(html, parser=None, ensure_head_body=False, **options):
    root = etree._markup(html, parser or html_parser)
    if ensure_head_body:
        if root.find("head") is None:
            root.insert(0, root.makeelement("head"))
        if root.find("body") is None:
            root.append(root.makeelement("body"))
    return root


def fragments_fromstring(html, no_leading_text=False, base_url=None, parser=None, **options):
    text = _text(html)
    if not text.strip():
        return []
    body = etree._markup(text, parser or html_parser, True)[0]
    out = []
    if body.text and body.text.strip():
        if no_leading_text:
            raise ParserError("There is leading text: " + repr(body.text))
        out.append(body.text)
    children = list(body)
    for child in children:
        tail = child.tail
        body.remove(child)
        child.tail = tail
    return out + children


def fragment_fromstring(html, create_parent=False, base_url=None, parser=None, **options):
    found = fragments_fromstring(html, not create_parent, parser=parser)
    if create_parent:
        parent = Element(create_parent if isinstance(create_parent, str) else "div")
        for item in found:
            if isinstance(item, str):
                parent.text = item
            else:
                parent.append(item)
        return parent
    if not found:
        raise ParserError("No elements found")
    if len(found) > 1:
        raise ParserError("Multiple elements found (" + ", ".join(str(item.tag) for item in found) + ")")
    if found[0].tail and found[0].tail.strip():
        raise ParserError("Element followed by text: " + repr(found[0].tail))
    found[0].tail = None
    return found[0]


def fromstring(html, base_url=None, parser=None, **options):
    text = _text(html)
    if not text.strip():
        raise ParserError("Document is empty")
    if _DOCUMENT.match(text):
        return document_fromstring(text, parser)
    root = etree._markup(text, parser or html_parser)
    head, body = root.find("head"), root.find("body")
    if body is None:
        return root
    if head is not None and (len(head) or head.text):
        return root
    if len(body) == 1 and not (body.text or "").strip() and not (body[0].tail or "").strip():
        found = body[0]
        body.remove(found)
        found.tail = None
        return found
    root.remove(body)
    body.tag = "div" if any(child.tag in etree._BLOCKS for child in body.iter() if isinstance(child.tag, str) and child is not body) else "span"
    return body


def parse(source, parser=None, base_url=None, **options):
    return etree.parse(source, parser or html_parser)


def tostring(doc, pretty_print=False, include_meta_content_type=False, encoding=None, method="html", with_tail=True, doctype=None):
    return etree.tostring(doc, encoding=encoding, method=method, pretty_print=pretty_print, with_tail=with_tail, doctype=doctype)


def Element(*args, **options):
    return HtmlElement(*args, **options)


def open_in_browser(*args, **options):
    raise NotImplementedError("a browser cannot be opened from a plugin")
