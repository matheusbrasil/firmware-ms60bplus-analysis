# MS-80IR+ 1.10 USB audio vs the dormant MS-60B+ 1.20 code (static only, 2026-11-28)

Tags: [V] read in the listing (addresses cited), [I] inferred, [?] open.
Inputs: ms80/main_img.bin. Disassembly built here (mkelf.py + dis6x, base = load - file offset):
`ms80/usb_code.dis` (C01A85E0, 0x8B020), `ms80/usb_s292.dis` (C0292CA0, audio-engine section, 0x44A0),
`ms80/usb_s29a.dis` (C029A140), `ms80/usb_s29c.dis` (C029CE00, USB stream glue). MS-80 .cinit table at C02A50F0
(21 records, RLE24). Functions matched by 8-byte n-gram votes against the MS-60B+ image, then checked by eye.
DP: MS-80 B14 = 0xC02A0FF8 (c022e8f8).

## 0. Headline
- The MS-80IR+ USB audio code is the SAME code as the dormant MS-60B+ code (same descriptors, same profile
  layout, same class callbacks, same glue/mix/convert functions), only relocated, with the IN/OUT Q31 buffers
  moved into L1D, and with three CALLPs in the per-block runner plus a getter that reads RAM. [V]
- So a working MS-60B+ interface needs: getter fix, 3 calls in c02941e0 (after c0294520, before c0294920),
  menu access. No new driver, descriptor, rate-matching or conversion code is missing. [V for presence, I for sufficiency]

## 1. Counterparts and call sites
| MS-60B+ | MS-80IR+ | Note |
|---|---|---|
| c01fc2d8 mode getter (MVK 0) | c01f2238 | [V] `MVK 0x2e68 / MVKH 0x11f0 / LDW` -> reads RAM 0x11F02E68 (USB MODE). Called by c0230b14 (= c0237b34) [V] |
| c01fc018 setter (stubbed) | c01f1f80 area (also builds 0x11F02E68) | [I] |
| c0237b34 / c0237b14 | c0230b14 / c0230af4 | [V] identical; flag !=0 -> mode 0 (audio profile) |
| c01fac98 post mode | c0202900 | [V] |
| c01faaa0 profile start | c02027c0 | [V] mode 0: PID 0x8C1, hooks B14[173]=c029ee20, B14[174]=c029eed8; mode 2: PID 0x8C0, hooks 0; mode 1: 0xFFFF (dead) |
| c01f5514 profile pick | c01ed574 | [V] compares PID halfwords at 0xC026206E / 0xC0262212 (profiles at file 0xB9AEC / 0xB9C90) |
| c01fabe8 USB task loop | c029ed78 (loop c029ed88) | [V] same event bits 2/4/8/16 on B14[39] |
| c01fb1a4 OUT-read hook | c029ee20 | [V] FIFO object 0xC01A71E8 (MS-60B+ 0xC019DEB0) |
| c01fb260 IN-write hook | c029eed8 | [V] |
| c01fb30c / c01fb2ec trampolines | c029ef88 (B14[173]) / c029ef68 (B14[174]) | [V] |
| c021e880 IN glue | c0295300 | [V] buf 0x11F00EF8 (L1D; MS-60B+ 0xC01AD258 SDRAM), 16 frames |
| c021e894 OUT glue | c0295314 | [V] buf 0x11F00F78 (MS-60B+ 0xC01AD1D8), 16 frames |
| c021e8ac loopback | c029532c | [V] unused in both |
| c021e8cc rec -> Q31 x master | c029534c | [V] master gain 0x11F0112C (MS-60B+ 0x11F0320C) |
| c021e96c host Q31 -> float | c02953f4 | [V] float buf 0xC01A75E8 (MS-60B+ 0xC01AD0D8) |
| c021e9f4 mix stage | c0295488 | [V] bus 0x11F00780, rec buf 0xC01A7668, gain block 0x11F00ED8 |
| c021eb6c gain init | c022c960 | [V] copies 6 floats 0xC0270270 -> 0x11F00ED8 (MS-60B+: 4 floats -> 0x11F03288), clears 0x11F011B4/B8; called at boot c02308d4 and resync c029710c |
| c021eba8 vector helper | c022c9c0 (-> c0231cc0) | [V] |
| c02941e0 per-block runner | c0296840 | [V] |
| c0294520 -3.8 dB trim | c0296bc0 | [V] |
| c0294920 ramped gain | c0296fc0 | [V] |
| c0293ac0 DAC output stage | c0296340 | [V] |
| c0293fc0 | c02955cc | [I] writes the TX ring (0x11F00400 + idx*128, idx 0x11F011B4 mod 5), not USB |
| c029484c / c0294800 / c0294400 | c0296eec / c0296ea0 / c0296aa0 | [V] |
| c021b520 Swi_UsbInterrupt fn | c0213ee0 | [V by match] posts message 7 via c01e1544 (= c01ea9e4) |
| menu order 0xC028AF78 | 0xC0291CE8 (RAM, .cinit) | [V] 24,9,30,14,25,17,10,18,19,6,22,28,23,4,5,16,32,31,29,33,12,7,27 (23 entries). Item 3 absent here too; new ids 31-33 [I = USB MODE / MONITOR / REC GAIN] |

