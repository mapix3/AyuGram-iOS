class Filter:
    name = "Filter"


class MultibandFilter(Filter):
    pass


class BuiltinFilter(MultibandFilter):
    pass


class Kernel(BuiltinFilter):
    name = "Kernel"

    def __init__(self, size, kernel, scale=None, offset=0):
        self.size = size
        self.kernel = kernel
        self.scale = scale
        self.offset = offset


class GaussianBlur(MultibandFilter):
    name = "GaussianBlur"

    def __init__(self, radius=2):
        self.radius = radius


class BoxBlur(MultibandFilter):
    name = "BoxBlur"

    def __init__(self, radius):
        self.radius = radius


class UnsharpMask(MultibandFilter):
    name = "UnsharpMask"

    def __init__(self, radius=2, percent=150, threshold=3):
        self.radius = radius
        self.percent = percent
        self.threshold = threshold


class RankFilter(Filter):
    name = "RankFilter"

    def __init__(self, size, rank):
        self.size = size
        self.rank = rank
        self.radius = size / 2.0


class MedianFilter(RankFilter):
    name = "MedianFilter"

    def __init__(self, size=3):
        self.size = size
        self.radius = size / 2.0


class MinFilter(RankFilter):
    name = "MinFilter"

    def __init__(self, size=3):
        self.size = size
        self.radius = size / 2.0


class MaxFilter(RankFilter):
    name = "MaxFilter"

    def __init__(self, size=3):
        self.size = size
        self.radius = size / 2.0


class ModeFilter(Filter):
    name = "ModeFilter"

    def __init__(self, size=3):
        self.size = size
        self.radius = size / 2.0


def _builtin(label):
    return type(label, (BuiltinFilter,), {"name": label, "radius": 1.0})


BLUR = _builtin("BLUR")
CONTOUR = _builtin("CONTOUR")
DETAIL = _builtin("DETAIL")
EDGE_ENHANCE = _builtin("EDGE_ENHANCE")
EDGE_ENHANCE_MORE = _builtin("EDGE_ENHANCE_MORE")
EMBOSS = _builtin("EMBOSS")
FIND_EDGES = _builtin("FIND_EDGES")
SHARPEN = _builtin("SHARPEN")
SMOOTH = _builtin("SMOOTH")
SMOOTH_MORE = _builtin("SMOOTH_MORE")
