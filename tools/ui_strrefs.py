"""List string constants (and other data pointers) built by MVK/MVKH pairs inside given functions.
   ui_strrefs.py FUNC_ADDR [FUNC_ADDR ...]   (uses fw.lst for listing and function sizes)"""
import re, sys
sys.path.insert(0, 'tools')
from mem import cstr, off

sizes = {}
lst = []
for l in open('fw.lst', encoding='utf-8'):
    m = re.match(r'FUNC (\w+) \S+ size=(\d+)', l)
    if m: sizes[int(m[1], 16)] = int(m[2]); continue
    m = re.match(r'^([0-9a-f]{8})\s+(.*)$', l)
    if m: lst.append((int(m[1], 16), m[2]))

for fa in sys.argv[1:]:
    f = int(fa, 16); end = f + sizes.get(f, 0x200)
    lo = {}; seen = []
    for a, t in lst:
        if not (f <= a < end): continue
        m = re.search(r'_?MVK(?:L)?\.\S+ (0x[0-9a-f]+|-?\d+),(\w+)', t)
        if m and 'MVKH' not in t: lo[m[2]] = int(m[1], 0) & 0xffff; continue
        m = re.search(r'_?MVKH\.\S+ (0x[0-9a-f]+),(\w+)', t)
        if m and m[2] in lo:
            v = (int(m[1], 16) << 16 if int(m[1], 16) < 0x10000 else int(m[1], 16) & 0xffff0000) | lo[m[2]]
            if 0xc023a620 <= v < 0xc02a0000 and v not in seen:
                seen.append(v)
    out = []
    for v in seen:
        s = cstr(v) if off(v) is not None else None
        if s and 4 <= len(s) < 60 and s.isprintable(): out.append('"%s"' % s)
        else: out.append('%08x' % v)
    print('%08x: %s' % (f, ', '.join(out[:14])))
