"""Read-only: poll mode and pop-up mask for N seconds, print every change."""
import sys, time; sys.path.insert(0, 'tools')
from zmidi import Zoom
import zmem
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 30
z = Zoom(); z.identity(); last = None; t0 = time.time()
try:
    while time.time() - t0 < secs:
        m = zmem.read(z, 0xC01AE154, 4); p = zmem.read(z, 0xC0296100, 4); s = zmem.read(z, 0xC0296108 + 4 * 15, 4)
        v = (int.from_bytes(m, 'little'), int.from_bytes(p, 'little'))
        if v != last:
            print('%6.2f s  mode %d  pop-up mask %08x  bits %s  timer15 %d' % (time.time() - t0, v[0], v[1],
                  [i for i in range(32) if v[1] >> i & 1], int.from_bytes(s, 'little')), flush=True)
            last = v
finally:
    z.close()
