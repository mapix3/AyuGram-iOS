from PIL import Image as _Image

LOAD_TRUNCATED_IMAGES = False
MAXBLOCK = 65536
SAFEBLOCK = 1024 * 1024
ImageFile = _Image.Image


class Parser:
    def __init__(self):
        self.data = bytearray()
        self.image = None

    def feed(self, data):
        self.data.extend(data)

    def close(self):
        self.image = _Image.open(bytes(self.data))
        return self.image
