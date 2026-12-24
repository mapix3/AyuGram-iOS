import base64
import calendar
import email.utils
import html
import http.client
import inspect
import os
import re
import urllib.parse

import _ayu
import _ayu_fs
import _ayu_java
import _ayu_ui as ui
from _ayu_android import Uri
from _ayu_java import ArrayList, HashMap, JavaObject, implements, is_phantom, java_enum, notify, provide, real, register
from _ayu_system import Bean


def agent():
    known = _ayu.system.state.get("web_agent")
    if known:
        return known
    system = str(_ayu.host().get("system") or "17.0").split(".")
    return "Mozilla/5.0 (iPhone; CPU iPhone OS " + "_".join((system + ["0"])[:2]) + " like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"


def arity(owner, name):
    fn = getattr(owner, name, None)
    try:
        found = [item for item in inspect.signature(fn).parameters.values() if item.kind in (item.POSITIONAL_ONLY, item.POSITIONAL_OR_KEYWORD)]
        return len(found)
    except (TypeError, ValueError):
        return -1


class ValueCallback(JavaObject):
    _path = "android.webkit.ValueCallback"


class JavascriptInterface(JavaObject):
    _path = "android.webkit.JavascriptInterface"

    def __new__(cls, target=None, *args):
        return target if callable(target) else super().__new__(cls)


class WebSettings(Bean):
    _path = "android.webkit.WebSettings"
    LOAD_DEFAULT = -1
    LOAD_NORMAL = 0
    LOAD_CACHE_ELSE_NETWORK = 1
    LOAD_NO_CACHE = 2
    LOAD_CACHE_ONLY = 3
    MIXED_CONTENT_ALWAYS_ALLOW = 0
    MIXED_CONTENT_NEVER_ALLOW = 1
    MIXED_CONTENT_COMPATIBILITY_MODE = 2
    FORCE_DARK_OFF = 0
    FORCE_DARK_AUTO = 1
    FORCE_DARK_ON = 2
    LayoutAlgorithm = java_enum("android.webkit.WebSettings.LayoutAlgorithm", ("NORMAL", "SINGLE_COLUMN", "NARROW_COLUMNS", "TEXT_AUTOSIZING"))
    PluginState = java_enum("android.webkit.WebSettings.PluginState", ("ON", "ON_DEMAND", "OFF"))
    RenderPriority = java_enum("android.webkit.WebSettings.RenderPriority", ("NORMAL", "HIGH", "LOW"))
    TextSize = java_enum("android.webkit.WebSettings.TextSize", ("SMALLEST", "SMALLER", "NORMAL", "LARGER", "LARGEST"))

    def __init__(self, owner=None):
        super().__init__()
        self._owner = owner
        self._zooms = [True, True]

    @staticmethod
    def getDefaultUserAgent(context=None):
        return agent()

    def _keep(self, key, name, value, default=None):
        self._values[key] = value
        if self._owner is None:
            return
        options = dict(self._owner._props.get("options") or {})
        if value == default:
            options.pop(name, None)
        else:
            options[name] = value
        self._owner._set("options", options or None)

    def setUserAgentString(self, text):
        self._keep("userAgentString", "agent", None if real(text) is None else str(text))

    def getUserAgentString(self):
        return self._values.get("userAgentString") or agent()

    def setJavaScriptEnabled(self, value):
        self._keep("javaScriptEnabled", "scripts", bool(value), True)

    def setMediaPlaybackRequiresUserGesture(self, value):
        self._keep("mediaPlaybackRequiresUserGesture", "autoplay", not value, False)
        self._values["mediaPlaybackRequiresUserGesture"] = bool(value)

    def getMediaPlaybackRequiresUserGesture(self):
        return self._values.get("mediaPlaybackRequiresUserGesture", True)

    def setUseWideViewPort(self, value):
        self._keep("useWideViewPort", "wide", bool(value), False)

    def setTextZoom(self, value):
        self._keep("textZoom", "scale", int(value), 100)

    def getTextZoom(self):
        return self._values.get("textZoom", 100)

    def setJavaScriptCanOpenWindowsAutomatically(self, value):
        self._keep("javaScriptCanOpenWindowsAutomatically", "windows", bool(value), False)

    def setSupportZoom(self, value):
        self._zooms[0] = bool(value)
        self._keep("supportZoom", "zoom", all(self._zooms), True)

    def supportZoom(self):
        return self._zooms[0]

    def setBuiltInZoomControls(self, value):
        self._zooms[1] = bool(value)
        self._keep("builtInZoomControls", "zoom", all(self._zooms), True)
        self._values["builtInZoomControls"] = bool(value)

    def getCacheMode(self):
        return self._values.get("cacheMode", -1)

    def getMixedContentMode(self):
        return self._values.get("mixedContentMode", 1)

    def getLoadsImagesAutomatically(self):
        return self._values.get("loadsImagesAutomatically", True)

    def getDefaultFontSize(self):
        return self._values.get("defaultFontSize", 16)

    def getDefaultTextEncodingName(self):
        return self._values.get("defaultTextEncodingName", "UTF-8")


