import _ayu
import _ayu_fs
import _ayu_java
import _ayu_jlang
import _ayu_threads
from _ayu_java import JavaObject, ArrayList, HashMap, HashSet, notify, run_callable, is_phantom, java_enum, provide, register, phantom, implements
from _ayu_graphics import DENSITY, Bitmap, TextPaint, Typeface, ellipsize
from _ayu_drawables import BitmapDrawable, Drawable, ResourceDrawable, resource_drawable

class Looper(JavaObject):
    _path = "android.os.Looper"

    def __init__(self, worker=None):
        self.worker = worker

    def _worker(self):
        return self.worker if self.worker is not None else _ayu.current().worker()

    @staticmethod
    def getMainLooper():
        return _looper

    @staticmethod
    def myLooper():
        mine = getattr(_ayu._local, "worker", None)
        return _looper if mine is None or mine.name == "main" else Looper(mine)

    @staticmethod
    def myQueue():
        return MessageQueue()

    @staticmethod
    def prepare(*args):
        pass

    @staticmethod
    def loop():
        pass

    def getThread(self):
        return phantom("java.lang.Thread").currentThread() if self.isCurrentThread() else phantom("java.lang.Thread")(None, self._worker().name)

    def isCurrentThread(self):
        return self._worker().current()

    def getQueue(self):
        return MessageQueue()

    def quit(self):
        if self.worker is not None:
            self.worker.close()

    quitSafely = quit

    def __eq__(self, other):
        return isinstance(other, Looper) and other._worker() is self._worker()

    def __hash__(self):
        return hash(id(self._worker()))


class MessageQueue(JavaObject):
    _path = "android.os.MessageQueue"

    def addIdleHandler(self, handler):
        _ayu.later(notify, 0, handler, "queueIdle")

    def removeIdleHandler(self, *args):
        pass


_looper = Looper()


class HandlerThread(_ayu_threads.Thread):
    _path = "android.os.HandlerThread"

    def _setup(self, args=()):
        super()._setup(args)
        space = _ayu.current()
        self.worker = _ayu.Worker(space, "handler:" + self.title)
        space.workers["handler:" + str(id(self))] = self.worker

    def start(self):
        self.worker.post(notify, (self, "onLooperPrepared") if implements(self, "onLooperPrepared") else (None, ""))

    def getLooper(self):
        return Looper(self.worker)

    def isAlive(self):
        return not self.worker.closed

    def quit(self):
        self.worker.close()
        return True

    quitSafely = quit


class Message(JavaObject):
    _path = "android.os.Message"

    def __init__(self):
        self.what = 0
        self.arg1 = 0
        self.arg2 = 0
        self.obj = None
        self.target = None
        self.callback = None

    @staticmethod
    def obtain(handler=None, what=0, *args):
        message = Message()
        message.target = handler if isinstance(handler, Handler) else None
        message.what = int(what or 0)
        if len(args) == 1:
            message.obj = args[0]
        elif len(args) >= 2:
            message.arg1, message.arg2 = args[0], args[1]
            if len(args) > 2:
                message.obj = args[2]
        return message

    def sendToTarget(self):
        if self.target is not None:
            self.target.sendMessage(self)

    def recycle(self):
        pass


def _deliver(handler, task, token):
    run_callable(task)


class Handler(JavaObject):
    _path = "android.os.Handler"

    def __init__(self, *args):
        self.looper = next((item for item in args if isinstance(item, Looper)), None) or Looper.myLooper()
        self.callback = next((item for item in args if item is not None and not isinstance(item, (Looper, bool)) and not is_phantom(item)), None)

    def _loop(self):
        looper = self.__dict__.get("looper")
        return (looper or _looper)._worker()

    def _schedule(self, task, delay=0, token=None):
        worker = self._loop()
        worker.post(_deliver, (self, task, token), max(0.0, float(delay or 0)) / 1000)
        return not worker.closed

    def _drop(self, matches):
        self._loop().discard(lambda entry: entry[2] is _deliver and entry[3][0] is self and matches(entry[3][1], entry[3][2]))

    def post(self, task):
        return self._schedule(task)

    def postDelayed(self, task, *args):
        return self._schedule(task, args[-1] if args else 0, args[0] if len(args) > 1 else None)

    def postAtTime(self, task, *args):
        moment = args[-1] if args else 0
        return self._schedule(task, float(moment) - SystemClock.uptimeMillis(), args[0] if len(args) > 1 else None)

    def postAtFrontOfQueue(self, task):
        return self._schedule(task, -1)

    def removeCallbacks(self, task, *args):
        self._drop(lambda item, token: _ayu_threads.same(item, task))

    def removeCallbacksAndMessages(self, token=None):
        self._drop(lambda item, mark: token is None or mark is token)

    def hasCallbacks(self, task):
        return any(entry[2] is _deliver and entry[3][0] is self and _ayu_threads.same(entry[3][1], task) for entry in list(self._loop().tasks))

    def handleMessage(self, message):
        if self.__dict__.get("callback") is not None:
            notify(self.callback, "handleMessage", message)

    def dispatchMessage(self, message):
        if message.callback is not None:
            run_callable(message.callback)
        else:
            self.handleMessage(message)

    def sendMessage(self, message):
        return self.sendMessageDelayed(message, 0)

    def sendMessageDelayed(self, message, delay):
        message.target = self
        return self._schedule(lambda: self.dispatchMessage(message), delay, message.what)

    def sendMessageAtTime(self, message, moment):
        return self.sendMessageDelayed(message, float(moment) - SystemClock.uptimeMillis())

    def sendEmptyMessage(self, what):
        return self.sendMessage(Message.obtain(self, what))

    def sendEmptyMessageDelayed(self, what, delay):
        return self.sendMessageDelayed(Message.obtain(self, what), delay)

    def removeMessages(self, what, *args):
        self._drop(lambda item, token: token == what)

    def hasMessages(self, what, *args):
        return any(entry[2] is _deliver and entry[3][0] is self and entry[3][2] == what for entry in list(self._loop().tasks))

    def obtainMessage(self, *args):
        return Message.obtain(self, *args)

    def getLooper(self):
        return self.__dict__.get("looper") or _looper


class _Device(type(JavaObject)):
    MODEL = property(lambda cls: str(_ayu.host().get("model") or "iPhone"))


class Build(JavaObject, metaclass=_Device):
    _path = "android.os.Build"
    MANUFACTURER = "Apple"
    BRAND = "Apple"
    DEVICE = "iPhone"
    PRODUCT = "iPhone"
    HARDWARE = "arm64"
    ID = "iOS"
    DISPLAY = "iOS"
    FINGERPRINT = "Apple/iPhone"
    CPU_ABI = "arm64-v8a"
    SUPPORTED_ABIS = ArrayList(["arm64-v8a"])


class Version(JavaObject):
    _path = "android.os.Build.VERSION"
    SDK_INT = 34
    RELEASE = "14"
    CODENAME = "REL"


class VersionCodes(JavaObject):
    _path = "android.os.Build.VERSION_CODES"
    LOLLIPOP = 21
    M = 23
    N = 24
    O = 26
    O_MR1 = 27
    P = 28
    Q = 29
    R = 30
    S = 31
    S_V2 = 32
    TIRAMISU = 33
    UPSIDE_DOWN_CAKE = 34
    VANILLA_ICE_CREAM = 35


Build.VERSION = Version
Build.VERSION_CODES = VersionCodes


class Bundle(HashMap):
    _path = "android.os.Bundle"

    def _typed(self, key, default=None):
        return dict.get(self, key, default)

    def getString(self, key, default=None):
        return self._typed(key, default)

    getStringArrayList = getString
    getSerializable = getString
    getParcelable = getString
    getByteArray = getString
    getBundle = getString
    getLongArray = getString
    getIntArray = getString

    def getInt(self, key, default=0):
        return self._typed(key, default)

    getLong = getInt
    getFloat = getInt
    getDouble = getInt

    def getBoolean(self, key, default=False):
        return self._typed(key, default)

    def clear(self):
        dict.clear(self)


