"""Read-only DSP memory read via SysEx 03 (undocumented).  zmem.py ADDR_HEX LEN_HEX [ADDR LEN ...]

Request  F0 52 00 <dev> 03 <addr 5x7> <len 2x7> F7
Reply    F0 52 00 <dev> 02 <addr 5x7> <len 2x7> <7-bit packed data> [CRC 5x7] F7
Only memory ranges (SDRAM, on-chip L1D/L2 RAM) are allowed; peripheral registers are refused
because a read can have side effects (e.g. FIFO pops)."""
import sys, time, zlib; sys.path.insert(0, 'tools')
from zmidi import Zoom
from zfiles import n7, e7, unpack7

SAFE = [(0xC0000000, 0xC9000000),   # SDRAM window incl. the C8FB5000 mirror area
        (0x11800000, 0x11840000),   # L2 RAM (256 KB on the C6745)
        (0x11F00000, 0x11F08000)]   # L1D RAM


def safe(a, n):
    return any(lo <= a and a + n <= hi for lo, hi in SAFE)


def mem_read(z, addr, ln):
    if not (0 < ln <= 0x200): raise ValueError('len 1..0x200')
    if not safe(addr, ln): raise PermissionError('address %08x+%x outside RAM allowlist' % (addr, ln))
    body = [0x03] + e7(addr) + [ln & 0x7F, (ln >> 7) & 0x7F]
    with z.cv: z.q.clear()
    z._send_raw([0xF0, 0x52, 0x00, z.dev] + body + [0xF7])
    r = z.recv(3, lambda m: m[:5] == bytes([0xF0, 0x52, 0x00, z.dev, 0x02]))
    if not r: raise IOError('no reply at %08x' % addr)
    got = n7(r, 10, 2)
    payload = r[12:-1]
    d = unpack7(payload)
    if len(d) >= got + 4:  # maybe CRC appended as 5x7 after packed data
        pass
    return r, got, d


def read(z, addr, ln, tries=4):
    """Live regions can change while the pedal packs and CRCs a chunk, so a mismatch is retried."""
    out = b''
    while ln > 0:
        n = min(ln, 0x100)
        for t in range(tries):
            try:
                out += _chunk(z, addr, n); break
            except IOError:
                if t == tries - 1: raise
        addr += n; ln -= n
    return out


def _chunk(z, addr, n):
    if True:
        r, got, d = mem_read(z, addr, n)
        # data length check: packed data occupies ceil(n*8/7) bytes; CRC (5 bytes) may follow
        packed_len = n + (n + 6) // 7
        pk = r[12:12 + packed_len]
        data = unpack7(pk)[:n]
        tail = r[12 + packed_len:-1]
        if len(tail) == 5:
            crc = n7(r, 12 + packed_len, 5)
            if zlib.crc32(data) != crc and zlib.crc32(data) ^ 0xFFFFFFFF != crc:
                raise IOError('CRC mismatch at %08x' % addr)
        return data


if __name__ == '__main__':
    args = [int(x, 16) for x in sys.argv[1:]]
    z = Zoom(); z.identity()
    try:
        for a, n in zip(args[::2], args[1::2]):
            d = read(z, a, n)
            for i in range(0, len(d), 16):
                print('%08x  %s' % (a + i, d[i:i + 16].hex(' ')))
    finally:
        z.close()
