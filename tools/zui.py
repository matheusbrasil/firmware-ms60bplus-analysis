"""Read-only: print the UI state words (mode, pop-ups, menu) and settings f27/f30 via SysEx 03."""
import sys; sys.path.insert(0, 'tools')
from zmidi import Zoom
import zmem
MODES = {0: 'HOME', 1: 'PATCH LIST', 2: 'EFFECT BROWSER', 3: 'MENU', 4: 'TUNER'}
W = lambda b, o: int.from_bytes(b[o:o + 4], 'little')
z = Zoom(); z.identity()
try:
    m = zmem.read(z, 0xC01AE154, 12); p = zmem.read(z, 0xC0296100, 4)
    mn = zmem.read(z, 0xC0296660, 8); cur = zmem.read(z, 0xC02968D4, 4); s = zmem.read(z, 0x11F03FAC, 0x10)
finally:
    z.close()
mode = W(m, 0); mask = W(p, 0); c = W(mn, 0) - (1 << 32 if W(mn, 0) >> 31 else 0)
print('mode %d %s | last %d | base %d' % (mode, MODES.get(mode, '?'), W(m, 4), W(m, 8)))
print('pop-up mask %08x bits %s' % (mask, [i for i in range(32) if mask >> i & 1]))
print('menu cursor %d len %d current item descriptor %08x' % (c, W(mn, 4), W(cur, 0)))
print('f27 OUTPUT AMP/LINE %d  f28 %d  f29 %d  f30 LIBRARY SOUND %d' % tuple(W(s, i) for i in range(0, 16, 4)))
