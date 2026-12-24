import datetime
import os
import threading
import time

import _ayu
import _ayu_android
import _ayu_fs
import _ayu_graphics as art
import _ayu_jlang
import _ayu_ui as ui
from _ayu_android import Bundle, Context, ContentResolver, Intent, NotificationBuilder, SharedPreferences, Uri, start_intent
from _ayu_java import ArrayList, HashMap, HashSet, JavaClass, JavaObject, implements, is_phantom, notify, path_of, phantom, provide, real, register
from _ayu_jlang import Throwable

DENSITY = ui.DENSITY


def device():
    value = _ayu.call_quiet("device.state")
    return value if isinstance(value, dict) else {}


class Bean(JavaObject):
    def __init__(self, *args):
        self._values = {}

    def _named(self, name):
        return name[:1].lower() + name[1:]

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if name.startswith(("set", "add", "put", "enable")) and len(name) > 3 or name == "extend":
            key = self._named(name[3:] if not name.startswith("enable") else name[6:]) if name != "extend" else name

            def change(*args):
                self._values[key] = args[0] if len(args) == 1 else args or True
                return self
            return change
        for start in ("get", "is", "has", "can", "should"):
            if name.startswith(start) and name[len(start):len(start) + 1].isupper():
                return lambda *args: self._values.get(self._named(name[len(start):]), False if start != "get" else None)
        if name == "build":
            return lambda: self
        values = self.__dict__.get("_values", {})
        if name in values:
            return values[name]
        return super().__getattr__(name)


class DialogInterface(JavaObject):
    _path = "android.content.DialogInterface"
    BUTTON_POSITIVE = -1
    BUTTON_NEGATIVE = -2
    BUTTON_NEUTRAL = -3
    BUTTON1 = -1
    BUTTON2 = -2
    BUTTON3 = -3


class ContentValues(HashMap):
    _path = "android.content.ContentValues"

    def getAsString(self, key):
        value = self.get(key)
        return None if value is None else str(value)

    def _number(self, key, kind):
        try:
            return None if self.get(key) is None else kind(self.get(key))
        except (TypeError, ValueError):
            return None

    def getAsInteger(self, key):
        return self._number(key, int)

    getAsLong = getAsInteger
    getAsShort = getAsInteger
    getAsByte = getAsInteger

    def getAsDouble(self, key):
        return self._number(key, float)

    getAsFloat = getAsDouble

    def getAsBoolean(self, key):
        value = self.get(key)
        return None if value is None else value.lower() == "true" if isinstance(value, str) else bool(value)

    def putNull(self, key):
        self[key] = None


class ContentUris(JavaObject):
    _path = "android.content.ContentUris"

    @staticmethod
    def withAppendedId(uri, identifier):
        return Uri.parse(str(uri).rstrip("/") + "/" + str(int(identifier)))

    @staticmethod
    def parseId(uri):
        try:
            return int(str(uri).rstrip("/").rsplit("/", 1)[-1])
        except ValueError:
            return -1


class ClipDescription(JavaObject):
    _path = "android.content.ClipDescription"
    MIMETYPE_TEXT_PLAIN = "text/plain"
    MIMETYPE_TEXT_HTML = "text/html"
    MIMETYPE_TEXT_URILIST = "text/uri-list"
    MIMETYPE_TEXT_INTENT = "text/vnd.android.intent"


class BroadcastReceiver(JavaObject):
    _path = "android.content.BroadcastReceiver"

    def onReceive(self, context, intent):
        pass

    def goAsync(self):
        return self

    def isOrderedBroadcast(self):
        return False

    def isInitialStickyBroadcast(self):
        return False

    def _idle(self, *args):
        pass

    finish = abortBroadcast = setResultCode = setResultData = setResult = _idle


class IntentFilter(JavaObject):
    _path = "android.content.IntentFilter"
    SYSTEM_HIGH_PRIORITY = 1000

    def __init__(self, action=None, *args):
        self._actions = list(action._actions) if isinstance(action, IntentFilter) else [str(action)] if action else []

    def addAction(self, action):
        if str(action) not in self._actions:
            self._actions.append(str(action))

    def hasAction(self, action):
        return str(action) in self._actions

    def countActions(self):
        return len(self._actions)

    def getAction(self, index):
        return self._actions[int(index)]

    def actionsIterator(self):
        return ArrayList(self._actions).iterator()

    def _idle(self, *args):
        pass

    addCategory = addDataScheme = addDataAuthority = addDataPath = addDataType = setPriority = _idle


_receivers = []


def _battery_intent():
    state = device()
    level = state.get("battery")
    level = 100 if not isinstance(level, (int, float)) or level < 0 else int(round(level * 100))
    charging, full = bool(state.get("charging")), bool(state.get("full"))
    intent = Intent(Intent.ACTION_BATTERY_CHANGED)
    for key, value in {"level": level, "scale": 100, "status": BatteryManager.BATTERY_STATUS_FULL if full else BatteryManager.BATTERY_STATUS_CHARGING if charging else BatteryManager.BATTERY_STATUS_DISCHARGING, "plugged": 1 if charging or full else 0, "health": 2, "present": True, "temperature": 250, "voltage": 4000, "technology": "Li-ion"}.items():
        intent.putExtra(key, value)
    return intent


def register_receiver(receiver, filter, *args):
    receiver, filter = real(receiver), real(filter)
    space = _ayu.current()
    sticky = _battery_intent() if filter is not None and filter.hasAction(Intent.ACTION_BATTERY_CHANGED) else None
    if receiver is None:
        return sticky
    entry = (space, receiver, filter)
    _receivers.append(entry)
    space.scope.register_cleanup(lambda: _receivers.remove(entry) if entry in _receivers else None)
    if sticky is not None:
        _ayu.later(receiver.onReceive, 0, ui.LaunchActivity.instance, sticky)
    return sticky


def unregister_receiver(receiver):
    _receivers[:] = [entry for entry in _receivers if entry[1] is not receiver]


def send_broadcast(intent, *args):
    if real(intent) is None:
        return False
    found = [entry for entry in list(_receivers) if entry[2] is not None and entry[2].hasAction(intent.getAction())]
    for space, receiver, filter in found:
        with _ayu.using(space):
            _ayu.later(receiver.onReceive, 0, ui.LaunchActivity.instance, intent)
    return bool(found)


Intent.ACTION_BATTERY_CHANGED = "android.intent.action.BATTERY_CHANGED"
Intent.ACTION_BATTERY_LOW = "android.intent.action.BATTERY_LOW"
Intent.ACTION_POWER_CONNECTED = "android.intent.action.ACTION_POWER_CONNECTED"
Intent.ACTION_POWER_DISCONNECTED = "android.intent.action.ACTION_POWER_DISCONNECTED"
Intent.ACTION_SCREEN_ON = "android.intent.action.SCREEN_ON"
Intent.ACTION_SCREEN_OFF = "android.intent.action.SCREEN_OFF"
Intent.ACTION_USER_PRESENT = "android.intent.action.USER_PRESENT"
Intent.ACTION_TIME_TICK = "android.intent.action.TIME_TICK"
Intent.ACTION_HEADSET_PLUG = "android.intent.action.HEADSET_PLUG"
Intent.ACTION_MEDIA_SCANNER_SCAN_FILE = "android.intent.action.MEDIA_SCANNER_SCAN_FILE"
Intent.ACTION_WEB_SEARCH = "android.intent.action.WEB_SEARCH"
Intent.ACTION_EDIT = "android.intent.action.EDIT"
Intent.EXTRA_EMAIL = "android.intent.extra.EMAIL"
Intent.EXTRA_MIME_TYPES = "android.intent.extra.MIME_TYPES"
Intent.EXTRA_INTENT = "android.intent.extra.INTENT"
Intent.EXTRA_HTML_TEXT = "android.intent.extra.HTML_TEXT"
Intent.CATEGORY_LAUNCHER = "android.intent.category.LAUNCHER"
Intent.CATEGORY_HOME = "android.intent.category.HOME"
Intent.FLAG_ACTIVITY_SINGLE_TOP = 0x20000000
Intent.FLAG_ACTIVITY_NO_ANIMATION = 0x00010000
Intent.FLAG_ACTIVITY_NO_HISTORY = 0x40000000
Intent.FLAG_ACTIVITY_CLEAR_WHEN_TASK_RESET = 0x00080000
Intent.FLAG_INCLUDE_STOPPED_PACKAGES = 32


class LocalBroadcastManager(JavaObject):
    _path = "androidx.localbroadcastmanager.content.LocalBroadcastManager"

    @staticmethod
    def getInstance(context=None):
        return LocalBroadcastManager()

    def registerReceiver(self, receiver, filter):
        register_receiver(receiver, filter)

    def unregisterReceiver(self, receiver):
        unregister_receiver(receiver)

    def sendBroadcast(self, intent):
        return send_broadcast(intent)

    sendBroadcastSync = sendBroadcast


class PendingIntent(JavaObject):
    _path = "android.app.PendingIntent"
    FLAG_ONE_SHOT = 0x40000000
    FLAG_NO_CREATE = 0x20000000
    FLAG_CANCEL_CURRENT = 0x10000000
    FLAG_UPDATE_CURRENT = 0x08000000
    FLAG_IMMUTABLE = 0x04000000
    FLAG_MUTABLE = 0x02000000

    def __init__(self, kind="activity", code=0, intent=None):
        self._kind = kind
        self._code = code
        self._intent = intent
        self._live = True

    @staticmethod
    def getActivity(context, code, intent, *args):
        return PendingIntent("activity", code, intent)

    getActivities = getActivity
    getService = getActivity
    getForegroundService = getActivity

    @staticmethod
    def getBroadcast(context, code, intent, *args):
        return PendingIntent("broadcast", code, intent)

    def send(self, *args):
        if not self._live or real(self._intent) is None:
            return
        if self._kind == "broadcast":
            send_broadcast(self._intent)
        else:
            start_intent(self._intent[0] if isinstance(self._intent, (list, tuple)) and self._intent else self._intent)

    def cancel(self):
        self._live = False

    def getIntentSender(self):
        return self

    def __eq__(self, other):
        return isinstance(other, PendingIntent) and (other._kind, other._code) == (self._kind, self._code) and getattr(other._intent, "action", None) == getattr(self._intent, "action", None)

    def __hash__(self):
        return hash((self._kind, self._code))


class AlarmManager(JavaObject):
    _path = "android.app.AlarmManager"
    RTC_WAKEUP = 0
    RTC = 1
    ELAPSED_REALTIME_WAKEUP = 2
    ELAPSED_REALTIME = 3
    INTERVAL_FIFTEEN_MINUTES = 900000
    INTERVAL_HALF_HOUR = 1800000
    INTERVAL_HOUR = 3600000
    INTERVAL_HALF_DAY = 43200000
    INTERVAL_DAY = 86400000

    def _alarms(self):
        return _ayu.current().state.setdefault("alarms", [])

    def _plan(self, kind, moment, period, targets):
        target = next((item for item in targets if isinstance(item, PendingIntent) or implements(item, "onAlarm") or callable(item)), None)
        if target is None:
            return
        self.cancel(target)
        present = time.time() * 1000 if int(kind) < 2 else phantom("android.os.SystemClock").elapsedRealtime()
        entry = {"target": target}

        def ring():
            if period:
                entry["timer"] = _ayu.later(ring, max(1000, int(period)))
            elif entry in self._alarms():
                self._alarms().remove(entry)
            if isinstance(target, PendingIntent):
                target.send()
            else:
                notify(target, "onAlarm")
        entry["timer"] = _ayu.later(ring, max(0, int(float(moment) - present)))
        self._alarms().append(entry)

    def set(self, kind, moment, *targets):
        self._plan(kind, moment, 0, targets)

    setExact = set
    setAndAllowWhileIdle = set
    setExactAndAllowWhileIdle = set

    def setWindow(self, kind, moment, length, *targets):
        self._plan(kind, moment, 0, targets)

    def setRepeating(self, kind, moment, period, *targets):
        self._plan(kind, moment, period, targets)

    setInexactRepeating = setRepeating

    def setAlarmClock(self, info, target):
        self._plan(0, getattr(info, "_moment", 0), 0, (target,))

    def cancel(self, target):
        for entry in [entry for entry in self._alarms() if entry["target"] is target or entry["target"] == target]:
            _ayu.cancel(entry["timer"])
            self._alarms().remove(entry)

    def canScheduleExactAlarms(self):
        return True


class AlarmClockInfo(JavaObject):
    _path = "android.app.AlarmManager.AlarmClockInfo"

    def __init__(self, moment, shown=None):
        self._moment = int(moment)

    def getTriggerTime(self):
        return self._moment


class NotificationChannel(Bean):
    _path = "android.app.NotificationChannel"
    DEFAULT_CHANNEL_ID = "miscellaneous"

    def __init__(self, identifier="", name="", importance=3):
        super().__init__()
        self._values.update(id=str(identifier), name=str(name or ""), importance=int(importance))


class NotificationChannelGroup(Bean):
    _path = "android.app.NotificationChannelGroup"

    def __init__(self, identifier="", name=""):
        super().__init__()
        self._values.update(id=str(identifier), name=str(name or ""))