class WebResourceRequest(str):
    _path = "android.webkit.WebResourceRequest"

    def __new__(cls, data=None):
        data = data if isinstance(data, dict) else {"url": str(data or "")}
        out = super().__new__(cls, str(data.get("url") or ""))
        out._data = data
        return out

    def getUrl(self):
        return Uri(str(self))

    def isForMainFrame(self):
        return self._data.get("main") is not False

    def isRedirect(self):
        return False

    def hasGesture(self):
        return bool(self._data.get("touched"))

    def getMethod(self):
        return str(self._data.get("method") or "GET")

    def getRequestHeaders(self):
        return HashMap(self._data.get("headers") or {})

    def toString(self):
        return str(self)


class WebResourceError(JavaObject):
    _path = "android.webkit.WebResourceError"

    def __init__(self, code=-1, text=""):
        self._code, self._text = code, text

    def getErrorCode(self):
        return self._code

    def getDescription(self):
        return self._text


class WebResourceResponse(JavaObject):
    _path = "android.webkit.WebResourceResponse"

    def __init__(self, mime=None, encoding=None, *args):
        self._mime, self._encoding = mime, encoding
        self._code, self._reason, self._headers = 200, "OK", HashMap()
        if len(args) >= 4:
            self._code, self._reason, self._headers = int(args[0]), str(args[1]), HashMap(real(args[2]) or {})
        self._data = args[-1] if args else None

    def getMimeType(self):
        return self._mime

    def getEncoding(self):
        return self._encoding

    def getStatusCode(self):
        return self._code

    def getReasonPhrase(self):
        return self._reason

    def getResponseHeaders(self):
        return self._headers

    def getData(self):
        return self._data

    def setData(self, value):
        self._data = value

    def setMimeType(self, value):
        self._mime = value

    def setEncoding(self, value):
        self._encoding = value

    def setResponseHeaders(self, value):
        self._headers = value

    def setStatusCodeAndReasonPhrase(self, code, reason):
        self._code, self._reason = int(code), str(reason)


class ConsoleMessage(JavaObject):
    _path = "android.webkit.ConsoleMessage"
    MessageLevel = java_enum("android.webkit.ConsoleMessage.MessageLevel", ("TIP", "LOG", "WARNING", "ERROR", "DEBUG"))

    def __init__(self, text="", source="", line=0, level=None):
        self._text, self._source, self._line, self._level = text, source, line, level or ConsoleMessage.MessageLevel.LOG

    def message(self):
        return self._text

    def sourceId(self):
        return self._source

    def lineNumber(self):
        return self._line

    def messageLevel(self):
        return self._level


class JsResult(JavaObject):
    _path = "android.webkit.JsResult"

    def __init__(self, later=None):
        self._later = later if later is not None else _ayu.Later()

    def confirm(self, value=None):
        self._later.set({"taken": True, "value": True})

    def cancel(self):
        self._later.set({"taken": True, "value": False})


class JsPromptResult(JsResult):
    _path = "android.webkit.JsPromptResult"

    def confirm(self, value=None):
        self._later.set({"taken": True, "value": "" if value is None else str(value)})

    def cancel(self):
        self._later.set({"taken": True, "value": None})


