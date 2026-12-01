"""Dump per-screen key-event switch tables: ui_tables.py BASE [COUNT=19]
For each entry: event, stub address, and the CALLP targets in the stub (from fw.lst)."""
import re, sys
sys.path.insert(0, 'tools')
from mem import u32

lst = {}
for l in open('fw.lst', encoding='utf-8'):
    m = re.match(r'^([0-9a-f]{8})\s+(.*)$', l)
    if m: lst[int(m[1], 16)] = m[2]
addrs = sorted(lst)
import bisect

KEYS = ['FSW', 'MEM-', 'MEM+', 'SCR<', 'SCR>', 'KNOB1', 'KNOB2', 'KNOB3', 'KNOB4']


def ev_name(e):
    if e < 18: return '%s %s' % (KEYS[e // 2], 'up' if e & 1 else 'down')
    return 'ev%02x' % e


def stub(a, n=12):
    i = bisect.bisect_left(addrs, a); out = []
    for k in range(i, min(i + n, len(addrs))):
        t = lst[addrs[k]]
        m = re.search(r'CALLP\.\S+ (0x[0-9a-f]+)', t)
        if m: out.append('call ' + m[1][2:])
        if re.search(r'\bB(NOP)?\.S\d+ (0x[0-9a-f]+|B3)', t) and not t.startswith('['):
            m2 = re.search(r'(0x[0-9a-f]+)', t)
            out.append('-> ' + (m2[1][2:] if m2 else 'ret')); break
    return ' '.join(out)


if __name__ == '__main__':
    base = int(sys.argv[1], 16); n = int(sys.argv[2]) if len(sys.argv) > 2 else 19
    for e in range(n):
        t = u32(base + 4 * e)
        print('%-11s %08x  %s' % (ev_name(e), t, stub(t)))