class NotificationCompat(JavaObject):
    _path = "androidx.core.app.NotificationCompat"
    PRIORITY_DEFAULT = 0
    PRIORITY_HIGH = 1
    PRIORITY_LOW = -1
    PRIORITY_MAX = 2
    PRIORITY_MIN = -2
    DEFAULT_ALL = -1
    DEFAULT_SOUND = 1
    DEFAULT_VIBRATE = 2
    DEFAULT_LIGHTS = 4
    VISIBILITY_PUBLIC = 1
    VISIBILITY_PRIVATE = 0
    VISIBILITY_SECRET = -1
    CATEGORY_MESSAGE = "msg"
    CATEGORY_ALARM = "alarm"
    CATEGORY_CALL = "call"
    CATEGORY_REMINDER = "reminder"
    CATEGORY_PROGRESS = "progress"
    CATEGORY_SERVICE = "service"
    CATEGORY_STATUS = "status"
    FLAG_ONGOING_EVENT = 2
    FLAG_AUTO_CANCEL = 16
    Builder = NotificationBuilder


class _BigText(Bean):
    _path = "androidx.core.app.NotificationCompat.BigTextStyle"
    _text = None

    def bigText(self, text):
        self._text = str(text or "")
        return self

    def setBuilder(self, builder):
        if self._text and real(builder) is not None:
            builder.text = self._text


def _styled(self, style):
    text = getattr(style, "_text", None)
    if text:
        self.text = text
    return self


NotificationBuilder.setStyle = _styled


class DownloadManager(JavaObject):
    _path = "android.app.DownloadManager"
    ACTION_DOWNLOAD_COMPLETE = "android.intent.action.DOWNLOAD_COMPLETE"
    EXTRA_DOWNLOAD_ID = "extra_download_id"
    COLUMN_ID = "_id"
    COLUMN_TITLE = "title"
    COLUMN_STATUS = "status"
    COLUMN_REASON = "reason"
    COLUMN_LOCAL_URI = "local_uri"
    COLUMN_LOCAL_FILENAME = "local_filename"
    COLUMN_BYTES_DOWNLOADED_SO_FAR = "bytes_so_far"
    COLUMN_TOTAL_SIZE_BYTES = "total_size"
    COLUMN_URI = "uri"
    COLUMN_MEDIA_TYPE = "media_type"
    STATUS_PENDING = 1
    STATUS_RUNNING = 2
    STATUS_PAUSED = 4
    STATUS_SUCCESSFUL = 8
    STATUS_FAILED = 16
    ERROR_UNKNOWN = 1000

    def _jobs(self):
        return _ayu.current().state.setdefault("downloads", {})

    def enqueue(self, request):
        identifier = _ayu.next_id("download")
        identifier = int("".join(filter(str.isdigit, str(identifier))) or len(self._jobs()) + 1)
        name = str(request._uri).split("?")[0].rstrip("/").rsplit("/", 1)[-1] or "file"
        target = request._target or "/sdcard/Download/" + name
        job = {"_id": identifier, "title": request._values.get("title") or name, "uri": str(request._uri), "status": 1, "reason": 0, "bytes_so_far": 0, "total_size": -1, "local_uri": "file://" + target, "local_filename": target, "media_type": request._values.get("mimeType") or "", "live": True}
        self._jobs()[identifier] = job

        def work():
            import requests
            try:
                job["status"] = self.STATUS_RUNNING
                path = _ayu_fs.real(target)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with requests.get(job["uri"], headers=dict(request._headers), stream=True, timeout=60) as answer:
                    answer.raise_for_status()
                    job["total_size"] = int(answer.headers.get("Content-Length") or -1)
                    job["media_type"] = job["media_type"] or answer.headers.get("Content-Type", "").split(";")[0]
                    with open(path, "wb") as file:
                        for part in answer.iter_content(65536):
                            if not job["live"]:
                                return
                            file.write(part)
                            job["bytes_so_far"] += len(part)
                job["total_size"] = job["bytes_so_far"]
                job["status"] = self.STATUS_SUCCESSFUL
            except Exception as error:
                job["status"], job["reason"] = self.STATUS_FAILED, getattr(getattr(error, "response", None), "status_code", None) or self.ERROR_UNKNOWN
                _ayu.log("warn", "The download failed: " + str(error))
            intent = Intent(self.ACTION_DOWNLOAD_COMPLETE)
            intent.putExtra(self.EXTRA_DOWNLOAD_ID, identifier)
            send_broadcast(intent)
        _ayu.spawn(work, name="download")
        return identifier

    def query(self, request):
        columns = ["_id", "title", "uri", "status", "reason", "bytes_so_far", "total_size", "local_uri", "local_filename", "media_type"]
        cursor = MatrixCursor(columns)
        wanted = getattr(request, "_ids", None)
        for identifier, job in self._jobs().items():
            if (not wanted or identifier in wanted) and job["status"] & getattr(request, "_status", 31):
                cursor.addRow([job[name] for name in columns])
        return cursor

    def remove(self, *identifiers):
        count = 0
        for identifier in identifiers:
            job = self._jobs().pop(int(identifier), None)
            if job is not None:
                job["live"] = False
                count += 1
        return count

    def getUriForDownloadedFile(self, identifier):
        job = self._jobs().get(int(identifier))
        return Uri.parse(job["local_uri"]) if job is not None and job["status"] == self.STATUS_SUCCESSFUL else None

    def getMimeTypeForDownloadedFile(self, identifier):
        job = self._jobs().get(int(identifier))
        return job["media_type"] or None if job is not None else None


class DownloadRequest(Bean):
    _path = "android.app.DownloadManager.Request"
    VISIBILITY_VISIBLE = 0
    VISIBILITY_VISIBLE_NOTIFY_COMPLETED = 1
    VISIBILITY_HIDDEN = 2
    NETWORK_WIFI = 2
    NETWORK_MOBILE = 1

    def __init__(self, uri):
        super().__init__()
        self._uri = uri
        self._target = None
        self._headers = {}

    def addRequestHeader(self, name, value):
        self._headers[str(name)] = str(value)
        return self

    def setDestinationUri(self, uri):
        self._target = _ayu_fs.plain(uri)
        return self

    def setDestinationInExternalPublicDir(self, folder, name):
        self._target = "/sdcard/" + str(folder).strip("/") + "/" + str(name).lstrip("/")
        return self

    def setDestinationInExternalFilesDir(self, context, folder, name):
        return self.setDestinationInExternalPublicDir(folder or "", name)


class DownloadQuery(JavaObject):
    _path = "android.app.DownloadManager.Query"

    def __init__(self):
        self._ids = ()
        self._status = 31

    def setFilterById(self, *identifiers):
        self._ids = tuple(int(item) for item in identifiers)
        return self

    def setFilterByStatus(self, status):
        self._status = int(status)
        return self

    def orderBy(self, *args):
        return self


class MemoryInfo(JavaObject):
    _path = "android.app.ActivityManager.MemoryInfo"
    availMem = 1 << 30
    totalMem = 4 << 30
    threshold = 1 << 27
    lowMemory = False


