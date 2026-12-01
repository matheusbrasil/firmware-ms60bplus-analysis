"""Read-only: sample the six per-slot delay regions via SysEx 03 and report activity.
zslots.py OUT.json  -> samples 0x100 bytes at 16 offsets in each region, twice, 1 s apart."""
import sys, json, time; sys.path.insert(0, 'tools')
from zmidi import Zoom
import zmem

BASE, SIZE = 0xC0378000, 0xAC440
OFFS = [i * (SIZE // 16) & ~0xFF for i in range(16)]


def snap(z):
    return {k: [zmem.read(z, BASE + k * SIZE + o, 0x100).hex() for o in OFFS] for k in range(6)}


if __name__ == '__main__':
    z = Zoom(); z.identity()
    try:
        a = snap(z); time.sleep(1.0); b = snap(z)
    finally:
        z.close()
    for k in range(6):
        nz = sum(1 for h in a[k] if h.strip('0'))
        ch = sum(1 for x, y in zip(a[k], b[k]) if x != y)
        print('slot %d region %08x: non-zero samples %2d/16, changed in 1 s %2d/16' % (k, BASE + k * SIZE, nz, ch))
    json.dump({'a': a, 'b': b, 'offs': OFFS}, open(sys.argv[1], 'w'))
