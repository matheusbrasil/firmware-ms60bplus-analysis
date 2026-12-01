"""Fit declared dspload against estimated cycles per 16-sample call (notes/dsp_budget_table.txt)."""
import re, statistics as st
rows = []
for l in open('notes/dsp_budget_table.txt', encoding='utf-8'):
    if l.startswith(('#', 'file')): continue
    m = re.match(r'(\S+)\s+(.{11})\s+(.{10})\s+(\S+)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s+(\S+)', l)
    if not m: continue
    rows.append(dict(f=m[1], name=m[2].strip(), grp=m[3].strip(), cls=m[4], dsp=float(m[5]), cyc=int(m[6]),
                     static=int(m[7]), host=int(m[8]), loops=int(m[9]), kern=m[10], flags=m[11]))
ok = [r for r in rows if r['cyc'] > 0 and r['flags'] != 'nokernel']
clean = [r for r in ok if 'trip?' not in r['flags'] and r['host'] == 0]

def rank(v):
    s = sorted(range(len(v)), key=lambda i: v[i]); r = [0] * len(v)
    for k, i in enumerate(s): r[i] = k
    return r

def pearson(x, y):
    mx, my = st.mean(x), st.mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y)); sx = sum((a - mx) ** 2 for a in x) ** .5; sy = sum((b - my) ** 2 for b in y) ** .5
    return sxy / (sx * sy)

def report(name, R, key='cyc'):
    x = [r[key] for r in R]; y = [r['dsp'] for r in R]
    ratio = sorted(r[key] / r['dsp'] for r in R)
    q = lambda p: ratio[min(len(ratio) - 1, int(p * len(ratio)))]
    k0 = sum(a * b for a, b in zip(x, y)) / sum(a * a for a in x)          # dsp = k0*cycles through origin
    mx, my = st.mean(x), st.mean(y); b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sum((a - mx) ** 2 for a in x); a0 = my - b * mx
    print('%-28s n=%3d  pearson=%.2f spearman=%.2f  cycles/load median=%.0f IQR=%.0f..%.0f (p10 %.0f, p90 %.0f)  fit: load=%.5f*cyc  |  load=%.2f+%.5f*cyc'
          % (name, len(R), pearson(x, y), pearson(rank(x), rank(y)), st.median(ratio), q(.25), q(.75), q(.1), q(.9), k0, a0, b))
    return st.median(ratio), q(.25), q(.75)

print('effects:', len(rows), 'with kernel estimate:', len(ok), 'clean (no unknown trips, no host calls):', len(clean))
med, q1, q3 = report('all, loop-weighted cycles', ok)
report('clean, loop-weighted cycles', clean)
report('all, static code size', ok, 'static')
for cls in sorted(set(r['cls'] for r in ok)):
    sub = [r for r in ok if r['cls'] == cls]
    if len(sub) >= 3: report('class %s' % cls, sub)
BLOCK = 372e6 * 16 / 44100
print('\n270 budget at median ratio: %.0f cycles/call (IQR %.0f..%.0f); one 16-sample block at 372 MHz = %.0f cycles -> %.0f%% (IQR %.0f..%.0f%%)'
      % (270 * med, 270 * q1, 270 * q3, BLOCK, 100 * 270 * med / BLOCK, 100 * 270 * q1 / BLOCK, 100 * 270 * q3 / BLOCK))
print('\noutliers (cycles/load outside p10..p90):')
ratio = sorted(r['cyc'] / r['dsp'] for r in ok); p10 = ratio[len(ratio) // 10]; p90 = ratio[9 * len(ratio) // 10]
for r in sorted(ok, key=lambda r: r['cyc'] / r['dsp']):
    v = r['cyc'] / r['dsp']
    if v < p10 or v > p90:
        print('  %-9s %-11s load %6.2f  cycles %7d  ratio %6.0f  %s host=%d' % (r['f'], r['name'], r['dsp'], r['cyc'], v, r['flags'], r['host']))
nok = [r['f'] for r in rows if r not in ok]
print('\nno usable kernel estimate:', nok)
