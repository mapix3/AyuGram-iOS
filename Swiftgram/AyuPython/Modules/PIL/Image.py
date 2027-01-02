import base64
import bisect
import collections
import heapq
import itertools
import operator
import struct
import sys
import threading
import time
import _ayu
from PIL import UnidentifiedImageError, ImageColor, ImagePalette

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
ORDERED = Dither.ORDERED
RASTERIZE = Dither.RASTERIZE
ADAPTIVE = Palette.ADAPTIVE
WEB = Palette.WEB
MEDIANCUT = Quantize.MEDIANCUT
MAXCOVERAGE = Quantize.MAXCOVERAGE
FASTOCTREE = Quantize.FASTOCTREE
LIBIMAGEQUANT = Quantize.LIBIMAGEQUANT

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


_sweeper = threading.Lock()
_GRACE = 2.0
_HEAP = 48 * 1024 * 1024
_LITTLE = sys.byteorder == "little"
_CELL5 = bytes(value & 248 for value in range(256))
_CELL6 = bytes(value & 252 for value in range(256))
_SOLID = bytes(0 if value < 128 else 255 for value in range(256))
_FORMATS = {size: ("{:0" + str(size) + "b}").format for size in range(2, 13)}
_BAND = tuple(operator.itemgetter(index) for index in range(5))
_GIF_OPTIONS = ("transparency", "duration", "loop", "disposal", "comment", "background")


def _purge(space):
    state = space.__dict__
    trash = state.get("pil_trash")
    if not trash or not _sweeper.acquire(False):
        return
    try:
        limit = time.monotonic() - _GRACE
        while trash and (trash[0][0] <= limit or state.get("pil_waste", 0) > _HEAP):
            moment, identifier, weight = trash.popleft()
            state["pil_waste"] = max(0, state.get("pil_waste", 0) - weight)
            try:
                _ayu.call("pil.free", identifier)
            except Exception:
                pass
        if not trash:
            state["pil_waste"] = 0
    finally:
        _sweeper.release()


def _watch(space):
    state = space.__dict__
    if not state.get("pil_watch"):
        state["pil_watch"] = True
        space.worker("pil").post(_flush, (space,), _GRACE + 0.5)


def _flush(space):
    state = space.__dict__
    state["pil_watch"] = False
    if space.closed:
        return
    with _ayu.using(space):
        _purge(space)
    if state.get("pil_trash"):
        _watch(space)


def _sweep():
    space = _ayu.current()
    if space.closed:
        return
    _purge(space)
    _watch(space)


def _call(method, *args):
    _sweep()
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


def _wrap(info, base=None, indexed=False):
    image = Image()
    if indexed and base is not None and base.palette is not None:
        image.palette = base.palette.copy()
    image._apply(info)
    if base is not None:
        image.info = dict(base.info)
    return image


def _pack(data):
    return base64.b64encode(data).decode("ascii")


def _unpack(key):
    if _LITTLE:
        return key & 255, key >> 8 & 255, key >> 16 & 255
    return key >> 24 & 255, key >> 16 & 255, key >> 8 & 255


def _indexed(data, size, palette, info=None):
    image = Image()
    image.palette = palette
    image._apply(_call("pil.frombytes", "L", int(size[0]), int(size[1]), _pack(data)))
    if info:
        image.info = dict(info)
    return image


def _pixels(image):
    data = bytearray(base64.b64decode(_call("pil.tobytes", image._ensure(), "RGBA")))
    veil = None
    if image.mode in ("RGBA", "LA"):
        veil = bytes(data[3::4])
        data[3::4] = b"\xff" * len(veil)
    return data, veil


def _veiled(data, veil):
    solid = veil.translate(_SOLID)
    if 0 not in solid:
        return data, False
    cover = bytearray(len(data))
    for band in range(4):
        cover[band::4] = solid
    size = len(data)
    return bytearray((int.from_bytes(data, "little") & int.from_bytes(cover, "little")).to_bytes(size, "little")), True


