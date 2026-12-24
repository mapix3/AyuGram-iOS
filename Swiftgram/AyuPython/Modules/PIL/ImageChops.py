from PIL import Image as _Image


def _pair(a, b, fn):
    a_rgba = a.convert("RGBA")
    b_rgba = b.convert("RGBA")
    raw_a = a_rgba.tobytes()
    raw_b = b_rgba.tobytes()
    out = bytearray(len(raw_a))
    for i in range(len(raw_a)):
        if i % 4 == 3:
            out[i] = raw_a[i]
        else:
            out[i] = max(0, min(255, int(fn(raw_a[i], raw_b[i]))))
    return _Image.frombytes("RGBA", a.size, bytes(out)).convert(a.mode)


def add(image1, image2, scale=1.0, offset=0):
    return _pair(image1, image2, lambda x, y: (x + y) / scale + offset)


def subtract(image1, image2, scale=1.0, offset=0):
    return _pair(image1, image2, lambda x, y: (x - y) / scale + offset)


def difference(image1, image2):
    return _pair(image1, image2, lambda x, y: abs(x - y))


def multiply(image1, image2):
    return _pair(image1, image2, lambda x, y: x * y / 255.0)


def screen(image1, image2):
    return _pair(image1, image2, lambda x, y: 255 - (255 - x) * (255 - y) / 255.0)


def lighter(image1, image2):
    return _pair(image1, image2, max)


def darker(image1, image2):
    return _pair(image1, image2, min)


def invert(image):
    from PIL import ImageOps
    return ImageOps.invert(image)


def blend(image1, image2, alpha):
    return _Image.blend(image1, image2, alpha)


def composite(image1, image2, mask):
    return _Image.composite(image1, image2, mask)


def duplicate(image):
    return image.copy()


def constant(image, value):
    return _Image.new("L", image.size, value)


def offset(image, xoffset, yoffset=None):
    if yoffset is None:
        yoffset = xoffset
    out = _Image.new(image.mode, image.size)
    w, h = image.size
    xoffset %= w
    yoffset %= h
    for dx in (xoffset - w, xoffset):
        for dy in (yoffset - h, yoffset):
            out.paste(image, (dx, dy))
    return out
