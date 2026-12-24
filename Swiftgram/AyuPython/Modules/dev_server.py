import enum
import threading
from typing import Any, Callable as _Callable
import _ayu
from _ayu_java import phantom
from base_plugin import AppEvent, BasePlugin


class DebuggerPlatform(enum.Enum):
    PyCharm = "pycharm"
    VSCode = "vscode"


class Callback(phantom("org.telegram.messenger.Utilities.Callback")):
    def __init__(self, fn: _Callable[[Any], None]) -> None:
        super().__init__()
        self._fn = fn

    def run(self, arg) -> None:
        _ayu.guard(self._fn, arg)


class DebuggerEventListener(BasePlugin):
    id = "debugger_event_listener"
    name = "Debugger"
    enabled = True
    initialized = True

    def __init__(self, host: str, port: int, platform: DebuggerPlatform) -> None:
        super().__init__()
        self.host = host
        self.port = port
        self.platform = platform

    def on_app_event(self, event_type: str):
        if event_type == AppEvent.START:
            DevServer.setup_remote_debugging(self.host, self.port, self.platform)
        elif event_type == AppEvent.STOP:
            DevServer.stop_remote_debugging(self.platform)


class DevServer:
    SOCKET_NAME = "exteragram_dev_server"
    ADB_UIDS = (0, 2000)
    SOCKET_TIMEOUT = 5
    BUFFER_SIZE = 65536
    PYCHARM_DEBUGGER_DIR = None

    @classmethod
    def start_server(cls) -> threading.Thread:
        _ayu.unsupported("DevServer")
        thread = threading.Thread(target=lambda: None, name="DevServer", daemon=True)
        thread.start()
        return thread

    @classmethod
    def stop_server(cls) -> bool:
        return False

    @classmethod
    def setup_remote_debugging(cls, host: str, port: int, platform: DebuggerPlatform) -> bool:
        try:
            if DebuggerPlatform(platform) is DebuggerPlatform.VSCode:
                import debugpy
                debugpy.connect((str(host), int(port)))
            else:
                import pydevd_pycharm
                pydevd_pycharm.settrace(str(host), port=int(port), suspend=False, stdoutToServer=True, stderrToServer=True)
            return True
        except Exception as error:
            _ayu.report(error, "setup_remote_debugging")
            return False

    @classmethod
    def stop_remote_debugging(cls, platform: DebuggerPlatform) -> bool:
        try:
            if DebuggerPlatform(platform) is DebuggerPlatform.VSCode:
                import pydevd
            else:
                import pydevd_pycharm as pydevd
            pydevd.stoptrace()
            return True
        except Exception:
            return False
