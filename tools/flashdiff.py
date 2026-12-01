"""Compare two 8 MB flash dumps region by region (no device access).
flashdiff.py BEFORE.bin AFTER.bin [--main main_img.bin]
Prints, per flash region, whether it is identical, and the changed 4 KB sectors.
With --main it also checks that MAIN in AFTER equals the given AIS image byte for byte."""
import sys

REGIONS = [(0x000000, 0x031000, 'bootloader'), (0x031000, 0x032000, 'update flags'),
           (0x032000, 0x068000, 'model data'), (0x068000, 0x149000, 'MAIN'),
           (0x149000, 0x14A000, 'INFO'), (0x14A000, 0x19D000, 'settings A'),
           (0x19D000, 0x1F0000, 'settings B'), (0x1F0000, 0x800000, 'filesystem')]


def main():
    a = open(sys.argv[1], 'rb').read(); b = open(sys.argv[2], 'rb').read()
    assert len(a) == len(b) == 0x800000, 'expected two 8 MB dumps'
    for lo, hi, name in REGIONS:
        secs = [s for s in range(lo, hi, 0x1000) if a[s:s + 0x1000] != b[s:s + 0x1000]]
        if not secs:
            print('%-13s %06x-%06x  identical' % (name, lo, hi - 1))
        else:
            shown = ' '.join('%06x' % s for s in secs[:12]) + (' ...' if len(secs) > 12 else '')
            print('%-13s %06x-%06x  %d sector(s) changed: %s' % (name, lo, hi - 1, len(secs), shown))
    if '--main' in sys.argv:
        img = open(sys.argv[sys.argv.index('--main') + 1], 'rb').read()
        print('MAIN in AFTER equals image:', b[0x68000:0x68000 + len(img)] == img)
    print('flag bytes 031FF8 after:', b[0x31FF8:0x32000].hex(' '))
    print('INFO version after:', b[0x149FC0:0x149FC8])


if __name__ == '__main__':
    main()
