"""Read-only: snapshot RAM ranges via SysEx 03 and diff snapshots.

zwatch.py snap NAME [ADDR LEN ...]   -> work/pedal/watch/NAME.json (default: all L1D RAM 11F00000+8000)
zwatch.py diff NEW BASE [BASE ...]   -> words equal in every BASE (stable) that differ in NEW
Baselines taken while nothing is touched mask words that change on their own (audio state, timers)."""
import sys, os, json; sys.path.insert(0, 'tools')

DIR = 'pedal/watch'
DEFAULT = [(0x11F00000, 0x8000),   # L1D RAM: settings words, slot state
           (0xC01AE000, 0x1000),   # live variables after C01AE278
           (0xC0296000, 0x6000)]   # B14 data page (near globals)


def snap(name, ranges):
    from zmidi import Zoom
    import zmem
    z = Zoom(); z.identity()
    out, bad = {}, []
    try:
        for a0, n0 in ranges:
            for a in range(a0, a0 + n0, 0x100):
                try:
                    out['%08x' % a] = zmem.read(z, a, min(0x100, a0 + n0 - a)).hex()
                except IOError:
                    bad.append('%08x' % a)  # changes faster than the pedal can CRC it (stack etc.)
        if bad: print('unstable chunks skipped:', ' '.join(bad))
    finally:
        z.close()
    os.makedirs(DIR, exist_ok=True)
    json.dump(out, open(os.path.join(DIR, name + '.json'), 'w'))
    print('saved', name, sum(n for _, n in ranges), 'bytes')


def words(path):
    d = json.load(open(os.path.join(DIR, path + '.json')))
    w = {}
    for a, h in d.items():
        b = bytes.fromhex(h); base = int(a, 16)
        for i in range(0, len(b) - 3, 4):
            w[base + i] = int.from_bytes(b[i:i + 4], 'little')
    return w


def diff(new, *bases):
    bs = [words(b) for b in bases]; n = words(new); x = bs[0]
    hits = [(a, x[a], n[a]) for a in sorted(n)
            if all(a in b and b[a] == x[a] for b in bs) and n[a] != x[a]]
    for a, o, v in hits:
        print('%08x  %08x -> %08x   (%d -> %d)' % (a, o, v, o, v))
    print(len(hits), 'stable words changed')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'snap':
        args = [int(v, 16) for v in sys.argv[3:]]
        snap(sys.argv[2], list(zip(args[::2], args[1::2])) or DEFAULT)
    elif cmd == 'diff':
        diff(*sys.argv[2:])
