import struct, sys
f = open('pedal/flash_a.bin', 'rb').read()
main = open('main_img.bin', 'rb').read()
pay = open('payload_BIN144.bin', 'rb').read()
print('MAIN image found at flash', ['%06x' % i for i in range(0, len(f), 0x1000) if f[i:i + 64] == main[:64]])
i = f.find(main[:4096]); print('main_img first 4K at %06x, full match: %s' % (i, f[i:i + len(main)] == main))
# compare against the package's section payloads (with their 0x100 headers)
for off in range(0, len(pay) - 0x100, 0x10):
    if pay[off:off + 4] == b'AIST'[::-1] or pay[off:off + 4] == b'TIPA': pass
def used(lo, hi):
    blk = f[lo:hi]; ff = blk.count(0xFF); z = blk.count(0)
    return '%06x-%06x  %7d B  ff=%5.1f%% zero=%5.1f%%' % (lo, hi - 1, hi - lo, 100 * ff / len(blk), 100 * z / len(blk))
for lo, hi, n in [(0, 0x31000, 'bootloader'), (0x31000, 0x32000, 'update flags'), (0x32000, 0x68000, 'model data'),
                  (0x68000, 0x149000, 'MAIN'), (0x149000, 0x14A000, 'INFO'), (0x14A000, 0x19D000, 'settings A'),
                  (0x19D000, 0x1F0000, 'settings B'), (0x1F0000, 0x800000, 'filesystem')]:
    print('%-13s %s' % (n, used(lo, hi)))
# last non-FF byte in each region
for lo, hi, n in [(0, 0x31000, 'bootloader'), (0x1F0000, 0x800000, 'filesystem')]:
    j = hi - 1
    while j > lo and f[j] == 0xFF: j -= 1
    print(n, 'last non-FF byte at %06x' % j)
print('flag bytes 031FF8:', f[0x31FF8:0x32000].hex(' '))
print('bootloader head:', f[:64].hex(' '))
print('bootloader version word 030FFC:', f[0x30FFC:0x31000].hex(' '))
print('model name 067FE0:', f[0x67FE0:0x68000])
print('INFO version 149FC0:', f[0x149FC0:0x14A000])
