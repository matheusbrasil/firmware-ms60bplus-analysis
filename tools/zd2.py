"""Parse .ZD2 effect files (layout per thammer/stomphacks docs/zd2-format.md, checked here against real files).
   zd2.py FILE...        summary per file
   zd2.py -x FILE OUTDIR extract sections (DATA -> .elf)"""
import struct, sys, os, zlib


def parse(b):
    assert b[:4] == b'ZDLF', 'no ZDLF'
    hlen, csum, target = struct.unpack_from('<III', b, 4)
    h = b[8:8 + hlen]
    info = dict(hlen=hlen, csum=csum, target=target)
    p = 8 + hlen
    secs = []
    while p + 8 <= len(b):
        tag = b[p:p + 4]
        if not tag.isalnum(): break
        ln = struct.unpack_from('<I', b, p + 4)[0]
        secs.append((tag.decode(), p + 8, ln)); p += 8 + ln
    info['secs'] = secs; info['trailer'] = b[p:]
    return info


if __name__ == '__main__':
    if sys.argv[1] == '-x':
        b = open(sys.argv[2], 'rb').read(); i = parse(b); os.makedirs(sys.argv[3], exist_ok=True)
        for t, o, l in i['secs']:
            open(os.path.join(sys.argv[3], t + ('.elf' if t == 'DATA' else '.bin')), 'wb').write(b[o:o + l])
        open(os.path.join(sys.argv[3], 'HEADER.bin'), 'wb').write(b[:8 + i['hlen']])
        sys.exit()
    for f in sys.argv[1:]:
        b = open(f, 'rb').read(); i = parse(b)
        h = b[8:8 + i['hlen']]
        crcs = {'z(12:-16)': zlib.crc32(b[12:-16]), 'z(12:)': zlib.crc32(b[12:]), 'z0(12:-16)': zlib.crc32(b[12:-16], 0) ^ 0}
        match = [k for k, v in crcs.items() if v == i['csum'] or v ^ 0xFFFFFFFF == i['csum']]
        print(os.path.basename(f), len(b), 'hlen=%d csum=%08x %s target=%08x' % (i['hlen'], i['csum'], match, i['target']),
              ' '.join('%s:%d' % (t, l) for t, o, l in i['secs']), 'trailer=%d' % len(i['trailer']))