class HttpAuthHandler(JavaObject):
    _path = "android.webkit.HttpAuthHandler"

    def __init__(self, later=None):
        self._later = later if later is not None else _ayu.Later()

    def proceed(self, name="", password=""):
        self._later.set([str(name), str(password)])

    def cancel(self):
        self._later.set(None)

    def useHttpAuthUsernamePassword(self):
        return False


class PermissionRequest(JavaObject):
    _path = "android.webkit.PermissionRequest"
    RESOURCE_VIDEO_CAPTURE = "android.webkit.resource.VIDEO_CAPTURE"
    RESOURCE_AUDIO_CAPTURE = "android.webkit.resource.AUDIO_CAPTURE"
    RESOURCE_PROTECTED_MEDIA_ID = "android.webkit.resource.PROTECTED_MEDIA_ID"
    RESOURCE_MIDI_SYSEX = "android.webkit.resource.MIDI_SYSEX"

    def __init__(self, data=None, later=None):
        self._data, self._later = data or {}, later if later is not None else _ayu.Later()

    def getOrigin(self):
        return Uri("https://" + str(self._data.get("host") or "") + "/")

    def getResources(self):
        return ArrayList([value for name, value in (("camera", self.RESOURCE_VIDEO_CAPTURE), ("microphone", self.RESOURCE_AUDIO_CAPTURE)) if self._data.get(name)])

    def grant(self, resources=None):
        self._later.set(True)

    def deny(self):
        self._later.set(False)


class WebViewClient(JavaObject):
    _path = "android.webkit.WebViewClient"
    ERROR_UNKNOWN = -1
    ERROR_HOST_LOOKUP = -2
    ERROR_UNSUPPORTED_AUTH_SCHEME = -3
    ERROR_AUTHENTICATION = -4
    ERROR_PROXY_AUTHENTICATION = -5
    ERROR_CONNECT = -6
    ERROR_IO = -7
    ERROR_TIMEOUT = -8
    ERROR_REDIRECT_LOOP = -9
    ERROR_UNSUPPORTED_SCHEME = -10
    ERROR_FAILED_SSL_HANDSHAKE = -11
    ERROR_BAD_URL = -12
    ERROR_FILE = -13
    ERROR_FILE_NOT_FOUND = -14
    ERROR_TOO_MANY_REQUESTS = -15


class WebChromeClient(JavaObject):
    _path = "android.webkit.WebChromeClient"


_CODES = {-1000: -12, -1001: -8, -1002: -10, -1003: -2, -1004: -6, -1005: -7, -1006: -2, -1007: -9, -1009: -2, -1012: -4, -1013: -4, -1100: -14, -1102: -13}


class WebHistoryItem(JavaObject):
    _path = "android.webkit.WebHistoryItem"

    def __init__(self, url="", title=""):
        self._url, self._title = url, title

    def getUrl(self):
        return self._url

    getOriginalUrl = getUrl

    def getTitle(self):
        return self._title

    def getFavicon(self):
        return None


class WebBackForwardList(JavaObject):
    _path = "android.webkit.WebBackForwardList"

    def __init__(self, items=(), index=-1):
        self._items, self._index = list(items), index

    def getCurrentIndex(self):
        return self._index

    def getSize(self):
        return len(self._items)

    def getItemAtIndex(self, index):
        return self._items[int(index)] if 0 <= int(index) < len(self._items) else None

    def getCurrentItem(self):
        return self.getItemAtIndex(self._index)


class HitTestResult(JavaObject):
    _path = "android.webkit.WebView.HitTestResult"
    UNKNOWN_TYPE = 0
    PHONE_TYPE = 2
    GEO_TYPE = 3
    EMAIL_TYPE = 4
    IMAGE_TYPE = 5
    SRC_ANCHOR_TYPE = 7
    SRC_IMAGE_ANCHOR_TYPE = 8
    EDIT_TEXT_TYPE = 9

    def getType(self):
        return 0

    def getExtra(self):
        return None