for _name in ("String", "Int", "Long", "Boolean", "Float", "Double", "Serializable", "Parcelable", "ByteArray", "StringArrayList", "Bundle", "LongArray", "IntArray"):
    setattr(Bundle, "put" + _name, HashMap.put)


class Environment(JavaObject):
    _path = "android.os.Environment"
    DIRECTORY_DOWNLOADS = "Download"
    DIRECTORY_PICTURES = "Pictures"
    DIRECTORY_DCIM = "DCIM"
    DIRECTORY_MUSIC = "Music"
    DIRECTORY_MOVIES = "Movies"
    DIRECTORY_DOCUMENTS = "Documents"
    MEDIA_MOUNTED = "mounted"

    @staticmethod
    def getExternalStorageDirectory():
        return _ayu_jlang.File("/storage/emulated/0")

    @staticmethod
    def getDataDirectory():
        return _ayu_jlang.File("/data")

    @staticmethod
    def getExternalStoragePublicDirectory(name):
        import os
        path = "/storage/emulated/0/" + str(name)
        os.makedirs(path, exist_ok=True)
        return _ayu_jlang.File(path)

    @staticmethod
    def getExternalStorageState(*args):
        return "mounted"

    @staticmethod
    def isExternalStorageManager(*args):
        return True


class SystemClock(JavaObject):
    _path = "android.os.SystemClock"

    @staticmethod
    def elapsedRealtime():
        import time
        return int(time.monotonic() * 1000)

    uptimeMillis = elapsedRealtime
    currentThreadTimeMillis = elapsedRealtime

    @staticmethod
    def elapsedRealtimeNanos():
        import time
        return int(time.monotonic() * 1000000000)

    @staticmethod
    def sleep(milliseconds):
        _ayu_threads.Thread.sleep(milliseconds)


class VibrationEffect(JavaObject):
    _path = "android.os.VibrationEffect"
    DEFAULT_AMPLITUDE = -1
    EFFECT_CLICK = 0
    EFFECT_DOUBLE_CLICK = 1
    EFFECT_TICK = 2
    EFFECT_HEAVY_CLICK = 5

    def __init__(self, style="medium"):
        self.style = style

    @staticmethod
    def createOneShot(duration, amplitude=-1):
        return VibrationEffect("light" if int(duration) < 20 else ("medium" if int(duration) < 80 else "heavy"))

    @staticmethod
    def createPredefined(value):
        return VibrationEffect({0: "light", 1: "medium", 2: "light", 5: "heavy"}.get(value, "medium"))

    @staticmethod
    def createWaveform(*args):
        return VibrationEffect("heavy")


class Vibrator(JavaObject):
    _path = "android.os.Vibrator"

    def vibrate(self, effect=50, *args):
        if isinstance(effect, (int, float)):
            effect = VibrationEffect.createOneShot(effect)
        _ayu.call_quiet("ui.haptic", getattr(effect, "style", "medium"))

    def hasVibrator(self):
        return True

    def cancel(self):
        pass

    def getDefaultVibrator(self):
        return self


class AsyncTask(JavaObject):
    _path = "android.os.AsyncTask"
    THREAD_POOL_EXECUTOR = None
    SERIAL_EXECUTOR = None

    def onPreExecute(self):
        pass

    def onPostExecute(self, result):
        pass

    def onProgressUpdate(self, *args):
        pass

    def onCancelled(self, *args):
        pass

    def publishProgress(self, *args):
        _ayu.later(self.onProgressUpdate, 0, *args)

    def _finish(self, future):
        if future.cancelled:
            self.onCancelled()
        elif future.failure is None:
            self.onPostExecute(future.result)

    def execute(self, *args):
        self.onPreExecute()
        future = _ayu_threads.Future(lambda: self.doInBackground(*args))
        self.__dict__["future"] = future
        future._listen(lambda: _ayu.later(self._finish, 0, future))
        _ayu_threads._pool().submit(future.run)
        return self

    def executeOnExecutor(self, executor, *args):
        return self.execute(*args)

    def cancel(self, *args):
        future = self.__dict__.get("future")
        return future.cancel() if future is not None else False

    def isCancelled(self):
        future = self.__dict__.get("future")
        return future is not None and future.cancelled

    def get(self, *args):
        return self.__dict__["future"].get(*args)


class Uri(JavaObject):
    _path = "android.net.Uri"

    def __init__(self, text=""):
        from urllib.parse import urlsplit
        self.text = str(text)
        self.parts = urlsplit(self.text)

    @staticmethod
    def parse(text):
        return Uri(text)

    @staticmethod
    def fromFile(file):
        return Uri("file://" + Uri.encode(file, "/"))

    @staticmethod
    def fromParts(scheme, body, fragment=None):
        return Uri(str(scheme) + ":" + str(body) + ("#" + str(fragment) if fragment else ""))

    @staticmethod
    def encode(text, allow=None):
        from urllib.parse import quote
        return quote(str(text), safe="_-!.~'()*" + str(allow or ""))

    @staticmethod
    def decode(text):
        from urllib.parse import unquote
        return unquote(str(text))

    def getScheme(self):
        return self.parts.scheme or None

    def getHost(self):
        return self.parts.hostname

    def getAuthority(self):
        return self.parts.netloc or None

    def getPort(self):
        return self.parts.port or -1

    def getPath(self):
        from urllib.parse import unquote
        return unquote(self.parts.path)

    def getEncodedPath(self):
        return self.parts.path

    def getQuery(self):
        from urllib.parse import unquote
        return unquote(self.parts.query) if self.parts.query else None

    def getEncodedQuery(self):
        return self.parts.query or None

    def getFragment(self):
        return self.parts.fragment or None

    def _pairs(self):
        from urllib.parse import parse_qsl
        return parse_qsl(self.parts.query, keep_blank_values=True)

    def getQueryParameter(self, name):
        return next((value for key, value in self._pairs() if key == str(name)), None)

    def getBooleanQueryParameter(self, name, default=False):
        value = self.getQueryParameter(name)
        return default if value is None else value.lower() not in ("false", "0")

    def getQueryParameters(self, name):
        return ArrayList([value for key, value in self._pairs() if key == str(name)])

    def getQueryParameterNames(self):
        return HashSet([key for key, value in self._pairs()])

    def getPathSegments(self):
        return ArrayList([Uri.decode(item) for item in self.parts.path.split("/") if item])

    def getLastPathSegment(self):
        segments = self.getPathSegments()
        return segments[-1] if len(segments) else None

    def getSchemeSpecificPart(self):
        return self.text.split(":", 1)[-1]

    def isAbsolute(self):
        return bool(self.parts.scheme)

    def buildUpon(self):
        return UriBuilder(self)

    def toString(self):
        return self.text

    def __eq__(self, other):
        return isinstance(other, Uri) and other.text == self.text

    def __hash__(self):
        return hash(self.text)


