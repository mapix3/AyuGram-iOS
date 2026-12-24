import base64
import os
import struct
import threading
import urllib.parse

import _ayu
import _ayu_fs
import _ayu_jlang
import _ayu_threads
from _ayu_java import ArrayList, HashMap, HashSet, JavaObject, implements, is_phantom, java_enum, notify, phantom, provide, real, register
from _ayu_jlang import IOException, InputStream, OutputStream


def octets(value):
    if isinstance(value, str):
        return value.encode("utf-8")
    if isinstance(value, ByteString):
        return value._data
    if isinstance(value, _ayu_jlang.File):
        return _ayu_fs.read_bytes(str(value))
    if isinstance(value, _ayu_jlang.ByteBuffer):
        return value._rest()
    if isinstance(value, (list, tuple)):
        return bytes(int(item) & 255 for item in value)
    return bytes(value) if isinstance(value, (bytes, bytearray)) else _ayu_jlang._source_bytes(value)


class Builder(JavaObject):
    def _keep(self, *args):
        return self


def _companion(cls, **members):
    holder = provide(cls._path + ".Companion", None, **{name: staticmethod(value) for name, value in members.items()})
    cls.Companion = holder
    return cls


class MediaType(JavaObject):
    _path = "okhttp3.MediaType"

    def __init__(self, text):
        self._text = str(text)
        kind, *rest = self._text.split(";")
        self._kind = kind.strip().lower().partition("/")
        self._extra = {}
        for part in rest:
            name, _, value = part.partition("=")
            self._extra[name.strip().lower()] = value.strip().strip('"')

    @staticmethod
    def parse(text):
        return MediaType(text) if "/" in str(text) else None

    @staticmethod
    def get(text):
        if "/" not in str(text):
            raise phantom("java.lang.IllegalArgumentException")('No subtype found for: "' + str(text) + '"')
        return MediaType(text)

    def type(self):
        return self._kind[0]

    def subtype(self):
        return self._kind[2]

    def charset(self, default=None):
        return phantom("java.nio.charset.Charset").forName(self._extra["charset"]) if "charset" in self._extra else default

    def parameter(self, name):
        return self._extra.get(str(name).lower())

    def toString(self):
        return self._text

    def __eq__(self, other):
        return isinstance(other, MediaType) and other._text == self._text

    def __hash__(self):
        return hash(self._text)


_companion(MediaType, parse=MediaType.parse, get=MediaType.get)


class Headers(JavaObject):
    _path = "okhttp3.Headers"

    def __init__(self, pairs=()):
        self._pairs = [(str(name), str(value)) for name, value in pairs]

    @staticmethod
    def of(*values):
        if len(values) == 1 and isinstance(values[0], dict):
            return Headers(values[0].items())
        if len(values) == 1 and isinstance(values[0], (list, tuple)):
            values = values[0]
        return Headers(zip(values[::2], values[1::2]))

    def get(self, name):
        name = str(name).lower()
        return next((value for key, value in reversed(self._pairs) if key.lower() == name), None)

    def values(self, name):
        name = str(name).lower()
        return ArrayList([value for key, value in self._pairs if key.lower() == name])

    def names(self):
        return HashSet([key for key, value in self._pairs])

    def name(self, index):
        return self._pairs[int(index)][0]

    def value(self, index):
        return self._pairs[int(index)][1]

    def size(self):
        return len(self._pairs)

    def toMultimap(self):
        out = HashMap()
        for name, value in self._pairs:
            out.setdefault(name.lower(), ArrayList()).append(value)
        return out

    def newBuilder(self):
        return HeadersBuilder(self._pairs)

    def toString(self):
        return "".join(name + ": " + value + "\n" for name, value in self._pairs)

    def __len__(self):
        return len(self._pairs)

    def __iter__(self):
        return iter([phantom("kotlin.Pair")(name, value) for name, value in self._pairs])


class HeadersBuilder(Builder):
    _path = "okhttp3.Headers.Builder"

    def __init__(self, pairs=()):
        self._pairs = list(pairs)

    def add(self, name, value=None):
        if value is None:
            name, _, value = str(name).partition(":")
        self._pairs.append((str(name).strip(), str(value).strip()))
        return self

    addUnsafeNonAscii = add

    def set(self, name, value):
        self.removeAll(name)
        return self.add(name, value)

    def removeAll(self, name):
        self._pairs = [item for item in self._pairs if item[0].lower() != str(name).lower()]
        return self

    def addAll(self, other):
        self._pairs.extend(other._pairs)
        return self

    def get(self, name):
        return Headers(self._pairs).get(name)

    def build(self):
        return Headers(self._pairs)


Headers.Builder = HeadersBuilder
_companion(Headers, of=Headers.of)


