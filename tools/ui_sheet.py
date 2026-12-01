"""Contact sheet of page-major 1-bpp bitmaps: ui_sheet.py OUT.png SRC:W:H [SRC:W:H ...]"""
import sys, zlib, struct
sys.path.insert(0, 'tools')
from mem import d, off

out = sys.argv[1]
items = [(int(a, 16), int(w), int(h)) for a, w, h in (s.split(':') for s in sys.argv[2:])]
W = 340
pos = []; cx = [0, 172]; cy = [0, 0]
for s, w, h in items:
    c = 0 if (cy[0] <= cy[1] or w > 168) else 1
    if w > 168: c = 0; cy[1] = cy[0] = max(cy)
    pos.append((cx[c], cy[c])); cy[c] += h + 7
    if w > 168: cy[1] = cy[0]
H = max(cy) + 2
img = [[0] * W for _ in range(H)]
for (s, w, h), (px, py) in zip(items, pos):
    o = off(s)
    for y in range(h):
        for x in range(min(w, W - px)):
            i = o + (y // 8) * w + x
            img[py + y][px + x] = (d[i] >> (y & 7)) & 1 if i < len(d) else 0
    for x in range(0, min(w, W - px), 2):
        if py + h + 3 < H: img[py + h + 3][px + x] = 1
sc = 2
raw = b''.join(b'\x00' + bytes(0 if img[y // sc][x // sc] else 255 for x in range(W * sc)) for y in range(H * sc))
def ch(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
open(out, 'wb').write(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', W * sc, H * sc, 8, 0, 0, 0, 0))
                      + ch(b'IDAT', zlib.compress(raw)) + ch(b'IEND', b''))
for (s, w, h), p in zip(items, pos): print('%08x %dx%d at %s' % (s, w, h, p))
