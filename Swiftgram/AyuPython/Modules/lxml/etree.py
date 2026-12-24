import copy
import html as _html
import html.parser
import io
import re
import xml.etree.ElementTree as _base

LXML_VERSION = (5, 4, 0, 0)
LIBXML_VERSION = LIBXML_COMPILED_VERSION = (2, 13, 8)
LIBXSLT_VERSION = LIBXSLT_COMPILED_VERSION = (1, 1, 43)
__version__ = "5.4.0"

QName = _base.QName
_XML = "http://www.w3.org/XML/1998/namespace"
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr basefont bgsound frame keygen".split())
_RAW = frozenset(("script", "style"))
_BLOCKS = frozenset("address article aside blockquote center details dialog dir div dl fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 header hr main menu nav ol p pre section table ul".split())
_HEAD = frozenset("title meta link base style script noscript".split())
_CLOSES = {
    "li": (("li",), ("ul", "ol", "menu", "dir")),
    "dt": (("dt", "dd"), ("dl",)),
    "dd": (("dt", "dd"), ("dl",)),
    "td": (("td", "th"), ("tr", "table")),
    "th": (("td", "th"), ("tr", "table")),
    "tr": (("tr", "td", "th"), ("table", "tbody", "thead", "tfoot")),
    "thead": (("thead", "tbody", "tfoot", "tr", "td", "th", "caption", "colgroup"), ("table",)),
    "tbody": (("thead", "tbody", "tfoot", "tr", "td", "th", "caption", "colgroup"), ("table",)),
    "tfoot": (("thead", "tbody", "tfoot", "tr", "td", "th", "caption", "colgroup"), ("table",)),
    "option": (("option",), ("select", "optgroup", "datalist")),
    "optgroup": (("option", "optgroup"), ("select",)),
    "a": (("a",), ("td", "th", "table", "div", "li", "body")),
    "body": (("head",), ("html",))
}


class Error(Exception):
    pass


class LxmlError(Error):
    pass


class LxmlSyntaxError(LxmlError, SyntaxError):
    pass


class XMLSyntaxError(LxmlSyntaxError):
    pass


ParseError = XMLSyntaxError


class ParserError(LxmlError):
    pass


class DocumentInvalid(LxmlError):
    pass


class XPathError(LxmlError):
    pass


class XPathEvalError(XPathError):
    pass


class XPathSyntaxError(LxmlSyntaxError, XPathError):
    pass


class SerialisationError(LxmlError):
    pass