class HttpUrl(JavaObject):
    _path = "okhttp3.HttpUrl"

    def __init__(self, text):
        parts = urllib.parse.urlsplit(str(text).strip())
        self._parts = parts._replace(path=urllib.parse.quote(parts.path, safe="%!$&'()*+,;=:@/"), query=urllib.parse.quote(parts.query, safe="%!$&'()*+,;=:@/?[]{}|\\^`"))
        self._text = urllib.parse.urlunsplit(self._parts)

    @staticmethod
    def parse(text):
        try:
            found = HttpUrl(text)
            return found if found._parts.scheme.lower() in ("http", "https") and found._parts.hostname else None
        except ValueError:
            return None

    @staticmethod
    def get(text):
        found = HttpUrl.parse(getattr(text, "toString", lambda: text)() if not isinstance(text, str) else text)
        if found is None:
            raise phantom("java.lang.IllegalArgumentException")("Expected URL scheme 'http' or 'https' but no scheme was found for " + str(text)[:80])
        return found

    def scheme(self):
        return self._parts.scheme.lower()

    def isHttps(self):
        return self.scheme() == "https"

    def host(self):
        return self._parts.hostname

    def port(self):
        return self._parts.port or (443 if self.isHttps() else 80)

    def encodedPath(self):
        return self._parts.path or "/"

    def pathSegments(self):
        return ArrayList([urllib.parse.unquote(item) for item in self.encodedPath().split("/")[1:]])

    def encodedQuery(self):
        return self._parts.query or None

    def query(self):
        return urllib.parse.unquote(self._parts.query) or None

    def _pairs(self):
        return urllib.parse.parse_qsl(self._parts.query, keep_blank_values=True)

    def queryParameter(self, name):
        return next((value for key, value in self._pairs() if key == str(name)), None)

    def queryParameterValues(self, name):
        return ArrayList([value for key, value in self._pairs() if key == str(name)])

    def queryParameterNames(self):
        return HashSet([key for key, value in self._pairs()])

    def querySize(self):
        return len(self._pairs())

    def fragment(self):
        return self._parts.fragment or None

    def resolve(self, link):
        return HttpUrl.parse(urllib.parse.urljoin(self._text, str(link)))

    def newBuilder(self, link=None):
        return HttpUrlBuilder(self if link is None else self.resolve(link))

    def url(self):
        return phantom("java.net.URL")(self.toString())

    def uri(self):
        return phantom("java.net.URI")(self.toString())

    def toString(self):
        return urllib.parse.urlunsplit((self._parts.scheme, self._parts.netloc, self._parts.path or "/", self._parts.query, self._parts.fragment))

    def __eq__(self, other):
        return isinstance(other, HttpUrl) and other.toString() == self.toString()

    def __hash__(self):
        return hash(self.toString())


class HttpUrlBuilder(Builder):
    _path = "okhttp3.HttpUrl.Builder"

    def __init__(self, source=None):
        parts = source._parts if source is not None else urllib.parse.urlsplit("https:")
        self._scheme = parts.scheme
        self._host = parts.hostname or ""
        self._port = parts.port
        self._paths = parts.path.split("/")[1:] if parts.path else []
        self._query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        self._fragment = parts.fragment

    def scheme(self, value):
        self._scheme = str(value)
        return self

    def host(self, value):
        self._host = str(value)
        return self

    def port(self, value):
        self._port = int(value)
        return self

    def _append(self, value, encoded):
        if self._paths and self._paths[-1] == "":
            self._paths.pop()
        self._paths.append(str(value) if encoded else urllib.parse.quote(str(value), safe="!$&'()*+,;=:@"))
        return self

    def addPathSegment(self, value):
        return self._append(value, False)

    def addEncodedPathSegment(self, value):
        return self._append(value, True)

    def addPathSegments(self, value):
        for part in str(value).split("/"):
            self._append(part, False) if part else self._paths.append("")
        return self

    def encodedPath(self, value):
        self._paths = str(value).split("/")[1:]
        return self

    def addQueryParameter(self, name, value):
        self._query.append((str(name), None if value is None else str(value)))
        return self

    def addEncodedQueryParameter(self, name, value):
        return self.addQueryParameter(urllib.parse.unquote_plus(str(name)), None if value is None else urllib.parse.unquote_plus(str(value)))

    def removeAllQueryParameters(self, name):
        self._query = [item for item in self._query if item[0] != str(name)]
        return self

    def setQueryParameter(self, name, value):
        return self.removeAllQueryParameters(name).addQueryParameter(name, value)

    def query(self, value):
        self._query = urllib.parse.parse_qsl(str(value or ""), keep_blank_values=True)
        return self

    encodedQuery = query

    def fragment(self, value):
        self._fragment = str(value or "")
        return self

    def build(self):
        if not self._host:
            raise phantom("java.lang.IllegalStateException")("host == null")
        query = "&".join(urllib.parse.quote(name, safe="!$'()*,;:@/?-._~") + ("" if value is None else "=" + urllib.parse.quote(value, safe="!$'()*,;:@/?-._~")) for name, value in self._query)
        host = "[" + self._host + "]" if ":" in self._host else self._host
        return HttpUrl(urllib.parse.urlunsplit((self._scheme, host + (":" + str(self._port) if self._port else ""), "/" + "/".join(self._paths), query, self._fragment)))

    def toString(self):
        return self.build().toString()


HttpUrl.Builder = HttpUrlBuilder
_companion(HttpUrl, parse=HttpUrl.parse, get=HttpUrl.get)


class RequestBody(JavaObject):
    _path = "okhttp3.RequestBody"
    _data = b""
    _kind = None

    @staticmethod
    def create(*args):
        out = RequestBody()
        values = list(args)
        kind = next((item for item in values if isinstance(item, MediaType)), None)
        content = next((item for item in values if item is not None and not isinstance(item, (MediaType, int)) and not is_phantom(item)), b"")
        out._kind = kind
        out._data = octets(content)
        numbers = [item for item in values if isinstance(item, int) and not isinstance(item, bool)]
        if len(numbers) == 2:
            out._data = out._data[numbers[0]:numbers[0] + numbers[1]]
        if isinstance(content, str) and kind is not None and kind.charset() is None:
            out._kind = MediaType(kind.toString() + "; charset=utf-8")
        return out

    def contentType(self):
        return self._kind

    def contentLength(self):
        return len(self._data)

    def writeTo(self, sink):
        sink.write(self._data)


_companion(RequestBody, create=RequestBody.create)


def body_bytes(body):
    if body is None or is_phantom(body):
        return None
    if type(body).writeTo is RequestBody.writeTo:
        return body._data
    sink = Buffer()
    body.writeTo(sink)
    return bytes(sink._data)


class FormBody(RequestBody):
    _path = "okhttp3.FormBody"

    def __init__(self, pairs=()):
        self._pairs = list(pairs)
        self._kind = MediaType("application/x-www-form-urlencoded")
        self._data = "&".join(name + "=" + value for name, value in self._pairs).encode("ascii")

    def size(self):
        return len(self._pairs)

    def encodedName(self, index):
        return self._pairs[int(index)][0]

    def encodedValue(self, index):
        return self._pairs[int(index)][1]

    def name(self, index):
        return urllib.parse.unquote_plus(self.encodedName(index))

    def value(self, index):
        return urllib.parse.unquote_plus(self.encodedValue(index))


