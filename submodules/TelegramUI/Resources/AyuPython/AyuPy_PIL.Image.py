import base64
import _ayu
from PIL import UnidentifiedImageError, ImageColor

MAX_IMAGE_PIXELS = 64000000


class DecompressionBombError(Exception):
    pass


class DecompressionBombWarning(RuntimeWarning):
    pass


class _Enum(int):
    def __new__(cls, value, name):
        obj = int.__new__(cls, value)
        obj.name = name
        obj.value = value
        return obj

    def __repr__(self):
        return "<" + self.name + ": " + str(int(self)) + ">"


class Resampling:
    NEAREST = _Enum(0, "NEAREST")
    BOX = _Enum(4, "BOX")
    BILINEAR = _Enum(2, "BILINEAR")
    HAMMING = _Enum(5, "HAMMING")
    BICUBIC = _Enum(3, "BICUBIC")
    LANCZOS = _Enum(1, "LANCZOS")


class Transpose:
    FLIP_LEFT_RIGHT = _Enum(0, "FLIP_LEFT_RIGHT")
    FLIP_TOP_BOTTOM = _Enum(1, "FLIP_TOP_BOTTOM")
    ROTATE_90 = _Enum(2, "ROTATE_90")
    ROTATE_180 = _Enum(3, "ROTATE_180")
    ROTATE_270 = _Enum(4, "ROTATE_270")
    TRANSPOSE = _Enum(5, "TRANSPOSE")
    TRANSVERSE = _Enum(6, "TRANSVERSE")


class Dither:
    NONE = _Enum(0, "NONE")
    ORDERED = _Enum(1, "ORDERED")
    RASTERIZE = _Enum(2, "RASTERIZE")
    FLOYDSTEINBERG = _Enum(3, "FLOYDSTEINBERG")


class Palette:
    WEB = _Enum(0, "WEB")
    ADAPTIVE = _Enum(1, "ADAPTIVE")


class Quantize:
    MEDIANCUT = _Enum(0, "MEDIANCUT")
    MAXCOVERAGE = _Enum(1, "MAXCOVERAGE")
    FASTOCTREE = _Enum(2, "FASTOCTREE")
    LIBIMAGEQUANT = _Enum(3, "LIBIMAGEQUANT")


NEAREST = NONE = Resampling.NEAREST
BOX = Resampling.BOX
BILINEAR = LINEAR = Resampling.BILINEAR
HAMMING = Resampling.HAMMING
BICUBIC = CUBIC = Resampling.BICUBIC
LANCZOS = ANTIALIAS = Resampling.LANCZOS
FLIP_LEFT_RIGHT = Transpose.FLIP_LEFT_RIGHT
FLIP_TOP_BOTTOM = Transpose.FLIP_TOP_BOTTOM
ROTATE_90 = Transpose.ROTATE_90
ROTATE_180 = Transpose.ROTATE_180
ROTATE_270 = Transpose.ROTATE_270
TRANSPOSE = Transpose.TRANSPOSE
TRANSVERSE = Transpose.TRANSVERSE
FLOYDSTEINBERG = Dither.FLOYDSTEINBERG
ADAPTIVE = Palette.ADAPTIVE
WEB = Palette.WEB

_EXTENSIONS = {
    ".png": "PNG", ".apng": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".jpe": "JPEG", ".jfif": "JPEG",
    ".gif": "GIF", ".webp": "WEBP", ".bmp": "BMP", ".dib": "BMP", ".tif": "TIFF", ".tiff": "TIFF",
    ".heic": "HEIF", ".heif": "HEIF", ".ico": "ICO",
}
_MIMES = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp", "BMP": "image/bmp", "TIFF": "image/tiff", "HEIF": "image/heif", "ICO": "image/x-icon"}
_BANDS = {"1": ("1",), "L": ("L",), "P": ("P",), "LA": ("L", "A"), "RGB": ("R", "G", "B"), "RGBA": ("R", "G", "B", "A"), "RGBX": ("R", "G", "B", "X"), "I": ("I",), "F": ("F",)}

registered_extensions = lambda: dict(_EXTENSIONS)
OPEN = {}
SAVE = {}
EXTENSION = dict(_EXTENSIONS)
MIME = dict(_MIMES)


def _path(fp):
    if hasattr(fp, "__fspath__"):
        fp = fp.__fspath__()
    if isinstance(fp, bytes):
        fp = fp.decode("utf-8", "replace")
    return fp


