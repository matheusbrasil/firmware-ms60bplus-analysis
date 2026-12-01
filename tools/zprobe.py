import sys; sys.path.insert(0, 'tools')
from zmidi import Zoom
z = Zoom()
try:
    r = z.identity(); print('IDENTITY', r.hex(' ') if r else None, 'dev=%s' % (hex(z.dev) if z.dev else None))
    if z.dev is None: sys.exit()
    name = list(b'*.*') + [0] * 10
    r = z.cmd([0x60, 0x25, 0, 0] + name); print('FIND1', r.hex(' ') if r else None)
    n = 0
    while r and n < 400:
        r = z.cmd([0x60, 0x26, 0, 0] + name); print('FINDN', r.hex(' ') if r else None); n += 1
        if r and len(r) < 12: break
    r = z.cmd([0x60, 0x27]); print('FINDCLOSE', r.hex(' ') if r else None)
finally:
    z.close()