class FormBuilder(Builder):
    _path = "okhttp3.FormBody.Builder"

    def __init__(self, *args):
        self._pairs = []

    def add(self, name, value):
        self._pairs.append((urllib.parse.quote_plus(str(name), safe="*-._"), urllib.parse.quote_plus(str(value), safe="*-._")))
        return self

    def addEncoded(self, name, value):
        self._pairs.append((str(name), str(value)))
        return self

    def build(self):
        return FormBody(self._pairs)


FormBody.Builder = FormBuilder


class Part(JavaObject):
    _path = "okhttp3.MultipartBody.Part"

    def __init__(self, headers, body):
        self._headers = headers
        self._body = body

    @staticmethod
    def create(*args):
        return Part(args[0] if len(args) > 1 else None, args[-1])

    @staticmethod
    def createFormData(name, second, body=None):
        quote = lambda text: '"' + str(text).replace("\n", "%0A").replace("\r", "%0D").replace('"', "%22") + '"'
        text = "form-data; name=" + quote(name)
        if body is None and not isinstance(second, RequestBody):
            return Part(Headers([("Content-Disposition", text)]), RequestBody.create(str(second)))
        return Part(Headers([("Content-Disposition", text + ("; filename=" + quote(second) if real(second) is not None else ""))]), body)

    def headers(self):
        return self._headers

    def body(self):
        return self._body


class MultipartBody(RequestBody):
    _path = "okhttp3.MultipartBody"
    MIXED = MediaType("multipart/mixed")
    ALTERNATIVE = MediaType("multipart/alternative")
    DIGEST = MediaType("multipart/digest")
    PARALLEL = MediaType("multipart/parallel")
    FORM = MediaType("multipart/form-data")
    Part = Part

    def __init__(self, boundary, kind, parts):
        self._boundary = boundary
        self._parts = parts
        self._kind = MediaType(kind.toString() + "; boundary=" + boundary)
        out = bytearray()
        for part in parts:
            out += b"--" + boundary.encode() + b"\r\n"
            for name, value in part._headers._pairs if part._headers is not None else ():
                out += (name + ": " + value + "\r\n").encode("utf-8")
            data = body_bytes(part._body) or b""
            if part._body.contentType() is not None:
                out += ("Content-Type: " + part._body.contentType().toString() + "\r\n").encode("utf-8")
            out += ("Content-Length: " + str(len(data)) + "\r\n\r\n").encode("ascii") + data + b"\r\n"
        self._data = bytes(out + b"--" + boundary.encode() + b"--\r\n")

    def boundary(self):
        return self._boundary

    def size(self):
        return len(self._parts)

    def part(self, index):
        return self._parts[int(index)]

    def parts(self):
        return ArrayList(self._parts)


class MultipartBuilder(Builder):
    _path = "okhttp3.MultipartBody.Builder"

    def __init__(self, boundary=None):
        self._boundary = str(boundary or os.urandom(16).hex())
        self._kind = MultipartBody.MIXED
        self._parts = []

    def setType(self, kind):
        self._kind = kind
        return self

    def addPart(self, *args):
        self._parts.append(args[0] if isinstance(args[0], Part) else Part.create(*args))
        return self

    def addFormDataPart(self, name, second, body=None):
        self._parts.append(Part.createFormData(name, second, body))
        return self

    def build(self):
        if not self._parts:
            raise phantom("java.lang.IllegalStateException")("Multipart body must have at least one part.")
        return MultipartBody(self._boundary, self._kind, list(self._parts))


MultipartBody.Builder = MultipartBuilder


class CacheControl(JavaObject):
    _path = "okhttp3.CacheControl"

    def __init__(self, text=""):
        self._text = text

    def toString(self):
        return self._text


CacheControl.FORCE_NETWORK = CacheControl("no-cache")
CacheControl.FORCE_CACHE = CacheControl("only-if-cached")


class CacheControlBuilder(Builder):
    _path = "okhttp3.CacheControl.Builder"

    def __init__(self):
        self._parts = []

    def noCache(self):
        self._parts.append("no-cache")
        return self

    def noStore(self):
        self._parts.append("no-store")
        return self

    def maxAge(self, value, unit=None):
        self._parts.append("max-age=" + str(int(_ayu_threads.seconds(value, unit))))
        return self

    maxStale = minFresh = onlyIfCached = noTransform = immutable = Builder._keep

    def build(self):
        return CacheControl(", ".join(self._parts))


CacheControl.Builder = CacheControlBuilder


class Request(JavaObject):
    _path = "okhttp3.Request"

    def __init__(self, url, method="GET", headers=None, body=None, tags=None):
        self._url, self._method, self._headers, self._body, self._tags = url, method, headers or Headers(), body, tags or {}

    def url(self):
        return self._url

    def method(self):
        return self._method

    def headers(self, name=None):
        return self._headers if name is None else self._headers.values(name)

    def header(self, name):
        return self._headers.get(name)

    def body(self):
        return self._body

    def tag(self, *args):
        return next(iter(self._tags.values()), None)

    def isHttps(self):
        return self._url.isHttps()

    def newBuilder(self):
        out = RequestBuilder()
        out._url, out._method, out._pairs, out._body, out._tags = self._url, self._method, list(self._headers._pairs), self._body, dict(self._tags)
        return out

    def toString(self):
        return "Request{method=" + self._method + ", url=" + self._url.toString() + "}"


