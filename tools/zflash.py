"""Read-only raw SPI flash dump via 60 30.  zflash.py OUT.bin [start_hex] [size_hex]"""
import sys, zlib, time; sys.path.insert(0, 'tools')
from zmidi import Zoom
from zfiles import n7, e7, unpack7


def read_block(z, addr, ln):
    for attempt in range(3):
        r = z.cmd([0x60, 0x30] + e7(addr) + e7(ln), timeout=5)
        if r and r[6] == 0x30:
            got = n7(r, 9, 2); d = unpack7(r[11:-6])[:got]; crc = n7(r, len(r) - 6, 5)
            if got == ln and (zlib.crc32(d) == crc or zlib.crc32(d) ^ 0xFFFFFFFF == crc): return d
        time.sleep(0.2)
    raise IOError('read failed at %06x: %r' % (addr, r[:20] if r else r))


if __name__ == '__main__':
    out = sys.argv[1]; start = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0
    size = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x800000
    z = Zoom()
    for _ in range(10):  # the port can be slow to answer right after a previous session closed
        if z.identity() and z.dev is not None: break
        time.sleep(0.5)
    else:
        raise IOError('no identity reply')
    t = time.time()
    try:
        with open(out, 'wb') as w:
            for a in range(start, start + size, 0x1000):
                w.write(read_block(z, a, min(0x1000, start + size - a)))
                if (a & 0x3FFFF) == 0: print('%06x %.0fs' % (a, time.time() - t), flush=True)
    finally:
        z.close()
    print('done', out)