class _Element(_base.Element):
    def __init__(self, _tag, attrib=None, nsmap=None, **extra):
        super().__init__(str(_tag) if isinstance(_tag, QName) else _tag, {_name(key): value for key, value in dict(attrib or {}, **extra).items()})
        self._parent = None
        self._own = dict(nsmap or {})
        self.sourceline = None

    def __repr__(self):
        return "<Element " + (self.tag if isinstance(self.tag, str) else "!--") + " at 0x" + format(id(self), "x") + ">"

    def __copy__(self):
        return self.__deepcopy__({})

    def __deepcopy__(self, memo):
        out = type(self)(self.tag, dict(self.attrib), self._own)
        out.text = self.text
        out.tail = self.tail
        for child in self:
            out.append(child.__deepcopy__(memo))
        return out

    def _adopt(self, child):
        if not isinstance(child, _Element):
            raise TypeError("an element is expected, got " + type(child).__name__)
        parent = child._parent
        if parent is not None:
            _base.Element.remove(parent, child)
        child._parent = self
        return child

    def append(self, child):
        super().append(self._adopt(child))

    def extend(self, children):
        for child in list(children):
            self.append(child)

    def insert(self, index, child):
        super().insert(index, self._adopt(child))

    def remove(self, child):
        super().remove(child)
        child._parent = None

    def clear(self, keep_tail=False):
        tail = self.tail
        for child in self:
            child._parent = None
        super().clear()
        if keep_tail:
            self.tail = tail

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            before = list(self)[index]
            for child in before:
                child._parent = None
            children = [self._adopt(child) for child in value]
            super().__setitem__(index, children)
            return
        before = self[index]
        self._adopt(value)
        before._parent = None
        super().__setitem__(index, value)

    def __delitem__(self, index):
        for child in list(self)[index] if isinstance(index, slice) else [self[index]]:
            child._parent = None
        super().__delitem__(index)

    def makeelement(self, _tag, attrib=None, nsmap=None, **extra):
        return type(self)(_tag, attrib, nsmap, **extra)

    def set(self, key, value):
        super().set(_name(key), str(value) if value is not None else "")

    def get(self, key, default=None):
        return super().get(_name(key), default)

    @property
    def nsmap(self):
        out = {}
        node = self
        while node is not None:
            for prefix, uri in node._own.items():
                out.setdefault(prefix, uri)
            node = node._parent
        return out

    @property
    def prefix(self):
        if not isinstance(self.tag, str) or not self.tag.startswith("{"):
            return None
        uri = self.tag[1:].partition("}")[0]
        return next((prefix for prefix, known in self.nsmap.items() if known == uri), None)

    @property
    def base(self):
        return None

    def getparent(self):
        return self._parent

    def getroottree(self):
        node = self
        while node._parent is not None:
            node = node._parent
        return _ElementTree(node)

    def index(self, child, start=0, stop=None):
        for position, item in enumerate(self):
            if item is child and position >= start and (stop is None or position < stop):
                return position
        raise ValueError("Element is not a child of this node.")

    def getchildren(self):
        return list(self)

    def _sibling(self, step):
        if self._parent is None:
            return None
        position = self._parent.index(self) + step
        return self._parent[position] if 0 <= position < len(self._parent) else None

    def getnext(self):
        return self._sibling(1)

    def getprevious(self):
        return self._sibling(-1)

    def addnext(self, element):
        parent = self._parent
        if parent is None:
            raise TypeError("Only processing instructions and comments can be siblings of the root element")
        if element._parent is not None:
            element._parent.remove(element)
        element.tail, self.tail = self.tail, None
        parent.insert(parent.index(self) + 1, element)

    def addprevious(self, element):
        parent = self._parent
        if parent is None:
            raise TypeError("Only processing instructions and comments can be siblings of the root element")
        if element._parent is not None:
            element._parent.remove(element)
        parent.insert(parent.index(self), element)

    def replace(self, before, after):
        self[self.index(before)] = after

    def iterchildren(self, tag=None, *tags, reversed=False):
        items = list(self)
        for child in items[::-1] if reversed else items:
            if _matches(child, tag, tags):
                yield child

    def itersiblings(self, tag=None, *tags, preceding=False):
        if self._parent is None:
            return
        items = list(self._parent)
        position = self._parent.index(self)
        for item in items[:position][::-1] if preceding else items[position + 1:]:
            if _matches(item, tag, tags):
                yield item

    def iterancestors(self, tag=None, *tags):
        node = self._parent
        while node is not None:
            if _matches(node, tag, tags):
                yield node
            node = node._parent

    def iter(self, tag=None, *tags):
        for node in super().iter():
            if _matches(node, tag, tags):
                yield node

    getiterator = iter

    def iterdescendants(self, tag=None, *tags):
        for node in self.iter(tag, *tags):
            if node is not self:
                yield node

    def itertext(self, tag=None, *tags, with_tail=True):
        def walk(node):
            shown = isinstance(node.tag, str) and _matches(node, tag, tags)
            if shown and node.text:
                yield node.text
            for child in node:
                yield from walk(child)
                if child.tail and shown:
                    yield child.tail
        yield from walk(self)
        if with_tail and self.tail:
            yield self.tail

    def xpath(self, _path, namespaces=None, extensions=None, smart_strings=True, **variables):
        return _evaluate(self, _path, namespaces, variables, smart_strings)

    def cssselect(self, expression, translator="html"):
        from lxml.cssselect import CSSSelector
        return CSSSelector(expression, translator=translator)(self)


class _Comment(_Element):
    def __init__(self, text=None):
        super().__init__(Comment)
        self.text = text or ""

    def __repr__(self):
        return "<!--" + str(self.text) + "-->"

    def __deepcopy__(self, memo):
        out = _Comment(self.text)
        out.tail = self.tail
        return out


class _ProcessingInstruction(_Element):
    def __init__(self, target, text=None):
        super().__init__(ProcessingInstruction)
        self.target = target
        self.text = text or ""

    def __repr__(self):
        return "<?" + self.target + " " + str(self.text) + "?>"

    def __deepcopy__(self, memo):
        out = _ProcessingInstruction(self.target, self.text)
        out.tail = self.tail
        return out