class RequestBuilder(HeadersBuilder):
    _path = "okhttp3.Request.Builder"

    def __init__(self):
        super().__init__()
        self._url = None
        self._method = "GET"
        self._body = None
        self._tags = {}

    def url(self, value):
        text = value.toString() if hasattr(value, "toString") else str(value)
        text = "http" + text[2:] if text[:3].lower() == "ws:" else "https" + text[3:] if text[:4].lower() == "wss:" else text
        self._url = value if isinstance(value, HttpUrl) else HttpUrl.get(text)
        return self

    def header(self, name, value):
        return self.set(name, value)

    def addHeader(self, name, value):
        return self.add(name, value)

    def removeHeader(self, name):
        return self.removeAll(name)

    def headers(self, value):
        self._pairs = list(value._pairs)
        return self

    def cacheControl(self, value):
        return self.set("Cache-Control", value.toString()) if value.toString() else self.removeAll("Cache-Control")

    def method(self, name, body=None):
        self._method, self._body = str(name).upper(), real(body)
        return self

    def get(self, *args):
        return self.method("GET")

    def head(self):
        return self.method("HEAD")

    def post(self, body):
        return self.method("POST", body)

    def put(self, body):
        return self.method("PUT", body)

    def patch(self, body):
        return self.method("PATCH", body)

    def delete(self, body=None):
        return self.method("DELETE", body)

    def tag(self, *args):
        self._tags[str(args[0]) if len(args) > 1 else ""] = args[-1]
        return self

    def build(self):
        if self._url is None:
            raise phantom("java.lang.IllegalStateException")("url == null")
        return Request(self._url, self._method, Headers(self._pairs), self._body, dict(self._tags))


Request.Builder = RequestBuilder


class ResponseBody(JavaObject):
    _path = "okhttp3.ResponseBody"

    def __init__(self, data=b"", kind=None, answer=None):
        self._data = data
        self._kind = kind
        self._answer = answer

    @staticmethod
    def create(*args):
        kind = next((item for item in args if isinstance(item, MediaType)), None)
        content = next((item for item in args if item is not None and not isinstance(item, (MediaType, int))), b"")
        return ResponseBody(octets(content), kind)

    def _all(self):
        if self._answer is not None:
            answer, self._answer = self._answer, None
            try:
                self._data = answer.content
            except Exception as error:
                raise fault(error) from None
            finally:
                answer.close()
        return self._data

    def bytes(self):
        return self._all()

    def string(self):
        data = self._all()
        charset = (self._kind._extra.get("charset") if self._kind is not None else None) or "utf-8"
        for mark, name in ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
            if data.startswith(mark):
                data, charset = data[len(mark):], name
                break
        try:
            return data.decode(charset, "replace")
        except LookupError:
            return data.decode("utf-8", "replace")

    def byteStream(self):
        return _AnswerStream(self) if self._answer is not None else InputStream(self._data)

    def charStream(self):
        return phantom("java.io.InputStreamReader")(self.byteStream())

    def source(self):
        out = Buffer()
        out._data = bytearray(self._all())
        return out

    def byteString(self):
        return ByteString(self._all())

    def contentType(self):
        return self._kind

    def contentLength(self):
        if self._answer is not None:
            length = self._answer.headers.get("Content-Length", "")
            return int(length) if length.isdigit() and not self._answer.headers.get("Content-Encoding") else -1
        return len(self._data)

    def close(self):
        if self._answer is not None:
            self._answer.close()
            self._answer = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class _AnswerStream(InputStream):
    _live = True

    def __init__(self, owner):
        super().__init__(b"")
        self._owner = owner
        self._parts = owner._answer.iter_content(65536)

    def _fill(self, size):
        while len(self.data) - self.at < size:
            try:
                chunk = next(self._parts, b"")
            except Exception as error:
                raise fault(error) from None
            if not chunk:
                break
            self.data = self.data[self.at:] + chunk
            self.at = 0

    def read(self, target=None, offset=0, count=None):
        self._fill(1)
        return super().read(target, offset, count)

    def readAllBytes(self):
        self._fill(1 << 62)
        return super().readAllBytes()

    def readNBytes(self, count):
        self._fill(int(count))
        return super().readNBytes(count)

    def available(self):
        return len(self.data) - self.at

    def close(self):
        self._owner.close()


class Response(JavaObject):
    _path = "okhttp3.Response"

    def __init__(self, request=None, code=200, message="", headers=None, body=None, protocol=None, prior=None):
        self._request, self._code, self._message, self._headers, self._body, self._protocol, self._prior = request, code, message, headers or Headers(), body, protocol, prior
        self._times = (0, 0)

    def request(self):
        return self._request

    def code(self):
        return self._code

    def message(self):
        return self._message

    def isSuccessful(self):
        return 200 <= self._code < 300

    def isRedirect(self):
        return self._code in (300, 301, 302, 303, 307, 308)

    def headers(self, name=None):
        return self._headers if name is None else self._headers.values(name)

    def header(self, name, default=None):
        found = self._headers.get(name)
        return default if found is None else found

    def body(self):
        return self._body

    def peekBody(self, count):
        return ResponseBody(self._body._all()[:int(count)], self._body._kind)

    def protocol(self):
        return self._protocol or Protocol.HTTP_1_1

    def priorResponse(self):
        return self._prior

    def networkResponse(self):
        return self

    def cacheResponse(self):
        return None

    def cacheControl(self):
        return CacheControl(self._headers.get("Cache-Control") or "")

    def sentRequestAtMillis(self):
        return self._times[0]

    def receivedResponseAtMillis(self):
        return self._times[1]

    def newBuilder(self):
        return ResponseBuilder(self)

    def close(self):
        if self._body is not None:
            self._body.close()

    def toString(self):
        return "Response{protocol=" + self.protocol().toString() + ", code=" + str(self._code) + ", message=" + self._message + ", url=" + (self._request.url().toString() if self._request is not None else "") + "}"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class ResponseBuilder(HeadersBuilder):
    _path = "okhttp3.Response.Builder"

    def __init__(self, source=None):
        source = source or Response()
        super().__init__(source._headers._pairs)
        self._values = {"request": source._request, "code": source._code, "message": source._message, "body": source._body, "protocol": source._protocol, "prior": source._prior}

    def _hold(name):
        def keep(self, value):
            self._values[name] = value
            return self
        return keep

    request, code, message, body, protocol, priorResponse = _hold("request"), _hold("code"), _hold("message"), _hold("body"), _hold("protocol"), _hold("prior")

    def header(self, name, value):
        return self.set(name, value)

    def addHeader(self, name, value):
        return self.add(name, value)

    def removeHeader(self, name):
        return self.removeAll(name)

    def headers(self, value):
        self._pairs = list(value._pairs)
        return self

    def build(self):
        return Response(headers=Headers(self._pairs), **self._values)


