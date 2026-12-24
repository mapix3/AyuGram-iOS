import os

import _ayu

objc = None


def get_platform_ios():
    host = getattr(_ayu, "host", None)
    info = host() if host is not None else {}
    return "iOS", str(info.get("system") or ""), os.uname().machine, False