class WebView(ui.View):
    _path = "android.webkit.WebView"
    _kind = "web"
    SCHEME_TEL = "tel:"
    SCHEME_MAILTO = "mailto:"
    SCHEME_GEO = "geo:0,0?q="
    HitTestResult = HitTestResult

    def __init__(self, *args):
        super().__init__(*args)
        self._bridge = {}
        self._pending = {}
        self._client = None
        self._chrome = None
        self._saver = None
        self._settings = WebSettings(self)
        self._address = None
        self._first = None
        self._title = None
        self._progress = 100
        self._history = {}
        self._visited = []
        self._starts = []
        self._made = None
        self._warned = False

    def _load(self, address, **values):
        self._first = self._address = address
        self._progress = 0
        self._set("load", {**values, "stamp": ui._next()})

    def loadUrl(self, url, headers=None):
        url = str(url)
        if url[:11].lower() == "javascript:":
            code = url[11:]
            self.evaluateJavascript(urllib.parse.unquote(code) if re.search("%[0-9A-Fa-f]{2}", code) else code, None)
            return
        if url.startswith("file:///android_asset/") or url.startswith("content:"):
            _ayu.unsupported("WebView.loadUrl(" + url[:60] + ")")
            return
        if url.startswith("file:"):
            self._load(url, file=_ayu_fs.real(url))
            return
        if not re.match("[A-Za-z][A-Za-z0-9+.-]*:", url):
            url = "https://" + url
        extra = {str(key): str(value) for key, value in dict(real(headers) or {}).items()}
        self._load(url, url=url, **({"headers": extra} if extra else {}))

    def postUrl(self, url, data):
        body = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        self._load(str(url), url=str(url), body=base64.b64encode(body).decode("ascii"))

    def loadData(self, data, mime=None, encoding=None):
        self._page(str(data), str(real(mime) or "text/html"), str(real(encoding) or ""), "about:blank", None)

    def loadDataWithBaseURL(self, base, data, mime=None, encoding=None, history=None):
        base = real(base)
        self._page(str(data), str(real(mime) or "text/html"), "", str(base or "about:blank"), None if base is None else str(base))

    def _page(self, data, mime, encoding, url, base):
        kind = mime.split(";")[0].strip().lower()
        if encoding.lower() == "base64":
            raw = base64.b64decode(re.sub(r"\s", "", urllib.parse.unquote(data)) + "===")
            if kind not in ("text/html", "text/plain", ""):
                self._load(url, url="data:" + kind + ";base64," + base64.b64encode(raw).decode("ascii"))
                return
            data = raw.decode("utf-8", "replace")
        elif base is None and url == "about:blank" and re.search("%[0-9A-Fa-f]{2}", data):
            data = urllib.parse.unquote(data)
        if kind == "text/plain":
            data = "<pre style='white-space:pre-wrap'>" + html.escape(data) + "</pre>"
        if base and base.startswith("file:"):
            folder = _ayu_fs.real(base)
            folder = folder if os.path.isdir(folder) else os.path.dirname(folder)
            try:
                if self._made is None:
                    self._made = os.path.join(folder, ".page-" + str(self._id) + ".html")
                    _ayu.current().scope.register_cleanup(self._sweep)
                with open(self._made, "w", encoding="utf-8") as target:
                    target.write(data)
                self._load(url, file=self._made)
                return
            except OSError:
                self._made = None
        self._load(url, html=data, **({"base": base} if base else {}))

    def _sweep(self):
        made, self._made = self._made, None
        if made:
            try:
                os.remove(made)
            except OSError:
                pass

    def _do(self, name, value=None):
        acts = list(self._props.get("acts") or [])[-30:]
        acts.append({"id": ui._next(), "name": name, **({} if value is None else {"value": value})})
        self._set("acts", acts)

    def reload(self):
        self._do("reload")

    def stopLoading(self):
        self._do("stop")

    def evaluateJavascript(self, script, callback=None):
        key = ui._next()
        self._pending[key] = real(callback)
        scripts = [item for item in self._props.get("scripts") or [] if item["id"] in self._pending]
        scripts.append({"id": key, "code": str(script)})
        self._set("scripts", scripts[-500:])

    def addJavascriptInterface(self, target, name):
        self._bridge[str(name)] = target
        self._describe_bridges()

    def removeJavascriptInterface(self, name):
        self._bridge.pop(str(name), None)
        self._describe_bridges()

    def _describe_bridges(self):
        def visible(target):
            out = []
            for name in dir(target if not isinstance(target, type) else type(target)):
                if name.startswith("_") or name in _COMMON:
                    continue
                if callable(getattr(target, name, None)):
                    out.append(name)
            return out
        self._set("bridges", {name: visible(target) for name, target in self._bridge.items()})

    def setWebViewClient(self, client):
        self._client = real(client)
        self._wire()

    def getWebViewClient(self):
        return self._client

    def setWebChromeClient(self, client):
        self._chrome = real(client)
        self._wire()

    def getWebChromeClient(self):
        return self._chrome

    def setDownloadListener(self, listener):
        self._saver = real(listener)

    def _wire(self):
        asks = [name for name, owner, method in (("navigate", self._client, "shouldOverrideUrlLoading"), ("sign", self._client, "onReceivedHttpAuthRequest"), ("alert", self._chrome, "onJsAlert"), ("confirm", self._chrome, "onJsConfirm"), ("prompt", self._chrome, "onJsPrompt"), ("capture", self._chrome, "onPermissionRequest")) if implements(owner, method)]
        tells = [name for name, owner, method in (("console", self._chrome, "onConsoleMessage"), ("resources", self._client, "onLoadResource"), ("resources", self._client, "shouldInterceptRequest")) if implements(owner, method)]
        self._set("asks", asks or None)
        self._set("tells", sorted(set(tells)) or None)

    def getSettings(self):
        return self._settings

    def getUrl(self):
        return self._address

    def getOriginalUrl(self):
        return self._first

    def getTitle(self):
        return self._title

    def getProgress(self):
        return self._progress

    def getFavicon(self):
        return None

    def getContentHeight(self):
        return int(ui.points(self.getHeight()))

    def getScale(self):
        return float(ui.DENSITY)

    def getHitTestResult(self):
        return HitTestResult()

    def getCertificate(self):
        return None

    def canGoBack(self):
        return bool(self._history.get("back"))

    def canGoForward(self):
        return bool(self._history.get("forward"))

    def canGoBackOrForward(self, steps):
        return self.canGoBack() if int(steps) < 0 else self.canGoForward() if int(steps) > 0 else True

    def goBack(self):
        self._do("back")

    def goForward(self):
        self._do("forward")

    def goBackOrForward(self, steps):
        self._do("go", int(steps))

    def copyBackForwardList(self):
        urls = [item.getUrl() for item in self._visited]
        return WebBackForwardList(self._visited, len(urls) - 1 - urls[::-1].index(self._address) if self._address in urls else len(urls) - 1)

    def clearHistory(self):
        self._visited = []
        self._history = {}

    def clearCache(self, everything=True):
        _ayu.call_async("web.clear", [["cache"]])

    def scrollTo(self, x, y):
        self._do("scroll", [ui.points(x), ui.points(y)])

    def pageUp(self, top=False):
        self.evaluateJavascript("window.scrollTo(0, " + ("0" if top else "window.scrollY - innerHeight") + ")")
        return True

    def pageDown(self, bottom=False):
        self.evaluateJavascript("window.scrollTo(0, " + ("document.documentElement.scrollHeight" if bottom else "window.scrollY + innerHeight") + ")")
        return True

    def findAllAsync(self, text):
        self._find = str(text)
        self.evaluateJavascript("window.getSelection().removeAllRanges();window.find(" + _ayu.to_json([self._find])[1:-1] + ",false,false,true)")

    def findNext(self, forward=True):
        self.evaluateJavascript("window.find(" + _ayu.to_json([getattr(self, "_find", "")])[1:-1] + ",false," + ("false" if forward else "true") + ",true)")

    def clearMatches(self):
        self.evaluateJavascript("window.getSelection().removeAllRanges()")

    def _still(self, *args):
        return None

    def _refuse(self, *args):
        return False

    onPause = onResume = pauseTimers = resumeTimers = clearFormData = clearSslPreferences = setInitialScale = setMapTrackballToArrowKeys = setNetworkAvailable = setRendererPriorityPolicy = flingScroll = invokeZoomPicker = restoreState = saveState = setFindListener = setPictureListener = setHttpAuthUsernamePassword = requestFocusNodeHref = requestImageRef = freeMemory = _still
    zoomIn = zoomOut = canZoomIn = canZoomOut = isPrivateBrowsingEnabled = _refuse

    def zoomBy(self, factor):
        pass

    @staticmethod
    def setWebContentsDebuggingEnabled(value):
        pass

    @staticmethod
    def setDataDirectorySuffix(value):
        pass

    @staticmethod
    def enableSlowWholeDocumentDraw():
        pass

    @staticmethod
    def getCurrentWebViewPackage():
        return None

    def destroy(self):
        self._client = self._chrome = self._saver = None
        self._pending.clear()
        self._bridge.clear()
        self._sweep()
        for name in ("asks", "tells", "bridges", "scripts", "acts"):
            self._props.pop(name, None)
        self._load("about:blank", html="")

    def _tell(self, method, *args):
        if implements(self._client, method):
            notify(self._client, method, self, *args)

    def _moved(self, data):
        self._history = {"back": bool(data.get("back")), "forward": bool(data.get("forward"))}

    def _event(self, name, data):
        if name == "script":
            notify(self._pending.pop(int(data.get("id") or 0), None), "onReceiveValue", str(data.get("value")))
        elif name == "page":
            self._moved(data)
            self._address = str(data.get("url") or self._address or "about:blank")
            self._title = str(data.get("title") or "") or self._title
            if not data.get("done"):
                self._tell("onPageStarted", self._address, None)
                return
            if not self._visited or self._visited[-1].getUrl() != self._address:
                self._visited.append(WebHistoryItem(self._address, self._title or ""))
            self._tell("doUpdateVisitedHistory", self._address, False)
            self._tell("onPageFinished", self._address)
        elif name == "history":
            self._moved(data)
        elif name == "agent":
            _ayu.system.state["web_agent"] = str(data.get("value") or "")
        elif name == "commit":
            self._tell("onPageCommitVisible", str(data.get("url") or ""))
        elif name == "progress":
            self._progress = int(data.get("value") or 0)
            if implements(self._chrome, "onProgressChanged"):
                notify(self._chrome, "onProgressChanged", self, self._progress)
        elif name == "title":
            self._title = str(data.get("value") or "")
            if implements(self._chrome, "onReceivedTitle"):
                notify(self._chrome, "onReceivedTitle", self, self._title)
        elif name == "console":
            levels = {"warn": "WARNING", "error": "ERROR", "debug": "DEBUG"}
            message = ConsoleMessage(str(data.get("text") or ""), str(data.get("source") or ""), int(data.get("line") or 0), getattr(ConsoleMessage.MessageLevel, levels.get(str(data.get("level")), "LOG")))
            if implements(self._chrome, "onConsoleMessage"):
                notify(self._chrome, "onConsoleMessage", *((message.message(), message.lineNumber(), message.sourceId()) if arity(self._chrome, "onConsoleMessage") == 3 else (message,)))
        elif name == "resource":
            self._tell("onLoadResource", str(data.get("url") or ""))
            if implements(self._client, "shouldInterceptRequest"):
                _ayu.current().worker("web").post(self._watch, (data,))
        elif name == "failed":
            code, text, url = _CODES.get(int(data.get("code") or 0), -11 if -1206 <= int(data.get("code") or 0) <= -1200 else -1), str(data.get("text") or ""), str(data.get("url") or "")
            if arity(self._client, "onReceivedError") == 4:
                self._tell("onReceivedError", code, text, url)
            else:
                self._tell("onReceivedError", WebResourceRequest({"url": url}), WebResourceError(code, text))
            self._tell("onPageFinished", url)
        elif name == "refused":
            response = WebResourceResponse(data.get("mime"), None, int(data.get("code") or 0), http.client.responses.get(int(data.get("code") or 0), ""), data.get("headers") or {}, None)
            self._tell("onReceivedHttpError", WebResourceRequest(data), response)
        elif name == "download":
            if self._saver is not None:
                notify(self._saver, "onDownloadStart", str(data.get("url") or ""), self._settings.getUserAgentString(), str(data.get("disposition") or ""), str(data.get("mime") or ""), int(data.get("length") or 0))
            else:
                _ayu.call_quiet("chat.openURL", str(data.get("url") or ""))
        elif name == "closed":
            if implements(self._chrome, "onCloseWindow"):
                notify(self._chrome, "onCloseWindow", self)
        else:
            super()._event(name, data)

    def _watch(self, data):
        found = _ayu.guard(self._client.shouldInterceptRequest, self, WebResourceRequest(data))
        if isinstance(found, WebResourceResponse) and not self._warned:
            self._warned = True
            _ayu.unsupported("WebViewClient.shouldInterceptRequest: responses cannot be replaced")

    def _answer(self, name, data):
        if name == "bridge":
            fn = getattr(self._bridge.get(str(data.get("name"))), str(data.get("method")), None)
            if not callable(fn) or is_phantom(fn):
                return None
            value = _ayu.guard(fn, *_ayu_java._fit(fn, tuple(data.get("args") or ())))
            if value is None or is_phantom(value):
                return None
            return value if isinstance(value, (bool, int, float, str)) else [_plain(item) for item in value] if isinstance(value, (list, tuple)) else str(value)
        if name == "navigate":
            return bool(real(notify(self._client, "shouldOverrideUrlLoading", self, WebResourceRequest(data))))
        later = _ayu.Later()
        url, text = str(data.get("url") or ""), str(data.get("text") or "")
        if name in ("alert", "confirm"):
            taken = notify(self._chrome, "onJsAlert" if name == "alert" else "onJsConfirm", self, url, text, JsResult(later))
        elif name == "prompt":
            taken = notify(self._chrome, "onJsPrompt", self, url, text, str(data.get("value") or ""), JsPromptResult(later))
        elif name == "sign":
            notify(self._client, "onReceivedHttpAuthRequest", self, HttpAuthHandler(later), str(data.get("host") or ""), str(data.get("realm") or ""))
            return later
        elif name == "capture":
            notify(self._chrome, "onPermissionRequest", PermissionRequest(data, later))
            return later
        else:
            return super()._answer(name, data)
        return later if real(taken) or later.done else {"taken": False}