Response.Builder = ResponseBuilder
Protocol = java_enum("okhttp3.Protocol", ("HTTP_1_0", "HTTP_1_1", "SPDY_3", "HTTP_2", "H2_PRIOR_KNOWLEDGE", "QUIC"))
Protocol.toString = lambda self: {"HTTP_1_0": "http/1.0", "HTTP_1_1": "http/1.1", "HTTP_2": "h2"}.get(self._name, self._name.lower())


def fault(error):
    import requests
    text = str(error)
    if isinstance(error, IOException):
        return error
    if isinstance(error, requests.exceptions.Timeout):
        return _ayu_jlang.SocketTimeoutException("timeout")
    if isinstance(error, requests.exceptions.SSLError):
        return phantom("javax.net.ssl.SSLHandshakeException")(text)
    if isinstance(error, requests.exceptions.ConnectionError):
        return (_ayu_jlang.UnknownHostException if "resolve" in text or "nodename" in text else _ayu_jlang.ConnectException)(text)
    return IOException(text)


class Chain(JavaObject):
    _path = "okhttp3.Interceptor.Chain"

    def __init__(self, call, steps, request):
        self._call, self._steps, self._request = call, steps, request

    def request(self):
        return self._request

    def call(self):
        return self._call

    def connection(self):
        return None

    def proceed(self, request):
        if self._steps:
            step = self._steps[0]
            chain = Chain(self._call, self._steps[1:], request)
            found = step.intercept(chain) if implements(step, "intercept") else step(chain)
            if found is None:
                raise phantom("java.lang.NullPointerException")("interceptor returned null")
            return found
        return self._call._send(request)

    def _limits(index):
        def read(self):
            return int(self._call._client._waits[index] * 1000)

        def write(self, value, unit=None):
            self._call._waits[index] = _ayu_threads.seconds(value, unit)
            return self
        return read, write

    connectTimeoutMillis, withConnectTimeout = _limits(0)
    readTimeoutMillis, withReadTimeout = _limits(1)
    writeTimeoutMillis, withWriteTimeout = _limits(2)


class Call(JavaObject):
    _path = "okhttp3.Call"

    def __init__(self, client, request):
        self._client, self._request = client, request
        self._waits = list(client._waits)
        self._started = False
        self._stopped = False
        self._answer = None

    def request(self):
        return self._request

    def _send(self, request):
        import requests
        if self._stopped:
            raise IOException("Canceled")
        client = self._client
        headers = dict(request._headers._pairs)
        known = {name.lower() for name in headers}
        data = body_bytes(request._body)
        if request._body is not None and request._body.contentType() is not None:
            headers["Content-Type"] = request._body.contentType().toString()
        if "user-agent" not in known:
            headers["User-Agent"] = "okhttp/4.12.0"
        if "accept" not in known:
            headers["Accept"] = None
        jar = client._jar
        if jar is not None and "cookie" not in known:
            found = notify(jar, "loadForRequest", request._url)
            if found:
                headers["Cookie"] = "; ".join(item.name() + "=" + item.value() for item in found)
        started = int(_ayu.clock() * 1000)
        session = client._session()
        try:
            answer = session.request(request._method, request._url.toString(), headers=headers, data=data, timeout=(self._waits[0] or None, self._waits[1] or None), allow_redirects=client._redirects, stream=True, proxies=client._proxies)
        except requests.exceptions.RequestException as error:
            raise (IOException("Canceled") if self._stopped else fault(error)) from None
        self._answer = answer
        if self._stopped:
            answer.close()
            raise IOException("Canceled")
        raw = getattr(getattr(answer, "raw", None), "headers", None)
        pairs = list(raw.items()) if raw is not None and hasattr(raw, "getlist") else list(answer.headers.items())
        if answer.headers.get("Content-Encoding"):
            pairs = [item for item in pairs if item[0].lower() not in ("content-encoding", "content-length")]
        final = Request(HttpUrl(answer.url), answer.request.method if answer.request is not None else request._method, request._headers, request._body, request._tags)
        response = Response(final, answer.status_code, str(answer.reason or ""), Headers(pairs), ResponseBody(b"", MediaType.parse(answer.headers.get("Content-Type") or ""), answer))
        response._times = (started, int(_ayu.clock() * 1000))
        if jar is not None:
            cookies = [Cookie.parse(final._url, value) for name, value in pairs if name.lower() == "set-cookie"]
            if cookies:
                notify(jar, "saveFromResponse", final._url, ArrayList(cookies))
        return response

    def execute(self):
        if self._started:
            raise phantom("java.lang.IllegalStateException")("Already Executed")
        self._started = True
        return Chain(self, [*self._client._steps, *self._client._late], self._request).proceed(self._request)

    def enqueue(self, callback):
        def work():
            try:
                response = self.execute()
            except IOException as error:
                notify(callback, "onFailure", self, error)
                return
            except Exception as error:
                _ayu.report(error)
                notify(callback, "onFailure", self, IOException(str(error)))
                return
            notify(callback, "onResponse", self, response)
        _ayu.spawn(work, name="okhttp")

    def cancel(self):
        self._stopped = True
        if self._answer is not None:
            self._answer.close()

    def isExecuted(self):
        return self._started

    def isCanceled(self):
        return self._stopped

    def clone(self):
        return Call(self._client, self._request)


