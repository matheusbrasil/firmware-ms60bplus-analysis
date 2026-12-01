"""Find the SYS/BIOS static Task object table: a run of equally spaced function pointers.
   Prints candidate runs (stride, start, entries) in all data incl. unpacked .cinit."""
import struct, sys
sys.path.insert(0, 'tools')
from mem import SECS, d

funcs = set(int(l.split()[1], 16) for l in open('fw.lst', encoding='utf-8') if l.startswith('FUNC '))
ptrs = []
for a, s, o in SECS:
    if s > 0x80000: continue
    for k in range(0, s - 3, 4):
        v = struct.unpack_from('<I', d, o + k)[0]
        if v in funcs: ptrs.append((a + k, v))
pa = {a: v for a, v in ptrs}
best = []
for a, v in ptrs:
    for stride in range(8, 0x80, 4):
        run = [a]
        while run[-1] + stride in pa: run.append(run[-1] + stride)
        if len(run) >= 10 and (a - stride) not in pa:
            best.append((len(run), stride, a, [pa[x] for x in run]))
best.sort(reverse=True)
seen = set()
for n, stride, a, fs in best[:40]:
    if (a, stride) in seen: continue
    seen.add((a, stride))
    print('run %2d stride 0x%02x at %08x: %s' % (n, stride, a, ' '.join('%08x' % f for f in fs[:20])))