class UriBuilder(JavaObject):
    _path = "android.net.Uri.Builder"

    def __init__(self, source=None):
        self.values = {"scheme": "", "authority": "", "path": "", "query": "", "fragment": ""}
        if source is not None:
            parts = source.parts
            self.values = {"scheme": parts.scheme, "authority": parts.netloc, "path": parts.path, "query": parts.query, "fragment": parts.fragment}

    def _set(self, key, value):
        self.values[key] = "" if value is None else str(value)
        return self

    def scheme(self, value):
        return self._set("scheme", value)

    def authority(self, value):
        return self._set("authority", value)

    encodedAuthority = authority

    def path(self, value):
        return self._set("path", Uri.encode(value, "/"))

    def encodedPath(self, value):
        return self._set("path", value)

    def encodedQuery(self, value):
        return self._set("query", value)

    query = encodedQuery

    def fragment(self, value):
        return self._set("fragment", value)

    def clearQuery(self):
        return self._set("query", "")

    def appendPath(self, value):
        return self._set("path", self.values["path"].rstrip("/") + "/" + Uri.encode(value))

    appendEncodedPath = appendPath

    def appendQueryParameter(self, key, value):
        pair = Uri.encode(key) + "=" + Uri.encode(value)
        return self._set("query", self.values["query"] + ("&" if self.values["query"] else "") + pair)

    def build(self):
        from urllib.parse import urlunsplit
        values = self.values
        return Uri(urlunsplit((values["scheme"], values["authority"], values["path"], values["query"], values["fragment"])))

    def toString(self):
        return self.build().toString()


Uri.Builder = UriBuilder
Uri.EMPTY = Uri("")


class Intent(JavaObject):
    _path = "android.content.Intent"
    ACTION_VIEW = "android.intent.action.VIEW"
    ACTION_SEND = "android.intent.action.SEND"
    ACTION_SEND_MULTIPLE = "android.intent.action.SEND_MULTIPLE"
    ACTION_DIAL = "android.intent.action.DIAL"
    ACTION_CALL = "android.intent.action.CALL"
    ACTION_SENDTO = "android.intent.action.SENDTO"
    ACTION_MAIN = "android.intent.action.MAIN"
    ACTION_GET_CONTENT = "android.intent.action.GET_CONTENT"
    ACTION_OPEN_DOCUMENT = "android.intent.action.OPEN_DOCUMENT"
    ACTION_PICK = "android.intent.action.PICK"
    ACTION_CREATE_DOCUMENT = "android.intent.action.CREATE_DOCUMENT"
    CATEGORY_DEFAULT = "android.intent.category.DEFAULT"
    CATEGORY_OPENABLE = "android.intent.category.OPENABLE"
    CATEGORY_BROWSABLE = "android.intent.category.BROWSABLE"
    EXTRA_TEXT = "android.intent.extra.TEXT"
    EXTRA_SUBJECT = "android.intent.extra.SUBJECT"
    EXTRA_STREAM = "android.intent.extra.STREAM"
    EXTRA_TITLE = "android.intent.extra.TITLE"
    EXTRA_ALLOW_MULTIPLE = "android.intent.extra.ALLOW_MULTIPLE"
    FLAG_ACTIVITY_NEW_TASK = 0x10000000
    FLAG_ACTIVITY_CLEAR_TOP = 0x04000000
    FLAG_ACTIVITY_CLEAR_TASK = 0x00008000
    FLAG_GRANT_READ_URI_PERMISSION = 1
    FLAG_GRANT_WRITE_URI_PERMISSION = 2

    def __init__(self, *args):
        self.action = next((item for item in args if isinstance(item, str)), None)
        self.data = next((item for item in args if isinstance(item, Uri)), None)
        self.kind = None
        self.flags = 0
        self.extras = Bundle()
        self.categories = []
        source = next((item for item in args if isinstance(item, Intent)), None)
        if source is not None:
            self.action, self.data, self.kind, self.flags = source.action, source.data, source.kind, source.flags
            self.extras.putAll(source.extras)
            self.categories = list(source.categories)

    def setAction(self, action):
        self.action = str(action)
        return self

    def getAction(self):
        return self.action

    def setData(self, data):
        self.data = data
        return self

    def getData(self):
        return self.data

    def getDataString(self):
        return None if self.data is None else str(self.data)

    def getScheme(self):
        return None if self.data is None else self.data.getScheme()

    def setType(self, kind):
        self.kind = str(kind)
        return self

    def getType(self):
        return self.kind

    def setDataAndType(self, data, kind):
        self.data = data
        self.kind = str(kind)
        return self

    def putExtra(self, key, value):
        self.extras[str(key)] = value
        return self

    putParcelableArrayListExtra = putExtra
    putStringArrayListExtra = putExtra

    def putExtras(self, values):
        self.extras.putAll(values)
        return self

    def getExtras(self):
        return self.extras

    def hasExtra(self, key):
        return str(key) in self.extras

    def getStringExtra(self, key):
        return self.extras.getString(str(key))

    getParcelableExtra = getStringExtra
    getSerializableExtra = getStringExtra

    def getIntExtra(self, key, default=0):
        return self.extras.getInt(str(key), default)

    getLongExtra = getIntExtra

    def getBooleanExtra(self, key, default=False):
        return self.extras.getBoolean(str(key), default)

    def addFlags(self, flags):
        self.flags |= int(flags)
        return self

    def setFlags(self, flags):
        self.flags = int(flags)
        return self

    def getFlags(self):
        return self.flags

    def addCategory(self, category):
        if str(category) not in self.categories:
            self.categories.append(str(category))
        return self

    def removeCategory(self, category):
        if str(category) in self.categories:
            self.categories.remove(str(category))

    def hasCategory(self, category):
        return str(category) in self.categories

    def getCategories(self):
        return HashSet(self.categories) if self.categories else None

    def removeExtra(self, key):
        self.extras.pop(str(key), None)

    def setPackage(self, *args):
        return self

    setClassName = setPackage
    setClass = setPackage
    setComponent = setPackage
    setClipData = setPackage

    def resolveActivity(self, *args):
        return ComponentName("ios", "ios")

    @staticmethod
    def createChooser(intent, title=None, *args):
        if title:
            intent.extras["title"] = str(title)
        return intent


class ComponentName(JavaObject):
    _path = "android.content.ComponentName"

    def __init__(self, package="", name=""):
        self.package = str(package)
        self.name = str(name)

    def getPackageName(self):
        return self.package

    def getClassName(self):
        return self.name


def start_intent(intent):
    if intent is None or is_phantom(intent):
        return False
    action = intent.action or ""
    if action in (Intent.ACTION_SEND, Intent.ACTION_SEND_MULTIPLE):
        streams = intent.extras.get(Intent.EXTRA_STREAM)
        if streams is None:
            streams = []
        elif not isinstance(streams, (list, tuple)):
            streams = [streams]
        paths = [_ayu_fs.real(str(item)) for item in streams]
        _ayu.call_async("system.share", [{"text": str(intent.extras.get(Intent.EXTRA_TEXT) or ""), "files": paths}], None)
        return True
    if intent.data is not None:
        _ayu.call_quiet("chat.openURL", str(intent.data))
        return True
    _ayu.log("warn", "Android intent " + (action or "without action") + " has no iOS counterpart")
    return False


class ClipData(JavaObject):
    _path = "android.content.ClipData"

    def __init__(self, text="", label=""):
        self.text = str(text)
        self.label = label

    @staticmethod
    def newPlainText(label, text):
        return ClipData(text, label)

    @staticmethod
    def newHtmlText(label, text, html):
        return ClipData(text, label)

    @staticmethod
    def newUri(resolver, label, uri):
        return ClipData(uri, label)

    newRawUri = newPlainText

    def getItemCount(self):
        return 1 if self.text else 0

    def getItemAt(self, index):
        return self

    def getText(self):
        return self.text

    def coerceToText(self, *args):
        return self.text

    def getDescription(self):
        return self

    def getLabel(self):
        return self.label


class ClipboardManager(JavaObject):
    _path = "android.content.ClipboardManager"

    def setPrimaryClip(self, clip):
        _ayu.call_quiet("system.clipboardSet", clip.getText())

    def setText(self, text):
        _ayu.call_quiet("system.clipboardSet", str(text))

    def getPrimaryClip(self):
        text = self.getText()
        return ClipData(text) if text else None

    def hasPrimaryClip(self):
        return bool(self.getText())

    hasText = hasPrimaryClip

    def getText(self):
        return _ayu.call_quiet("system.clipboardGet") or ""

    def clearPrimaryClip(self):
        _ayu.call_quiet("system.clipboardSet", "")