class ActivityManager(JavaObject):
    _path = "android.app.ActivityManager"

    def getMemoryInfo(self, info):
        try:
            info.totalMem = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        except (ValueError, OSError):
            pass
        info.availMem = int(device().get("memory") or info.totalMem // 4)

    def isLowRamDevice(self):
        return False

    def getMemoryClass(self):
        return 512

    getLargeMemoryClass = getMemoryClass

    def getRunningServices(self, *args):
        return ArrayList()

    getRunningAppProcesses = getRunningServices
    getRunningTasks = getRunningServices
    getAppTasks = getRunningServices


class KeyguardManager(JavaObject):
    _path = "android.app.KeyguardManager"

    def isKeyguardLocked(self):
        return False

    isDeviceLocked = isKeyguardLocked
    inKeyguardRestrictedInputMode = isKeyguardLocked

    def isKeyguardSecure(self):
        return True

    isDeviceSecure = isKeyguardSecure


class UiModeManager(JavaObject):
    _path = "android.app.UiModeManager"
    MODE_NIGHT_AUTO = 0
    MODE_NIGHT_NO = 1
    MODE_NIGHT_YES = 2

    def getNightMode(self):
        return 2 if _ayu.theme().get("dark") else 1

    def getCurrentModeType(self):
        return 1


class WakeLock(JavaObject):
    _path = "android.os.PowerManager.WakeLock"

    def __init__(self):
        self._count = 0
        self._counted = True

    def setReferenceCounted(self, value):
        self._counted = bool(value)

    def acquire(self, *args):
        self._count = self._count + 1 if self._counted else 1

    def release(self, *args):
        self._count = max(0, self._count - 1) if self._counted else 0

    def isHeld(self):
        return self._count > 0


class PowerManager(JavaObject):
    _path = "android.os.PowerManager"
    PARTIAL_WAKE_LOCK = 1
    SCREEN_DIM_WAKE_LOCK = 6
    SCREEN_BRIGHT_WAKE_LOCK = 10
    FULL_WAKE_LOCK = 26
    PROXIMITY_SCREEN_OFF_WAKE_LOCK = 32
    ACQUIRE_CAUSES_WAKEUP = 0x10000000
    ON_AFTER_RELEASE = 0x20000000
    ACTION_POWER_SAVE_MODE_CHANGED = "android.os.action.POWER_SAVE_MODE_CHANGED"

    def newWakeLock(self, *args):
        return WakeLock()

    def isInteractive(self):
        return True

    isScreenOn = isInteractive
    isIgnoringBatteryOptimizations = lambda self, *args: True
    isWakeLockLevelSupported = lambda self, *args: False
    isDeviceIdleMode = lambda self: False

    def isPowerSaveMode(self):
        return bool(device().get("lowPower"))

    def getCurrentThermalStatus(self):
        return int(device().get("thermal") or 0)


class BatteryManager(JavaObject):
    _path = "android.os.BatteryManager"
    EXTRA_LEVEL = "level"
    EXTRA_SCALE = "scale"
    EXTRA_STATUS = "status"
    EXTRA_PLUGGED = "plugged"
    EXTRA_HEALTH = "health"
    EXTRA_TEMPERATURE = "temperature"
    EXTRA_VOLTAGE = "voltage"
    EXTRA_TECHNOLOGY = "technology"
    EXTRA_PRESENT = "present"
    BATTERY_STATUS_UNKNOWN = 1
    BATTERY_STATUS_CHARGING = 2
    BATTERY_STATUS_DISCHARGING = 3
    BATTERY_STATUS_NOT_CHARGING = 4
    BATTERY_STATUS_FULL = 5
    BATTERY_PLUGGED_AC = 1
    BATTERY_PLUGGED_USB = 2
    BATTERY_PLUGGED_WIRELESS = 4
    BATTERY_HEALTH_GOOD = 2
    BATTERY_PROPERTY_CHARGE_COUNTER = 1
    BATTERY_PROPERTY_CURRENT_NOW = 2
    BATTERY_PROPERTY_CURRENT_AVERAGE = 3
    BATTERY_PROPERTY_CAPACITY = 4
    BATTERY_PROPERTY_STATUS = 6

    def getIntProperty(self, name):
        intent = _battery_intent()
        return {4: intent.getIntExtra("level", 0), 6: intent.getIntExtra("status", 1)}.get(int(name), 0)

    getLongProperty = getIntProperty

    def isCharging(self):
        return _battery_intent().getIntExtra("status", 1) in (2, 5)

    def computeChargeTimeRemaining(self):
        return -1


class CountDownTimer(JavaObject):
    _path = "android.os.CountDownTimer"

    def __init__(self, total=0, step=1000):
        self._total = int(total)
        self._step = max(1, int(step))
        self._entry = None
        self._until = 0.0

    def onTick(self, left):
        pass

    def onFinish(self):
        pass

    def _tick(self):
        left = int(round((self._until - time.monotonic()) * 1000))
        self._entry = None
        if left <= 0:
            _ayu.guard(self.onFinish)
            return
        self._entry = _ayu.later(self._tick, min(self._step, left))
        _ayu.guard(self.onTick, left)

    def start(self):
        self.cancel()
        self._until = time.monotonic() + self._total / 1000.0
        self._entry = _ayu.later(self._tick, 0)
        return self

    def cancel(self):
        if self._entry is not None:
            _ayu.cancel(self._entry)
            self._entry = None


class Process(JavaObject):
    _path = "android.os.Process"
    THREAD_PRIORITY_DEFAULT = 0
    THREAD_PRIORITY_LOWEST = 19
    THREAD_PRIORITY_BACKGROUND = 10
    THREAD_PRIORITY_FOREGROUND = -2
    THREAD_PRIORITY_DISPLAY = -4
    THREAD_PRIORITY_URGENT_DISPLAY = -8
    THREAD_PRIORITY_AUDIO = -16
    THREAD_PRIORITY_URGENT_AUDIO = -19
    THREAD_PRIORITY_MORE_FAVORABLE = -1
    THREAD_PRIORITY_LESS_FAVORABLE = 1
    SIGNAL_KILL = 9
    FIRST_APPLICATION_UID = 10000

    @staticmethod
    def myPid():
        return os.getpid()

    @staticmethod
    def myTid():
        return threading.get_native_id()

    @staticmethod
    def myUid():
        return 10000

    @staticmethod
    def setThreadPriority(*args):
        pass

    @staticmethod
    def getThreadPriority(*args):
        return 0

    @staticmethod
    def killProcess(*args):
        _ayu.unsupported("Process.killProcess")

    sendSignal = killProcess

    @staticmethod
    def is64Bit():
        return True


class StatFs(JavaObject):
    _path = "android.os.StatFs"

    def __init__(self, path="/sdcard"):
        self.restat(path)

    def restat(self, path):
        try:
            self._data = os.statvfs(_ayu_fs.real(str(path)))
        except OSError:
            self._data = os.statvfs(_ayu_fs.real("/sdcard"))

    def getBlockSizeLong(self):
        return self._data.f_frsize or self._data.f_bsize

    getBlockSize = getBlockSizeLong

    def getBlockCountLong(self):
        return self._data.f_blocks

    getBlockCount = getBlockCountLong

    def getAvailableBlocksLong(self):
        return self._data.f_bavail

    getAvailableBlocks = getAvailableBlocksLong

    def getFreeBlocksLong(self):
        return self._data.f_bfree

    getFreeBlocks = getFreeBlocksLong

    def getAvailableBytes(self):
        return self.getAvailableBlocksLong() * self.getBlockSizeLong()

    def getFreeBytes(self):
        return self.getFreeBlocksLong() * self.getBlockSizeLong()

    def getTotalBytes(self):
        return self.getBlockCountLong() * self.getBlockSizeLong()


class ConditionVariable(JavaObject):
    _path = "android.os.ConditionVariable"

    def __init__(self, state=False):
        self._event = threading.Event()
        if state:
            self._event.set()

    def open(self):
        self._event.set()

    def close(self):
        self._event.clear()

    def block(self, timeout=0):
        return self._event.wait(None if not timeout else float(timeout) / 1000.0)


class CancellationSignal(JavaObject):
    _path = "android.os.CancellationSignal"

    def __init__(self):
        self._done = False
        self._listener = None

    def cancel(self):
        if not self._done:
            self._done = True
            notify(self._listener, "onCancel")

    def isCanceled(self):
        return self._done

    def setOnCancelListener(self, listener):
        self._listener = real(listener)
        if self._done:
            notify(self._listener, "onCancel")

    def throwIfCanceled(self):
        if self._done:
            raise phantom("android.os.OperationCanceledException")("cancelled")


class LocaleList(JavaObject):
    _path = "android.os.LocaleList"

    def __init__(self, *locales):
        self._locales = list(locales) or [phantom("java.util.Locale").getDefault()]

    @staticmethod
    def getDefault():
        return LocaleList()

    getAdjustedDefault = getDefault

    def get(self, index):
        return self._locales[int(index)]

    def size(self):
        return len(self._locales)

    def isEmpty(self):
        return not self._locales

    def toLanguageTags(self):
        return ",".join(item.toLanguageTag() for item in self._locales)


class ResultReceiver(JavaObject):
    _path = "android.os.ResultReceiver"

    def __init__(self, handler=None):
        pass

    def onReceiveResult(self, code, data):
        pass

    def send(self, code, data):
        _ayu.later(self.onReceiveResult, 0, code, data)


_FIELDS = {
    "Secure": ("ANDROID_ID", "DEFAULT_INPUT_METHOD", "ENABLED_ACCESSIBILITY_SERVICES", "ACCESSIBILITY_ENABLED", "LOCATION_MODE", "ENABLED_INPUT_METHODS"),
    "System": ("SCREEN_BRIGHTNESS", "SCREEN_BRIGHTNESS_MODE", "SCREEN_OFF_TIMEOUT", "FONT_SCALE", "HAPTIC_FEEDBACK_ENABLED", "VOLUME_RING", "RINGTONE", "NOTIFICATION_SOUND", "TIME_12_24", "ACCELEROMETER_ROTATION", "SOUND_EFFECTS_ENABLED"),
    "Global": ("ANIMATOR_DURATION_SCALE", "TRANSITION_ANIMATION_SCALE", "WINDOW_ANIMATION_SCALE", "AIRPLANE_MODE_ON", "DEVICE_NAME", "DEVELOPMENT_SETTINGS_ENABLED", "ADB_ENABLED", "AUTO_TIME", "BLUETOOTH_ON", "WIFI_ON")
}


def _android_id():
    space = _ayu.current()
    found = space.state.get("android_id")
    if found is None:
        import secrets
        found = _ayu.call_quiet("kv.get", "__android_id")
        if not isinstance(found, str) or len(found) != 16:
            found = secrets.token_hex(8)
            _ayu.call_quiet("kv.set", "__android_id", found)
        space.state["android_id"] = found
    return found


class SettingNotFoundException(Throwable):
    _path = "android.provider.Settings.SettingNotFoundException"


class _SettingsTable(JavaObject):
    SettingNotFoundException = SettingNotFoundException

    @staticmethod
    def _read(name):
        name = str(name)
        if name == "android_id":
            return _android_id()
        if name == "screen_brightness":
            return int(round(float(device().get("brightness", 0.5)) * 255))
        if name == "device_name":
            return str(_ayu.host().get("model") or "iPhone")
        if name == "time_12_24":
            return "24" if _ayu.host().get("clock24", True) else "12"
        return {"animator_duration_scale": 1.0, "transition_animation_scale": 1.0, "window_animation_scale": 1.0, "font_scale": 1.0, "screen_brightness_mode": 1, "screen_off_timeout": 60000, "haptic_feedback_enabled": 1, "airplane_mode_on": 0, "wifi_on": 1, "auto_time": 1, "accelerometer_rotation": 0, "sound_effects_enabled": 1, "accessibility_enabled": 0, "adb_enabled": 0, "development_settings_enabled": 0}.get(name)

    @classmethod
    def getString(cls, resolver, name):
        value = cls._read(name)
        return None if value is None else str(value)

    @classmethod
    def _number(cls, kind, name, default):
        value = cls._read(name)
        try:
            return kind(value)
        except (TypeError, ValueError):
            if not default:
                raise SettingNotFoundException(str(name)) from None
            return default[0]

    @classmethod
    def getInt(cls, resolver, name, *default):
        return cls._number(int, name, default)

    getLong = getInt

    @classmethod
    def getFloat(cls, resolver, name, *default):
        return cls._number(float, name, default)

    @classmethod
    def putString(cls, resolver, name, value):
        _ayu.unsupported(cls._path + ".put " + str(name))
        return False

    putInt = putString
    putLong = putString
    putFloat = putString

    @classmethod
    def getUriFor(cls, name):
        return Uri.parse("content://settings/" + cls._path.rsplit(".", 1)[-1].lower() + "/" + str(name))

    @staticmethod
    def canWrite(context=None):
        return False


class Settings(JavaObject):
    _path = "android.provider.Settings"

    @staticmethod
    def canDrawOverlays(context=None):
        return False


for _name in ("ACCESSIBILITY", "ADD_ACCOUNT", "AIRPLANE_MODE", "APN", "APPLICATION_DETAILS", "APPLICATION_DEVELOPMENT", "APPLICATION", "APP_NOTIFICATION", "BATTERY_SAVER", "BLUETOOTH", "CHANNEL_NOTIFICATION", "DATE", "DISPLAY", "INPUT_METHOD", "INTERNAL_STORAGE", "LOCALE", "LOCATION_SOURCE", "MANAGE_ALL_FILES_ACCESS_PERMISSION", "MANAGE_APP_ALL_FILES_ACCESS_PERMISSION", "MANAGE_OVERLAY_PERMISSION", "MANAGE_UNKNOWN_APP_SOURCES", "MANAGE_WRITE_SETTINGS", "NOTIFICATION_LISTENER", "PRIVACY", "SECURITY", "SOUND", "VPN", "WIFI", "WIRELESS"):
    setattr(Settings, "ACTION_" + _name + ("" if _name.endswith("PERMISSION") else "_SETTINGS"), "android.settings." + _name + ("" if _name.endswith("PERMISSION") else "_SETTINGS"))
Settings.ACTION_SETTINGS = "android.settings.SETTINGS"
Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS = "android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS"
Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM = "android.settings.REQUEST_SCHEDULE_EXACT_ALARM"
Settings.EXTRA_APP_PACKAGE = "android.provider.extra.APP_PACKAGE"
Settings.EXTRA_CHANNEL_ID = "android.provider.extra.CHANNEL_ID"
for _name, _fields in _FIELDS.items():
    setattr(Settings, _name, provide("android.provider.Settings." + _name, _SettingsTable, **{item: item.lower() for item in _fields}))


class MediaColumns(JavaObject):
    _path = "android.provider.MediaStore.MediaColumns"
    _ID = "_id"
    _COUNT = "_count"
    DATA = "_data"
    DISPLAY_NAME = "_display_name"
    SIZE = "_size"
    MIME_TYPE = "mime_type"
    TITLE = "title"
    RELATIVE_PATH = "relative_path"
    IS_PENDING = "is_pending"
    DATE_ADDED = "date_added"
    DATE_MODIFIED = "date_modified"
    DATE_TAKEN = "datetaken"
    WIDTH = "width"
    HEIGHT = "height"
    DURATION = "duration"
    ORIENTATION = "orientation"
    ALBUM = "album"
    ARTIST = "artist"


def _store(path, address):
    return provide(path, MediaColumns, EXTERNAL_CONTENT_URI=Uri.parse(address), INTERNAL_CONTENT_URI=Uri.parse(address.replace("external", "internal")), CONTENT_TYPE="vnd.android.cursor.dir/media", getContentUri=staticmethod(lambda *args: Uri.parse(address)))


class MediaStore(JavaObject):
    _path = "android.provider.MediaStore"
    AUTHORITY = "media"
    ACTION_IMAGE_CAPTURE = "android.media.action.IMAGE_CAPTURE"
    ACTION_VIDEO_CAPTURE = "android.media.action.VIDEO_CAPTURE"
    ACTION_PICK_IMAGES = "android.provider.action.PICK_IMAGES"
    EXTRA_OUTPUT = "output"
    VOLUME_EXTERNAL = "external"
    VOLUME_EXTERNAL_PRIMARY = "external_primary"
    MediaColumns = MediaColumns


def _insert_image(resolver, source, title="", description="", *args):
    source = real(source)
    if source is None:
        return None
    path = str(source)
    if not isinstance(source, str) and hasattr(source, "compress"):
        path = "/sdcard/Pictures/" + (str(title or "") or "image") + ".png"
        with phantom("java.io.FileOutputStream")(path) as out:
            source.compress(phantom("android.graphics.Bitmap.CompressFormat").PNG, 100, out)
    save_media(path)
    return "file://" + path


def save_media(path):
    return _ayu.call_quiet("media.save", _ayu_fs.real(_ayu_fs.plain(path)))


for _name, _address in (("Images", "images"), ("Video", "video"), ("Audio", "audio")):
    _media = _store("android.provider.MediaStore." + _name + ".Media", "content://media/external/" + _address + "/media")
    _group = provide("android.provider.MediaStore." + _name, None, Media=_media)
    setattr(MediaStore, _name, _group)
    if _name == "Images":
        _media.insertImage = staticmethod(_insert_image)
        _media.getBitmap = staticmethod(lambda resolver, uri: phantom("android.graphics.BitmapFactory").decodeStream(resolver.openInputStream(uri)))
MediaStore.Downloads = _store("android.provider.MediaStore.Downloads", "content://media/external/downloads")
MediaStore.Files = provide("android.provider.MediaStore.Files", None, getContentUri=staticmethod(lambda *args: Uri.parse("content://media/external/file")))


class OpenableColumns(JavaObject):
    _path = "android.provider.OpenableColumns"
    DISPLAY_NAME = "_display_name"
    SIZE = "_size"


_FOLDERS = {"images": "Pictures", "video": "Movies", "audio": "Music", "downloads": "Download", "file": "Download"}
_records = {}


class _StoreStream(_ayu_jlang.FileOutputStream):
    _entry = None

    def close(self):
        super().close()
        entry, self._entry = self._entry, None
        if entry is not None and not entry["values"].get("is_pending"):
            _finish(entry)


def _finish(entry):
    if entry["saved"] or not os.path.exists(_ayu_fs.real(entry["path"])):
        return
    entry["saved"] = True
    if entry["kind"] in ("images", "video"):
        save_media(entry["path"])


def _file_of(uri):
    entry = _records.get(str(uri))
    return entry["path"] if entry is not None else _ayu_fs.plain(uri)


def _resolver_insert(self, uri, values=None, *args):
    kind = next((name for name in _FOLDERS if "/" + name in str(uri)), "file")
    values = ContentValues(dict(real(values) or {}))
    number = len(_records) + 1
    name = str(values.get("_display_name") or values.get("title") or "file" + str(number))
    folder = str(values.get("relative_path") or _FOLDERS[kind]).strip("/")
    made = Uri.parse(str(uri).rstrip("/") + "/" + str(number))
    _records[str(made)] = {"kind": kind, "path": str(values.get("_data") or "/sdcard/" + folder + "/" + name), "values": values, "saved": False}
    return made


def _resolver_update(self, uri, values, *args):
    entry = _records.get(str(uri))
    if entry is None:
        return 0
    entry["values"].update(dict(real(values) or {}))
    if not entry["values"].get("is_pending"):
        _finish(entry)
    return 1


def _resolver_delete(self, uri, *args):
    entry = _records.pop(str(uri), None)
    path = _ayu_fs.real(entry["path"] if entry is not None else _ayu_fs.plain(uri))
    if (entry is not None or str(uri).startswith("file://")) and os.path.isfile(path):
        os.remove(path)
        return 1
    return 0


def _resolver_output(self, uri, *args):
    entry = _records.get(str(uri))
    path = _file_of(uri)
    os.makedirs(os.path.dirname(_ayu_fs.real(path)) or "/", exist_ok=True)
    stream = _StoreStream(path)
    stream._entry = entry
    return stream


def _resolver_query(self, uri, columns=None, *args):
    path = _file_of(uri)
    place = _ayu_fs.real(path)
    if not os.path.isfile(place):
        return MatrixCursor(list(real(columns) or ["_id"]))
    import mimetypes
    facts = {"_id": 1, "_data": path, "_display_name": os.path.basename(path), "title": os.path.splitext(os.path.basename(path))[0], "_size": os.path.getsize(place), "mime_type": mimetypes.guess_type(path)[0] or "application/octet-stream", "date_modified": int(os.path.getmtime(place)), "date_added": int(os.path.getmtime(place))}
    names = [str(name) for name in real(columns) or facts]
    cursor = MatrixCursor(names)
    cursor.addRow([facts.get(name) for name in names])
    return cursor


ContentResolver.insert = _resolver_insert
ContentResolver.update = _resolver_update
ContentResolver.delete = _resolver_delete
ContentResolver.query = _resolver_query
ContentResolver.openOutputStream = _resolver_output
ContentResolver.openInputStream = lambda self, uri: _ayu_jlang.InputStream(_file_of(uri))
ContentResolver.takePersistableUriPermission = lambda self, *args: None
ContentResolver.registerContentObserver = lambda self, *args: None
ContentResolver.unregisterContentObserver = lambda self, *args: None
ContentResolver.notifyChange = lambda self, *args: None


class Cursor(JavaObject):
    _path = "android.database.Cursor"
    FIELD_TYPE_NULL = 0
    FIELD_TYPE_INTEGER = 1
    FIELD_TYPE_FLOAT = 2
    FIELD_TYPE_STRING = 3
    FIELD_TYPE_BLOB = 4

    def __init__(self, columns=(), rows=()):
        self._columns = [str(name) for name in columns]
        self._rows = [tuple(row) for row in rows]
        self._index = -1
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False

    def getCount(self):
        return len(self._rows)

    def getPosition(self):
        return self._index

    def moveToPosition(self, index):
        self._index = max(-1, min(len(self._rows), int(index)))
        return 0 <= self._index < len(self._rows)

    def moveToFirst(self):
        return self.moveToPosition(0) if self._rows else False

    def moveToLast(self):
        return self.moveToPosition(len(self._rows) - 1) if self._rows else False

    def moveToNext(self):
        return self.moveToPosition(self._index + 1)

    def moveToPrevious(self):
        return self.moveToPosition(self._index - 1)

    def move(self, offset):
        return self.moveToPosition(self._index + int(offset))

    def isFirst(self):
        return self._index == 0 and bool(self._rows)

    def isLast(self):
        return self._index == len(self._rows) - 1 and bool(self._rows)

    def isBeforeFirst(self):
        return self._index < 0

    def isAfterLast(self):
        return self._index >= len(self._rows)

    def getColumnCount(self):
        return len(self._columns)

    def getColumnNames(self):
        return ArrayList(self._columns)

    def getColumnName(self, index):
        return self._columns[int(index)]

    def getColumnIndex(self, name):
        name = str(name).rsplit(".", 1)[-1].lower()
        return next((index for index, item in enumerate(self._columns) if item.lower() == name), -1)

    def getColumnIndexOrThrow(self, name):
        index = self.getColumnIndex(name)
        if index < 0:
            raise phantom("java.lang.IllegalArgumentException")("column '" + str(name) + "' does not exist")
        return index

    def _value(self, index):
        if not 0 <= self._index < len(self._rows):
            raise phantom("android.database.CursorIndexOutOfBoundsException")("Index " + str(self._index) + " requested, with a size of " + str(len(self._rows)))
        return self._rows[self._index][int(index)]

    def isNull(self, index):
        return self._value(index) is None

    def getType(self, index):
        value = self._value(index)
        return 0 if value is None else 1 if isinstance(value, int) else 2 if isinstance(value, float) else 4 if isinstance(value, (bytes, bytearray)) else 3

    def getString(self, index):
        value = self._value(index)
        return None if value is None else bytes(value).decode("utf-8", "replace") if isinstance(value, (bytes, bytearray)) else str(value)

    def getLong(self, index):
        value = self._value(index)
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            try:
                return int(float(value))
            except (TypeError, ValueError):
                return 0

    getInt = getLong
    getShort = getLong

    def getDouble(self, index):
        try:
            return float(self._value(index) or 0.0)
        except (TypeError, ValueError):
            return 0.0

    getFloat = getDouble

    def getBlob(self, index):
        value = self._value(index)
        return None if value is None else bytes(value) if isinstance(value, (bytes, bytearray)) else str(value).encode("utf-8")

    def close(self):
        self._closed = True

    def isClosed(self):
        return self._closed

    def getExtras(self):
        return Bundle()

    def _idle(self, *args):
        return True

    requery = registerContentObserver = unregisterContentObserver = registerDataSetObserver = unregisterDataSetObserver = setNotificationUri = deactivate = _idle


class MatrixCursor(Cursor):
    _path = "android.database.MatrixCursor"

    def __init__(self, columns=(), *args):
        super().__init__(columns)

    def addRow(self, values):
        self._rows.append(tuple(values))

    def newRow(self):
        return _RowBuilder(self)


class _RowBuilder(JavaObject):
    _path = "android.database.MatrixCursor.RowBuilder"

    def __init__(self, cursor):
        self._cursor = cursor
        self._place = len(cursor._rows)
        self._next = 0
        cursor._rows.append((None,) * len(cursor._columns))

    def add(self, *args):
        index = self._cursor.getColumnIndex(args[0]) if len(args) == 2 else self._next
        self._next += 1
        if 0 <= index < len(self._cursor._columns):
            row = list(self._cursor._rows[self._place])
            row[index] = args[-1]
            self._cursor._rows[self._place] = tuple(row)
        return self


class CursorWrapper(Cursor):
    _path = "android.database.CursorWrapper"

    def __init__(self, cursor):
        super().__init__(cursor._columns, cursor._rows)


class DatabaseUtils(JavaObject):
    _path = "android.database.DatabaseUtils"

    @staticmethod
    def sqlEscapeString(text):
        return "'" + str(text).replace("'", "''") + "'"

    @staticmethod
    def dumpCursorToString(cursor):
        return "\n".join(", ".join(name + "=" + str(value) for name, value in zip(cursor._columns, row)) for row in cursor._rows)

    @staticmethod
    def queryNumEntries(database, table, where=None, args=None):
        return database._rows("SELECT count(*) FROM " + str(table) + (" WHERE " + str(where) if where else ""), args)[1][0][0]

    @staticmethod
    def longForQuery(database, sql, args=None):
        rows = database._rows(sql, args)[1]
        return int(rows[0][0] or 0) if rows else 0

    @staticmethod
    def stringForQuery(database, sql, args=None):
        rows = database._rows(sql, args)[1]
        return None if not rows or rows[0][0] is None else str(rows[0][0])


class SQLException(Throwable, RuntimeError):
    _path = "android.database.SQLException"


class SQLiteException(SQLException):
    _path = "android.database.sqlite.SQLiteException"


class SQLiteConstraintException(SQLiteException):
    _path = "android.database.sqlite.SQLiteConstraintException"


def _plain(value):
    if value is None or is_phantom(value):
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float, str, bytes)):
        return value
    if isinstance(value, bytearray):
        return bytes(value)
    if isinstance(value, ArrayList) and all(isinstance(item, int) for item in value):
        return bytes(item & 255 for item in value)
    return str(value)


