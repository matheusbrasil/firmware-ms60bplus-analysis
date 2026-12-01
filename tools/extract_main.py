#!/usr/bin/env python3
"""extract_main.py - take the firmware out of YOUR copy of ZOOM's official updater (offline, read-only).

  python tools/extract_main.py "ZOOM_MS-60B Plus_System_v1.20_Updater.exe" [OUT_DIR=.]

Writes, in OUT_DIR (the names the rest of tools/ and REPORT.md section 12 expect):
  payload_BIN144.bin   the whole firmware container (resource BIN/144)
  main_img.bin         the MAIN section body: a TI AIS boot stream (857,036 bytes for MS-60B+ 1.20)
  info.bin             the INFO section (one 4 KB flash sector)
Also works for the MS-80IR+ 1.10 updater (write it to a separate folder, e.g. ms80/). Prints SHA-256 of each file
so you can compare with REPORT.md / notes. Never touches a pedal. Python 3.8+, standard library only.

Container layout (REPORT.md section 2): text header, then exactly two 0x50-byte slots at +0x68 (INFO) and +0xB8
(MAIN): name[4], offset in the container, length incl. the 0x100-byte section header, flash address, flash length.
Bytes +0xE0..+0xFF are spaces; +0x100 is already the INFO section header (it starts with "ZOOMD382INFO"), so a
parser must not read slots past +0xE0. Each section header holds the body length (+0x0C), the used length (+0x10)
and a big-endian byte sum of the used body (+0xFC).
"""
import hashlib
import os
import struct
import sys

HEADER = b'D382 System Data  Copyright'


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    exe = open(sys.argv[1], 'rb').read()
    out = sys.argv[2] if len(sys.argv) == 3 else '.'
    i = exe.find(HEADER)
    if i < 0 or exe.find(HEADER, i + 1) >= 0:
        sys.exit('firmware container not found exactly once - is this a ZOOM MS Plus updater?')
    slots = {}
    for s in range(i + 0x68, i + 0xE0, 0x50):
        name = exe[s:s + 4]
        if not (name.isalpha() and name.isupper()):
            break
        slots[name.decode()] = struct.unpack_from('<IIII', exe, s + 4)
    end = i + max(fo + fl for fo, fl, _, _ in slots.values())
    files = {'payload_BIN144.bin': exe[i:end]}
    for name, (fo, fl, faddr, flen) in slots.items():
        h = i + fo
        assert exe[h:h + 12] == b'ZOOMD382' + name.encode(), 'bad %s section header' % name
        body_len, used = struct.unpack_from('<II', exe, h + 12)
        body = exe[h + 0x100:h + 0x100 + used]
        want = struct.unpack_from('>I', exe, h + 0xFC)[0]
        assert sum(body) & 0xFFFFFFFF == want, '%s byte sum mismatch' % name
        print('%s: flash 0x%06x, %d of %d bytes used, byte sum ok' % (name, faddr, used, body_len))
        if name == 'MAIN':
            files['main_img.bin'] = body
        elif name == 'INFO':
            files['info.bin'] = exe[h + 0x100:h + 0x100 + body_len]
    os.makedirs(out, exist_ok=True)
    for fn, data in files.items():
        p = os.path.join(out, fn)
        with open(p, 'wb') as f:
            f.write(data)
        print('%-20s %8d bytes  sha256 %s' % (fn, len(data), hashlib.sha256(data).hexdigest()))


if __name__ == '__main__':
    main()
