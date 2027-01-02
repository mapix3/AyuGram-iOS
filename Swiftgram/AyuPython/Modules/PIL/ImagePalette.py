import random as _random


class ImagePalette:
    def __init__(self, mode="RGB", palette=None):
        self.mode = mode
        self.rawmode = None
        self._colors = None
        self._palette = bytearray(palette) if palette is not None else bytearray()
        self.dirty = None

    @property
    def palette(self):
        return self._palette

    @palette.setter
    def palette(self, value):
        self._colors = None
        self._palette = value

    @property
    def colors(self):
        if self._colors is None:
            step = len(self.mode)
            found = {}
            data = bytes(self._palette)
            for start in range(0, len(data) - step + 1, step):
                found.setdefault(tuple(data[start:start + step]), start // step)
            self._colors = found
        return self._colors

    @colors.setter
    def colors(self, value):
        self._colors = value

    def copy(self):
        other = ImagePalette(self.mode, bytes(self._palette))
        other.rawmode = self.rawmode
        other.dirty = self.dirty
        return other

    def getdata(self):
        if self.rawmode:
            return self.rawmode, self._palette
        return self.mode, self.tobytes()

    def tobytes(self):
        if self.rawmode:
            raise ValueError("palette contains raw palette data")
        return bytes(self._palette)

    tostring = tobytes

    def _free(self, image):
        step = len(self.mode)
        index = len(self._palette) // step
        special = ()
        if image is not None:
            special = (image.info.get("background"), image.info.get("transparency"))
            while index in special:
                index += 1
        if index >= 256 and image is not None:
            used = image.histogram()
            for candidate in range(255, -1, -1):
                if used[candidate] == 0 and candidate not in special:
                    return candidate
        if index >= 256:
            raise ValueError("cannot allocate more than 256 colors")
        return index

    def getcolor(self, color, image=None):
        if self.rawmode:
            raise ValueError("palette contains raw palette data")
        if isinstance(color, list):
            color = tuple(color)
        if not isinstance(color, tuple):
            raise ValueError("unknown color specifier: " + repr(color))
        color = tuple(int(value) & 255 for value in color)
        if self.mode == "RGB":
            if len(color) == 4:
                if color[3] != 255:
                    raise ValueError("cannot add non-opaque RGBA color to RGB palette")
                color = color[:3]
        elif self.mode == "RGBA" and len(color) == 3:
            color = color + (255,)
        step = len(self.mode)
        if len(color) != step:
            raise ValueError("unknown color specifier: " + repr(color))
        known = self.colors
        if color in known:
            return known[color]
        index = self._free(image)
        data = bytearray(self._palette)
        while len(data) < index * step:
            data.extend(bytes([len(data) // step] * 3 + [255])[:step])
        data[index * step:index * step + step] = bytes(color)
        self._palette = data
        known[color] = index
        self.dirty = 1
        return index

    def save(self, fp):
        if self.rawmode:
            raise ValueError("palette contains raw palette data")
        opened = isinstance(fp, str)
        target = open(fp, "w") if opened else fp
        try:
            target.write("# Palette\n")
            target.write("# Mode: " + self.mode + "\n")
            step = len(self.mode)
            for index in range(256):
                values = [str(self._palette[index * step + band]) if index * step + band < len(self._palette) else "0" for band in range(step)]
                target.write(str(index) + " " + " ".join(values) + "\n")
        finally:
            if opened:
                target.close()


def raw(rawmode, data):
    palette = ImagePalette()
    palette.rawmode = rawmode
    palette.palette = data
    palette.dirty = 1
    return palette


def make_linear_lut(black, white):
    if black != 0:
        raise NotImplementedError("unavailable when black is non-zero")
    return [white * index // 255 for index in range(256)]


def make_gamma_lut(exp):
    return [int(((index / 255.0) ** exp) * 255.0 + 0.5) for index in range(256)]


def negative(mode="RGB"):
    ramp = list(range(255, -1, -1))
    return ImagePalette(mode, bytes(value for value in ramp for _ in range(len(mode))))


def random(mode="RGB"):
    return ImagePalette(mode, bytes(_random.randint(0, 255) for _ in range(256 * len(mode))))


def sepia(white="#fff0c0"):
    from PIL import ImageColor
    bands = [make_linear_lut(0, band) for band in ImageColor.getrgb(white)[:3]]
    return ImagePalette("RGB", bytes(bands[band][index] for index in range(256) for band in range(3)))


def wedge(mode="RGB"):
    return ImagePalette(mode, bytes(index for index in range(256) for _ in range(len(mode))))