class OkHttpClient(JavaObject):
    _path = "okhttp3.OkHttpClient"

    def __init__(self, source=None):
        source = source or OkHttpClientBuilder()
        self._waits = list(source._waits)
        self._steps = list(source._steps)
        self._late = list(source._late)
        self._redirects = source._redirects
        self._jar = source._jar
        self._proxies = source._proxies
        self._ping = source._ping
        self._kept = threading.local()
        self._dispatcher = source._dispatcher or Dispatcher()

    def _session(self):
        import requests
        found = getattr(self._kept, "session", None)
        if found is None:
            found = self._kept.session = requests.Session()
            found.cookies.set_policy(_NoCookies())
        return found

    def newBuilder(self):
        out = OkHttpClientBuilder()
        out._waits, out._steps, out._late, out._redirects, out._jar, out._proxies, out._ping, out._dispatcher = list(self._waits), list(self._steps), list(self._late), self._redirects, self._jar, self._proxies, self._ping, self._dispatcher
        return out

    def newCall(self, request):
        return Call(self, request)

    def newWebSocket(self, request, listener):
        return WebSocket(self, request, listener)

    def interceptors(self):
        return ArrayList(self._steps)

    def networkInterceptors(self):
        return ArrayList(self._late)

    def connectTimeoutMillis(self):
        return int(self._waits[0] * 1000)

    def readTimeoutMillis(self):
        return int(self._waits[1] * 1000)

    def writeTimeoutMillis(self):
        return int(self._waits[2] * 1000)

    def followRedirects(self):
        return self._redirects

    def cookieJar(self):
        return self._jar or CookieJar.NO_COOKIES

    def dispatcher(self):
        return self._dispatcher

    def connectionPool(self):
        return ConnectionPool()

    def cache(self):
        return None


class _NoCookies:
    netscape = True
    rfc2965 = hide_cookie2 = False

    def set_ok(self, *args):
        return False

    return_ok = domain_return_ok = path_return_ok = set_ok


class OkHttpClientBuilder(Builder):
    _path = "okhttp3.OkHttpClient.Builder"

    def __init__(self):
        self._waits = [10.0, 10.0, 10.0, 0.0]
        self._steps, self._late = [], []
        self._redirects = True
        self._jar = None
        self._proxies = None
        self._ping = 0.0
        self._dispatcher = None

    def _limit(index):
        def change(self, value, unit=None):
            self._waits[index] = _ayu_threads.seconds(value, unit) if unit is not None else value.toMillis() / 1000.0
            return self
        return change

    connectTimeout, readTimeout, writeTimeout, callTimeout = _limit(0), _limit(1), _limit(2), _limit(3)

    def pingInterval(self, value, unit=None):
        self._ping = _ayu_threads.seconds(value, unit) if unit is not None else value.toMillis() / 1000.0
        return self

    def addInterceptor(self, step):
        self._steps.append(step)
        return self

    def addNetworkInterceptor(self, step):
        self._late.append(step)
        return self

    def interceptors(self):
        return self._steps

    def followRedirects(self, value):
        self._redirects = bool(value)
        return self

    def cookieJar(self, value):
        self._jar = None if value is CookieJar.NO_COOKIES else real(value)
        return self

    def proxy(self, value):
        value = real(value)
        kind = str(getattr(value.type(), "_name", "")) if value is not None and hasattr(value, "type") else ""
        address = value.address() if kind in ("HTTP", "SOCKS") else None
        link = ("socks5h" if kind == "SOCKS" else "http") + "://" + str(address.host) + ":" + str(address.port) if address is not None else None
        self._proxies = {"http": link, "https": link} if link else None
        return self

    def dispatcher(self, value):
        self._dispatcher = value
        return self

    followSslRedirects = retryOnConnectionFailure = cache = connectionPool = protocols = hostnameVerifier = sslSocketFactory = certificatePinner = connectionSpecs = dns = eventListener = eventListenerFactory = authenticator = proxyAuthenticator = proxySelector = socketFactory = Builder._keep

    def build(self):
        return OkHttpClient(self)


OkHttpClient.Builder = OkHttpClientBuilder


class Dispatcher(JavaObject):
    _path = "okhttp3.Dispatcher"

    def __init__(self, *args):
        self._most = [64, 5]

    def setMaxRequests(self, value):
        self._most[0] = int(value)

    def setMaxRequestsPerHost(self, value):
        self._most[1] = int(value)

    def getMaxRequests(self):
        return self._most[0]

    def getMaxRequestsPerHost(self):
        return self._most[1]

    def cancelAll(self):
        pass

    def executorService(self):
        return phantom("java.util.concurrent.Executors").newCachedThreadPool()

    def queuedCalls(self):
        return ArrayList()

    runningCalls = queuedCalls


class ConnectionPool(JavaObject):
    _path = "okhttp3.ConnectionPool"

    def evictAll(self):
        pass

    def connectionCount(self):
        return 0

    idleConnectionCount = connectionCount


class Cookie(JavaObject):
    _path = "okhttp3.Cookie"

    def __init__(self, source):
        self._source = source

    @staticmethod
    def parse(url, text):
        found = phantom("java.net.HttpCookie").parse(text).get(0)
        if not found.getDomain():
            found.setDomain(url.host())
        return Cookie(found)

    def name(self):
        return self._source.getName()

    def value(self):
        return self._source.getValue()

    def domain(self):
        return str(self._source.getDomain() or "").lstrip(".")

    def path(self):
        return self._source.getPath() or "/"

    def secure(self):
        return self._source.getSecure()

    def httpOnly(self):
        return self._source.isHttpOnly()

    def persistent(self):
        return self._source.getMaxAge() >= 0

    def expiresAt(self):
        age = self._source.getMaxAge()
        return int((_ayu.clock() + age) * 1000) if age >= 0 else 253402300799999

    def matches(self, url):
        host = url.host() or ""
        return (host == self.domain() or host.endswith("." + self.domain())) and url.encodedPath().startswith(self.path())

    def toString(self):
        return self.name() + "=" + self.value()