def Comment(text=None):
    return _Comment(text)


def ProcessingInstruction(target, text=None):
    return _ProcessingInstruction(target, text)


PI = ProcessingInstruction


def Element(_tag, attrib=None, nsmap=None, **extra):
    return _Element(_tag, attrib, nsmap, **extra)


def SubElement(_parent, _tag, attrib=None, nsmap=None, **extra):
    out = _parent.makeelement(_tag, attrib, nsmap, **extra)
    _parent.append(out)
    return out


def iselement(element):
    return isinstance(element, _Element)


def _name(key):
    return str(key) if isinstance(key, QName) else key


def _matches(node, tag, tags=()):
    wanted = [item for item in ((tag,) + tuple(tags)) if item is not None]
    if not wanted:
        return True
    for item in wanted:
        if isinstance(item, (tuple, list, set, frozenset)):
            if _matches(node, None, tuple(item)):
                return True
        elif item is Element:
            if isinstance(node.tag, str):
                return True
        elif callable(item):
            if node.tag is item:
                return True
        elif isinstance(node.tag, str):
            item = str(item)
            if item == "*" or item == node.tag:
                return True
            if item.startswith("{*}") and node.tag.rpartition("}")[2] == item[3:]:
                return True
            if item.endswith("}*") and node.tag.startswith(item[:-1]):
                return True
    return False


class _ElementUnicodeResult(str):
    _parent = None
    attrname = None
    is_attribute = False
    is_text = False
    is_tail = False

    def getparent(self):
        return self._parent


def _smart(node, name=None):
    out = _ElementUnicodeResult(node.string_value)
    parent = node.parent
    out._parent = getattr(parent, "value", None) if parent is not None else None
    if name is not None:
        out.is_attribute = True
        out.attrname = name
        return out
    out.is_text = True
    if out._parent is not None and out._parent.text != str(out):
        out.is_text = False
        out.is_tail = True
        out._parent = next((child for child in out._parent if child.tail == str(out)), out._parent)
    return out


def _plain(value, smart):
    from elementpath.xpath_nodes import AttributeNode, DocumentNode, ElementNode, TextNode, XPathNode
    if isinstance(value, AttributeNode):
        return _smart(value, value.name) if smart else str(value.string_value)
    if isinstance(value, TextNode):
        return _smart(value) if smart else str(value.string_value)
    if isinstance(value, DocumentNode):
        return value.value.getroot() if hasattr(value.value, "getroot") else value.value
    if isinstance(value, XPathNode):
        return value.value
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return float(value)
    return _ElementUnicodeResult(value) if smart else str(value)


def _evaluate(element, path, namespaces, variables, smart):
    from elementpath import ElementPathError, XPathContext
    from elementpath.tree_builders import build_node_tree
    from elementpath.xpath1 import XPath1Parser
    from elementpath.xpath_nodes import XPathNode
    path = str(path)
    known = {str(key): value for key, value in (namespaces or {}).items() if key}
    try:
        token = XPath1Parser(known).parse(path)
    except ElementPathError as error:
        raise XPathEvalError(str(error)) from None
    root = element
    while root._parent is not None:
        root = root._parent
    try:
        tree = build_node_tree(root, known, fragment=False)
        item = tree.tree.elements.get(element) if hasattr(tree, "tree") else None
        context = XPathContext(tree, known, item=item if item is not None else element, variables=variables or None)
        found = list(token.select(context.__copy__()))
    except ElementPathError as error:
        raise XPathEvalError(str(error)) from None
    if len(found) == 1 and not isinstance(found[0], XPathNode):
        return _plain(found[0], smart)
    out = []
    for value in found:
        value = _plain(value, smart)
        if not any(value is item for item in out[-1:]):
            out.append(value)
    return out


class XPath:
    def __init__(self, path, namespaces=None, extensions=None, regexp=True, smart_strings=True):
        self.path = path
        self.namespaces = namespaces
        self.smart = smart_strings

    def __call__(self, element, **variables):
        if isinstance(element, _ElementTree):
            element = element.getroot()
        return _evaluate(element, self.path, self.namespaces, variables, self.smart)


ETXPath = XPath


def XPathEvaluator(element, namespaces=None, **options):
    return lambda path, **variables: element.xpath(path, namespaces=namespaces, **variables)