class SQLiteDatabase(JavaObject):
    _path = "android.database.sqlite.SQLiteDatabase"
    OPEN_READWRITE = 0
    OPEN_READONLY = 1
    CREATE_IF_NECESSARY = 0x10000000
    NO_LOCALIZED_COLLATORS = 16
    ENABLE_WRITE_AHEAD_LOGGING = 0x20000000
    CONFLICT_NONE = 0
    CONFLICT_ROLLBACK = 1
    CONFLICT_ABORT = 2
    CONFLICT_FAIL = 3
    CONFLICT_IGNORE = 4
    CONFLICT_REPLACE = 5
    _CONFLICTS = ("", " OR ROLLBACK", " OR ABORT", " OR FAIL", " OR IGNORE", " OR REPLACE")

    def __init__(self, path=":memory:", flags=CREATE_IF_NECESSARY):
        import sqlite3
        self._path_text = str(path)
        place = path if path == ":memory:" else _ayu_fs.real(str(path))
        if place != ":memory:" and not os.path.exists(place) and not int(flags) & self.CREATE_IF_NECESSARY:
            raise phantom("android.database.sqlite.SQLiteCantOpenDatabaseException")("unable to open database file")
        if place != ":memory:":
            os.makedirs(os.path.dirname(place) or "/", exist_ok=True)
        self._base = sqlite3.connect(place, check_same_thread=False, isolation_level=None, timeout=10.0)
        self._guard = threading.RLock()
        self._depth = 0
        self._good = True
        self._open = True
        _ayu.current().scope.register_cleanup(self.close)

    @staticmethod
    def openOrCreateDatabase(path, *args):
        return SQLiteDatabase(getattr(path, "getAbsolutePath", lambda: path)())

    @staticmethod
    def openDatabase(path, factory=None, flags=0, *args):
        return SQLiteDatabase(getattr(path, "getAbsolutePath", lambda: path)(), int(flags) if isinstance(flags, int) else SQLiteDatabase.CREATE_IF_NECESSARY)

    @staticmethod
    def create(*args):
        return SQLiteDatabase()

    createInMemory = create

    @staticmethod
    def deleteDatabase(file):
        place = _ayu_fs.real(str(getattr(file, "getAbsolutePath", lambda: file)()))
        found = os.path.isfile(place)
        for tail in ("", "-journal", "-wal", "-shm"):
            if os.path.isfile(place + tail):
                os.remove(place + tail)
        return found

    def _run(self, sql, args=None):
        import sqlite3
        if not self._open:
            raise phantom("java.lang.IllegalStateException")("attempt to re-open an already-closed object: " + self._path_text)
        with self._guard:
            try:
                return self._base.execute(str(sql), [_plain(item) for item in real(args) or ()])
            except sqlite3.IntegrityError as error:
                raise SQLiteConstraintException(str(error)) from None
            except (sqlite3.Error, sqlite3.Warning, ValueError, OverflowError) as error:
                raise SQLiteException(str(error) + ", while compiling: " + str(sql)) from None

    def _rows(self, sql, args=None):
        with self._guard:
            found = self._run(sql, [str(item) if isinstance(item, (bool, int, float)) and not isinstance(item, bool) else item for item in real(args) or ()])
            return [item[0] for item in found.description or ()], found.fetchall()

    def execSQL(self, sql, args=None):
        self._run(sql, args)

    execPerConnectionSQL = execSQL

    def rawQuery(self, sql, args=None, *rest):
        return Cursor(*self._rows(sql, args))

    def query(self, *args):
        distinct = False
        if isinstance(args[0], bool):
            distinct, args = args[0], args[1:]
        table, columns, where, values, group, having, order, limit, *_ = (*args, *[None] * 8)
        sql = "SELECT " + ("DISTINCT " if distinct else "") + (", ".join(str(item) for item in real(columns) or ()) or "*") + " FROM " + str(table)
        for word, part in ((" WHERE ", where), (" GROUP BY ", group), (" HAVING ", having), (" ORDER BY ", order), (" LIMIT ", limit)):
            if real(part):
                sql += word + str(part)
        return self.rawQuery(sql, values)

    def insertWithOnConflict(self, table, hack, values, conflict=0):
        values = dict(real(values) or {})
        head = "INSERT" + self._CONFLICTS[int(conflict)] + " INTO " + str(table)
        if values:
            sql = head + "(" + ", ".join(str(key) for key in values) + ") VALUES (" + ", ".join("?" for _ in values) + ")"
        else:
            sql = head + "(" + str(hack) + ") VALUES (NULL)" if real(hack) else head + " DEFAULT VALUES"
        with self._guard:
            found = self._run(sql, list(values.values()))
            return found.lastrowid if found.rowcount > 0 else -1

    def insertOrThrow(self, table, hack, values):
        return self.insertWithOnConflict(table, hack, values, 0)

    def insert(self, table, hack, values):
        try:
            return self.insertOrThrow(table, hack, values)
        except SQLException as error:
            _ayu.log("error", "Error inserting " + str(dict(real(values) or {})) + ": " + str(error))
            return -1

    def replaceOrThrow(self, table, hack, values):
        return self.insertWithOnConflict(table, hack, values, self.CONFLICT_REPLACE)

    def replace(self, table, hack, values):
        try:
            return self.replaceOrThrow(table, hack, values)
        except SQLException as error:
            _ayu.log("error", "Error inserting " + str(dict(real(values) or {})) + ": " + str(error))
            return -1

    def updateWithOnConflict(self, table, values, where, args, conflict=0):
        values = dict(real(values) or {})
        if not values:
            raise phantom("java.lang.IllegalArgumentException")("Empty values")
        sql = "UPDATE" + self._CONFLICTS[int(conflict)] + " " + str(table) + " SET " + ", ".join(str(key) + "=?" for key in values) + (" WHERE " + str(where) if real(where) else "")
        return self._run(sql, [*values.values(), *[str(item) for item in real(args) or ()]]).rowcount

    def update(self, table, values, where=None, args=None):
        return self.updateWithOnConflict(table, values, where, args, 0)

    def delete(self, table, where=None, args=None):
        return self._run("DELETE FROM " + str(table) + " WHERE " + (str(where) if real(where) else "1"), [str(item) for item in real(args) or ()]).rowcount

    def beginTransaction(self, *args):
        self._guard.acquire()
        try:
            if self._depth == 0:
                self._run("BEGIN IMMEDIATE")
                self._good = True
            self._depth += 1
            self._marked = False
        except BaseException:
            self._guard.release()
            raise

    beginTransactionNonExclusive = beginTransaction

    def setTransactionSuccessful(self):
        self._marked = True

    def endTransaction(self):
        if self._depth == 0:
            raise phantom("java.lang.IllegalStateException")("Cannot perform this operation because there is no current transaction.")
        self._good = self._good and self._marked
        self._depth -= 1
        self._marked = self._good
        try:
            if self._depth == 0 and self._base.in_transaction:
                self._run("COMMIT" if self._good else "ROLLBACK")
        finally:
            self._guard.release()

    _marked = False

    def inTransaction(self):
        return self._depth > 0

    def getVersion(self):
        return self._rows("PRAGMA user_version")[1][0][0]

    def setVersion(self, value):
        self._run("PRAGMA user_version = " + str(int(value)))

    def compileStatement(self, sql):
        return SQLiteStatement(self, sql)

    def isOpen(self):
        return self._open

    def isReadOnly(self):
        return False

    def getPath(self):
        return self._path_text

    def needUpgrade(self, version):
        return int(version) > self.getVersion()

    def _yes(self, *args):
        return True

    enableWriteAheadLogging = _yes
    isWriteAheadLoggingEnabled = _yes
    isDatabaseIntegrityOk = _yes
    yieldIfContendedSafely = _yes

    def _idle(self, *args):
        pass

    disableWriteAheadLogging = setLocale = setMaxSqlCacheSize = _idle

    def setForeignKeyConstraintsEnabled(self, value):
        self._run("PRAGMA foreign_keys = " + ("ON" if value else "OFF"))

    def close(self):
        if self._open:
            self._open = False
            self._base.close()

    releaseReference = close

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False


