"""Rough static cycle count for straight-line C674x code from a dis6x listing.
   cyc.py DIS LO HI   -> execute packets, NOP stall cycles, estimate (no cache/memory stalls)
   cyc.py DIS loops   -> list backward branches (loop bodies)"""
import re, sys

def lines(path):
    out = []
    for l in open(path, encoding='latin1'):
        m = re.match(r'^([0-9a-f]{8})\s+[0-9a-f]+\s+(\|\|)?\s*(.*)$', l.rstrip())
        if m and '.fphead' not in m[3]:
            out.append((int(m[1], 16), bool(m[2]), m[3]))
    return out

def count(path, lo, hi):
    eps = nops = ins = 0
    for a, par, txt in lines(path):
        if not (lo <= a < hi): continue
        ins += 1
        if not par: eps += 1
        m = re.search(r'\bNOP\s+(\d+)', txt)
        if m and not par: nops += int(m[1]) - 1
        m = re.search(r'BNOP\.\S+\s+\S+,\s*(\d+)', txt)
        if m: nops += int(m[1])
    return ins, eps, nops

def loops(path):
    for a, par, txt in lines(path):
        m = re.search(r'\bB(?:NOP)?\.S\d\s+(?:\$C\$\w+\s+\(PC[^=]*=\s*0x([0-9a-f]+)\)|0x([0-9a-f]+))', txt)
        if m:
            t = int(m[1] or m[2], 16)
            if t < a: print('%06x -> %06x  %s' % (a, t, txt[:70]))

if __name__ == '__main__':
    if sys.argv[2] == 'loops': loops(sys.argv[1])
    else:
        ins, eps, nops = count(sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16))
        print('instructions %d  execute packets %d  nop cycles %d  -> ~%d cycles' % (ins, eps, nops, eps + nops))