class SharedPreferences(JavaObject):
    _path = "android.content.SharedPreferences"

    def __init__(self, name="default"):
        self.name = str(name)

    def _key(self, key):
        return "p:" + self.name + ":" + str(key)

    def _read(self, key, default=None):
        value = _ayu.call_quiet("kv.get", self._key(key))
        return default if value is None else value

    def getString(self, key, default=None):
        value = self._read(key, default)
        return value if value is None else str(value)

    def getInt(self, key, default=0):
        return int(self._read(key, default) or 0)

    def getLong(self, key, default=0):
        return int(self._read(key, default) or 0)

    def getFloat(self, key, default=0.0):
        return float(self._read(key, default) or 0)

    def getBoolean(self, key, default=False):
        return bool(self._read(key, default))

    def getStringSet(self, key, default=None):
        value = self._read(key)
        return default if value is None else HashSet(value)

    def contains(self, key):
        return self._read(key) is not None

    def getAll(self):
        prefix = "p:" + self.name + ":"
        return HashMap({key[len(prefix):]: _ayu.call_quiet("kv.get", key) for key in _ayu.call_quiet("kv.keys", prefix) or []})

    def edit(self):
        return PreferencesEditor(self)

    def registerOnSharedPreferenceChangeListener(self, *args):
        pass

    def unregisterOnSharedPreferenceChangeListener(self, *args):
        pass


class PreferencesEditor(JavaObject):
    _path = "android.content.SharedPreferences.Editor"

    def __init__(self, owner):
        self.owner = owner
        self.changes = []

    def _put(self, key, value):
        self.changes.append((key, value))
        return self

    def putString(self, key, value):
        return self._put(key, None if value is None else str(value))

    def putInt(self, key, value):
        return self._put(key, int(value))

    def putLong(self, key, value):
        return self._put(key, str(int(value)) if abs(int(value)) > 9007199254740991 else int(value))

    def putFloat(self, key, value):
        return self._put(key, float(value))

    def putBoolean(self, key, value):
        return self._put(key, bool(value))

    def putStringSet(self, key, value):
        return self._put(key, list(value or []))

    def remove(self, key):
        return self._put(key, None)

    def clear(self):
        for key in self.owner.getAll():
            self._put(key, None)
        return self

    def apply(self):
        for key, value in self.changes:
            if value is None:
                _ayu.call_quiet("kv.remove", self.owner._key(key))
            else:
                _ayu.call_quiet("kv.set", self.owner._key(key), value)
        self.changes = []

    def commit(self):
        self.apply()
        return True


SharedPreferences.Editor = PreferencesEditor


class Resources(JavaObject):
    _path = "android.content.res.Resources"

    def getDisplayMetrics(self):
        return DisplayMetrics()

    def getConfiguration(self):
        return Configuration()

    def getString(self, value, *args):
        return phantom("org.telegram.messenger.LocaleController").getString(value, *args)

    def getColor(self, value, *args):
        return int(value) if isinstance(value, int) else 0

    def getDrawable(self, value, *args):
        return resource_drawable(value)

    def getIdentifier(self, name, kind=None, package=None):
        return getattr(getattr(phantom("org.telegram.messenger.R"), str(kind or "drawable")), str(name))

    def getResourceEntryName(self, value):
        return str(getattr(value, "name", value))

    def getDimensionPixelSize(self, *args):
        return 0

    def getAssets(self):
        return phantom("android.content.res.AssetManager")()

    @staticmethod
    def getSystem():
        return Resources()


class Configuration(JavaObject):
    _path = "android.content.res.Configuration"
    ORIENTATION_PORTRAIT = 1
    ORIENTATION_LANDSCAPE = 2
    UI_MODE_NIGHT_MASK = 48
    UI_MODE_NIGHT_YES = 32
    UI_MODE_NIGHT_NO = 16
    orientation = 1

    def __init__(self, *args):
        self.locale = phantom("java.util.Locale").getDefault()
        self.uiMode = 32 if _ayu.theme().get("dark") else 16


class DisplayMetrics(JavaObject):
    _path = "android.util.DisplayMetrics"
    DENSITY_DEFAULT = 160

    def __init__(self):
        size = _ayu.host().get("screen") or [390, 844]
        self.density = DENSITY
        self.scaledDensity = DENSITY
        self.densityDpi = 480
        self.widthPixels = int(size[0] * DENSITY)
        self.heightPixels = int(size[1] * DENSITY)
        self.xdpi = 480.0
        self.ydpi = 480.0


class Context(JavaObject):
    _path = "android.content.Context"
    MODE_PRIVATE = 0
    CLIPBOARD_SERVICE = "clipboard"
    VIBRATOR_SERVICE = "vibrator"
    VIBRATOR_MANAGER_SERVICE = "vibrator"
    INPUT_METHOD_SERVICE = "input_method"
    LAYOUT_INFLATER_SERVICE = "layout_inflater"
    NOTIFICATION_SERVICE = "notification"
    WINDOW_SERVICE = "window"
    CONNECTIVITY_SERVICE = "connectivity"
    AUDIO_SERVICE = "audio"
    ALARM_SERVICE = "alarm"
    POWER_SERVICE = "power"
    ACTIVITY_SERVICE = "activity"
    DOWNLOAD_SERVICE = "download"
    BATTERY_SERVICE = "batterymanager"
    BIND_AUTO_CREATE = 1

    def getSharedPreferences(self, name, *args):
        return SharedPreferences(name)

    def getResources(self):
        return Resources()

    def getAssets(self):
        return Resources().getAssets()

    def getApplicationContext(self):
        return self

    getBaseContext = getApplicationContext

    def getPackageName(self):
        return str(_ayu.host().get("bundle") or "com.exteragram.messenger")

    def getPackageManager(self):
        return PackageManager()

    def getContentResolver(self):
        return ContentResolver()

    def getString(self, value, *args):
        return Resources().getString(value, *args)

    def getTheme(self):
        return phantom("android.content.res.Resources.Theme")()

    def getMainLooper(self):
        return _looper

    def getCacheDir(self):
        import file_utils
        return _ayu_jlang.File(file_utils.get_cache_dir())

    getExternalCacheDir = getCacheDir
    getCodeCacheDir = getCacheDir

    def getFilesDir(self, *args):
        import file_utils
        return _ayu_jlang.File(file_utils.get_files_dir())

    getExternalFilesDir = getFilesDir
    getNoBackupFilesDir = getFilesDir
    getDataDir = getFilesDir
    getDir = getFilesDir

    def startActivity(self, intent, *args):
        if not start_intent(intent):
            raise ActivityNotFoundException("No activity for this intent on iOS")

    def startActivityForResult(self, intent, *args):
        start_intent(intent)

    def startService(self, *args):
        return None

    startForegroundService = startService
    stopService = startService
    bindService = startService
    unbindService = startService
    sendBroadcast = startService
    registerReceiver = startService
    unregisterReceiver = startService

    def checkSelfPermission(self, *args):
        return 0

    checkCallingOrSelfPermission = checkSelfPermission

    def getApplicationInfo(self):
        return PackageManager().getApplicationInfo("")

    def getClassLoader(self):
        return _ayu_java.class_loader

    def runOnUiThread(self, task):
        _ayu.later(run_callable, 0, task)


class _MainExecutor(JavaObject):
    _path = "java.util.concurrent.Executor"

    def execute(self, task):
        _ayu.later(run_callable, 0, task)


class ActivityNotFoundException(RuntimeError):
    _path = "android.content.ActivityNotFoundException"


