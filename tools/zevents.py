"""Read-only: poll the UI's last fetched event code (0xC0296844) and the current menu screen for N seconds."""
import sys, time; sys.path.insert(0, 'tools')
from zmidi import Zoom
import zmem
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 30
z = Zoom(); z.identity(); last = None; t0 = time.time()
try:
    while time.time() - t0 < secs:
        e = zmem.read(z, 0xC0296840, 8); cur = zmem.read(z, 0xC02968D4, 4); sel = zmem.read(z, 0xC0296860, 8)
        v = (e.hex(), cur.hex(), sel.hex())
        if v != last:
            print('%6.2f s  event-words %s  screen %08x  B14[272..273] %s' % (time.time() - t0, e.hex(' '),
                  int.from_bytes(cur, 'little'), sel.hex(' ')), flush=True)
            last = v
finally:
    z.close()