_COMMON = {name for cls in (*JavaObject.__mro__, *_ayu_java.Proxy.__mro__) for name in cls.__dict__}


def _plain(value):
    return value if value is None or isinstance(value, (bool, int, float, str)) else str(value)


def _host(url):
    text = str(url or "").strip()
    parts = urllib.parse.urlsplit(text if "//" in text else "https://" + text.lstrip("."))
    return (parts.hostname or "").lower(), parts.path or "/", parts.scheme.lower()


class CookieManager(JavaObject):
    _path = "android.webkit.CookieManager"
    _accepts = True

    @staticmethod
    def getInstance():
        return _manager

    def setAcceptCookie(self, value):
        self._accepts = bool(value)

    def acceptCookie(self):
        return self._accepts

    def setAcceptThirdPartyCookies(self, view, value):
        pass

    def acceptThirdPartyCookies(self, view):
        return False

    @staticmethod
    def allowFileSchemeCookies():
        return False

    @staticmethod
    def setAcceptFileSchemeCookies(value):
        pass

    def _all(self):
        found = _ayu.call("web.cookies")
        now = _ayu.clock()
        return [item for item in found or () if not item.get("expires") or float(item["expires"]) > now]

    def getCookie(self, url, private=None):
        host, path, scheme = _host(url)
        out = []
        for item in self._all():
            domain, place = str(item.get("domain") or "").lower(), str(item.get("path") or "/")
            if host != domain.lstrip(".") and not (domain.startswith(".") and host.endswith(domain)):
                continue
            if not (path == place or path.startswith(place.rstrip("/") + "/")) or item.get("secure") and scheme == "http":
                continue
            out.append((-len(place), str(item.get("name")) + "=" + str(item.get("value"))))
        return "; ".join(text for size, text in sorted(out, key=lambda item: item[0])) or None

    def setCookie(self, url, value, callback=None):
        host, path, scheme = _host(url)
        parts = [part.strip() for part in str(value).split(";")]
        name, _, text = parts[0].partition("=")
        cookie = {"name": name.strip(), "value": text.strip(), "domain": host, "path": "/"}
        for part in parts[1:]:
            key, _, text = part.partition("=")
            key, text = key.strip().lower(), text.strip()
            if key == "domain" and text:
                cookie["domain"] = "." + text.lstrip(".").lower()
            elif key == "path" and text.startswith("/"):
                cookie["path"] = text
            elif key == "secure":
                cookie["secure"] = True
            elif key == "max-age" and text.lstrip("-").isdigit():
                cookie["expires"] = _ayu.clock() + int(text) if int(text) > 0 else 1
            elif key == "expires" and "expires" not in cookie:
                when = email.utils.parsedate_tz(text)
                if when is not None:
                    cookie["expires"] = max(1, calendar.timegm(when[:6] + (0, 0, 0)) - (when[9] or 0))
        done = bool(name.strip()) and bool(_ayu.call("web.setCookie", cookie))
        notify(real(callback), "onReceiveValue", done)

    def hasCookies(self, *args):
        return bool(self._all())

    def _clear(self, callback=None):
        had = self.hasCookies()
        _ayu.call("web.clear", ["cookies"])
        notify(real(callback), "onReceiveValue", had)

    removeAllCookies = removeAllCookie = _clear

    def removeSessionCookies(self, callback=None):
        found = [item for item in self._all() if not item.get("expires")]
        for item in found:
            _ayu.call("web.setCookie", {**item, "expires": 1})
        notify(real(callback), "onReceiveValue", bool(found))

    removeSessionCookie = removeSessionCookies

    def removeExpiredCookie(self):
        pass

    flush = removeExpiredCookie


