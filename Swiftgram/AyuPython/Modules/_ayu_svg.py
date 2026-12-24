import base64
import math
import os
import re
import xml.etree.ElementTree as ET

from _ayu_java import ArrayList, JavaObject, is_phantom, phantom, real, register
from _ayu_graphics import Bitmap, BitmapFactory, Canvas, ColorMatrixColorFilter, DashPathEffect, LinearGradient, Matrix, Paint, Path, Picture, PorterDuff, PorterDuffColorFilter, PorterDuffXfermode, RadialGradient, RectF, Shader, Typeface, signed
from _ayu_drawables import Drawable, single

_COMMAND = re.compile(r"([MmZzLlHhVvCcSsQqTtAa])([^MmZzLlHhVvCcSsQqTtAa]*)")
_VALUE = re.compile(r"[\s,]*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")
_FLAG = re.compile(r"[\s,]*([01])")
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_MOVE = re.compile(r"([a-zA-Z]+)\s*\(([^)]*)\)")
_LENGTH = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-z%]*)")
_SIZES = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}
_UNITS = {"pt": 4 / 3, "pc": 16.0, "mm": 96 / 25.4, "cm": 96 / 2.54, "in": 96.0, "em": 16.0, "rem": 16.0, "ex": 8.0}
_INHERITED = ("fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "stroke-opacity", "color", "clip-rule", "visibility", "font-size", "font-family", "font-weight", "font-style", "text-anchor")
_PACKED = "AACAAAAHAAALMAAAQASTAVAAAZaacaaaahaaalmaaaqastava.az0123456789-,"
_SHAPES = ("path", "rect", "circle", "ellipse", "line", "polyline", "polygon")
_HIDDEN = ("defs", "style", "clipPath", "mask", "linearGradient", "radialGradient", "symbol", "title", "desc", "metadata", "pattern", "filter", "marker", "script")


def _numbers(text):
    return [float(value) for value in _VALUE.findall(str(text or ""))]


def nodes_of(text):
    found = []
    for command, body in _COMMAND.findall(str(text or "")):
        values, place, arc = [], 0, command in "Aa"
        while True:
            match = (_FLAG if arc and len(values) % 7 in (3, 4) else _VALUE).match(body, place)
            if match is None:
                break
            values.append(float(match.group(1)))
            place = match.end()
        found.append((command, values))
    return found


def _bow(path, x0, y0, rx, ry, angle, large, sweep, x, y):
    rx, ry = abs(rx), abs(ry)
    if x0 == x and y0 == y:
        return
    if not rx or not ry:
        path.lineTo(x, y)
        return
    turn = math.radians(angle)
    cos, sin = math.cos(turn), math.sin(turn)
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    px, py = cos * dx + sin * dy, cos * dy - sin * dx
    excess = math.sqrt((px / rx) ** 2 + (py / ry) ** 2)
    if excess > 1:
        rx, ry = rx * excess, ry * excess
    below = (rx * py) ** 2 + (ry * px) ** 2
    share = math.sqrt(max(0.0, ((rx * ry) ** 2 - below) / below)) if below else 0.0
    if bool(large) == bool(sweep):
        share = -share
    qx, qy = share * rx * py / ry, -share * ry * px / rx
    cx, cy = cos * qx - sin * qy + (x0 + x) / 2, sin * qx + cos * qy + (y0 + y) / 2
    start = math.atan2((py - qy) / ry, (px - qx) / rx)
    delta = math.atan2((-py - qy) / ry, (-px - qx) / rx) - start
    if sweep and delta < 0:
        delta += 2 * math.pi
    elif not sweep and delta > 0:
        delta -= 2 * math.pi
    count = max(1, math.ceil(abs(delta) / (math.pi / 2) - 1e-9))
    step = delta / count
    bend = 4 / 3 * math.tan(step / 4)

    def place(u, v):
        return cx + cos * rx * u - sin * ry * v, cy + sin * rx * u + cos * ry * v

    for index in range(count):
        a, b = start + index * step, start + (index + 1) * step
        end = (x, y) if index == count - 1 else place(math.cos(b), math.sin(b))
        path.cubicTo(*place(math.cos(a) - bend * math.sin(a), math.sin(a) + bend * math.cos(a)), *place(math.cos(b) + bend * math.sin(b), math.sin(b) - bend * math.cos(b)), *end)


def trace(path, nodes):
    x = y = 0.0
    before, handle = "", (0.0, 0.0)
    for command, values in nodes:
        kind, relative = command.upper(), command.islower()
        if kind == "Z":
            path.close()
            x, y = path.last
            before = kind
            continue
        size = _SIZES[kind]
        for index in range(0, len(values) - size + 1, size):
            step = list(values[index:index + size])
            if relative:
                if kind == "V":
                    step[0] += y
                elif kind == "A":
                    step[5], step[6] = step[5] + x, step[6] + y
                else:
                    step = [value + (y if place % 2 else x) for place, value in enumerate(step)]
            if kind == "M" and not index:
                path.moveTo(*step)
            elif kind in "ML":
                path.lineTo(*step)
            elif kind == "H":
                step = [step[0], y]
                path.lineTo(*step)
            elif kind == "V":
                step = [x, step[0]]
                path.lineTo(*step)
            elif kind in "CS":
                if kind == "S":
                    step = [2 * x - handle[0], 2 * y - handle[1]] + step if before in ("C", "S") else [x, y] + step
                path.cubicTo(*step)
                handle = (step[2], step[3])
            elif kind in "QT":
                if kind == "T":
                    step = [2 * x - handle[0], 2 * y - handle[1]] + step if before in ("Q", "T") else [x, y] + step
                path.quadTo(*step)
                handle = (step[0], step[1])
            else:
                _bow(path, x, y, *step)
            x, y = step[-2:]
            before = kind
    return path


def path_of_data(text):
    return trace(Path(), nodes_of(text))


def unpacked(data):
    out = "M"
    for value in bytes(value & 255 for value in data):
        if value >= 192:
            out += _PACKED[value - 192]
        else:
            out += ("," if value >= 128 else "-" if value >= 64 else "") + str(value & 63)
    return out + "z"


def _length(value, whole=0.0, default=0.0):
    match = _LENGTH.match(str(value)) if value is not None else None
    if match is None:
        return default
    number, unit = float(match.group(1)), match.group(2)
    return number * whole / 100 if unit == "%" else number * _UNITS.get(unit, 1.0)


def _share(value, default=1.0):
    return max(0.0, min(1.0, _length(value, 1.0, default)))


def _color(value, current=-16777216):
    value = str(value or "").strip()
    lowered = value.lower()
    if not value or lowered in ("none", "transparent"):
        return None
    if lowered == "currentcolor":
        return current
    if value.startswith("#"):
        digits = value[1:]
        if len(digits) in (3, 4):
            digits = "".join(char * 2 for char in digits)
        try:
            number = int(digits, 16)
        except ValueError:
            return None
        return signed(number | 0xff000000) if len(digits) == 6 else signed(number >> 8 | (number & 255) << 24) if len(digits) == 8 else None
    if lowered.startswith("rgb"):
        parts = re.findall(r"([+-]?[\d.]+)(%?)", value)
        if len(parts) < 3:
            return None
        red, green, blue = (max(0, min(255, round(float(number) * (2.55 if unit else 1)))) for number, unit in parts[:3])
        alpha = max(0.0, min(1.0, float(parts[3][0]) / (100 if parts[3][1] else 1))) if len(parts) > 3 else 1.0
        return signed(round(alpha * 255) << 24 | red << 16 | green << 8 | blue)
    from PIL import ImageColor
    try:
        return signed(0xff000000 | int.from_bytes(bytes(ImageColor.getrgb(lowered)[:3]), "big"))
    except ValueError:
        return None


def _matrix(text):
    matrix = Matrix()
    for name, body in _MOVE.findall(str(text or "")):
        values = _numbers(body)
        step = Matrix()
        if name == "matrix" and len(values) >= 6:
            a, b, c, d, e, f = values[:6]
            step.setValues([a, c, e, b, d, f, 0, 0, 1])
        elif name == "translate" and values:
            step.setTranslate(values[0], values[1] if len(values) > 1 else 0)
        elif name == "scale" and values:
            step.setScale(values[0], values[1] if len(values) > 1 else values[0])
        elif name == "rotate" and values:
            step.setRotate(*(values[:3] if len(values) > 2 else values[:1]))
        elif name == "skewX" and values:
            step.setSkew(math.tan(math.radians(values[0])), 0)
        elif name == "skewY" and values:
            step.setSkew(0, math.tan(math.radians(values[0])))
        matrix.preConcat(step)
    return matrix


def _properties(text):
    return {name.strip(): value.replace("!important", "").strip() for name, _, value in (part.partition(":") for part in str(text or "").split(";")) if value}


class Sheet:
    def __init__(self, text, color=None):
        if isinstance(text, (bytes, bytearray)):
            text = bytes(text)
        self.color = color
        self.root = ET.fromstring(text)
        self.known = {}
        self.rules = []
        for item in self.root.iter():
            if not isinstance(item.tag, str):
                continue
            item.tag = item.tag.rsplit("}", 1)[-1]
            for name in list(item.attrib):
                if "}" in name:
                    item.attrib.setdefault(name.rsplit("}", 1)[-1], item.attrib[name])
            if item.get("id"):
                self.known.setdefault(item.get("id"), item)
            if item.tag == "style":
                for heads, body in _RULE.findall(re.sub(r"/\*.*?\*/", "", "".join(item.itertext()), flags=re.S)):
                    values = _properties(body)
                    self.rules.extend((head.strip(), values) for head in heads.split(","))
        box = _numbers(self.root.get("viewBox"))
        self.box = box if len(box) == 4 and box[2] > 0 and box[3] > 0 else None
        self.width = self.box[2] if self.box else _length(self.root.get("width"))
        self.height = self.box[3] if self.box else _length(self.root.get("height"))

    def paint(self, canvas):
        canvas.save()
        if self.box:
            canvas.translate(-self.box[0], -self.box[1])
        self.children(canvas, self.root, self.style(self.root, {}), 0)
        canvas.restore()

    def style(self, item, above):
        style = {name: above[name] for name in _INHERITED if name in above}
        style.update(item.attrib)
        classes = str(item.get("class") or "").split()
        for order in (0, 1, 2):
            for head, values in self.rules:
                tag, mark, name = re.match(r"([\w*-]*)([.#]?)([\w-]*)$", head).groups() if re.match(r"([\w*-]*)([.#]?)([\w-]*)$", head) else ("?", "", "")
                if tag not in ("", "*", item.tag) or (0 if not mark else 1 if mark == "." else 2) != order:
                    continue
                if not mark and tag or mark == "." and name in classes or mark == "#" and name == item.get("id"):
                    style.update(values)
        style.update(_properties(item.get("style")))
        for name, value in list(style.items()):
            if value == "inherit":
                style[name] = above.get(name)
        return style

    def linked(self, value):
        match = re.match(r"\s*url\(\s*['\"]?#([^)'\"]+)", str(value or ""))
        return self.known.get(match.group(1)) if match else None

    def children(self, canvas, item, style, depth):
        for child in item:
            if isinstance(child.tag, str) and child.tag not in _HIDDEN:
                self.draw(canvas, child, style, depth + 1)

    def draw(self, canvas, item, above, depth):
        style = self.style(item, above)
        if depth > 32 or style.get("display") == "none":
            return
        level = canvas.save()
        if style.get("transform"):
            canvas.concat(_matrix(style["transform"]))
        shape = self.shape(item, style) if item.tag in _SHAPES else None
        clip = self.linked(style.get("clip-path"))
        if clip is not None:
            canvas.clipPath(self.outline(clip, style, shape))
        opacity = _share(style.get("opacity"))
        mask = self.linked(style.get("mask"))
        if opacity < 1 or mask is not None:
            canvas.saveLayerAlpha(None, round(opacity * 255))
        visible = style.get("visibility") not in ("hidden", "collapse")
        if shape is not None:
            if visible:
                self.fill(canvas, shape, style)
                self.stroke(canvas, shape, style)
        elif item.tag in ("g", "a", "switch", "svg"):
            if item.tag == "svg":
                canvas.translate(_length(style.get("x"), self.width), _length(style.get("y"), self.height))
            self.children(canvas, item, style, depth)
        elif item.tag == "use":
            target = self.known.get(str(item.get("href") or "")[1:])
            if target is not None:
                canvas.translate(_length(item.get("x"), self.width), _length(item.get("y"), self.height))
                if target.tag == "symbol":
                    box = _numbers(target.get("viewBox"))
                    width, height = _length(item.get("width"), self.width), _length(item.get("height"), self.height)
                    if len(box) == 4 and box[2] and box[3] and width and height:
                        scale = min(width / box[2], height / box[3])
                        canvas.translate((width - box[2] * scale) / 2, (height - box[3] * scale) / 2)
                        canvas.scale(scale, scale)
                        canvas.translate(-box[0], -box[1])
                    self.children(canvas, target, self.style(target, style), depth)
                else:
                    self.draw(canvas, target, style, depth + 1)
        elif item.tag == "text" and visible:
            self.text(canvas, item, style)
        elif item.tag == "image" and visible:
            self.image(canvas, item, style)
        if mask is not None:
            brush = Paint()
            brush.setXfermode(PorterDuffXfermode(PorterDuff.Mode.DST_IN))
            brush.setColorFilter(ColorMatrixColorFilter([0.0] * 15 + [0.2125, 0.7154, 0.0721, 0.0, 0.0]))
            canvas.saveLayer(None, brush)
            self.children(canvas, mask, self.style(mask, {}), depth)
            canvas.restore()
        canvas.restoreToCount(level)

    def shape(self, item, style):
        path = Path()
        across, down = self.width, self.height
        diagonal = math.hypot(across, down) / math.sqrt(2)
        if item.tag == "path":
            trace(path, nodes_of(style.get("d")))
        elif item.tag == "rect":
            x, y = _length(style.get("x"), across), _length(style.get("y"), down)
            width, height = _length(style.get("width"), across), _length(style.get("height"), down)
            rx, ry = _length(style.get("rx"), across, None), _length(style.get("ry"), down, None)
            rx, ry = rx if rx is not None else ry or 0.0, ry if ry is not None else rx or 0.0
            if width > 0 and height > 0:
                if rx > 0 and ry > 0:
                    path.addRoundRect(x, y, x + width, y + height, min(rx, width / 2), min(ry, height / 2), Path.Direction.CW)
                else:
                    path.addRect(x, y, x + width, y + height, Path.Direction.CW)
        elif item.tag in ("circle", "ellipse"):
            x, y = _length(style.get("cx"), across), _length(style.get("cy"), down)
            rx = _length(style.get("r"), diagonal) if item.tag == "circle" else _length(style.get("rx"), across)
            ry = rx if item.tag == "circle" else _length(style.get("ry"), down)
            if rx > 0 and ry > 0:
                path.addOval(x - rx, y - ry, x + rx, y + ry, Path.Direction.CW)
        elif item.tag == "line":
            path.moveTo(_length(style.get("x1"), across), _length(style.get("y1"), down))
            path.lineTo(_length(style.get("x2"), across), _length(style.get("y2"), down))
        else:
            points = _numbers(style.get("points"))
            for index in range(0, len(points) - 1, 2):
                (path.lineTo if index else path.moveTo)(points[index], points[index + 1])
            if item.tag == "polygon":
                path.close()
        return path

    def outline(self, clip, style, shape):
        whole = Path()
        for child in clip:
            if isinstance(child.tag, str) and child.tag == "use":
                child = self.known.get(str(child.get("href") or "")[1:])
            if child is None or child.tag not in _SHAPES:
                continue
            values = self.style(child, style)
            path = self.shape(child, values)
            if values.get("clip-rule") == "evenodd":
                path.setFillType(Path.FillType.EVEN_ODD)
            if values.get("transform"):
                path.transform(_matrix(values["transform"]))
            if whole.isEmpty():
                whole = path
            else:
                whole.op(path, Path.Op.UNION)
        if clip.get("transform"):
            whole.transform(_matrix(clip.get("transform")))
        if clip.get("clipPathUnits") == "objectBoundingBox" and shape is not None:
            whole.transform(self.spread(shape))
        return whole

    def spread(self, shape):
        box, matrix = RectF(), Matrix()
        shape.computeBounds(box, True)
        matrix.setScale(max(box.width(), 1e-6), max(box.height(), 1e-6))
        matrix.postTranslate(box.left, box.top)
        return matrix

    def gradient(self, item, shape):
        chain = [item]
        while len(chain) < 8 and chain[-1].get("href"):
            parent = self.known.get(chain[-1].get("href")[1:])
            if parent is None or parent in chain:
                break
            chain.append(parent)
        values = {}
        for parent in reversed(chain):
            values.update(parent.attrib)
        stops = next(([child for child in parent if child.tag == "stop"] for parent in chain if any(child.tag == "stop" for child in parent)), [])
        colors, places = [], []
        for stop in stops:
            style = self.style(stop, {})
            color = _color(style.get("stop-color", "black"), _color(style.get("color")) or -16777216)
            alpha = (0 if color is None else (color >> 24 & 255)) * _share(style.get("stop-opacity"))
            colors.append(signed(round(alpha) << 24 | (color or 0) & 0xffffff))
            places.append(max(places[-1] if places else 0.0, _share(stop.get("offset"), 0.0)))
        if not colors:
            return None
        if len(colors) == 1:
            colors, places = colors * 2, [0.0, 1.0]
        inside = values.get("gradientUnits") != "userSpaceOnUse"
        across, down = (1.0, 1.0) if inside else (self.width, self.height)
        diagonal = math.hypot(across, down) / math.sqrt(2)
        tile = {"reflect": Shader.TileMode.MIRROR, "repeat": Shader.TileMode.REPEAT}.get(values.get("spreadMethod"), Shader.TileMode.CLAMP)
        if item.tag == "linearGradient":
            shader = LinearGradient(_length(values.get("x1"), across), _length(values.get("y1"), down), _length(values.get("x2"), across, across), _length(values.get("y2"), down), colors, places, tile)
        else:
            x, y = _length(values.get("cx"), across, across / 2), _length(values.get("cy"), down, down / 2)
            radius = max(1e-6, _length(values.get("r"), diagonal, diagonal / 2))
            fx, fy = _length(values.get("fx"), across, x), _length(values.get("fy"), down, y)
            shader = RadialGradient(x, y, radius, colors, places, tile) if (fx, fy) == (x, y) else RadialGradient(fx, fy, 0.0, x, y, radius, colors, places, tile)
        matrix = self.spread(shape) if inside else Matrix()
        if values.get("gradientTransform"):
            matrix.preConcat(_matrix(values["gradientTransform"]))
        shader.setLocalMatrix(matrix)
        return shader

    def brush(self, value, opacity, style, shape):
        brush = Paint(Paint.ANTI_ALIAS_FLAG)
        shader = None
        source = self.linked(value)
        if source is not None and source.tag in ("linearGradient", "radialGradient"):
            shader = self.gradient(source, shape)
        if shader is None:
            color = _color(re.sub(r"^\s*url\([^)]*\)", "", str(value or "")), _color(style.get("color")) or -16777216)
            if color is None:
                return None
        else:
            color = -16777216
            if self.color is None:
                brush.setShader(shader)
        if self.color is not None:
            color = self.color
        brush.setColor(signed(round((color >> 24 & 255) * opacity) << 24 | color & 0xffffff))
        return brush

    def fill(self, canvas, shape, style):
        brush = self.brush(style.get("fill", "black"), _share(style.get("fill-opacity")), style, shape)
        if brush is not None:
            shape.setFillType(Path.FillType.EVEN_ODD if style.get("fill-rule") == "evenodd" else Path.FillType.WINDING)
            canvas.drawPath(shape, brush)

    def stroke(self, canvas, shape, style):
        width = _length(style.get("stroke-width"), self.width, 1.0)
        brush = self.brush(style.get("stroke"), _share(style.get("stroke-opacity")), style, shape) if width > 0 else None
        if brush is None:
            return
        brush.setStyle(Paint.Style.STROKE)
        brush.setStrokeWidth(width)
        brush.setStrokeCap({"round": Paint.Cap.ROUND, "square": Paint.Cap.SQUARE}.get(style.get("stroke-linecap"), Paint.Cap.BUTT))
        brush.setStrokeJoin({"round": Paint.Join.ROUND, "bevel": Paint.Join.BEVEL}.get(style.get("stroke-linejoin"), Paint.Join.MITER))
        brush.setStrokeMiter(_length(style.get("stroke-miterlimit"), 1.0, 4.0))
        dashes = _numbers(style.get("stroke-dasharray"))
        if dashes and any(dashes) and min(dashes) >= 0:
            brush.setPathEffect(DashPathEffect(dashes * 2 if len(dashes) % 2 else dashes, _length(style.get("stroke-dashoffset"))))
        canvas.drawPath(shape, brush)

    def text(self, canvas, item, style):
        text = " ".join("".join(item.itertext()).split())
        box = Path()
        size = _length(style.get("font-size"), 16.0, 16.0)
        x, y = _length((_numbers(style.get("x")) or [0])[0]), _length((_numbers(style.get("y")) or [0])[0])
        box.addRect(x, y - size, x + size * len(text) / 2, y, Path.Direction.CW)
        brush = self.brush(style.get("fill", "black"), _share(style.get("fill-opacity")), style, box)
        if brush is None or not text:
            return
        weight = str(style.get("font-weight") or "")
        bold = weight in ("bold", "bolder") or weight.isdigit() and int(weight) >= 600
        brush.setTypeface(Typeface.create(Typeface.DEFAULT, (Typeface.BOLD if bold else 0) | (Typeface.ITALIC if style.get("font-style") in ("italic", "oblique") else 0)))
        brush.setTextSize(size)
        brush.setTextAlign({"middle": Paint.Align.CENTER, "end": Paint.Align.RIGHT}.get(style.get("text-anchor"), Paint.Align.LEFT))
        canvas.drawText(text, x, y, brush)

    def image(self, canvas, item, style):
        head, _, body = str(item.get("href") or "").partition(",")
        if not head.startswith("data:") or not head.endswith(";base64"):
            return
        data = base64.b64decode(re.sub(r"\s+", "", body))
        bitmap = BitmapFactory.decodeByteArray(data, 0, len(data))
        if bitmap is None:
            return
        x, y = _length(style.get("x"), self.width), _length(style.get("y"), self.height)
        width, height = _length(style.get("width"), self.width, bitmap.getWidth()), _length(style.get("height"), self.height, bitmap.getHeight())
        if style.get("preserveAspectRatio") != "none":
            scale = min(width / bitmap.getWidth(), height / bitmap.getHeight())
            wide, high = bitmap.getWidth() * scale, bitmap.getHeight() * scale
            x, y, width, height = x + (width - wide) / 2, y + (height - high) / 2, wide, high
        canvas.drawBitmap(bitmap, None, RectF(x, y, x + width, y + height), Paint(Paint.FILTER_BITMAP_FLAG))


def _source(value):
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, str):
        if "<" not in value and os.path.isfile(value):
            with open(value, "rb") as file:
                return file.read()
        return value
    if hasattr(value, "getAbsolutePath"):
        with open(str(value.getAbsolutePath()), "rb") as file:
            return file.read()
    if isinstance(value, os.PathLike):
        with open(value, "rb") as file:
            return file.read()
    for name in ("readAllBytes", "read"):
        if hasattr(value, name) and not is_phantom(value):
            found = getattr(value, name)()
            return found if isinstance(found, str) else bytes(item & 255 for item in found)
    return None