class CookieBuilder(Builder):
    _path = "okhttp3.Cookie.Builder"

    def __init__(self):
        self._source = phantom("java.net.HttpCookie")()

    def name(self, value):
        self._source._data["name"] = str(value)
        return self

    def value(self, value):
        self._source.setValue(str(value))
        return self

    def domain(self, value):
        self._source.setDomain(str(value))
        return self

    hostOnlyDomain = domain

    def path(self, value):
        self._source.setPath(str(value))
        return self

    def expiresAt(self, value):
        self._source.setMaxAge(max(0, int(value / 1000 - _ayu.clock())))
        return self

    secure = httpOnly = Builder._keep

    def build(self):
        return Cookie(self._source)


Cookie.Builder = CookieBuilder


class CookieJar(JavaObject):
    _path = "okhttp3.CookieJar"

    def loadForRequest(self, url):
        return ArrayList()

    def saveFromResponse(self, url, cookies):
        pass


CookieJar.NO_COOKIES = CookieJar()


class Credentials(JavaObject):
    _path = "okhttp3.Credentials"

    @staticmethod
    def basic(name, password, charset=None):
        return "Basic " + base64.b64encode((str(name) + ":" + str(password)).encode(charset.name() if real(charset) is not None else "latin-1", "replace")).decode("ascii")


class ByteString(JavaObject):
    _path = "okio.ByteString"

    def __init__(self, data=b""):
        self._data = bytes(data)

    @staticmethod
    def of(*values):
        return ByteString(octets(values[0] if len(values) == 1 and not isinstance(values[0], int) else list(values)))

    @staticmethod
    def encodeUtf8(text):
        return ByteString(str(text).encode("utf-8"))

    @staticmethod
    def decodeHex(text):
        return ByteString(bytes.fromhex(str(text)))

    @staticmethod
    def decodeBase64(text):
        return ByteString(base64.b64decode(str(text) + "=" * (-len(str(text)) % 4)))

    def utf8(self):
        return self._data.decode("utf-8", "replace")

    def hex(self):
        return self._data.hex()

    def base64(self):
        return base64.b64encode(self._data).decode("ascii")

    def size(self):
        return len(self._data)

    def toByteArray(self):
        return self._data

    def _digest(name):
        def make(self):
            import hashlib
            return ByteString(hashlib.new(name, self._data).digest())
        return make

    md5, sha1, sha256, sha512 = _digest("md5"), _digest("sha1"), _digest("sha256"), _digest("sha512")

    def toString(self):
        return "[hex=" + self.hex() + "]"

    def __len__(self):
        return len(self._data)

    def __bytes__(self):
        return self._data

    def __eq__(self, other):
        return isinstance(other, ByteString) and other._data == self._data

    def __hash__(self):
        return hash(self._data)


ByteString.EMPTY = ByteString()


class Buffer(OutputStream):
    _path = "okio.Buffer"

    def __init__(self, *args):
        super().__init__()

    def write(self, value, offset=0, count=None):
        super().write(octets(value) if not isinstance(value, int) else value, offset, count)
        return self

    def writeUtf8(self, text):
        return self.write(str(text))

    def writeAll(self, source):
        data = octets(source) if not isinstance(source, Buffer) else source.readByteArray()
        self.write(data)
        return len(data)

    def writeByte(self, value):
        return self.write(int(value))

    def outputStream(self):
        return self

    def inputStream(self):
        return InputStream(bytes(self.data))

    _data = property(lambda self: self.data, lambda self, value: setattr(self, "data", value))

    def readByteArray(self, count=None):
        count = len(self.data) if count is None else int(count)
        out = bytes(self.data[:count])
        del self.data[:count]
        return out

    def readUtf8(self, count=None):
        return self.readByteArray(count).decode("utf-8", "replace")

    readString = lambda self, *args: self.readUtf8()

    def readUtf8Line(self):
        if not self.data:
            return None
        end = self.data.find(b"\n")
        line = self.readByteArray(len(self.data) if end < 0 else end + 1)
        return line.rstrip(b"\r\n").decode("utf-8", "replace")

    def readByteString(self, *args):
        return ByteString(self.readByteArray(*args))

    def exhausted(self):
        return not self.data

    def request(self, count):
        return len(self.data) >= int(count)

    def emit(self):
        return self

    emitCompleteSegments = emit

    def clone(self):
        out = Buffer()
        out.data = bytearray(self.data)
        return out

    def __len__(self):
        return len(self.data)


class WebSocketListener(JavaObject):
    _path = "okhttp3.WebSocketListener"

    def onOpen(self, socket, response):
        pass

    def onMessage(self, socket, text):
        pass

    def onClosing(self, socket, code, reason):
        pass

    def onClosed(self, socket, code, reason):
        pass

    def onFailure(self, socket, error, response):
        pass