class ContentResolver(JavaObject):
    _path = "android.content.ContentResolver"

    def openInputStream(self, uri):
        return _ayu_jlang.InputStream(_ayu_fs.plain(uri))

    def openOutputStream(self, uri, *args):
        return _ayu_jlang.FileOutputStream(_ayu_fs.plain(uri))

    def getType(self, uri):
        import mimetypes
        return mimetypes.guess_type(str(uri))[0]

    def query(self, *args):
        return None


class PackageInfo(JavaObject):
    _path = "android.content.pm.PackageInfo"

    def __init__(self):
        info = _ayu.host()
        self.versionName = str(info.get("version") or "1.0")
        self.versionCode = int(info.get("build") or 1)
        self.packageName = str(info.get("bundle") or "")
        self.applicationInfo = None

    def getLongVersionCode(self):
        return self.versionCode


class NameNotFoundException(Exception):
    _path = "android.content.pm.PackageManager.NameNotFoundException"


class PackageManager(JavaObject):
    _path = "android.content.pm.PackageManager"
    PERMISSION_GRANTED = 0
    PERMISSION_DENIED = -1
    GET_META_DATA = 128
    NameNotFoundException = NameNotFoundException

    def getPackageInfo(self, name, *args):
        info = PackageInfo()
        if str(name) and info.packageName and str(name) != info.packageName and not str(name).startswith(("com.exteragram", "org.telegram", "com.radolyn")):
            raise NameNotFoundException(str(name))
        return info

    def getApplicationInfo(self, name, *args):
        value = phantom("android.content.pm.ApplicationInfo")()
        value.packageName = str(_ayu.host().get("bundle") or "")
        value.sourceDir = "/"
        value.nativeLibraryDir = "/"
        value.flags = 0
        return value

    def getInstalledPackages(self, *args):
        return ArrayList()

    getInstalledApplications = getInstalledPackages
    queryIntentActivities = getInstalledPackages

    def checkPermission(self, *args):
        return 0

    def getLaunchIntentForPackage(self, *args):
        return None

    def getInstallerPackageName(self, *args):
        return None


class Notification(JavaObject):
    _path = "android.app.Notification"
    PRIORITY_DEFAULT = 0
    PRIORITY_HIGH = 1
    PRIORITY_LOW = -1
    PRIORITY_MAX = 2
    PRIORITY_MIN = -2

    def __init__(self, title="", text=""):
        self.title = title
        self.text = text


class NotificationBuilder(JavaObject):
    _path = "androidx.core.app.NotificationCompat.Builder"

    def __init__(self, *args):
        self.title = ""
        self.text = ""

    def setContentTitle(self, text):
        self.title = str(text or "")
        return self

    def setContentText(self, text):
        self.text = str(text or "")
        return self

    def build(self):
        return Notification(self.title, self.text)

    getNotification = build

    def __getattr__(self, name):
        if name.startswith("set") or name.startswith("add") or name == "extend":
            return lambda *args: self
        raise AttributeError(name)


class NotificationManager(JavaObject):
    _path = "android.app.NotificationManager"
    IMPORTANCE_NONE = 0
    IMPORTANCE_MIN = 1
    IMPORTANCE_LOW = 2
    IMPORTANCE_DEFAULT = 3
    IMPORTANCE_HIGH = 4

    @staticmethod
    def from_(context):
        return NotificationManager()

    def notify(self, *args):
        value = args[-1]
        _ayu.call_quiet("notify.show", {"id": str(args[-2]), "title": getattr(value, "title", ""), "text": getattr(value, "text", "")})

    def cancel(self, *args):
        _ayu.call_quiet("notify.cancel", str(args[-1]))

    def cancelAll(self):
        pass

    def createNotificationChannel(self, *args):
        pass

    def areNotificationsEnabled(self):
        return True


setattr(NotificationManager, "from", NotificationManager.from_)


class Log(JavaObject):
    _path = "android.util.Log"
    VERBOSE, DEBUG, INFO, WARN, ERROR, ASSERT = 2, 3, 4, 5, 6, 7

    @staticmethod
    def _write(level, args):
        text = ": ".join(str(item) for item in args if not isinstance(item, BaseException))
        _ayu.log(level, text)
        for item in args:
            if isinstance(item, BaseException):
                _ayu.report(item)
        return 0

    @staticmethod
    def d(*args):
        return Log._write("debug", args)

    v = d

    @staticmethod
    def i(*args):
        return Log._write("info", args)

    @staticmethod
    def w(*args):
        return Log._write("warn", args)

    @staticmethod
    def e(*args):
        return Log._write("error", args)

    wtf = e

    @staticmethod
    def getStackTraceString(error):
        return _ayu.describe_error(error) if isinstance(error, BaseException) else ""


class TypedValue(JavaObject):
    _path = "android.util.TypedValue"
    COMPLEX_UNIT_PX = 0
    COMPLEX_UNIT_DIP = 1
    COMPLEX_UNIT_SP = 2
    COMPLEX_UNIT_PT = 3

    @staticmethod
    def applyDimension(unit, value, metrics=None):
        return float(value) * (1 if unit == 0 else DENSITY)


class Base64(JavaObject):
    _path = "android.util.Base64"
    DEFAULT = 0
    NO_PADDING = 1
    NO_WRAP = 2
    CRLF = 4
    URL_SAFE = 8

    @staticmethod
    def encodeToString(data, *args):
        flags = int(args[-1]) if args else 0
        text = _ayu_jlang._Encoder(bool(flags & 8), not flags & 1).encodeToString(data)
        if flags & 2:
            return text
        return "".join(text[index:index + 76] + "\n" for index in range(0, len(text), 76))

    @staticmethod
    def encode(data, *args):
        return Base64.encodeToString(data, *args).encode("ascii")

    @staticmethod
    def decode(data, *args):
        return _ayu_jlang._Encoder().decode(data)


class Pair(JavaObject):
    _path = "android.util.Pair"

    def __init__(self, first=None, second=None):
        self.first = first
        self.second = second

    @staticmethod
    def create(first, second):
        return Pair(first, second)

    def __eq__(self, other):
        return isinstance(other, Pair) and other.first == self.first and other.second == self.second

    def __hash__(self):
        return hash((str(self.first), str(self.second)))


class Size(JavaObject):
    _path = "android.util.Size"

    def __init__(self, width=0, height=0):
        self.width = width
        self.height = height

    def getWidth(self):
        return self.width

    def getHeight(self):
        return self.height


class ContextCompat(JavaObject):
    _path = "androidx.core.content.ContextCompat"

    @staticmethod
    def getDrawable(context, value):
        return resource_drawable(value)

    @staticmethod
    def getColor(context, value):
        return int(value) if isinstance(value, int) else 0

    @staticmethod
    def checkSelfPermission(*args):
        return 0

    @staticmethod
    def startActivity(context, intent, *args):
        start_intent(intent)

    @staticmethod
    def getMainExecutor(*args):
        return _MainExecutor()

    @staticmethod
    def getSystemService(context, name):
        return Context().getSystemService(name)


class FileProvider(JavaObject):
    _path = "androidx.core.content.FileProvider"

    @staticmethod
    def getUriForFile(context, authority, file, *args):
        return Uri.fromFile(file)


class Spanned(JavaObject):
    _path = "android.text.Spanned"
    SPAN_EXCLUSIVE_EXCLUSIVE = 33
    SPAN_EXCLUSIVE_INCLUSIVE = 34
    SPAN_INCLUSIVE_EXCLUSIVE = 17
    SPAN_INCLUSIVE_INCLUSIVE = 18