def _sheet(value, color=None):
    text = _source(value)
    if not text:
        return None
    try:
        return Sheet(text, color)
    except (ET.ParseError, ValueError):
        return None


class SvgDrawable(Drawable):
    _path = "org.telegram.messenger.SvgHelper.SvgDrawable"

    def __init__(self, width=0, height=0, picture=None):
        self.width, self.height = int(width), int(height)
        self.picture = picture
        self.aspectFill, self.aspectCenter = True, False
        self.color = None

    def getIntrinsicWidth(self):
        return self.width

    def getIntrinsicHeight(self):
        return self.height

    def setAspectFill(self, value):
        self.aspectFill = bool(value)

    def setAspectCenter(self, value):
        self.aspectCenter = bool(value)

    def overrideWidthAndHeight(self, width, height):
        self.width, self.height = int(width), int(height)

    def setColor(self, value):
        self.color = single(value)
        self.invalidateSelf()

    def setColorKey(self, value, *args):
        self.setColor(phantom("org.telegram.ui.ActionBar.Theme").getColor(value))

    def setPaint(self, paint):
        if isinstance(paint, Paint):
            self.setColor(paint.getColor())

    def setupGradient(self, key, *args):
        alpha = next((float(value) for value in args if isinstance(value, (int, float)) and not isinstance(value, bool)), 1.0)
        color = int(real(phantom("org.telegram.ui.ActionBar.Theme").getColor(key), 0) or 0)
        self.setColor(signed(int((color >> 24 & 255) / 2 * alpha) << 24 | color & 0xffffff))

    def setParent(self, value):
        pass

    def clone(self):
        copy = SvgDrawable(self.width, self.height, self.picture)
        copy.aspectFill, copy.aspectCenter, copy.color = self.aspectFill, self.aspectCenter, self.color
        return copy

    def draw(self, canvas):
        box = self.bounds
        if self.picture is None or self.width <= 0 or self.height <= 0 or box.isEmpty():
            return
        level = canvas.save()
        change = PorterDuffColorFilter(self.color, PorterDuff.Mode.SRC_IN) if self.color is not None else self._paint_filter()
        if change is not None or self._alpha < 255:
            brush = Paint()
            brush.setAlpha(self._alpha)
            brush.setColorFilter(change)
            canvas.saveLayer(None, brush)
        across, down = box.width() / self.width, box.height() / self.height
        scale = max(across, down) if self.aspectFill else min(across, down)
        canvas.translate(box.left, box.top)
        if not self.aspectFill or self.aspectCenter:
            canvas.translate((box.width() - self.width * scale) / 2, (box.height() - self.height * scale) / 2)
        canvas.scale(scale, scale)
        canvas.drawPicture(self.picture)
        canvas.restoreToCount(level)


