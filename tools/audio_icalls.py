"""List register-indirect CALLS (B reg + ADDKPC/MVK return setup) per function in fw.lst,
with any 0x11F0xxxx / C029/C028 constants the function builds.  audio_icalls.py [filter_regex]"""
import re, sys, bisect
L = open('fw.lst', encoding='utf-8').read().split('\n')
funcs = []
ins = []
for l in L:
    m = re.match(r'FUNC (\w+) ', l)
    if m: funcs.append(int(m[1], 16)); continue
    m = re.match(r'^([0-9a-f]{8})\s+(.*)$', l)
    if m: ins.append((int(m[1], 16), m[2]))
funcs.sort()
byf = {}
for i, (a, t) in enumerate(ins):
    f = funcs[bisect.bisect_right(funcs, a) - 1] if funcs and a >= funcs[0] else 0
    byf.setdefault(f, []).append(i)
flt = re.compile(sys.argv[1]) if len(sys.argv) > 1 else None
for f, idxs in sorted(byf.items()):
    calls = []
    consts = set()
    lo = {}
    for i in idxs:
        a, t = ins[i]
        m = re.search(r'\bB(?:NOP)?\.S\d\s+([AB]\d+)\b', t)
        if m and m[1] not in ('B3',):
            near = ' '.join(x[1] for x in ins[i:i + 7])
            if 'ADDKPC' in near or re.search(r'MVK\S*\s+0x[0-9a-f]+,B3|MVKL', near):
                calls.append('%08x %s' % (a, m[1]))
        m = re.search(r'MVK\S*\s+(-?0x[0-9a-f]+|-?\d+),([AB]\d+)', t)
        if m and 'MVKH' not in t: lo[m[2]] = int(m[1], 0) & 0xffff
        m = re.search(r'MVKH\S*\s+0x([0-9a-f]+),([AB]\d+)', t)
        if m and m[2] in lo:
            hv = int(m[1], 16); v = ((hv if hv <= 0xffff else hv >> 16) << 16) | lo[m[2]]
            if (v >> 20) in (0x11f, 0xc02, 0x01c, 0x01d, 0x01e, 0x01f): consts.add('%08x' % v)
    if calls:
        line = '%08x  icalls=%d  %s  consts=%s' % (f, len(calls), ' '.join(calls[:4]), ' '.join(sorted(consts)[:10]))
        if not flt or flt.search(line): print(line)