Per-block runner tail, MS-80 c0296840 [V]:
```
c02969c8 c02941c0 ; c02969cc c029cba4 -> c0294ad0 | c0294360   (= MS-60B+ c0292780 | c0292004 mixer)
c02969e4 c0296bc0  trim -3.8 dB          (= c0294520, MS-60B+ c0294358)
c02969e8 c0295314  OUT glue: read host playback 16 fr
c02969ec c0295488  USB mix: record send from bus, playback mixed into bus
c02969f0 c0295300  IN glue: push record 16 fr
c02969f4 c0296fc0  ramped gain            (= c0294920, MS-60B+ c0294360)
c02969f8 c0296340  DAC output stage       (= c0293ac0, MS-60B+ c0294364)
c02969fc c02955cc / c0296a00 c0296eec / c0296a04 c0296ea0 / c0296a08 c0296aa0
```
So the USB stage runs inside the AudioProcess task (per block), after the dry/wet mixer and trim, BEFORE the
output-volume ramp and the DAC shelf stage [V order]. Correction to residue_audio_system.md 3d step 3 ("after
c0294920"): the reference puts it before c0294920. Record send is therefore independent of OUTPUT VOLUME and
of the DAC shelf; host playback goes through both [I from order].

## 2. Rate matching
- Endpoints (templates identical in both images: MS-80 .cinit 0xC029290C.., MS-60B+ 0xC028BB8C..) [V]:
  IN 0x82 `09 05 82 05` = isochronous, asynchronous; OUT 0x01 `09 05 01 05 .. 00 81` = iso async, bSynchAddress
  0x81; feedback EP 0x81 `09 05 81 11 03 00 01 04` (FS: 3-byte 10.14, bInterval 1, bRefresh 2^4 ms) and HS variant
  `04 00 04 07` (MS-80 0xC0270B34, MS-60B+ 0xC0275444). wMaxPacketSize is 0 in the template, filled at run time.
  So: device clock is master, host OUT rate is steered by explicit feedback; IN packet size follows the device.
- Device profiles (0x1A4 B) differ only in PID, word +4 (1 vs 0) and string pointers [V diff].
- Audio side: every 16-frame block the task pushes 16 frames (IN) and pulls 16 frames (OUT) through a 2-segment
  window API {ptr1,n1,ptr2,n2} (c0202c34/c0202d0c, c029ee20/c029eed8) = a ring with wrap [V]. Window ops are
  function pointers in the driver object at 0xC8FC89B8 (+0x3C acquire OUT-read, +0x40 commit, +0x44 acquire
  IN-write, +0x48 commit; via c029f2ec/c029f2b8/c029f260/c029f240), installed at run time (zero in .cinit) [V];
  their implementation, the ring addresses and sizes were NOT found [?].
- Underrun: OUT window empty -> memset 16 x ch x 4 bytes to 0 (c029eeaa-c029eec4) = silence for that block [V].
  Overrun: IN window empty -> block dropped (c029ef00 skip) [V]. No resampling or sample stuffing on the DSP side [V
  for glue/mix; I overall].
- Class config built by c0202724 [V]: word[11] = c029ee0c -> c029f140, word[12] = B14[172] (= 16, set at init
  c02026e0 and reset to 16 on a format/rate change c0202b24). c029f140 reads a halfword counter under DINT,
  combines with B14[191]/[192], keeps a per-EP last value (0xC0292AC8, flag 0xC0292C68) and returns the delta
  modulo 2^24 (SET 24 at c029f212) [V code] = the feedback measurement (samples per SOF) [I]. 16 = frames per
  audio block handed to the driver [I].

## 3. Servicing and wire format
- Data movement into/out of the controller FIFOs happens in the USB driver context (Swi_UsbInterrupt c0213ee0 ->
  message 7 -> stack), not in the audio task [I]; the exact ISO EP handler and whether DMA is used: [?].
- Format: alt-setting callback c0202af0 stores rate (FIFO word[1]) and per-direction format bytes (OUT +8..+10,
  IN +11..+13; subframe size at +10/+13) and picks copy routines [V]:
  4 bytes -> c029ec20 (memcpy of n x ch x 4, Q31 = 32-bit on the wire); IN 3 bytes -> c029ec34 (top 3 bytes);
  IN 2 bytes -> c029ec78 (top 16 bits); OUT 3 bytes -> c029ecb4; OUT 2 bytes -> c029ed00 (left-justify; the low
  byte is filled with the loop counter, harmless). Same set in the MS-60B+ [I, same callback matched].
- DSP-side conversion: c029534c clamps, converts float -> Q31 (SMPY32 with master gain) into 0x11F00EF8;
  c02953f4 converts Q31 -> float [V].

## 4. Patch plan for the MS-60B+ (not made)
1. Getter [V]: c01fc2da 0x0626 -> 0x2626 (MVK.L1 1,A4; main_img.bin offset 0x4E05E). A RAM-reading getter like
   c01f2238 needs 4 instructions; c01fc2d8 has 12 bytes -> needs a branch to a stub [I].
2. Calls [V gap]: c0294358 `CALLP c0294520` is the only slot before c0294360. Replace it by a CALLP to a new stub:
   `CALLP c0294520; CALLP c021e894; CALLP c021e9f4; CALLP c021e880; return` (about 0x20 bytes of free code space,
   location [?]). All four targets exist byte-similar.
3. Already present: profiles, descriptors, feedback EP, class callbacks c01fb1a4/c01fb260, copy routines, gain
   init and gain laws, hooks at B14[181]/[182] [V]. Buffers stay in SDRAM (0xC01AD0D8..0xC01AD2D8) unlike the
   MS-80 (L1D) [V]; acceptable [I].
4. Menu: add item 3 to 0xC028AF78 (20 entries; replace one, e.g. 27 HELP) [V table]; whether item 3's handlers
   drive c01d686c correctly: [?]. MS-80 used new items 31-33 instead [V ids].
5. Repack AIS + updater checks: unchanged open point.
- Cost [I, tools/cyc.py on the MS-80 listing, no cache stalls]: mix loops 16 x ~28 + 16 x ~38 cycles, converts
  ~2 x 400 (incl. 6 helper calls), hooks + copies ~500 -> about 2,000-2,600 cycles per block, i.e. ~2 % of the
  ~135,000 cycles per 363 us block at 372 MHz; SDRAM buffers add misses (say +10-20 %). USB-side FIFO traffic is
  ~720 B/ms both ways [I]; CPU share [?].

## Summary
| Item | MS-80IR+ | MS-60B+ status | Tag |
|---|---|---|---|
| Mode getter | c01f2238 reads 0x11F02E68 | c01fc2d8 returns 0 | V |
| Profile pick / start | c01ed574 / c02027c0 | c01f5514 / c01faaa0, identical | V |
| Glue IN / OUT | c0295300 / c0295314 | c021e880 / c021e894, no caller | V |
| Mix / gain init | c0295488 / c022c960 | c021e9f4 (no caller) / c021eb6c | V |
| Call site | c02969e8-f0, after trim c0296bc0, before c0296fc0 / c0296340 | insert after c0294358, before c0294360 | V |
| Sync mode | async ISO, feedback EP 0x81 (10.14) | same descriptors | V |
| Ring / sizes | 2-segment window API, driver ops at 0xC8FC89B8 | same API | V api, ? sizes |
| Under/overrun | silence / drop per 16-frame block | same code | V |
| Wire format | 32-bit (also 24/16 copy paths) | same | V |
| Menu | 0xC0291CE8, ids 31-33 | 0xC028AF78, item 3 missing | V |
| DSP cost | ~2 % per block | same order | I |
