"""Decode the MS-60B+ global settings variable (settings-store id 100, 24 bytes).
   sys_settings.py [flash.bin]
Field widths are the firmware's own table at c026E280 (34 fields, LSB-first
bitstream, unpacked by FUN_c0222c40 into 34 words at 11F03F40)."""
import sys
sys.path.insert(0, 'tools')
from ptcf_bank import entries

WIDTHS = [7, 8, 1, 1, 4, 1, 1, 1, 8, 2, 5, 4, 2, 7, 7, 7, 2, 2, 7, 2, 7, 1, 1, 7, 7, 1, 1, 1, 1, 1, 1, 5, 27, 32]


def unpack(b):
    v = int.from_bytes(b, 'little'); out = []; pos = 0
    for w in WIDTHS:
        out.append((v >> pos) & ((1 << w) - 1)); pos += w
    return out


if __name__ == '__main__':
    f = open(sys.argv[1] if len(sys.argv) > 1 else 'pedal/flash_a.bin', 'rb').read()
    copies = [e for e in entries(f, 0x19D000, 0x1F0000) if e[1] == 100]
    print('bits used', sum(WIDTHS), 'of', 24 * 8, '| copies', len(copies))
    rows = [unpack(f[e[2]:e[2] + 24]) for e in copies]
    for k in range(len(WIDTHS)):
        print('field %2d  w=%2d  word @11F03F%02X  values(oldest..newest) %s' % (k, WIDTHS[k], 0x40 + 4 * k, [r[k] for r in rows]))