def _tables(palette, info=None):
    step = 4 if palette.mode == "RGBA" else 3
    data = bytes(palette.palette)
    size = min(256, len(data) // step)
    bands = []
    for band in range(3):
        table = bytearray(range(256))
        table[:size] = data[band:size * step:step]
        bands.append(bytes(table))
    alpha = bytearray(b"\xff" * 256)
    if step == 4:
        alpha[:size] = data[3:size * step:step]
    mark = (info or {}).get("transparency")
    if isinstance(mark, (bytes, bytearray)):
        alpha[:min(256, len(mark))] = bytes(mark)[:256]
    elif isinstance(mark, int) and not isinstance(mark, bool) and 0 <= mark < 256:
        alpha[mark] = 0
    return bands, bytes(alpha)


def _colors(palette):
    bands, _ = _tables(palette)
    step = 4 if palette.mode == "RGBA" else 3
    size = min(256, len(palette.palette) // step)
    return bands[0][:size], bands[1][:size], bands[2][:size]


def _clear(info):
    mark = (info or {}).get("transparency")
    if isinstance(mark, (bytes, bytearray)):
        return bytes(mark).find(b"\0") if b"\0" in bytes(mark)[:256] else None
    if isinstance(mark, int) and not isinstance(mark, bool) and 0 <= mark < 256:
        return mark
    return None


class _Finder:
    def __init__(self, reds, greens, blues):
        self.reds, self.greens, self.blues = list(reds), list(greens), list(blues)
        self.red, self.green, self.blue = {}, {}, {}
        if not self.reds:
            raise ValueError("the palette is empty")

    def __call__(self, r, g, b):
        first = self.red.get(r)
        if first is None:
            first = self.red[r] = [(r - value) * (r - value) for value in self.reds]
        second = self.green.get(g)
        if second is None:
            second = self.green[g] = [(g - value) * (g - value) for value in self.greens]
        third = self.blue.get(b)
        if third is None:
            third = self.blue[b] = [(b - value) * (b - value) for value in self.blues]
        total = list(map(operator.add, map(operator.add, first, second), third))
        return total.index(min(total))


def _match(data, count, finder):
    used = memoryview(data).cast("I")
    shift = 0
    if count > 65536:
        coarse = data.translate(_CELL6)
        cells = memoryview(coarse).cast("I")
        known = set(cells)
        if len(known) > 1024:
            used, shift = cells, 2
        else:
            known = set(used)
    else:
        known = set(used)
    table = {}
    for key in known:
        r, g, b = _unpack(key)
        table[key] = finder(r + shift, g + shift, b + shift)
    return bytes(map(table.__getitem__, used))


def _diffuse(data, width, height, finder, reds, greens, blues):
    out = bytearray(width * height)
    known = {}
    ahead = [[0] * (width + 2) for _ in range(3)]
    at = 0
    for row in range(height):
        here, ahead = ahead, [[0] * (width + 2) for _ in range(3)]
        hr, hg, hb = here
        nr, ng, nb = ahead
        for column in range(width):
            base = at * 4
            r = data[base] + (hr[column + 1] + 8 >> 4)
            g = data[base + 1] + (hg[column + 1] + 8 >> 4)
            b = data[base + 2] + (hb[column + 1] + 8 >> 4)
            r = 0 if r < 0 else 255 if r > 255 else r
            g = 0 if g < 0 else 255 if g > 255 else g
            b = 0 if b < 0 else 255 if b > 255 else b
            key = (r & 252) << 16 | (g & 252) << 8 | (b & 252)
            index = known.get(key)
            if index is None:
                index = known[key] = finder((r & 252) | 2, (g & 252) | 2, (b & 252) | 2)
            out[at] = index
            er, eg, eb = r - reds[index], g - greens[index], b - blues[index]
            hr[column + 2] += er * 7
            hg[column + 2] += eg * 7
            hb[column + 2] += eb * 7
            nr[column] += er * 3
            ng[column] += eg * 3
            nb[column] += eb * 3
            nr[column + 1] += er * 5
            ng[column + 1] += eg * 5
            nb[column + 1] += eb * 5
            nr[column + 2] += er
            ng[column + 2] += eg
            nb[column + 2] += eb
            at += 1
    return bytes(out)


def _split(entries, colors):
    order = itertools.count()
    heap = []
    settled = []

    def push(box):
        spans = [max(map(_BAND[axis], box)) - min(map(_BAND[axis], box)) for axis in range(3)]
        span = max(spans)
        if len(box) < 2 or span <= 0:
            settled.append(box)
        else:
            heapq.heappush(heap, (-span * sum(map(_BAND[3], box)), next(order), spans.index(span), box))

    push(entries)
    while heap and len(heap) + len(settled) < colors:
        axis, box = heapq.heappop(heap)[2:]
        box.sort(key=_BAND[axis])
        sums = list(itertools.accumulate(map(_BAND[3], box)))
        cut = max(1, min(len(box) - 1, bisect.bisect_left(sums, sums[-1] / 2.0) + 1))
        push(box[:cut])
        push(box[cut:])
    return settled + [item[3] for item in heap]


def _adaptive(data, count, colors, blank=False):
    exact = count <= 65536
    used = memoryview(data).cast("I")
    if exact:
        found = collections.Counter(used)
    else:
        coarse = data.translate(_CELL5)
        cells = memoryview(coarse).cast("I")
        found = collections.Counter(cells)
        if len(found) <= colors:
            exact = True
            found = collections.Counter(used)
        else:
            used = cells
    hidden = bool(found.pop(0, 0)) if blank else False
    room = max(1, colors - (1 if hidden else 0))
    palette = bytearray()
    table = {}
    if len(found) <= room:
        for index, (key, _) in enumerate(sorted(found.items(), key=lambda item: (-item[1], item[0]))):
            palette.extend(_unpack(key))
            table[key] = index
    else:
        if exact:
            cells = {}
            for key, amount in found.items():
                r, g, b = _unpack(key)
                cell = cells.get(key & 0xF8F8F8F8)
                if cell is None:
                    cells[key & 0xF8F8F8F8] = [r * amount, g * amount, b * amount, amount, [key]]
                else:
                    cell[0] += r * amount
                    cell[1] += g * amount
                    cell[2] += b * amount
                    cell[3] += amount
                    cell[4].append(key)
            entries = [(cell[0] / cell[3], cell[1] / cell[3], cell[2] / cell[3], cell[3], cell[4]) for cell in cells.values()]
        else:
            entries = []
            for key, amount in found.items():
                r, g, b = _unpack(key)
                entries.append((r + 4, g + 4, b + 4, amount, (key,)))
        boxes = _split(entries, room)
        boxes.sort(key=lambda box: -sum(map(_BAND[3], box)))
        for index, box in enumerate(boxes):
            weight = float(sum(map(_BAND[3], box)))
            for band in range(3):
                palette.append(max(0, min(255, int(sum(entry[band] * entry[3] for entry in box) / weight + 0.5))))
            for entry in box:
                for key in entry[4]:
                    table[key] = index
    mark = None
    if hidden:
        mark = len(palette) // 3
        table[0] = mark
    return bytes(palette), bytes(map(table.__getitem__, used)), mark


def _nearest(data, width, height, new_width, new_height):
    columns = [min(width - 1, int((x + 0.5) * width / new_width)) for x in range(new_width)]
    pick = operator.itemgetter(*columns) if new_width > 1 else None
    rows = []
    known = {}
    for y in range(new_height):
        source = min(height - 1, int((y + 0.5) * height / new_height))
        row = known.get(source)
        if row is None:
            line = data[source * width:(source + 1) * width]
            row = known[source] = bytes(pick(line)) if pick is not None else bytes((line[columns[0]],))
        rows.append(row)
    return b"".join(rows)


def _web():
    palette = bytearray(30)
    for blue in range(6):
        for green in range(6):
            for red in range(6):
                palette.extend((red * 51, green * 51, blue * 51))
    return bytes(palette)


def _lzw(data, bits):
    wipe = 1 << bits
    stop = wipe + 1
    size = bits + 1
    limit = 1 << size
    following = stop + 1
    write = _FORMATS[size]
    out = [write(wipe)]
    if not data:
        out.append(write(stop))
    else:
        table = {}
        prefix = data[0]
        for value in memoryview(data)[1:]:
            key = prefix << 8 | value
            found = table.get(key)
            if found is not None:
                prefix = found
                continue
            out.append(write(prefix))
            if following == 4096:
                out.append(write(wipe))
                table = {}
                size = bits + 1
                limit = 1 << size
                following = stop + 1
                write = _FORMATS[size]
            else:
                table[key] = following
                following += 1
                if following > limit:
                    size += 1
                    limit <<= 1
                    write = _FORMATS[size]
            prefix = value
        out.append(write(prefix))
        out.append(write(stop))
    out.reverse()
    stream = "".join(out)
    return int(stream, 2).to_bytes((len(stream) + 7) // 8, "little")


def _blocks(data):
    parts = []
    for start in range(0, len(data), 255):
        chunk = data[start:start + 255]
        parts.append(bytes((len(chunk),)))
        parts.append(chunk)
    parts.append(b"\0")
    return b"".join(parts)


def _bounds(data, width, height, blank):
    one = bytes((blank,))
    empty = one * width
    top = 0
    while top < height and data[top * width:(top + 1) * width] == empty:
        top += 1
    if top == height:
        return None
    bottom = height
    while data[(bottom - 1) * width:bottom * width] == empty:
        bottom -= 1
    left, right = width, 0
    for row in range(top, bottom):
        line = data[row * width:(row + 1) * width]
        kept = line.lstrip(one)
        if kept:
            left = min(left, width - len(kept))
            right = max(right, len(line.rstrip(one)))
    return left, top, right, bottom


def _swatch(palette, need):
    bits = max(1, (max(2, need) - 1).bit_length())
    size = 1 << bits
    table = bytearray(value for index in range(size) for value in (index & 255, index & 255, index & 255))
    kept = min(len(palette) // 3, size) * 3
    table[:kept] = palette[:kept]
    return bits, bytes(table)


def _still(image, forced):
    if image.palette is not None:
        reds, greens, blues = _colors(image.palette)
        palette = bytearray(len(reds) * 3)
        palette[0::3], palette[1::3], palette[2::3] = reds, greens, blues
        mark = forced if forced is not None else _clear(image.info)
        return {"data": image._indices(), "size": image.size, "palette": bytes(palette), "clear": mark}
    if image.mode in ("L", "1"):
        return {"data": image.tobytes(), "size": image.size, "palette": b"", "clear": forced if forced is not None else _clear(image.info)}
    data, veil = _pixels(image)
    hidden = False
    if veil is not None:
        data, hidden = _veiled(data, veil)
    palette, indices, mark = _adaptive(data, image.width * image.height, 256, hidden)
    return {"data": indices, "size": image.size, "palette": palette, "clear": mark if mark is not None else forced}


def _each(value, index, fallback=None):
    if isinstance(value, (list, tuple)):
        value = value[index] if index < len(value) else (value[-1] if value else None)
    return fallback if value is None else value


def _animation(first, params):
    sources = [first]
    if params.get("save_all"):
        sources.extend(params.get("append_images") or ())
    forced = params.get("transparency")
    if isinstance(forced, (bytes, bytearray)):
        forced = _clear({"transparency": forced})
    frames = []
    for source in sources:
        if not isinstance(source, Image):
            raise TypeError("append_images must hold images")
        steps = int(getattr(source, "n_frames", 1) or 1) if params.get("save_all") else 1
        rest = source.tell()
        for step in range(steps):
            if steps > 1:
                source.seek(step)
            frame = _still(source, forced)
            index = len(frames)
            frame["pause"] = float(_each(params.get("duration"), index, source.info.get("duration") or first.info.get("duration") or 0) or 0)
            frame["after"] = int(_each(params.get("disposal"), index, source.info.get("disposal") or first.info.get("disposal") or 0) or 0) & 7
            frames.append(frame)
        if steps > 1:
            source.seek(rest)
    kept = [frames[0]]
    for frame in frames[1:]:
        last = kept[-1]
        if all(frame[name] == last[name] for name in ("data", "size", "palette", "clear")):
            last["pause"] += frame["pause"]
        else:
            kept.append(frame)
    return kept


def _gif(first, params):
    frames = _animation(first, params)
    loop = params["loop"] if "loop" in params else first.info.get("loop")
    note = params["comment"] if "comment" in params else first.info.get("comment")
    if isinstance(note, str):
        note = note.encode("utf-8", "replace")
    ground = params["background"] if "background" in params else first.info.get("background", 0)
    ground = ground if isinstance(ground, int) and not isinstance(ground, bool) and 0 <= ground < 256 else 0
    width, height = frames[0]["size"]

    def need(frame):
        return max(len(frame["palette"]) // 3, (max(frame["data"]) if frame["data"] else 0) + 1, (frame["clear"] if frame["clear"] is not None else 0) + 1)

    bits, shared = _swatch(frames[0]["palette"], max(need(frames[0]), ground + 1))
    rich = len(frames) > 1 or loop is not None or bool(note) or any(frame["clear"] is not None or frame["pause"] or frame["after"] for frame in frames)
    out = [b"GIF89a" if rich else b"GIF87a", struct.pack("<HHBBB", width, height, 0xF0 | (bits - 1), ground, 0), shared]
    if loop is not None:
        out.append(b"!\xff\x0bNETSCAPE2.0\x03\x01" + struct.pack("<H", max(0, min(65535, int(loop)))) + b"\0")
    if note:
        out.append(b"!\xfe" + _blocks(bytes(note)))
    blank = True
    for index, frame in enumerate(frames):
        data = frame["data"]
        wide, tall = frame["size"]
        left = top = 0
        mark = frame["clear"]
        if index and blank and mark is not None and (wide, tall) == (width, height):
            box = _bounds(data, wide, tall, mark)
            if box is None:
                data, wide, tall = bytes((mark,)), 1, 1
            elif box != (0, 0, wide, tall):
                left, top = box[0], box[1]
                data = b"".join(data[row * wide + box[0]:row * wide + box[2]] for row in range(box[1], box[3]))
                wide, tall = box[2] - box[0], box[3] - box[1]
        blank = blank and frame["after"] == 2
        pause = max(0, min(65535, int(frame["pause"] / 10)))
        if mark is not None or pause or frame["after"]:
            out.append(b"!\xf9\x04" + bytes((frame["after"] << 2 | (1 if mark is not None else 0),)) + struct.pack("<H", pause) + bytes((mark or 0,)) + b"\0")
        own, local = _swatch(frame["palette"], need(frame))
        if own <= bits and shared[:len(local)] == local:
            out.append(b"," + struct.pack("<HHHHB", left, top, wide, tall, 0))
            depth = bits
        else:
            out.append(b"," + struct.pack("<HHHHB", left, top, wide, tall, 0x80 | (own - 1)))
            out.append(local)
            depth = own
        depth = max(2, depth)
        out.append(bytes((depth,)))
        out.append(_blocks(_lzw(data, depth)))
    out.append(b";")
    return b"".join(out)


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
    _id = None
    _space = None

    def __init__(self):
        self._id = None
        self._space = None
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

    def __del__(self):
        try:
            identifier, space = self._id, self._space
            if identifier is not None and space is not None and not space.closed:
                self._id = None
                weight = self._size[0] * self._size[1] * 4
                trash = space.__dict__.get("pil_trash")
                if trash is None:
                    trash = space.__dict__.setdefault("pil_trash", collections.deque())
                trash.append((time.monotonic(), identifier, weight))
                space.__dict__["pil_waste"] = space.__dict__.get("pil_waste", 0) + weight
        except Exception:
            pass

    def _apply(self, info):
        self._id = int(info["id"])
        self._space = _ayu.current()
        self._size = (int(info["w"]), int(info["h"]))
        self.mode = "P" if self.palette is not None else str(info["mode"])

    def _ensure(self):
        if self._id is None:
            raise ValueError("Operation on closed image")
        return self._id

    def _kind(self):
        return "L" if self.palette is not None else self.mode

    def _indices(self):
        return base64.b64decode(_call("pil.tobytes", self._ensure(), "L"))

    def _morph(self, other):
        self.palette = other.palette
        self._replace({"id": other._ensure(), "w": other.width, "h": other.height, "mode": other.mode})
        other._id = None

    def _index(self, color):
        if isinstance(color, str):
            color = ImageColor.getrgb(color)
        if isinstance(color, float):
            color = int(round(color))
        if isinstance(color, (tuple, list)):
            if len(color) == 1:
                return int(color[0]) & 255
            return self.palette.getcolor(tuple(int(value) for value in color), self)
        return int(color or 0) & 255

    def _expand(self, alpha):
        bands, veil = _tables(self.palette, self.info)
        data = self._indices()
        step = 4 if alpha else 3
        out = bytearray(len(data) * step)
        for band in range(3):
            out[band::step] = data.translate(bands[band])
        if alpha:
            out[3::4] = data.translate(veil)
        image = _wrap(_call("pil.frombytes", "RGBA" if alpha else "RGB", self.width, self.height, _pack(out)), self)
        image.info.pop("transparency", None)
        return image

    def _reduce(self, palette, dither=None):
        source = self if self.palette is None else self._expand(False)
        data, _ = _pixels(source)
        reds, greens, blues = _colors(palette)
        finder = _Finder(reds, greens, blues)
        if dither is not None and int(dither) == int(Dither.FLOYDSTEINBERG):
            indices = _diffuse(data, self.width, self.height, finder, reds, greens, blues)
        else:
            indices = _match(data, self.width * self.height, finder)
        return _indexed(indices, self.size, palette.copy(), self.info)

    @property
    def has_transparency_data(self):
        if self.mode in ("LA", "RGBA", "PA", "La", "RGBa"):
            return True
        return self.palette is not None and ("transparency" in self.info or self.palette.mode == "RGBA")

    def draft(self, mode, size, requested_size=None):
        return None

    def getpalette(self, rawmode="RGB"):
        if self.palette is None:
            return None
        bands, veil = _tables(self.palette)
        size = min(256, len(self.palette.palette) // (4 if self.palette.mode == "RGBA" else 3))
        planes = {"R": bands[0], "G": bands[1], "B": bands[2], "A": veil, "X": veil}
        if rawmode is None:
            rawmode = self.palette.mode
        if any(letter not in planes for letter in rawmode):
            raise ValueError("unrecognized raw mode")
        return [planes[letter][index] for index in range(size) for letter in rawmode]

    def putpalette(self, data, rawmode="RGB"):
        if self.palette is None and self.mode not in ("L", "1", "LA"):
            raise ValueError("illegal image mode")
        if isinstance(data, ImagePalette.ImagePalette):
            palette = data.copy()
        else:
            raw = bytes(data)
            if any(letter not in "RGBAX" for letter in rawmode) or len(rawmode) not in (3, 4):
                raise ValueError("unrecognized raw mode")
            step = len(rawmode)
            keep = "RGBA" if "A" in rawmode else "RGB"
            size = min(256, len(raw) // step)
            packed = bytearray(size * len(keep))
            for place, letter in enumerate(keep):
                packed[place::len(keep)] = raw[rawmode.index(letter):size * step:step]
            palette = ImagePalette.ImagePalette(keep, packed)
        if self.palette is None and self.mode == "LA":
            self._morph(self.convert("L"))
        self.palette = palette
        self.mode = "P"

    def apply_transparency(self):
        if self.palette is None or "transparency" not in self.info:
            return
        bands, veil = _tables(self.palette, self.info)
        size = min(256, len(self.palette.palette) // (4 if self.palette.mode == "RGBA" else 3))
        packed = bytearray(size * 4)
        for place, plane in enumerate(bands + [veil]):
            packed[place::4] = plane[:size]
        self.palette = ImagePalette.ImagePalette("RGBA", packed)
        del self.info["transparency"]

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
        if (self.palette is None) != (other.palette is None) or (self.palette is not None and self.getpalette() != other.getpalette()):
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
        return _wrap(_call("pil.copy", self._ensure()), self, True)

    __copy__ = copy

    def convert(self, mode=None, matrix=None, dither=None, palette=Palette.WEB, colors=256):
        if self.palette is not None:
            clear = "transparency" in self.info or self.palette.mode == "RGBA"
            if mode is None:
                mode = "RGBA" if clear else "RGB"
            if mode == "P":
                return self.copy()
            if mode == "RGB":
                return self._expand(False)
            if mode == "RGBA":
                return self._expand(True)
            if mode in ("L", "1"):
                bands, _ = _tables(self.palette)
                gray = bytes((bands[0][index] * 299 + bands[1][index] * 587 + bands[2][index] * 114 + 500) // 1000 for index in range(256))
                image = _wrap(_call("pil.frombytes", "L", self.width, self.height, _pack(self._indices().translate(gray))), self)
                image.info.pop("transparency", None)
                return image if mode == "L" else image.convert(mode)
            return self._expand(clear).convert(mode)
        if mode is None or mode == self.mode:
            return self.copy()
        if mode == "P":
            if palette is not None and int(palette) == int(Palette.ADAPTIVE):
                return self.quantize(colors)
            return self._reduce(ImagePalette.ImagePalette("RGB", _web()), Dither.FLOYDSTEINBERG if dither is None else dither)
        return _wrap(_call("pil.convert", self._ensure(), mode), self)

    def quantize(self, colors=256, method=None, kmeans=0, palette=None, dither=Dither.FLOYDSTEINBERG):
        if palette is not None:
            if getattr(palette, "palette", None) is None:
                raise ValueError("bad mode for palette image")
            return self._reduce(palette.palette, dither)
        colors = int(colors)
        if colors < 1 or colors > 256:
            raise ValueError("bad number of colors")
        if kmeans < 0:
            raise ValueError("kmeans must not be negative")
        source = self if self.palette is None else self._expand("transparency" in self.info or self.palette.mode == "RGBA")
        data, veil = _pixels(source)
        hidden = False
        if veil is not None:
            data, hidden = _veiled(data, veil)
        swatch, indices, mark = _adaptive(data, self.width * self.height, colors, hidden)
        image = _indexed(indices, self.size, ImagePalette.ImagePalette("RGB", swatch), self.info)
        image.info.pop("transparency", None)
        if mark is not None:
            image.info["transparency"] = mark
        return image

    def resize(self, size, resample=None, box=None, reducing_gap=None):
        width, height = int(size[0]), int(size[1])
        source = self
        if box is not None:
            source = self.crop(tuple(int(round(v)) for v in box))
        if self.palette is not None:
            if width < 1 or height < 1:
                raise ValueError("height and width must be > 0")
            return _indexed(_nearest(source._indices(), source.width, source.height, width, height), (width, height), self.palette.copy(), self.info)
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
        if self.palette is not None:
            self._morph(self.resize(new_size))
            return None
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
        return _wrap(_call("pil.crop", self._ensure(), left, top, right, bottom), self, True)

    def transpose(self, method):
        return _wrap(_call("pil.transpose", self._ensure(), int(method)), self, True)

    def rotate(self, angle, resample=NEAREST, expand=0, center=None, translate=None, fillcolor=None):
        angle = float(angle) % 360.0
        if angle == 0 and not translate:
            return self.copy()
        if angle in (90.0, 180.0, 270.0) and (expand or angle == 180.0) and center is None and not translate:
            method = {90.0: ROTATE_90, 180.0: ROTATE_180, 270.0: ROTATE_270}[angle]
            return self.transpose(method)
        if self.palette is not None:
            return _wrap(_call("pil.rotate", self._ensure(), angle, bool(expand), None if fillcolor is None else [self._index(fillcolor)], 0), self, True)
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
            if self.palette is not None and im.palette is None:
                im = im._reduce(self.palette)
            elif self.palette is None and im.palette is not None:
                im = im.convert("RGBA" if self.mode in ("RGBA", "LA") else "RGB")
            result = _call("pil.paste", self._ensure(), im._ensure(), x, y, mask_id)
        else:
            if box is None:
                width, height = self.size
            elif width is None and mask is not None:
                width, height = mask.size
            elif width is None:
                width, height = self.width - x, self.height - y
            color = [self._index(im)] if self.palette is not None else _color(im, self.mode) or [0, 0, 0, 255]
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
        if self.palette is not None:
            self._morph(self.convert("RGBA"))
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
        if self.palette is not None:
            value = self._index(value)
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
        self._replace(_call("pil.frombytes", self._kind(), self.width, self.height, base64.b64encode(bytes(buffer)).decode("ascii")))

    def tobytes(self, encoder_name="raw", *args):
        mode = self._kind()
        if args and isinstance(args[0], str):
            mode = "L" if args[0] == "P" else args[0]
        return base64.b64decode(_call("pil.tobytes", self._ensure(), mode))

    def frombytes(self, data, decoder_name="raw", *args):
        self._replace(_call("pil.frombytes", self._kind(), self.width, self.height, base64.b64encode(bytes(data)).decode("ascii")))

    def point(self, lut, mode=None):
        if callable(lut):
            table = [max(0, min(255, int(round(lut(i))))) for i in range(256)]
            bands = len(self.getbands())
            lut = table * bands
        else:
            lut = list(lut)
        bands = len(self.getbands()) if self.mode not in ("1", "P") else 1
        size = len(lut)
        tables = []
        for band in range(bands):
            table = bytearray(range(256))
            for value in range(256):
                index = band * 256 + value
                if index < size:
                    table[value] = max(0, min(255, int(lut[index])))
                elif value < size:
                    table[value] = max(0, min(255, int(lut[value])))
            tables.append(bytes(table))
        source = self.tobytes()
        if bands == 1:
            raw = source.translate(tables[0])
        else:
            raw = bytearray(source)
            for band in range(bands):
                raw[band::bands] = source[band::bands].translate(tables[band])
        if self.palette is not None:
            image = _indexed(raw, self.size, self.palette.copy(), self.info)
            return image if mode in (None, "P") else image.convert(mode)
        target_mode = mode or self.mode
        if target_mode == "1":
            target_mode = "L"
        return _wrap(_call("pil.frombytes", self.mode, self.width, self.height, _pack(raw))).convert(target_mode) if target_mode != self.mode else _wrap(_call("pil.frombytes", self.mode, self.width, self.height, _pack(raw)), self)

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
        if self.palette is not None:
            raise ValueError("cannot filter palette images")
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
        animated = bool(params.get("save_all")) and (bool(params.get("append_images")) or int(getattr(self, "n_frames", 1) or 1) > 1)
        if format == "GIF" and (self.palette is not None or animated or any(params.get(name) is not None for name in _GIF_OPTIONS)):
            data = _gif(self, params)
        else:
            if self.palette is not None:
                source = self.convert()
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
        return [self.info, self.mode, self.size, None if self.palette is None else [self.palette.mode, bytes(self.palette.palette)], self.tobytes()]

    def __setstate__(self, state):
        info, mode, size = state[:3]
        swatch = state[3] if len(state) > 4 else None
        data = state[-1]
        self.__init__()
        self.info = info
        if mode == "P":
            self.palette = ImagePalette.ImagePalette(*swatch) if swatch else ImagePalette.ImagePalette()
        self._apply(_call("pil.frombytes", "L" if mode == "P" else mode, size[0], size[1], base64.b64encode(bytes(data)).decode("ascii")))


class Exif(dict):
    def get_ifd(self, tag):
        return {}

    def tobytes(self, offset=8):
        return b""


def new(mode, size, color=0):
    width, height = int(size[0]), int(size[1])
    if mode == "P":
        image = Image()
        image.palette = ImagePalette.ImagePalette()
        index = image._index(color)
        image._apply(_call("pil.new", "L", width, height, [index]))
        return image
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
    if mode == "P":
        return _indexed(bytes(data), size, ImagePalette.ImagePalette())
    return _wrap(_call("pil.frombytes", mode, int(size[0]), int(size[1]), base64.b64encode(bytes(data)).decode("ascii")))


frombuffer = frombytes


def merge(mode, bands):
    return _wrap(_call("pil.merge", mode, [band._ensure() for band in bands]))


def blend(im1, im2, alpha):
    return _wrap(_call("pil.blend", im1._ensure(), im2._ensure(), float(alpha)), im1)


def composite(image1, image2, mask):
    if image1.palette is not None or image2.palette is not None:
        image = image2.copy()
        image.paste(image1, None, mask)
        return image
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
