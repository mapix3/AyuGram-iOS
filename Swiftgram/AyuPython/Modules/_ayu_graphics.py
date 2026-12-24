import math
import weakref
import _ayu
import _ayu_java
from _ayu_java import JavaObject, ArrayList, Phantom, implements, is_phantom, java_enum, notify, provide, register

DENSITY = 3.0
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
BATCH = 600


def signed(value):
    value = int(value) & 0xffffffff
    return value - 0x100000000 if value > 0x7fffffff else value


def listed(value):
    return not isinstance(value, (str, Phantom)) and hasattr(value, "__len__")


def number(value):
    value = float(value)
    if value != value or value in (math.inf, -math.inf):
        return 0
    value = round(max(-1e7, min(1e7, value)), 3)
    return int(value) if value == int(value) else value


def matrix_of(value):
    values = value.values
    return values[0], values[3], values[1], values[4], values[2], values[5]


def times(left, right):
    a, b, c, d, x, y = left
    e, f, g, h, u, v = right
    return a * e + c * f, b * e + d * f, a * g + c * h, b * g + d * h, a * u + c * v + x, b * u + d * v + y


def mapped(matrix, x, y):
    a, b, c, d, dx, dy = matrix
    return a * x + c * y + dx, b * x + d * y + dy


def inverted(matrix):
    a, b, c, d, x, y = matrix
    scale = a * d - b * c
    if abs(scale) < 1e-12:
        return None
    return d / scale, -b / scale, -c / scale, a / scale, (c * y - d * x) / scale, (b * x - a * y) / scale


def bounds_of(points):
    xs, ys = [item[0] for item in points], [item[1] for item in points]
    return min(xs), min(ys), max(xs), max(ys)


def mapped_box(matrix, box):
    return bounds_of([mapped(matrix, x, y) for x in (box[0], box[2]) for y in (box[1], box[3])])


class _Channel:
    def __init__(self, shift):
        self.shift = shift

    def __get__(self, owner, cls):
        shift = self.shift
        if owner is not None:
            return lambda: (owner.value >> shift & 255) / 255
        return lambda color: color.value >> shift & 255 if isinstance(color, Color) else int(color) >> shift & 255


class Color(JavaObject):
    _path = "android.graphics.Color"
    BLACK = -16777216
    WHITE = -1
    RED = -65536
    GREEN = -16711936
    BLUE = -16776961
    YELLOW = -256
    CYAN = -16711681
    MAGENTA = -65281
    GRAY = -7829368
    LTGRAY = -3355444
    DKGRAY = -12303292
    TRANSPARENT = 0
    _names = {"black": BLACK, "white": WHITE, "red": RED, "green": GREEN, "blue": BLUE, "yellow": YELLOW, "cyan": CYAN, "aqua": CYAN, "magenta": MAGENTA, "fuchsia": MAGENTA, "gray": GRAY, "grey": GRAY, "lightgray": LTGRAY, "lightgrey": LTGRAY, "darkgray": DKGRAY, "darkgrey": DKGRAY, "lime": GREEN, "maroon": -8388608, "navy": -16777088, "olive": -8355840, "purple": -8388480, "silver": -4144960, "teal": -16744320, "transparent": 0}
    alpha = _Channel(24)
    red = _Channel(16)
    green = _Channel(8)
    blue = _Channel(0)

    def __init__(self, value=0):
        self.value = signed(value)

    @staticmethod
    def valueOf(*args):
        if len(args) == 1:
            return Color(args[0])
        return Color(Color.argb(float(args[3]) if len(args) > 3 else 1.0, float(args[0]), float(args[1]), float(args[2])))

    def toArgb(self=None):
        return self.value if isinstance(self, Color) else signed(self)

    def pack(self=None, *args):
        if args:
            return Color.valueOf(self, *args).value
        return self.value if isinstance(self, Color) else signed(self)

    def getComponents(self):
        return ArrayList([self.red(), self.green(), self.blue(), self.alpha()])

    def equals(self, other):
        return isinstance(other, Color) and other.value == self.value

    __eq__ = equals

    def __hash__(self):
        return self.value

    @staticmethod
    def parseColor(text):
        text = str(text).strip()
        if text.startswith("#"):
            body = text[1:]
            if len(body) == 6:
                return signed(0xff000000 | int(body, 16))
            if len(body) == 8:
                return signed(int(body, 16))
        found = Color._names.get(text.lower())
        if found is None:
            raise ValueError("Unknown color")
        return found

    @staticmethod
    def argb(alpha, red, green, blue):
        values = [int(value * 255 + 0.5) if isinstance(value, float) and 0 <= value <= 1 else int(value) & 255 for value in (alpha, red, green, blue)]
        return signed(values[0] << 24 | values[1] << 16 | values[2] << 8 | values[3])

    @staticmethod
    def rgb(red, green, blue):
        return Color.argb(255, red, green, blue)

    @staticmethod
    def luminance(color):
        return ColorUtils.calculateLuminance(color)

    @staticmethod
    def colorToHSV(color, target):
        Color.RGBToHSV(Color.red(color), Color.green(color), Color.blue(color), target)

    @staticmethod
    def RGBToHSV(red, green, blue, target):
        import colorsys
        hue, saturation, value = colorsys.rgb_to_hsv(int(red) / 255, int(green) / 255, int(blue) / 255)
        target[0], target[1], target[2] = hue * 360, saturation, value

    @staticmethod
    def HSVToColor(*args):
        import colorsys
        alpha = 255 if len(args) == 1 else int(args[0])
        hue, saturation, value = args[-1]
        red, green, blue = colorsys.hsv_to_rgb(hue % 360 / 360, max(0.0, min(1.0, saturation)), max(0.0, min(1.0, value)))
        return Color.argb(alpha, int(red * 255 + 0.5), int(green * 255 + 0.5), int(blue * 255 + 0.5))


def _linear(value):
    value /= 255
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


