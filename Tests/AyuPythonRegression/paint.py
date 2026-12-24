import base64
import math
import struct
import zlib

IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
STEPS = 24


def times(left, right):
    a, b, c, d, x, y = left
    e, f, g, h, u, v = right
    return a * e + c * f, b * e + d * f, a * g + c * h, b * g + d * h, a * u + c * v + x, b * u + d * v + y


def mapped(matrix, x, y):
    a, b, c, d, u, v = matrix
    return a * x + c * y + u, b * x + d * y + v


def inverted(matrix):
    a, b, c, d, x, y = matrix
    size = a * d - b * c
    if abs(size) < 1e-12:
        return None
    return d / size, -b / size, -c / size, a / size, (c * y - d * x) / size, (b * x - a * y) / size


def parts(color):
    alpha = (color >> 24 & 255) / 255
    return (color >> 16 & 255) / 255 * alpha, (color >> 8 & 255) / 255 * alpha, (color & 255) / 255 * alpha, alpha


def curve(points):
    out = []
    for step in range(1, STEPS + 1):
        share, level = step / STEPS, points
        while len(level) > 1:
            level = [(one[0] + (two[0] - one[0]) * share, one[1] + (two[1] - one[1]) * share) for one, two in zip(level, level[1:])]
        out.append(level[0])
    return out


def oval(left, top, right, bottom):
    x, y, across, down = (left + right) / 2, (top + bottom) / 2, (right - left) / 2, (bottom - top) / 2
    return [(x + across * math.cos(step * math.pi / 48), y + down * math.sin(step * math.pi / 48)) for step in range(96)]


def rounded(left, top, right, bottom, across, down):
    across, down = min(across, (right - left) / 2), min(down, (bottom - top) / 2)
    out = []
    for x, y, start in ((right - across, bottom - down, 0), (left + across, bottom - down, 90), (left + across, top + down, 180), (right - across, top + down, 270)):
        out.extend((x + across * math.cos(math.radians(start + step * 7.5)), y + down * math.sin(math.radians(start + step * 7.5))) for step in range(13))
    return out


def figures(path):
    out, index = [], 0
    while index < len(path):
        name = path[index]
        count = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0, "R": 4, "O": 4, "U": 6}[name]
        values = path[index + 1:index + 1 + count]
        index += count + 1
        if name == "M":
            out.append([[tuple(values)], False])
        elif name == "R":
            left, top, right, bottom = values
            out.append([[(left, top), (right, top), (right, bottom), (left, bottom)], True])
        elif name == "O":
            out.append([oval(*values), True])
        elif name == "U":
            out.append([rounded(*values), True])
        elif name == "Z":
            out[-1][1] = True
            out.append([[out[-1][0][0]], False])
        else:
            if not out:
                out.append([[(0.0, 0.0)], False])
            points = [out[-1][0][-1]] + [(values[at], values[at + 1]) for at in range(0, count, 2)]
            out[-1][0].extend(points[1:] if name == "L" else curve(points))
    return [(points, closed) for points, closed in out if len(points) > 1]


def spread(path, odd, matrix, width, height):
    if path and isinstance(path[0], list) and path[0][0] == "B":
        _, name, first, one, second, two = path[0]
        left, right = spread(first, one, matrix, width, height), spread(second, two, matrix, width, height)
        rule = {"difference": lambda a, b: a and not b, "intersect": lambda a, b: a and b, "union": lambda a, b: a or b, "xor": lambda a, b: a != b}[name]
        return bytearray(1 if rule(a, b) else 0 for a, b in zip(left, right))
    if path and path[0] == "B":
        return spread([path], odd, matrix, width, height)
    lines = []
    for points, _ in figures(path):
        points = [mapped(matrix, *point) for point in points]
        lines.extend((one, two) for one, two in zip(points, points[1:] + points[:1]) if one[1] != two[1])
    mask = bytearray(width * height)
    for row in range(height):
        level = row + 0.5
        crossed = sorted((x1 + (level - y1) * (x2 - x1) / (y2 - y1), 1 if y2 > y1 else -1) for (x1, y1), (x2, y2) in lines if (y1 <= level) != (y2 <= level))
        turns = 0
        for (x, side), (stop, _) in zip(crossed, crossed[1:]):
            turns += side
            if turns & 1 if odd else turns:
                for column in range(max(0, math.ceil(x - 0.5)), min(width, math.ceil(stop - 0.5))):
                    mask[row * width + column] = 1
    return mask