class _ElementTree:
    def __init__(self, element=None, file=None, parser=None):
        self._root = element
        self.docinfo = DocInfo()
        if file is not None:
            self.parse(file, parser)

    def getroot(self):
        return self._root

    def _setroot(self, element):
        self._root = element

    def parse(self, source, parser=None):
        self._root = _parse(_content(source), parser or _default)
        return self._root

    def iter(self, tag=None, *tags):
        return self._root.iter(tag, *tags)

    getiterator = iter

    def find(self, path, namespaces=None):
        return self._root.find(_relative(path), namespaces)

    def findall(self, path, namespaces=None):
        return self._root.findall(_relative(path), namespaces)

    def iterfind(self, path, namespaces=None):
        return self._root.iterfind(_relative(path), namespaces)

    def findtext(self, path, default=None, namespaces=None):
        return self._root.findtext(_relative(path), default, namespaces)

    def xpath(self, _path, namespaces=None, extensions=None, smart_strings=True, **variables):
        return _evaluate(self._root, _path, namespaces, variables, smart_strings)

    def getpath(self, element):
        steps = []
        while element is not None:
            parent = element._parent
            same = [child for child in parent if child.tag == element.tag] if parent is not None else [element]
            steps.append(str(element.tag) + ("[" + str(next(index for index, child in enumerate(same) if child is element) + 1) + "]" if len(same) > 1 else ""))
            element = parent
        return "/" + "/".join(reversed(steps))

    def getelementpath(self, element):
        return self.getpath(element).partition("/")[2].partition("/")[2] or "."

    def write(self, file, encoding=None, method="xml", pretty_print=False, xml_declaration=None, with_tail=True, **options):
        data = tostring(self._root, encoding=encoding or "ASCII", method=method, pretty_print=pretty_print, xml_declaration=xml_declaration, with_tail=with_tail)
        if hasattr(file, "write"):
            file.write(data)
            return
        with open(file, "wb") as stream:
            stream.write(data if isinstance(data, bytes) else data.encode("utf-8"))


class DocInfo:
    doctype = ""
    root_name = None
    public_id = None
    system_url = None
    xml_version = "1.0"
    encoding = "UTF-8"
    standalone = None
    URL = None
    internalDTD = None


def ElementTree(element=None, file=None, parser=None):
    return _ElementTree(element, file, parser)


def _relative(path):
    return "." + path if isinstance(path, str) and path.startswith("/") else path


def _content(source):
    if hasattr(source, "read"):
        return source.read()
    if isinstance(source, str) and source.startswith(("http://", "https://")):
        import requests
        return requests.get(source, timeout=30).content
    with open(source, "rb") as file:
        return file.read()


class _Parser:
    html = False
    factory = _Element

    def __init__(self, encoding=None, remove_blank_text=False, remove_comments=False, remove_pis=False, recover=False, target=None, **options):
        self.encoding = encoding
        self.remove_blank_text = remove_blank_text
        self.remove_comments = remove_comments
        self.remove_pis = remove_pis
        self.recover = recover
        self.target = target
        self.error_log = []
        self._parts = []

    def set_element_class_lookup(self, lookup=None):
        pass

    def makeelement(self, _tag, attrib=None, nsmap=None, **extra):
        return self.factory(_tag, attrib, nsmap, **extra)

    def feed(self, data):
        self._parts.append(data)

    def close(self):
        parts, self._parts = self._parts, []
        if any(isinstance(part, bytes) for part in parts):
            return _parse(b"".join(part if isinstance(part, bytes) else part.encode("utf-8") for part in parts), self)
        return _parse("".join(parts), self)


class XMLParser(_Parser):
    pass


ETCompatXMLParser = XMLParser


class XMLPullParser(XMLParser):
    def __init__(self, events=("end",), *, tag=None, **options):
        super().__init__(**options)
        self._events = tuple(events)
        self._tag = tag
        self._found = []

    def close(self):
        root = super().close()
        self._found.extend(_walk(root, self._events, self._tag))
        return root

    def read_events(self):
        while self._found:
            yield self._found.pop(0)


class HTMLParser(_Parser):
    html = True

    def __init__(self, encoding=None, recover=True, **options):
        super().__init__(encoding=encoding, recover=recover, **options)


class XHTMLParser(XMLParser):
    pass


