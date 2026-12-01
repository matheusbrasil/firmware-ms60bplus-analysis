# MIDI control: MS-60B+ 1.20 vs MS-80IR+ 1.10 (static, offline, 2026-11-28)

Tags: [V] read in code/data (addresses cited; MS-80IR+ addresses are its own), [I] inferred, [?] open.
Method: MS-60B+ functions from fw_clean.c / code.dis; MS-80IR+ counterparts found by 8-byte n-gram votes on
ms80/main_img.bin and then read in ms80/code*.dis. The MS-80IR+ .cinit (table C02A50F0, RLE24) was unpacked
in scratch only, to read its RAM jump tables. Docs: MS-80IR+ manual (MIDI chart p.77, dated June 2024, v1.00);
both version-history PDFs. **No MS-60B+ manual or MIDI chart exists locally** (only the update guide and
version history), so MS-60B+ statements come from the firmware alone.

## Headline
- The MIDI receive code is the same in both builds: same byte parser, same callbacks, same channel filter.
  Each model acts on **Program Change plus Bank Select (CC0/CC32)** and on **Zoom SysEx**, nothing else.
  The one functional difference in channel messages is the patch range: <100 on the MS-60B+, <80 on the
  MS-80IR+. [V]
- There is no CC map in either model: no CC for effect on/off, parameters, tuner, tap tempo or volume.
  MIDI clock, Start/Stop, notes, pitch bend and aftertouch are parsed and then dropped. [V]
- Everything else an external device can do goes through SysEx (editor protocol), and that table is
  the same in both apart from the IR commands. [V]

## 1. Transports
| | MS-60B+ | MS-80IR+ |
|---|---|---|
| USB MIDI (class compliant, MIDIStreaming interface with 2 endpoints) | yes. Always uses the MIDI-only profile PID 07A1, because getter c01fc2d8 returns 0 -> c0237b14 -> c01fac98(2). The audio+MIDI profile 07AF is present but never selected [V] | yes. USB MODE (new in 1.10) picks AUDIO = PID 08C1 (audio + MIDI) or MIDI = PID 08C0 (MIDI only); getter c01f2238 reads RAM 0x11F02E68 [V, notes/ms80_usb.md] |
| MS descriptor templates | 0xC028BC28 (if class 01/03, 2 eps) [V] | 0xC02929A8 [V] |
| BLE MIDI | **not active**. A second parser instance (state C01811F4) is initialised by c0235178 with the CC/PC/SysEx handlers, and the editor code can route replies to it (c0235168, owner == 2, c020e880). But its input stub c02351cc has no caller and no pointer to it exists anywhere in the image or the .cinit data, so nothing ever feeds it. g_MbxId_BleMsg is only a SYS/BIOS object name [V absence; I = shared Zoom platform code] | same dead copy: init c022e218 (state C017B7F4), stub c022e26c with no caller and no pointer [V]. The manual never mentions Bluetooth [V m.txt] |
| DIN / TRS MIDI | none: no UART-fed parser instance [V code], no jack [I, same chassis] | none: the manual's connections list and spec have no MIDI jack [V m.txt] |

The MS-60B+ 1.20 fix "M-VAVE CHOCOLATE PLUS could not control" and the MS-80IR+ 1.10 USB MODE (which lists the
Chocolate Plus as tested in MIDI mode) both point at USB enumeration with simple USB-MIDI hosts. The MS-60B+ is
permanently in what the MS-80IR+ calls USB MODE = MIDI [V profile pick]. What exactly 1.20 changed is unknown,
because no MS-60B+ 1.10 image was compared [?].

## 2. Channel voice messages
Parser: MS-60B+ c021576c, MS-80IR+ c020e12c (374/380 n-grams identical). Callback slots in the state struct:
+0x2C1C + 4*(status>>4 - 8) for channel messages, +0x2C38 SysEx, +0x2C3C..+0x2C48 for F8/FA/FB/FC, and
+0x2C4C for transmit. Each callback is checked for NULL before it is called, and the init routine
(c0215730 / c020e0f0) zeroes the whole 0x2C60-byte struct first. [V]

Registered callbacks (USB instance: MS-60B+ c021dd68 -> C0186A7C.., MS-80IR+ c0216708 -> C018107C..) [V]:
| Status | MS-60B+ | MS-80IR+ | Effect |
|---|---|---|---|
| 8n / 9n Note | NULL | NULL | ignored |
| An poly AT | NULL | NULL | ignored |
| Bn CC | LAB_c021db48 (filter) -> c021cfc0 | c02164e8 -> c0215960 | only CC0 -> state+0x2C00 and CC32 -> state+0x2C04 are stored; every other CC is ignored |
| Cn PC | LAB_c021daf0 (filter) -> c021cf54 | c0216490 -> c02158f4 | recall patch (below) |
| Dn ch AT / En pitch bend | NULL | NULL | ignored |
| F0 SysEx | c021cce0 | c0215680 | Zoom dispatcher (section 4); the parser passes only F0 52 .. and F0 7E .. |
| transmit | c021dd00 | c02166a0 | 1 KB chunks via SendUSB_MIDI |