class SpannableStringBuilder(Spanned):
    _path = "android.text.SpannableStringBuilder"

    def __init__(self, text="", *args):
        self.text = ""
        self.spans = []
        self.append(text)

    @staticmethod
    def valueOf(text):
        return SpannableStringBuilder(text)

    def append(self, text="", span=None, *args):
        start = len(self.text)
        self.text += "" if text is None else str(text)
        if isinstance(text, SpannableStringBuilder):
            self.spans.extend([item, begin + start, end + start] for item, begin, end in text.spans)
        if span is not None and not isinstance(span, int):
            self.spans.append([span, start, len(self.text)])
        return self

    def insert(self, index, text):
        index = int(index)
        text = str(text)
        self.text = self.text[:index] + text + self.text[index:]
        for span in self.spans:
            span[1] += len(text) if span[1] >= index else 0
            span[2] += len(text) if span[2] > index else 0
        return self

    def delete(self, start, end):
        return self.replace(start, end, "")

    def replace(self, start, end, text):
        start, end, text = int(start), int(end), str(text)
        shift = len(text) - (end - start)
        self.text = self.text[:start] + text + self.text[end:]
        kept = []
        for span, begin, stop in self.spans:
            if begin >= end:
                begin += shift
            elif begin > start:
                begin = start + len(text)
            if stop >= end:
                stop += shift
            elif stop > start:
                stop = start
            if stop > begin:
                kept.append([span, begin, stop])
        self.spans = kept
        return self

    def clear(self):
        self.text = ""
        self.spans = []

    def setSpan(self, span, start, end, flags=33):
        self.removeSpan(span)
        self.spans.append([span, int(start), int(end)])

    def removeSpan(self, span):
        self.spans = [item for item in self.spans if item[0] is not span]

    def getSpans(self, start, end, kind=None):
        return ArrayList([span for span, begin, stop in self.spans if begin <= end and stop >= start and (kind is None or kind is object or isinstance(span, kind))])

    def getSpanStart(self, span):
        return next((begin for item, begin, stop in self.spans if item is span), -1)

    def getSpanEnd(self, span):
        return next((stop for item, begin, stop in self.spans if item is span), -1)

    def length(self):
        return len(self.text)

    def charAt(self, index):
        return self.text[int(index)]

    def subSequence(self, start, end):
        out = SpannableStringBuilder(self.text[int(start):int(end)])
        out.spans = [[span, max(0, begin - start), min(end, stop) - start] for span, begin, stop in self.spans if begin < end and stop > start]
        return out

    def toString(self):
        return self.text

    def __len__(self):
        return len(self.text)

    def __eq__(self, other):
        return str(other) == self.text

    def __hash__(self):
        return hash(self.text)

    def __getitem__(self, key):
        return self.text[key]

    def __contains__(self, text):
        return str(text) in self.text

    def __add__(self, other):
        return self.text + str(other)

    def describe(self):
        out = []
        for span, start, end in self.spans:
            entry = span.describe() if isinstance(span, Span) else None
            if entry and end > start:
                out.append(dict(entry, start=len(self.text[:start].encode("utf-16-le")) // 2, end=len(self.text[:end].encode("utf-16-le")) // 2))
        return out


class Span(JavaObject):
    _path = "android.text.style.CharacterStyle"

    def describe(self):
        return None

    def updateDrawState(self, paint):
        pass


class MetricSpan(Span):
    _path = "android.text.style.MetricAffectingSpan"

    def updateMeasureState(self, paint):
        self.updateDrawState(paint)


class StyleSpan(MetricSpan):
    _path = "android.text.style.StyleSpan"

    def __init__(self, style=0, *args):
        self.style = int(style)

    def getStyle(self):
        return self.style

    def describe(self):
        return {"bold": bool(self.style & 1), "italic": bool(self.style & 2)}

    def updateDrawState(self, paint):
        face = paint.face if paint.face is not None else Typeface.DEFAULT
        paint.face = Typeface("bold" if self.style & 1 else face.weight, face.italic or bool(self.style & 2), face.family, face.path)


class ForegroundColorSpan(Span):
    _path = "android.text.style.ForegroundColorSpan"

    def __init__(self, color=0):
        self.color = int(color)

    def getForegroundColor(self):
        return self.color

    def describe(self):
        return {"color": self.color}

    def updateDrawState(self, paint):
        paint.setColor(self.color)


class BackgroundColorSpan(Span):
    _path = "android.text.style.BackgroundColorSpan"

    def __init__(self, color=0):
        self.color = int(color)

    def getBackgroundColor(self):
        return self.color

    def describe(self):
        return {"background": self.color}

    def updateDrawState(self, paint):
        paint.bgColor = self.color


class UnderlineSpan(Span):
    _path = "android.text.style.UnderlineSpan"

    def describe(self):
        return {"underline": True}

    def updateDrawState(self, paint):
        paint.setUnderlineText(True)


class StrikethroughSpan(Span):
    _path = "android.text.style.StrikethroughSpan"

    def describe(self):
        return {"strike": True}

    def updateDrawState(self, paint):
        paint.setStrikeThruText(True)


class RelativeSizeSpan(MetricSpan):
    _path = "android.text.style.RelativeSizeSpan"

    def __init__(self, scale=1.0):
        self.scale = float(scale)

    def getSizeChange(self):
        return self.scale

    def describe(self):
        return {"scale": self.scale}

    def updateDrawState(self, paint):
        paint.setTextSize(paint.getTextSize() * self.scale)


class ScaleXSpan(MetricSpan):
    _path = "android.text.style.ScaleXSpan"

    def __init__(self, scale=1.0):
        self.scale = float(scale)

    def getScaleX(self):
        return self.scale

    def updateDrawState(self, paint):
        paint.setTextScaleX(paint.getTextScaleX() * self.scale)


class AbsoluteSizeSpan(MetricSpan):
    _path = "android.text.style.AbsoluteSizeSpan"

    def __init__(self, size=16, dip=False):
        self.dip = bool(dip)
        self.given = int(size)
        self.size = float(size) if dip else float(size) / DENSITY

    def getSize(self):
        return self.given

    def getDip(self):
        return self.dip

    def describe(self):
        return {"size": self.size}

    def updateDrawState(self, paint):
        paint.setTextSize(self.size * DENSITY)


class _ShiftSpan(MetricSpan):
    def describe(self):
        return {"shift": self._shift}

    def updateDrawState(self, paint):
        paint.baselineShift += int(paint.ascent() * self._shift)


class SuperscriptSpan(_ShiftSpan):
    _path = "android.text.style.SuperscriptSpan"
    _shift = 0.5


class SubscriptSpan(_ShiftSpan):
    _path = "android.text.style.SubscriptSpan"
    _shift = -0.5


class TypefaceSpan(MetricSpan):
    _path = "android.text.style.TypefaceSpan"

    def __init__(self, face="", *args):
        self.face = face if isinstance(face, Typeface) else Typeface.create(face)
        self.tones = [int(value) for value in args if isinstance(value, int) and not isinstance(value, bool)]

    def getFamily(self):
        return "monospace" if self.face.family == "mono" else self.face.family or "sans-serif"

    def getTypeface(self):
        return self.face

    def describe(self):
        return {"bold": self.face.weight != "regular", "italic": bool(self.face.italic), "mono": self.face.family == "mono"}

    def updateDrawState(self, paint):
        face = paint.face if paint.face is not None else Typeface.DEFAULT
        paint.face = Typeface(self.face.weight if self.face.weight != "regular" else face.weight, self.face.italic or face.italic, self.face.family or face.family, self.face.path or face.path)


class MaskFilterSpan(Span):
    _path = "android.text.style.MaskFilterSpan"

    def __init__(self, value=None):
        self.value = value

    def getMaskFilter(self):
        return self.value

    def updateDrawState(self, paint):
        paint.setMaskFilter(self.value)


class ClickableSpan(Span):
    _path = "android.text.style.ClickableSpan"

    def onClick(self, view):
        pass

    def describe(self):
        import _ayu_ui
        return {"click": _ayu_ui.span_id(self)}

    def updateDrawState(self, paint):
        if isinstance(paint, TextPaint) and paint.linkColor:
            paint.setColor(paint.linkColor)
        paint.setUnderlineText(True)


class URLSpan(ClickableSpan):
    _path = "android.text.style.URLSpan"

    def __init__(self, url="", *args):
        self.url = str(url)

    def getURL(self):
        return self.url

    def onClick(self, view=None):
        _ayu.call_quiet("chat.openURL", self.url)


class ReplacementSpan(MetricSpan):
    _path = "android.text.style.ReplacementSpan"

    def getSize(self, paint, text, start, end, metrics):
        return 0

    def draw(self, canvas, text, start, end, x, top, y, bottom, paint):
        pass

    def updateDrawState(self, paint):
        pass


class DynamicDrawableSpan(ReplacementSpan):
    _path = "android.text.style.DynamicDrawableSpan"
    ALIGN_BOTTOM = 0
    ALIGN_BASELINE = 1
    ALIGN_CENTER = 2

    def getDrawable(self):
        return None

    def getSize(self, paint, text, start, end, metrics):
        found = self.getDrawable()
        if found is None:
            return 0
        box = found.getBounds()
        if metrics is not None:
            if getattr(self, "level", 0) == 2:
                spare = max(0, box.bottom - metrics.descent + metrics.ascent)
                metrics.ascent -= (spare + 1) // 2
                metrics.descent += spare // 2
            else:
                metrics.ascent, metrics.descent = -box.bottom, 0
            metrics.top, metrics.bottom = metrics.ascent, metrics.descent
        return box.right

    def draw(self, canvas, text, start, end, x, top, y, bottom, paint):
        found = self.getDrawable()
        if found is None:
            return
        height = found.getBounds().bottom
        level = getattr(self, "level", 0)
        place = {1: y - height, 2: (top + bottom) / 2 - height / 2}.get(level, bottom - height)
        canvas.save()
        canvas.translate(x, place)
        found.draw(canvas)
        canvas.restore()


class ImageSpan(DynamicDrawableSpan):
    _path = "android.text.style.ImageSpan"

    def __init__(self, *args):
        items = [item for item in args if isinstance(item, (Bitmap, Drawable, Uri)) or isinstance(getattr(item, "name", None), str)]
        source = items[0] if items else None
        numbers = [item for item in args if type(item) is int]
        self.level = numbers[-1] if numbers and numbers[-1] in (0, 1, 2) else 0
        if isinstance(source, Bitmap):
            source = BitmapDrawable(source)
            source.setBounds(0, 0, source.getIntrinsicWidth(), source.getIntrinsicHeight())
        elif isinstance(source, Uri):
            source = Drawable.createFromPath(source.getPath())
        elif source is not None and not isinstance(source, Drawable):
            source = resource_drawable(source)
        if source is not None and source.getBounds().isEmpty():
            source.setBounds(0, 0, max(0, source.getIntrinsicWidth()), max(0, source.getIntrinsicHeight()))
        self.drawable = source

    def getDrawable(self):
        return self.drawable

    def getVerticalAlignment(self):
        return self.level

    def describe(self):
        import _ayu_ui
        if self.drawable is None:
            return None
        box = self.drawable.getBounds()
        out = _ayu_ui.image_out(self.drawable)
        return {"image": out, "side": [round(box.right / DENSITY, 3), round(box.bottom / DENSITY, 3)], "align": self.level} if out is not None else None


class ColoredImageSpan(ImageSpan):
    _path = "org.telegram.ui.Components.ColoredImageSpan"
    ALIGN_DEFAULT = 0

    def __init__(self, *args):
        super().__init__(*args)
        self.level = 2
        self.side = None
        self.color = None
        self.shift = [0.0, 0.0]
        self.scale = [1.0, 1.0]
        self.opacity = 1.0
        self.usePaintColor = True
        self.recolorDrawable = True

    def setSize(self, value):
        self.side = int(value)
        if self.drawable is not None:
            self.drawable.setBounds(0, 0, self.side, self.side)

    def setWidth(self, value):
        self.side = int(value)

    def setTranslateX(self, value):
        self.shift[0] = float(value)

    def setTranslateY(self, value):
        self.shift[1] = float(value)

    def translate(self, x, y):
        self.shift = [float(x), float(y)]

    def setTopOffset(self, value):
        self.shift[1] = float(value)

    def setScale(self, x, y=None):
        self.scale = [float(x), float(x if y is None else y)]

    def setAlpha(self, value):
        self.opacity = float(value)

    def setRelativeSize(self, metrics, *args):
        self.setSize(abs(metrics.descent) + abs(metrics.ascent))

    def setColorKey(self, value):
        self.color = phantom("org.telegram.ui.ActionBar.Theme").getColor(value)
        self.usePaintColor = False

    def setOverrideColor(self, value):
        self.color = int(value)
        self.usePaintColor = False

    def getSize(self, paint, text, start, end, metrics):
        width = super().getSize(paint, text, start, end, metrics)
        return int((self.side or width) * abs(self.scale[0]))

    def _shaded(self, color):
        found = self.drawable
        if color is not None and self.recolorDrawable and isinstance(found, ResourceDrawable):
            found._tint = color
        return found

    def describe(self):
        self._shaded(self.color)
        out = super().describe()
        if out is not None:
            out["align"] = 2
            if self.shift[1]:
                out["down"] = round(self.shift[1] / DENSITY, 3)
        return out

    def draw(self, canvas, text, start, end, x, top, y, bottom, paint):
        found = self._shaded(self.color if self.color is not None else paint.getColor())
        if found is None:
            return
        box = found.getBounds()
        canvas.save()
        canvas.translate(x + self.shift[0], (top + bottom) / 2 - box.height() / 2 + self.shift[1])
        if self.scale != [1.0, 1.0]:
            canvas.scale(self.scale[0], self.scale[1], 0, box.height() / 2)
        found.setAlpha(int(255 * self.opacity))
        found.draw(canvas)
        canvas.restore()


class LeadingMarginSpan(Span):
    _path = "android.text.style.LeadingMarginSpan"

    def __init__(self, first=0, rest=None):
        self.margins = (int(first), int(first if rest is None else rest))

    def getLeadingMargin(self, first):
        return self.margins[0 if first else 1]


class QuoteSpan(LeadingMarginSpan):
    _path = "android.text.style.QuoteSpan"

    def __init__(self, color=-16776961, stripe=2, gap=2):
        super().__init__(int(stripe) + int(gap))
        self.color = int(color)

    def getColor(self):
        return self.color


class BulletSpan(LeadingMarginSpan):
    _path = "android.text.style.BulletSpan"

    def __init__(self, gap=2, color=0, radius=4):
        super().__init__(2 * int(radius) + int(gap))
        self.color = int(color)


class AlignmentSpan(Span):
    _path = "android.text.style.AlignmentSpan.Standard"

    def __init__(self, value=None):
        self.value = value

    def getAlignment(self):
        return self.value


class LineHeightSpan(Span):
    _path = "android.text.style.LineHeightSpan.Standard"

    def __init__(self, height=0):
        self.height = int(height)

    def getHeight(self):
        return self.height


class TextUtils(JavaObject):
    _path = "android.text.TextUtils"

    @staticmethod
    def isEmpty(text=None):
        return text is None or is_phantom(text) or len(str(text)) == 0

    @staticmethod
    def equals(left, right):
        return left == right or (left is not None and right is not None and str(left) == str(right))

    @staticmethod
    def join(separator, values):
        return str(separator).join(str(value) for value in values)

    @staticmethod
    def concat(*values):
        out = SpannableStringBuilder()
        for value in values:
            out.append(value)
        return out

    @staticmethod
    def isDigitsOnly(text):
        return all(char.isdigit() for char in str(text))

    @staticmethod
    def htmlEncode(text):
        import html
        return html.escape(str(text))

    @staticmethod
    def split(text, pattern):
        import re
        return ArrayList(re.split(str(pattern), str(text))) if str(text) else ArrayList()

    @staticmethod
    def indexOf(text, value, *args):
        return str(text).find(str(value), *args)

    @staticmethod
    def substring(text, start, end):
        return str(text)[int(start):int(end)]

    @staticmethod
    def replace(text, sources, targets):
        text = str(text)
        for source, target in zip(sources, targets):
            text = text.replace(str(source), str(target))
        return text

    @staticmethod
    def ellipsize(text, paint=None, room=0, where=None, *args):
        return ellipsize(text, paint, room, where)

    @staticmethod
    def getTrimmedLength(text):
        return len(str(text).strip())


TextUtils.TruncateAt = java_enum("android.text.TextUtils.TruncateAt", ("START", "MIDDLE", "END", "MARQUEE", "END_SMALL"))


class Html(JavaObject):
    _path = "android.text.Html"
    FROM_HTML_MODE_LEGACY = 0
    FROM_HTML_MODE_COMPACT = 63

    @staticmethod
    def fromHtml(source, *args):
        import client_utils
        text = str(source).replace("<p>", "").replace("</p>", "\n").replace("<li>", "\u2022 ").replace("</li>", "\n")
        value, entities = client_utils.parse_html(text)
        out = SpannableStringBuilder(value)
        raw = value.encode("utf-16-le")
        for entity in entities:
            start = len(raw[:entity["offset"] * 2].decode("utf-16-le"))
            end = len(raw[:(entity["offset"] + entity["length"]) * 2].decode("utf-16-le"))
            kind = entity["type"]
            span = {"bold": lambda: StyleSpan(1), "italic": lambda: StyleSpan(2), "underline": UnderlineSpan, "strikethrough": StrikethroughSpan, "code": lambda: TypefaceSpan("monospace"), "pre": lambda: TypefaceSpan("monospace"), "text_link": lambda: URLSpan(entity.get("url") or "")}.get(kind)
            if span is not None:
                out.setSpan(span(), start, end)
        return out

    @staticmethod
    def escapeHtml(text):
        import html
        return html.escape(str(text))


class InputType(JavaObject):
    _path = "android.text.InputType"
    TYPE_NULL = 0
    TYPE_CLASS_TEXT = 1
    TYPE_CLASS_NUMBER = 2
    TYPE_CLASS_PHONE = 3
    TYPE_CLASS_DATETIME = 4
    TYPE_TEXT_FLAG_CAP_CHARACTERS = 4096
    TYPE_TEXT_FLAG_CAP_WORDS = 8192
    TYPE_TEXT_FLAG_CAP_SENTENCES = 16384
    TYPE_TEXT_FLAG_AUTO_CORRECT = 32768
    TYPE_TEXT_FLAG_MULTI_LINE = 131072
    TYPE_TEXT_FLAG_NO_SUGGESTIONS = 524288
    TYPE_TEXT_VARIATION_URI = 16
    TYPE_TEXT_VARIATION_EMAIL_ADDRESS = 32
    TYPE_TEXT_VARIATION_PASSWORD = 128
    TYPE_TEXT_VARIATION_VISIBLE_PASSWORD = 144
    TYPE_NUMBER_FLAG_SIGNED = 4096
    TYPE_NUMBER_FLAG_DECIMAL = 8192
    TYPE_NUMBER_VARIATION_PASSWORD = 16


class LengthFilter(JavaObject):
    _path = "android.text.InputFilter.LengthFilter"

    def __init__(self, limit=0):
        self.limit = int(limit)


class InputFilter(JavaObject):
    _path = "android.text.InputFilter"
    LengthFilter = LengthFilter


class TextWatcher(JavaObject):
    _path = "android.text.TextWatcher"

    def beforeTextChanged(self, *args):
        pass

    onTextChanged = beforeTextChanged
    afterTextChanged = beforeTextChanged


class MediaMetadataRetriever(JavaObject):
    _path = "android.media.MediaMetadataRetriever"
    METADATA_KEY_ALBUM = 1
    METADATA_KEY_ARTIST = 2
    METADATA_KEY_TITLE = 7
    METADATA_KEY_DURATION = 9
    METADATA_KEY_MIMETYPE = 12
    METADATA_KEY_VIDEO_WIDTH = 18
    METADATA_KEY_VIDEO_HEIGHT = 19
    METADATA_KEY_VIDEO_ROTATION = 24
    METADATA_KEY_BITRATE = 20

    def __init__(self):
        self.info = {}

    def setDataSource(self, *args):
        self.info = _ayu.call_quiet("media.info", _ayu_fs.real(str(args[-1]))) or {}

    def extractMetadata(self, key):
        value = self.info.get({1: "album", 2: "artist", 7: "title", 9: "duration", 12: "mime", 18: "width", 19: "height", 24: "rotation", 20: "bitrate"}.get(key, ""))
        return None if value is None else str(value)

    def getFrameAtTime(self, *args):
        return None

    def getEmbeddedPicture(self):
        return None

    def release(self):
        pass

    close = release


for _name, _base in {
    "android.content.BroadcastReceiver": None,
    "android.content.IntentFilter": None,
    "android.content.ServiceConnection": None,
    "android.os.Parcelable": None,
    "android.text.method.LinkMovementMethod": None,
    "android.text.method.PasswordTransformationMethod": None
}.items():
    provide(_name, _base)

phantom("android.text.method.LinkMovementMethod").getInstance = staticmethod(lambda: None)
phantom("android.text.method.PasswordTransformationMethod").getInstance = staticmethod(lambda: "password")

for _class in (Looper, MessageQueue, HandlerThread, Message, Handler, Build, Version, VersionCodes, Bundle, Environment, SystemClock, VibrationEffect, Vibrator, AsyncTask, Uri, UriBuilder, Intent, ComponentName, ClipData, ClipboardManager, SharedPreferences, PreferencesEditor, Resources, Configuration, DisplayMetrics, Context, ActivityNotFoundException, ContentResolver, PackageInfo, PackageManager, Notification, NotificationBuilder, NotificationManager, Log, TypedValue, Base64, Pair, Size, ContextCompat, FileProvider, Spanned, SpannableStringBuilder, Span, MetricSpan, StyleSpan, ForegroundColorSpan, BackgroundColorSpan, UnderlineSpan, StrikethroughSpan, RelativeSizeSpan, ScaleXSpan, AbsoluteSizeSpan, SuperscriptSpan, SubscriptSpan, TypefaceSpan, MaskFilterSpan, ClickableSpan, URLSpan, ReplacementSpan, DynamicDrawableSpan, ImageSpan, ColoredImageSpan, LeadingMarginSpan, QuoteSpan, BulletSpan, AlignmentSpan, LineHeightSpan, TextUtils, Html, InputType, InputFilter, LengthFilter, TextWatcher, MediaMetadataRetriever):
    register({_class._path: _class})

register({
    "android.os.VibratorManager": Vibrator,
    "android.content.ContextWrapper": Context,
    "android.text.SpannableString": SpannableStringBuilder,
    "android.text.Spannable": SpannableStringBuilder,
    "android.text.Editable": SpannableStringBuilder,
    "android.text.style.LeadingMarginSpan.Standard": LeadingMarginSpan,
    "org.telegram.ui.Components.TypefaceSpan": TypefaceSpan,
    "androidx.core.app.NotificationManagerCompat": NotificationManager,
    "androidx.core.app.ActivityCompat": ContextCompat,
    "androidx.core.util.Pair": Pair,
    "android.app.Notification.Builder": NotificationBuilder
})
