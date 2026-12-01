"""Static cycle estimate for a ZD2 audio kernel (one 16-sample call).
   dsp_est.py DIS SYMS [kernel_symbol]   -> one-line estimate + flags
Model: execute packets + NOP/BNOP stall cycles; loops = trips x body (nested);
SPLOOP = trips x ii + one pipeline fill; internal CALLPs add the callee's
estimate; calls through registers (host helpers) are counted, not costed.
Forward branches are not followed: both arms of an if/else are counted."""
import re, sys, functools, os
DEBUG = bool(os.environ.get('DSP_DEBUG'))

INS = re.compile(r'^([0-9a-f]{8})\s+[0-9a-f]{4,8}\s+(\|\|)?\s*(\[\s*(!?)([AB]\d+)\s*\])?\s*([A-Z][A-Z0-9]*)(\.\S+)?\s*(.*)$')

def load(dis):
    out = []
    for l in open(dis, encoding='latin1'):
        m = INS.match(l.rstrip())
        if not m or m[6] in ('FPHEAD',) or '.fphead' in l: continue
        out.append(dict(a=int(m[1], 16), par=bool(m[2]), pneg=m[4] == '!', preg=m[5], op=m[6], unit=m[7] or '', args=m[8].strip()))
    return out

def syms(path):
    s = []
    for l in open(path, encoding='latin1'):
        p = l.split()
        if len(p) == 3 and p[1] in 'Tt' and not p[2].startswith(('$', '.')) and re.match(r'^[0-9a-f]{8}$', p[0]):
            s.append((int(p[0], 16), p[2]))
    return sorted(set(s))

def target(i):
    m = re.search(r'\(PC[^=]*=\s*0x([0-9a-f]+)\)', i['args']) or re.match(r'^0x([0-9a-f]+)', i['args'])
    return int(m[1], 16) if m else None

def ep_cycles(ins):
    """cycles of a list of instructions in address order (one pass)."""
    c = 0
    for i in ins:
        if not i['par']: c += 1
        if i['op'] == 'NOP' and not i['par']:
            m = re.match(r'(\d+)', i['args']); c += (int(m[1]) - 1) if m else 0
        if i['op'] == 'BNOP':
            m = re.search(r',\s*(\d+)\s*$', i['args']); c += int(m[1]) if m else 0
    return c