class WebSocket(JavaObject):
    _path = "okhttp3.WebSocket"

    def __init__(self, client, request, listener):
        self._client, self._request, self._listener = client, request, listener
        self._link = None
        self._guard = threading.Lock()
        self._closing = False
        self._over = False
        _ayu.current().scope.register_cleanup(self.cancel)
        _ayu.spawn(self._run, name="websocket")

    def request(self):
        return self._request

    def queueSize(self):
        return 0

    def _open(self):
        import socket
        import ssl
        url = self._request._url
        link = socket.create_connection((url.host(), url.port()), self._client._waits[0] or None)
        if url.isHttps():
            link = ssl.create_default_context().wrap_socket(link, server_hostname=url.host())
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        host = url.host() + ("" if url._parts.port is None else ":" + str(url.port()))
        lines = ["GET " + url.encodedPath() + ("?" + url.encodedQuery() if url.encodedQuery() else "") + " HTTP/1.1"]
        given = {name.lower() for name, value in self._request._headers._pairs}
        for name, value in (("Host", host), ("Upgrade", "websocket"), ("Connection", "Upgrade"), ("Sec-WebSocket-Key", key), ("Sec-WebSocket-Version", "13"), ("User-Agent", "okhttp/4.12.0")):
            if name.lower() not in given or name.startswith("Sec-"):
                lines.append(name + ": " + value)
        lines.extend(name + ": " + value for name, value in self._request._headers._pairs)
        link.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("utf-8"))
        self._reader = link.makefile("rb")
        status = self._reader.readline().decode("latin-1").split(" ", 2)
        code = int(status[1]) if len(status) > 1 and status[1].isdigit() else 0
        pairs = []
        while True:
            line = self._reader.readline().decode("latin-1").strip()
            if not line:
                break
            name, _, value = line.partition(":")
            pairs.append((name.strip(), value.strip()))
        response = Response(self._request, code, status[2].strip() if len(status) > 2 else "", Headers(pairs), ResponseBody())
        import hashlib
        wanted = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()).decode("ascii")
        if code != 101 or response.header("Sec-WebSocket-Accept") != wanted:
            link.close()
            self._refused = response
            raise phantom("java.net.ProtocolException")("Expected HTTP 101 response but was '" + str(code) + " " + response.message() + "'")
        link.settimeout(self._client._ping * 2 or None)
        self._link = link
        return response

    _refused = None

    def _frame(self, kind, data):
        mask = os.urandom(4)
        size = len(data)
        head = bytes([128 | kind]) + (bytes([128 | size]) if size < 126 else bytes([254]) + struct.pack(">H", size) if size < 65536 else bytes([255]) + struct.pack(">Q", size))
        pattern = (mask * (size // 4 + 1))[:size]
        body = (int.from_bytes(data, "big") ^ int.from_bytes(pattern, "big")).to_bytes(size, "big") if size else b""
        with self._guard:
            self._link.sendall(head + mask + body)

    def _take(self, size):
        data = self._reader.read(size)
        if len(data) < size:
            raise EOFError("the connection was closed")
        return data

    def _ping(self):
        while not self._over and self._link is not None:
            threading.Event().wait(self._client._ping)
            if self._over:
                return
            try:
                self._frame(9, b"")
            except OSError:
                return

    def _run(self):
        try:
            response = self._open()
            notify(self._listener, "onOpen", self, response)
            if self._client._ping:
                _ayu.spawn(self._ping, name="websocket")
            kind, parts = 0, []
            while True:
                first, second = self._take(2)
                size = second & 127
                size = struct.unpack(">H", self._take(2))[0] if size == 126 else struct.unpack(">Q", self._take(8))[0] if size == 127 else size
                mask = self._take(4) if second & 128 else None
                data = self._take(size)
                if mask:
                    data = bytes(value ^ mask[index % 4] for index, value in enumerate(data))
                code = first & 15
                if code == 8:
                    status = struct.unpack(">H", data[:2])[0] if len(data) >= 2 else 1005
                    reason = data[2:].decode("utf-8", "replace")
                    notify(self._listener, "onClosing", self, status, reason)
                    if not self._closing:
                        self._closing = True
                        self._frame(8, data[:2])
                    self._finish()
                    notify(self._listener, "onClosed", self, status, reason)
                    return
                if code == 9:
                    self._frame(10, data)
                    continue
                if code == 10:
                    continue
                if code:
                    kind, parts = code, []
                parts.append(data)
                if first & 128:
                    data = b"".join(parts)
                    parts = []
                    notify(self._listener, "onMessage", self, data.decode("utf-8", "replace") if kind == 1 else ByteString(data))
        except Exception as error:
            quiet = self._over
            self._finish()
            if not quiet:
                notify(self._listener, "onFailure", self, error if isinstance(error, IOException) else phantom("java.io.EOFException")(str(error)) if isinstance(error, EOFError) else IOException(str(error)), self._refused)

    def _finish(self):
        self._over = True
        link, self._link = self._link, None
        if link is not None:
            try:
                link.close()
            except OSError:
                pass

    def send(self, value):
        if self._link is None or self._closing:
            return False
        try:
            self._frame(1, value.encode("utf-8")) if isinstance(value, str) else self._frame(2, octets(value))
            return True
        except OSError:
            return False

    def close(self, code=1000, reason=None):
        if self._closing or self._link is None:
            return False
        self._closing = True
        try:
            self._frame(8, struct.pack(">H", int(code)) + str(real(reason) or "").encode("utf-8")[:123])
            return True
        except OSError:
            return False

    def cancel(self):
        self._finish()


class LoggingInterceptor(JavaObject):
    _path = "okhttp3.logging.HttpLoggingInterceptor"
    Level = java_enum("okhttp3.logging.HttpLoggingInterceptor.Level", ("NONE", "BASIC", "HEADERS", "BODY"))
    _level = "NONE"

    def setLevel(self, value):
        self._level = value._name
        return self

    level = setLevel

    def intercept(self, chain):
        request = chain.request()
        if self._level == "NONE":
            return chain.proceed(request)
        _ayu.log("debug", "--> " + request.method() + " " + request.url().toString())
        response = chain.proceed(request)
        _ayu.log("debug", "<-- " + str(response.code()) + " " + response.message() + " " + request.url().toString())
        return response


for _path in ("okhttp3.Interceptor", "okhttp3.Callback", "okhttp3.Authenticator", "okhttp3.Dns", "okhttp3.EventListener", "okhttp3.CertificatePinner", "okhttp3.ConnectionSpec", "okhttp3.TlsVersion", "okhttp3.Cache", "okhttp3.Connection", "okhttp3.Handshake"):
    provide(_path)
provide("okio.Okio", None, buffer=staticmethod(lambda source: source), source=staticmethod(lambda source: InputStream(source) if not isinstance(source, InputStream) else source), sink=staticmethod(lambda target: target if isinstance(target, OutputStream) else _ayu_jlang.FileOutputStream(target)))
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
register({"okio.BufferedSink": Buffer, "okio.BufferedSource": Buffer})
