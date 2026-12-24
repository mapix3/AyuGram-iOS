from _ayu_java import JavaObject, java_enum, phantom, real, register

BarcodeFormat = java_enum("com.google.zxing.BarcodeFormat", ("AZTEC", "CODABAR", "CODE_39", "CODE_93", "CODE_128", "DATA_MATRIX", "EAN_8", "EAN_13", "ITF", "MAXICODE", "PDF_417", "QR_CODE", "RSS_14", "RSS_EXPANDED", "UPC_A", "UPC_E", "UPC_EAN_EXTENSION"))
EncodeHintType = java_enum("com.google.zxing.EncodeHintType", ("ERROR_CORRECTION", "CHARACTER_SET", "DATA_MATRIX_SHAPE", "MIN_SIZE", "MAX_SIZE", "MARGIN", "PDF417_COMPACT", "PDF417_COMPACTION", "PDF417_DIMENSIONS", "AZTEC_LAYERS", "QR_VERSION", "QR_MASK_PATTERN", "GS1_FORMAT"))
DecodeHintType = java_enum("com.google.zxing.DecodeHintType", ("OTHER", "PURE_BARCODE", "POSSIBLE_FORMATS", "TRY_HARDER", "CHARACTER_SET", "ALLOWED_LENGTHS", "ASSUME_CODE_39_CHECK_DIGIT", "ASSUME_GS1", "RETURN_CODABAR_START_END", "NEED_RESULT_POINT_CALLBACK", "ALLOWED_EAN_EXTENSIONS"))
ErrorCorrectionLevel = java_enum("com.google.zxing.qrcode.decoder.ErrorCorrectionLevel", ("L", "M", "Q", "H"))