class Est:
    def __init__(self, dis, symfile):
        self.I = load(dis); self.S = syms(symfile)
        self.addrs = [i['a'] for i in self.I]
        self.byname = {n: a for a, n in self.S}

    def bounds(self, start):
        nxt = [a for a, n in self.S if a > start]
        return start, (min(nxt) if nxt else self.I[-1]['a'] + 4)

    def trips(self, body, pre, reg):
        """loop trip count for a backward branch predicated on reg."""
        if reg is None: return None, 'unpredicated'
        dec = False
        for i in reversed(body):           # what writes the predicate register inside the loop
            dst = i['args'].split(',')[-1].strip()
            if dst != reg: continue
            if i['op'] in ('SUB', 'ADD') and re.search(r'(^|,)\s*(0x1|1|-1|0xffffffff)\s*,', i['args'] + ','):
                dec = True; break
            if i['op'] == 'BDEC': dec = True; break
            if re.match(r'CMP(LT|GT)U?$', i['op']):
                k = re.findall(r'(?<![A-Za-z\d])(0x[0-9a-f]+|\d+)(?=\s*,)', i['args'])
                if k and 1 < int(k[0], 0) <= 256: return int(k[0], 0), 'cmp'
            break
        if not dec: return None, 'unknown'
        for i in reversed(pre[-120:]):     # last write to the counter before the loop
            if i['args'].split(',')[-1].strip() != reg: continue
            if i['op'] in ('MVK', 'MVKL'):
                v = int(i['args'].split(',')[0], 0)
                if 1 <= v <= 256: return v, 'mvk'
            return None, 'reg'
        return None, 'unknown'

    @functools.lru_cache(None)
    def func(self, start, depth=0):
        lo, hi = self.bounds(start)
        F = [i for i in self.I if lo <= i['a'] < hi]
        flags = set(); hostcalls = 0.0
        # SPLOOP blocks
        loops = []
        for k, i in enumerate(F):
            if i['op'].startswith('SPLOOP'):
                ii = int(re.match(r'(\d+)', i['args'])[1]) if re.match(r'(\d+)', i['args']) else 1
                end = next((j for j in range(k, len(F)) if F[j]['op'] == 'SPKERNEL'), None)
                if end is None: continue
                ilc = None
                for p in reversed(F[max(0, k - 40):k + 2]):
                    if p['op'] == 'MVC' and p['args'].endswith('ILC'):
                        src = p['args'].split(',')[0]
                        for q in reversed(F[max(0, k - 120):k]):
                            if q['args'].split(',')[-1].strip() == src:
                                if q['op'] in ('MVK', 'MVKL'):
                                    v = int(q['args'].split(',')[0], 0)
                                    if 1 <= v <= 1024: ilc = v
                                break
                        break
                if ilc is None: flags.add('sploop-trip?'); ilc = 16
                loops.append(dict(lo=F[k]['a'], hi=F[end]['a'] + 4, sp=(ii, ilc)))
        for k, i in enumerate(F):
            if i['op'] in ('B', 'BNOP', 'BDEC', 'BPOS'):
                t = target(i)
                if t is not None and lo <= t < i['a']:
                    body = [x for x in F if t <= x['a'] <= i['a']]
                    pre = [x for x in F if x['a'] < t]
                    n, how = self.trips(body, pre, i['preg'])
                    if n is None: n = 16; flags.add('trip?')
                    loops.append(dict(lo=t, hi=i['a'] + 8, n=n, how=how))
        loops.sort(key=lambda L: (L['lo'], -L['hi']))

        def cost(lo_, hi_, inner):
            ins = [x for x in F if lo_ <= x['a'] < hi_]
            kids = [L for L in inner if lo_ <= L['lo'] and L['hi'] <= hi_ and not (L['lo'] == lo_ and L['hi'] == hi_)]
            top = [L for L in kids if not any(M is not L and M['lo'] <= L['lo'] and L['hi'] <= M['hi'] for M in kids)]
            skip = lambda a: any(L['lo'] <= a < L['hi'] for L in top)
            own = [x for x in ins if not skip(x['a'])]
            c = ep_cycles(own); h = 0.0
            for x in own:
                t0 = target(x)
                tail = x['op'] in ('B', 'BNOP') and not x['preg'] and t0 is not None and not (lo <= t0 < hi)
                if x['op'] == 'CALLP' or tail or (x['op'] == 'B' and re.match(r'^[AB]\d+$', x['args'])):
                    t = t0
                    if t is not None and t != start and depth < 4:
                        cc, hh, ff = self.func(t, depth + 1); c += cc; h += hh; flags.update(ff)
                    elif re.match(r'^[AB]\d+', x['args']) and x['args'] != 'B3':
                        h += 1
            for L in top:
                body, hb = cost(L['lo'], L['hi'], kids)
                if DEBUG: print('  loop %06x-%06x %s body=%d' % (L['lo'], L['hi'], L.get('sp') or (L['n'], L['how']), body))
                if 'sp' in L:
                    ii, n = L['sp']; c += ii * n + body; h += hb * n
                else:
                    c += L['n'] * body; h += hb * L['n']
            return c, h
        c, h = cost(lo, hi, loops)
        if not loops: flags.add('no-loop')
        return c, h, frozenset(flags)

def kernel_from_relocs(ofd_text):
    """Audio fn = ABS32 relocation 4 bytes after the one that points at *_init (param record 1, word 8)."""
    rel = {}
    for m in re.finditer(r'R_C6000_ABS32[^\n]*\n\s*Offset:\s*0x([0-9a-f]+)\s+Symbol:\s*(\S+)', ofd_text):
        rel[int(m[1], 16)] = m[2]
    for off, s in rel.items():
        if re.search(r'_init$', s) and (off + 4) in rel:
            return rel[off + 4]
    return None

def pick_kernel(S):
    fx = [n for a, n in S if n.startswith('Fx_') and not re.search(r'_(init|onf|edit)$|_get_|GetString|_init\d', n)]
    return min(fx, key=len) if fx else None

if __name__ == '__main__':
    e = Est(sys.argv[1], sys.argv[2])
    k = sys.argv[3] if len(sys.argv) > 3 else None
    if k and os.path.exists(k):
        k = kernel_from_relocs(open(k, encoding='latin1').read())
    k = k or pick_kernel(e.S)
    if k is None or k not in e.byname:
        print('NOKERNEL'); sys.exit()
    c, h, f = e.func(e.byname[k])
    lo, hi = e.bounds(e.byname[k])
    size = ep_cycles([i for i in e.I if lo <= i['a'] < hi])
    nloops = sum(1 for i in e.I if lo <= i['a'] < hi and (i['op'].startswith('SPLOOP') or
                 (i['op'] in ('B', 'BNOP', 'BDEC') and (target(i) or 1 << 40) < i['a'] and target(i) >= lo)))
    print('%s cycles=%d hostcalls=%.0f static=%d loops=%d flags=%s' % (k, c, h, size, nloops, ','.join(sorted(f)) or '-'))
