"""Draws LookTwice's toolbar icons as PNG files. Standard library only.

An eye on a dark rounded square, drawn with 4x supersampling.
Run: python3 tools/make_icons.py
"""
import math
import os
import struct
import zlib

BG = (30, 41, 59)
EYE = (255, 255, 255)
IRIS = (56, 189, 248)
PUPIL = (15, 23, 42)


def inside_rounded(x, y, r):
    cx = min(max(x, r), 1 - r)
    cy = min(max(y, r), 1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def color_at(x, y):
    """Colour at a point in the unit square, or None for transparent."""
    if not inside_rounded(x, y, 0.22):
        return None
    dx, dy = x - 0.5, y - 0.5
    # Almond eye shape: the overlap of two circles.
    rad = 0.42
    off = 0.27
    in_eye = dx * dx + (dy - off) ** 2 <= rad * rad and dx * dx + (dy + off) ** 2 <= rad * rad
    if not in_eye:
        return BG
    d = math.hypot(dx, dy)
    if d <= 0.075:
        return PUPIL
    if d <= 0.16:
        return IRIS
    return EYE


def render(size):
    ss = 4
    rows = []
    for py in range(size):
        row = bytearray([0])
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(ss):
                for sx in range(ss):
                    c = color_at((px + (sx + 0.5) / ss) / size, (py + (sy + 0.5) / ss) / size)
                    if c:
                        acc[0] += c[0]
                        acc[1] += c[1]
                        acc[2] += c[2]
                        acc[3] += 255
            n = ss * ss
            a = acc[3] / n
            if a:
                row += bytes([round(acc[0] * 255 / acc[3]), round(acc[1] * 255 / acc[3]), round(acc[2] * 255 / acc[3]), round(a)])
            else:
                row += b'\0\0\0\0'
        rows.append(bytes(row))
    raw = b''.join(rows)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)

    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


if __name__ == '__main__':
    out = os.path.join(os.path.dirname(__file__), '..', 'extension', 'icons')
    for s in (16, 32, 48, 128):
        with open(os.path.join(out, '%d.png' % s), 'wb') as f:
            f.write(render(s))
    print('icons written to', os.path.normpath(out))
