"""abi_consts.py ADDR [ADDR...]: float constants (MVK/MVKH pairs and MVKH-only) built in the first 0x200 bytes at each address (fw.lst)."""
import re, struct, sys

L = [l for l in open('fw.lst', encoding='utf-8') if re.match(r'^[0-9a-f]{8}  ', l)]
for a in sys.argv[1:]:
    lo = int(a, 16); hi = lo + 0x200
    lowv = {}; out = []
    for l in L:
        ad = int(l[:8], 16)
        if not (lo <= ad < hi): continue
        m = re.search(r'MVK\.\S+\s+0x([0-9a-f]+),(\w+)', l)
        if m: lowv[m[2]] = int(m[1], 16) & 0xffff
        m = re.search(r'MVKH\.\S+\s+0x([0-9a-f]+),(\w+)', l)
        if m:
            h = int(m[1], 16)
            h = h if h > 0xffff else h << 16
            v = (h & 0xffff0000) | lowv.get(m[2], 0)
            f = struct.unpack('<f', struct.pack('<I', v))[0]
            if 1e-6 < abs(f) < 1e6: out.append('%.6g' % f)
    print(a, ' '.join(out[:12]))
