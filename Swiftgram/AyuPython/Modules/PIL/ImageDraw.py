import _ayu
from PIL import Image as _Image, ImageFont as _ImageFont, ImageColor as _ImageColor


def _flat(xy):
    out = []
    if xy is None:
        return out
    for item in xy:
        if isinstance(item, (tuple, list)):
            out.extend(float(v) for v in item)
        else:
            out.append(float(item))
    return out


class ImageDraw:
    font = None

    def __init__(self, im, mode=None):
        self.im = im
        self.mode = mode or im.mode
        self.ink = None
        self.fill = False
        self.fontmode = "L"

    def _color(self, value):
        if value is None:
            return None
        if self.im.palette is not None:
            index = self.im._index(value)
            return [index, index, index, 255]
        return _Image._color(value, self.im.mode)

    def _run(self, op):
        if op.get("op") in ("rectangle", "rounded_rectangle", "ellipse", "polygon", "chord", "pieslice") and op.get("fill") is None and op.get("outline") is None:
            op["outline"] = self._color((255, 255, 255, 255) if self.im.mode in ("RGB", "RGBA") else 255)
        _Image._call("pil.draw", self.im._ensure(), [op])

    def getfont(self):
        if self.font is None:
            self.font = _ImageFont.load_default()
        return self.font

    def _font(self, font, font_size=None):
        if font is None:
            if font_size is not None:
                return _ImageFont.load_default(font_size)
            return self.getfont()
        if isinstance(font, _ImageFont.TransposedFont):
            return font.font
        return font

    def rectangle(self, xy, fill=None, outline=None, width=1):
        self._run({"op": "rectangle", "xy": _flat(xy), "fill": self._color(fill), "outline": self._color(outline), "width": width})

    def rounded_rectangle(self, xy, radius=0, fill=None, outline=None, width=1, corners=None):
        self._run({"op": "rounded_rectangle", "xy": _flat(xy), "radius": radius, "fill": self._color(fill), "outline": self._color(outline), "width": width})

    def ellipse(self, xy, fill=None, outline=None, width=1):
        self._run({"op": "ellipse", "xy": _flat(xy), "fill": self._color(fill), "outline": self._color(outline), "width": width})

    def circle(self, xy, radius, fill=None, outline=None, width=1):
        x, y = xy
        self.ellipse((x - radius, y - radius, x + radius, y + radius), fill, outline, width)

    def line(self, xy, fill=None, width=0, joint=None):
        self._run({"op": "line", "xy": _flat(xy), "fill": self._color(fill if fill is not None else (255, 255, 255, 255)), "width": max(1, width), "joint": joint})

    def polygon(self, xy, fill=None, outline=None, width=1):
        self._run({"op": "polygon", "xy": _flat(xy), "fill": self._color(fill), "outline": self._color(outline), "width": width})

    def regular_polygon(self, bounding_circle, n_sides, rotation=0, fill=None, outline=None, width=1):
        import math
        if len(bounding_circle) == 2:
            (x, y), r = bounding_circle
        else:
            x, y, r = bounding_circle
        points = []
        for i in range(n_sides):
            angle = math.radians(rotation - 90 + i * 360.0 / n_sides)
            points.append((x + r * math.cos(angle), y + r * math.sin(angle)))
        self.polygon(points, fill, outline, width)

    def arc(self, xy, start, end, fill=None, width=1):
        self._run({"op": "arc", "xy": _flat(xy), "start": start, "end": end, "fill": self._color(fill), "width": width})

    def chord(self, xy, start, end, fill=None, outline=None, width=1):
        self._run({"op": "chord", "xy": _flat(xy), "start": start, "end": end, "fill": self._color(fill), "outline": self._color(outline), "width": width})

    def pieslice(self, xy, start, end, fill=None, outline=None, width=1):
        self._run({"op": "pieslice", "xy": _flat(xy), "start": start, "end": end, "fill": self._color(fill), "outline": self._color(outline), "width": width})

    def point(self, xy, fill=None):
        self._run({"op": "point", "xy": _flat(xy), "fill": self._color(fill if fill is not None else (255, 255, 255, 255))})

    def bitmap(self, xy, bitmap, fill=None):
        self._run({"op": "bitmap", "xy": _flat([xy]), "image": bitmap._ensure()})

    def shape(self, shape, fill=None, outline=None):
        return None

    def text(self, xy, text, fill=None, font=None, anchor=None, spacing=4, align="left", direction=None, features=None, language=None, stroke_width=0, stroke_fill=None, embedded_color=False, *args, **kwargs):
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        font = self._font(font, kwargs.get("font_size"))
        if fill is None:
            fill = (255, 255, 255, 255) if self.im.mode in ("RGB", "RGBA") else 255
        self._run({"op": "text", "xy": _flat([xy]), "text": str(text), "fill": self._color(fill), "font": font._id, "anchor": anchor or "la", "spacing": spacing, "align": align, "stroke_width": stroke_width, "stroke_fill": self._color(stroke_fill)})

    def multiline_text(self, xy, text, fill=None, font=None, anchor=None, spacing=4, align="left", direction=None, features=None, language=None, stroke_width=0, stroke_fill=None, embedded_color=False, *args, **kwargs):
        self.text(xy, text, fill, font, anchor, spacing, align, direction, features, language, stroke_width, stroke_fill, embedded_color, **kwargs)

    def textbbox(self, xy, text, font=None, anchor=None, spacing=4, align="left", direction=None, features=None, language=None, stroke_width=0, embedded_color=False, *args, **kwargs):
        font = self._font(font, kwargs.get("font_size"))
        value = _ayu.call("pil.textbox", font._id, str(text), float(spacing), float(stroke_width), anchor or "la")
        box = value["bbox"]
        x, y = xy
        return (box[0] + int(round(x)), box[1] + int(round(y)), box[2] + int(round(x)), box[3] + int(round(y)))

    multiline_textbbox = textbbox

    def textlength(self, text, font=None, direction=None, features=None, language=None, embedded_color=False, *args, **kwargs):
        font = self._font(font, kwargs.get("font_size"))
        return font.getlength(text)

    def textsize(self, text, font=None, spacing=4, direction=None, features=None, language=None, stroke_width=0):
        font = self._font(font)
        return font.getsize_multiline(text, spacing=spacing, stroke_width=stroke_width)

    multiline_textsize = textsize


def Draw(im, mode=None):
    return ImageDraw(im, mode)


def getdraw(im=None, hints=None):
    return (None, None)


def floodfill(image, xy, value, border=None, thresh=0):
    pixel = image.getpixel(xy)
    width, height = image.size
    stack = [tuple(int(v) for v in xy)]
    seen = set()
    while stack:
        x, y = stack.pop()
        if (x, y) in seen or x < 0 or y < 0 or x >= width or y >= height:
            continue
        seen.add((x, y))
        current = image.getpixel((x, y))
        if current != pixel:
            continue
        image.putpixel((x, y), value)
        stack.extend([(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)])
