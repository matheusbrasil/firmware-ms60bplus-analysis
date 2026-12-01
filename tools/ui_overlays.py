"""List overlay IDs used with the overlay API (test c020dfcc, set c020dc40/c0217044, close c020dbf0)
by scanning code.dis and fw.lst for the B4 constant loaded shortly before each call."""
import re, bisect
from collections import defaultdict

API = {'c020dfcc': 'test', 'c020dc40': 'set', 'c0217044': 'set_raw', 'c020dbf0': 'timed_close'}
funcs = sorted(int(l.split()[1], 16) for l in open('fw.lst', encoding='utf-8') if l.startswith('FUNC '))
lines = []
for l in open('fw.lst', encoding='utf-8'):
    m = re.match(r'^([0-9a-f]{8})\s+(.*)$', l)
    if m: lines.append((int(m[1], 16), m[2]))
res = defaultdict(lambda: defaultdict(set))
for i, (a, t) in enumerate(lines):
    m = re.search(r'CALLP\.\S+ 0x(c020dfcc|c020dc40|c0217044|c020dbf0)', t)
    if not m: continue
    val = None
    for j in range(i, max(0, i - 8), -1):
        mm = re.search(r'MVK\S*\s+(0x[0-9a-f]+|\d+),B4', lines[j][1])
        if mm: val = int(mm[1], 0); break
    # parallel instructions just after the call execute with it
    if val is None:
        for j in range(i + 1, min(len(lines), i + 3)):
            mm = re.search(r'MVK\S*\s+(0x[0-9a-f]+|\d+),B4', lines[j][1])
            if mm: val = int(mm[1], 0); break
    f = funcs[bisect.bisect_right(funcs, a) - 1]
    res[val][API[m[1]]].add('%08x' % f)
for k in sorted(res, key=lambda x: (x is None, x if x is not None else 0)):
    print('id %s' % (('0x%02x' % k) if k is not None else '?'),
          '; '.join('%s: %s' % (op, ' '.join(sorted(v))) for op, v in res[k].items()))