class _Markup(html.parser.HTMLParser):
    CDATA_CONTENT_ELEMENTS = ("script", "style")

    def __init__(self, options, fragment):
        super().__init__(convert_charrefs=True)
        self.options = options
        self.fragment = fragment
        self.root = options.factory("html")
        self.head = None
        self.body = options.factory("body") if fragment else None
        self.stack = [self.root]
        self.early = []
        self.doctype = ""
        if fragment:
            self.root.append(self.body)
            self.stack.append(self.body)

    def _place(self, tag):
        if self.body is not None:
            return
        if tag in _HEAD and self.stack[-1] is self.root:
            if self.head is None:
                self.head = self.options.factory("head")
                self.root.append(self.head)
            self.stack.append(self.head)
            return
        if tag not in _HEAD and tag not in ("html", "head", "body", "frameset") and (self.stack[-1] is self.root or self.stack[-1] is self.head):
            self.body = self.options.factory("body")
            self.root.append(self.body)
            self.stack = [self.root, self.body]

    def _close(self, names, limits):
        for position in range(len(self.stack) - 1, 0, -1):
            tag = self.stack[position].tag
            if tag in names:
                rest = [node for node in self.stack[position:] if node.tag in limits]
                if rest:
                    return
                del self.stack[position:]
                self._close(names, limits)
                return
            if tag in limits:
                return

    def handle_starttag(self, tag, attrs):
        values = {}
        for key, value in attrs:
            values.setdefault(key, value if value is not None else "")
        if tag == "html":
            for key, value in values.items():
                self.root.attrib.setdefault(key, value)
            return
        if tag == "head":
            if self.head is None and self.body is None:
                self.head = self.options.factory("head", values)
                self.root.append(self.head)
                self.stack = [self.root, self.head]
            return
        if tag == "body":
            if self.body is None:
                self.body = self.options.factory("body", values)
                self.root.append(self.body)
                self.stack = [self.root, self.body]
            else:
                for key, value in values.items():
                    self.body.attrib.setdefault(key, value)
            return
        self._place(tag)
        if tag in _BLOCKS:
            self._close(("p",), ("td", "th", "table", "button", "object", "body"))
        if re.fullmatch("h[1-6]", tag):
            self._close(("h1", "h2", "h3", "h4", "h5", "h6"), ("div", "td", "th", "li", "section", "article", "body"))
        rule = _CLOSES.get(tag)
        if rule is not None:
            self._close(*rule)
        element = self.options.factory(tag, values)
        element.sourceline = self.getpos()[0]
        self.stack[-1].append(element)
        if tag not in _VOID:
            self.stack.append(element)
        elif self.stack[-1] is self.head and self.body is None:
            self.stack.pop()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID and self.stack[-1].tag == tag:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in ("html", "body") or tag in _VOID and tag != "br":
            if tag == "p":
                self.handle_starttag("p", [])
            return
        for position in range(len(self.stack) - 1, 0, -1):
            node = self.stack[position]
            if node.tag == tag:
                if node is self.body:
                    return
                del self.stack[position:]
                if not self.stack:
                    self.stack = [self.root]
                return
            if node.tag in ("td", "th", "table") and tag not in ("table", "tr", "tbody", "thead", "tfoot", "td", "th"):
                return

    def handle_data(self, data):
        if self.body is None and self.stack[-1] in (self.root, self.head) and not data.strip():
            return
        if self.body is None and self.stack[-1].tag in ("html", "head"):
            self._place("p")
            self.handle_starttag("p", [])
        if self.options.remove_blank_text and not data.strip():
            return
        node = self.stack[-1]
        if len(node):
            node[-1].tail = (node[-1].tail or "") + data
        else:
            node.text = (node.text or "") + data

    def handle_comment(self, data):
        if self.options.remove_comments:
            return
        if self.body is None and self.head is None:
            self.early.append(data)
            return
        self.stack[-1].append(_Comment(data))

    def handle_decl(self, declaration):
        self.doctype = "<!" + declaration + ">"


def _decode(data, encoding=None):
    if isinstance(data, str):
        return data
    data = bytes(data)
    for mark, name in ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
        if data.startswith(mark):
            return data[len(mark):].decode(name, "replace")
    if not encoding:
        found = re.search(rb"<meta[^>]+charset\s*=\s*[\"']?([\w-]+)|<\?xml[^>]+encoding\s*=\s*[\"']([\w-]+)", data[:4096], re.I)
        encoding = (found.group(1) or found.group(2)).decode() if found else "utf-8"
    try:
        return data.decode(encoding)
    except (LookupError, UnicodeDecodeError):
        return data.decode("utf-8" if str(encoding).lower() != "utf-8" else "latin-1", "replace")