def stroked(path, paint, matrix, width, height):
    back = inverted(matrix)
    mask = bytearray(width * height)
    if back is None:
        return mask
    half = (paint.get("w") or 1.0 / math.sqrt(abs(matrix[0] * matrix[3] - matrix[1] * matrix[2]))) / 2
    lines = []
    for points, closed in figures(path):
        points = points + points[:1] if closed else points
        lines.extend(dashed(points, *paint["e"]) if paint.get("e") else zip(points, points[1:]))
    for row in range(height):
        for column in range(width):
            x, y = mapped(back, column + 0.5, row + 0.5)
            for (x1, y1), (x2, y2) in lines:
                size = (x2 - x1) ** 2 + (y2 - y1) ** 2
                share = 0.0 if not size else ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / size
                if (paint.get("k") or "butt") == "butt" and not -1e-9 <= share <= 1 + 1e-9:
                    continue
                share = max(0.0, min(1.0, share))
                if (x - x1 - share * (x2 - x1)) ** 2 + (y - y1 - share * (y2 - y1)) ** 2 <= half * half:
                    mask[row * width + column] = 1
                    break
    return mask


def dashed(points, intervals, phase):
    total = sum(intervals)
    at = phase % total
    for one, two in zip(points, points[1:]):
        size, done = math.dist(one, two), 0.0
        while done < size:
            index, start = 0, 0.0
            while at >= start + intervals[index]:
                start += intervals[index]
                index += 1
            step = min(size - done, start + intervals[index] - at)
            if index % 2 == 0:
                yield tuple((one[axis] + (two[axis] - one[axis]) * done / size) for axis in (0, 1)), tuple((one[axis] + (two[axis] - one[axis]) * (done + step) / size) for axis in (0, 1))
            done += step
            at = (at + step) % total if step > 1e-9 else (at + 1e-6) % total


def tiled(share, mode):
    if share is None:
        return None
    if mode == "REPEAT":
        return share % 1.0
    if mode == "MIRROR":
        share %= 2.0
        return 2.0 - share if share > 1.0 else share
    if mode == "DECAL" and not 0.0 <= share <= 1.0:
        return None
    return max(0.0, min(1.0, share))


def between(colors, offsets, share):
    offsets = offsets or [index / (len(colors) - 1) for index in range(len(colors))]
    if share <= offsets[0]:
        return parts(colors[0])
    for index in range(1, len(offsets)):
        if share <= offsets[index]:
            size = offsets[index] - offsets[index - 1]
            part = (share - offsets[index - 1]) / size if size else 1.0
            return tuple(one + (two - one) * part for one, two in zip(parts(colors[index - 1]), parts(colors[index])))
    return parts(colors[-1])


def blended(source, target, mode):
    a, b = source[3], target[3]
    simple = {
        "CLEAR": (0, 0), "SRC": (1, 0), "DST": (0, 1), "SRC_OVER": (1, 1 - a), "DST_OVER": (1 - b, 1), "SRC_IN": (b, 0), "DST_IN": (0, a),
        "SRC_OUT": (1 - b, 0), "DST_OUT": (0, 1 - a), "SRC_ATOP": (b, 1 - a), "DST_ATOP": (1 - b, a), "XOR": (1 - b, 1 - a), "ADD": (1, 1), "PLUS": (1, 1)
    }
    if mode in simple:
        one, two = simple[mode]
        return tuple(min(1.0, x * one + y * two) for x, y in zip(source, target))
    if mode == "MULTIPLY_ALPHA" or mode == "MODULATE":
        return tuple(x * y for x, y in zip(source, target))
    alpha = a + b - a * b
    rules = {"SCREEN": lambda x, y: x + y - x * y, "MULTIPLY": lambda x, y: x * (1 - b) + y * (1 - a) + x * y, "DARKEN": lambda x, y: x + y - max(x * b, y * a), "LIGHTEN": lambda x, y: x + y - min(x * b, y * a)}
    rule = rules.get(mode)
    if rule is None:
        raise ValueError("blend mode " + str(mode))
    return tuple(rule(x, y) for x, y in zip(source[:3], target[:3])) + (alpha,)


