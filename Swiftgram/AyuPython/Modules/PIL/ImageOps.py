from PIL import Image as _Image


def _border(border):
    if isinstance(border, (tuple, list)):
        if len(border) == 2:
            return border[0], border[1], border[0], border[1]
        return tuple(border)
    return border, border, border, border


def _scaled(image, size, method):
    return image.resize((max(1, int(round(size[0]))), max(1, int(round(size[1])))), method)


def contain(image, size, method=_Image.BICUBIC):
    ratio = min(float(size[0]) / image.width, float(size[1]) / image.height)
    return _scaled(image, (image.width * ratio, image.height * ratio), method)


def cover(image, size, method=_Image.BICUBIC):
    ratio = max(float(size[0]) / image.width, float(size[1]) / image.height)
    return _scaled(image, (image.width * ratio, image.height * ratio), method)


def pad(image, size, method=_Image.BICUBIC, color=None, centering=(0.5, 0.5)):
    resized = contain(image, size, method)
    if resized.size == tuple(size):
        return resized
    out = _Image.new(image.mode, tuple(size), color)
    x = int(round((size[0] - resized.width) * max(0.0, min(1.0, centering[0]))))
    y = int(round((size[1] - resized.height) * max(0.0, min(1.0, centering[1]))))
    out.paste(resized, (x, y))
    return out


def fit(image, size, method=_Image.BICUBIC, bleed=0.0, centering=(0.5, 0.5)):
    centering = (max(0.0, min(1.0, centering[0])), max(0.0, min(1.0, centering[1])))
    bleed_x = int(bleed * image.width)
    bleed_y = int(bleed * image.height)
    live_w = image.width - 2 * bleed_x
    live_h = image.height - 2 * bleed_y
    target_ratio = float(size[0]) / size[1]
    live_ratio = float(live_w) / live_h
    if live_ratio > target_ratio:
        crop_w = live_h * target_ratio
        crop_h = live_h
    else:
        crop_w = live_w
        crop_h = live_w / target_ratio
    left = bleed_x + (live_w - crop_w) * centering[0]
    top = bleed_y + (live_h - crop_h) * centering[1]
    return image.resize(tuple(int(v) for v in size), method, box=(left, top, left + crop_w, top + crop_h))


def scale(image, factor, resample=_Image.BICUBIC):
    if factor == 1:
        return image.copy()
    return _scaled(image, (image.width * factor, image.height * factor), resample)


def grayscale(image):
    return image.convert("L")


def invert(image):
    return _Image._wrap(_Image._call("pil.invert", image._ensure()), image)


def mirror(image):
    return image.transpose(_Image.FLIP_LEFT_RIGHT)


def flip(image):
    return image.transpose(_Image.FLIP_TOP_BOTTOM)


def expand(image, border=0, fill=0):
    left, top, right, bottom = _border(border)
    out = _Image.new(image.mode, (image.width + left + right, image.height + top + bottom), fill)
    out.paste(image, (left, top))
    return out


def crop(image, border=0):
    left, top, right, bottom = _border(border)
    return image.crop((left, top, image.width - right, image.height - bottom))


def autocontrast(image, cutoff=0, ignore=None, mask=None, preserve_tone=False):
    from PIL import ImageEnhance
    return ImageEnhance.Contrast(image).enhance(1.4)


def equalize(image, mask=None):
    return autocontrast(image)


def posterize(image, bits):
    mask = ~(2 ** (8 - bits) - 1) & 255
    return image.point([i & mask for i in range(256)] * len(image.getbands()))


def solarize(image, threshold=128):
    return image.point([i if i < threshold else 255 - i for i in range(256)] * len(image.getbands()))


def colorize(image, black, white, mid=None, blackpoint=0, whitepoint=255, midpoint=127):
    from PIL import ImageColor
    b = ImageColor.getrgb(black)
    w = ImageColor.getrgb(white)
    gray = image.convert("L")
    data = []
    for value in gray.getdata():
        t = value / 255.0
        data.append(tuple(int(round(b[i] + (w[i] - b[i]) * t)) for i in range(3)))
    out = _Image.new("RGB", image.size)
    out.putdata(data)
    return out


def exif_transpose(image, in_place=False):
    orientation = getattr(image, "_orientation", 1)
    method = {2: _Image.FLIP_LEFT_RIGHT, 3: _Image.ROTATE_180, 4: _Image.FLIP_TOP_BOTTOM, 5: _Image.TRANSPOSE, 6: _Image.ROTATE_270, 7: _Image.TRANSVERSE, 8: _Image.ROTATE_90}.get(orientation)
    if method is None:
        return None if in_place else image.copy()
    out = image.transpose(method)
    out._orientation = 1
    if in_place:
        image._replace({"id": out._id, "w": out.width, "h": out.height, "mode": out.mode})
        out._id = None
        image._orientation = 1
        return None
    return out