_manager = CookieManager()


class CookieSyncManager(JavaObject):
    _path = "android.webkit.CookieSyncManager"

    @staticmethod
    def createInstance(context=None):
        return CookieSyncManager()

    getInstance = createInstance

    def sync(self):
        pass

    startSync = stopSync = resetSync = sync


class WebStorage(JavaObject):
    _path = "android.webkit.WebStorage"

    @staticmethod
    def getInstance():
        return WebStorage()

    def deleteAllData(self):
        _ayu.call_async("web.clear", [["storage"]])

    def deleteOrigin(self, origin):
        self.deleteAllData()

    def getOrigins(self, callback):
        notify(callback, "onReceiveValue", HashMap())


class WebViewCompat(JavaObject):
    _path = "androidx.webkit.WebViewCompat"

    @staticmethod
    def addDocumentStartJavaScript(view, script, origins=None):
        view._starts.append(str(script))
        view._set("starts", list(view._starts))
        return ScriptHandler(view, str(script))

    @staticmethod
    def getCurrentWebViewPackage(context=None):
        return None


class ScriptHandler(JavaObject):
    _path = "androidx.webkit.ScriptHandler"

    def __init__(self, view=None, script=""):
        self._view, self._script = view, script

    def remove(self):
        if self._view is not None and self._script in self._view._starts:
            self._view._starts.remove(self._script)
            self._view._set("starts", list(self._view._starts) or None)


