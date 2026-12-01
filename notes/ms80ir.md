# MS-80IR+ packages compared with the MS-60B+ (first pass, 2026-11-28)

Packages provided by the user in ms80ir/ (firmware updater 1.10, IR Loader 1.0.0 for Windows, driver 1.0.0).
Nothing was run or installed; files were only unpacked (7-Zip) and read. Extracted pieces are in work/ms80/.
Tags: [V] read from the files, [I] inferred, [?] open.

## Firmware (ZOOM_MS-80IR Plus_System_v1.10_Updater.exe)
- Same container as the MS-60B+ [V]: "D382 System Data" at exe offset 0x1DAAF8, model mask 0x01, INFO
  (flash 149000, version "1.10", same copyright line) and MAIN (flash 068000, slot 0xE1000, used 0xD6574 = 21 KB
  more than the MS-60B+'s 0xD13CC); byte sums verify. Extracted to work/ms80/main_img.bin and info.bin.
- Separate build [V]: its model strings are only "MS-80IR Plus" and /help/ms-80irplus (the MS-60B+ build names
  MS-50G+/60B+/70CDR+). Extra strings: USB MODE, USB MONITOR, USB REC GAIN, IR-Empty and a table IR1.ZD2 ...
  IR80.ZD2 (80 user IR slots stored as effect files).
- Different clock and memory setup [V values, I meaning]: AIS PLL call 0x12000303 / 0x010501F9 (MS-60B+:
  0x1E010202 / 0x0105018C) and SDRAM call 0x0E9229D0 / 0x30080005 / 0x6F2 (MS-60B+: 0x10922A10 / 0x30090005 /
  0x78E). Read the same way as the MS-60B+ (x31 /2 = 372 MHz from 24 MHz), the MS-80IR+ runs x19 /1 = 456 MHz,
  about 23 % more DSP time [I]. So its hardware is not identical (faster grade of the DSP at least).
- USB [V]: its device profiles use VID 1686 PID 0x08C1 and 0x08C0 (MS-60B+: 07AF audio, 07A1 MIDI only), with
  the same "ZOOM MS Plus Series" / INTERNAL / S/PDIF(dummy) strings. Zoom's MS-80IR+ driver therefore matches
  08Cx, not the MS-60B+'s 07AF [I].
- Load addresses moved (code at C01A85E0 instead of C01AE2E0, entry C022E8E0), so functions must be matched by
  content, not address.

## IR Loader for MS-80IR+ (MSI)
- A JUCE 6.0.7 x64 GUI (cab file _6775DF8F..., 8.7 MB) built from Zoom's Guitar Lab code base [V strings].
- It reads WAV files itself (RIFF/WAVE/fmt parsing), keeps "IR Number" and a name, and knows the ZD2 tag
  names (TXJ1/TXE1, PRMJ/PRME) [V]. It contains no C674x ELF and no ZD2 template [V], so the IR effect code is
  not in the app: either it sends the WAV for on-pedal conversion (like the MS-60B+'s SOURCE.WAV + 64 27 path) or
  it edits an IRn.ZD2 that already exists on the pedal [?]. Its EULA restricts reverse engineering.

## Driver (MS-80IR+ Driver.exe, unpacked offline 2026-11-28, nothing installed or run)
- The InstallShield ISSetupStream overlay is only obfuscated, not encrypted [V]: 4 entries, each byte decoded as
  ~(key ^ nibble-swap(b)) with key = entry name XOR 13 35 86 07, then zlib. Contents: 1033.mst, 1041.mst,
  "ZOOM MS-80IR+ 64.msi", Application.png (work/ms80/drv/isx/). The MSI's Data1.cab holds zmms80irplusaudio.inf,
  .sys (x64 kernel driver), .cat (signed catalog), the ASIO DLLs (x64 and x86), a control panel .cpl and
  zmms80irplusaudiocp.exe (work/ms80/drv/cab/).
- Device binding [V]: the INF installs only for USB\VID_1686&PID_08C1&MI_02 (the MS-80IR+ audio interface,
  interface 2 of the composite device), one 44.1 kHz wave interface, "ZOOM MS Plus Series" as the name. The
  package is covered by zmms80irplusaudio.cat, so any edit to the INF breaks its signature, and 64-bit Windows
  then refuses it unless driver-signature enforcement is weakened (test-signing mode).
- The ASIO DLL looks for the device by the strings USB\VID_1686&PID_08C1&MI_02 and USB\VID_1686&PID_F029(&MI_00)
  (file offsets 0x72B08 / 0x72B40 in the x64 DLL) [V]. PID F029 is another Zoom ID [?].
- The kernel driver is a generic USB Audio class driver: its only vendor checks are quirk tests for VID 1686 /
  PID 00DD and VID 0499 / PID 1504 [V bytes, I purpose]; it does not test PID 08C1 itself [V: no such compare
  found near the idVendor/idProduct reads]. So the lock to the MS-80IR+ is the INF hardware ID plus the ASIO
  DLL's ID string.
- Options for an MS-60B+ with USB audio enabled (none tried): (1) Windows' own USB Audio 2.0 class driver for
  the UAC2 profile - no Zoom driver, no ASIO (WASAPI; a generic ASIO wrapper would be possible); (2) change the
  MS-60B+ audio profile's PID from 07AF to 08C1 in the firmware so the unmodified signed Zoom driver and ASIO DLL
  bind (descriptors are otherwise identical per notes/ms80_usb.md; note Zoom's licence covers the MS-80IR+);
  (3) editing the INF and the DLL - not recommended, because the kernel package then needs signature
  enforcement turned off.

## Next (static, offline)
1. MS-80IR+ IR path: how IRn.ZD2 / IR-Empty are created, how the WAV import differs from the MS-60B+ code, and
   how the IR reaches the convolution (built-in effect or ZD2 code, tap count, DSP cost).
2. MS-80IR+ USB audio: where the streaming and mix code is called from the audio loop, block/frame matching,
   buffer sizes - the reference for connecting the dormant MS-60B+ code.
