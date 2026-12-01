"""Parse MS-60B+ patches (PTCF).  ptcf_parse.py FILE.ZPTC...  |  ptcf_parse.py --json FILE
Effect names/parameter maxima come from the stock .ZD2 files in pedal/files (run from work/)."""
import struct, sys, os, glob, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zd2 import parse as zd2_parse

WIDTHS = [12, 12, 12, 12, 12, 8, 8, 8, 12, 8, 8, 8, 12, 8, 8, 8, 1, 1, 1]  # params 2..20 (zoom-explorer)


def effect_catalog(folder='pedal/files'):
    """id -> {file, name, params:[(name,max,default)]} from each ZD2's ELF parameter table."""
    cat = {}
    for f in glob.glob(os.path.join(folder, '*.ZD2')):
        b = open(f, 'rb').read()
        eid = struct.unpack_from('<I', b, 0x60)[0]
        name = b[0x64:0x6f].split(b'\0')[0].decode('latin1')
        secs = {t: (o, l) for t, o, l in zd2_parse(b)['secs']}
        o, l = secs['DATA']; e = b[o:o + l]
        p = e.find(b'OnOff\x00')
        params = []
        while p >= 0 and p + 56 <= len(e):
            nm = e[p:p + 12].split(b'\0')[0]
            if not nm or not all(32 <= c < 127 for c in nm): break
            mx, df = struct.unpack_from('<iI', e, p + 12)
            params.append((nm.decode(), mx, df)); p += 56
        cat[eid] = dict(file=os.path.basename(f), name=name, params=params)
    return cat


def chunks(b, start, limit):
    p, out = start, {}
    while p + 8 <= limit:
        tag = b[p:p + 4]
        if not tag.isalnum(): break
        ln = struct.unpack_from('<I', b, p + 4)[0]
        out[tag.decode()] = b[p + 8:p + 8 + ln]; p += 8 + ln
    return out, p


def edtb_entry(e):
    v = int.from_bytes(e, 'little')
    enabled = v & 1; eid = (v >> 1) & ((1 << 29) - 1); pos = 30; vals = []
    for w in WIDTHS:
        vals.append((v >> pos) & ((1 << w) - 1)); pos += w
    return enabled, eid, vals, v >> pos


def parse(b):
    assert b[:4] == b'PTCF', 'not PTCF'
    length, version, n, target = struct.unpack_from('<IIII', b, 4)
    unk = b[0x14:0x1a]
    short = b[0x1a:0x24].decode('latin1')
    ids = [struct.unpack_from('<I', b, 0x24 + 4 * k)[0] for k in range(n)]
    ch, end = chunks(b, 0x24 + 4 * n, length)  # bytes past `length` are stale leftovers
    ed = ch.get('EDTB', b'')
    slots = [edtb_entry(ed[24 * k:24 * k + 24]) for k in range(len(ed) // 24)]
    return dict(length=length, version=version, n=n, target=target, unk=unk.hex(), short=short, ids=ids,
                chunks={k: len(v) for k, v in ch.items()}, end=end, slots=slots,
                prm2=ch.get('PRM2', b'').hex(), name=ch.get('NAME', b'').split(b'\0')[0].decode('latin1').rstrip(),
                tail_nonzero=sum(1 for c in b[end:] if c), txe1=ch.get('TXE1', b'').split(b'\0')[0].decode('latin1'))


if __name__ == '__main__':
    cat = effect_catalog()
    for f in [a for a in sys.argv[1:] if not a.startswith('--')]:
        p = parse(open(f, 'rb').read())
        if '--json' in sys.argv: print(json.dumps(p, default=str, indent=1)); continue
        print('%s  "%s"  v%d n=%d target=%08x len=%d unk=%s prm2=%s' % (os.path.basename(f), p['name'], p['version'], p['n'],
              p['target'], p['length'], p['unk'], p['prm2']))
        for k, (en, eid, vals, rest) in enumerate(p['slots']):
            c = cat.get(eid)
            if c:
                np_ = len(c['params']) - 2
                shown = ', '.join('%s=%d' % (c['params'][i + 2][0], vals[i]) for i in range(min(np_, len(vals))))
                print('   slot %d %s %08x %-10s %s' % (k, 'ON ' if en else 'off', eid, c['name'], shown))
            else:
                print('   slot %d %s %08x %s vals=%s' % (k, 'ON ' if en else 'off', eid, '(empty)' if eid == 0 else '(UNKNOWN ID)', vals[:8]))