class WebViewFeature(JavaObject):
    _path = "androidx.webkit.WebViewFeature"
    DOCUMENT_START_SCRIPT = "DOCUMENT_START_SCRIPT"
    FORCE_DARK = "FORCE_DARK"
    ALGORITHMIC_DARKENING = "ALGORITHMIC_DARKENING"

    @staticmethod
    def isFeatureSupported(name):
        return str(name) == "DOCUMENT_START_SCRIPT"


class WebSettingsCompat(JavaObject):
    _path = "androidx.webkit.WebSettingsCompat"
    FORCE_DARK_OFF = 0
    FORCE_DARK_AUTO = 1
    FORCE_DARK_ON = 2

    @staticmethod
    def setForceDark(settings, value):
        pass

    @staticmethod
    def setAlgorithmicDarkeningAllowed(settings, value):
        pass


for _path in ("android.webkit.DownloadListener", "android.webkit.SslErrorHandler", "android.webkit.RenderProcessGoneDetail", "android.webkit.WebViewDatabase", "android.webkit.SafeBrowsingResponse", "android.webkit.WebChromeClient.CustomViewCallback", "android.webkit.WebChromeClient.FileChooserParams", "android.webkit.ServiceWorkerController", "android.webkit.WebMessage", "android.webkit.WebMessagePort", "android.webkit.GeolocationPermissions"):
    provide(_path)
register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
