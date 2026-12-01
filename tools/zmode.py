"""Read-only: which program is answering over USB? Sends only the universal MIDI identity request."""
import sys, time; sys.path.insert(0, 'tools')
from zmidi import Zoom, devices
i, o = devices(); print('IN ', i); print('OUT', o)
try:
    z = Zoom()
except RuntimeError as e:
    print('no ZOOM device:', e); sys.exit()
try:
    for n in range(3):
        r = z.identity()
        if r: print('IDENTITY', r.hex(' ')); break
        time.sleep(0.5)
    else:
        print('IDENTITY: no reply (main firmware always answers this; silence suggests the bootloader)')
    time.sleep(1.0)
    with z.cv: extra = list(z.q)
    for m in extra: print('UNSOLICITED', m.hex(' '))
finally:
    z.close()