def _markup(data, parser, fragment=False):
    text = _decode(data, parser.encoding)
    if not text.strip():
        raise ParserError("Document is empty")
    builder = _Markup(parser, fragment)
    builder.feed(text)
    builder.close()
    builder.root._doctype = builder.doctype
    return builder.root


class _Names:
    def __init__(self, parser):
        self.pending = {}
        factory = parser.factory

        def element(tag, attrib=None):
            out = factory(tag, attrib or {}, self.pending)
            self.pending = {}
            return out
        self.builder = _base.TreeBuilder(element_factory=element, comment_factory=_Comment, pi_factory=_ProcessingInstruction, insert_comments=not parser.remove_comments, insert_pis=not parser.remove_pis)
        for name in ("start", "end", "data", "comment", "pi"):
            setattr(self, name, getattr(self.builder, name))

    def start_ns(self, prefix, uri):
        self.pending[prefix or None] = uri

    def close(self):
        return self.builder.close()


def _tidy(root):
    for node in list(root.iter()):
        if len(node):
            if node.text is not None and not node.text.strip():
                node.text = None
            for child in node:
                if child.tail is not None and not child.tail.strip():
                    child.tail = None
    return root


def _salvage(data, parser):
    loose = HTMLParser(encoding=parser.encoding)
    loose.factory = parser.factory
    try:
        body = _markup(data, loose, True)[0]
    except ParserError:
        return None
    root = next((child for child in body if isinstance(child.tag, str)), None)
    if root is not None:
        body.remove(root)
        root.tail = None
    return root


def _parse(data, parser):
    if parser.html:
        root = _markup(data, parser)
    else:
        if isinstance(data, str):
            data = re.sub(r"^(\s*<\?xml[^>]*?)\s+encoding\s*=\s*([\"'])[^\"']*\2", r"\1", data)
        worker = _base.XMLParser(target=_Names(parser), encoding=parser.encoding)
        try:
            worker.feed(data)
            root = worker.close()
        except _base.ParseError as error:
            root = _salvage(data, parser) if parser.recover else None
            if root is None:
                failure = XMLSyntaxError(str(error))
                failure.lineno, failure.offset = error.position
                failure.position = error.position
                failure.code = error.code
                raise failure from None
        if parser.remove_blank_text:
            _tidy(root)
    if parser.target is not None:
        return _replay(root, parser.target)
    return root


def _replay(root, target):
    import inspect
    data = getattr(target, "data", None) or (lambda text: None)
    try:
        named = len(inspect.signature(target.start).parameters) > 2
    except (TypeError, ValueError):
        named = False
    declared = getattr(root, "_doctype", "")
    if declared and hasattr(target, "doctype"):
        found = re.match(r"<!doctype\s+(\S+?)(?:\s+public\s+([\"'])(.*?)\2)?(?:\s+system)?(?:\s*([\"'])(.*?)\4)?\s*>", declared, re.I | re.S)
        if found:
            target.doctype(found.group(1), found.group(3), found.group(5))
    pending = [(root, False)]
    while pending:
        node, leaving = pending.pop()
        if leaving:
            target.end(node.tag)
        elif isinstance(node, _Comment):
            if hasattr(target, "comment"):
                target.comment(node.text)
        elif isinstance(node, _ProcessingInstruction):
            if hasattr(target, "pi"):
                target.pi(node.target, node.text)
        else:
            target.start(node.tag, dict(node.attrib), dict(node._own)) if named else target.start(node.tag, dict(node.attrib))
            if node.text:
                data(node.text)
            pending.append((node, True))
            pending.extend((child, False) for child in reversed(node))
            continue
        if node is not root and node.tail:
            data(node.tail)
    return target.close() if hasattr(target, "close") else None


_default = XMLParser()


def set_default_parser(parser=None):
    global _default
    _default = parser or XMLParser()


def get_default_parser():
    return _default


