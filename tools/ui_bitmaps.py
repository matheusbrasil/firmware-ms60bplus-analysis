"""Render 1-bpp page-major UI bitmaps to PNG.
   ui_bitmaps.py scan            -> notes/ui_bitmaps/index.tsv (every draw_bitmap call with constant w/h/src)
   ui_bitmaps.py render SRC W H  -> notes/ui_bitmaps/SRC_WxH.png
   ui_bitmaps.py renderall       -> render everything in index.tsv
Bitmap format (as used by FUN_c01b0148): ceil(h/8) pages, each page W bytes, bit0 = top row of the page."""
import re, sys, os, zlib, struct, bisect
sys.path.insert(0, 'tools')
from mem import d, off

OUT = 'notes/ui_bitmaps'


def png(path, w, h, rows, scale=3):
    raw = b''
    for y in range(h * scale):
        r = rows[y // scale]
        raw += b'\x00' + bytes(0 if r[x // scale] else 255 for x in range(w * scale))
    def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w * scale, h * scale, 8, 0, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def render(src, w, h):
    o = off(src)
    if o is None: return None
    pages = (h + 7) // 8
    rows = [[(d[o + p * w + x] >> (y & 7)) & 1 if o + p * w + x < len(d) else 0 for x in range(w)]
            for y in range(h) for p in [y // 8]]
    os.makedirs(OUT, exist_ok=True)
    path = '%s/%08x_%dx%d.png' % (OUT, src, w, h)
    png(path, w, h, rows)
    return path


def scan():
    funcs = sorted(int(l.split()[1], 16) for l in open('fw.lst', encoding='utf-8') if l.startswith('FUNC '))
    lst = []
    for l in open('fw.lst', encoding='utf-8'):
        m = re.match(r'^([0-9a-f]{8})\s+(.*)$', l)
        if m: lst.append((int(m[1], 16), m[2]))
    rows = []
    for i, (a, t) in enumerate(lst):
        if 'CALLP.S2 0xc01b0298' not in t: continue
        regs = {}; hi = {}
        for j in range(max(0, i - 24), min(len(lst), i + 3)):
            tt = lst[j][1]
            m = re.search(r'MVK(?:L)?\.\S+ (0x[0-9a-f]+|-?\d+),(\w+)', tt)
            if m and 'MVKH' not in tt: regs[m[2]] = int(m[1], 0) & 0xffff
            m = re.search(r'MVKH\.\S+ (0x[0-9a-f]+),(\w+)', tt)
            if m and m[2] in regs:
                v = int(m[1], 16); regs[m[2]] = ((v << 16) if v < 0x10000 else (v & 0xffff0000)) | regs[m[2]]
        src = next((v for v in regs.values() if 0xc023a620 <= v < 0xc0290000), None)
        w = regs.get('B6'); h = regs.get('A8')
        f = funcs[bisect.bisect_right(funcs, a) - 1]
        if src and w and h and 0 < w <= 160 and 0 < h <= 128:
            rows.append((f, a, src, w, h))
    os.makedirs(OUT, exist_ok=True)
    with open(OUT + '/index.tsv', 'w') as fo:
        for r in rows: fo.write('%08x\t%08x\t%08x\t%d\t%d\n' % r)
    print(len(rows), 'bitmap draws indexed')


if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'scan': scan()
    elif c == 'render': print(render(int(sys.argv[2], 16), int(sys.argv[3]), int(sys.argv[4])))
    elif c == 'renderall':
        done = set()
        for l in open(OUT + '/index.tsv'):
            f, a, s, w, h = l.split()
            k = (s, w, h)
            if k in done: continue
            done.add(k); render(int(s, 16), int(w), int(h))
        print(len(done), 'rendered')