class SQLiteStatement(JavaObject):
    _path = "android.database.sqlite.SQLiteStatement"

    def __init__(self, database, sql):
        self._database = database
        self._sql = str(sql)
        self._bound = {}

    def _bind(self, index, value=None):
        self._bound[int(index)] = value

    bindLong = bindDouble = bindString = bindBlob = _bind

    def bindNull(self, index):
        self._bind(index, None)

    def bindAllArgsAsStrings(self, values):
        self._bound = {index + 1: None if item is None else str(item) for index, item in enumerate(real(values) or ())}

    def clearBindings(self):
        self._bound = {}

    def _run(self):
        return self._database._run(self._sql, [self._bound.get(index + 1) for index in range(max(self._bound, default=0))])

    def execute(self):
        self._run()

    def executeInsert(self):
        found = self._run()
        return found.lastrowid if found.rowcount > 0 else -1

    def executeUpdateDelete(self):
        return self._run().rowcount

    def _single(self):
        row = self._run().fetchone()
        if row is None:
            raise phantom("android.database.sqlite.SQLiteDoneException")("not an error")
        return row[0]

    def simpleQueryForLong(self):
        return int(self._single() or 0)

    def simpleQueryForString(self):
        value = self._single()
        return None if value is None else str(value)

    def close(self):
        self._bound = {}


class SQLiteOpenHelper(JavaObject):
    _path = "android.database.sqlite.SQLiteOpenHelper"

    def __init__(self, context=None, name=None, factory=None, version=1, *args):
        self._name = None if real(name) is None else str(name)
        self._version = int(version)
        self._database = None

    def getDatabaseName(self):
        return self._name

    def onConfigure(self, database):
        pass

    def onCreate(self, database):
        pass

    def onUpgrade(self, database, before, after):
        pass

    def onDowngrade(self, database, before, after):
        raise SQLiteException("Can't downgrade database from version " + str(before) + " to " + str(after))

    def onOpen(self, database):
        pass

    def getWritableDatabase(self):
        if self._database is not None and self._database.isOpen():
            return self._database
        database = SQLiteDatabase() if self._name is None else SQLiteDatabase(database_path(self._name))
        try:
            self.onConfigure(database)
            known = database.getVersion()
            if known != self._version:
                database.beginTransaction()
                try:
                    if known == 0:
                        self.onCreate(database)
                    elif known > self._version:
                        self.onDowngrade(database, known, self._version)
                    else:
                        self.onUpgrade(database, known, self._version)
                    database.setVersion(self._version)
                    database.setTransactionSuccessful()
                finally:
                    database.endTransaction()
            self.onOpen(database)
        except BaseException:
            database.close()
            raise
        self._database = database
        return database

    getReadableDatabase = getWritableDatabase

    def setWriteAheadLoggingEnabled(self, value):
        pass

    def close(self):
        if self._database is not None:
            self._database.close()
            self._database = None


def database_path(name):
    name = str(name)
    if name.startswith("/"):
        return name
    import file_utils
    return os.path.join(str(file_utils.get_files_dir()), "databases", name)


class TelegramDatabase(SQLiteDatabase):
    _path = "org.telegram.SQLite.SQLiteDatabase"

    def queryFinalized(self, sql, *args):
        return TelegramCursor(*self._rows(sql, args))

    def executeFast(self, sql):
        return TelegramStatement(self, sql)

    def tableExists(self, name):
        return bool(self._rows("SELECT rowid FROM sqlite_master WHERE type='table' AND name=?", [str(name)])[1])

    def executeInt(self, sql, *args):
        rows = self._rows(sql, args)[1]
        return int(rows[0][0]) if rows and rows[0][0] is not None else None

    def explainQuery(self, *args):
        pass

    def beginTransaction(self, *args):
        super().beginTransaction()
        self.setTransactionSuccessful()

    def commitTransaction(self):
        if self._depth:
            self.endTransaction()

    def finalizeInternal(self):
        self.close()


class TelegramCursor(Cursor):
    _path = "org.telegram.SQLite.SQLiteCursor"

    def next(self):
        return self.moveToNext()

    intValue = Cursor.getInt
    longValue = Cursor.getLong
    doubleValue = Cursor.getDouble
    stringValue = Cursor.getString
    byteArrayValue = Cursor.getBlob
    isNull = Cursor.isNull

    def byteBufferValue(self, index):
        value = self.getBlob(index)
        return None if value is None else phantom("org.telegram.tgnet.NativeByteBuffer")(value)

    def getColumnCount(self):
        return len(self._columns)

    def dispose(self):
        self.close()


class TelegramStatement(SQLiteStatement):
    _path = "org.telegram.SQLite.SQLitePreparedStatement"

    bindInteger = SQLiteStatement._bind

    def bindByteBuffer(self, index, value):
        self._bind(index, bytes(value) if isinstance(value, (bytes, bytearray)) else getattr(value, "array", lambda: b"")())

    def query(self, args=()):
        return TelegramCursor(*self._database._rows(self._sql, args))

    def step(self):
        return 1 if self._run().fetchone() is None else 0

    def stepThis(self):
        self._run()
        return self

    def requery(self):
        self._bound = {}

    def dispose(self):
        self.close()

    finalizeQuery = dispose


class NetworkCapabilities(JavaObject):
    _path = "android.net.NetworkCapabilities"
    TRANSPORT_CELLULAR = 0
    TRANSPORT_WIFI = 1
    TRANSPORT_BLUETOOTH = 2
    TRANSPORT_ETHERNET = 3
    TRANSPORT_VPN = 4
    NET_CAPABILITY_NOT_METERED = 11
    NET_CAPABILITY_INTERNET = 12
    NET_CAPABILITY_NOT_RESTRICTED = 13
    NET_CAPABILITY_NOT_VPN = 15
    NET_CAPABILITY_VALIDATED = 16

    def _state(self):
        return device()

    def hasTransport(self, kind):
        state = self._state()
        wifi = bool(state.get("wifi", True))
        return state.get("connected", True) and {0: not wifi, 1: wifi}.get(int(kind), False)

    def hasCapability(self, kind):
        state = self._state()
        return bool(state.get("connected", True)) and (bool(state.get("wifi", True)) if int(kind) == 11 else True)

    def getLinkDownstreamBandwidthKbps(self):
        return 100000

    getLinkUpstreamBandwidthKbps = getLinkDownstreamBandwidthKbps


class NetworkInfo(JavaObject):
    _path = "android.net.NetworkInfo"

    def isConnected(self):
        return bool(device().get("connected", True))

    isConnectedOrConnecting = isConnected
    isAvailable = isConnected

    def getType(self):
        return 1 if device().get("wifi", True) else 0

    def getTypeName(self):
        return "WIFI" if self.getType() else "MOBILE"

    def getSubtype(self):
        return 0 if self.getType() else 13

    def getSubtypeName(self):
        return "" if self.getType() else "LTE"

    def isRoaming(self):
        return False

    def getExtraInfo(self):
        return None


class Network(JavaObject):
    _path = "android.net.Network"


class NetworkCallback(JavaObject):
    _path = "android.net.ConnectivityManager.NetworkCallback"

    def onAvailable(self, network):
        pass

    onLost = onUnavailable = onAvailable

    def onCapabilitiesChanged(self, network, capabilities):
        pass

    onLinkPropertiesChanged = onLosing = onCapabilitiesChanged


class NetworkRequestBuilder(Bean):
    _path = "android.net.NetworkRequest.Builder"


class ConnectivityManager(JavaObject):
    _path = "android.net.ConnectivityManager"
    TYPE_MOBILE = 0
    TYPE_WIFI = 1
    TYPE_ETHERNET = 9
    TYPE_VPN = 17
    CONNECTIVITY_ACTION = "android.net.conn.CONNECTIVITY_CHANGE"

    def _online(self):
        return bool(device().get("connected", True))

    def getActiveNetworkInfo(self):
        return NetworkInfo() if self._online() else None

    def getNetworkInfo(self, *args):
        return NetworkInfo()

    def getActiveNetwork(self):
        return Network() if self._online() else None

    def getAllNetworks(self):
        return ArrayList([Network()] if self._online() else [])

    def getNetworkCapabilities(self, network):
        return NetworkCapabilities() if real(network) is not None else None

    def isActiveNetworkMetered(self):
        return not device().get("wifi", True)

    def registerDefaultNetworkCallback(self, callback, *args):
        self.registerNetworkCallback(None, callback)

    def registerNetworkCallback(self, request, callback, *args):
        if self._online() and real(callback) is not None:
            _ayu.later(callback.onAvailable, 0, Network())
            _ayu.later(callback.onCapabilitiesChanged, 0, Network(), NetworkCapabilities())

    requestNetwork = registerNetworkCallback

    def unregisterNetworkCallback(self, *args):
        pass


class WifiInfo(JavaObject):
    _path = "android.net.wifi.WifiInfo"

    def getSSID(self):
        return "<unknown ssid>"

    def getBSSID(self):
        return "02:00:00:00:00:00"

    getMacAddress = getBSSID

    def getIpAddress(self):
        return 0

    getNetworkId = getIpAddress

    def getRssi(self):
        return -55

    def getLinkSpeed(self):
        return 300


class WifiManager(JavaObject):
    _path = "android.net.wifi.WifiManager"
    WIFI_STATE_ENABLED = 3
    WIFI_STATE_DISABLED = 1
    WIFI_MODE_FULL_HIGH_PERF = 3

    def isWifiEnabled(self):
        return bool(device().get("wifi", True))

    def getWifiState(self):
        return 3 if self.isWifiEnabled() else 1

    def getConnectionInfo(self):
        return WifiInfo()

    def getScanResults(self):
        return ArrayList()

    getConfiguredNetworks = getScanResults

    def setWifiEnabled(self, *args):
        return False

    def createWifiLock(self, *args):
        return WakeLock()

    createMulticastLock = createWifiLock

    @staticmethod
    def calculateSignalLevel(rssi, levels=5):
        return max(0, min(int(levels) - 1, int((int(rssi) + 100) * (int(levels) - 1) / 45)))


class TrafficStats(JavaObject):
    _path = "android.net.TrafficStats"
    UNSUPPORTED = -1

    @staticmethod
    def _none(*args):
        return -1

    getTotalRxBytes = getTotalTxBytes = getMobileRxBytes = getMobileTxBytes = getUidRxBytes = getUidTxBytes = _none

    @staticmethod
    def setThreadStatsTag(*args):
        pass

    clearThreadStatsTag = setThreadStatsTag


class TelephonyManager(JavaObject):
    _path = "android.telephony.TelephonyManager"
    SIM_STATE_ABSENT = 1
    SIM_STATE_READY = 5
    PHONE_TYPE_NONE = 0
    PHONE_TYPE_GSM = 1
    NETWORK_TYPE_LTE = 13
    CALL_STATE_IDLE = 0

    def getSimState(self, *args):
        return 0

    getCallState = getSimState

    def getPhoneType(self):
        return 1

    def getNetworkType(self):
        return 13

    getDataNetworkType = getNetworkType

    def getNetworkOperatorName(self):
        return ""

    getSimOperatorName = getNetworkOperatorName
    getNetworkOperator = getNetworkOperatorName
    getSimOperator = getNetworkOperatorName

    def getNetworkCountryIso(self):
        return phantom("java.util.Locale").getDefault().getCountry().lower()

    getSimCountryIso = getNetworkCountryIso

    def getLine1Number(self):
        return None

    getDeviceId = getImei = getSubscriberId = getSimSerialNumber = getLine1Number

    def listen(self, *args):
        pass


