class Iterator:
    def __init__(self, im):
        self.im = im
        self.position = 0

    def __getitem__(self, ix):
        self.im.seek(ix)
        return self.im

    def __iter__(self):
        return self

    def __next__(self):
        try:
            self.im.seek(self.position)
        except EOFError:
            raise StopIteration
        self.position += 1
        return self.im


def all_frames(im, func=None):
    images = im if isinstance(im, list) else [im]
    out = []
    for image in images:
        current = image.tell()
        for frame in Iterator(image):
            out.append(func(frame) if func else frame.copy())
        image.seek(current)
    return out
