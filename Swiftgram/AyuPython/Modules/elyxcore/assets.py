import json
import os
import pathlib
import re

import _ayu
import _ayu_java

ApplicationLoader = _ayu_java.phantom("org.telegram.messenger.ApplicationLoader")
_DATA = (".yml", ".yaml", ".json")
_TEXT = (".txt", ".md", ".html", ".htm", ".css", ".js", ".xml", ".svg", ".csv", ".py", ".mvel", ".sql", ".ini", ".cfg", ".toml", ".log")


def _parse(text, name):
    if name.lower().endswith(".json"):
        return json.loads(text)
    import yaml
    return yaml.safe_load(text)


def load_data_file(path, plzip=None):
    if plzip is not None:
        name = getattr(path, "filename", None) or str(path)
        text = plzip.read(path).decode("utf-8-sig")
    else:
        name = str(path)
        with open(name, encoding="utf-8-sig") as file:
            text = file.read()
    found = _parse(text, name)
    return {} if found is None else found


def normalize_name(name):
    base = str(name)
    stem = base.rsplit(".", 1)[0] if "." in base[1:] else base
    return re.sub(r"\W", "_", stem)


class AssetNotFoundException(Exception):
    def __init__(self, name, dir_path=None):
        super().__init__("asset " + str(name) + " is not found" + (" in " + str(dir_path) if dir_path else ""))
        self.name = name
        self.dir_path = dir_path


class AssetsDirNotFoundException(Exception):
    def __init__(self, dir_path=None):
        super().__init__("the assets folder is not found" + (": " + str(dir_path) if dir_path else ""))
        self.dir_path = dir_path


class _Missing(AssetNotFoundException, AttributeError):
    pass


def _pixels(value):
    import android_utils
    return max(1, int(android_utils.dp(value)))


class Asset:
    def __init__(self, dir_path, filename, name):
        self.dir_path = pathlib.Path(str(dir_path))
        self.filename = str(filename)
        self.name = str(name)
        self.ext = os.path.splitext(self.filename)[1].lstrip(".").lower()

    @classmethod
    def from_path(cls, path):
        path = pathlib.Path(str(path))
        return cls(path.parent, path.name, normalize_name(path.name))

    @classmethod
    def temp_asset_from_url(cls, url, filename):
        import file_utils
        import requests
        folder = pathlib.Path(file_utils.get_cache_dir()) / "elyx"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / os.path.basename(str(filename))
        with requests.get(str(url), timeout=30) as response:
            response.raise_for_status()
            path.write_bytes(response.content)
        return cls.from_path(path)

    @property
    def path(self):
        return self.dir_path / self.filename

    @property
    def path_str(self):
        return str(self.path)

    @property
    def java_file(self):
        return _ayu_java.phantom("java.io.File")(self.path_str)

    def __fspath__(self):
        return self.path_str

    def __str__(self):
        return self.path_str

    def __repr__(self):
        return "Asset(" + self.path_str + ")"

    def __eq__(self, other):
        return isinstance(other, Asset) and other.path == self.path

    def __hash__(self):
        return hash(self.path)

    def exists(self):
        return self.path.is_file()

    def to_image_location(self):
        return _ayu_java.phantom("org.telegram.messenger.ImageLocation").getForPath(self.path_str)

    def to_drawable(self):
        if self.ext == "svg":
            return self.to_svg_drawable()
        return _ayu_java.phantom("android.graphics.drawable.Drawable").createFromPath(self.path_str)

    def _bitmap_drawable(self, bitmap):
        if bitmap is None:
            return None
        return _ayu_java.phantom("android.graphics.drawable.BitmapDrawable")(ApplicationLoader.applicationContext.getResources(), bitmap)

    def to_bitmap_drawable(self, width=32, height=32):
        if self.ext == "svg":
            return self._bitmap_drawable(self.to_svg_bitmap(width, height))
        bitmap = _ayu_java.phantom("android.graphics.BitmapFactory").decodeFile(self.path_str)
        if bitmap is None:
            return None
        return self._bitmap_drawable(_ayu_java.phantom("android.graphics.Bitmap").createScaledBitmap(bitmap, _pixels(width), _pixels(height), True))

    def to_lottie_drawable(self, width=32, height=32):
        return _ayu_java.phantom("org.telegram.ui.Components.RLottieDrawable")(self.java_file, self.filename, _pixels(width), _pixels(height), None, False, None, 0)

    def to_svg_drawable(self, width=None, height=None, *args):
        if width is None and height is None:
            return _ayu_java.phantom("org.telegram.messenger.SvgHelper").getDrawable(self.java_file, *args)
        return self._bitmap_drawable(self.to_svg_bitmap(width or height, height or width))

    def to_svg_thumb(self, color_key, alpha):
        found = _ayu_java.phantom("org.telegram.messenger.SvgHelper").getDrawable(self.java_file)
        if found is not None:
            found.setupGradient(color_key, float(alpha), False)
        return found

    def to_svg_bitmap(self, width=32, height=32, white=False):
        return _ayu_java.phantom("org.telegram.messenger.SvgHelper").getBitmap(self.java_file, _pixels(width), _pixels(height), bool(white))

    def content_bytes(self):
        return self.path.read_bytes()

    def content_string(self):
        return self.path.read_text(encoding="utf-8-sig")

    def content_json(self):
        return json.loads(self.content_string())

    def content_yaml(self):
        import yaml
        return yaml.safe_load(self.content_string())

    def content(self):
        kind = "." + self.ext
        if kind in _DATA:
            return _parse(self.content_string(), self.filename)
        if kind in _TEXT:
            return self.content_string()
        return self.content_bytes()


class Assets:
    def __init__(self, dir_path):
        self._open(dir_path)
        if not self.dir_path.is_dir():
            raise AssetsDirNotFoundException(str(dir_path))

    @classmethod
    def optional(cls, dir_path):
        out = cls.__new__(cls)
        out._open(dir_path)
        return out

    def _open(self, dir_path):
        self.dir_path = pathlib.Path(str(dir_path))
        self.files = sorted(os.listdir(self.dir_path)) if self.dir_path.is_dir() else []
        self.names = {}
        for name in self.files:
            self.names.setdefault(normalize_name(name), name)

    @property
    def parent(self):
        return Assets(self.dir_path.parent)

    def _item(self, name):
        path = self.dir_path / name
        return Assets(path) if path.is_dir() else Asset(self.dir_path, name, normalize_name(name))

    def get(self, name, default=None):
        text = str(name).strip("/")
        if "/" in text:
            first, rest = text.split("/", 1)
            inner = self if first == "." else self.get(first)
            if isinstance(inner, Assets):
                return inner.get(rest, default)
        elif text in self.files:
            return self._item(text)
        elif text in self.names:
            return self._item(self.names[text])
        if default is not None:
            return default
        raise AssetNotFoundException(name, str(self.dir_path))

    def __getitem__(self, item):
        return self.get(item)

    def __getattr__(self, item):
        if item.startswith("__") or item in ("dir_path", "files", "names"):
            raise AttributeError(item)
        try:
            return self.get(item)
        except AssetNotFoundException:
            raise _Missing(item, str(self.dir_path)) from None

    def __contains__(self, item):
        try:
            self.get(getattr(item, "filename", item))
        except AssetNotFoundException:
            return False
        return True

    def __iter__(self):
        return (self._item(name) for name in self.files)

    def __len__(self):
        return len(self.files)

    def __repr__(self):
        return "Assets(" + str(self.dir_path) + ")"