class ColorUtils(JavaObject):
    _path = "androidx.core.graphics.ColorUtils"

    @staticmethod
    def setAlphaComponent(color, alpha):
        if not 0 <= int(alpha) <= 255:
            raise ValueError("alpha must be between 0 and 255.")
        return signed((int(color) & 0xffffff) | int(alpha) << 24)

    @staticmethod
    def blendARGB(left, right, ratio):
        return Color.argb(*[int((int(left) >> shift & 255) * (1 - ratio) + (int(right) >> shift & 255) * ratio) for shift in (24, 16, 8, 0)])

    @staticmethod
    def calculateLuminance(color):
        return 0.2126 * _linear(Color.red(color)) + 0.7152 * _linear(Color.green(color)) + 0.0722 * _linear(Color.blue(color))

    @staticmethod
    def calculateContrast(front, back):
        if Color.alpha(front) < 255:
            front = ColorUtils.compositeColors(front, back)
        first, second = ColorUtils.calculateLuminance(front) + 0.05, ColorUtils.calculateLuminance(back) + 0.05
        return max(first, second) / min(first, second)

    @staticmethod
    def calculateMinimumAlpha(front, back, ratio):
        if ColorUtils.calculateContrast(ColorUtils.setAlphaComponent(front, 255), back) < ratio:
            return -1
        low, high = 0, 255
        while high - low > 1:
            middle = (low + high) // 2
            if ColorUtils.calculateContrast(ColorUtils.setAlphaComponent(front, middle), back) < ratio:
                low = middle
            else:
                high = middle
        return high

    @staticmethod
    def compositeColors(front, back):
        first, second = Color.alpha(front), Color.alpha(back)
        alpha = 255 - (255 - second) * (255 - first) // 255
        if alpha == 0:
            return 0
        return Color.argb(alpha, *[(255 * (int(front) >> shift & 255) * first + (int(back) >> shift & 255) * second * (255 - first)) // (alpha * 255) for shift in (16, 8, 0)])

    @staticmethod
    def RGBToHSL(red, green, blue, target):
        import colorsys
        hue, light, saturation = colorsys.rgb_to_hls(int(red) / 255, int(green) / 255, int(blue) / 255)
        target[0], target[1], target[2] = hue * 360, saturation, light

    @staticmethod
    def colorToHSL(color, target):
        ColorUtils.RGBToHSL(Color.red(color), Color.green(color), Color.blue(color), target)

    @staticmethod
    def HSLToColor(values):
        import colorsys
        red, green, blue = colorsys.hls_to_rgb(values[0] % 360 / 360, max(0.0, min(1.0, values[2])), max(0.0, min(1.0, values[1])))
        return Color.argb(255, int(red * 255 + 0.5), int(green * 255 + 0.5), int(blue * 255 + 0.5))

    @staticmethod
    def blendHSL(first, second, ratio, target):
        delta = (second[0] - first[0] + 540) % 360 - 180
        target[0] = (first[0] + delta * ratio) % 360
        target[1], target[2] = first[1] + (second[1] - first[1]) * ratio, first[2] + (second[2] - first[2]) * ratio

    @staticmethod
    def colorToXYZ(color, target):
        red, green, blue = _linear(Color.red(color)), _linear(Color.green(color)), _linear(Color.blue(color))
        target[0] = 100 * (red * 0.4124 + green * 0.3576 + blue * 0.1805)
        target[1] = 100 * (red * 0.2126 + green * 0.7152 + blue * 0.0722)
        target[2] = 100 * (red * 0.0193 + green * 0.1192 + blue * 0.9505)

    @staticmethod
    def colorToLAB(color, target):
        xyz = [0, 0, 0]
        ColorUtils.colorToXYZ(color, xyz)
        x, y, z = [value ** (1 / 3) if value > 0.008856 else (903.3 * value + 16) / 116 for value in (xyz[0] / 95.047, xyz[1] / 100, xyz[2] / 108.883)]
        target[0], target[1], target[2] = max(0.0, 116 * y - 16), 500 * (x - y), 200 * (y - z)

    @staticmethod
    def LABToColor(light, first, second):
        y = (light + 16) / 116
        x, z = first / 500 + y, y - second / 200
        x, z = [value ** 3 if value ** 3 > 0.008856 else (116 * value - 16) / 903.3 for value in (x, z)]
        y = y ** 3 if light > 903.3 * 0.008856 else light / 903.3
        x, z = x * 0.95047, z * 1.08883
        channels = (x * 3.2406 - y * 1.5372 - z * 0.4986, -x * 0.9689 + y * 1.8758 + z * 0.0415, x * 0.0557 - y * 0.2040 + z * 1.0570)
        return Color.argb(255, *[max(0, min(255, int((12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055) * 255 + 0.5))) for value in channels])

    @staticmethod
    def distanceEuclidean(first, second):
        return math.dist(list(first), list(second))


class Point(JavaObject):
    _path = "android.graphics.Point"

    def __init__(self, x=0, y=0):
        if isinstance(x, Point):
            x, y = x.x, x.y
        self.x = x
        self.y = y

    def set(self, x, y=0):
        if isinstance(x, Point):
            x, y = x.x, x.y
        self.x = x
        self.y = y

    def offset(self, x, y):
        self.x += x
        self.y += y

    def negate(self):
        self.x, self.y = -self.x, -self.y

    def equals(self, x, y=None):
        if isinstance(x, Point):
            x, y = x.x, x.y
        return self.x == x and self.y == y

    def __eq__(self, other):
        return isinstance(other, Point) and self.equals(other)

    def __hash__(self):
        return hash((self.x, self.y))

    def toString(self):
        return "Point(" + str(self.x) + ", " + str(self.y) + ")"


class _Length:
    def __get__(self, owner, cls):
        return (lambda: math.hypot(owner.x, owner.y)) if owner is not None else (lambda x, y: math.hypot(x, y))


class PointF(Point):
    _path = "android.graphics.PointF"
    length = _Length()

    def toString(self):
        return "PointF(" + str(float(self.x)) + ", " + str(float(self.y)) + ")"


class Insets(JavaObject):
    _path = "android.graphics.Insets"

    def __init__(self, left=0, top=0, right=0, bottom=0):
        self.left, self.top, self.right, self.bottom = int(left), int(top), int(right), int(bottom)

    @staticmethod
    def of(left, *args):
        return Insets(left.left, left.top, left.right, left.bottom) if isinstance(left, Rect) else Insets(left, *args)

    def equals(self, other):
        return isinstance(other, Insets) and (self.left, self.top, self.right, self.bottom) == (other.left, other.top, other.right, other.bottom)

    __eq__ = equals

    def __hash__(self):
        return hash((self.left, self.top, self.right, self.bottom))


Insets.NONE = Insets()


class _Intersects:
    def __get__(self, owner, cls):
        def test(first, *args):
            if owner is None:
                second = args[0]
                return first.left < second.right and second.left < first.right and first.top < second.bottom and second.top < first.bottom
            left, top, right, bottom = _edges((first,) + args)[0]
            return owner.left < right and left < owner.right and owner.top < bottom and top < owner.bottom
        return test


def _edges(args):
    if isinstance(args[0], (Rect, Insets)):
        return (args[0].left, args[0].top, args[0].right, args[0].bottom), args[1:]
    return tuple(args[:4]), args[4:]


class Rect(JavaObject):
    _path = "android.graphics.Rect"
    intersects = _Intersects()

    def __init__(self, *args):
        self.left = self.top = self.right = self.bottom = 0
        if args:
            self.set(*args)

    def _kept(self, value):
        return int(value)

    def set(self, *args):
        if isinstance(args[0], (Rect, Insets)):
            args = _edges(args)[0]
        elif len(args) == 1 and listed(args[0]):
            args = tuple(args[0])
        self.left, self.top, self.right, self.bottom = [self._kept(value) for value in args[:4]]

    def setEmpty(self):
        self.left = self.top = self.right = self.bottom = 0

    def width(self):
        return self.right - self.left

    def height(self):
        return self.bottom - self.top

    def centerX(self):
        return (self.left + self.right) // 2

    def centerY(self):
        return (self.top + self.bottom) // 2

    def exactCenterX(self):
        return (self.left + self.right) / 2

    def exactCenterY(self):
        return (self.top + self.bottom) / 2

    def isEmpty(self):
        return self.left >= self.right or self.top >= self.bottom

    def contains(self, *args):
        if len(args) == 2:
            return self.left < self.right and self.top < self.bottom and self.left <= args[0] < self.right and self.top <= args[1] < self.bottom
        left, top, right, bottom = _edges(args)[0]
        return not self.isEmpty() and self.left <= left and self.top <= top and self.right >= right and self.bottom >= bottom

    def inset(self, *args):
        left, top, right, bottom = (args[0], args[1], args[0], args[1]) if len(args) == 2 else _edges(args)[0]
        self.left += self._kept(left)
        self.top += self._kept(top)
        self.right -= self._kept(right)
        self.bottom -= self._kept(bottom)

    def offset(self, x, y):
        self.left += self._kept(x)
        self.right += self._kept(x)
        self.top += self._kept(y)
        self.bottom += self._kept(y)

    def offsetTo(self, x, y):
        self.offset(x - self.left, y - self.top)

    def intersect(self, *args):
        if len(args) == 2:
            return self.setIntersect(*args)
        left, top, right, bottom = _edges(args)[0]
        if not (self.left < right and left < self.right and self.top < bottom and top < self.bottom):
            return False
        self.set(max(self.left, left), max(self.top, top), min(self.right, right), min(self.bottom, bottom))
        return True

    def setIntersect(self, first, second):
        if not Rect.intersects(first, second):
            return False
        self.set(max(first.left, second.left), max(first.top, second.top), min(first.right, second.right), min(first.bottom, second.bottom))
        return True

    def union(self, *args):
        if len(args) == 2:
            x, y = args
            self.set(min(self.left, x), min(self.top, y), max(self.right, x), max(self.bottom, y))
            return
        left, top, right, bottom = _edges(args)[0]
        if left < right and top < bottom:
            if self.isEmpty():
                self.set(left, top, right, bottom)
            else:
                self.set(min(self.left, left), min(self.top, top), max(self.right, right), max(self.bottom, bottom))

    def sort(self):
        self.left, self.right = min(self.left, self.right), max(self.left, self.right)
        self.top, self.bottom = min(self.top, self.bottom), max(self.top, self.bottom)

    def round(self, target):
        target.set(*[math.floor(value + 0.5) for value in (self.left, self.top, self.right, self.bottom)])

    def roundOut(self, target):
        target.set(math.floor(self.left), math.floor(self.top), math.ceil(self.right), math.ceil(self.bottom))

    def scale(self, value):
        self.set(self.left * value, self.top * value, self.right * value, self.bottom * value)

    def equals(self, other):
        return isinstance(other, Rect) and (self.left, self.top, self.right, self.bottom) == (other.left, other.top, other.right, other.bottom)

    __eq__ = equals

    def __hash__(self):
        return hash((self.left, self.top, self.right, self.bottom))

    def toShortString(self):
        return "[" + str(self.left) + "," + str(self.top) + "][" + str(self.right) + "," + str(self.bottom) + "]"

    def flattenToString(self):
        return " ".join(str(value) for value in (self.left, self.top, self.right, self.bottom))

    def toString(self):
        return type(self)._path.rsplit(".", 1)[-1] + "(" + str(self.left) + ", " + str(self.top) + " - " + str(self.right) + ", " + str(self.bottom) + ")"


class RectF(Rect):
    _path = "android.graphics.RectF"

    def _kept(self, value):
        return float(value)

    def centerX(self):
        return (self.left + self.right) / 2

    def centerY(self):
        return (self.top + self.bottom) / 2


class Matrix(JavaObject):
    _path = "android.graphics.Matrix"
    MSCALE_X, MSKEW_X, MTRANS_X, MSKEW_Y, MSCALE_Y, MTRANS_Y, MPERSP_0, MPERSP_1, MPERSP_2 = range(9)

    def __init__(self, other=None):
        self.values = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
        if isinstance(other, Matrix):
            self.values = list(other.values)

    def set(self, other=None):
        self.values = Matrix(other).values

    def reset(self):
        self.set()

    def isIdentity(self):
        return self.values == Matrix().values

    def isAffine(self):
        return self.values[6:] == [0.0, 0.0, 1.0]

    def rectStaysRect(self):
        values = self.values
        return self.isAffine() and (abs(values[1]) + abs(values[3]) < 1e-9 or abs(values[0]) + abs(values[4]) < 1e-9)

    def equals(self, other):
        return isinstance(other, Matrix) and other.values == self.values

    __eq__ = equals

    def __hash__(self):
        return hash(tuple(self.values))

    @staticmethod
    def _product(left, right):
        return [sum(left[row * 3 + index] * right[index * 3 + column] for index in range(3)) for row in range(3) for column in range(3)]

    def _pre(self, values):
        self.values = Matrix._product(self.values, values)
        return True

    def _post(self, values):
        self.values = Matrix._product(values, self.values)
        return True

    @staticmethod
    def _around(values, pivot):
        if not pivot:
            return values
        x, y = float(pivot[0]), float(pivot[1])
        return Matrix._product(Matrix._product([1.0, 0.0, x, 0.0, 1.0, y, 0.0, 0.0, 1.0], values), [1.0, 0.0, -x, 0.0, 1.0, -y, 0.0, 0.0, 1.0])

    @staticmethod
    def _moved(x, y):
        return [1.0, 0.0, float(x), 0.0, 1.0, float(y), 0.0, 0.0, 1.0]

    @staticmethod
    def _scaled(x, y, *pivot):
        return Matrix._around([float(x), 0.0, 0.0, 0.0, float(y), 0.0, 0.0, 0.0, 1.0], pivot)

    @staticmethod
    def _turned(angle, *pivot):
        sine, cosine = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        return Matrix._around([cosine, -sine, 0.0, sine, cosine, 0.0, 0.0, 0.0, 1.0], pivot)

    @staticmethod
    def _skewed(x, y, *pivot):
        return Matrix._around([1.0, float(x), 0.0, float(y), 1.0, 0.0, 0.0, 0.0, 1.0], pivot)

    def setTranslate(self, x, y):
        self.values = Matrix._moved(x, y)

    def preTranslate(self, x, y):
        return self._pre(Matrix._moved(x, y))

    def postTranslate(self, x, y):
        return self._post(Matrix._moved(x, y))

    def setScale(self, *args):
        self.values = Matrix._scaled(*args)

    def preScale(self, *args):
        return self._pre(Matrix._scaled(*args))

    def postScale(self, *args):
        return self._post(Matrix._scaled(*args))

    def setRotate(self, *args):
        self.values = Matrix._turned(*args)

    def preRotate(self, *args):
        return self._pre(Matrix._turned(*args))

    def postRotate(self, *args):
        return self._post(Matrix._turned(*args))

    def setSkew(self, *args):
        self.values = Matrix._skewed(*args)

    def preSkew(self, *args):
        return self._pre(Matrix._skewed(*args))

    def postSkew(self, *args):
        return self._post(Matrix._skewed(*args))

    def setSinCos(self, sine, cosine, *pivot):
        self.values = Matrix._around([float(cosine), -float(sine), 0.0, float(sine), float(cosine), 0.0, 0.0, 0.0, 1.0], pivot)

    def setConcat(self, left, right):
        self.values = Matrix._product(left.values, right.values)
        return True

    def preConcat(self, other):
        return self._pre(other.values)

    def postConcat(self, other):
        return self._post(other.values)

    def invert(self, target):
        a, b, c, d, e, f, g, h, i = self.values
        scale = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
        if abs(scale) < 1e-12:
            return False
        target.values = [value / scale for value in (e * i - f * h, c * h - b * i, b * f - c * e, f * g - d * i, a * i - c * g, c * d - a * f, d * h - e * g, b * g - a * h, a * e - b * d)]
        return True

    def _point(self, x, y):
        values = self.values
        depth = values[6] * x + values[7] * y + values[8] or 1.0
        return (values[0] * x + values[1] * y + values[2]) / depth, (values[3] * x + values[4] * y + values[5]) / depth

    def _pairs(self, args, convert):
        if len(args) >= 5:
            target, at, source, start, count = args[:5]
        elif len(args) == 2:
            target, at, source, start, count = args[0], 0, args[1], 0, len(args[1]) // 2
        else:
            target, at, source, start, count = args[0], 0, args[0], 0, len(args[0]) // 2
        found = [convert(source[start + index * 2], source[start + index * 2 + 1]) for index in range(count)]
        for index, (x, y) in enumerate(found):
            target[at + index * 2], target[at + index * 2 + 1] = x, y

    def mapPoints(self, *args):
        self._pairs(args, self._point)

    def mapVectors(self, *args):
        values = self.values
        self._pairs(args, lambda x, y: (values[0] * x + values[1] * y, values[3] * x + values[4] * y))

    def mapRect(self, target, source=None):
        source = target if source is None else source
        target.set(*bounds_of([self._point(x, y) for x in (source.left, source.right) for y in (source.top, source.bottom)]))
        return self.rectStaysRect()

    def mapRadius(self, radius):
        values = self.values
        return math.sqrt(math.hypot(values[0] * radius, values[3] * radius) * math.hypot(values[1] * radius, values[4] * radius))

    def getValues(self, target):
        target[:9] = list(self.values)

    def setValues(self, values):
        self.values = [float(value) for value in list(values)[:9]]

    def setRectToRect(self, source, target, fit):
        if source.isEmpty():
            self.reset()
            return False
        if target.isEmpty():
            self.values = [0.0] * 8 + [1.0]
            return True
        x, y = target.width() / source.width(), target.height() / source.height()
        left = right = 0.0
        if str(fit) != "FILL":
            value = min(x, y)
            share = {"START": 0.0, "CENTER": 0.5, "END": 1.0}[str(fit)]
            left, right = (target.width() - source.width() * value) * share, (target.height() - source.height() * value) * share
            x = y = value
        self.values = [x, 0.0, target.left - source.left * x + left, 0.0, y, target.top - source.top * y + right, 0.0, 0.0, 1.0]
        return True

    def setPolyToPoly(self, source, start, target, at, count):
        pairs = [((source[start + index * 2], source[start + index * 2 + 1]), (target[at + index * 2], target[at + index * 2 + 1])) for index in range(int(count))]
        if not pairs:
            self.reset()
            return True
        if len(pairs) == 1:
            self.setTranslate(pairs[0][1][0] - pairs[0][0][0], pairs[0][1][1] - pairs[0][0][1])
            return True
        if len(pairs) == 2:
            pairs.append(tuple((one[0] - (two[1] - one[1]), one[1] + (two[0] - one[0])) for one, two in zip(*pairs)))
        rows = []
        for (x, y), (u, v) in pairs:
            tail = [-u * x, -u * y] if len(pairs) == 4 else []
            rows.append([x, y, 1.0, 0.0, 0.0, 0.0] + tail + [u])
            tail = [-v * x, -v * y] if len(pairs) == 4 else []
            rows.append([0.0, 0.0, 0.0, x, y, 1.0] + tail + [v])
        size = len(rows)
        for column in range(size):
            pivot = max(range(column, size), key=lambda row: abs(rows[row][column]))
            if abs(rows[pivot][column]) < 1e-9:
                return False
            rows[column], rows[pivot] = rows[pivot], rows[column]
            rows[column] = [value / rows[column][column] for value in rows[column]]
            for row in range(size):
                if row != column and rows[row][column]:
                    factor = rows[row][column]
                    rows[row] = [value - factor * other for value, other in zip(rows[row], rows[column])]
        found = [row[-1] for row in rows]
        self.values = found + ([1.0] if size == 8 else [0.0, 0.0, 1.0])
        return True

    def toShortString(self):
        values = [str(value) for value in self.values]
        return "[" + ", ".join(values[:3]) + "][" + ", ".join(values[3:6]) + "][" + ", ".join(values[6:]) + "]"

    def toString(self):
        return "Matrix{" + self.toShortString() + "}"


Matrix.ScaleToFit = java_enum("android.graphics.Matrix.ScaleToFit", ("FILL", "START", "CENTER", "END"))


def arc(left, top, right, bottom, start, sweep):
    x, y, across, down = (left + right) / 2, (top + bottom) / 2, (right - left) / 2, (bottom - top) / 2
    count = max(1, math.ceil(abs(sweep) / 90 - 1e-9))
    step = math.radians(sweep) / count
    reach = 4 / 3 * math.tan(step / 4)
    angle = math.radians(start)
    out = []
    for _ in range(count):
        sine, cosine = math.sin(angle), math.cos(angle)
        angle += step
        far, near = math.sin(angle), math.cos(angle)
        out.append(("C", x + across * (cosine - reach * sine), y + down * (sine + reach * cosine), x + across * (near + reach * far), y + down * (far - reach * near), x + across * near, y + down * far))
    first = math.radians(start)
    return (x + across * math.cos(first), y + down * math.sin(first)), out


def _mapped_items(items, matrix):
    out = []
    for item in items:
        if item[0] == "B":
            out.append(("B", item[1], _mapped_items(item[2], matrix), item[3], _mapped_items(item[4], matrix), item[5]))
        else:
            values = [item[0]]
            for index in range(1, len(item), 2):
                values.extend(mapped(matrix, item[index], item[index + 1]))
            out.append(tuple(values))
    return out


def _items_box(items):
    points = []
    for item in items:
        if item[0] == "B":
            first, second = _items_box(item[2]), _items_box(item[4])
            if item[1] == "difference":
                second = None
            elif item[1] == "intersect":
                if first is None or second is None:
                    continue
                first, second = (max(first[0], second[0]), max(first[1], second[1]), min(first[2], second[2]), min(first[3], second[3])), None
                if first[0] >= first[2] or first[1] >= first[3]:
                    continue
            for box in (first, second):
                if box is not None:
                    points.extend((box[:2], box[2:]))
        else:
            points.extend((item[index], item[index + 1]) for index in range(1, len(item), 2))
    return bounds_of(points) if points else None


def flat(items):
    out = []
    for item in items:
        if item[0] == "B":
            out.append(["B", item[1], flat(item[2]), item[3], flat(item[4]), item[5]])
        else:
            out.append(item[0])
            out.extend(number(value) for value in item[1:])
    return out


class Path(JavaObject):
    _path = "android.graphics.Path"

    def __init__(self, other=None):
        self.items = []
        self.rule = Path.FillType.WINDING
        self.start = (0.0, 0.0)
        self.last = (0.0, 0.0)
        if isinstance(other, Path):
            self.set(other)

    def set(self, other):
        self.items, self.rule, self.start, self.last = list(other.items), other.rule, other.start, other.last

    def reset(self):
        self.items = []
        self.start = self.last = (0.0, 0.0)

    rewind = reset

    def isEmpty(self):
        return not self.items

    def setFillType(self, value):
        self.rule = value

    def getFillType(self):
        return self.rule

    def isInverseFillType(self):
        return str(self.rule).startswith("INVERSE")

    def toggleInverseFillType(self):
        name = str(self.rule)
        self.rule = getattr(Path.FillType, name[8:] if name.startswith("INVERSE_") else "INVERSE_" + name)

    def incReserve(self, *args):
        pass

    def isConvex(self):
        return False

    def _open(self):
        if not self.items or self.items[-1][0] in ("Z", "B"):
            point = self.start if self.items and self.items[-1][0] == "Z" else self.last if self.items else (0.0, 0.0)
            self.moveTo(*point)

    def moveTo(self, x, y):
        point = (float(x), float(y))
        if self.items and self.items[-1][0] == "M":
            self.items.pop()
        self.items.append(("M",) + point)
        self.start = self.last = point

    def rMoveTo(self, x, y):
        self.moveTo(self.last[0] + x, self.last[1] + y)

    def lineTo(self, x, y):
        self._open()
        self.last = (float(x), float(y))
        self.items.append(("L",) + self.last)

    def rLineTo(self, x, y):
        self._open()
        self.lineTo(self.last[0] + x, self.last[1] + y)

    def quadTo(self, x1, y1, x2, y2):
        self._open()
        self.last = (float(x2), float(y2))
        self.items.append(("Q", float(x1), float(y1)) + self.last)

    def rQuadTo(self, x1, y1, x2, y2):
        self._open()
        x, y = self.last
        self.quadTo(x + x1, y + y1, x + x2, y + y2)

    def cubicTo(self, x1, y1, x2, y2, x3, y3):
        self._open()
        self.last = (float(x3), float(y3))
        self.items.append(("C", float(x1), float(y1), float(x2), float(y2)) + self.last)

    def rCubicTo(self, x1, y1, x2, y2, x3, y3):
        self._open()
        x, y = self.last
        self.cubicTo(x + x1, y + y1, x + x2, y + y2, x + x3, y + y3)

    def conicTo(self, x1, y1, x2, y2, weight):
        self._open()
        x, y = self.last
        share = 4 * weight / (3 * (1 + weight))
        self.cubicTo(x + (x1 - x) * share, y + (y1 - y) * share, x2 + (x1 - x2) * share, y2 + (y1 - y2) * share, x2, y2)

    def rConicTo(self, x1, y1, x2, y2, weight):
        self._open()
        x, y = self.last
        self.conicTo(x + x1, y + y1, x + x2, y + y2, weight)

    def setLastPoint(self, x, y):
        if not self.items or self.items[-1][0] in ("Z", "B"):
            self.moveTo(x, y)
            return
        self.last = (float(x), float(y))
        self.items[-1] = self.items[-1][:-2] + self.last
        if self.items[-1][0] == "M":
            self.start = self.last

    def close(self):
        if self.items and self.items[-1][0] not in ("Z", "B"):
            self.items.append(("Z",))
            self.last = self.start

    def _figure(self, items, start):
        self.items.extend(items)
        self.start = self.last = start

    def arcTo(self, *args):
        box, rest = _edges(args)
        start, sweep = float(rest[0]), float(rest[1])
        point, curves = arc(*box, start, max(-360.0, min(360.0, sweep)))
        if len(rest) > 2 and rest[2] or not self.items:
            self.moveTo(*point)
        else:
            self._open()
            if math.dist(self.last, point) > 1e-6:
                self.lineTo(*point)
        for item in curves:
            self.cubicTo(*item[1:])

    def addArc(self, *args):
        box, rest = _edges(args)
        start, sweep = float(rest[0]), float(rest[1])
        if abs(sweep) >= 360:
            self.addOval(*box, Path.Direction.CW if sweep > 0 else Path.Direction.CCW)
            return
        point, curves = arc(*box, start, sweep)
        self.moveTo(*point)
        for item in curves:
            self.cubicTo(*item[1:])

    def addRect(self, *args):
        (left, top, right, bottom), rest = _edges(args)
        corners = [(left, top), (right, top), (right, bottom), (left, bottom)]
        if rest and str(rest[-1]) == "CCW":
            corners = [corners[0], corners[3], corners[2], corners[1]]
        corners = [(float(x), float(y)) for x, y in corners]
        self._figure([("M",) + corners[0]] + [("L",) + corner for corner in corners[1:]] + [("Z",)], corners[0])

    def addOval(self, *args):
        box, rest = _edges(args)
        point, curves = arc(*box, 0.0, -360.0 if rest and str(rest[-1]) == "CCW" else 360.0)
        self._figure([("M",) + point] + curves + [("Z",)], point)

    def addCircle(self, x, y, radius, direction=None):
        self.addOval(x - radius, y - radius, x + radius, y + radius, direction)

    def addRoundRect(self, *args):
        (left, top, right, bottom), rest = _edges(args)
        direction = next((item for item in rest if str(item) in ("CW", "CCW")), None)
        rest = [item for item in rest if item is not direction]
        radii = [float(value) for value in rest[0]] if listed(rest[0]) else [float(rest[0]), float(rest[1])] * 4
        self._figure(*round_rect(left, top, right, bottom, radii, str(direction) == "CCW"))

    def addPath(self, other, *args):
        matrix = IDENTITY
        if args and isinstance(args[0], Matrix):
            matrix = matrix_of(args[0])
        elif len(args) == 2:
            matrix = (1.0, 0.0, 0.0, 1.0, float(args[0]), float(args[1]))
        self.items.extend(_mapped_items(other.items, matrix))
        self.start, self.last = mapped(matrix, *other.start), mapped(matrix, *other.last)

    def transform(self, matrix, target=None):
        values = matrix_of(matrix)
        target = self if target is None else target
        target.items, target.rule = _mapped_items(self.items, values), self.rule
        target.start, target.last = mapped(values, *self.start), mapped(values, *self.last)

    def offset(self, x, y, target=None):
        shift = Matrix()
        shift.setTranslate(x, y)
        self.transform(shift, target)

    def computeBounds(self, target, exact=True):
        target.set(*(_items_box(self.items) or (0, 0, 0, 0)))

    def isRect(self, target=None):
        names = "".join(item[0] for item in self.items)
        if names not in ("MLLLZ", "MLLLLZ", "MLLLL"):
            return False
        points = [item[1:] for item in self.items if len(item) == 3][:4]
        box = bounds_of(points)
        if {tuple(point) for point in points} != {(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])}:
            return False
        if target is not None:
            target.set(*box)
        return True

    def op(self, *args):
        first, second = (self, args[0]) if len(args) == 2 else args[:2]
        name = {"DIFFERENCE": "difference", "INTERSECT": "intersect", "UNION": "union", "XOR": "xor", "REVERSE_DIFFERENCE": "difference"}[str(args[-1])]
        if str(args[-1]) == "REVERSE_DIFFERENCE":
            first, second = second, first
        found = [("B", name, list(first.items), first._odd(), list(second.items), second._odd())]
        if name == "union" and (not first.items or not second.items):
            found, rule = list(first.items or second.items), (first if first.items else second).rule
        elif not first.items:
            found, rule = list(second.items) if name == "xor" else [], second.rule
        elif not second.items:
            found, rule = [] if name == "intersect" else list(first.items), first.rule
        else:
            rule = Path.FillType.WINDING
        self.items, self.rule = found, rule
        return True

    def _odd(self):
        return str(self.rule).endswith("EVEN_ODD")

    def approximate(self, error=0.5):
        measure = PathMeasure(self, False)
        total, out, passed = 0.0, [], 0.0
        for contour in measure.contours:
            total += contour[-1][4] if contour else 0.0
        for contour in measure.contours:
            for kind, points, table, before, after in contour:
                for share, length in table if not out else table[1:]:
                    x, y = _along(points, share)
                    out.extend((((passed + before + length) / total) if total else 0.0, x, y))
            passed += contour[-1][4] if contour else 0.0
        return ArrayList(out)

    def _outline(self):
        return (_inverse(self.items), True) if self.isInverseFillType() else (self.items, self._odd())


def _inverse(items):
    return [("M", -1e5, -1e5), ("L", 1e5, -1e5), ("L", 1e5, 1e5), ("L", -1e5, 1e5), ("Z",)] + list(items)


Path.Direction = java_enum("android.graphics.Path.Direction", ("CW", "CCW"))
Path.FillType = java_enum("android.graphics.Path.FillType", ("WINDING", "EVEN_ODD", "INVERSE_WINDING", "INVERSE_EVEN_ODD"))
Path.Op = java_enum("android.graphics.Path.Op", ("DIFFERENCE", "INTERSECT", "UNION", "XOR", "REVERSE_DIFFERENCE"))


def round_rect(left, top, right, bottom, radii, reverse=False):
    left, top, right, bottom = min(left, right), min(top, bottom), max(left, right), max(top, bottom)
    width, height = right - left, bottom - top
    radii = [max(0.0, value) for value in radii]
    share = min([1.0] + [size / (radii[one] + radii[two]) for size, one, two in ((width, 0, 2), (height, 3, 5), (width, 4, 6), (height, 7, 1)) if radii[one] + radii[two] > size > 0])
    radii = [value * share for value in radii]
    corners = (
        ((left, top, left + 2 * radii[0], top + 2 * radii[1]), 180),
        ((right - 2 * radii[2], top, right, top + 2 * radii[3]), 270),
        ((right - 2 * radii[4], bottom - 2 * radii[5], right, bottom), 0),
        ((left, bottom - 2 * radii[7], left + 2 * radii[6], bottom), 90)
    )
    points = []
    order = [0, 3, 2, 1] if reverse else [0, 1, 2, 3]
    for index in order:
        box, angle = corners[index]
        if box[2] - box[0] > 0 and box[3] - box[1] > 0:
            points.append(arc(*box, angle + 90 if reverse else angle, -90 if reverse else 90))
        else:
            points.append(((right if index in (1, 2) else left, bottom if index in (2, 3) else top), []))
    items = []
    for point, curves in points:
        items.append(("L" if items else "M", float(point[0]), float(point[1])))
        items.extend(curves)
    items.append(("Z",))
    return items, (float(points[0][0][0]), float(points[0][0][1]))


def _along(points, share):
    while len(points) > 1:
        points = [(one[0] + (two[0] - one[0]) * share, one[1] + (two[1] - one[1]) * share) for one, two in zip(points, points[1:])]
    return points[0]


def _cut(points, share):
    left, right = [points[0]], [points[-1]]
    while len(points) > 1:
        points = [(one[0] + (two[0] - one[0]) * share, one[1] + (two[1] - one[1]) * share) for one, two in zip(points, points[1:])]
        left.append(points[0])
        right.insert(0, points[-1])
    return left, right


class PathMeasure(JavaObject):
    _path = "android.graphics.PathMeasure"
    POSITION_MATRIX_FLAG = 1
    TANGENT_MATRIX_FLAG = 2

    def __init__(self, path=None, closed=False):
        self.setPath(path, closed)

    def setPath(self, path, closed=False):
        self.contours = []
        self.shut = []
        self.at = 0
        current, start, last, ended = None, (0.0, 0.0), (0.0, 0.0), False
        items = path.items if isinstance(path, Path) else ()

        def finish(is_closed):
            if current:
                if (is_closed or closed) and math.dist(last, start) > 1e-6:
                    self._segment(current, "L", [last, start])
                self.contours.append(current)
                self.shut.append(bool(is_closed or closed))
        for item in items:
            name = item[0]
            if name == "M":
                finish(False)
                current, start, last = [], item[1:], item[1:]
            elif name == "Z":
                finish(True)
                current, last = [], start
            elif name != "B":
                if current is None:
                    current = []
                points = [last] + [(item[index], item[index + 1]) for index in range(1, len(item), 2)]
                self._segment(current, name, points)
                last = points[-1]
        finish(False)

    @staticmethod
    def _segment(contour, name, points):
        before = contour[-1][4] if contour else 0.0
        if len(points) == 2:
            table = [(0.0, 0.0), (1.0, math.dist(*points))]
        else:
            count = max(16, min(64, int(sum(math.dist(one, two) for one, two in zip(points, points[1:])) / 6)))
            table, passed, previous = [(0.0, 0.0)], 0.0, points[0]
            for index in range(1, count + 1):
                point = _along(points, index / count)
                passed += math.dist(previous, point)
                table.append((index / count, passed))
                previous = point
        if table[-1][1] > 0:
            contour.append((name, points, table, before, before + table[-1][1]))

    def _contour(self):
        return self.contours[self.at] if self.at < len(self.contours) else []

    def getLength(self):
        contour = self._contour()
        return contour[-1][4] if contour else 0.0

    def isClosed(self):
        return self.at < len(self.shut) and self.shut[self.at]

    def nextContour(self):
        if self.at + 1 >= len(self.contours):
            self.at = len(self.contours)
            return False
        self.at += 1
        return True

    def _find(self, distance):
        for entry in self._contour():
            if distance <= entry[4] or entry is self._contour()[-1]:
                inside = max(0.0, min(entry[4] - entry[3], distance - entry[3]))
                for (one, before), (two, after) in zip(entry[2], entry[2][1:]):
                    if inside <= after:
                        return entry, one + (two - one) * ((inside - before) / (after - before) if after > before else 0.0)
                return entry, 1.0
        return None, 0.0

    def getPosTan(self, distance, position=None, tangent=None):
        entry, share = self._find(max(0.0, min(self.getLength(), float(distance))))
        if entry is None:
            return False
        points = entry[1]
        if position is not None:
            position[0], position[1] = _along(points, share)
        if tangent is not None:
            near = _along(points, max(0.0, share - 0.001)), _along(points, min(1.0, share + 0.001))
            length = math.dist(*near) or 1.0
            tangent[0], tangent[1] = (near[1][0] - near[0][0]) / length, (near[1][1] - near[0][1]) / length
        return True

    def getMatrix(self, distance, matrix, flags):
        position, tangent = [0.0, 0.0], [1.0, 0.0]
        if not self.getPosTan(distance, position, tangent):
            return False
        matrix.reset()
        if int(flags) & 2:
            matrix.setSinCos(tangent[1], tangent[0])
        if int(flags) & 1:
            matrix.postTranslate(*position)
        return True

    def getSegment(self, start, stop, target, move=True):
        start, stop = max(0.0, float(start)), min(self.getLength(), float(stop))
        if start >= stop:
            return False
        first, begin = self._find(start)
        last, end = self._find(stop)
        contour = self._contour()
        if move or not target.items:
            target.moveTo(*_along(first[1], begin))
        for entry in contour[contour.index(first):contour.index(last) + 1]:
            low, high = begin if entry is first else 0.0, end if entry is last else 1.0
            points = entry[1]
            if high < 1.0:
                points = _cut(points, high)[0]
            if low > 0.0:
                points = _cut(points, low / high if high else 0.0)[1]
            values = [value for point in points[1:] for value in point]
            {2: target.lineTo, 4: target.quadTo, 6: target.cubicTo}[len(values)](*values)
        return True


class ColorFilter(JavaObject):
    _path = "android.graphics.ColorFilter"

    def _color(self, color):
        return color

    def _out(self):
        return None


PorterDuff = type("PorterDuff", (JavaObject,), {"_path": "android.graphics.PorterDuff"})
PorterDuff.Mode = java_enum("android.graphics.PorterDuff.Mode", ("CLEAR", "SRC", "DST", "SRC_OVER", "DST_OVER", "SRC_IN", "DST_IN", "SRC_OUT", "DST_OUT", "SRC_ATOP", "DST_ATOP", "XOR", "DARKEN", "LIGHTEN", "MULTIPLY", "SCREEN", "ADD", "OVERLAY"))
BlendMode = java_enum("android.graphics.BlendMode", ("CLEAR", "SRC", "DST", "SRC_OVER", "DST_OVER", "SRC_IN", "DST_IN", "SRC_OUT", "DST_OUT", "SRC_ATOP", "DST_ATOP", "XOR", "PLUS", "MODULATE", "SCREEN", "OVERLAY", "DARKEN", "LIGHTEN", "COLOR_DODGE", "COLOR_BURN", "HARD_LIGHT", "SOFT_LIGHT", "DIFFERENCE", "EXCLUSION", "MULTIPLY", "HUE", "SATURATION", "COLOR", "LUMINOSITY"))


def mode_name(value):
    if value is None or is_phantom(value):
        return "SRC_OVER"
    name = str(value)
    if isinstance(value, PorterDuff.Mode):
        return {"MULTIPLY": "MODULATE", "ADD": "PLUS"}.get(name, name)
    return name


_COVERAGE = {"CLEAR": (0, 0), "SRC": (1, 0), "DST": (0, 1), "SRC_OVER": (1, "-s"), "DST_OVER": ("-d", 1), "SRC_IN": ("d", 0), "DST_IN": (0, "s"), "SRC_OUT": ("-d", 0), "DST_OUT": (0, "-s"), "SRC_ATOP": ("d", "-s"), "DST_ATOP": ("-d", "s"), "XOR": ("-d", "-s"), "PLUS": (1, 1)}


def compose(mode, source, target):
    front, back = [(int(source) >> shift & 255) / 255 for shift in (24, 16, 8, 0)], [(int(target) >> shift & 255) / 255 for shift in (24, 16, 8, 0)]
    over, under = front[0], back[0]
    weights = {"s": over, "-s": 1 - over, "d": under, "-d": 1 - under}
    if mode in _COVERAGE:
        one, two = [weights.get(value, value) for value in _COVERAGE[mode]]
        alpha = min(1.0, over * one + under * two)
        channels = [front[index] * over * one + back[index] * under * two for index in (1, 2, 3)]
    else:
        alpha = over * under if mode == "MODULATE" else over + under - over * under
        channels = []
        for index in (1, 2, 3):
            first, second = front[index], back[index]
            if mode == "MODULATE":
                channels.append(first * over * second * under)
                continue
            mixed = {"SCREEN": lambda: first + second - first * second, "DARKEN": lambda: min(first, second), "LIGHTEN": lambda: max(first, second), "MULTIPLY": lambda: first * second, "OVERLAY": lambda: 2 * first * second if second <= 0.5 else 1 - 2 * (1 - first) * (1 - second), "HARD_LIGHT": lambda: 2 * first * second if first <= 0.5 else 1 - 2 * (1 - first) * (1 - second), "DIFFERENCE": lambda: abs(first - second), "EXCLUSION": lambda: first + second - 2 * first * second, "COLOR_DODGE": lambda: 1.0 if first >= 1 else min(1.0, second / (1 - first)), "COLOR_BURN": lambda: 0.0 if first <= 0 else 1 - min(1.0, (1 - second) / first)}.get(mode, lambda: first)()
            channels.append(mixed * over * under + first * over * (1 - under) + second * under * (1 - over))
    if alpha <= 0:
        return 0
    return Color.argb(int(alpha * 255 + 0.5), *[max(0, min(255, int(value / alpha * 255 + 0.5))) for value in channels])


class PorterDuffColorFilter(ColorFilter):
    _path = "android.graphics.PorterDuffColorFilter"

    def __init__(self, color=0, mode=None):
        self.color = int(color)
        self.mode = mode if mode is not None else PorterDuff.Mode.SRC_IN

    def _color(self, color):
        return compose(mode_name(self.mode), self.color, color)

    def _out(self):
        return {"c": signed(self.color), "b": mode_name(self.mode)}


class BlendModeColorFilter(PorterDuffColorFilter):
    _path = "android.graphics.BlendModeColorFilter"

    def getColor(self):
        return self.color

    def getMode(self):
        return self.mode


class ColorMatrix(JavaObject):
    _path = "android.graphics.ColorMatrix"

    def __init__(self, source=None):
        self.reset()
        if source is not None:
            self.set(source)

    def reset(self):
        self.array = ArrayList([1.0 if index % 6 == 0 else 0.0 for index in range(20)])

    def set(self, source):
        self.array = ArrayList(float(value) for value in (source.array if isinstance(source, ColorMatrix) else source))

    def getArray(self):
        return self.array

    def setScale(self, red, green, blue, alpha):
        self.reset()
        self.array[0], self.array[6], self.array[12], self.array[18] = float(red), float(green), float(blue), float(alpha)

    def setSaturation(self, value):
        self.reset()
        rest = 1 - float(value)
        weights = (0.213 * rest, 0.715 * rest, 0.072 * rest)
        for row in range(3):
            for column in range(3):
                self.array[row * 5 + column] = weights[column] + (float(value) if row == column else 0.0)

    def setRotate(self, axis, degrees):
        self.reset()
        sine, cosine = math.sin(math.radians(degrees)), math.cos(math.radians(degrees))
        one, two = {0: (1, 2), 1: (2, 0), 2: (0, 1)}[int(axis)]
        self.array[one * 5 + one] = self.array[two * 5 + two] = cosine
        self.array[one * 5 + two], self.array[two * 5 + one] = sine, -sine

    def setRGB2YUV(self):
        self.set([0.299, 0.587, 0.114, 0, 0, -0.16874, -0.33126, 0.5, 0, 0, 0.5, -0.41869, -0.08131, 0, 0, 0, 0, 0, 1, 0])

    def setYUV2RGB(self):
        self.set([1, 0, 1.402, 0, 0, 1, -0.34414, -0.71414, 0, 0, 1, 1.772, 0, 0, 0, 0, 0, 0, 1, 0])

    def setConcat(self, left, right):
        first, second = list(left.array), list(right.array)
        self.array = ArrayList(sum(first[row * 5 + index] * second[index * 5 + column] for index in range(4)) + (first[row * 5 + 4] if column == 4 else 0.0) for row in range(4) for column in range(5))

    def preConcat(self, other):
        self.setConcat(self, other)

    def postConcat(self, other):
        self.setConcat(other, self)


class ColorMatrixColorFilter(ColorFilter):
    _path = "android.graphics.ColorMatrixColorFilter"

    def __init__(self, matrix=None):
        self.matrix = [float(value) for value in (matrix.array if isinstance(matrix, ColorMatrix) else matrix or ColorMatrix().array)]

    def _color(self, color):
        source = [int(color) >> shift & 255 for shift in (16, 8, 0, 24)]
        found = [max(0, min(255, int(sum(self.matrix[row * 5 + index] * source[index] for index in range(4)) + self.matrix[row * 5 + 4] + 0.5))) for row in range(4)]
        return Color.argb(found[3], found[0], found[1], found[2])

    def _out(self):
        return {"m": [round(value, 5) for value in self.matrix]}


class LightingColorFilter(ColorMatrixColorFilter):
    _path = "android.graphics.LightingColorFilter"

    def __init__(self, multiply=0xffffff, add=0):
        matrix = ColorMatrix()
        for row, shift in enumerate((16, 8, 0)):
            matrix.array[row * 6] = (int(multiply) >> shift & 255) / 255
            matrix.array[row * 5 + 4] = float(int(add) >> shift & 255)
        super().__init__(matrix)


def filtered(color, value):
    return value._color(color) if isinstance(value, ColorFilter) else color


class Shader(JavaObject):
    _path = "android.graphics.Shader"
    matrix = None

    def setLocalMatrix(self, matrix):
        self.matrix = Matrix(matrix) if isinstance(matrix, Matrix) else None

    def getLocalMatrix(self, target):
        target.set(self.matrix)
        return self.matrix is not None and not self.matrix.isIdentity()

    def _out(self, change):
        out = self._describe(change)
        if out is not None and self.matrix is not None and not self.matrix.isIdentity():
            out["m"] = [round(value, 6) for value in matrix_of(self.matrix)]
        return out

    def _describe(self, change):
        return None

    def _images(self):
        return ()


Shader.TileMode = java_enum("android.graphics.Shader.TileMode", ("CLAMP", "REPEAT", "MIRROR", "DECAL"))


class _Gradient(Shader):
    def _stops(self, args):
        if args and listed(args[0]):
            self.colors = [_plain(value) for value in args[0]]
            places = args[1] if len(args) > 1 and listed(args[1]) else None
            rest = args[2:]
        else:
            self.colors, places, rest = [_plain(args[0]), _plain(args[1])], None, args[2:]
        if len(self.colors) < 2:
            raise ValueError("needs >= 2 number of colors")
        if places is not None and len(places) != len(self.colors):
            raise ValueError("color and position arrays must be of equal length")
        self.places = [float(value) for value in places] if places is not None else [index / (len(self.colors) - 1) for index in range(len(self.colors))]
        self.tile = str(rest[0]) if rest and rest[0] is not None else "CLAMP"

    def _describe(self, change):
        return {"k": self._kind, "p": [number(value) for value in self.points], "c": [change(value) for value in self.colors], "o": [round(max(0.0, min(1.0, value)), 5) for value in self.places], "t": self.tile}


def _plain(color):
    return color.value if isinstance(color, Color) else signed(int(color))


class LinearGradient(_Gradient):
    _path = "android.graphics.LinearGradient"
    _kind = "linear"

    def __init__(self, x1, y1, x2, y2, *args):
        self.points = (x1, y1, x2, y2)
        self._stops(args)


class RadialGradient(_Gradient):
    _path = "android.graphics.RadialGradient"
    _kind = "radial"

    def __init__(self, x, y, radius, *args):
        if len(args) >= 5 and not listed(args[0]) and listed(args[3]):
            self.points = (x, y, radius, args[0], args[1], args[2])
            args = args[3:]
        else:
            self.points = (x, y, radius)
        if self.points[-1] <= 0:
            raise ValueError("ending radius must be > 0")
        self._stops(args)


class SweepGradient(_Gradient):
    _path = "android.graphics.SweepGradient"
    _kind = "sweep"

    def __init__(self, x, y, *args):
        self.points = (x, y)
        self._stops(args)


class BitmapShader(Shader):
    _path = "android.graphics.BitmapShader"

    def __init__(self, bitmap, across=None, down=None):
        self.bitmap = bitmap
        self.tiles = (str(across or "CLAMP"), str(down or "CLAMP"))

    def _describe(self, change):
        return {"k": "bitmap", "i": self.bitmap._ref(), "t": self.tiles[0], "v": self.tiles[1]}

    def _images(self):
        return (self.bitmap,)


class ComposeShader(Shader):
    _path = "android.graphics.ComposeShader"

    def __init__(self, first, second, mode=None):
        self.parts = (first, second)
        self.mode = mode

    def _describe(self, change):
        return {"k": "compose", "a": self.parts[0]._out(change), "z": self.parts[1]._out(change), "b": mode_name(self.mode)}

    def _images(self):
        return tuple(self.parts[0]._images()) + tuple(self.parts[1]._images())


class Xfermode(JavaObject):
    _path = "android.graphics.Xfermode"


class PorterDuffXfermode(Xfermode):
    _path = "android.graphics.PorterDuffXfermode"

    def __init__(self, mode=None):
        self.mode = mode


class MaskFilter(JavaObject):
    _path = "android.graphics.MaskFilter"


class BlurMaskFilter(MaskFilter):
    _path = "android.graphics.BlurMaskFilter"

    def __init__(self, radius=1.0, style=None):
        if float(radius) <= 0:
            raise ValueError("BlurMaskFilter radius must be positive")
        self.radius = float(radius)
        self.style = str(style or "NORMAL")


BlurMaskFilter.Blur = java_enum("android.graphics.BlurMaskFilter.Blur", ("NORMAL", "SOLID", "OUTER", "INNER"))


class PathEffect(JavaObject):
    _path = "android.graphics.PathEffect"

    def _bend(self, items):
        return items

    def _dash(self):
        return None


class DashPathEffect(PathEffect):
    _path = "android.graphics.DashPathEffect"

    def __init__(self, intervals, phase=0.0):
        self.intervals = [float(value) for value in intervals]
        if len(self.intervals) < 2:
            raise ValueError("intervals must contain at least 2 values")
        self.phase = float(phase)

    def _dash(self):
        return [[number(max(0.0, value)) for value in self.intervals], number(self.phase)]


class CornerPathEffect(PathEffect):
    _path = "android.graphics.CornerPathEffect"

    def __init__(self, radius):
        self.radius = float(radius)

    def _bend(self, items):
        out, contour = [], []
        for item in list(items) + [("M", 0.0, 0.0)]:
            if item[0] == "M" and contour:
                out.extend(self._rounded(contour))
                contour = []
            contour.append(item)
        return out

    def _rounded(self, contour):
        if any(item[0] not in ("M", "L", "Z") for item in contour):
            return contour
        points = [item[1:] for item in contour if item[0] != "Z"]
        closed = contour[-1][0] == "Z"
        if closed and len(points) > 1 and points[0] == points[-1]:
            points.pop()
        if len(points) < 3:
            return contour

        def near(one, two):
            length = math.dist(one, two)
            share = min(0.5, self.radius / length) if length else 0.0
            return one[0] + (two[0] - one[0]) * share, one[1] + (two[1] - one[1]) * share
        count = len(points)
        out = []
        for index in range(count):
            if not closed and index in (0, count - 1):
                out.append(("M" if index == 0 else "L",) + tuple(points[index]))
                continue
            before, here, after = points[index - 1], points[index], points[(index + 1) % count]
            enter, leave = near(here, before), near(here, after)
            out.append(("L" if out else "M",) + enter)
            out.append(("Q",) + tuple(here) + leave)
        return out + ([("Z",)] if closed else [])


class DiscretePathEffect(PathEffect):
    _path = "android.graphics.DiscretePathEffect"

    def __init__(self, length, deviation):
        self.length = float(length)
        self.deviation = float(deviation)

    def _bend(self, items):
        import random
        chance = random.Random(1)
        source = Path()
        source.items = list(items)
        measure = PathMeasure(source, False)
        out = Path()
        while measure.getLength() > 0:
            total = measure.getLength()
            count = max(1, int(total / max(1.0, self.length)))
            for index in range(count + (0 if measure.isClosed() else 1)):
                position = [0.0, 0.0]
                measure.getPosTan(total * index / count, position, None)
                x, y = [value + chance.uniform(-self.deviation, self.deviation) for value in position]
                (out.lineTo if index else out.moveTo)(x, y)
            if measure.isClosed():
                out.close()
            if not measure.nextContour():
                break
        return out.items


class ComposePathEffect(PathEffect):
    _path = "android.graphics.ComposePathEffect"

    def __init__(self, outer, inner):
        self.parts = (inner, outer)

    def _bend(self, items):
        for part in self.parts:
            items = part._bend(items)
        return items

    def _dash(self):
        return next((part._dash() for part in self.parts if part._dash()), None)


class SumPathEffect(ComposePathEffect):
    _path = "android.graphics.SumPathEffect"


class Typeface(JavaObject):
    _path = "android.graphics.Typeface"
    NORMAL = 0
    BOLD = 1
    ITALIC = 2
    BOLD_ITALIC = 3

    def __init__(self, weight="regular", italic=False, family="", path=""):
        self.weight = weight
        self.italic = italic
        self.family = family
        self.path = path

    @staticmethod
    def create(family=None, style=0, *args):
        source = family if isinstance(family, Typeface) else None
        name = "" if source is not None or family is None or is_phantom(family) else str(family).lower()
        style = 0 if style is None or is_phantom(style) else int(style)
        if args or style > 3:
            weight, italic = "bold" if style >= 600 else "medium" if style >= 500 else "regular", bool(args and args[0])
        else:
            weight, italic = "bold" if style & 1 else "", bool(style & 2)
        if not weight:
            weight = source.weight if source is not None and source.weight == "medium" else "medium" if "medium" in name else "bold" if "black" in name or "bold" in name else "regular"
        if source is not None:
            return Typeface(weight, italic, source.family, source.path)
        return Typeface(weight, italic, "mono" if "mono" in name else "serif" if name == "serif" else "")

    @staticmethod
    def defaultFromStyle(style):
        return Typeface.create(None, style)

    @staticmethod
    def createFromFile(path):
        return Typeface("regular", False, "", str(path))

    @staticmethod
    def createFromAsset(assets, name):
        name = str(name).lower()
        return Typeface("bold" if "bold" in name or "black" in name else "medium" if "medium" in name else "regular", "italic" in name, "mono" if "mono" in name else "")

    def getStyle(self):
        return (1 if self.weight != "regular" else 0) | (2 if self.italic else 0)

    def getWeight(self):
        return {"bold": 700, "medium": 500}.get(self.weight, 400)

    def isBold(self):
        return self.weight == "bold"

    def isItalic(self):
        return self.italic

    def equals(self, other):
        return isinstance(other, Typeface) and self._key() == other._key()

    __eq__ = equals

    def __hash__(self):
        return hash(self._key())

    def _key(self):
        return self.weight, bool(self.italic), self.family, self.path

    def _look(self):
        return {"weight": self.weight, "italic": bool(self.italic), "family": self.family}


class TypefaceBuilder(JavaObject):
    _path = "android.graphics.Typeface.Builder"

    def __init__(self, *args):
        self.source = args[-1] if args else None
        self.weight = None
        self.italic = None

    def setWeight(self, value):
        self.weight = int(value)
        return self

    def setItalic(self, value):
        self.italic = bool(value)
        return self

    def setTtcIndex(self, *args):
        return self

    setFontVariationSettings = setTtcIndex
    setFallback = setTtcIndex

    def build(self):
        path = str(self.source or "")
        face = Typeface.createFromFile(path) if path.startswith("/") else Typeface.createFromAsset(None, path)
        if self.weight is not None:
            face.weight = "bold" if self.weight >= 600 else "medium" if self.weight >= 500 else "regular"
        if self.italic is not None:
            face.italic = self.italic
        return face


Typeface.Builder = TypefaceBuilder
Typeface.DEFAULT = Typeface()
Typeface.DEFAULT_BOLD = Typeface("bold")
Typeface.SANS_SERIF = Typeface()
Typeface.SERIF = Typeface("regular", False, "serif")
Typeface.MONOSPACE = Typeface("regular", False, "mono")


def _fonts():
    return _ayu.current().state.setdefault("fonts", {"fonts": {}, "files": {}, "texts": {}})


def font(face, size):
    size = round(max(1.0, min(1000.0, float(size))), 2)
    face = face if isinstance(face, Typeface) else Typeface.DEFAULT
    cache = _fonts()["fonts"]
    key = face._key() + (size,)
    found = cache.get(key)
    if found is None:
        spec = {"weight": face.weight, "italic": bool(face.italic), "family": face.family}
        if face.path:
            data = _font_file(face.path)
            if data is not None:
                spec.update(data=data, key=face.path + ":" + str(len(data)))
        value = _ayu.call("pil.font", spec, size) or {}
        found = cache[key] = (value.get("id"), float(value.get("ascent") or size * 0.95), float(value.get("descent") or size * 0.24))
    return found


def _font_file(path):
    files = _fonts()["files"]
    if path not in files:
        import base64
        import _ayu_fs
        try:
            files[path] = base64.b64encode(_ayu_fs.read_bytes(path)).decode("ascii")
        except OSError as error:
            _ayu.log("warn", "cannot read font " + str(path) + ": " + str(error))
            files[path] = None
    return files[path]


def _measure(entry, text):
    cache = _fonts()["texts"]
    key = (entry[0], text)
    found = cache.get(key)
    if found is None:
        value = _ayu.call("pil.textbox", entry[0], text, 4.0, 0.0, "la") or {}
        box = value.get("bbox") or [0, 0, 0, 0]
        found = (float(value.get("length") or 0.0), tuple(float(item) for item in box))
        if len(cache) >= 2000:
            for old in list(cache)[:1000]:
                cache.pop(old, None)
        cache[key] = found
    return found


def _chosen(text, args):
    if isinstance(text, (list, tuple)):
        start, count = (int(args[0]), int(args[1])) if len(args) >= 2 else (0, len(text))
        return "".join(text[start:start + count])
    text = str(text)
    return text[int(args[0]):int(args[1])] if len(args) >= 2 else text


class FontMetrics(JavaObject):
    _path = "android.graphics.Paint.FontMetrics"

    def __init__(self):
        self.top = self.ascent = self.descent = self.bottom = self.leading = 0.0


class FontMetricsInt(FontMetrics):
    _path = "android.graphics.Paint.FontMetricsInt"

    def __init__(self):
        self.top = self.ascent = self.descent = self.bottom = self.leading = 0


class Paint(JavaObject):
    _path = "android.graphics.Paint"
    ANTI_ALIAS_FLAG = 1
    FILTER_BITMAP_FLAG = 2
    DITHER_FLAG = 4
    UNDERLINE_TEXT_FLAG = 8
    STRIKE_THRU_TEXT_FLAG = 16
    FAKE_BOLD_TEXT_FLAG = 32
    LINEAR_TEXT_FLAG = 64
    SUBPIXEL_TEXT_FLAG = 128
    HINTING_OFF = 0
    HINTING_ON = 1
    CURSOR_AT = 4
    FontMetrics = FontMetrics
    FontMetricsInt = FontMetricsInt

    def __init__(self, source=None, *args):
        self.reset()
        if isinstance(source, Paint):
            self.set(source)
        elif isinstance(source, int):
            self.flags = int(source) | Paint.FILTER_BITMAP_FLAG

    def reset(self):
        self.color = -16777216
        self.flags = Paint.FILTER_BITMAP_FLAG
        self.style = Paint.Style.FILL
        self.size = 12.0
        self.width = 0.0
        self.face = None
        self.align = Paint.Align.LEFT
        self.cap = Paint.Cap.BUTT
        self.join = Paint.Join.MITER
        self.miter = 4.0
        self.shader = None
        self.filter = None
        self.mask = None
        self.effect = None
        self.mode = None
        self.shadow = None
        self.spacing = 0.0
        self.stretch = 1.0
        self.slant = 0.0

    def set(self, source):
        self.__dict__.update({key: value for key, value in source.__dict__.items() if not key.startswith("_")})

    def setColor(self, value, *args):
        self.color = _plain(args[0]) if args else _plain(value)

    def getColor(self):
        return self.color

    def setARGB(self, alpha, red, green, blue):
        self.color = Color.argb(int(alpha), int(red), int(green), int(blue))

    def setAlpha(self, value):
        self.color = signed((self.color & 0xffffff) | (int(value) & 255) << 24)

    def getAlpha(self):
        return self.color >> 24 & 255

    def setStyle(self, value):
        self.style = value

    def getStyle(self):
        return self.style

    def setTextSize(self, value):
        if float(value) >= 0:
            self.size = float(value)

    def getTextSize(self):
        return self.size

    def setStrokeWidth(self, value):
        self.width = max(0.0, float(value))

    def getStrokeWidth(self):
        return self.width

    def setStrokeCap(self, value):
        self.cap = value

    def getStrokeCap(self):
        return self.cap

    def setStrokeJoin(self, value):
        self.join = value

    def getStrokeJoin(self):
        return self.join

    def setStrokeMiter(self, value):
        self.miter = float(value)

    def getStrokeMiter(self):
        return self.miter

    def setTypeface(self, value):
        self.face = value if isinstance(value, Typeface) else None
        return value

    def getTypeface(self):
        return self.face

    def setTextAlign(self, value):
        self.align = value

    def getTextAlign(self):
        return self.align

    def setLetterSpacing(self, value):
        self.spacing = float(value)

    def getLetterSpacing(self):
        return self.spacing

    def setTextScaleX(self, value):
        self.stretch = float(value)

    def getTextScaleX(self):
        return self.stretch

    def setTextSkewX(self, value):
        self.slant = float(value)

    def getTextSkewX(self):
        return self.slant

    def setShader(self, value):
        self.shader = value if isinstance(value, Shader) else None
        return value

    def getShader(self):
        return self.shader

    def setColorFilter(self, value):
        self.filter = value if isinstance(value, ColorFilter) else None
        return value

    def getColorFilter(self):
        return self.filter

    def setMaskFilter(self, value):
        self.mask = value if isinstance(value, MaskFilter) else None
        return value

    def getMaskFilter(self):
        return self.mask

    def setPathEffect(self, value):
        self.effect = value if isinstance(value, PathEffect) else None
        return value

    def getPathEffect(self):
        return self.effect

    def setXfermode(self, value):
        self.mode = value.mode if isinstance(value, PorterDuffXfermode) else None
        return value

    def getXfermode(self):
        return PorterDuffXfermode(self.mode) if self.mode is not None else None

    def setBlendMode(self, value):
        self.mode = value

    def getBlendMode(self):
        return self.mode

    def setShadowLayer(self, radius, x, y, color):
        self.shadow = (float(radius), float(x), float(y), _plain(color)) if float(radius) > 0 else None

    def clearShadowLayer(self):
        self.shadow = None

    def setFlags(self, value):
        self.flags = int(value)

    def getFlags(self):
        return self.flags

    def _flag(self, bit, value):
        self.flags = self.flags | bit if value else self.flags & ~bit

    def setAntiAlias(self, value):
        self._flag(1, value)

    def isAntiAlias(self):
        return bool(self.flags & 1)

    def setFilterBitmap(self, value):
        self._flag(2, value)

    def isFilterBitmap(self):
        return bool(self.flags & 2)

    def setDither(self, value):
        self._flag(4, value)

    def isDither(self):
        return bool(self.flags & 4)

    def setUnderlineText(self, value):
        self._flag(8, value)

    def isUnderlineText(self):
        return bool(self.flags & 8)

    def setStrikeThruText(self, value):
        self._flag(16, value)

    def isStrikeThruText(self):
        return bool(self.flags & 16)

    def setFakeBoldText(self, value):
        self._flag(32, value)

    def isFakeBoldText(self):
        return bool(self.flags & 32)

    def setLinearText(self, value):
        self._flag(64, value)

    def setSubpixelText(self, value):
        self._flag(128, value)

    def _plain_setting(self, *args):
        pass

    setHinting = _plain_setting
    setElegantTextHeight = _plain_setting
    setTextLocale = _plain_setting
    setFontFeatureSettings = _plain_setting
    setFontVariationSettings = _plain_setting

    def _font(self):
        return font(self.face, self.size)

    def _extra(self):
        return self.spacing * self.size

    def _length(self, text):
        text = text.replace("\n", " ")
        if not text:
            return 0.0
        return (_measure(self._font(), text)[0] + self._extra() * len(text)) * self.stretch

    def measureText(self, text, *args):
        return self._length(_chosen(text, args))

    def getRunAdvance(self, text, start, end, *args):
        return self._length(str(text)[int(start):int(end)])

    def getTextWidths(self, text, *args):
        target = args[-1]
        values = [self._length(char) for char in _chosen(text, args[:-1])]
        target[:len(values)] = values
        return len(values)

    def getTextBounds(self, text, start, end, target):
        text = _chosen(text, (start, end)).replace("\n", " ")
        if not text:
            target.set(0, 0, 0, 0)
            return
        entry = self._font()
        left, top, right, bottom = _measure(entry, text)[1]
        target.set(math.floor(left * self.stretch), math.floor(top - entry[1]), math.ceil((right + self._extra() * (len(text) - 1)) * self.stretch), math.ceil(bottom - entry[1]))

    def breakText(self, text, *args):
        if len(args) >= 5:
            text, args = _chosen(text, args[:2]), args[2:]
        elif isinstance(text, (list, tuple)):
            text, args = _chosen(text, args[:2]), (True,) + tuple(args[2:])
        forwards, limit, target = args[0], float(args[1]), args[2] if len(args) > 2 else None
        text = str(text)
        low, high = 0, len(text)
        while low < high:
            middle = (low + high + 1) // 2
            if self._length(text[:middle] if forwards else text[len(text) - middle:]) <= limit:
                low = middle
            else:
                high = middle - 1
        if target is not None:
            target[0] = self._length(text[:low] if forwards else text[len(text) - low:])
        return low

    def ascent(self):
        return -self._font()[1]

    def descent(self):
        return self._font()[2]

    def getFontSpacing(self):
        entry = self._font()
        return entry[1] + entry[2]

    def getFontMetrics(self, target=None):
        entry = self._font()
        found = target if target is not None else FontMetrics()
        found.ascent, found.descent, found.top, found.bottom, found.leading = -entry[1], entry[2], -entry[1] * 1.1, entry[2] * 1.12, 0.0
        return found if target is None else entry[1] + entry[2]

    def getFontMetricsInt(self, target=None):
        entry = self._font()
        found = target if target is not None else FontMetricsInt()
        found.ascent, found.descent = -round(entry[1]), round(entry[2])
        found.top, found.bottom, found.leading = -math.ceil(entry[1] * 1.1), math.ceil(entry[2] * 1.12), 0
        return found if target is None else found.descent - found.ascent

    def getTextPath(self, text, start, end, x, y, target):
        target.reset()
        value = _ayu.call("pil.outline", self._font()[0], _chosen(text, (start, end))) or []
        items, index = [], 0
        sizes = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}
        while index < len(value):
            count = sizes[value[index]]
            items.append((value[index],) + tuple(float(item) for item in value[index + 1:index + 1 + count]))
            index += count + 1
        width = self._length(_chosen(text, (start, end)))
        x -= {"CENTER": width / 2, "RIGHT": width}.get(str(self.align), 0.0)
        target.items = _mapped_items(items, (self.stretch, 0.0, self.slant, 1.0, float(x), float(y)))

    def getFillPath(self, source, target):
        target.set(source)
        return True

    def hasGlyph(self, text):
        return True

    def _change(self):
        alpha = (self.color >> 24 & 255) / 255
        change = self.filter
        if alpha >= 1 and change is None:
            return lambda color: color
        return lambda color: filtered(signed((color & 0xffffff) | int((color >> 24 & 255) * alpha + 0.5) << 24), change)

    def _out(self, stroked=None, image=False):
        out = {}
        if image:
            if self.color >> 24 & 255 != 255:
                out["a"] = round((self.color >> 24 & 255) / 255, 4)
            if self.filter is not None:
                out["f"] = self.filter._out()
            if not self.flags & 2:
                out["n"] = 1
        else:
            out["c"] = filtered(self.color, self.filter)
            style = str(self.style) if stroked is None else "STROKE" if stroked else "FILL"
            if style != "FILL":
                out["s"] = 1 if style == "STROKE" else 2
                out["w"] = number(self.width)
                if self.cap is not Paint.Cap.BUTT:
                    out["k"] = str(self.cap).lower()
                if self.join is not Paint.Join.MITER:
                    out["j"] = str(self.join).lower()
                elif self.miter != 4.0:
                    out["m"] = number(self.miter)
                dash = self.effect._dash() if self.effect is not None else None
                if dash:
                    out["e"] = dash
            if self.shader is not None:
                shader = self.shader._out(self._change())
                if shader is not None:
                    out["g"] = shader
                    if self.filter is not None and self.shader._images():
                        out["f"] = self.filter._out()
            if isinstance(self.mask, BlurMaskFilter):
                out["u"] = [number(self.mask.radius), self.mask.style.lower()]
        mode = mode_name(self.mode)
        if mode != "SRC_OVER":
            out["b"] = mode
        if self.shadow is not None:
            out["h"] = [number(self.shadow[0]), number(self.shadow[1]), number(self.shadow[2]), self.shadow[3]]
        return out

    def _text_out(self):
        out = self._out()
        out["t"] = self._font()[0]
        out["z"] = number(self.size)
        if self.align is not Paint.Align.LEFT:
            out["l"] = str(self.align).lower()
        if self.spacing:
            out["p"] = number(self._extra())
        if self.stretch != 1.0:
            out["x"] = round(self.stretch, 4)
        if self.slant:
            out["i"] = round(self.slant, 4)
        marks = self.flags & 56
        if marks:
            out["d"] = marks
        return out

    def _held(self):
        return self.shader._images() if self.shader is not None else ()