def _release(token):
    token = real(token)
    if isinstance(token, ui.View):
        while token._parent is not None:
            token = token._parent
        roots = [token]
    else:
        space = _ayu.current()
        roots = [surface._root for surface in list(ui._surfaces.values()) if surface.__dict__.get("_root") is not None and surface.__dict__.get("_space") is space]
    found = False
    for root in roots:
        for view in ui._walk(root):
            if view._props.get("focused"):
                view.clearFocus()
                found = True
    return found


class InputMethodManager(JavaObject):
    _path = "android.view.inputmethod.InputMethodManager"
    SHOW_IMPLICIT = 1
    SHOW_FORCED = 2
    HIDE_IMPLICIT_ONLY = 1
    HIDE_NOT_ALWAYS = 2

    def showSoftInput(self, view, *args):
        view = real(view)
        if view is None:
            return False
        view.requestFocus()
        return True

    def hideSoftInputFromWindow(self, token=None, *args):
        return _release(token)

    hideSoftInputFromInputMethod = hideSoftInputFromWindow

    def toggleSoftInput(self, *args):
        pass

    toggleSoftInputFromWindow = showSoftInputFromInputMethod = restartInput = updateSelection = showInputMethodPicker = toggleSoftInput

    def isActive(self, *args):
        return True

    isAcceptingText = isActive

    def getInputMethodList(self):
        return ArrayList()

    getEnabledInputMethodList = getInputMethodList


class WindowParams(ui.LayoutParams):
    _path = "android.view.WindowManager.LayoutParams"
    FLAG_KEEP_SCREEN_ON = 128
    FLAG_FULLSCREEN = 1024
    FLAG_LAYOUT_IN_SCREEN = 256
    FLAG_LAYOUT_INSET_DECOR = 65536
    FLAG_LAYOUT_NO_LIMITS = 512
    FLAG_NOT_FOCUSABLE = 8
    FLAG_NOT_TOUCHABLE = 16
    FLAG_NOT_TOUCH_MODAL = 32
    FLAG_WATCH_OUTSIDE_TOUCH = 262144
    FLAG_ALT_FOCUSABLE_IM = 131072
    FLAG_DIM_BEHIND = 2
    FLAG_BLUR_BEHIND = 4
    FLAG_SECURE = 8192
    FLAG_HARDWARE_ACCELERATED = 16777216
    FLAG_TRANSLUCENT_STATUS = 67108864
    FLAG_TRANSLUCENT_NAVIGATION = 134217728
    FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS = -2147483648
    FLAG_SHOW_WHEN_LOCKED = 524288
    FLAG_TURN_SCREEN_ON = 2097152
    FLAG_DISMISS_KEYGUARD = 4194304
    SOFT_INPUT_ADJUST_UNSPECIFIED = 0
    SOFT_INPUT_ADJUST_RESIZE = 16
    SOFT_INPUT_ADJUST_PAN = 32
    SOFT_INPUT_ADJUST_NOTHING = 48
    SOFT_INPUT_STATE_HIDDEN = 2
    SOFT_INPUT_STATE_ALWAYS_HIDDEN = 3
    SOFT_INPUT_STATE_VISIBLE = 4
    SOFT_INPUT_STATE_ALWAYS_VISIBLE = 5
    TYPE_APPLICATION = 2
    TYPE_APPLICATION_PANEL = 1000
    TYPE_APPLICATION_SUB_PANEL = 1002
    TYPE_PHONE = 2002
    TYPE_SYSTEM_ALERT = 2003
    TYPE_SYSTEM_OVERLAY = 2006
    TYPE_TOAST = 2005
    TYPE_APPLICATION_OVERLAY = 2038
    LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES = 1
    LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS = 3
    BRIGHTNESS_OVERRIDE_NONE = -1.0
    BRIGHTNESS_OVERRIDE_FULL = 1.0

    def __init__(self, *args):
        numbers = [int(item) for item in args if isinstance(item, (int, float)) and not isinstance(item, bool)]
        super().__init__(*(numbers[:2] if len(numbers) >= 2 else (-1, -1)))
        rest = numbers[2:] if len(numbers) >= 5 else []
        if len(rest) >= 5:
            self.x, self.y, rest = rest[0], rest[1], rest[2:]
        self.type, self.flags, self.format = (rest + [2, 0, -3])[:3] if rest else (2, 0, -3)

    x = 0
    y = 0
    dimAmount = 0.6
    alpha = 1.0
    softInputMode = 0
    screenBrightness = -1.0
    windowAnimations = 0
    token = None
    layoutInDisplayCutoutMode = 0
    systemUiVisibility = 0

    def setTitle(self, *args):
        pass


class Display(JavaObject):
    _path = "android.view.Display"
    DEFAULT_DISPLAY = 0

    def _box(self):
        return phantom("android.util.DisplayMetrics")()

    def getSize(self, point):
        box = self._box()
        point.x, point.y = box.widthPixels, box.heightPixels

    getRealSize = getSize

    def getRectSize(self, rect):
        box = self._box()
        rect.set(0, 0, box.widthPixels, box.heightPixels)

    def getMetrics(self, metrics):
        metrics.__dict__.update(self._box().__dict__)

    getRealMetrics = getMetrics

    def getWidth(self):
        return self._box().widthPixels

    def getHeight(self):
        return self._box().heightPixels

    def getRefreshRate(self):
        return float(_ayu.host().get("frames") or 60.0)

    def getRotation(self):
        return 0

    getDisplayId = getRotation

    def getMode(self):
        return self

    def getSupportedModes(self):
        return ArrayList([self])

    def getPhysicalWidth(self):
        return self.getWidth()

    def getPhysicalHeight(self):
        return self.getHeight()

    def getCutout(self):
        return None


class WindowMetrics(JavaObject):
    _path = "android.view.WindowMetrics"

    def getBounds(self):
        box = Display()
        return art.Rect(0, 0, box.getWidth(), box.getHeight())

    def getWindowInsets(self):
        return WindowInsets()


class WindowManager(JavaObject):
    _path = "android.view.WindowManager"
    LayoutParams = WindowParams

    def getDefaultDisplay(self):
        return Display()

    def getCurrentWindowMetrics(self):
        return WindowMetrics()

    getMaximumWindowMetrics = getCurrentWindowMetrics

    def addView(self, view, params=None):
        view = real(view)
        if view is None:
            return
        import _ayu_live
        if _ayu_live.enabled() and not int(getattr(params, "flags", 0) or 0) & WindowParams.FLAG_DIM_BEHIND:
            _ayu_live.float_view(view, params)
            return
        window = phantom("android.widget.PopupWindow")(view, -2, -2)
        view.__dict__["_floating"] = window
        window.showAtLocation(view, 17, 0, 0)

    def updateViewLayout(self, view, params):
        import _ayu_live
        view = real(view)
        if view is not None:
            _ayu_live.move_view(view, params)

    def removeView(self, view):
        import _ayu_live
        view = real(view)
        window = getattr(view, "__dict__", {}).pop("_floating", None)
        if window is not None:
            window.dismiss()
        elif view is not None:
            _ayu_live.drop_view(view)

    removeViewImmediate = removeView


class _Decor(ui.FrameLayout):
    _path = "com.android.internal.policy.DecorView"

    def addView(self, *args):
        _ayu.unsupported("DecorView.addView")
        super().addView(*args)


class Window(JavaObject):
    _path = "android.view.Window"
    FEATURE_NO_TITLE = 1
    FEATURE_ACTION_BAR = 8
    ID_ANDROID_CONTENT = 0x01020002

    def __init__(self, owner=None):
        self._owner = owner if owner is not None else ui.LaunchActivity.instance
        self._attributes = WindowParams()

    def getAttributes(self):
        return self._attributes

    def setAttributes(self, value):
        self._attributes = value

    def setLayout(self, width, height):
        self._attributes.width, self._attributes.height = int(width), int(height)

    def setGravity(self, value):
        self._attributes.gravity = int(value)

    def setDimAmount(self, value):
        self._attributes.dimAmount = float(value)

    def setSoftInputMode(self, value):
        self._attributes.softInputMode = int(value)

    def addFlags(self, value):
        self._attributes.flags |= int(value)

    def clearFlags(self, value):
        self._attributes.flags &= ~int(value)

    def setFlags(self, value, mask):
        self._attributes.flags = self._attributes.flags & ~int(mask) | int(value) & int(mask)

    def getDecorView(self):
        view = self._owner._decor() if hasattr(type(self._owner), "_decor") else None
        if isinstance(view, ui.View):
            return view
        if self._decor_view is None:
            self._decor_view = _Decor(None)
        return self._decor_view

    peekDecorView = getDecorView
    _decor_view = None

    def findViewById(self, identifier):
        return self.getDecorView().findViewById(identifier)

    def getContext(self):
        return ui.LaunchActivity.instance

    def getWindowManager(self):
        return WindowManager()

    def getInsetsController(self):
        return WindowInsetsController()

    def isActive(self):
        return True

    def requestFeature(self, *args):
        return True

    def _idle(self, *args):
        pass

    setBackgroundDrawable = setBackgroundDrawableResource = setStatusBarColor = setNavigationBarColor = setNavigationBarContrastEnforced = setStatusBarContrastEnforced = setWindowAnimations = setFormat = setType = setTitle = setCallback = setDecorFitsSystemWindows = setClipToOutline = setElevation = setEnterTransition = setExitTransition = setBackgroundBlurRadius = _idle

    def getStatusBarColor(self):
        return 0

    getNavigationBarColor = getStatusBarColor


class WindowInsetsController(JavaObject):
    _path = "android.view.WindowInsetsController"
    BEHAVIOR_DEFAULT = 1
    BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE = 2
    APPEARANCE_LIGHT_STATUS_BARS = 8
    APPEARANCE_LIGHT_NAVIGATION_BARS = 16

    def _idle(self, *args):
        pass

    show = hide = setSystemBarsAppearance = setSystemBarsBehavior = setAppearanceLightStatusBars = setAppearanceLightNavigationBars = _idle

    def getSystemBarsAppearance(self):
        return 0


class WindowInsets(JavaObject):
    _path = "android.view.WindowInsets"
    CONSUMED = None

    def _edges(self):
        return [int(item * DENSITY) for item in _ayu.host().get("insets") or (0, 0, 0, 0)]

    def getInsets(self, *args):
        top, left, bottom, right = self._edges()
        return art.Insets(left, top, right, bottom)

    getInsetsIgnoringVisibility = getInsets
    getSystemWindowInsets = getInsets
    getStableInsets = getInsets

    def getSystemWindowInsetTop(self):
        return self.getInsets().top

    def getSystemWindowInsetBottom(self):
        return self.getInsets().bottom

    def getSystemWindowInsetLeft(self):
        return self.getInsets().left

    def getSystemWindowInsetRight(self):
        return self.getInsets().right

    getStableInsetTop = getSystemWindowInsetTop
    getStableInsetBottom = getSystemWindowInsetBottom

    def consumeSystemWindowInsets(self):
        return self

    replaceSystemWindowInsets = lambda self, *args: self

    def isVisible(self, *args):
        return False

    def isConsumed(self):
        return False

    def getDisplayCutout(self):
        return None

    def toWindowInsets(self):
        return self


WindowInsets.CONSUMED = WindowInsets()


class InsetsType(JavaObject):
    _path = "android.view.WindowInsets.Type"

    statusBars = staticmethod(lambda: 1)
    navigationBars = staticmethod(lambda: 2)
    captionBar = staticmethod(lambda: 4)
    ime = staticmethod(lambda: 8)
    systemGestures = staticmethod(lambda: 16)
    displayCutout = staticmethod(lambda: 128)
    systemBars = staticmethod(lambda: 7)


class ViewCompat(JavaObject):
    _path = "androidx.core.view.ViewCompat"
    IMPORTANT_FOR_ACCESSIBILITY_AUTO = 0
    IMPORTANT_FOR_ACCESSIBILITY_NO = 2
    LAYOUT_DIRECTION_LTR = 0
    LAYOUT_DIRECTION_RTL = 1
    TYPE_TOUCH = 0
    TYPE_NON_TOUCH = 1

    @staticmethod
    def generateViewId():
        return ui.View.generateViewId()

    @staticmethod
    def setBackground(view, value):
        view.setBackgroundDrawable(value)

    @staticmethod
    def postInvalidateOnAnimation(view, *args):
        view.invalidate()

    @staticmethod
    def postOnAnimation(view, task):
        view.post(task)

    @staticmethod
    def postOnAnimationDelayed(view, task, delay):
        view.postDelayed(task, delay)

    @staticmethod
    def getRootWindowInsets(view):
        return WindowInsets()


def _forward(name):
    return staticmethod(lambda view, *args: getattr(view, name)(*args))


for _name in ("animate", "setElevation", "getElevation", "setTranslationZ", "setBackgroundTintList", "setBackgroundTintMode", "isAttachedToWindow", "isLaidOut", "setNestedScrollingEnabled", "setOnApplyWindowInsetsListener", "requestApplyInsets", "setImportantForAccessibility", "setAlpha", "setTranslationX", "setTranslationY", "setScaleX", "setScaleY", "setRotation", "setPaddingRelative", "getPaddingStart", "getPaddingEnd", "setLayerType", "setClipToOutline", "canScrollVertically", "canScrollHorizontally", "getLayoutDirection", "getMinimumHeight", "getMinimumWidth", "setTooltipText", "setAccessibilityDelegate", "setTransitionName", "getTransitionName", "setClipBounds", "hasOnClickListeners", "setOverScrollMode", "setFitsSystemWindows"):
    setattr(ViewCompat, _name, _forward(_name))


