"""Disassemble the updater .text once (cache) and search it."""
import sys, os, pickle, re
sys.path.insert(0, '.')
from pe import d, secs, base
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
CACHE = 'notes/.updater_text.pkl'
def load():
    if os.path.exists(CACHE): return pickle.load(open(CACHE, 'rb'))
    md = Cs(CS_ARCH_X86, CS_MODE_32); md.skipdata = True
    out = []
    for n, va, vs, rp, rs in secs:
        if n != b'.text': continue
        for i in md.disasm(d[rp:rp + rs], base + va):
            out.append((i.address, i.mnemonic, i.op_str))
    pickle.dump(out, open(CACHE, 'wb')); return out
if __name__ == '__main__':
    L = load(); A = {a: k for k, (a, _, _) in enumerate(L)}
    cmd = sys.argv[1]
    if cmd == 'grep':
        r = re.compile(sys.argv[2])
        for a, m, o in L:
            s = '%s %s' % (m, o)
            if r.search(s): print('%08x %s' % (a, s))
    elif cmd == 'win':
        a = int(sys.argv[2], 16); n = int(sys.argv[3])
        k = A.get(a)
        if k is None: k = min(range(len(L)), key=lambda j: abs(L[j][0] - a))
        for a2, m, o in L[k:k + n]: print('%08x %s %s' % (a2, m, o))
    elif cmd == 'calls':
        t = sys.argv[2]
        for a, m, o in L:
            if m == 'call' and o == t: print('%08x' % a)
