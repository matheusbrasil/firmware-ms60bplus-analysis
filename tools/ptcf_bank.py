"""Walk the settings bank (EEPROM emulation) directory in a flash dump.
   ptcf_bank.py [flash.bin] [bank_start_hex] [bank_end_hex]  (default: pedal/flash_a.bin, bank B 19D000-1F0000)"""
import struct, sys, collections

f = open(sys.argv[1] if len(sys.argv) > 1 else 'pedal/flash_a.bin', 'rb').read()
lo = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x19D000
hi = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x1F0000


def entries(f, lo, hi):
    """Yield (offset, id, addr, w0, w3, w4, w5) per 24-byte directory entry
    [7fffffff, id, addr, bfffffff, dfffffff, status]; the first entry starts at bank+0x24."""
    p = lo + 0x24
    while p + 24 <= hi:
        w = struct.unpack_from('<6I', f, p)
        if w[0] == 0xFFFFFFFF: break           # erased: end of directory
        yield p, w[1], w[2], w[0], w[3], w[4], w[5]
        p += 24


if __name__ == '__main__':
    print('marker', f[lo:lo + 12].hex(), 'next', f[lo + 12:lo + 0x24].hex())
    E = list(entries(f, lo, hi))
    print(len(E), 'directory entries; directory ends near 0x%x' % (E[-1][0] + 24 if E else lo))
    states = collections.Counter((hex(e[3]), hex(e[4]), hex(e[5]), hex(e[6])) for e in E)
    print('state-word combinations (w0,w3,w4,status):', dict(states))
    last = {}
    for e in E: last[e[1]] = e
    per = collections.Counter(e[1] for e in E)
    print('distinct ids', len(last), sorted(last)[0], '..', sorted(last)[-1], ' most rewritten:', per.most_common(6))
    for e in E[:4] + E[-4:]:
        print('  @%06x id=%3d addr=%06x  w0=%08x w3=%08x w4=%08x status=%08x' % e)
    data = sorted(e[2] for e in last.values())
    print('newest-copy addresses span %06x..%06x' % (data[0], data[-1]))