class GravityCompat(JavaObject):
    _path = "androidx.core.view.GravityCompat"
    START = 8388611
    END = 8388613
    RELATIVE_HORIZONTAL_GRAVITY_MASK = 8388615

    @staticmethod
    def getAbsoluteGravity(gravity, direction=0):
        gravity = int(gravity)
        if gravity & 8388608:
            side = gravity & 7
            flipped = {3: 5, 5: 3}.get(side, side) if int(direction) else side
            return gravity & ~8388615 | flipped
        return gravity


class ContextThemeWrapper(Context):
    _path = "android.view.ContextThemeWrapper"

    def __init__(self, *args):
        pass


class SoundEffectConstants(JavaObject):
    _path = "android.view.SoundEffectConstants"
    CLICK = 0
    NAVIGATION_LEFT = 1
    NAVIGATION_UP = 2
    NAVIGATION_RIGHT = 3
    NAVIGATION_DOWN = 4


class ResourcesCompat(JavaObject):
    _path = "androidx.core.content.res.ResourcesCompat"

    @staticmethod
    def getDrawable(resources, value, *args):
        return _ayu_android.resource_drawable(value)

    getDrawableForDensity = getDrawable

    @staticmethod
    def getColor(resources, value, *args):
        return int(value) if isinstance(value, int) else 0

    @staticmethod
    def getFont(context, value, *args):
        return phantom("org.telegram.messenger.AndroidUtilities").bold()


class HtmlCompat(JavaObject):
    _path = "androidx.core.text.HtmlCompat"
    FROM_HTML_MODE_LEGACY = 0
    FROM_HTML_MODE_COMPACT = 63
    TO_HTML_PARAGRAPH_LINES_CONSECUTIVE = 0

    @staticmethod
    def fromHtml(text, *args):
        return phantom("android.text.Html").fromHtml(text, *args)

    @staticmethod
    def toHtml(text, *args):
        return phantom("android.text.Html").toHtml(text)


class PreferenceManager(JavaObject):
    _path = "androidx.preference.PreferenceManager"

    @staticmethod
    def getDefaultSharedPreferences(context=None):
        return SharedPreferences("default")


class CustomTabsIntent(Bean):
    _path = "androidx.browser.customtabs.CustomTabsIntent"

    def __init__(self, *args):
        super().__init__()
        self.intent = Intent(Intent.ACTION_VIEW)

    def launchUrl(self, context, uri):
        _ayu.call_quiet("chat.openURL", str(uri))


class CustomTabsBuilder(CustomTabsIntent):
    _path = "androidx.browser.customtabs.CustomTabsIntent.Builder"

    def build(self):
        return CustomTabsIntent()


CustomTabsIntent.Builder = CustomTabsBuilder


class ObjectsCompat(JavaObject):
    _path = "androidx.core.util.ObjectsCompat"

    @staticmethod
    def equals(left, right):
        return left == right

    @staticmethod
    def hashCode(value):
        return 0 if value is None else phantom("java.util.Objects").hashCode(value)

    @staticmethod
    def requireNonNull(value, *args):
        if value is None:
            raise phantom("java.lang.NullPointerException")(*[str(item) for item in args])
        return value


class Preconditions(JavaObject):
    _path = "androidx.core.util.Preconditions"

    checkNotNull = ObjectsCompat.requireNonNull

    @staticmethod
    def checkArgument(value, *args):
        if not value:
            raise phantom("java.lang.IllegalArgumentException")(*[str(item) for item in args])

    @staticmethod
    def checkState(value, *args):
        if not value:
            raise phantom("java.lang.IllegalStateException")(*[str(item) for item in args])


class DateFormat(JavaObject):
    _path = "android.text.format.DateFormat"

    @staticmethod
    def _moment(value):
        if isinstance(value, (int, float)):
            return datetime.datetime.fromtimestamp(value / 1000.0)
        time_of = getattr(value, "getTimeInMillis", None) or getattr(value, "getTime", None)
        found = time_of() if callable(time_of) else None
        return datetime.datetime.fromtimestamp((found if isinstance(found, (int, float)) else time.time() * 1000) / 1000.0)

    @staticmethod
    def format(pattern, value):
        return _ayu_jlang.date_text(str(pattern).replace("kk", "HH").replace("AA", "a").replace("aa", "a"), DateFormat._moment(value), legacy=True)

    @staticmethod
    def is24HourFormat(*args):
        return bool(_ayu.host().get("clock24", True))

    @staticmethod
    def getTimeFormat(*args):
        return _ayu_jlang.SimpleDateFormat("HH:mm" if DateFormat.is24HourFormat() else "h:mm a")

    @staticmethod
    def getDateFormat(*args):
        return _ayu_jlang.SimpleDateFormat("dd.MM.yyyy")

    @staticmethod
    def getMediumDateFormat(*args):
        return _ayu_jlang.SimpleDateFormat("d MMM yyyy")

    @staticmethod
    def getLongDateFormat(*args):
        return _ayu_jlang.SimpleDateFormat("d MMMM yyyy")

    @staticmethod
    def getBestDateTimePattern(locale, skeleton):
        return str(skeleton)


_WORDS = {
    "ru": ("{} назад", "через {}", ("секунду", "секунды", "секунд"), ("минуту", "минуты", "минут"), ("час", "часа", "часов"), ("день", "дня", "дней"), "вчера", "завтра", "сегодня"),
    "uk": ("{} тому", "через {}", ("секунду", "секунди", "секунд"), ("хвилину", "хвилини", "хвилин"), ("годину", "години", "годин"), ("день", "дні", "днів"), "вчора", "завтра", "сьогодні"),
    "en": ("{} ago", "In {}", ("second", "seconds"), ("minute", "minutes"), ("hour", "hours"), ("day", "days"), "Yesterday", "Tomorrow", "Today")
}


def plural(value, forms):
    if len(forms) == 2:
        return forms[value != 1]
    tail, pair = value % 10, value % 100
    return forms[0 if tail == 1 and pair != 11 else 1 if 2 <= tail <= 4 and not 12 <= pair <= 14 else 2]


