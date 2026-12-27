"""A tiny RGBA canvas and PNG writer (standard library only)."""
import math
import struct
import zlib


class Canvas:
    def __init__(self, width, height):
        self.w, self.h = width, height
        self.px = [(0, 0, 0, 0)] * (width * height)

    def get(self, x, y):
        return self.px[y * self.w + x] if 0 <= x < self.w and 0 <= y < self.h else (0, 0, 0, 0)

    def put(self, x, y, c):
        if not (0 <= x < self.w and 0 <= y < self.h) or c[3] == 0:
            return
        if c[3] == 255:
            self.px[y * self.w + x] = tuple(c)
            return
        d = self.px[y * self.w + x]
        a, da = c[3] / 255, d[3] / 255
        out = a + da * (1 - a)
        self.px[y * self.w + x] = tuple(round((c[i] * a + d[i] * da * (1 - a)) / out) for i in range(3)) + (round(out * 255),)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0), int(y1)):
            for x in range(int(x0), int(x1)):
                self.put(x, y, c)

    def ellipse(self, cx, cy, rx, ry, c):
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
                if ((x + .5 - cx) / max(rx, .1)) ** 2 + ((y + .5 - cy) / max(ry, .1)) ** 2 <= 1:
                    self.put(x, y, c)

    def poly(self, points, c):
        ys = [p[1] for p in points]
        for y in range(math.floor(min(ys)), math.ceil(max(ys)) + 1):
            mid, xs = y + .5, []
            for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
                if (ay <= mid < by) or (by <= mid < ay):
                    xs.append(ax + (mid - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for a, b in zip(xs[::2], xs[1::2]):
                for x in range(round(a), round(b)):
                    self.put(x, y, c)

    def outline(self, c=(20, 20, 24, 255)):
        edge = [(x, y) for y in range(self.h) for x in range(self.w) if self.get(x, y)[3] == 0
                and any(self.get(x + dx, y + dy)[3] > 200 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        for x, y in edge:
            self.px[y * self.w + x] = c

    def paste(self, other, ox, oy):
        for y in range(other.h):
            for x in range(other.w):
                self.put(ox + x, oy + y, other.get(x, y))

    def png(self):
        raw = b"".join(b"\x00" + bytes(v for p in self.px[y * self.w:(y + 1) * self.w] for v in p)
                       for y in range(self.h))
        chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