def _drawable(sheet, width, height, paint):
    picture = Picture()
    paint(picture.beginRecording(max(1, int(width)), max(1, int(height))))
    picture.endRecording()
    return SvgDrawable(width, height, picture)


class SvgHelper(JavaObject):
    _path = "org.telegram.messenger.SvgHelper"
    SvgDrawable = SvgDrawable

    @staticmethod
    def getBitmap(source, width, height, color=False, *args):
        color = real(color)
        sheet = _sheet(source, -1 if color is True else int(color) if color and not isinstance(color, bool) else None)
        if sheet is None:
            return None
        width, height = int(width), int(height)
        wide, high, scale = sheet.width, sheet.height, 1.0
        if wide <= 0 or high <= 0:
            wide, high = width, height
        elif width and height:
            scale = min(width / wide, height / high)
        bitmap = Bitmap.createBitmap(max(1, int(wide * scale)), max(1, int(high * scale)), Bitmap.Config.ARGB_8888)
        canvas = Canvas(bitmap)
        canvas.scale(scale, scale)
        sheet.paint(canvas)
        return bitmap

    @staticmethod
    def getBitmapByPathOnly(text, across, down, width, height):
        bitmap = Bitmap.createBitmap(max(1, int(width)), max(1, int(height)), Bitmap.Config.ARGB_8888)
        canvas = Canvas(bitmap)
        canvas.scale(width / max(across, 1e-6), height / max(down, 1e-6))
        brush = Paint(Paint.ANTI_ALIAS_FLAG)
        brush.setColor(-1)
        canvas.drawPath(path_of_data(text), brush)
        return bitmap

    @staticmethod
    def getDrawable(source, color=None):
        color = real(color)
        sheet = _sheet(source, int(color) if color is not None else None)
        return _drawable(sheet, sheet.width, sheet.height, sheet.paint) if sheet is not None else None

    @staticmethod
    def getDrawableByPath(text, width, height):
        path = path_of_data(text)
        return _drawable(None, width, height, lambda canvas: canvas.drawPath(path, Paint(Paint.ANTI_ALIAS_FLAG)))

    @staticmethod
    def doPath(text):
        return path_of_data(text)

    @staticmethod
    def decompress(data):
        return unpacked(data)


