"""Read-only live check of a compressor's own gain value (SysEx 03 memory reads only; nothing is written).
   gr_probe.py [SECONDS] [OFFSET_HEX]

For every slot it reads the effect id (0x11F03AF8 + s*0x54 + 4) and one float from the slot's state buffer
(0x11F01400 + s*0x2A0 + OFFSET, default 0x18 = the 1176 LIMITER's smoothed gain, notes/gr_meter.md), and prints
it as dB about 10 times a second. Expect 0.0 dB with no signal and negative dB while the limiter works."""
import sys, struct, time, math
sys.path.insert(0, 'tools')
from zmidi import Zoom
import zmem

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
off = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x18
z = Zoom()
for _ in range(10):   # identity sets z.dev; the port can be slow right after another session
    if z.identity() and z.dev is not None: break
    time.sleep(0.5)
else:
    z.close(); raise IOError('no identity reply')
try:
    ids = [struct.unpack_from('<I', zmem.read(z, 0x11F03AF8 + s * 0x54, 8), 4)[0] for s in range(6)]
    print('slot ids:', ' '.join('%d:%08x' % (s, i) for s, i in enumerate(ids)))
    t0 = time.time()
    while time.time() - t0 < secs:
        row = []
        for s in range(6):
            if not ids[s]:
                continue
            st = zmem.read(z, 0x11F01400 + s * 0x2A0, max(off + 4, 8))
            g = struct.unpack_from('<f', st, off)[0]
            env = struct.unpack_from('<f', st, 4)[0]          # 1176: peak envelope of the input
            db = 20 * math.log10(g) if g > 0 else float('-inf')
            edb = 20 * math.log10(env) if env > 0 else float('-inf')
            row.append('s%d gain %8.4f (%6.1f dB)  env %6.1f dB' % (s, g, db, edb))
        print('%5.1fs  ' % (time.time() - t0) + '   '.join(row), flush=True)
        time.sleep(0.1)
finally:
    z.close()