def fromstring(text, parser=None, base_url=None):
    parser = parser or _default
    if isinstance(text, str) and not parser.html and re.match(r"\s*<\?xml[^>]*encoding\s*=", text):
        raise ValueError("Unicode strings with encoding declaration are not supported. Please use bytes input or XML fragments without declaration.")
    return _parse(text, parser)


def XML(text, parser=None, base_url=None):
    return fromstring(text, parser)


def HTML(text, parser=None, base_url=None):
    return _parse(text, parser or HTMLParser())


def fromstringlist(strings, parser=None):
    return fromstring("".join(strings), parser)


def XMLID(text, parser=None, base_url=None):
    root = fromstring(text, parser)
    return root, {node.get("id"): node for node in root.iter() if isinstance(node.tag, str) and node.get("id")}


def parse(source, parser=None, base_url=None):
    return _ElementTree(None, source, parser)


def _walk(root, events, tag=None):
    if "start" in events and _matches(root, tag):
        yield "start", root
    for child in list(root):
        yield from _walk(child, events, tag)
    kind = "comment" if isinstance(root, _Comment) else "pi" if isinstance(root, _ProcessingInstruction) else "end"
    if kind in events and (kind != "end" or _matches(root, tag)):
        yield kind, root


def iterparse(source, events=("end",), *, tag=None, html=False, **options):
    parser = HTMLParser(**options) if html else XMLParser(**options)
    return _walk(_parse(_content(source), parser), tuple(events), tag)


def iterwalk(element, events=("end",), tag=None):
    return _walk(element.getroot() if isinstance(element, _ElementTree) else element, tuple(events), tag)


def _escape(text, attribute=False):
    text = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.replace('"', "&quot;").replace("\n", "&#10;").replace("\t", "&#9;").replace("\r", "&#13;") if attribute else text


class CDATA(str):
    pass


def _qualify(name, scope, fresh, attribute=False):
    if not name.startswith("{"):
        return name
    uri, _, local = name[1:].partition("}")
    if uri == _XML:
        return "xml:" + local
    for prefix, known in scope.items():
        if known == uri and not (attribute and prefix is None):
            return local if prefix is None else prefix + ":" + local
    prefix = _base._namespace_map.get(uri)
    if prefix is None or prefix in scope:
        index = 0
        while "ns" + str(index) in scope:
            index += 1
        prefix = "ns" + str(index)
    scope[prefix] = uri
    fresh[prefix] = uri
    return prefix + ":" + local


def _write(node, out, method, scope, tail, depth, pretty):
    if isinstance(node, _Comment):
        out.append("<!--" + str(node.text or "") + "-->")
    elif isinstance(node, _ProcessingInstruction):
        out.append("<?" + node.target + (" " + node.text if node.text else "") + "?>")
    else:
        scope = dict(scope)
        fresh = {}
        for prefix, uri in node._own.items():
            if scope.get(prefix) != uri:
                scope[prefix] = uri
                fresh[prefix] = uri
        name = _qualify(node.tag, scope, fresh)
        attributes = [(_qualify(key, scope, fresh, True), value) for key, value in node.attrib.items()]
        out.append("<" + name)
        for prefix, uri in fresh.items():
            out.append(" xmlns" + (":" + prefix if prefix else "") + '="' + _escape(uri, True) + '"')
        for key, value in attributes:
            if method == "html":
                out.append(" " + key + ('="' + str(value).replace("&", "&amp;").replace('"', "&quot;") + '"' if value != "" or key not in ("checked", "disabled", "selected", "readonly", "multiple", "defer", "async") else ""))
            else:
                out.append(" " + key + '="' + _escape(value, True) + '"')
        children = list(node)
        inner = pretty and children and not (node.text and node.text.strip()) and not any(child.tail and child.tail.strip() for child in children)
        if method == "html":
            out.append(">")
            if node.tag in _VOID and not children and not node.text:
                closing = ""
            else:
                closing = "</" + name + ">"
        elif not children and not node.text and node.text != "":
            out.append("/>")
            closing = ""
        else:
            out.append(">")
            closing = "</" + name + ">"
        if node.text:
            if isinstance(node.text, CDATA):
                out.append("<![CDATA[" + node.text + "]]>")
            else:
                out.append(node.text if method == "html" and node.tag in _RAW else _escape(node.text))
        for child in children:
            if inner:
                out.append("\n" + "  " * (depth + 1))
            _write(child, out, method, scope, not inner, depth + 1, inner)
        if inner:
            out.append("\n" + "  " * depth)
        out.append(closing)
    if tail and node.tail:
        out.append(_escape(node.tail))


