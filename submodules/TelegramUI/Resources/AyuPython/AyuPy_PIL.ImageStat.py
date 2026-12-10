class Stat:
    def __init__(self, image, mask=None):
        self._image = image
        bands = len(image.getbands()) if image.mode not in ("1", "P") else 1
        self._bands = bands
        histogram = image.histogram()
        self.h = histogram
        self.count = []
        self.sum = []
        self.sum2 = []
        self.extrema = []
        for band in range(bands):
            part = histogram[band * 256:(band + 1) * 256]
            count = sum(part)
            total = sum(i * part[i] for i in range(256))
            total2 = sum(i * i * part[i] for i in range(256))
            values = [i for i in range(256) if part[i]]
            self.count.append(count)
            self.sum.append(float(total))
            self.sum2.append(float(total2))
            self.extrema.append((values[0], values[-1]) if values else (0, 0))
        self.mean = [self.sum[i] / self.count[i] if self.count[i] else 0.0 for i in range(bands)]
        self.var = [(self.sum2[i] / self.count[i] - self.mean[i] ** 2) if self.count[i] else 0.0 for i in range(bands)]
        self.stddev = [max(0.0, v) ** 0.5 for v in self.var]
        self.rms = [(self.sum2[i] / self.count[i]) ** 0.5 if self.count[i] else 0.0 for i in range(bands)]
        self.median = []
        for band in range(bands):
            part = histogram[band * 256:(band + 1) * 256]
            half = self.count[band] / 2.0
            running = 0
            value = 0
            for i in range(256):
                running += part[i]
                if running >= half:
                    value = i
                    break
            self.median.append(value)
