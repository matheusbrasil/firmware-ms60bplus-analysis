"""Build the updater's "D382 System Data" container (resource BIN/144) from its parts. No device access.

zpack.py selftest                       -> rebuild payload_BIN144.bin from main_img.bin + its INFO and compare
zpack.py build MAIN.ais INFO.bin OUT    -> write a container (MAIN = AIS image, INFO = 4096-byte INFO sector)

Layout (all checked against the 1.20 package by selftest):
  0x000  "D382 System Data  Copyright(c) ZOOM Corporation 2023. All rights reserved." padded with spaces, 0x5F = 0
  0x060  u32 0x11 (meaning [?], constant), u32 model mask (0x01 = MS-60B+ in this package)
  0x068  section slots, 0x50 bytes each: name[4], u32 file offset, u32 file length (header + body),
         u32 flash address, u32 flash length, zero padding; bytes 0xE0-0xFF spaces
  per section: 0x100-byte header "ZOOMD382" + name[4] + u32 body length + u32 used length, spaces,
         big-endian u32 byte sum of the first `used` body bytes at +0xFC; then the body padded with 0xFF."""
import struct, sys

TEXT = b'D382 System Data  Copyright(c) ZOOM Corporation 2023. All rights reserved.'
# name, flash address, flash/body length
SECTIONS = [(b'INFO', 0x149000, 0x1000), (b'MAIN', 0x068000, 0xE1000)]
FLASH_OK = (0x068000, 0x14A000)   # MAIN + INFO only; never bootloader, model data, settings or file system


def section(name, body_len, body, used):
    assert len(body) <= body_len, '%s too long: %d > %d' % (name, len(body), body_len)
    h = bytearray(b' ' * 0x100)
    h[0:8] = b'ZOOMD382'; h[8:12] = name
    struct.pack_into('<II', h, 12, body_len, used)
    struct.pack_into('>I', h, 0xFC, sum(body[:used]) & 0xFFFFFFFF)
    return bytes(h) + body + b'\xff' * (body_len - len(body))


def build(main_ais, info, mask=0x01, info_used=1):
    assert main_ais[:4] == bytes.fromhex('54495041'), 'MAIN is not an AIS stream (magic 41504954)'
    assert len(info) == 0x1000, 'INFO must be one 4 KB sector'
    hdr = bytearray(b'\0' * 0x100)
    hdr[0:0x5F] = TEXT.ljust(0x5F, b' ')
    struct.pack_into('<II', hdr, 0x60, 0x11, mask)
    hdr[0xE0:0x100] = b' ' * 0x20
    bodies = {b'INFO': (info, info_used), b'MAIN': (main_ais, len(main_ais))}
    out, off = [], 0x100
    for k, (name, addr, ln) in enumerate(SECTIONS):
        assert FLASH_OK[0] <= addr and addr + ln <= FLASH_OK[1], 'section outside MAIN/INFO'
        body, used = bodies[name]
        sec = section(name, ln, body, used)
        struct.pack_into('<4sIIII', hdr, 0x68 + 0x50 * k, name, off, len(sec), addr, ln)
        out.append(sec); off += len(sec)
    return bytes(hdr) + b''.join(out)


if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'selftest':
        orig = open('payload_BIN144.bin', 'rb').read()
        main = open('main_img.bin', 'rb').read()
        info = orig[0x200:0x1200]
        new = build(main, info)
        print('rebuilt %d bytes, original %d bytes, identical: %s' % (len(new), len(orig), new == orig))
        if new != orig:
            d = [i for i in range(min(len(new), len(orig))) if new[i] != orig[i]]
            print('first differences at', [hex(i) for i in d[:16]])
            sys.exit(1)
    elif c == 'exe':
        # zpack.py exe ORIG_UPDATER.exe CONTAINER.bin OUT.exe: copy the updater with the BIN/144 bytes replaced in
        # place (same size). The copy loses Zoom's Authenticode signature. Refuses a container whose slot table
        # names anything but INFO and MAIN (the updater also knows BOOT, PRST and FILE; BOOT would rewrite the
        # bootloader).
        exe = open(sys.argv[2], 'rb').read(); new = open(sys.argv[3], 'rb').read()
        orig = open('payload_BIN144.bin', 'rb').read()
        i = exe.find(orig)
        assert i > 0 and exe.find(orig, i + 1) < 0, 'original 1.20 payload not found exactly once in the exe'
        assert len(new) == len(orig), 'container size differs; in-place replacement needs the same size'
        names = [new[0x68 + 0x50 * k:0x6C + 0x50 * k] for k in range(2)]
        # only two slots: the next 0x50 bytes after slot 1 are already the INFO section header at 0x100
        assert names == [b'INFO', b'MAIN'], names
        out = exe[:i] + new + exe[i + len(new):]
        open(sys.argv[4], 'wb').write(out)
        print('payload at 0x%x replaced; output identical to original: %s' % (i, out == exe))
    elif c == 'build':
        main = open(sys.argv[2], 'rb').read(); info = open(sys.argv[3], 'rb').read()
        open(sys.argv[4], 'wb').write(build(main, info)); print('wrote', sys.argv[4])