def _read_source(fp):
    if isinstance(fp, (bytes, bytearray, memoryview)):
        return bytes(fp)
    fp = _path(fp)
    if isinstance(fp, str):
        import _ayu_fs
        return _ayu_fs.read_bytes(fp)
    if hasattr(fp, "read"):
        data = fp.read()
        if isinstance(data, str):
            data = data.encode("latin-1")
        return bytes(data)
    raise TypeError("expected a file path, bytes or a file object")


def _color(value, mode):
    if value is None:
        return None
    if isinstance(value, str):
        value = ImageColor.getcolor(value, mode)
    if isinstance(value, float):
        value = int(round(value))
    if isinstance(value, int):
        if mode in ("RGB", "RGBA", "RGBX", "P"):
            if mode == "P":
                return [value, value, value, 255]
            return [(value) & 255, (value >> 8) & 255, (value >> 16) & 255, ((value >> 24) & 255) if mode == "RGBA" else 255]
        return [value]
    if isinstance(value, (tuple, list)):
        values = [int(round(v)) for v in value]
        if mode == "RGBA" and len(values) == 3:
            values.append(255)
        return values
    return None


def _call(method, *args):
    try:
        return _ayu.call(method, *args)
    except RuntimeError as error:
        text = str(error)
        if "cannot identify" in text:
            raise UnidentifiedImageError(text)
        if "out of range" in text:
            raise IndexError(text)
        if "closed" in text:
            raise ValueError("Operation on closed image")
        raise OSError(text)


def _wrap(info, base=None):
    image = Image()
    image._apply(info)
    if base is not None:
        image.info = dict(base.info)
    return image


class _PixelAccess:
    def __init__(self, image):
        self._image = image

    def __getitem__(self, xy):
        return self._image.getpixel(xy)

    def __setitem__(self, xy, value):
        self._image.putpixel(xy, value)