class Painter:
    def __init__(self):
        self.images = {}
        self.fonts = {}
        self.log = []
        self.counter = 0

    def info(self, image):
        self.counter += 1
        self.images[self.counter] = image
        return {"id": self.counter, "w": image["w"], "h": image["h"], "mode": image["mode"]}

    def make(self, width, height, mode="RGBA", color=(0, 0, 0, 0)):
        return {"w": width, "h": height, "mode": mode, "data": bytearray(bytes(color) * (width * height))}

    def handlers(self):
        return {name.replace("_", "."): self.bound(getattr(self, name)) for name in dir(self) if name.startswith("pil_")}

    def bound(self, action):
        return lambda plugin, *args: action(*args)

    def pil_new(self, mode, width, height, color=None):
        value = list(color or ([0, 0, 0, 0] if mode in ("RGBA", "LA") else [0, 0, 0, 255]))
        value = value * 3 + [255] if len(value) == 1 else value + [255] if len(value) == 3 else value
        return self.info(self.make(width, height, mode, value))

    def pil_free(self, identifier):
        self.images.pop(identifier, None)
        return True

    def pil_copy(self, identifier):
        image = self.images[identifier]
        return self.info(dict(image, data=bytearray(image["data"])))

    def pil_convert(self, identifier, mode, *args):
        image = self.images[identifier]
        out = dict(image, data=bytearray(image["data"]), mode=mode)
        if mode == "RGB":
            out["data"][3::4] = b"\xff" * (image["w"] * image["h"])
        return self.info(out)

    def pil_crop(self, identifier, left, top, right, bottom):
        image, out = self.images[identifier], self.make(right - left, bottom - top)
        for row in range(bottom - top):
            for column in range(right - left):
                x, y = left + column, top + row
                if 0 <= x < image["w"] and 0 <= y < image["h"]:
                    at, to = (y * image["w"] + x) * 4, (row * (right - left) + column) * 4
                    out["data"][to:to + 4] = image["data"][at:at + 4]
        return self.info(out)

    def pil_resize(self, identifier, width, height, *args):
        image, out = self.images[identifier], self.make(width, height)
        for row in range(height):
            for column in range(width):
                at, to = (int((row + 0.5) * image["h"] / height) * image["w"] + int((column + 0.5) * image["w"] / width)) * 4, (row * width + column) * 4
                out["data"][to:to + 4] = image["data"][at:at + 4]
        return self.info(out)

    def pil_channel(self, identifier, channel):
        image = self.images[identifier]
        out = self.make(image["w"], image["h"], "L", (0, 0, 0, 255))
        for side in range(3):
            out["data"][side::4] = image["data"][channel::4]
        return self.info(out)

    def pil_putalpha(self, identifier, mask, value=255):
        image = self.images[identifier]
        found = self.images.get(mask)
        image["data"][3::4] = found["data"][3::4] if found and found["mode"] in ("RGBA", "LA") else found["data"][0::4] if found else bytes([value]) * (image["w"] * image["h"])
        return dict(self.info(image), id=identifier)

    def pil_frombytes(self, mode, width, height, raw):
        data = base64.b64decode(raw)
        out = self.make(width, height, mode, (0, 0, 0, 255))
        if mode == "RGBA":
            out["data"][:] = data
        elif mode == "RGB":
            for side in range(3):
                out["data"][side::4] = data[side::3]
        else:
            for side in range(3):
                out["data"][side::4] = data
        return self.info(out)

    def pil_tobytes(self, identifier, mode=None):
        image = self.images[identifier]
        mode = mode or image["mode"]
        data = image["data"]
        if mode == "RGB":
            out = bytearray(image["w"] * image["h"] * 3)
            for side in range(3):
                out[side::3] = data[side::4]
            data = out
        elif mode in ("L", "1"):
            data = data[0::4]
        return base64.b64encode(bytes(data)).decode()

    def pil_getpixel(self, identifier, x, y):
        image = self.images[identifier]
        at = (y * image["w"] + x) * 4
        return list(image["data"][at:at + 4])

    def pil_putpixel(self, identifier, x, y, color):
        image = self.images[identifier]
        at = (y * image["w"] + x) * 4
        image["data"][at:at + 4] = bytes((list(color) + [255])[:4])
        return True

    def pil_encode(self, identifier, kind, *args):
        return {"data": base64.b64encode(self.png(identifier)).decode()}

    def png(self, identifier):
        image = self.images[identifier]
        rows = b"".join(b"\0" + bytes(image["data"][row * image["w"] * 4:(row + 1) * image["w"] * 4]) for row in range(image["h"]))
        chunk = lambda name, data: struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", image["w"], image["h"], 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")

    def pil_decode(self, raw, *args):
        data = base64.b64decode(raw)
        if not data.startswith(b"\x89PNG"):
            raise RuntimeError("cannot identify image file")
        width, height = struct.unpack(">II", data[16:24])
        at, packed = 8, b""
        while at < len(data):
            size, name = struct.unpack(">I4s", data[at:at + 8])
            packed += data[at + 8:at + 8 + size] if name == b"IDAT" else b""
            at += size + 12
        rows = zlib.decompress(packed)
        out = self.make(width, height)
        for row in range(height):
            out["data"][row * width * 4:(row + 1) * width * 4] = rows[row * (width * 4 + 1) + 1:(row + 1) * (width * 4 + 1)]
        return dict(self.info(out), format="PNG", frames=1)

    def pil_font(self, spec, size):
        key = (spec.get("weight"), spec.get("italic"), spec.get("family"), spec.get("key"), size)
        self.fonts.setdefault(key, len(self.fonts) + 1)
        return {"id": self.fonts[key], "ascent": size * 0.9, "descent": size * 0.25, "size": size, "name": "Test"}

    def size_of(self, identifier):
        return next(key[-1] for key, value in self.fonts.items() if value == identifier)

    def advance(self, identifier, text):
        size = self.size_of(identifier)
        return sum(size * (0.25 if char == " " else 0.0 if char in "\n\u200b\ufe0f" else 0.5 if ord(char) < 0x2e80 else 1.0) for char in text)

    def pil_textbox(self, identifier, text, *args):
        size, width = self.size_of(identifier), self.advance(identifier, text)
        return {"bbox": [0, round(size * 0.2), round(width), round(size * 0.9)], "length": width, "ascent": size * 0.9, "descent": size * 0.25, "width": width, "height": size * 1.15}

    def pil_outline(self, identifier, text):
        out, x = [], 0.0
        for char in text:
            width = self.advance(identifier, char)
            size = self.size_of(identifier)
            if char.strip():
                out.extend(["M", x, 0.0, "L", x + width * 0.8, 0.0, "L", x + width * 0.8, -size * 0.7, "L", x, -size * 0.7, "Z"])
            x += width
        return out

    def pil_breaks(self, runs, limit):
        cells = []
        for text, font, extra, *box in runs:
            for index, char in enumerate(text):
                width = (box[0] if index == 0 else 0.0) if box else self.advance(font, char) + (extra if char != "\n" else 0.0)
                cells.append((char, width, len(char.encode("utf-16-le")) // 2))
        lines, start = [], 0
        while start < len(cells):
            width, end, gap = 0.0, start, None
            while end < len(cells):
                char = cells[end][0]
                if char == "\n":
                    end += 1
                    break
                if char != " " and width + cells[end][1] > limit + 1e-6 and end > start:
                    end = gap if gap is not None else end
                    break
                width += cells[end][1]
                end += 1
                gap = end if char == " " else gap
            line = cells[start:end]
            while line and line[-1][0] in " \n":
                line = line[:-1]
            units = [cell[2] for cell in cells]
            lines.append([sum(units[:start]), sum(units[:end]), sum(cell[1] for cell in line)])
            start = end
        return lines

    def pil_canvas(self, identifier, commands):
        image = self.images[identifier]
        self.log.append((identifier, commands))
        width, height = image["w"], image["h"]
        data = image["data"]
        pixels = [None] * (width * height)
        for at in range(width * height):
            red, green, blue, alpha = data[at * 4:at * 4 + 4]
            pixels[at] = (red * alpha / 65025, green * alpha / 65025, blue * alpha / 65025, alpha / 255)
        Scene(self, width, height, pixels).run(commands)
        for at, (red, green, blue, alpha) in enumerate(pixels):
            data[at * 4:at * 4 + 4] = bytes(max(0, min(255, round(value))) for value in ((red / alpha * 255, green / alpha * 255, blue / alpha * 255, alpha * 255) if alpha > 0 else (0, 0, 0, 0)))
        return True


class Scene:
    def __init__(self, owner, width, height, pixels):
        self.owner, self.width, self.height, self.pixels = owner, width, height, pixels
        self.matrix, self.clip = IDENTITY, None
        self.saved = []

    def run(self, commands):
        for command in commands:
            getattr(self, "do_" + command[0])(*command[1:])
        while self.saved:
            self.do_R()

    def do_S(self):
        self.saved.append((self.matrix, self.clip, None))

    def do_L(self, box, paint):
        self.saved.append((self.matrix, self.clip, (self.pixels, paint, self.clip if box is None else self.cut(spread(["R"] + box, False, self.matrix, self.width, self.height)))))
        self.pixels = [(0.0, 0.0, 0.0, 0.0)] * (self.width * self.height)

    def do_R(self):
        self.matrix, self.clip, layer = self.saved.pop()
        if layer is not None:
            source, (self.pixels, paint, mask) = self.pixels, layer
            self.fill(mask, lambda x, y, at: self.tuned(source[at], paint), paint.get("b"))

    def do_M(self, *matrix):
        self.matrix = times(self.matrix, matrix)

    def do_A(self, *matrix):
        self.matrix = tuple(matrix)

    def cut(self, mask):
        return mask if self.clip is None else bytearray(a & b for a, b in zip(mask, self.clip))

    def do_K(self, path, odd, outside):
        mask = spread(path, odd, self.matrix, self.width, self.height)
        self.clip = self.cut(bytearray(1 - value for value in mask) if outside else mask)

    def tuned(self, color, paint):
        change = paint.get("f")
        if change:
            if "m" in change:
                alpha = color[3]
                plain = [value / alpha * 255 if alpha else 0.0 for value in color[:3]] + [alpha * 255]
                rows = [sum(change["m"][row * 5 + side] * plain[side] for side in range(4)) + change["m"][row * 5 + 4] for row in range(4)]
                rows = [max(0.0, min(255.0, value)) / 255 for value in rows]
                color = (rows[0] * rows[3], rows[1] * rows[3], rows[2] * rows[3], rows[3])
            else:
                color = blended(parts(change["c"]), color, change["b"])
        share = paint.get("a", 1.0)
        return tuple(value * share for value in color)

    def fill(self, mask, color, mode=None):
        mode = mode or "SRC_OVER"
        for at in range(self.width * self.height):
            if mask is None or mask[at]:
                self.pixels[at] = blended(color(at % self.width, at // self.width, at), self.pixels[at], mode)

    def source(self, paint):
        shader = paint.get("g")
        if not shader:
            color = parts(paint["c"])
            return lambda x, y, at: color
        return self.shaded(shader, self.matrix)

    def shaded(self, shader, matrix):
        if shader["k"] == "compose":
            one, two = self.shaded(shader["a"], matrix), self.shaded(shader["z"], matrix)
            return lambda x, y, at: blended(two(x, y, at), one(x, y, at), shader["b"])
        back = inverted(times(matrix, shader["m"]) if shader.get("m") else matrix)
        if shader["k"] == "bitmap":
            image = self.owner.images[shader["i"]]

            def color(x, y, at):
                u, v = mapped(back, x + 0.5, y + 0.5)
                u, v = tiled(u / image["w"], shader["t"]), tiled(v / image["h"], shader["v"])
                return (0.0,) * 4 if u is None or v is None else self.sample(image, min(image["w"] - 1, int(u * image["w"])), min(image["h"] - 1, int(v * image["h"])))
            return color
        places = shader["p"]

        def share(u, v):
            if shader["k"] == "linear":
                x0, y0, x1, y1 = places
                size = (x1 - x0) ** 2 + (y1 - y0) ** 2
                return ((u - x0) * (x1 - x0) + (v - y0) * (y1 - y0)) / size if size else 1.0
            if shader["k"] == "radial" and len(places) > 3:
                (x, y, near), (right, down) = places[:3], (places[3] - places[0], places[4] - places[1])
                growth = places[5] - near
                a, b = right * right + down * down - growth * growth, (u - x) * right + (v - y) * down + near * growth
                c = (u - x) ** 2 + (v - y) ** 2 - near * near
                if abs(a) < 1e-9:
                    found = [c / (2 * b)] if abs(b) > 1e-12 else []
                else:
                    rest = b * b - a * c
                    found = [(b + math.sqrt(rest)) / a, (b - math.sqrt(rest)) / a] if rest >= 0 else []
                return max((value for value in found if near + value * growth >= 0), default=None)
            if shader["k"] == "radial":
                return math.hypot(u - places[0], v - places[1]) / places[2]
            return math.atan2(v - places[1], u - places[0]) / (2 * math.pi) % 1.0

        def color(x, y, at):
            found = tiled(share(*mapped(back, x + 0.5, y + 0.5)), shader.get("t") or "CLAMP")
            return (0.0,) * 4 if found is None else between(shader["c"], shader.get("o"), found)
        return color

    def sample(self, image, x, y):
        at = (y * image["w"] + x) * 4
        red, green, blue, alpha = image["data"][at:at + 4]
        return red * alpha / 65025, green * alpha / 65025, blue * alpha / 65025, alpha / 255

    def do_F(self, paint):
        self.fill(self.clip, self.source(paint), paint.get("b"))

    def do_P(self, path, odd, paint):
        style = paint.get("s", 0)
        mask = stroked(path, paint, self.matrix, self.width, self.height) if style else bytearray(self.width * self.height)
        if style != 1:
            mask = bytearray(a | b for a, b in zip(mask, spread(path, odd, self.matrix, self.width, self.height)))
        if paint.get("h"):
            radius, x, y, color = paint["h"]
            shift = [round(value) for value in (x, y)]
            moved = bytearray(1 if 0 <= at % self.width - shift[0] < self.width and 0 <= at // self.width - shift[1] < self.height and mask[at - shift[0] - shift[1] * self.width] else 0 for at in range(self.width * self.height))
            self.fill(self.cut(moved), lambda *args: parts(color))
        self.fill(self.cut(mask), self.source(paint), paint.get("b"))

    def do_T(self, text, x, y, paint):
        size = paint["z"]
        width = (self.owner.advance(paint["t"], text) + paint.get("p", 0) * len(text)) * paint.get("x", 1.0)
        x -= {"center": width / 2, "right": width}.get(paint.get("l"), 0.0)
        path = []
        for char in text:
            step = (self.owner.advance(paint["t"], char) + paint.get("p", 0)) * paint.get("x", 1.0)
            if char.strip():
                path.extend(["R", x, y - size * 0.7, x + step * 0.8, y])
            x += step
        self.do_P(path, False, paint)

    def do_I(self, identifier, source, target, paint):
        image = self.owner.images[identifier]
        left, top, right, bottom = source or (0, 0, image["w"], image["h"])
        x0, y0, x1, y1 = target
        back = inverted(self.matrix)

        def color(x, y, at):
            u, v = mapped(back, x + 0.5, y + 0.5)
            u, v = left + (u - x0) / (x1 - x0) * (right - left), top + (v - y0) / (y1 - y0) * (bottom - top)
            return self.tuned(self.sample(image, max(0, min(image["w"] - 1, int(u))), max(0, min(image["h"] - 1, int(v)))), paint)
        self.fill(self.cut(spread(["R", x0, y0, x1, y1], False, self.matrix, self.width, self.height)), color, paint.get("b"))

    def do_N(self, name, box, color, alpha):
        self.do_P(["O"] + box, False, {"c": color if color is not None else -8355712})
