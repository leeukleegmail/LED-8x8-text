import neopixel


class LedMatrix:
    def __init__(self, pin, width=8, height=8, serpentine=True, flip_x=False, flip_y=False):
        self.width = width
        self.height = height
        self.count = width * height
        self.serpentine = serpentine
        self.flip_x = flip_x
        self.flip_y = flip_y
        self.np = neopixel.NeoPixel(pin, self.count)

    def _index(self, x, y):
        if self.flip_x:
            x = self.width - 1 - x
        if self.flip_y:
            y = self.height - 1 - y

        if self.serpentine and (y % 2 == 1):
            return y * self.width + (self.width - 1 - x)
        return y * self.width + x

    def clear(self):
        self.fill((0, 0, 0))

    def fill(self, color):
        for i in range(self.count):
            self.np[i] = color

    def set_pixel(self, x, y, color):
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return
        self.np[self._index(x, y)] = color

    def show(self):
        self.np.write()
