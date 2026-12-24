import base64
import _ayu

LAYOUT_BASIC = 0
LAYOUT_RAQM = 1


class Layout:
    BASIC = 0
    RAQM = 1


_cache = {}


def _load(spec, size):
    value = _ayu.call("pil.font", spec, float(size))
    return value


class FreeTypeFont:
    def __init__(self, font=None, size=10, index=0, encoding="", layout_engine=None):
        self.path = font
        self.size = size
        self.index = index
        self.encoding = encoding
        self.layout_engine = layout_engine
        self._spec = {}
        if font is None:
            self._spec = {"name": ""}
        else:
            data = None
            name = font
            if hasattr(name, "__fspath__"):
                name = name.__fspath__()
            if isinstance(name, (bytes, bytearray)) and not isinstance(font, str):
                data = bytes(name)
            elif isinstance(name, str):
                import _ayu_fs
                if _ayu_fs.exists(name):
                    data = _ayu_fs.read_bytes(name)
                else:
                    self._spec = {"name": name.rsplit("/", 1)[-1].rsplit(".", 1)[0]}
            elif hasattr(font, "read"):
                data = font.read()
            if data is not None:
                key = "f" + str(len(data)) + "_" + str(hash(bytes(data[:256])))
                encoded = _cache.get(key)
                if encoded is None:
                    encoded = base64.b64encode(bytes(data)).decode("ascii")
                    _cache[key] = encoded
                self._spec = {"data": encoded, "key": key}
        info = _load(self._spec, size)
        if info is None:
            raise OSError("cannot open resource")
        self._id = int(info["id"])
        self._ascent = float(info.get("ascent") or size * 0.8)
        self._descent = float(info.get("descent") or size * 0.2)
        self.family = info.get("name") or ""
        self.style = "Regular"

    def getname(self):
        return (self.family, self.style)

    def getmetrics(self):
        return (int(round(self._ascent)), int(round(self._descent)))

    def _box(self, text, anchor=None, spacing=4, stroke_width=0):
        return _ayu.call("pil.textbox", self._id, str(text), float(spacing), float(stroke_width), anchor or "la")

    def getbbox(self, text, mode="", direction=None, features=None, language=None, stroke_width=0, anchor=None):
        value = self._box(text, anchor, 4, stroke_width)
        return tuple(value["bbox"])

    def getlength(self, text, mode="", direction=None, features=None, language=None):
        value = self._box(text)
        return float(value["length"])

    def getsize(self, text, direction=None, features=None, language=None, stroke_width=0):
        value = self._box(text, "la", 4, stroke_width)
        box = value["bbox"]
        return (int(box[2]), int(box[3]))

    def getsize_multiline(self, text, direction=None, spacing=4, features=None, language=None, stroke_width=0):
        value = self._box(text, "la", spacing, stroke_width)
        return (int(round(value["width"] + stroke_width * 2)), int(round(value["height"] + stroke_width * 2)))

    def getoffset(self, text):
        box = self.getbbox(text)
        return (box[0], box[1])

    def getmask(self, text, mode="", *args, **kwargs):
        from PIL import Image, ImageDraw
        box = self.getbbox(text)
        image = Image.new("L", (max(1, box[2] - box[0]), max(1, box[3] - box[1])), 0)
        ImageDraw.Draw(image).text((-box[0], -box[1]), text, fill=255, font=self)
        return image

    def font_variant(self, font=None, size=None, index=None, encoding=None, layout_engine=None):
        variant = FreeTypeFont.__new__(FreeTypeFont)
        variant.path = self.path if font is None else font
        variant.size = self.size if size is None else size
        variant.index = self.index
        variant.encoding = self.encoding
        variant.layout_engine = self.layout_engine
        if font is None:
            variant._spec = self._spec
            info = _load(variant._spec, variant.size)
            variant._id = int(info["id"])
            variant._ascent = float(info.get("ascent") or variant.size * 0.8)
            variant._descent = float(info.get("descent") or variant.size * 0.2)
            variant.family = info.get("name") or ""
            variant.style = "Regular"
            return variant
        return FreeTypeFont(variant.path, variant.size)

    def set_variation_by_name(self, name):
        return None

    def set_variation_by_axes(self, axes):
        return None

    def get_variation_names(self):
        return []

    def get_variation_axes(self):
        return []


ImageFont = FreeTypeFont


class TransposedFont:
    def __init__(self, font, orientation=None):
        self.font = font
        self.orientation = orientation

    def __getattr__(self, name):
        return getattr(self.font, name)


def truetype(font=None, size=10, index=0, encoding="", layout_engine=None):
    return FreeTypeFont(font, size, index, encoding, layout_engine)


def load_default(size=None):
    return FreeTypeFont(None, 11 if size is None else size)


def load_default_imagefont():
    return FreeTypeFont(None, 11)


def load(filename):
    return FreeTypeFont(None, 11)


def load_path(filename):
    return truetype(filename, 11)
