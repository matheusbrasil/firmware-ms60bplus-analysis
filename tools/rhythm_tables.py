"""Dump the MS-60B+ rhythm pattern table from the MAIN image (read-only).
   rhythm_tables.py            -> list all patterns
   rhythm_tables.py data N     -> hex of pattern N's event data"""
import sys, struct
sys.path.insert(0, 'tools')
from mem import off, d, u32

TABLE = 0xC026F194
REC = 0x7C
SLOTS = 9


def rec(i):
    o = off(TABLE + i * REC)
    b = d[o:o + REC]
    name = b[:9].split(b'\0')[0].decode('latin1')
    samples = [b[9 + 12 * k:9 + 12 * k + 12].split(b'\0')[0].decode('latin1') for k in range(SLOTS)]
    num, den, x = b[0x75], b[0x76], b[0x77]
    ptr = struct.unpack_from('<I', b, 0x78)[0]
    return name, samples, num, den, x, ptr


def count():
    n = 0
    while True:
        o = off(TABLE + n * REC)
        if o is None: break
        name = d[o:o + 9].split(b'\0')[0]
        p = struct.unpack_from('<I', d, o + 0x78)[0]
        if not name or not name.isascii() or not (0xC0000000 <= p < 0xC0300000): break
        n += 1
    return n


if __name__ == '__main__':
    n = count()
    if len(sys.argv) > 2 and sys.argv[1] == 'data':
        i = int(sys.argv[2]); name, s, num, den, x, p = rec(i)
        nxt = sorted(rec(k)[5] for k in range(n) if rec(k)[5] > p)
        end = nxt[0] if nxt else p + 0x100
        o = off(p); b = d[o:o + min(end - p, 0x400)]
        print(name, '%d/%d' % (num, den), 'data @%08x len %d' % (p, end - p))
        for k in range(0, len(b), 16): print('  %04x' % k, b[k:k + 16].hex(' '))
        sys.exit()
    print('%d patterns, table @%08x, record 0x%x bytes' % (n, TABLE, REC))
    for i in range(n):
        name, s, num, den, x, p = rec(i)
        print('%2d %-9s %2d/%-2d x=%d data=%08x  %s' % (i, name, num, den, x, p, ' '.join(t or '-' for t in s)))
