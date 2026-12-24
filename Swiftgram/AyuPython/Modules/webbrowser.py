import _ayu


class Error(Exception):
    pass


class BaseBrowser:
    def __init__(self, name=""):
        self.name = name

    def open(self, url, new=0, autoraise=True):
        return open(url, new, autoraise)

    def open_new(self, url):
        return open(url, 1)

    def open_new_tab(self, url):
        return open(url, 2)


def open(url, new=0, autoraise=True):
    _ayu.call("chat.openURL", str(url))
    return True


def open_new(url):
    return open(url, 1)


def open_new_tab(url):
    return open(url, 2)


def get(using=None):
    return BaseBrowser(using or "default")


def register(name, constructor, instance=None, *, preferred=False):
    return None
