"""Find code sites that build given float constants (MVK/MVKH pairs, or MVKH alone for low-zero floats).
   tuner_consts.py 440 1200 12 44100 ...   (values as floats)"""
import re, struct, sys, bisect

want = {}
for a in sys.argv[1:]:
    v = float(a); bits = struct.unpack('<I', struct.pack('<f', v))[0]; want[bits] = a

funcs = sorted(int(l.split()[1], 16) for l in open('fw.lst', encoding='utf-8') if l.startswith('FUNC '))


def owner(a):
    i = bisect.bisect_right(funcs, a) - 1
    return '%08x' % funcs[i] if i >= 0 else '?'


def scan(lines, rx_lo, rx_hi):
    lo = {}
    for l in lines:
        m = rx_lo.match(l)
        if m:
            lo[m[3]] = (int(m[2], 0) & 0xffff, int(m[1], 16)); continue
        m = rx_hi.match(l)
        if m:
            hv = int(m[2], 16)
            hi = (hv << 16) if hv <= 0xffff else (hv & 0xffff0000)   # Ghidra prints the high half only
            reg = m[3]; a = int(m[1], 16)
            v = hi | (lo[reg][0] if reg in lo and a - lo[reg][1] < 0x60 else 0)
            for cand in {v, hi}:
                if cand in want:
                    yield want[cand], a


dis = open('code.dis', encoding='latin1').read().split('\n')
r_lo = re.compile(r'^([0-9a-f]{8})\s+\S+\s+(?:\|\|\s+)?(?:\[.*?\]\s+)?MVK\.\S+\s+(0x[0-9a-f]+|-?\d+),(\w+)')
r_hi = re.compile(r'^([0-9a-f]{8})\s+\S+\s+(?:\|\|\s+)?(?:\[.*?\]\s+)?MVKH\.\S+\s+(0x[0-9a-f]+),(\w+)')
lst = open('fw.lst', encoding='utf-8').read().split('\n')
g_lo = re.compile(r'^([0-9a-f]{8})\s+(?:\[.*?\])?_?MVK\.\S+\s+(0x[0-9a-f]+|-?\d+),(\w+)')
g_hi = re.compile(r'^([0-9a-f]{8})\s+(?:\[.*?\])?_?MVKH\.\S+\s+(0x[0-9a-f]+),(\w+)')
seen = set()
for src, lines, a, b in (('dis', dis, r_lo, r_hi), ('lst', lst, g_lo, g_hi)):
    for name, addr in scan(lines, a, b):
        if (name, addr) in seen: continue
        seen.add((name, addr))
        print('%-8s @%08x in %s [%s]' % (name, addr, owner(addr), src))