CC map (both models): 
| CC | Function | Handler |
|---|---|---|
| 0 | Bank Select MSB (latched, used by next PC) | c021cfc0 / c0215960 [V] |
| 32 | Bank Select LSB (latched) | same [V] |
| 1-31, 33-127 | none (no effect on/off, parameter, tuner, tap, EXP/volume) | [V] |

Program Change (c021cf54 / c02158f4) [V]: bank = MSB if only MSB is non-zero, otherwise MSB*128 + LSB. The
patch is program + 10*bank, and the pedal calls c01c1378(0xFF, 0, patch) / c01baab8(0xFF, 0, patch), which
queues a patch-recall UI event, if patch < 100 (MS-60B+) or < 80 (MS-80IR+, `MVK 80` at c021592e). So PC 0-99
selects patches 1-100 on the MS-60B+ and PC 0-79 selects 1-80 on the MS-80IR+ (the chart says 0-80). Bank Select
counts in tens (Zoom's bank-of-10 scheme). Bank values persist, so a stray CC0/CC32 shifts every later PC by
10*bank. The MS-80 chart marks Control Change "x", but Bank Select works [V code].

Channel filter (USB instance only; identical code in both) [V]: ch = USB MIDI CH (MS-60B+ getter c01fc310 ->
0x11F03FBC; MS-80IR+ c01f2280). It is forced to 0 while editor mode is on (c0222288 / c021b208). ch 0 = OMNI;
otherwise the message must be on MIDI channel ch (`ch - (status&15) == 1`). The menu item is "USB MIDI CH",
OMNI or 1-16, in both models [V strings; MS-60B+ menu c0232d2c]. The dead second instance has no filter.

## 3. System messages [V]
Table at C02953D4 (MS-60B+), indexed by status-F0 and bounded to 0..0x0C:
- F1 MTC, F2 SPP, F3 Song Select -> c0215ab4 (ignored); F6 Tune Request -> c0215a82 (only resets the running
  status).
- F8 Clock, FA Start, FB Continue, FC Stop -> callback slots +0x2C3C/+0x2C40/+0x2C44/+0x2C48 (word indices
  0xB0F-0xB12), which stay NULL in both models, so the messages are ignored. No tempo sync in.
- FE Active Sensing and FF Reset fall outside the bound and are ignored.

The MS-80IR+ parser is the same code (c020e12c..; handler c020e394 = F8). Its chart agrees: Clock x, Commands x,
Active Sense x, Reset x.

Transmit. The single channel-message builder is c01cff58 (MS-80IR+ c01c74f8): CC, PC or Note On on channel 1.
Its only callers [V both]:
1. SysEx 33 reply: CC0 = 0, CC32 = patch/10, PC = patch%10 (c01d08ac / c01c7e2c). Sent only on request.
2. Knob test: after SysEx 64 46 (c0233ea0 sets C02968FC), each turn of knobs 1-4 (events 0x13-0x16) sends
   Note On ch1, note 0-3, velocity = running count (c01e4cc0 -> c0233ee0 -> c01d000c; MS-80IR+ c022d020).
   Probably factory test [I].
3. Tuner mirror for the editor: while editor mode is on, every change of the tuner display (c01f1f80) sends
   CC98 = note index (C028BC94) and CC99 = needle 0-52 mapped through table C0271FA0 to 6..122, with 64 = in
   tune (c020e8a0 -> c01d0060 -> c01d0024). MS-80IR+: c0207820 -> c01c7600.

Neither model sends PC/CC on a patch change, nor clock, nor anything on footswitch use, outside those cases.
The chart's "Transmitted: x everywhere" is therefore true only for unsolicited output [V caller lists].

## 4. SysEx: command tables compared [V]
Dispatchers: MS-60B+ c021cce0 (tables C0294B8C cmd 01-12, C0294BD4 28-33, C0294C04 44-64), MS-80IR+ c0215680
(C029F770 / C029F7B8 / C029F7E8, in .cinit RAM). Same range checks. The model/device bytes msg[2..3] are not
checked by either dispatcher.
- Top level: every slot calls the counterpart of the same handler (01 03 05 07 09 12 28 2D 2E 2F 33 44 45 46 48
  50 51 52 53 55 56 57 5A 60 64). The unlisted slots go to the default in both. No command was added or
  removed.
- 60 (file API): MS-60B+ c01d5a20 (table C0294D78), MS-80IR+ c01ceaa0 (C029F95C). Same 0..0x30 bound and the
  same case layout at the same offsets.
- 64: the same dispatcher shape (subs 02-0A, 0B/0C, 0D-23, 24/25, 27-49), except that the MS-80IR+'s last
  range runs to 0x4A (`MVK 35` at c01bc4c6 vs `MVK 34` at c01c2d16). Its table is C029F660/684/6E0, the
  MS-60B+'s C0294A80/AA4/B00.
  - **New: 64 4A** `<slot 2x7>` = delete user IR slot (stub c01bc542 -> c01bab34 -> c01cf420).
  - **Extended: 64 27** = WAV -> IR import, slot 0-79 with a 20-character name (c01bb3e0). On the MS-60B+ the
    same slot calls c01c1c0c, which handles slot 0 only with a 10-character name (notes/ms80_ir.md).
  - Same slot, rewritten body (low n-gram match, consistent with 80 patches and IR entries in the effect list)
    [I]: 05 (c01bc188), 0D patch select (c01bbc10), 0E/21 remote mode (c01bb4f8), 1A/42 effect-list bitmap
    (c01bac38).
  - Everything else matches 1:1, including 0B/0C tuner, 1F, 20 parameter edit, 30 names, 32, 33, 46-49.

What an external controller can therefore do on both models, by SysEx only: select a patch (64 0D, or PC);
turn the tuner on and off (64 0B/0C); edit any parameter, including effect on/off, with 64 20 (slot, param,
value; slot 0x64 is the global target, e.g. tempo per zoom-explorer [I]); read the current patch (33); and set
editor or PC mode (50-53). The parameter numbers for on/off and tempo are taken from zoom-explorer and not
re-checked here [I].

## 5. Feature differences and what a patch could add to the MS-60B+
| MS-80IR+ feature | MS-60B+ state | Patch size (rough) |
|---|---|---|
| USB MODE menu (AUDIO composite 08C1 / MIDI-only 08C0) | Present but unconnected: profile 07AF and the stream code are there, the getter is stubbed to 0, and the menu item is missing (notes/ms80_usb.md). For MIDI control nothing is missing, since the 60B+ is fixed in the MIDI-only mode | getter + 3 calls + menu entry: tens of bytes [I] |
| SysEx 64 4A IR delete, 64 27 multi-slot IR import | Absent; it depends on the built-in IR effect, which is itself absent (notes/ms80_ir.md) | large (whole IR feature); the 64 4A stub alone is about 0x40 B [I] |
| PC range 0-79 | n/a (the 60B+ already has 0-99) | - |

Neither model has the following. Each would be new code on the MS-60B+ (code-cave work) [I]:
| Feature | Hook point | Size |
|---|---|---|
| CC map (e.g. CC -> footswitch / memory up-down key events via c0291c80, tuner via c01c1378(FF,1,..), effect on/off or parameter via c01c1378(slot,param,val) as 64 20 does) | branch from c021cfc0's "other CC" exit | ~150-300 B code + map table |
| MIDI clock in -> tempo | store handlers into slots +0x2C3C/+0x2C40/+0x2C48 in c021dd68 (3 stores); handler times 24 ticks with TSCL (c0239dc0) and writes tempo (settings field 1) | ~200-400 B |
| PC/CC out on patch change | call c01cff58 (builder exists) from the patch-recall path | ~20-40 B |
| BLE MIDI | needs a radio and a driver that feeds c02351cc; no hardware evidence | not feasible by firmware alone [I] |

## Side-by-side summary
| Item | MS-60B+ 1.20 | MS-80IR+ 1.10 | Tag |
|---|---|---|---|
| USB MIDI in/out | yes, MIDI-only profile 07A1 (always) | yes; USB MODE AUDIO 08C1 (audio+MIDI) or MIDI 08C0 | V |
| BLE MIDI | code stub only, never fed | same dead stub | V |
| DIN/TRS MIDI | no | no | V/I |
| Program Change | PC 0-99 -> patch 1-100 | PC 0-79 -> patch 1-80 | V |
| Bank Select CC0/CC32 | yes, patch = PC + 10*bank | same | V |
| Other CC (on/off, params, tuner, tap, EXP) | ignored | ignored | V |
| Note / AT / pitch bend | ignored | ignored | V |
| Receive channel | USB MIDI CH: OMNI or 1-16 (OMNI forced in editor mode) | same | V |
| MIDI clock / Start / Stop / Continue | ignored (slots NULL) | ignored | V |
| MTC / SPP / Active Sensing / Reset | ignored | ignored | V |
| Unsolicited transmit | none (except tuner CC98/99 in editor mode; Note On in 64 46 test mode) | same | V |
| PC/CC/clock out on patch change | no | no | V |
| SysEx top-level / 60 tables | baseline | identical | V |
| SysEx 64 | subs up to 0x49 | adds 4A (IR delete); 27 extended to 80 IR slots | V |
