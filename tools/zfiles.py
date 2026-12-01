"""Read-only: list the pedal's filesystem and optionally download files.
   zfiles.py list            -> pedal/filelist.txt
   zfiles.py get NAME [...]  -> pedal/files/NAME
   zfiles.py getall [EXT]    -> every listed file (optionally only one extension)
   zfiles.py probe NAME      -> print raw replies for one open/read/close cycle"""
import sys, os, zlib; sys.path.insert(0, 'tools')
from zmidi import Zoom


def n7(b, o, k=5): return sum((b[o + i] & 0x7F) << (7 * i) for i in range(k))
def e7(v, k=5): return [(v >> (7 * i)) & 0x7F for i in range(k)]


def unpack7(b):
    out = bytearray()
    for i in range(0, len(b), 8):
        g = b[i:i + 8]; hi = g[0]
        for j, x in enumerate(g[1:]): out.append(x | (0x80 if hi & (0x40 >> j) else 0))
    return bytes(out)


def listing(z):
    pat = list(b'*.*') + [0] * 10
    out = []; r = z.cmd([0x60, 0x25, 0, 0] + pat)
    while r and len(r) > 30 and r[6] == 0x25:
        name = r[15:15 + 13].split(b'\0')[0].decode('latin1'); out.append((name, n7(r, 30)))
        r = z.cmd([0x60, 0x26, 0, 0] + pat)
    z.cmd([0x60, 0x27])
    return out


def read_file(z, name, size, verbose=False):
    r = z.open_read(name)
    if verbose: print('OPEN', r.hex(' ') if r else None)
    data = bytearray()
    try:
        while len(data) < size:
            want = min(0x400, size - len(data))
            r = z.cmd([0x60, 0x22] + e7(0) + e7(want), timeout=5)
            if verbose: print('READHDR', r.hex(' ') if r else None)
            if not r or r[6] != 0x22: raise IOError('bad read header %r' % (r[:16] if r else r))
            if n7(r, 11) == 0: break
            r = z.cmd([0x60, 0x05, 0x00], timeout=5)
            if verbose: print('DATA', len(r) if r else None, r[:24].hex(' ') if r else None)
            if not r or r[6] != 0x22: raise IOError('bad data reply %r' % (r[:16] if r else r))
            payload = r[11:-6]
            chunk = unpack7(payload)
            ln = n7(r, 9, 2)
            chunk = chunk[:ln]
            crc = n7(r, len(r) - 6, 5)
            if zlib.crc32(chunk) != crc and (zlib.crc32(chunk) ^ 0xFFFFFFFF) != crc:
                raise IOError('CRC mismatch at %d' % len(data))
            if ln == 0: break
            data += chunk
    finally:
        r = z.cmd([0x60, 0x21] + e7(0))
        if verbose: print('CLOSE', r.hex(' ') if r else None)
    return bytes(data)


if __name__ == '__main__':
    os.makedirs('pedal/files', exist_ok=True)
    z = Zoom(); z.identity()
    try:
        c = sys.argv[1]
        L = listing(z)
        with open('pedal/filelist.txt', 'w') as w:
            for n, s in L: w.write('%-14s %8d\n' % (n, s))
        print(len(L), 'files,', sum(s for _, s in L), 'bytes')
        sizes = dict(L)
        if c == 'probe':
            d = read_file(z, sys.argv[2], sizes[sys.argv[2]], True); print('got', len(d), d[:64])
        names = sys.argv[2:] if c == 'get' else [n for n, _ in L if len(sys.argv) < 3 or n.upper().endswith(sys.argv[2].upper())] if c == 'getall' else []
        for n in names:
            p = 'pedal/files/' + n
            if os.path.exists(p) and os.path.getsize(p) == sizes[n]: continue
            d = read_file(z, n, sizes[n])
            if len(d) != sizes[n]: print('SHORT', n, len(d), sizes[n])
            open(p, 'wb').write(d); print('ok', n, len(d))
    finally:
        z.close()