Paint.Style = java_enum("android.graphics.Paint.Style", ("FILL", "STROKE", "FILL_AND_STROKE"))
Paint.Align = java_enum("android.graphics.Paint.Align", ("LEFT", "CENTER", "RIGHT"))
Paint.Cap = java_enum("android.graphics.Paint.Cap", ("BUTT", "ROUND", "SQUARE"))
Paint.Join = java_enum("android.graphics.Paint.Join", ("MITER", "ROUND", "BEVEL"))


class TextPaint(Paint):
    _path = "android.text.TextPaint"

    def __init__(self, source=None, *args):
        self.bgColor = 0
        self.linkColor = 0
        self.baselineShift = 0
        self.density = DENSITY
        self.drawableState = None
        super().__init__(source, *args)


def rgba(color):
    color = _plain(color)
    return (color >> 16 & 255, color >> 8 & 255, color & 255, color >> 24 & 255)


class Bitmap(JavaObject):
    _path = "android.graphics.Bitmap"
    DENSITY_NONE = 0

    def __init__(self, image=None):
        self._image = image
        self._writer = None
        self._pixels = None
        self._edited = False
        self._readers = weakref.WeakSet()
        self._stamp = 0
        self.dead = False
        self.alpha = False
        self.density = 480

    @property
    def image(self):
        self._settle()
        return self._image

    @image.setter
    def image(self, value):
        self._touch()
        self._writer = None
        self._pixels, self._edited = None, False
        self._image = value

    def _settle(self):
        writer = self._writer
        if writer is not None:
            writer.flush()
        if self._edited:
            from PIL import Image
            self._edited = False
            self._image = Image.frombytes("RGBA", self._image.size, bytes(self._pixels))

    def _buffer(self, writes=False):
        if self._pixels is None or self._writer is not None:
            if self.dead or self._image is None:
                raise RuntimeError("Can't call getPixel() on a recycled bitmap")
            image = self.image
            self._pixels = bytearray((image if image.mode == "RGBA" else image.convert("RGBA")).tobytes())
        if writes:
            if not self._edited:
                self._touch()
            self._edited = True
        return self._pixels

    def _place(self, x, y):
        x, y = int(x), int(y)
        width, height = self._image.size
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError("x and y must be inside the bitmap")
        return (y * width + x) * 4

    def _touch(self):
        self._stamp += 1
        for reader in list(self._readers):
            reader.flush()
        self._readers.clear()

    def _ref(self):
        if self.dead or self._image is None:
            raise RuntimeError("Canvas: trying to use a recycled bitmap " + repr(self))
        return self.image._ensure()

    @staticmethod
    def createBitmap(*args):
        from PIL import Image
        args = [item for item in args if not isinstance(item, JavaObject) or isinstance(item, (Bitmap, Matrix, Bitmap.Config))]
        source = args[0]
        if isinstance(source, Bitmap):
            return Bitmap._part(source, *args[1:])
        if listed(source):
            numbers = [int(item) for item in args[1:] if isinstance(item, int) and not isinstance(item, bool)]
            offset, stride, width, height = numbers if len(numbers) == 4 else [0, numbers[0], numbers[0], numbers[1]]
            bitmap = Bitmap(Image.new("RGBA", (width, height), (0, 0, 0, 0)))
            bitmap.setPixels(source, offset, stride, 0, 0, width, height)
            return bitmap
        width, height = int(source), int(args[1])
        if width <= 0 or height <= 0:
            raise ValueError("width and height must be > 0")
        bitmap = Bitmap(Image.new("RGBA", (width, height), (0, 0, 0, 0)))
        bitmap.alpha = any(item is Bitmap.Config.ALPHA_8 for item in args[2:])
        return bitmap

    @staticmethod
    def _part(source, x=0, y=0, width=None, height=None, matrix=None, smooth=False):
        x, y = int(x), int(y)
        width, height = source.getWidth() - x if width is None else int(width), source.getHeight() - y if height is None else int(height)
        if x < 0 or y < 0 or width <= 0 or height <= 0:
            raise ValueError("x, y must be >= 0 and width, height must be > 0")
        if x + width > source.getWidth() or y + height > source.getHeight():
            raise ValueError("x + width must be <= bitmap.width() and y + height must be <= bitmap.height()")
        if not isinstance(matrix, Matrix) or matrix.isIdentity():
            out = Bitmap(source.image.crop((x, y, x + width, y + height)) if x or y or (width, height) != source.image.size else source.image.copy())
            out.alpha = source.alpha
            return out
        box = RectF(0, 0, width, height)
        matrix.mapRect(box)
        out = Bitmap.createBitmap(max(1, round(box.width())), max(1, round(box.height())))
        canvas = Canvas(out)
        canvas.translate(-box.left, -box.top)
        canvas.concat(matrix)
        canvas.drawBitmap(source, Rect(x, y, x + width, y + height), RectF(0, 0, width, height), Paint(Paint.FILTER_BITMAP_FLAG if smooth else 0))
        return out

    @staticmethod
    def createScaledBitmap(source, width, height, smooth=True):
        out = Bitmap(source.image.resize((max(1, int(width)), max(1, int(height))), 2 if smooth else 0))
        out.alpha = source.alpha
        return out

    def getWidth(self):
        return self._image.size[0] if self._image is not None else 0

    def getHeight(self):
        return self._image.size[1] if self._image is not None else 0

    def getScaledWidth(self, *args):
        return self.getWidth()

    def getScaledHeight(self, *args):
        return self.getHeight()

    def getDensity(self):
        return self.density

    def setDensity(self, value):
        self.density = int(value)

    def copy(self, *args):
        out = Bitmap(self.image.copy())
        out.alpha = self.alpha
        return out

    def extractAlpha(self, *args):
        from PIL import Image
        plain = Image.new("RGBA", self.image.size, (0, 0, 0, 255))
        plain.putalpha(self.image.convert("RGBA").getchannel("A"))
        out = Bitmap(plain)
        out.alpha = True
        if len(args) > 1 and args[1] is not None:
            args[1][0], args[1][1] = 0, 0
        return out

    def getPixel(self, x, y):
        at = self._place(x, y)
        red, green, blue, alpha = self._buffer()[at:at + 4]
        value = alpha << 24 | red << 16 | green << 8 | blue
        return value - 4294967296 if value > 2147483647 else value

    def getColor(self, x, y):
        return Color(self.getPixel(x, y))

    def setPixel(self, x, y, color):
        at = self._place(x, y)
        color = int(color)
        self._buffer(True)[at:at + 4] = bytes((color >> 16 & 255, color >> 8 & 255, color & 255, color >> 24 & 255))

    def getPixels(self, target, offset, stride, x, y, width, height):
        import struct
        x, y, width, height, offset, stride = int(x), int(y), int(width), int(height), int(offset), int(stride)
        if width <= 0 or height <= 0:
            return
        self._place(x, y)
        self._place(x + width - 1, y + height - 1)
        data, full = self._buffer(), self.getWidth()
        for row in range(height):
            at = ((y + row) * full + x) * 4
            line = data[at:at + width * 4]
            line[0::4], line[2::4] = line[2::4], line[0::4]
            target[offset + row * stride:offset + row * stride + width] = struct.unpack("<" + str(width) + "i", line)

    def setPixels(self, source, offset, stride, x, y, width, height):
        import struct
        x, y, width, height, offset, stride = int(x), int(y), int(width), int(height), int(offset), int(stride)
        if width <= 0 or height <= 0:
            return
        self._place(x, y)
        self._place(x + width - 1, y + height - 1)
        data, full = self._buffer(True), self.getWidth()
        for row in range(height):
            line = bytearray(struct.pack("<" + str(width) + "I", *[value & 0xffffffff for value in source[offset + row * stride:offset + row * stride + width]]))
            line[0::4], line[2::4] = line[2::4], line[0::4]
            at = ((y + row) * full + x) * 4
            data[at:at + width * 4] = line

    def copyPixelsToBuffer(self, buffer):
        buffer.put(ArrayList(value - 256 if value > 127 else value for value in self._buffer()))

    def copyPixelsFromBuffer(self, buffer):
        from PIL import Image
        data = ArrayList([0] * (self.getWidth() * self.getHeight() * 4))
        buffer.get(data)
        self.image = Image.frombytes("RGBA", (self.getWidth(), self.getHeight()), bytes(value & 255 for value in data))

    def eraseColor(self, color):
        from PIL import Image
        self.image = Image.new("RGBA", self._image.size, rgba(color))

    def compress(self, kind, quality, stream):
        import io
        out = io.BytesIO()
        name = str(kind)
        if name == "JPEG":
            self.image.convert("RGB").save(out, format="JPEG", quality=int(quality))
        else:
            self.image.save(out, format="WEBP" if name.startswith("WEBP") else "PNG", quality=int(quality))
        stream.write(out.getvalue())
        return True

    def recycle(self):
        if not self.dead:
            self.dead = True
            self._writer = None
            self._pixels, self._edited = None, False
            self._touch()

    def isRecycled(self):
        return self.dead

    def hasAlpha(self):
        return True

    def isMutable(self):
        return True

    def isPremultiplied(self):
        return True

    def getConfig(self):
        return Bitmap.Config.ALPHA_8 if self.alpha else Bitmap.Config.ARGB_8888

    def getRowBytes(self):
        return self.getWidth() * 4

    def getByteCount(self):
        return self.getWidth() * self.getHeight() * 4

    getAllocationByteCount = getByteCount

    def sameAs(self, other):
        return isinstance(other, Bitmap) and self.image == other.image

    def prepareToDraw(self, *args):
        pass

    setHasAlpha = prepareToDraw
    setPremultiplied = prepareToDraw
    setConfig = prepareToDraw

    def reconfigure(self, width, height, *args):
        from PIL import Image
        self.image = Image.new("RGBA", (int(width), int(height)), (0, 0, 0, 0))

    def getGenerationId(self):
        return self._stamp


