from PIL import Image as _Image


class _Enhance:
    kind = ""

    def __init__(self, image):
        self.image = image

    def enhance(self, factor):
        return _Image._wrap(_Image._call("pil.enhance", self.image._ensure(), self.kind, float(factor)), self.image)


class Color(_Enhance):
    kind = "Color"


class Contrast(_Enhance):
    kind = "Contrast"


class Brightness(_Enhance):
    kind = "Brightness"


class Sharpness(_Enhance):
    kind = "Sharpness"
