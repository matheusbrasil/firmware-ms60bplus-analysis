"""Decode MS-60B+ rhythm patterns (read-only).
Stream: byte 0 = initial delta, then repeating [event][delta]... until event 0xF0.
event = (slot + 1) << 4 | level   (slot 0..8 into the record's sample list, level 0..15)
delta = ticks to the next event, 12 ticks per quarter note.
   rhythm_decode.py            -> summary of every pattern (bars, events, instruments)
   rhythm_decode.py grid N     -> step grid of pattern N (1/16 resolution where possible)"""
import sys
sys.path.insert(0, 'tools')
from rhythm_tables import rec, count
from mem import off, d

PPQ = 12


def events(i):
    name, s, num, den, x, p = rec(i)
    o = off(p); t = d[o]; k = o + 1; ev = []; bad = []
    while True:
        e = d[k]
        if e == 0xF0: break
        slot, lvl = (e >> 4) - 1, e & 15
        if not (0 <= slot <= 8): bad.append(e)
        ev.append((t, slot, lvl))
        t += d[k + 1]; k += 2
    return ev, t, bad, k + 1 - o


def summary():
    n = count()
    for i in range(n):
        name, s, num, den, x, p = rec(i)
        ev, total, bad, size = events(i)
        bar = num * PPQ * 4 // den
        used = sorted({sl for _, sl, _ in ev})
        missing = [sl for sl in used if not s[sl]]
        print('%2d %-9s %2d/%-2d %4d ticks = %5.2f bars  %3d hits  %3d B  slots %s%s%s' % (
            i, name, num, den, total, total / bar, len(ev), size, ''.join(str(u) for u in used),
            '  BAD %s' % bad if bad else '', '  EMPTY-SLOT %s' % missing if missing else ''))


def grid(i):
    name, s, num, den, x, p = rec(i)
    ev, total, bad, size = events(i)
    step = 3 if all(t % 3 == 0 for t, _, _ in ev) else 1
    cols = total // step
    print('%s %d/%d, %d ticks, one column = %d ticks' % (name, num, den, total, step))
    for sl in range(9):
        if not any(e[1] == sl for e in ev): continue
        row = ['.'] * cols
        for t, s2, lvl in ev:
            if s2 == sl: row[t // step] = '%x' % lvl
        print('%-11s %s' % (s[sl] or '?', ''.join(row)))


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'grid': grid(int(sys.argv[2]))
    else: summary()