Bitmap.Config = java_enum("android.graphics.Bitmap.Config", ("ALPHA_8", "RGB_565", "ARGB_4444", "ARGB_8888", "RGBA_F16", "HARDWARE"))
Bitmap.CompressFormat = java_enum("android.graphics.Bitmap.CompressFormat", ("JPEG", "PNG", "WEBP", "WEBP_LOSSY", "WEBP_LOSSLESS"))


class BitmapOptions(JavaObject):
    _path = "android.graphics.BitmapFactory.Options"

    def __init__(self):
        self.inJustDecodeBounds = False
        self.inSampleSize = 1
        self.inPreferredConfig = Bitmap.Config.ARGB_8888
        self.inMutable = False
        self.inBitmap = None
        self.inScaled = True
        self.inDensity = 0
        self.inTargetDensity = 0
        self.inPremultiplied = True
        self.outWidth = 0
        self.outHeight = 0
        self.outMimeType = None
        self.outConfig = None


class BitmapFactory(JavaObject):
    _path = "android.graphics.BitmapFactory"
    Options = BitmapOptions

    @staticmethod
    def _decode(data, options=None):
        import io
        from PIL import Image
        try:
            image = Image.open(io.BytesIO(bytes(data)))
            image.load()
        except Exception:
            if isinstance(options, BitmapOptions):
                options.outWidth = options.outHeight = -1
            return None
        if isinstance(options, BitmapOptions):
            options.outWidth, options.outHeight = image.size
            options.outMimeType = "image/" + str(image.format or "png").lower()
            options.outConfig = Bitmap.Config.ARGB_8888
            if options.inJustDecodeBounds:
                return None
            if options.inSampleSize > 1:
                image = image.resize((max(1, image.size[0] // options.inSampleSize), max(1, image.size[1] // options.inSampleSize)))
        return Bitmap(image.convert("RGBA"))

    @staticmethod
    def decodeFile(path, options=None):
        import _ayu_fs
        try:
            data = _ayu_fs.read_bytes(str(path))
        except OSError:
            return None
        return BitmapFactory._decode(data, options)

    @staticmethod
    def decodeStream(stream, padding=None, options=None):
        return BitmapFactory._decode(stream.readAllBytes(), options) if stream is not None else None

    @staticmethod
    def decodeByteArray(data, offset=0, count=None, options=None):
        chunk = bytes([int(value) & 255 for value in data]) if isinstance(data, list) else bytes(data)
        return BitmapFactory._decode(chunk[int(offset):] if count is None else chunk[int(offset):int(offset) + int(count)], options)

    @staticmethod
    def decodeFileDescriptor(descriptor, padding=None, options=None):
        return BitmapFactory._decode(descriptor.readAllBytes(), options) if implements(descriptor, "readAllBytes") else None

    @staticmethod
    def decodeResource(resources, name, options=None):
        import _ayu_drawables
        return _ayu_drawables.rendered(_ayu_drawables.resource_drawable(name))


_SYMBOLS = (("Aztec", "AZTEC"), ("Code128", "CODE_128"), ("Code39", "CODE_39"), ("Code93", "CODE_93"), ("EAN13", "EAN_13"), ("EAN8", "EAN_8"), ("DataMatrix", "DATA_MATRIX"), ("PDF417", "PDF_417"), ("ITF", "ITF"), ("I2of5", "ITF"), ("UPCE", "UPC_E"), ("Codabar", "CODABAR"), ("QR", "QR_CODE"))


def codes(bitmap):
    found = _ayu.call("pil.codes", bitmap.image._ensure())
    for item in found or ():
        name = str(item.get("kind") or "")
        item["kind"] = next((known for part, known in _SYMBOLS if part in name), "QR_CODE")
    return found or []


class BitmapRegionDecoder(JavaObject):
    _path = "android.graphics.BitmapRegionDecoder"

    def __init__(self, bitmap):
        self.bitmap = bitmap

    @staticmethod
    def newInstance(source, *args):
        if isinstance(source, str):
            bitmap = BitmapFactory.decodeFile(source)
        elif listed(source):
            bitmap = BitmapFactory.decodeByteArray(source, *args[:2]) if len(args) > 1 else BitmapFactory.decodeByteArray(source)
        else:
            bitmap = BitmapFactory.decodeStream(source)
        if bitmap is None:
            raise OSError("Image format not supported")
        return BitmapRegionDecoder(bitmap)

    def getWidth(self):
        return self.bitmap.getWidth()

    def getHeight(self):
        return self.bitmap.getHeight()

    def decodeRegion(self, box, options=None):
        inside = Rect(0, 0, self.getWidth(), self.getHeight())
        if not inside.intersect(box):
            raise ValueError("rectangle is outside the image")
        out = Bitmap.createBitmap(self.bitmap, inside.left, inside.top, inside.width(), inside.height())
        sample = max(1, int(options.inSampleSize)) if isinstance(options, BitmapOptions) else 1
        return Bitmap.createScaledBitmap(out, max(1, inside.width() // sample), max(1, inside.height() // sample)) if sample > 1 else out

    def recycle(self):
        self.bitmap = None

    def isRecycled(self):
        return self.bitmap is None


class ImageDecoder(JavaObject):
    _path = "android.graphics.ImageDecoder"
    ALLOCATOR_DEFAULT, ALLOCATOR_SOFTWARE, ALLOCATOR_SHARED_MEMORY, ALLOCATOR_HARDWARE = range(4)

    def __init__(self, bitmap):
        self.size = (bitmap.getWidth(), bitmap.getHeight())
        self.crop = None

    @staticmethod
    def createSource(*args):
        source = args[-1]
        if implements(source, "getAbsolutePath"):
            return str(source.getAbsolutePath())
        if len(args) > 1 and implements(args[0], "openInputStream"):
            return args[0].openInputStream(source)
        return source

    @staticmethod
    def decodeBitmap(source, listener=None):
        if isinstance(source, str):
            bitmap = BitmapFactory.decodeFile(source)
        elif implements(source, "readAllBytes"):
            bitmap = BitmapFactory.decodeStream(source)
        else:
            bitmap = BitmapFactory.decodeByteArray(source.array() if implements(source, "array") else source)
        if bitmap is None:
            raise OSError("Failed to create image decoder with message 'unimplemented'")
        if listener is not None:
            decoder = ImageDecoder(bitmap)
            notify(listener, "onHeaderDecoded", decoder, decoder, source)
            if decoder.size != (bitmap.getWidth(), bitmap.getHeight()):
                bitmap = Bitmap.createScaledBitmap(bitmap, *decoder.size)
            if decoder.crop is not None:
                box = decoder.crop
                bitmap = Bitmap.createBitmap(bitmap, box.left, box.top, box.width(), box.height())
        return bitmap

    @staticmethod
    def decodeDrawable(source, listener=None):
        import _ayu_drawables
        return _ayu_drawables.BitmapDrawable(ImageDecoder.decodeBitmap(source, listener))

    def getSize(self):
        import _ayu_android
        return _ayu_android.Size(*self.size)

    def setTargetSize(self, width, height):
        self.size = (int(width), int(height))

    def setTargetSampleSize(self, value):
        self.size = (max(1, self.size[0] // int(value)), max(1, self.size[1] // int(value)))

    def setCrop(self, box):
        self.crop = box

    def setAllocator(self, *args):
        pass

    setMutableRequired = setAllocator
    setOnPartialImageListener = setAllocator
    setMemorySizePolicy = setAllocator


def _bounds(items):
    return _items_box(items) or (0.0, 0.0, 0.0, 0.0)


def _ink(paint):
    if isinstance(paint, Paint):
        return paint
    if paint is None:
        raise _ayu_java.phantom("java.lang.NullPointerException")("Attempt to invoke virtual method 'long android.graphics.Paint.getNativeInstance()' on a null object reference")
    return Paint()


class Canvas(JavaObject):
    _path = "android.graphics.Canvas"
    ALL_SAVE_FLAG = 31
    MATRIX_SAVE_FLAG = 1
    CLIP_SAVE_FLAG = 2
    HAS_ALPHA_LAYER_SAVE_FLAG = 4

    def __init__(self, bitmap=None, *args):
        self.bitmap = None
        self.setBitmap(bitmap if isinstance(bitmap, Bitmap) else None)

    def _begin(self, width, height):
        self.size = (int(width), int(height))
        self.matrix = IDENTITY
        self.clip = (0.0, 0.0, float(width), float(height))
        self.levels = [[]]
        self.saved = []
        self.layers = 0
        self.commands = []
        self.drawn = False

    def setBitmap(self, bitmap):
        if self.bitmap is not None:
            self.flush()
        self.bitmap = bitmap
        self._begin(bitmap.getWidth() if bitmap is not None else 0, bitmap.getHeight() if bitmap is not None else 0)

    def getWidth(self):
        return self.size[0]

    def getHeight(self):
        return self.size[1]

    def getDensity(self):
        return 480

    def setDensity(self, *args):
        pass

    setDrawFilter = setDensity
    enableZ = setDensity
    disableZ = setDensity

    def isHardwareAccelerated(self):
        return False

    isOpaque = isHardwareAccelerated

    def getMaximumBitmapWidth(self):
        return 8192

    getMaximumBitmapHeight = getMaximumBitmapWidth

    def _replay(self):
        out = []
        for index, level in enumerate(self.levels):
            if index:
                out.append(["S"])
            out.extend(level)
        return out

    def flush(self):
        bitmap = self.bitmap
        if bitmap is None or not self.drawn:
            return
        commands, self.commands, self.drawn = self.commands, self._replay(), False
        if bitmap._writer is self:
            bitmap._writer = None
        if bitmap.dead or bitmap._image is None:
            return
        _ayu.call("pil.canvas", bitmap._image._ensure(), commands)

    def _draw(self, command, held=()):
        bitmap = self.bitmap
        if bitmap is None:
            return
        if bitmap._writer is not self or bitmap._edited:
            bitmap._settle()
            bitmap._writer = self
        if not self.drawn:
            self.drawn = True
            bitmap._touch()
        for item in held:
            if item is not bitmap:
                item._readers.add(self)
        self.commands.append(command)
        if len(self.commands) >= BATCH and not self.layers:
            self.flush()

    def _state(self, command):
        self.commands.append(command)
        level = self.levels[-1]
        if command[0] == "M" and level and level[-1][0] == "M":
            level[-1] = ["M"] + [round(value, 6) for value in times(level[-1][1:], command[1:])]
        else:
            level.append(command)

    def save(self, *args):
        self.saved.append((self.matrix, self.clip, False))
        self.levels.append([])
        self.commands.append(["S"])
        return len(self.saved)

    def saveLayer(self, *args):
        box = None
        if args and isinstance(args[0], Rect):
            box, args = _edges(args)[0], args[1:]
        elif len(args) >= 4 and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in args[:4]):
            box, args = args[:4], args[4:]
        paint = next((item for item in args if isinstance(item, Paint)), None)
        return self._layer(box, paint._out(image=True) if paint is not None else {})

    def saveLayerAlpha(self, *args):
        box = None
        if args and isinstance(args[0], Rect) or args and args[0] is None:
            box, args = _edges(args)[0] if args[0] is not None else None, args[1:]
        elif len(args) >= 5:
            box, args = args[:4], args[4:]
        return self._layer(box, {"a": round(max(0, min(255, int(args[0]))) / 255, 4)})

    def _layer(self, box, paint):
        paint.pop("n", None)
        self.saved.append((self.matrix, self.clip, True))
        self.layers += 1
        self.levels.append([])
        self.commands.append(["L", [number(value) for value in box] if box is not None else None, paint])
        return len(self.saved)

    def restore(self):
        if not self.saved:
            raise RuntimeError("Underflow in restore - more restores than saves")
        self.matrix, self.clip, layered = self.saved.pop()
        self.layers -= layered
        self.levels.pop()
        self.commands.append(["R"])

    def restoreToCount(self, count):
        while len(self.saved) >= max(1, int(count)):
            self.restore()

    def getSaveCount(self):
        return len(self.saved) + 1

    def _concat(self, matrix):
        if matrix == IDENTITY:
            return
        self.matrix = times(self.matrix, matrix)
        self._state(["M"] + [round(value, 6) for value in matrix])

    def translate(self, x, y):
        self._concat((1.0, 0.0, 0.0, 1.0, float(x), float(y)))

    def scale(self, x, y, *pivot):
        self._concat(_flattened(Matrix._scaled(x, y, *pivot)))

    def rotate(self, angle, *pivot):
        self._concat(_flattened(Matrix._turned(angle, *pivot)))

    def skew(self, x, y):
        self._concat((1.0, float(y), float(x), 1.0, 0.0, 0.0))

    def concat(self, matrix):
        if isinstance(matrix, Matrix):
            self._concat(matrix_of(matrix))

    def setMatrix(self, matrix):
        self.matrix = matrix_of(matrix) if isinstance(matrix, Matrix) else IDENTITY
        self._state(["A"] + [round(value, 6) for value in self.matrix])

    def getMatrix(self, target=None):
        a, b, c, d, x, y = self.matrix
        found = target if target is not None else Matrix()
        found.values = [a, c, x, b, d, y, 0.0, 0.0, 1.0]
        return found

    def _clip(self, box, shape, odd, outside):
        if not outside:
            box, clip = mapped_box(self.matrix, box), self.clip
            self.clip = (max(clip[0], box[0]), max(clip[1], box[1]), min(clip[2], box[2]), min(clip[3], box[3]))
        self._state(["K", shape, odd, bool(outside)])
        return self.clip[0] < self.clip[2] and self.clip[1] < self.clip[3]

    def clipRect(self, *args):
        box, rest = _edges(args)
        return self._clip(box, ["R"] + [number(value) for value in box], False, bool(rest) and str(rest[-1]) == "DIFFERENCE")

    def clipOutRect(self, *args):
        box = _edges(args)[0]
        return self._clip(box, ["R"] + [number(value) for value in box], False, True)

    def clipPath(self, path, *args):
        items, odd = path._outline()
        return self._clip(_bounds(items), flat(items), odd, bool(args) and str(args[-1]) == "DIFFERENCE")

    def clipOutPath(self, path):
        return self._clip(_bounds(path.items), flat(path.items), path._odd(), True)

    def getClipBounds(self, target=None):
        back = inverted(self.matrix)
        left, top, right, bottom = self.clip
        found = (0, 0, 0, 0)
        if back is not None and left < right and top < bottom:
            box = mapped_box(back, self.clip)
            found = (math.floor(box[0] + 1e-6), math.floor(box[1] + 1e-6), math.ceil(box[2] - 1e-6), math.ceil(box[3] - 1e-6))
        if target is None:
            return Rect(*found)
        target.set(*found)
        return found[0] < found[2] and found[1] < found[3]

    def quickReject(self, *args):
        if isinstance(args[0], Path):
            box = _bounds(args[0].items)
        else:
            box = _edges(args)[0]
        left, top, right, bottom = mapped_box(self.matrix, box)
        return left >= self.clip[2] or right <= self.clip[0] or top >= self.clip[3] or bottom <= self.clip[1]

    def drawColor(self, color, mode=None):
        self._draw(["F", {"c": _plain(color), "b": mode_name(mode)} if mode is not None else {"c": _plain(color)}])

    def drawARGB(self, alpha, red, green, blue):
        self.drawColor(Color.argb(int(alpha), int(red), int(green), int(blue)))

    def drawRGB(self, red, green, blue):
        self.drawARGB(255, red, green, blue)

    def drawPaint(self, paint):
        paint = _ink(paint)
        self._draw(["F", paint._out(False)], paint._held())

    def _shape(self, shape, paint, stroked=None):
        paint = _ink(paint)
        effect = paint.effect
        if effect is not None and type(effect) is not DashPathEffect:
            shape = flat(effect._bend(_unpacked(shape)))
        self._draw(["P", shape, False, paint._out(stroked)], paint._held())

    def drawRect(self, *args):
        box, rest = _edges(args)
        self._shape(["R"] + [number(value) for value in box], rest[0])

    def drawRoundRect(self, *args):
        (left, top, right, bottom), rest = _edges(args)
        self._shape(["U"] + [number(value) for value in (left, top, right, bottom, rest[0], rest[1])], rest[2])

    def drawDoubleRoundRect(self, outer, *args):
        numbers, inner, paint = [[]], None, _ink(args[-1])
        for item in args[:-1]:
            if isinstance(item, Rect):
                inner = item
                numbers.append([])
            else:
                numbers[-1].append(item)
        path = Path()
        for box, radii in ((outer, numbers[0]), (inner, numbers[1])):
            path._figure(*round_rect(box.left, box.top, box.right, box.bottom, [float(value) for value in radii[0]] if listed(radii[0]) else [float(radii[0]), float(radii[1])] * 4))
        self._draw(["P", flat(path.items), True, paint._out()], paint._held())

    def drawOval(self, *args):
        box, rest = _edges(args)
        self._shape(["O"] + [number(value) for value in box], rest[0])

    def drawCircle(self, x, y, radius, paint):
        if radius > 0:
            self._shape(["O"] + [number(value) for value in (x - radius, y - radius, x + radius, y + radius)], paint)

    def drawArc(self, *args):
        box, (start, sweep, center, paint) = _edges(args)
        if abs(sweep) >= 360:
            self.drawOval(*box, paint)
            return
        point, curves = arc(*box, float(start), float(sweep))
        middle = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        items = [("M",) + middle, ("L",) + point] if center else [("M",) + point]
        self._shape(flat(items + curves + ([("Z",)] if center else [])), paint)

    def drawLine(self, x1, y1, x2, y2, paint):
        self._shape(flat([("M", x1, y1), ("L", x2, y2)]), paint, True)

    def drawLines(self, values, *args):
        if len(args) == 3:
            values = values[int(args[0]):int(args[0]) + int(args[1])]
        items = []
        for index in range(0, len(values) - 3, 4):
            items.extend((("M", values[index], values[index + 1]), ("L", values[index + 2], values[index + 3])))
        self._shape(flat(items), args[-1], True)

    def drawPoint(self, x, y, paint):
        self.drawPoints([x, y], paint)

    def drawPoints(self, values, *args):
        if len(args) == 3:
            values = values[int(args[0]):int(args[0]) + int(args[1])]
        paint = _ink(args[-1])
        half = max(1.0, paint.width) / 2
        shape = []
        for index in range(0, len(values) - 1, 2):
            x, y = values[index], values[index + 1]
            shape.extend(["O" if paint.cap is Paint.Cap.ROUND else "R"] + [number(value) for value in (x - half, y - half, x + half, y + half)])
        self._draw(["P", shape, False, paint._out(False)], paint._held())

    def drawPath(self, path, paint):
        items, odd = path._outline()
        paint = _ink(paint)
        if paint.effect is not None:
            items = paint.effect._bend(items)
        if items:
            self._draw(["P", flat(items), odd, paint._out()], paint._held())

    def drawText(self, text, *args):
        x, y, paint = args[-3:]
        paint = _ink(paint)
        text = _chosen(text, args[:-3]).replace("\n", " ")
        if text:
            self._draw(["T", text, number(x), number(y), paint._text_out()], paint._held())

    def drawTextRun(self, text, start, end, first, last, x, y, right, paint):
        self.drawText(text, start, end, x, y, paint)

    def drawPosText(self, text, *args):
        paint, places = args[-1], args[-2]
        for index, char in enumerate(_chosen(text, args[:-2])):
            self.drawText(char, places[index * 2], places[index * 2 + 1], paint)

    def drawTextOnPath(self, text, *args):
        path, across, down, paint = args[-4:]
        paint = _ink(paint)
        text = _chosen(text, args[:-4])
        measure = PathMeasure(path, False)
        total = measure.getLength()
        widths = [paint._length(char) for char in text]
        place = float(across) + {"CENTER": (total - sum(widths)) / 2, "RIGHT": total - sum(widths)}.get(str(paint.align), 0.0)
        plain = Paint(paint)
        plain.align = Paint.Align.LEFT
        for char, width in zip(text, widths):
            middle = place + width / 2
            place += width
            position, tangent = [0.0, 0.0], [1.0, 0.0]
            if not 0 <= middle <= total or not measure.getPosTan(middle, position, tangent):
                continue
            self.save()
            self._concat((tangent[0], tangent[1], -tangent[1], tangent[0], position[0], position[1]))
            self.drawText(char, -width / 2, float(down), plain)
            self.restore()

    def drawBitmap(self, bitmap, *args):
        paint = args[-1] if args and isinstance(args[-1], Paint) else None
        if args and (paint is not None or args[-1] is None):
            args = args[:-1]
        if not isinstance(bitmap, Bitmap):
            if not listed(bitmap):
                return
            offset, stride, x, y, width, height = args[:6]
            bitmap = Bitmap.createBitmap(bitmap, offset, stride, width, height, Bitmap.Config.ARGB_8888)
            args = (x, y)
        if bitmap._image is None or bitmap.dead:
            raise RuntimeError("Canvas: trying to use a recycled bitmap " + repr(bitmap))
        if bitmap is self.bitmap:
            bitmap = bitmap.copy()
        width, height = bitmap.getWidth(), bitmap.getHeight()
        source, matrix = None, None
        target = (0.0, 0.0, width, height)
        if args and isinstance(args[0], Matrix):
            matrix = matrix_of(args[0])
        elif len(args) >= 2 and isinstance(args[1], Rect):
            source = _edges(args)[0] if isinstance(args[0], Rect) else None
            target = _edges(args[1:])[0]
        elif len(args) >= 2:
            target = (args[0], args[1], args[0] + width, args[1] + height)
        out = paint._out(image=True) if paint is not None else {}
        if bitmap.alpha and paint is not None:
            out["f"] = {"c": filtered(paint.color, paint.filter), "b": "SRC_IN"}
            out.pop("a", None)
        if out.get("n") and (matrix is None and (source is None and target[2] - target[0] == width and target[3] - target[1] == height) and self.matrix[:4] == (1.0, 0.0, 0.0, 1.0)):
            out.pop("n")
        if matrix is not None:
            self.save()
            self._concat(matrix)
        self._draw(["I", bitmap._ref(), [number(value) for value in source] if source is not None else None, [number(value) for value in target], out], (bitmap,))
        if matrix is not None:
            self.restore()

    def drawIcon(self, name, box, color, alpha):
        self._draw(["N", str(name), [number(value) for value in box], color, round(alpha, 4)])

    def drawPicture(self, picture, *args):
        self.save()
        if args:
            box = _edges(args)[0]
            self.translate(box[0], box[1])
            if picture.getWidth() and picture.getHeight():
                self.scale((box[2] - box[0]) / picture.getWidth(), (box[3] - box[1]) / picture.getHeight())
        self._include(picture.commands, picture.held)
        self.restore()

    def _include(self, commands, held):
        base = self.matrix
        self.save()
        self.layers += 1
        for command in commands:
            if command[0] == "A":
                command = ["A"] + [round(value, 6) for value in times(base, command[1:])]
            if command[0] in ("S", "R", "L", "M", "A", "K"):
                self.commands.append(command)
            else:
                self._draw(command, held)
                held = ()
        self.layers -= 1
        self.restore()

    def drawRenderNode(self, *args):
        _ayu.unsupported("android.graphics.Canvas.drawRenderNode")

    drawVertices = drawRenderNode
    drawBitmapMesh = drawRenderNode
    drawGlyphs = drawRenderNode


Canvas.EdgeType = java_enum("android.graphics.Canvas.EdgeType", ("BW", "AA"))
Canvas.VertexMode = java_enum("android.graphics.Canvas.VertexMode", ("TRIANGLES", "TRIANGLE_STRIP", "TRIANGLE_FAN"))


class Region(JavaObject):
    _path = "android.graphics.Region"

    def __init__(self, *args):
        self.cells = []
        if args:
            self.set(*args)

    def set(self, *args):
        self.cells = _cells_of(args)
        return bool(self.cells)

    def setEmpty(self):
        self.cells = []

    def setPath(self, path, clip):
        rows = []
        items, odd = path._outline()
        for left, top, right, bottom in _cells_of((clip,)):
            box = _bounds(items)
            for row in range(max(top, math.floor(box[1])), min(bottom, math.ceil(box[3]))):
                spans = _spans_at(items, odd, row + 0.5)
                rows.append((row, row + 1, [(max(left, math.ceil(one - 0.5)), min(right, math.ceil(two - 0.5))) for one, two in spans]))
        self.cells = _stacked(rows)
        return bool(self.cells)

    def isEmpty(self):
        return not self.cells

    def isRect(self):
        return len(self.cells) == 1

    def isComplex(self):
        return len(self.cells) > 1

    def getBounds(self, target=None):
        found = Rect(min(cell[0] for cell in self.cells), min(cell[1] for cell in self.cells), max(cell[2] for cell in self.cells), max(cell[3] for cell in self.cells)) if self.cells else Rect()
        if target is None:
            return found
        target.set(found)
        return bool(self.cells)

    def getBoundaryPath(self, target=None):
        path = target if target is not None else Path()
        path.reset()
        for cell in self.cells:
            path.addRect(*cell, Path.Direction.CW)
        return path if target is None else bool(self.cells)

    def contains(self, x, y):
        return any(left <= x < right and top <= y < bottom for left, top, right, bottom in self.cells)

    def quickContains(self, *args):
        return self.isRect() and self.getBounds().contains(*args)

    def quickReject(self, *args):
        other = args[0].getBounds() if isinstance(args[0], Region) else Rect(*_edges(args)[0])
        return not Rect.intersects(self.getBounds(), other)

    def translate(self, x, y, target=None):
        target = self if target is None else target
        target.cells = [(left + int(x), top + int(y), right + int(x), bottom + int(y)) for left, top, right, bottom in self.cells]

    def op(self, *args):
        name = str(args[-1])
        sources = args[:-1]
        if len(sources) == 2:
            first, second = _cells_of(sources[:1]), _cells_of(sources[1:])
        else:
            first, second = self.cells, _cells_of(sources)
        rule = {"REPLACE": lambda one, two: two, "DIFFERENCE": lambda one, two: one and not two, "REVERSE_DIFFERENCE": lambda one, two: two and not one, "INTERSECT": lambda one, two: one and two, "UNION": lambda one, two: one or two, "XOR": lambda one, two: one != two}[name]
        levels = sorted({value for cell in first + second for value in (cell[1], cell[3])})
        rows = []
        for top, bottom in zip(levels, levels[1:]):
            here = [[(cell[0], cell[2]) for cell in cells if cell[1] <= top < cell[3]] for cells in (first, second)]
            edges = sorted({value for spans in here for span in spans for value in span})
            rows.append((top, bottom, [(left, right) for left, right in zip(edges, edges[1:]) if rule(*[any(one <= left < two for one, two in spans) for spans in here])]))
        self.cells = _stacked(rows)
        return bool(self.cells)

    def union(self, box):
        return self.op(box, Region.Op.UNION)

    def equals(self, other):
        return isinstance(other, Region) and self.cells == other.cells


def _cells_of(values):
    if isinstance(values[0], Region):
        return list(values[0].cells)
    left, top, right, bottom = [int(value) for value in _edges(values)[0]]
    return [(left, top, right, bottom)] if left < right and top < bottom else []


def _stacked(rows):
    out, before, start, last = [], [], 0, None
    for top, bottom, spans in rows + [(None, None, [])]:
        merged = []
        for left, right in spans:
            if left >= right:
                continue
            if merged and merged[-1][1] >= left:
                merged[-1] = (merged[-1][0], max(merged[-1][1], right))
            else:
                merged.append((left, right))
        if merged != before or top != last:
            out.extend((left, start, right, last) for left, right in before)
            before, start = merged, top
        last = bottom
    return out


def _spans_at(items, odd, level):
    if len(items) == 1 and items[0][0] == "B":
        _, name, first, one, second, two = items[0]
        sides = [_spans_at(first, one, level), _spans_at(second, two, level)]
        rule = {"difference": lambda left, right: left and not right, "intersect": lambda left, right: left and right, "union": lambda left, right: left or right, "xor": lambda left, right: left != right}[name]
        edges = sorted({value for spans in sides for span in spans for value in span})
        return [(left, right) for left, right in zip(edges, edges[1:]) if rule(*[any(start <= left < stop for start, stop in spans) for spans in sides])]
    path = Path()
    path.items = list(items)
    crossed = []
    for contour in PathMeasure(path, True).contours:
        points = [_along(entry[1], share) for entry in contour for share, _ in entry[2]]
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
            if (y1 <= level) != (y2 <= level):
                crossed.append((x1 + (level - y1) * (x2 - x1) / (y2 - y1), 1 if y2 > y1 else -1))
    crossed.sort()
    out, turns = [], 0
    for (x, side), (stop, _) in zip(crossed, crossed[1:]):
        turns += side
        if turns & 1 if odd else turns:
            out.append((x, stop))
    return out


Region.Op = java_enum("android.graphics.Region.Op", ("DIFFERENCE", "INTERSECT", "UNION", "XOR", "REVERSE_DIFFERENCE", "REPLACE"))


def _flattened(values):
    return values[0], values[3], values[1], values[4], values[2], values[5]


def _unpacked(shape):
    name = shape[0]
    path = Path()
    if name == "R":
        path.addRect(*shape[1:5])
    elif name == "O":
        path.addOval(*shape[1:5])
    elif name == "U":
        path.addRoundRect(*shape[1:7], Path.Direction.CW)
    else:
        sizes, index = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}, 0
        while index < len(shape):
            count = sizes[shape[index]]
            path.items.append(tuple(shape[index:index + count + 1]))
            index += count + 1
    return path.items


class Recorder(Canvas):
    _path = "android.graphics.RecordingCanvas"

    def __init__(self, width, height, view=None):
        self.bitmap = None
        self._begin(width, height)
        self._view = view
        self.held = []
        self.under = None
        self.filled = False

    def isHardwareAccelerated(self):
        return True

    def flush(self):
        pass

    def _draw(self, command, held=()):
        self.held.extend(held)
        self.commands.append(command)

    def _split(self, view):
        if view is self._view and self.under is None:
            self.under = self.commands
            self.commands = self._replay()
            self.fresh = len(self.commands)
        elif view is not self._view:
            _draw_children(self, view)

    def parts(self):
        if self.under is None:
            return _tidy(self.commands), []
        return _tidy(self.under), _tidy(self.commands) if len(self.commands) > self.fresh else []


def _tidy(commands):
    drawn = {"F", "P", "T", "I", "N"}
    if not any(command[0] in drawn for command in commands):
        return []
    out = []
    for command in commands:
        if command[0] == "R" and out and out[-1][0] in ("S", "M", "A", "K"):
            index = len(out) - 1
            while index >= 0 and out[index][0] in ("M", "A", "K"):
                index -= 1
            if index >= 0 and out[index][0] == "S":
                del out[index:]
                continue
        if command[0] == "M" and out and out[-1][0] == "M":
            out[-1] = ["M"] + [round(value, 6) for value in times(out[-1][1:], command[1:])]
            continue
        out.append(command)
    while out and out[-1][0] in ("S", "M", "A", "K"):
        out.pop()
    return out


def draw_child(canvas, view, child):
    if child._visible != 0 or child._frame is None:
        return
    canvas.save()
    canvas.translate(child._frame[0] - view._scroll[0] + child.getTranslationX(), child._frame[1] - view._scroll[1] + child.getTranslationY())
    if child.getRotation() or child.getScaleX() != 1.0 or child.getScaleY() != 1.0:
        canvas.rotate(child.getRotation(), child.getPivotX(), child.getPivotY())
        canvas.scale(child.getScaleX(), child.getScaleY(), child.getPivotX(), child.getPivotY())
    layered = child.getAlpha() < 1.0
    if layered:
        canvas.saveLayerAlpha(0, 0, child.getWidth(), child.getHeight(), int(child.getAlpha() * 255))
    child.draw(canvas)
    if layered:
        canvas.restore()
    canvas.restore()


def _draw_children(canvas, view):
    for child in list(view._children):
        draw_child(canvas, view, child)


Canvas._split = lambda self, view: _draw_children(self, view)


class Picture(JavaObject):
    _path = "android.graphics.Picture"

    def __init__(self, source=None):
        self.size = (0, 0)
        self.commands, self.held, self.canvas = [], [], None
        if isinstance(source, Picture):
            self.size, self.commands, self.held = source.size, list(source.commands), list(source.held)

    def beginRecording(self, width, height):
        self.size = (int(width), int(height))
        self.canvas = Recorder(width, height)
        return self.canvas

    def endRecording(self):
        if self.canvas is not None:
            self.commands, self.held, self.canvas = _tidy(self.canvas.commands), self.canvas.held, None

    def getWidth(self):
        return self.size[0]

    def getHeight(self):
        return self.size[1]

    def draw(self, canvas):
        self.endRecording()
        canvas._include(self.commands, self.held)


class RenderEffect(JavaObject):
    _path = "android.graphics.RenderEffect"

    def __init__(self, blur=0.0):
        self.blur = float(blur)

    @staticmethod
    def createBlurEffect(across, down, *args):
        return RenderEffect(max(float(across), float(down)))


class PixelFormat(JavaObject):
    _path = "android.graphics.PixelFormat"
    UNKNOWN = 0
    TRANSLUCENT = -3
    TRANSPARENT = -2
    OPAQUE = -1
    RGBA_8888 = 1
    RGBX_8888 = 2
    RGB_888 = 3
    RGB_565 = 4


class ImageFormat(JavaObject):
    _path = "android.graphics.ImageFormat"
    JPEG = 256
    NV21 = 17
    YUV_420_888 = 35


class Outline(JavaObject):
    _path = "android.graphics.Outline"

    def __init__(self, *args):
        self.setEmpty()

    def setEmpty(self):
        self.shape = None

    def isEmpty(self):
        return self.shape is None

    def setRect(self, *args):
        self.shape = _edges(args)[0] + (0.0,)

    def setRoundRect(self, *args):
        box, rest = _edges(args)
        self.shape = tuple(box) + (float(rest[0]),)

    def setOval(self, *args):
        box = _edges(args)[0]
        self.shape = tuple(box) + (min(box[2] - box[0], box[3] - box[1]) / 2,)

    def setPath(self, path):
        self.shape = _bounds(path.items) + (0.0,)

    setConvexPath = setPath

    def setAlpha(self, *args):
        pass

    def getRadius(self):
        return self.shape[4] if self.shape is not None else -1.0


Alignment = java_enum("android.text.Layout.Alignment", ("ALIGN_NORMAL", "ALIGN_OPPOSITE", "ALIGN_CENTER"))


def _units(text):
    return len(text) if text.isascii() else len(text.encode("utf-16-le", "surrogatepass")) // 2


class Layout(JavaObject):
    _path = "android.text.Layout"
    Alignment = Alignment
    DIR_LEFT_TO_RIGHT = 1
    DIR_RIGHT_TO_LEFT = -1
    BREAK_STRATEGY_SIMPLE = 0

    @staticmethod
    def getDesiredWidth(source, *args):
        paint = args[-1]
        text = str(source)[int(args[0]):int(args[1])] if len(args) >= 3 else source
        return max([0.0] + [Layout._advance(line, paint) for line in (text.split("\n") if isinstance(text, str) else [text])])

    @staticmethod
    def _advance(text, paint):
        return sum(run.length() for run in _runs(text, 0, len(str(text)), paint))


class _Run:
    def __init__(self, source, start, end, paint, span=None):
        self.source, self.start, self.end = source, start, end
        self.text = str(source)[start:end]
        self.paint, self.span = paint, span
        self.box = None
        self.edges = None
        if span is not None:
            metrics = paint.getFontMetricsInt()
            self.box = number(notify(span, "getSize", paint, source, start, end, metrics) or 0)
            self.edges = metrics

    def length(self):
        return self.box if self.box is not None else self.paint._length(self.text)

    def metrics(self):
        found = self.edges if self.edges is not None else self.paint.getFontMetricsInt()
        return int(found.ascent), int(found.descent), min(int(found.top), int(found.ascent)), max(int(found.bottom), int(found.descent))

    def out(self):
        return [self.text, self.paint._font()[0], number(self.paint._extra())] + ([] if self.box is None else [self.box])


def _runs(source, start, end, paint):
    if end <= start:
        return []
    spans = [item for item in getattr(source, "spans", ()) if item[1] < end and item[2] > start and implements(item[0], "updateDrawState")] if not isinstance(source, str) else []
    if not spans:
        return [_Run(source, start, end, paint)]
    points = sorted({start, end} | {point for _, one, two in spans for point in (one, two) if start < point < end})
    swaps = [item for item in spans if implements(item[0], "getSize") and implements(item[0], "draw")]
    out = []
    for one, two in zip(points, points[1:]):
        found = next((item for item in swaps if item[1] <= one and item[2] >= two), None)
        if found is not None and out and out[-1].span is found[0]:
            continue
        own = TextPaint(paint)
        for span, first, last in spans:
            if first <= one and last >= two:
                notify(span, "updateDrawState", own)
        out.append(_Run(source, one, two, own) if found is None else _Run(source, max(start, found[1]), min(end, found[2]), own, found[0]))
    return out


def exotic(text):
    return any(str(getattr(type(item[0]), "_path", "")).endswith(("MaskFilterSpan", "ScaleXSpan")) or any(_own(item[0], name) for name in ("draw", "getSize", "updateDrawState")) for item in getattr(text, "spans", ()))


def _own(span, name):
    found = next((cls.__dict__[name] for cls in type(span).__mro__ if name in cls.__dict__), None)
    return found is not None and not str(getattr(found, "__module__", "")).startswith("_ayu_")


class StaticLayout(Layout):
    _path = "android.text.StaticLayout"

    def __init__(self, text, *args):
        self._limit, self._cut, self._cut_width = None, None, None
        args = list(args)
        if args and isinstance(args[0], int) and len(args) >= 3 and isinstance(args[1], int) and isinstance(args[2], Paint):
            text = _slice(text, args[0], args[1])
            args = args[2:]
        self.text = text
        self.paint = args[0]
        self.width = int(args[1])
        self.alignment = args[2] if len(args) > 2 and args[2] is not None else Alignment.ALIGN_NORMAL
        self.multiplier = float(args[3]) if len(args) > 3 else 1.0
        self.extra = float(args[4]) if len(args) > 4 else 0.0
        self.padded = bool(args[5]) if len(args) > 5 else True
        if len(args) > 7:
            self._cut, self._cut_width = args[6], int(args[7])
        self._build()

    @classmethod
    def _made(cls, builder):
        layout = cls.__new__(cls)
        layout.text, layout.paint, layout.width = builder.text, builder.paint, builder.width
        layout.alignment, layout.multiplier, layout.extra, layout.padded = builder.alignment, builder.multiplier, builder.extra, builder.padded
        layout._limit, layout._cut, layout._cut_width = builder.lines, builder.cut, builder.cut_width
        layout._build()
        return layout

    def _build(self):
        text = str(self.text)
        self.lines = []
        runs = _runs(self.text, 0, len(text), self.paint)
        found = _ayu.call("pil.breaks", [run.out() for run in runs], float(max(1, self.width))) if runs else None
        ascii_only = text.isascii()
        raw = None if ascii_only else text.encode("utf-16-le", "surrogatepass")

        def place(units):
            return units if ascii_only else len(raw[:units * 2].decode("utf-16-le", "surrogatepass"))
        pieces = [(place(int(item[0])), place(int(item[1])), float(item[2])) for item in found or ()]
        if not pieces or text.endswith("\n"):
            pieces.append((len(text), len(text), 0.0))
        clipped = self._limit is not None and len(pieces) > self._limit
        if clipped:
            pieces = pieces[:max(1, self._limit)]
        base = _Run(text, 0, 0, self.paint).metrics()
        edges = [(run.start, run.end, run.metrics()) for run in runs]
        self.pads = [0, 0]
        top = 0
        for index, (start, end, width) in enumerate(pieces):
            found = [item[2] for item in edges if item[0] < end and item[1] > start] or [base]
            above, below = -min(item[0] for item in found), max(item[1] for item in found)
            if self.padded and index == 0:
                high = -min(item[2] for item in found)
                self.pads[0], above = above - high, high
            last = index == len(pieces) - 1
            if self.padded and last:
                low = max(item[3] for item in found)
                self.pads[1], below = low - below, low
            if not last and (self.multiplier != 1.0 or self.extra):
                spare = (above + below) * (self.multiplier - 1.0) + self.extra
                below += int(spare + 0.5) if spare >= 0 else -int(0.5 - spare)
            self.lines.append({"start": start, "end": end, "width": width, "top": top, "baseline": top + above, "bottom": top + above + below, "ascent": above, "descent": below, "tail": ""})
            top += above + below
        if clipped and self._cut is not None and str(self._cut) in ("END", "MARQUEE", "END_SMALL"):
            self._ellipsize(self.lines[-1], text)

    def _ellipsize(self, line, text):
        room = self._cut_width if self._cut_width else self.width
        dots = self.paint._length("\u2026")
        end = line["end"]
        while end > line["start"] and self._span_width(line["start"], end) + dots > room:
            end -= 1
        while end > line["start"] and text[end - 1].isspace():
            end -= 1
        line["cut"], line["tail"] = end, "\u2026"
        line["width"] = self._span_width(line["start"], end) + dots

    def _span_width(self, start, end):
        return sum(run.length() for run in _runs(self.text, start, end, self.paint))

    def _offset(self, line):
        name = str(self.alignment)
        spare = self.width - line["width"]
        return spare / 2 if name == "ALIGN_CENTER" else spare if name in ("ALIGN_OPPOSITE", "ALIGN_RIGHT") else 0.0

    def draw(self, canvas, *args):
        for line in self.lines:
            x = self._offset(line)
            end = line.get("cut", line["end"])
            for run in _runs(self.text, line["start"], end, self.paint) + ([_Run(line["tail"], 0, 1, self.paint)] if line["tail"] else []):
                paint, width = run.paint, run.length()
                back = getattr(paint, "bgColor", 0)
                if isinstance(back, int) and back:
                    fill = Paint()
                    fill.color = back
                    canvas.drawRect(x, line["top"], x + width, line["bottom"], fill)
                if run.span is not None:
                    notify(run.span, "draw", canvas, run.source, run.start, run.end, float(x), line["top"], line["baseline"], line["bottom"], paint)
                elif run.text.strip():
                    plain = paint if paint.align is Paint.Align.LEFT else TextPaint(paint)
                    plain.align = Paint.Align.LEFT
                    shift = getattr(paint, "baselineShift", 0)
                    canvas.drawText(run.text.rstrip("\n"), x, line["baseline"] + (shift if isinstance(shift, (int, float)) else 0), plain)
                x += width

    def _line(self, index):
        return self.lines[max(0, min(len(self.lines) - 1, int(index)))]

    def getText(self):
        return self.text

    def getPaint(self):
        return self.paint

    def getWidth(self):
        return self.width

    def getHeight(self, *args):
        return self.lines[-1]["bottom"]

    def getLineCount(self):
        return len(self.lines)

    def getTopPadding(self):
        return self.pads[0]

    def getBottomPadding(self):
        return self.pads[1]

    def getAlignment(self):
        return self.alignment

    def getLineTop(self, index):
        return self.lines[int(index)]["top"] if int(index) < len(self.lines) else self.getHeight()

    def getLineBottom(self, index, *args):
        return self._line(index)["bottom"]

    def getLineBaseline(self, index):
        return self._line(index)["baseline"]

    def getLineAscent(self, index):
        return -self._line(index)["ascent"]

    def getLineDescent(self, index):
        return self._line(index)["descent"]

    def getLineStart(self, index):
        return self.lines[int(index)]["start"] if int(index) < len(self.lines) else self.lines[-1]["end"]

    def getLineEnd(self, index):
        return self._line(index)["end"]

    def getLineVisibleEnd(self, index):
        line = self._line(index)
        end = line.get("cut", line["end"])
        while end > line["start"] and str(self.text)[end - 1].isspace():
            end -= 1
        return end

    def getLineWidth(self, index):
        return self._line(index)["width"]

    getLineMax = getLineWidth

    def getLineLeft(self, index):
        return self._offset(self._line(index))

    def getLineRight(self, index):
        line = self._line(index)
        return self._offset(line) + line["width"]

    def getLineBounds(self, index, target):
        line = self._line(index)
        if target is not None:
            target.set(0, line["top"], self.width, line["bottom"])
        return line["baseline"]

    def getLineForVertical(self, value):
        return next((index for index, line in enumerate(self.lines) if value < line["bottom"]), len(self.lines) - 1)

    def getLineForOffset(self, offset):
        return next((index for index, line in enumerate(self.lines) if offset < line["end"]), len(self.lines) - 1)

    def getPrimaryHorizontal(self, offset):
        line = self._line(self.getLineForOffset(offset))
        return self._offset(line) + self._span_width(line["start"], max(line["start"], min(line["end"], int(offset))))

    getSecondaryHorizontal = getPrimaryHorizontal

    def getOffsetForHorizontal(self, index, x):
        line = self._line(index)
        x -= self._offset(line)
        best = line["start"]
        previous = 0.0
        for offset in range(line["start"] + 1, line["end"] + 1):
            width = self._span_width(line["start"], offset)
            if width - (width - previous) / 2 > x:
                break
            best, previous = offset, width
        return best

    def getEllipsisCount(self, index):
        line = self._line(index)
        return len(str(self.text)) - line["cut"] if "cut" in line else 0

    def getEllipsisStart(self, index):
        line = self._line(index)
        return line["cut"] - line["start"] if "cut" in line else 0

    def getParagraphDirection(self, *args):
        return 1

    def getSelectionPath(self, start, end, path):
        path.reset()
        for index in range(self.getLineForOffset(start), self.getLineForOffset(max(start, end - 1)) + 1):
            line = self.lines[index]
            left, right = self._offset(line) + self._span_width(line["start"], max(line["start"], start)), self._offset(line) + self._span_width(line["start"], min(line["end"], end))
            path.addRect(left, line["top"], right, line["bottom"], Path.Direction.CW)

    def isRtlCharAt(self, *args):
        return False


def _slice(text, start, end):
    if isinstance(text, str):
        return text[int(start):int(end)]
    cut = getattr(text, "subSequence", None)
    return cut(int(start), int(end)) if callable(cut) and not is_phantom(cut) else str(text)[int(start):int(end)]


class StaticLayoutBuilder(JavaObject):
    _path = "android.text.StaticLayout.Builder"
    _made = StaticLayout

    def __init__(self, text, start, end, paint, width):
        self.text = _slice(text, start, end) if start or end < len(str(text)) else text
        self.paint, self.width = paint, int(width)
        self.alignment, self.multiplier, self.extra, self.padded = Alignment.ALIGN_NORMAL, 1.0, 0.0, True
        self.lines, self.cut, self.cut_width = None, None, None

    @staticmethod
    def obtain(text, start, end, paint, width):
        return StaticLayoutBuilder(text, start, end, paint, width)

    def setText(self, text, *args):
        self.text = _slice(text, *args) if args else text
        return self

    def setPaint(self, paint):
        self.paint = paint
        return self

    def setWidth(self, width):
        self.width = int(width)
        return self

    def setAlignment(self, value):
        self.alignment = value
        return self

    def setLineSpacing(self, extra, multiplier):
        self.extra, self.multiplier = float(extra), float(multiplier)
        return self

    def setIncludePad(self, value):
        self.padded = bool(value)
        return self

    def setMaxLines(self, value):
        self.lines = int(value) if int(value) < 2147483647 else None
        return self

    def setEllipsize(self, value):
        self.cut = value
        return self

    def setEllipsizedWidth(self, value):
        self.cut_width = int(value)
        return self

    def _kept(self, *args):
        return self

    setBreakStrategy = _kept
    setHyphenationFrequency = _kept
    setJustificationMode = _kept
    setTextDirection = _kept
    setIndents = _kept
    setUseLineSpacingFromFallbacks = _kept

    def build(self):
        return StaticLayout._made(self)


StaticLayout.Builder = StaticLayoutBuilder


class DynamicLayout(StaticLayout):
    _path = "android.text.DynamicLayout"


class BoringLayout(StaticLayout):
    _path = "android.text.BoringLayout"

    @staticmethod
    def isBoring(*args):
        return None


def ellipsize(text, paint, room, where=None):
    value = str(text)
    if not isinstance(paint, Paint) or Layout._advance(text, paint) <= float(room):
        return text
    dots = "\u2026"
    limit = float(room) - paint._length(dots)
    if limit <= 0:
        return ""
    name = str(where or "END")
    if name == "START":
        return dots + value[len(value) - paint.breakText(value, False, limit, None):]
    if name == "MIDDLE":
        first = paint.breakText(value, True, limit / 2, None)
        last = paint.breakText(value, False, limit - paint._length(value[:first]), None)
        return value[:first] + dots + value[len(value) - last:]
    cut = _slice(text, 0, paint.breakText(value, True, limit, None))
    return cut + dots if isinstance(cut, str) else cut.append(dots)


for _class in (Color, ColorUtils, Point, PointF, Insets, Rect, RectF, Matrix, Path, PathMeasure, ColorFilter, PorterDuff, PorterDuffColorFilter, BlendModeColorFilter, ColorMatrix, ColorMatrixColorFilter, LightingColorFilter, Shader, LinearGradient, RadialGradient, SweepGradient, BitmapShader, ComposeShader, Xfermode, PorterDuffXfermode, MaskFilter, BlurMaskFilter, PathEffect, DashPathEffect, CornerPathEffect, DiscretePathEffect, ComposePathEffect, SumPathEffect, Typeface, TypefaceBuilder, Paint, TextPaint, Bitmap, BitmapOptions, BitmapFactory, BitmapRegionDecoder, ImageDecoder, Canvas, Recorder, Picture, RenderEffect, PixelFormat, ImageFormat, Outline, Region, Layout, StaticLayout, StaticLayoutBuilder, DynamicLayout, BoringLayout):
    register({_class._path: _class})

register({"android.graphics.BlendMode": BlendMode, "androidx.core.graphics.Insets": Insets, "androidx.core.graphics.BlendModeColorFilterCompat": BlendModeColorFilter})
ImageDecoder.OnHeaderDecodedListener = provide("android.graphics.ImageDecoder.OnHeaderDecodedListener")