_CHECKS = (
    (0, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    (0, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (0, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30)
)
_BLOCKS = (
    (0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    (0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    (0, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    (0, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81)
)
_LETTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
_MASKS = (
    lambda x, y: (x + y) % 2,
    lambda x, y: y % 2,
    lambda x, y: x % 3,
    lambda x, y: (x + y) % 3,
    lambda x, y: (x // 3 + y // 2) % 2,
    lambda x, y: x * y % 2 + x * y % 3,
    lambda x, y: (x * y % 2 + x * y % 3) % 2,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2
)
_BARS = "212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232 2331112".split()


def _times(left, right):
    out = 0
    for shift in range(7, -1, -1):
        out = out << 1 ^ (out >> 7) * 0x11D
        out ^= (right >> shift & 1) * left
    return out


def _divisor(degree):
    out = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for index in range(degree):
            out[index] = _times(out[index], root)
            if index + 1 < degree:
                out[index] ^= out[index + 1]
        root = _times(root, 2)
    return out


def _remainder(data, divisor):
    out = [0] * len(divisor)
    for value in data:
        factor = value ^ out.pop(0)
        out.append(0)
        if factor:
            for index, item in enumerate(divisor):
                out[index] ^= _times(item, factor)
    return out


def _raw(version):
    out = (16 * version + 128) * version + 64
    if version >= 2:
        count = version // 7 + 2
        out -= (25 * count - 10) * count - 55
        if version >= 7:
            out -= 36
    return out


def _room(version, level):
    return _raw(version) // 8 - _CHECKS[level][version] * _BLOCKS[level][version]


def _segment(text, data):
    if text.isascii() and text.isdigit():
        bits = "".join(bin(int(text[index:index + 3]))[2:].zfill(len(text[index:index + 3]) * 3 + 1) for index in range(0, len(text), 3))
        return 1, len(text), bits, (10, 12, 14)
    if text and all(char in _LETTERS for char in text):
        bits = ""
        for index in range(0, len(text), 2):
            pair = [_LETTERS.index(char) for char in text[index:index + 2]]
            bits += bin(pair[0] * 45 + pair[1])[2:].zfill(11) if len(pair) == 2 else bin(pair[0])[2:].zfill(6)
        return 2, len(text), bits, (9, 11, 13)
    return 4, len(data), "".join(bin(value)[2:].zfill(8) for value in data), (8, 16, 16)


def matrix(text, level=0, encoding="utf-8", version=None, mask=None):
    try:
        data = text.encode(encoding)
    except (LookupError, UnicodeEncodeError):
        data = text.encode("utf-8")
    kind, count, bits, widths = _segment(text, data)
    for size in range(int(version or 1), 41):
        width = widths[0 if size < 10 else 1 if size < 27 else 2]
        room = _room(size, level) * 8
        if count < 1 << width and 4 + width + len(bits) <= room:
            break
        if version:
            raise phantom("com.google.zxing.WriterException")("Data too big for requested version")
    else:
        raise phantom("com.google.zxing.WriterException")("Data too big")
    version = size
    stream = bin(kind)[2:].zfill(4) + bin(count)[2:].zfill(width) + bits
    stream += "0" * min(4, room - len(stream))
    stream += "0" * (-len(stream) % 8)
    words = [int(stream[index:index + 8], 2) for index in range(0, len(stream), 8)]
    while len(words) < room // 8:
        words.append(0xEC if (len(words) - len(stream) // 8) % 2 == 0 else 0x11)
    blocks, check = _BLOCKS[level][version], _CHECKS[level][version]
    total = _raw(version) // 8
    short, small = blocks - total % blocks, total // blocks
    divisor = _divisor(check)
    parts, at = [], 0
    for index in range(blocks):
        length = small - check + (0 if index < short else 1)
        part = words[at:at + length]
        at += length
        tail = _remainder(part, divisor)
        parts.append((part + ([None] if index < short else []), tail))
    final = [part[index] for index in range(small - check + 1) for part, _ in parts if part[index] is not None]
    final += [tail[index] for index in range(check) for _, tail in parts]
    return _draw(version, level, final, mask)


def _draw(version, level, words, chosen):
    size = version * 4 + 17
    grid = [[0] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x, y, value):
        grid[y][x] = 1 if value else 0
        fixed[y][x] = True
    for index in range(size):
        put(6, index, index % 2 == 0)
        put(index, 6, index % 2 == 0)
    for left, top in ((3, 3), (size - 4, 3), (3, size - 4)):
        for down in range(-4, 5):
            for across in range(-4, 5):
                x, y = left + across, top + down
                if 0 <= x < size and 0 <= y < size:
                    put(x, y, max(abs(across), abs(down)) not in (2, 4))
    if version > 1:
        count = version // 7 + 2
        step = 26 if version == 32 else (version * 4 + count * 2 + 1) // (count * 2 - 2) * 2
        places = [size - 7 - index * step for index in range(count - 1)] + [6]
        places.reverse()
        for row, y in enumerate(places):
            for column, x in enumerate(places):
                if (row, column) in ((0, 0), (0, count - 1), (count - 1, 0)):
                    continue
                for down in range(-2, 3):
                    for across in range(-2, 3):
                        put(x + across, y + down, max(abs(across), abs(down)) != 1)

    def sign(mask):
        data = (1, 0, 3, 2)[level] << 3 | mask
        rest = data
        for _ in range(10):
            rest = rest << 1 ^ (rest >> 9) * 0x537
        bits = (data << 10 | rest) ^ 0x5412
        value = lambda index: bits >> index & 1
        for index in range(6):
            put(8, index, value(index))
        put(8, 7, value(6))
        put(8, 8, value(7))
        put(7, 8, value(8))
        for index in range(9, 15):
            put(14 - index, 8, value(index))
        for index in range(8):
            put(size - 1 - index, 8, value(index))
        for index in range(8, 15):
            put(8, size - 15 + index, value(index))
        put(8, size - 8, True)
    sign(0)
    if version >= 7:
        rest = version
        for _ in range(12):
            rest = rest << 1 ^ (rest >> 11) * 0x1F25
        bits = version << 12 | rest
        for index in range(18):
            long, wide = size - 11 + index % 3, index // 3
            put(long, wide, bits >> index & 1)
            put(wide, long, bits >> index & 1)
    index = 0
    for right in range(size - 1, 0, -2):
        right -= right <= 6
        for vertical in range(size):
            for part in range(2):
                x = right - part
                y = size - 1 - vertical if (right + 1) & 2 == 0 else vertical
                if not fixed[y][x] and index < len(words) * 8:
                    grid[y][x] = words[index >> 3] >> 7 - (index & 7) & 1
                    index += 1

    def apply(mask):
        rule = _MASKS[mask]
        for y in range(size):
            row, still = grid[y], fixed[y]
            for x in range(size):
                if not still[x] and rule(x, y) == 0:
                    row[x] ^= 1

    def penalty():
        out = 0
        for lines in (grid, list(zip(*grid))):
            for line in lines:
                text = "".join(map(str, line))
                run = 1
                for index in range(1, size + 1):
                    if index < size and line[index] == line[index - 1]:
                        run += 1
                        continue
                    if run >= 5:
                        out += run - 2
                    run = 1
                padded = "0000" + text + "0000"
                at = padded.find("1011101")
                while at >= 0:
                    if padded[max(0, at - 4):at] == "0000" or padded[at + 7:at + 11] == "0000":
                        out += 40
                    at = padded.find("1011101", at + 1)
        for y in range(size - 1):
            upper, lower = grid[y], grid[y + 1]
            for x in range(size - 1):
                if upper[x] == upper[x + 1] == lower[x] == lower[x + 1]:
                    out += 3
        dark = sum(map(sum, grid))
        return out + (abs(dark * 20 - size * size * 10) + size * size - 1) // (size * size) * 10 - 10
    if chosen is None or not 0 <= int(chosen) < 8:
        best = None
        for mask in range(8):
            apply(mask)
            sign(mask)
            value = penalty()
            if best is None or value < best[0]:
                best = (value, mask)
            apply(mask)
        chosen = best[1]
    apply(int(chosen))
    sign(int(chosen))
    return grid


class BitMatrix(JavaObject):
    _path = "com.google.zxing.common.BitMatrix"

    def __init__(self, width=0, height=None):
        self._size = (int(width), int(width if height is None else height))
        self._rows = [bytearray(self._size[0]) for _ in range(self._size[1])]

    def get(self, x, y):
        return bool(self._rows[int(y)][int(x)])

    def set(self, x, y):
        self._rows[int(y)][int(x)] = 1

    def unset(self, x, y):
        self._rows[int(y)][int(x)] = 0

    def flip(self, x, y):
        self._rows[int(y)][int(x)] ^= 1

    def setRegion(self, left, top, width, height):
        for y in range(int(top), int(top) + int(height)):
            self._rows[y][int(left):int(left) + int(width)] = b"\1" * int(width)

    def clear(self):
        self.__init__(*self._size)

    def getWidth(self):
        return self._size[0]

    def getHeight(self):
        return self._size[1]

    def getEnclosingRectangle(self):
        filled = [(x, y) for y, row in enumerate(self._rows) for x, value in enumerate(row) if value]
        if not filled:
            return None
        left, right = min(item[0] for item in filled), max(item[0] for item in filled)
        return phantom("java.util.ArrayList")([left, filled[0][1], right - left + 1, filled[-1][1] - filled[0][1] + 1])

    def toString(self, dark="X ", light="  "):
        return "".join("".join(str(dark) if value else str(light) for value in row) + "\n" for row in self._rows)


def _hints(values):
    return {str(getattr(key, "_name", key)): value for key, value in dict(real(values) or {}).items()}


def _qr(text, hints):
    level = hints.get("ERROR_CORRECTION", ErrorCorrectionLevel.L)
    level = "LMQH".find(str(getattr(level, "_name", level)).upper()[:1])
    version, mask = hints.get("QR_VERSION"), hints.get("QR_MASK_PATTERN")
    return matrix(text, max(0, level), str(hints.get("CHARACTER_SET") or "utf-8"), None if version is None else int(version), None if mask is None else int(mask))


def _scaled(grid, width, height, quiet):
    size = len(grid)
    whole = size + quiet * 2
    width, height = max(int(width), whole), max(int(height), whole)
    step = min(width // whole, height // whole)
    left, top = (width - size * step) // 2, (height - size * step) // 2
    out = BitMatrix(width, height)
    for index, row in enumerate(grid):
        line = bytearray(left) + b"".join(bytes([value]) * step for value in row)
        line += bytes(width - len(line))
        for y in range(top + index * step, top + (index + 1) * step):
            out._rows[y][:] = line
    return out


def _linear(bars, width, height, quiet):
    total = sum(bars) + quiet
    width, height = max(int(width), total), max(1, int(height))
    step = width // total
    row = bytearray((width - sum(bars) * step) // 2)
    for index, count in enumerate(bars):
        row += bytes([1 - index % 2]) * (count * step)
    row += bytes(width - len(row))
    out = BitMatrix(width, height)
    for line in out._rows:
        line[:] = row
    return out


def _code128(text):
    if not 1 <= len(text) <= 80 or not text.isascii():
        raise phantom("java.lang.IllegalArgumentException")("Contents length should be between 1 and 80 characters")
    codes, index, table = [], 0, None
    while index < len(text):
        run = len(text) - index - len(text[index:].lstrip("0123456789"))
        if run >= 4 or table == "C" and run >= 2:
            if table != "C":
                codes.append(105 if table is None else 99)
                table = "C"
            codes.append(int(text[index:index + 2]))
            index += 2
            continue
        wanted = "A" if ord(text[index]) < 32 else "B"
        if table != wanted:
            codes.append({"A": 103, "B": 104}[wanted] if table is None else {"A": 101, "B": 100}[wanted])
            table = wanted
        value = ord(text[index])
        codes.append(value + 64 if value < 32 else value - 32)
        index += 1
    codes.append((codes[0] + sum(place * code for place, code in enumerate(codes[1:], 1))) % 103)
    return [int(char) for code in [*codes, 106] for char in _BARS[code]]


def _ean13(text):
    if len(text) == 12 and text.isdigit():
        text += str(-sum(int(char) * (3 if index % 2 else 1) for index, char in enumerate(text)) % 10)
    if len(text) != 13 or not text.isdigit() or sum(int(char) * (3 if index % 2 else 1) for index, char in enumerate(text)) % 10:
        raise phantom("java.lang.IllegalArgumentException")("Contents do not pass checksum")
    left = "0001101 0011001 0010011 0111101 0100011 0110001 0101111 0111011 0110111 0001011".split()
    order = "LLLLLL LLGLGG LLGGLG LLGGGL LGLLGG LGGLLG LGGGLL LGLGLG LGLGGL LGGLGL".split()[int(text[0])]
    turned = lambda bits: bits.translate({48: 49, 49: 48})
    bits = "101" + "".join(left[int(char)] if side == "L" else turned(left[int(char)])[::-1] for char, side in zip(text[1:7], order)) + "01010" + "".join(turned(left[int(char)]) for char in text[7:]) + "101"
    out, run = [], 1
    for before, after in zip(bits, bits[1:] + " "):
        if before == after:
            run += 1
        else:
            out.append(run)
            run = 1
    return out


def _picture(grid, width, height, hints, args):
    import _ayu_graphics as art
    numbers = [item for item in args if isinstance(item, (int, float)) and not isinstance(item, bool)]
    colors = [int(item) for item in numbers[-2:]] if len(numbers) >= 2 else [-1, -16777216]
    found = _scaled(grid, width, height, int(hints.get("MARGIN", 4)))
    size = found._size
    kept = next((item for item in args if hasattr(item, "setPixels")), None)
    bitmap = kept if kept is not None and (kept.getWidth(), kept.getHeight()) == size else art.Bitmap.createBitmap(size[0], size[1], art.Bitmap.Config.ARGB_8888)
    bitmap.setPixels([colors[1] if value else colors[0] for row in found._rows for value in row], 0, size[0], 0, 0, size[0], size[1])
    return bitmap


class QRCodeWriter(JavaObject):
    _path = "com.google.zxing.qrcode.QRCodeWriter"

    def encode(self, text, kind, *args):
        text = str(text)
        if not text:
            raise phantom("java.lang.IllegalArgumentException")("Found empty contents")
        if isinstance(kind, int):
            hints = _hints(next((item for item in args[1:] if isinstance(item, dict)), None))
            return _picture(_qr(text, hints), kind, args[0], hints, args[1:])
        if getattr(kind, "_name", "") != "QR_CODE":
            raise phantom("java.lang.IllegalArgumentException")("Can only encode QR_CODE, but got " + str(kind))
        hints = _hints(args[2] if len(args) > 2 else None)
        return _scaled(_qr(text, hints), args[0], args[1], int(hints.get("MARGIN", 4)))


class MultiFormatWriter(JavaObject):
    _path = "com.google.zxing.MultiFormatWriter"

    def encode(self, text, kind, width, height, hints=None):
        name = str(getattr(kind, "_name", kind))
        if name == "QR_CODE":
            return QRCodeWriter().encode(text, kind, width, height, hints)
        maker = {"CODE_128": _code128, "EAN_13": _ean13}.get(name)
        if maker is None:
            raise phantom("java.lang.IllegalArgumentException")("No encoder available for format " + name)
        return _linear(maker(str(text)), width, height, int(_hints(hints).get("MARGIN", 10 if name == "CODE_128" else 9)))


class QRCode(JavaObject):
    _path = "com.google.zxing.qrcode.encoder.QRCode"

    def __init__(self, grid=()):
        self._grid = grid

    def getMatrix(self):
        out = BitMatrix(len(self._grid))
        for y, row in enumerate(self._grid):
            out._rows[y][:] = bytes(row)
        return out


class Encoder(JavaObject):
    _path = "com.google.zxing.qrcode.encoder.Encoder"

    @staticmethod
    def encode(text, level=None, hints=None):
        return QRCode(_qr(str(text), {"ERROR_CORRECTION": level or ErrorCorrectionLevel.L, **_hints(hints)}))


class Luminance(JavaObject):
    _path = "com.google.zxing.RGBLuminanceSource"

    def __init__(self, width=0, height=0, pixels=()):
        self._size, self._pixels = (int(width), int(height)), pixels

    def getWidth(self):
        return self._size[0]

    def getHeight(self):
        return self._size[1]

    def _bitmap(self):
        import _ayu_graphics as art
        return art.Bitmap.createBitmap(self._pixels, self._size[0], self._size[1], art.Bitmap.Config.ARGB_8888)


class Binarizer(JavaObject):
    _path = "com.google.zxing.common.HybridBinarizer"

    def __init__(self, source):
        self._source = source


class BinaryBitmap(Binarizer):
    _path = "com.google.zxing.BinaryBitmap"

    def getWidth(self):
        return self._source._source.getWidth()

    def getHeight(self):
        return self._source._source.getHeight()


class Result(JavaObject):
    _path = "com.google.zxing.Result"

    def __init__(self, text, kind="QR_CODE"):
        self._text, self._kind = text, kind

    def getText(self):
        return self._text

    toString = getText

    def getBarcodeFormat(self):
        return getattr(BarcodeFormat, self._kind, BarcodeFormat.QR_CODE)


class Codes(JavaObject):
    _path = "com.google.zxing.MultiFormatReader"

    def setHints(self, *args):
        pass

    def reset(self):
        pass

    def decode(self, bitmap, *args):
        import _ayu_graphics as art
        found = art.codes(bitmap._source._source._bitmap())
        if not found:
            raise phantom("com.google.zxing.NotFoundException")("")
        return Result(str(found[0].get("text") or ""), str(found[0].get("kind") or "QR_CODE"))

    decodeWithState = decode


register({value.__dict__["_path"]: value for value in list(globals().values()) if isinstance(value, type) and value.__module__ == __name__ and "_path" in value.__dict__})
register({
    "com.google.zxing.qrcode.QRCodeReader": Codes,
    "com.google.zxing.common.GlobalHistogramBinarizer": Binarizer,
    "com.google.zxing.PlanarYUVLuminanceSource": Luminance,
    "com.google.zxing.oned.Code128Writer": MultiFormatWriter,
    "com.google.zxing.oned.EAN13Writer": MultiFormatWriter
})