class DateUtils(JavaObject):
    _path = "android.text.format.DateUtils"
    SECOND_IN_MILLIS = 1000
    MINUTE_IN_MILLIS = 60000
    HOUR_IN_MILLIS = 3600000
    DAY_IN_MILLIS = 86400000
    WEEK_IN_MILLIS = 604800000
    YEAR_IN_MILLIS = 31449600000
    FORMAT_SHOW_TIME = 1
    FORMAT_SHOW_WEEKDAY = 2
    FORMAT_SHOW_YEAR = 4
    FORMAT_NO_YEAR = 8
    FORMAT_SHOW_DATE = 16
    FORMAT_NO_MONTH_DAY = 32
    FORMAT_12HOUR = 64
    FORMAT_24HOUR = 128
    FORMAT_ABBREV_WEEKDAY = 32768
    FORMAT_ABBREV_MONTH = 65536
    FORMAT_NUMERIC_DATE = 131072
    FORMAT_ABBREV_RELATIVE = 262144
    FORMAT_ABBREV_ALL = 524288

    @staticmethod
    def getRelativeTimeSpanString(*args):
        numbers = [item for item in args if isinstance(item, (int, float)) and not isinstance(item, bool)]
        moment = numbers[0] if numbers else 0
        present = numbers[1] if len(numbers) > 1 else time.time() * 1000
        least = numbers[2] if len(numbers) > 2 else DateUtils.MINUTE_IN_MILLIS
        words = _WORDS.get(str(_ayu.state["language"])[:2], _WORDS["en"])
        gap = abs(present - moment)
        if gap < DateUtils.MINUTE_IN_MILLIS and least < DateUtils.MINUTE_IN_MILLIS:
            count, forms = int(gap // 1000), words[2]
        elif gap < DateUtils.HOUR_IN_MILLIS and least < DateUtils.HOUR_IN_MILLIS:
            count, forms = int(gap // 60000), words[3]
        elif gap < DateUtils.DAY_IN_MILLIS and least < DateUtils.DAY_IN_MILLIS:
            count, forms = int(gap // 3600000), words[4]
        else:
            days = abs((datetime.datetime.fromtimestamp(present / 1000.0).date() - datetime.datetime.fromtimestamp(moment / 1000.0).date()).days)
            if days < 2:
                return words[8] if days == 0 else words[6 if moment <= present else 7]
            if days >= 7:
                return DateUtils.formatDateTime(None, moment, DateUtils.FORMAT_SHOW_DATE)
            count, forms = days, words[5]
        return words[0 if moment <= present else 1].format(str(count) + " " + plural(count, forms))

    @staticmethod
    def formatDateTime(context, moment, flags):
        flags = int(flags)
        value = datetime.datetime.fromtimestamp(moment / 1000.0)
        parts = []
        if flags & 2:
            parts.append(_ayu_jlang.date_text("EEE" if flags & (32768 | 524288) else "EEEE", value))
        if flags & (16 | 4 | 131072) or not flags & 3:
            shows = flags & 4 or not flags & 8 and value.year != datetime.datetime.now().year
            parts.append(_ayu_jlang.date_text(("dd.MM.yyyy" if shows else "dd.MM") if flags & 131072 else ("d MMM" if flags & (65536 | 524288) else "d MMMM") + (" yyyy" if shows else ""), value))
        text = ", ".join(parts)
        if flags & 1:
            clock = flags & 128 or not flags & 64 and DateFormat.is24HourFormat()
            text += (", " if text else "") + _ayu_jlang.date_text("HH:mm" if clock else "h:mm a", value)
        return text

    @staticmethod
    def formatElapsedTime(*args):
        value = int(args[-1])
        hours, minutes, seconds = value // 3600, value // 60 % 60, value % 60
        return ("%d:%02d:%02d" % (hours, minutes, seconds)) if hours else "%02d:%02d" % (minutes, seconds)

    @staticmethod
    def isToday(moment):
        return datetime.datetime.fromtimestamp(moment / 1000.0).date() == datetime.date.today()


class Formatter(JavaObject):
    _path = "android.text.format.Formatter"

    @staticmethod
    def _text(value, short):
        value = float(value)
        for unit in ("B", "kB", "MB", "GB", "TB", "PB"):
            if abs(value) <= 900 or unit == "PB":
                break
            value /= 1000.0
        if unit == "B":
            return "%d %s" % (value, unit)
        digits = 2 if value < 1 or value < 10 and not short else 1 if value < 10 else 0 if short or value >= 100 else 2
        return ("%." + str(digits) + "f %s") % (value, unit)

    @staticmethod
    def formatFileSize(context, value):
        return Formatter._text(value, False)

    @staticmethod
    def formatShortFileSize(context, value):
        return Formatter._text(value, True)

    @staticmethod
    def formatIpAddress(value):
        return ".".join(str(int(value) >> shift & 255) for shift in (0, 8, 16, 24))


class MimeTypeMap(JavaObject):
    _path = "android.webkit.MimeTypeMap"
    _EXTRA = {"webp": "image/webp", "heic": "image/heic", "heif": "image/heif", "avif": "image/avif", "tgs": "application/x-tgsticker", "apk": "application/vnd.android.package-archive", "opus": "audio/opus", "ogg": "audio/ogg", "oga": "audio/ogg", "m4a": "audio/mp4", "mkv": "video/x-matroska", "webm": "video/webm", "flac": "audio/flac", "7z": "application/x-7z-compressed", "rar": "application/vnd.rar", "md": "text/markdown", "plugin": "text/x-python", "py": "text/x-python", "yaml": "text/yaml", "json": "application/json", "js": "text/javascript"}

    @staticmethod
    def getSingleton():
        return MimeTypeMap()

    @staticmethod
    def getFileExtensionFromUrl(url):
        name = str(url or "").split("#")[0].split("?")[0].rsplit("/", 1)[-1]
        found = name.rsplit(".", 1)[-1] if "." in name else ""
        return found if found.isalnum() else ""

    def getMimeTypeFromExtension(self, extension):
        import mimetypes
        extension = str(extension or "").lower().lstrip(".")
        return self._EXTRA.get(extension) or mimetypes.guess_type("file." + extension)[0] if extension else None

    def getExtensionFromMimeType(self, kind):
        import mimetypes
        kind = str(kind or "").lower().split(";")[0].strip()
        found = next((key for key, value in self._EXTRA.items() if value == kind), None) or (mimetypes.guess_extension(kind) or "").lstrip(".")
        return {"jpe": "jpg", "jpeg": "jpg"}.get(found, found) or None

    def hasExtension(self, extension):
        return self.getMimeTypeFromExtension(extension) is not None

    def hasMimeType(self, kind):
        return self.getExtensionFromMimeType(kind) is not None


class URLUtil(JavaObject):
    _path = "android.webkit.URLUtil"

    @staticmethod
    def isHttpUrl(url):
        return str(url or "").lower().startswith("http:")

    @staticmethod
    def isHttpsUrl(url):
        return str(url or "").lower().startswith("https:")

    @staticmethod
    def isNetworkUrl(url):
        return URLUtil.isHttpUrl(url) or URLUtil.isHttpsUrl(url)

    @staticmethod
    def isValidUrl(url):
        return str(url or "").lower().startswith(("http:", "https:", "file:", "about:", "data:", "javascript:", "content:"))

    @staticmethod
    def isFileUrl(url):
        return str(url or "").lower().startswith("file:")

    @staticmethod
    def isDataUrl(url):
        return str(url or "").lower().startswith("data:")

    @staticmethod
    def guessUrl(text):
        text = str(text or "").strip()
        return text if ":" in text.split("/")[0] else "http://" + text + ("" if "/" in text else "/")

    @staticmethod
    def guessFileName(url, disposition=None, kind=None):
        import re
        import urllib.parse
        name = ""
        if real(disposition):
            found = re.search(r"filename\*\s*=\s*[\w-]*''([^;]+)", str(disposition), re.I) or re.search(r'filename\s*=\s*"?([^";]+)', str(disposition), re.I)
            name = urllib.parse.unquote(found.group(1)).strip().rsplit("/", 1)[-1] if found else ""
        if not name:
            name = urllib.parse.unquote(str(url or "").split("#")[0].split("?")[0]).rstrip("/").rsplit("/", 1)[-1]
        name = name or "downloadfile"
        if "." not in name:
            extension = MimeTypeMap().getExtensionFromMimeType(kind) if real(kind) else None
            name += "." + (extension or ("txt" if str(kind).startswith("text/") else "bin"))
        return name


class Linkify(JavaObject):
    _path = "android.text.util.Linkify"
    WEB_URLS = 1
    EMAIL_ADDRESSES = 2
    PHONE_NUMBERS = 4
    MAP_ADDRESSES = 8
    ALL = 15

    @staticmethod
    def addLinks(target, *args):
        import re
        view = target if isinstance(target, ui.View) else None
        text = view.getText() if view is not None else target
        holder = text if isinstance(text, _ayu_android.SpannableStringBuilder) else _ayu_android.SpannableStringBuilder(str(text))
        plain = str(holder)
        found = []
        if args and isinstance(args[0], int):
            mask = args[0]
            if mask & 1:
                found += [(item, item.group() if "://" in item.group() else "http://" + item.group()) for item in re.finditer(r"(?i)\b(?:https?://|www\.)[^\s<>\"']+[^\s<>\"'.,;:!?)\]]|\b[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|ru|me|io|dev|app|info|ua|co|gg|xyz)\b(?:/[^\s<>\"']*[^\s<>\"'.,;:!?)\]])?", plain)]
            if mask & 2:
                found += [(item, "mailto:" + item.group()) for item in re.finditer(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", plain)]
            if mask & 4:
                found += [(item, "tel:" + re.sub(r"[^\d+]", "", item.group())) for item in re.finditer(r"(?<![\w/])\+?\d[\d\s().-]{7,}\d", plain)]
        elif args and real(args[0]) is not None:
            scheme = str(args[1] if len(args) > 1 and real(args[1]) is not None else "")
            pattern = getattr(args[0], "regex", None) or re.compile(str(args[0]))
            found = [(item, item.group() if item.group().startswith(scheme) else scheme + item.group()) for item in pattern.finditer(plain)]
        taken = []
        for item, address in found:
            if any(item.start() < end and start < item.end() for start, end in taken):
                continue
            taken.append(item.span())
            holder.setSpan(_ayu_android.URLSpan(address), len(plain[:item.start()].encode("utf-16-le")) // 2, len(plain[:item.end()].encode("utf-16-le")) // 2, 33)
        if view is not None and taken:
            view.setText(holder)
        return bool(taken)


class Patterns(JavaObject):
    _path = "android.util.Patterns"
    WEB_URL = _ayu_jlang.Pattern.compile(r"(?i)(?:(?:http|https|ftp|rtsp)://)?(?:[\w-]+(?::[^\s@/]*)?@)?(?:(?:[a-z0-9\u00a1-\uffff](?:[a-z0-9\u00a1-\uffff_-]{0,61}[a-z0-9\u00a1-\uffff])?\.)+[a-z\u00a1-\uffff]{2,63}|(?:\d{1,3}\.){3}\d{1,3}|localhost)(?::\d{1,5})?(?:[/?#][^\s]*)?")
    EMAIL_ADDRESS = _ayu_jlang.Pattern.compile(r"[a-zA-Z0-9+._%\-]{1,256}@[a-zA-Z0-9][a-zA-Z0-9\-]{0,64}(\.[a-zA-Z0-9][a-zA-Z0-9\-]{0,25})+")
    PHONE = _ayu_jlang.Pattern.compile(r"(\+[0-9]+[\- .]*)?(\([0-9]+\)[\- .]*)?([0-9][0-9\- .]+[0-9])")
    IP_ADDRESS = _ayu_jlang.Pattern.compile(r"((25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)")
    DOMAIN_NAME = _ayu_jlang.Pattern.compile(r"(?i)(?:[a-z0-9\u00a1-\uffff](?:[a-z0-9\u00a1-\uffff-]{0,61}[a-z0-9\u00a1-\uffff])?\.)+[a-z\u00a1-\uffff]{2,63}")


class Range(JavaObject):
    _path = "android.util.Range"

    def __init__(self, lower, upper):
        self._lower, self._upper = lower, upper

    @staticmethod
    def create(lower, upper):
        return Range(lower, upper)

    def getLower(self):
        return self._lower

    def getUpper(self):
        return self._upper

    def contains(self, value):
        return self._lower <= value._lower and value._upper <= self._upper if isinstance(value, Range) else self._lower <= value <= self._upper

    def clamp(self, value):
        return max(self._lower, min(self._upper, value))

    def __eq__(self, other):
        return isinstance(other, Range) and (other._lower, other._upper) == (self._lower, self._upper)

    def __hash__(self):
        return hash((self._lower, self._upper))


class SizeF(JavaObject):
    _path = "android.util.SizeF"

    def __init__(self, width=0.0, height=0.0):
        self._size = (float(width), float(height))

    def getWidth(self):
        return self._size[0]

    def getHeight(self):
        return self._size[1]


class AtomicFile(JavaObject):
    _path = "android.util.AtomicFile"

    def __init__(self, file, *args):
        self._file = file
        self._temporary = str(file.getAbsolutePath()) + ".new"

    def getBaseFile(self):
        return self._file

    def startWrite(self):
        return _ayu_jlang.FileOutputStream(self._temporary)

    def finishWrite(self, stream):
        stream.close()
        os.replace(_ayu_fs.real(self._temporary), _ayu_fs.real(str(self._file.getAbsolutePath())))

    def failWrite(self, stream):
        stream.close()
        if os.path.exists(_ayu_fs.real(self._temporary)):
            os.remove(_ayu_fs.real(self._temporary))

    def openRead(self):
        return _ayu_jlang.InputStream(str(self._file.getAbsolutePath()))

    def readFully(self):
        with open(_ayu_fs.real(str(self._file.getAbsolutePath())), "rb") as file:
            return file.read()

    def delete(self):
        self._file.delete()


class DiffUtil(JavaObject):
    _path = "androidx.recyclerview.widget.DiffUtil"

    @staticmethod
    def calculateDiff(callback, *args):
        return DiffResult()


class DiffResult(JavaObject):
    _path = "androidx.recyclerview.widget.DiffUtil.DiffResult"

    def dispatchUpdatesTo(self, adapter):
        adapter.notifyDataSetChanged()


class DiffCallback(JavaObject):
    _path = "androidx.recyclerview.widget.DiffUtil.Callback"

    def getChangePayload(self, before, after):
        return None


class ItemTouchHelper(JavaObject):
    _path = "androidx.recyclerview.widget.ItemTouchHelper"
    UP = 1
    DOWN = 2
    LEFT = 4
    RIGHT = 8
    START = 16
    END = 32
    ACTION_STATE_IDLE = 0
    ACTION_STATE_SWIPE = 1
    ACTION_STATE_DRAG = 2

    def __init__(self, callback=None):
        self._callback = callback
        self._list = None

    def attachToRecyclerView(self, view):
        self._list = real(view)

    def _idle(self, *args):
        pass

    startDrag = startSwipe = _idle


class TouchCallback(JavaObject):
    _path = "androidx.recyclerview.widget.ItemTouchHelper.Callback"

    @staticmethod
    def makeFlag(state, directions):
        return int(directions) << int(state) * 8

    @staticmethod
    def makeMovementFlags(drag, swipe):
        return TouchCallback.makeFlag(0, int(swipe) | int(drag)) | TouchCallback.makeFlag(1, swipe) | TouchCallback.makeFlag(2, drag)

    def isLongPressDragEnabled(self):
        return True

    isItemViewSwipeEnabled = isLongPressDragEnabled

    def onSelectedChanged(self, holder, state):
        pass

    def clearView(self, view, holder):
        pass

    def onChildDraw(self, *args):
        pass


class SimpleTouchCallback(TouchCallback):
    _path = "androidx.recyclerview.widget.ItemTouchHelper.SimpleCallback"

    def __init__(self, drag=0, swipe=0):
        self._drag, self._swipe = int(drag), int(swipe)

    def getMovementFlags(self, view, holder):
        return self.makeMovementFlags(self._drag, self._swipe)


ItemTouchHelper.Callback = TouchCallback
ItemTouchHelper.SimpleCallback = SimpleTouchCallback

_SERVICES = {
    "clipboard": _ayu_android.ClipboardManager,
    "vibrator": _ayu_android.Vibrator,
    "vibrator_manager": _ayu_android.Vibrator,
    "notification": _ayu_android.NotificationManager,
    "connectivity": ConnectivityManager,
    "input_method": InputMethodManager,
    "window": WindowManager,
    "alarm": AlarmManager,
    "power": PowerManager,
    "activity": ActivityManager,
    "download": DownloadManager,
    "batterymanager": BatteryManager,
    "wifi": WifiManager,
    "phone": TelephonyManager,
    "keyguard": KeyguardManager,
    "uimode": UiModeManager,
    "audio": "android.media.AudioManager",
}


def service(self, name):
    path = path_of(name) if isinstance(name, (type, JavaClass)) else None
    if path is not None:
        found = next((cls for cls in _SERVICES.values() if getattr(cls, "_path", "") == path), None)
        return (found or phantom(path))()
    name = str(name)
    found = _SERVICES.get(name)
    if isinstance(found, str):
        found = phantom(found)
    if found is not None:
        return found()
    if name == "layout_inflater":
        return phantom("android.view.LayoutInflater")()
    return phantom("android." + name)()


for _name, _value in {"WIFI_SERVICE": "wifi", "TELEPHONY_SERVICE": "phone", "KEYGUARD_SERVICE": "keyguard", "UI_MODE_SERVICE": "uimode", "SENSOR_SERVICE": "sensor", "LOCATION_SERVICE": "location", "SEARCH_SERVICE": "search", "STORAGE_SERVICE": "storage", "DISPLAY_SERVICE": "display", "ACCESSIBILITY_SERVICE": "accessibility", "CAMERA_SERVICE": "camera", "MEDIA_SESSION_SERVICE": "media_session", "SHORTCUT_SERVICE": "shortcut", "JOB_SCHEDULER_SERVICE": "jobscheduler", "MODE_APPEND": 32768, "RECEIVER_EXPORTED": 2, "RECEIVER_NOT_EXPORTED": 4}.items():
    setattr(Context, _name, _value)
Context.getSystemService = service
Context.getSystemServiceName = lambda self, cls: next((name for name, item in _SERVICES.items() if getattr(item, "_path", "") == path_of(cls)), None)
Context.registerReceiver = lambda self, receiver, filter, *args: register_receiver(receiver, filter)
Context.unregisterReceiver = lambda self, receiver: unregister_receiver(receiver)
Context.sendBroadcast = lambda self, intent, *args: send_broadcast(intent)
Context.sendOrderedBroadcast = Context.sendBroadcast
Context.openOrCreateDatabase = lambda self, name, *args: SQLiteDatabase(database_path(name))
Context.deleteDatabase = lambda self, name: SQLiteDatabase.deleteDatabase(database_path(name))
Context.getDatabasePath = lambda self, name: _ayu_jlang.File(database_path(name))
_ayu_android.ContextCompat.registerReceiver = staticmethod(lambda context, receiver, filter, *args: register_receiver(receiver, filter))
_ayu_android.ContextCompat.RECEIVER_EXPORTED = 2
_ayu_android.ContextCompat.RECEIVER_NOT_EXPORTED = 4

register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__ and not value.__dict__["_path"].startswith("com.android.internal")})
register({
    "android.view.View.OnApplyWindowInsetsListener": phantom("android.view.View.OnApplyWindowInsetsListener"),
    "androidx.core.view.WindowInsetsCompat": WindowInsets,
    "androidx.core.view.WindowInsetsCompat.Type": InsetsType,
    "androidx.core.view.WindowInsetsControllerCompat": WindowInsetsController,
    "androidx.core.graphics.Insets": art.Insets,
    "androidx.appcompat.view.ContextThemeWrapper": ContextThemeWrapper,
    "androidx.core.view.GestureDetectorCompat": phantom("android.view.GestureDetector"),
    "android.preference.PreferenceManager": PreferenceManager,
    "android.provider.MediaStore.Files.FileColumns": MediaColumns,
    "android.app.Notification.BigTextStyle": _BigText,
    "android.telephony.PhoneStateListener": provide("android.telephony.PhoneStateListener"),
    "androidx.core.app.NotificationChannelCompat": NotificationChannel,
    "android.util.ArrayMap": HashMap,
    "android.util.ArraySet": HashSet,
    "androidx.collection.ArrayMap": HashMap,
    "androidx.collection.SimpleArrayMap": HashMap,
    "androidx.collection.ArraySet": HashSet,
    "androidx.collection.SparseArrayCompat": _ayu_jlang.SparseArray,
    "androidx.collection.LongSparseArray": _ayu_jlang.SparseArray
})
