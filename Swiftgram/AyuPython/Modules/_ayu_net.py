import _ayu
import _ayu_java
import _ayu_tl
from _ayu_java import JavaObject, notify, register, provide

_ROOT = "org.telegram.tgnet."
_requests = {}
_tokens = [0]


def locate(path):
    if not path.startswith(_ROOT) or not _ayu_tl.available():
        return None
    parts = path[len(_ROOT):].split(".")
    if parts and parts[0] == "tl":
        parts = parts[1:]
    if not parts:
        return None
    head = parts[0]
    if head == "TLRPC" or head.startswith("TL_"):
        found = _ayu_tl.namespace(_ROOT + ("" if head == "TLRPC" else "tl.") + head)
        if head != "TLRPC" and len(parts) == 1 and _ayu_tl._nested("TLRPC", head) is not None:
            return _ayu_tl._nested("TLRPC", head)
        for part in parts[1:]:
            found = _ayu_tl._nested(getattr(found, "_short", None) or found.__name__, part)
            if found is None:
                return None
        return found
    return None


class RequestDelegate(JavaObject):
    _path = "org.telegram.tgnet.RequestDelegate"

    def run(self, response, error):
        pass


def answer(delegate, response, error):
    if delegate is None or _ayu_java.is_phantom(delegate):
        return
    timed = getattr(type(delegate), "run", None) if not isinstance(delegate, type) else None
    code = getattr(timed, "__code__", None)
    if code is not None and code.co_argcount == 4:
        import time
        _ayu.guard(delegate.run, response, error, int(time.time() * 1000))
        return
    notify(delegate, "run", response, error)


def send(request, delegate=None, flags=0, extra=None):
    _tokens[0] += 1
    token = _tokens[0]
    _requests[token] = True

    def done(response, error):
        if _requests.pop(token, None) is None:
            return
        answer(delegate, response, error)
    options = {"flags": int(flags or 0)}
    if extra:
        options.update(extra)
    try:
        _ayu_tl.invoke(request, done, options)
    except Exception as reason:
        _ayu.report(reason, type(request).__name__)
        text = str(reason)
        _ayu.later(lambda: done(None, _ayu_tl.error(-1000, text)), 0)
    return token


class ConnectionsManager(JavaObject):
    _path = "org.telegram.tgnet.ConnectionsManager"
    ConnectionTypeGeneric = 1
    ConnectionTypeDownload = 2
    ConnectionTypeUpload = 4
    ConnectionTypePush = 8
    ConnectionTypeDownload2 = 65538
    FileTypePhoto = 16777216
    FileTypeVideo = 33554432
    FileTypeAudio = 50331648
    FileTypeFile = 67108864
    RequestFlagEnableUnauthorized = 1
    RequestFlagFailOnServerErrors = 2
    RequestFlagCanCompress = 4
    RequestFlagWithoutLogin = 8
    RequestFlagTryDifferentDc = 16
    RequestFlagForceDownload = 32
    RequestFlagInvokeAfter = 64
    RequestFlagNeedQuickAck = 128
    RequestFlagDoNotWaitFloodWait = 1024
    RequestFlagListenAfterCancel = 2048
    RequestFlagFailOnServerErrorsExceptFloodWait = 65536
    ConnectionStateConnecting = 1
    ConnectionStateWaitingForNetwork = 2
    ConnectionStateConnected = 3
    ConnectionStateConnectingToProxy = 4
    ConnectionStateUpdating = 5
    DEFAULT_DATACENTER_ID = 2147483647
    _guid = [100]
    _instance = None

    @staticmethod
    def getInstance(account=0):
        if ConnectionsManager._instance is None:
            ConnectionsManager._instance = ConnectionsManager()
        return ConnectionsManager._instance

    def sendRequest(self, request, *args):
        delegate = next((item for item in args if item is not None and not isinstance(item, (int, float, str))), None)
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        return send(request, delegate, numbers[0] if numbers else 0)

    sendRequestSync = sendRequest

    def sendRequestTyped(self, request, *args):
        delegate = next((item for item in reversed(args) if item is not None and not isinstance(item, (int, float, str))), None)
        return send(request, delegate)

    def cancelRequest(self, token, *args):
        _requests.pop(token, None)

    def cancelRequestsForGuid(self, *args):
        pass

    bindRequestToGuid = cancelRequestsForGuid
    cleanup = cancelRequestsForGuid
    resumeNetworkMaybe = cancelRequestsForGuid
    setAppPaused = cancelRequestsForGuid

    def getCurrentTime(self):
        import time
        return int(time.time() + float(_ayu.host().get("timeOffset") or 0))

    def getCurrentTimeMillis(self):
        return self.getCurrentTime() * 1000

    def getTimeDifference(self):
        return int(_ayu.host().get("timeOffset") or 0)

    def getConnectionState(self):
        return 3 if _ayu.call_quiet("tg.connected") in (None, True) else 1

    def getCurrentDatacenterId(self):
        return int(_ayu.host().get("dc") or 2)

    def isTestBackend(self):
        return False

    def getCurrentPingTime(self):
        return 0

    getPauseTime = getCurrentPingTime

    def checkConnection(self):
        pass

    def setIsUpdating(self, value):
        pass

    def isPushConnectionEnabled(self):
        return True

    @staticmethod
    def generateClassGuid():
        ConnectionsManager._guid[0] += 1
        return ConnectionsManager._guid[0]

    @staticmethod
    def isNetworkOnline():
        return True

    @staticmethod
    def isConnectedOrConnectingToWiFi():
        return True

    @staticmethod
    def isRoaming():
        return False

    @staticmethod
    def native_getCurrentTimeMillis(*args):
        return ConnectionsManager.getInstance().getCurrentTimeMillis()

    @staticmethod
    def setLangCode(*args):
        pass


register({
    "org.telegram.tgnet.TLRPC": _ayu_tl.namespace("org.telegram.tgnet.TLRPC"),
    "org.telegram.tgnet.TLObject": _ayu_tl.TLObject,
    "org.telegram.tgnet.TLMethod": _ayu_tl.TLObject,
    "org.telegram.tgnet.Vector": _ayu_tl.Vector,
    "org.telegram.tgnet.SerializedData": _ayu_tl.SerializedData,
    "org.telegram.tgnet.AbstractSerializedData": _ayu_tl.SerializedData,
    "org.telegram.tgnet.InputSerializedData": _ayu_tl.SerializedData,
    "org.telegram.tgnet.OutputSerializedData": _ayu_tl.SerializedData,
    "org.telegram.tgnet.NativeByteBuffer": _ayu_tl.SerializedData,
    "org.telegram.tgnet.RequestDelegate": RequestDelegate,
    "org.telegram.tgnet.ConnectionsManager": ConnectionsManager
})
for _name in ("QuickAckDelegate", "WriteToSocketDelegate", "RequestDelegateTimestamp", "RequestDelegateInternal"):
    provide("org.telegram.tgnet." + _name)
