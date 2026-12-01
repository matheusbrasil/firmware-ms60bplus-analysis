"""Summarise functions from a dis6x listing: constants built (MVK/MVKH pairs), direct calls,
stage-dispatch numbers, peripheral addresses.  audio_fsum.py DIS ADDR [ADDR...]  (ends at the first BNOP/B B3)"""
import re, sys
lines = open(sys.argv[1], encoding='latin1').read().split('\n')
idx = {}
for i, l in enumerate(lines):
    m = re.match(r'^([0-9a-f]{8})\s', l)
    if m: idx[int(m[1], 16)] = i
for a in sys.argv[2:]:
    a = int(a, 16); i = idx.get(a)
    if i is None: print('%08x not found' % a); continue
    lo, consts, calls, stages, n = {}, [], [], [], 0
    b2 = None
    while i < len(lines):
        l = lines[i]; i += 1
        if '.fphead' in l: continue
        n += 1
        m = re.search(r'MVK\.\S+\s+(-?0x[0-9a-f]+|-?\d+),([AB]\d+)', l)
        if m and 'MVKH' not in l:
            lo[m[2]] = int(m[1], 0) & 0xffff
            if m[2] == 'B2': b2 = int(m[1], 0)
        m = re.search(r'MVKH\.\S+\s+0x([0-9a-f]+),([AB]\d+)', l)
        if m and m[2] in lo:
            consts.append('%08x' % ((int(m[1], 16) & 0xffff0000) | lo[m[2]]))
        m = re.search(r'CALLP\.S2\s+0x([0-9a-f]+)', l)
        if m:
            if m[1] == 'c02397c0': stages.append(str(b2))
            else: calls.append(m[1])
        if re.search(r'B(NOP)?\.S2\s+B3\b', l) and n > 3: break
        if n > 900: break
    print('%08x: %d instr | consts %s | calls %s | stages %s' % (a, n, ' '.join(dict.fromkeys(consts)),
          ' '.join(dict.fromkeys(calls)), ' '.join(stages)))