class Image:
    format = None
    format_description = None

    def __init__(self):
        self._id = None
        self._size = (0, 0)
        self.mode = ""
        self.info = {}
        self.format = None
        self.readonly = 0
        self.palette = None
        self.filename = ""
        self.n_frames = 1
        self.is_animated = False
        self._frame = 0
        self._source = None
        self._orientation = 1

    def _apply(self, info):
        self._id = int(info["id"])
        self._size = (int(info["w"]), int(info["h"]))
        self.mode = str(info["mode"])

    def _ensure(self):
        if self._id is None:
            raise ValueError("Operation on closed image")
        return self._id

    @property
    def size(self):
        return self._size

    @property
    def width(self):
        return self._size[0]

    @property
    def height(self):
        return self._size[1]

    def getbands(self):
        return _BANDS.get(self.mode, ("R", "G", "B", "A"))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def __repr__(self):
        return "<PIL.Image.Image image mode=" + self.mode + " size=" + str(self.width) + "x" + str(self.height) + ">"

    def __eq__(self, other):
        if not isinstance(other, Image):
            return False
        return self.mode == other.mode and self.size == other.size and self.tobytes() == other.tobytes()

    def close(self):
        if self._id is not None:
            try:
                _ayu.call("pil.free", self._id)
            except Exception:
                pass
        self._id = None

    def load(self):
        self._ensure()
        return _PixelAccess(self)

    def verify(self):
        self._ensure()
        return None

    def seek(self, frame):
        if frame == self._frame:
            return
        if frame < 0 or frame >= self.n_frames or self._source is None:
            raise EOFError("no more images in file")
        info = _call("pil.decode", self._source, frame)
        old = self._id
        self._apply(info)
        self._frame = frame
        if old is not None:
            try:
                _ayu.call("pil.free", old)
            except Exception:
                pass

    def tell(self):
        return self._frame

    def copy(self):
        return _wrap(_call("pil.copy", self._ensure()), self)

    __copy__ = copy

    def convert(self, mode=None, matrix=None, dither=None, palette=None, colors=256):
        if mode is None or mode == self.mode:
            return self.copy()
        return _wrap(_call("pil.convert", self._ensure(), mode), self)

    def quantize(self, colors=256, method=None, kmeans=0, palette=None, dither=None):
        return self.copy()

    def resize(self, size, resample=None, box=None, reducing_gap=None):
        width, height = int(size[0]), int(size[1])
        source = self
        if box is not None:
            source = self.crop(tuple(int(round(v)) for v in box))
        resample = BICUBIC if resample is None else int(resample)
        return _wrap(_call("pil.resize", source._ensure(), width, height, resample), self)

    def reduce(self, factor, box=None):
        if isinstance(factor, (tuple, list)):
            fx, fy = factor
        else:
            fx = fy = factor
        return self.resize((max(1, self.width // fx), max(1, self.height // fy)), BOX, box)

    def thumbnail(self, size, resample=BICUBIC, reducing_gap=2.0):
        width, height = self.size
        max_w, max_h = int(size[0]), int(size[1])
        if width <= max_w and height <= max_h:
            return None
        ratio = min(float(max_w) / width, float(max_h) / height)
        new_size = (max(1, int(round(width * ratio))), max(1, int(round(height * ratio))))
        result = _call("pil.resize", self._ensure(), new_size[0], new_size[1], int(resample))
        self._replace(result)
        return None

    def _replace(self, info):
        old = self._id
        self._apply(info)
        if old is not None and old != self._id:
            try:
                _ayu.call("pil.free", old)
            except Exception:
                pass

    def crop(self, box=None):
        if box is None:
            return self.copy()
        left, top, right, bottom = [int(round(v)) for v in box]
        return _wrap(_call("pil.crop", self._ensure(), left, top, right, bottom), self)

    def transpose(self, method):
        return _wrap(_call("pil.transpose", self._ensure(), int(method)), self)

    def rotate(self, angle, resample=NEAREST, expand=0, center=None, translate=None, fillcolor=None):
        angle = float(angle) % 360.0
        if angle == 0 and not translate:
            return self.copy()
        if angle in (90.0, 180.0, 270.0) and (expand or angle == 180.0) and center is None and not translate:
            method = {90.0: ROTATE_90, 180.0: ROTATE_180, 270.0: ROTATE_270}[angle]
            return self.transpose(method)
        return _wrap(_call("pil.rotate", self._ensure(), angle, bool(expand), _color(fillcolor, self.mode), int(resample)), self)

    def paste(self, im, box=None, mask=None):
        if isinstance(box, Image) and mask is None:
            mask = box
            box = None
        x = y = 0
        width = height = None
        if box is not None:
            if len(box) == 2:
                x, y = int(box[0]), int(box[1])
            else:
                x, y = int(box[0]), int(box[1])
                width, height = int(box[2]) - x, int(box[3]) - y
        mask_id = mask._ensure() if isinstance(mask, Image) else None
        if isinstance(im, Image):
            if im.mode != self.mode and self.mode in ("L", "1", "RGB"):
                pass
            result = _call("pil.paste", self._ensure(), im._ensure(), x, y, mask_id)
        else:
            if box is None:
                width, height = self.size
            elif width is None and mask is not None:
                width, height = mask.size
            elif width is None:
                width, height = self.width - x, self.height - y
            color = _color(im, self.mode) or [0, 0, 0, 255]
            if len(color) == 1:
                color = [color[0], color[0], color[0], 255]
            elif len(color) == 3:
                color = color + [255]
            result = _call("pil.paste", self._ensure(), color, x, y, mask_id, width, height)
        self._apply(result)

    def alpha_composite(self, im, dest=(0, 0), source=(0, 0)):
        if source and tuple(source) != (0, 0):
            if len(source) == 2:
                im = im.crop((source[0], source[1], im.width, im.height))
            else:
                im = im.crop(tuple(source))
        self._apply(_call("pil.alphaComposite", self._ensure(), im._ensure(), int(dest[0]), int(dest[1])))

    def putalpha(self, alpha):
        if isinstance(alpha, Image):
            result = _call("pil.putalpha", self._ensure(), alpha._ensure(), None)
        else:
            result = _call("pil.putalpha", self._ensure(), None, int(alpha))
        self._apply(result)

    def getchannel(self, channel):
        bands = self.getbands()
        if isinstance(channel, str):
            index = bands.index(channel)
        else:
            index = int(channel)
        if self.mode in ("L", "LA") and index == 1:
            index = 3
        return _wrap(_call("pil.channel", self._ensure(), index))

    def split(self):
        if self.mode in ("L", "1", "P", "I", "F"):
            return (self.copy(),)
        if self.mode == "LA":
            return (self.getchannel(0), self.getchannel(1))
        count = 4 if self.mode == "RGBA" else 3
        return tuple(_wrap(_call("pil.channel", self._ensure(), i)) for i in range(count))

    def getpixel(self, xy):
        x, y = int(xy[0]), int(xy[1])
        if x < 0:
            x += self.width
        if y < 0:
            y += self.height
        value = _call("pil.getpixel", self._ensure(), x, y)
        if self.mode in ("L", "1", "P", "I", "F"):
            return value[0]
        if self.mode == "LA":
            return (value[0], value[3])
        if self.mode == "RGB":
            return tuple(value[:3])
        return tuple(value)

    def putpixel(self, xy, value):
        _call("pil.putpixel", self._ensure(), int(xy[0]), int(xy[1]), _color(value, self.mode))

    def getdata(self, band=None):
        raw = self.tobytes()
        channels = len(self.getbands()) if self.mode not in ("1", "P") else 1
        out = []
        if channels == 1:
            out = list(raw)
        else:
            for i in range(0, len(raw), channels):
                out.append(tuple(raw[i:i + channels]))
        if band is not None:
            return [p[band] if isinstance(p, tuple) else p for p in out]
        return out

    def putdata(self, data, scale=1.0, offset=0.0):
        channels = len(self.getbands()) if self.mode not in ("1", "P") else 1
        buffer = bytearray()
        for item in data:
            if isinstance(item, (tuple, list)):
                values = list(item)
            else:
                values = [item]
            values = [max(0, min(255, int(round(v * scale + offset)))) for v in values]
            while len(values) < channels:
                values.append(255 if len(values) == 3 else values[-1])
            buffer.extend(values[:channels])
        self._replace(_call("pil.frombytes", self.mode, self.width, self.height, base64.b64encode(bytes(buffer)).decode("ascii")))

    def tobytes(self, encoder_name="raw", *args):
        mode = self.mode
        if args and isinstance(args[0], str):
            mode = args[0]
        return base64.b64decode(_call("pil.tobytes", self._ensure(), mode))

    def frombytes(self, data, decoder_name="raw", *args):
        self._replace(_call("pil.frombytes", self.mode, self.width, self.height, base64.b64encode(bytes(data)).decode("ascii")))

    def point(self, lut, mode=None):
        if callable(lut):
            table = [max(0, min(255, int(round(lut(i))))) for i in range(256)]
            bands = len(self.getbands())
            lut = table * bands
        else:
            lut = list(lut)
        bands = len(self.getbands()) if self.mode not in ("1", "P") else 1
        raw = bytearray(self.tobytes())
        size = len(lut)
        for i in range(len(raw)):
            band = i % bands
            index = band * 256 + raw[i]
            if index < size:
                raw[i] = max(0, min(255, int(lut[index])))
            elif raw[i] < size:
                raw[i] = max(0, min(255, int(lut[raw[i]])))
        target_mode = mode or self.mode
        if target_mode == "1":
            target_mode = "L"
        return _wrap(_call("pil.frombytes", self.mode, self.width, self.height, base64.b64encode(bytes(raw)).decode("ascii"))).convert(target_mode) if target_mode != self.mode else _wrap(_call("pil.frombytes", self.mode, self.width, self.height, base64.b64encode(bytes(raw)).decode("ascii")), self)

    def getbbox(self, alpha_only=True):
        value = _call("pil.getbbox", self._ensure(), bool(alpha_only))
        if value is None:
            return None
        return tuple(int(v) for v in value)

    def getextrema(self):
        low, high = _call("pil.extrema", self._ensure())
        if self.mode in ("L", "1", "P"):
            return (low[0], high[0])
        if self.mode == "LA":
            return ((low[0], high[0]), (low[3], high[3]))
        count = 4 if self.mode == "RGBA" else 3
        return tuple((low[i], high[i]) for i in range(count))

    def histogram(self, mask=None, extrema=None):
        bins = _call("pil.histogram", self._ensure())
        if self.mode in ("L", "1", "P"):
            return bins[:256]
        if self.mode == "LA":
            return bins[:256] + bins[768:1024]
        if self.mode == "RGB":
            return bins[:768]
        return bins

    def getcolors(self, maxcolors=256):
        counts = {}
        for pixel in self.getdata():
            counts[pixel] = counts.get(pixel, 0) + 1
            if len(counts) > maxcolors:
                return None
        return [(count, color) for color, count in counts.items()]

    def filter(self, filter):
        if isinstance(filter, type):
            filter = filter()
        name = getattr(filter, "name", None) or type(filter).__name__
        radius = getattr(filter, "radius", None)
        if radius is None:
            radius = getattr(filter, "size", 3) / 2.0
        if isinstance(radius, (tuple, list)):
            radius = max(radius)
        extra = getattr(filter, "percent", 150)
        return _wrap(_call("pil.filter", self._ensure(), name, float(radius), float(extra)), self)

    def effect_spread(self, distance):
        return self.copy()

    def getexif(self):
        return Exif({274: self._orientation} if self._orientation != 1 else {})

    def save(self, fp, format=None, **params):
        target = _path(fp)
        if format is None:
            name = target if isinstance(target, str) else getattr(fp, "name", "")
            name = str(name or "").lower()
            for ext, fmt in _EXTENSIONS.items():
                if name.endswith(ext):
                    format = fmt
                    break
        if format is None:
            if isinstance(target, str):
                raise ValueError("unknown file extension: " + target)
            format = self.format or "PNG"
        format = str(format).upper()
        quality = params.get("quality", 75)
        if quality == "keep" or not isinstance(quality, (int, float)):
            quality = 90
        if params.get("lossless"):
            quality = 100
        source = self
        if format == "JPEG" and self.mode in ("RGBA", "LA", "P"):
            raise OSError("cannot write mode " + self.mode + " as JPEG")
        result = _call("pil.encode", source._ensure(), format, float(quality))
        data = base64.b64decode(result["data"])
        if isinstance(target, str):
            import _ayu_fs
            _ayu_fs.write_bytes(target, data)
        elif hasattr(fp, "write"):
            fp.write(data)
        else:
            raise TypeError("cannot save to " + repr(fp))

    def show(self, title=None):
        return None

    def toqimage(self):
        raise NotImplementedError("Qt is not available")

    def __getstate__(self):
        return [self.info, self.mode, self.size, self.tobytes()]

    def __setstate__(self, state):
        info, mode, size, data = state
        self.__init__()
        self.info = info
        self._apply(_call("pil.frombytes", mode, size[0], size[1], base64.b64encode(bytes(data)).decode("ascii")))


class Exif(dict):
    def get_ifd(self, tag):
        return {}

    def tobytes(self, offset=8):
        return b""


def new(mode, size, color=0):
    width, height = int(size[0]), int(size[1])
    if mode == "P":
        mode = "RGB"
    return _wrap(_call("pil.new", mode, width, height, _color(color, mode)))


def open(fp, mode="r", formats=None):
    if mode != "r":
        raise ValueError("bad mode " + repr(mode))
    try:
        data = _read_source(fp)
    except FileNotFoundError:
        raise
    if not data:
        raise UnidentifiedImageError("cannot identify image file " + repr(fp))
    source = base64.b64encode(data).decode("ascii")
    info = _call("pil.decode", source, 0)
    image = Image()
    image._apply(info)
    image.format = info.get("format")
    image.format_description = image.format
    image.n_frames = int(info.get("frames") or 1)
    image.is_animated = image.n_frames > 1
    image._orientation = int(info.get("orientation") or 1)
    if image.is_animated:
        image._source = source
    name = _path(fp)
    if isinstance(name, str):
        image.filename = name
    elif hasattr(fp, "name"):
        image.filename = str(getattr(fp, "name"))
    return image


def frombytes(mode, size, data, decoder_name="raw", *args):
    return _wrap(_call("pil.frombytes", mode, int(size[0]), int(size[1]), base64.b64encode(bytes(data)).decode("ascii")))


frombuffer = frombytes


def merge(mode, bands):
    return _wrap(_call("pil.merge", mode, [band._ensure() for band in bands]))


def blend(im1, im2, alpha):
    return _wrap(_call("pil.blend", im1._ensure(), im2._ensure(), float(alpha)), im1)


def composite(image1, image2, mask):
    return _wrap(_call("pil.composite", image1._ensure(), image2._ensure(), mask._ensure()), image1)


def alpha_composite(im1, im2):
    out = im1.copy()
    out.alpha_composite(im2)
    return out


def eval(image, *args):
    return image.point(args[0])


def linear_gradient(mode):
    data = bytes(bytearray(y for y in range(256) for _ in range(256)))
    return frombytes("L", (256, 256), data).convert(mode)


def radial_gradient(mode):
    import math
    data = bytearray()
    for y in range(256):
        for x in range(256):
            d = math.sqrt((x - 127.5) ** 2 + (y - 127.5) ** 2) * 2.0
            data.append(max(0, min(255, int(d))))
    return frombytes("L", (256, 256), bytes(data)).convert(mode)


def init():
    return True


def preinit():
    return None


def register_open(*args, **kwargs):
    return None


def register_save(*args, **kwargs):
    return None


def register_extension(id, extension):
    _EXTENSIONS[extension.lower()] = id.upper()


def register_mime(id, mimetype):
    _MIMES[id.upper()] = mimetype


def getmodebands(mode):
    return len(_BANDS.get(mode, ("R", "G", "B")))


def isImageType(t):
    return isinstance(t, Image)