class PathDataNode(JavaObject):
    _path = "androidx.core.graphics.PathParser.PathDataNode"

    def __init__(self, kind, values=None):
        self.mType, self.mParams = (kind.mType, list(kind.mParams)) if isinstance(kind, PathDataNode) else (str(kind), list(values or ()))

    getType = lambda self: self.mType
    getParams = lambda self: self.mParams

    @staticmethod
    def nodesToPath(nodes, path):
        trace(path, [(node.mType, node.mParams) for node in nodes])


class PathParser(JavaObject):
    _path = "androidx.core.graphics.PathParser"
    PathDataNode = PathDataNode

    @staticmethod
    def createPathFromPathData(text):
        return path_of_data(text)

    @staticmethod
    def createNodesFromPathData(text):
        return ArrayList(PathDataNode(kind, values) for kind, values in nodes_of(text))

    @staticmethod
    def deepCopyNodes(nodes):
        return ArrayList(PathDataNode(node) for node in nodes)

    @staticmethod
    def nodesToPath(nodes, path):
        PathDataNode.nodesToPath(nodes, path)

    @staticmethod
    def canMorph(first, second):
        return first is not None and second is not None and [(node.mType, len(node.mParams)) for node in first] == [(node.mType, len(node.mParams)) for node in second]

    @staticmethod
    def updateNodes(target, source):
        for node, other in zip(target, source):
            node.mType, node.mParams = other.mType, list(other.mParams)


register({item._path: item for item in (SvgHelper, SvgDrawable, PathParser, PathDataNode)})