def tostring(element, encoding=None, method="xml", xml_declaration=None, pretty_print=False, with_tail=True, standalone=None, doctype=None, **options):
    if isinstance(element, _ElementTree):
        element = element.getroot()
    if not isinstance(element, _Element):
        raise TypeError("Type '" + type(element).__name__ + "' cannot be serialized.")
    if method == "text":
        text = "".join(element.itertext(with_tail=with_tail))
    else:
        out = []
        _write(element, out, method, {}, with_tail, 0, pretty_print)
        text = (doctype + "\n" if doctype else "") + "".join(out) + ("\n" if pretty_print else "")
    if encoding is str or encoding == "unicode":
        return text
    name = str(encoding or "ASCII")
    if xml_declaration or (xml_declaration is None and method == "xml" and name.upper() not in ("ASCII", "UTF-8", "UTF8", "US-ASCII")):
        text = "<?xml version='1.0' encoding='" + name + "'" + ("" if standalone is None else " standalone='" + ("yes" if standalone else "no") + "'") + "?>\n" + text
    return text.encode(name, "xmlcharrefreplace")


def tounicode(element, method="xml", pretty_print=False, with_tail=True, doctype=None):
    return tostring(element, "unicode", method, None, pretty_print, with_tail, None, doctype)


def tostringlist(element, *args, **options):
    return [tostring(element, *args, **options)]


def dump(element, pretty_print=True, with_tail=True):
    print(tounicode(element, pretty_print=pretty_print, with_tail=with_tail))


def indent(tree, space="  ", level=0):
    _base.indent(tree.getroot() if isinstance(tree, _ElementTree) else tree, space, level)


def register_namespace(prefix, uri):
    _base.register_namespace(prefix, uri)


def cleanup_namespaces(tree, top_nsmap=None, keep_ns_prefixes=None):
    root = tree.getroot() if isinstance(tree, _ElementTree) else tree
    used = set()
    for node in root.iter():
        for name in ([node.tag] if isinstance(node.tag, str) else []) + list(node.attrib):
            if name.startswith("{"):
                used.add(name[1:].partition("}")[0])
    for node in root.iter():
        node._own = {prefix: uri for prefix, uri in node._own.items() if uri in used or prefix in (keep_ns_prefixes or ())}
    root._own.update(top_nsmap or {})


def _unwrap(node):
    parent = node._parent
    position = parent.index(node)
    before = parent[position - 1] if position else None
    children = list(node)

    def add(text):
        if not text:
            return
        if before is None:
            parent.text = (parent.text or "") + text
        else:
            before.tail = (before.tail or "") + text
    add(node.text)
    tail = node.tail
    parent.remove(node)
    for offset, child in enumerate(children):
        parent.insert(position + offset, child)
    if children:
        children[-1].tail = (children[-1].tail or "") + (tail or "") or None
    else:
        add(tail)


def _discard(node, with_tail=False):
    parent = node._parent
    position = parent.index(node)
    if node.tail and not with_tail:
        if position:
            parent[position - 1].tail = (parent[position - 1].tail or "") + node.tail
        else:
            parent.text = (parent.text or "") + node.tail
        node.tail = None
    parent.remove(node)


def strip_tags(tree, *names):
    root = tree.getroot() if isinstance(tree, _ElementTree) else tree
    for node in [node for node in root.iter(*names) if node is not root]:
        _unwrap(node)


def strip_elements(tree, *names, with_tail=True):
    root = tree.getroot() if isinstance(tree, _ElementTree) else tree
    for node in [node for node in root.iter(*names) if node is not root]:
        if node._parent is not None:
            _discard(node, with_tail)


def strip_attributes(tree, *names):
    root = tree.getroot() if isinstance(tree, _ElementTree) else tree
    for node in root.iter():
        for name in names:
            node.attrib.pop(name, None)


def adopt_external_document(*args):
    raise NotImplementedError("libxml2 documents are not available")


def __getattr__(name):
    if name in ("XSLT", "XMLSchema", "RelaxNG", "DTD", "Schematron"):
        raise AttributeError("lxml.etree." + name + " is not available on iOS")
    raise AttributeError("module 'lxml.etree' has no attribute '" + name + "'")
