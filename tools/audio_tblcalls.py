"""Find register-indirect calls whose target register was loaded by an indexed LDW
(table lookup) shortly before.  Scans fw.lst.  audio_tblcalls.py"""
import re, bisect
L = open('fw.lst', encoding='utf-8').read().split('\n')
F = sorted(int(l.split()[1], 16) for l in L if l.startswith('FUNC '))
ins = [(int(m[1], 16), m[2]) for m in (re.match(r'^([0-9a-f]{8})\s+(.*)$', l) for l in L) if m]
for i, (a, t) in enumerate(ins):
    m = re.search(r'\bB(?:NOP)?\.S\d\s+([AB]\d+)\b', t)
    if not m or m[1] == 'B3':
        continue
    reg = m[1]
    after = ' '.join(x[1] for x in ins[i:i + 7])
    if 'ADDKPC' not in after and not re.search(r',B3\b', after):
        continue
    src = None
    for j in range(i - 1, max(0, i - 25), -1):
        tj = ins[j][1]
        if re.search(r'LDW\S*\s+\*.*,%s\b' % reg, tj):
            src = tj; break
    if src and re.search(r'\[\s*[AB]\d+\s*\]', src):
        f = F[bisect.bisect_right(F, a) - 1]
        print('%08x in %08x: call %s  <- %s' % (a, f, reg, src.strip()))
