"""Read-only recording of every slot's state buffer (SysEx 03 memory reads only; nothing is written).
   gr_record.py OUT.npz-like-prefix [SECONDS]

Writes OUT.bin: repeated frames of {time f64, 6 x effect id u32, 6 x 0x2A0-byte state buffer, 6 x 0x348-byte
coefficient buffer}, for tools/gr_scan.py. State of slot s = 0x11F01400 + s*0x2A0, coefficients = 0x11F00000 +
s*0x348 (notes/effect_host_abi.md; DYN Comp keeps its gain in the coefficient buffer). A frame whose read fails
its CRC (live data changing during the read) is skipped."""
import sys, struct, time
sys.path.insert(0, 'tools')
from zmidi import Zoom
import zmem

out = sys.argv[1]
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 25
z = Zoom()
for _ in range(10):
    if z.identity() and z.dev is not None:
        break
    time.sleep(0.5)
else:
    z.close(); raise IOError('no identity reply')
n = 0
try:
    ids = [struct.unpack_from('<I', zmem.read(z, 0x11F03AF8 + s * 0x54, 8), 4)[0] for s in range(6)]
    print('slot ids:', ' '.join('%d:%08x' % (s, i) for s, i in enumerate(ids)), flush=True)
    with open(out, 'wb') as w:
        t0 = time.time()
        while time.time() - t0 < secs:
            t = time.time() - t0
            try:
                st = zmem.read(z, 0x11F01400, 6 * 0x2A0)
                co = zmem.read(z, 0x11F00000, 6 * 0x348)
            except IOError:
                continue
            w.write(struct.pack('<d6I', t, *ids) + st + co); n += 1
            if n % 10 == 0:
                print('%5.1fs %d frames' % (t, n), flush=True)
finally:
    z.close()
print('done', n, 'frames ->', out)
