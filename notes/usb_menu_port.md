# USB MONITOR / USB REC GAIN menu items for the MS-60B+ 1.20 (usbmenu2, prepared 2026-11-29, offline, not installed)

Goal: the MS-80IR+ 1.10 menu behaviour on the MS-60B+: two MENU entries, "USB MONITOR" (monitor balance 0-100,
0 = direct only, 100 = computer only, 50 after power-on) and "USB REC GAIN" (-15..+15 dB), each a single-value
setting screen. Base: the phase-5 image build/usbaudio/main_usb.bin (USB audio on, HELP still in the menu).
Tags: [V] read in code/data (addresses given), [I] inferred, [?] open. Nothing was run on or sent to the pedal.

## 1. Result in one paragraph
The MENU list grows from 20 to 22 entries: the stock 20 (HELP kept as the last entry) plus USB MONITOR and
USB REC GAIN right after ECO MODE, where the MS-80IR+ puts them. Both items use the firmware's own single-value
screen (the code behind OUTPUT VOLUME, USB MIDI CH, CONTRAST, BPM, BATTERY TYPE, BACKLIGHT), which is
instruction-for-instruction the same code the MS-80IR+ uses for its USB REC GAIN item. New code is 288 bytes
compiled from C with TI cl6x 8.5 and checked by disassembly; label and picture bitmaps are the MS-80IR+ ones
copied byte for byte (same format). BATTERY TYPE, ECO MODE and every other item stay. The old dormant USB AUDIO
item (id 3, used by the phase-6 build) is not reachable any more. 1,819 bytes of MAIN differ from phase 5.

## 2. MS-80IR+ 1.10 items (ms80/main_img.bin) [V]
Menu list RAM 0xC0291CE8 (cinit, 23 ids): 24,9,30,14,25,17,10,18,19,6,22,28,23,4,5,16,32,31,29,33,12,7,27.
Descriptors are .cinit RAM data (decoded with an RLE24 decoder over the MS-80 table at C02A50F0):

| id | descriptor | label 40x45 | picture 78x77 | +0x10 enter | +0x18 draw | +0x20 key | meaning (by code) |
|---|---|---|---|---|---|---|---|
| 31 | c02925f0 | c0266120 | c025f6d8 | c022cea4 | c022ceb0 | c022ce80 | USB REC GAIN |
| 32 | c02925cc | c0266030 | c025f3c8 | c0219e24 | c021a00c | c0219e00 | USB MONITOR |
| 33 | c02925a8 | c0265f40 | c025f0b8 | c022a7e2 | c022a7ec | c022a7b8 | USB MODE |

- 31 key c022ce80 = c0218734(ev, getter c022ce70 -> c01f220c (RAM 11F02E20), setter c022ce60 = c01f1f4c (store
  11F02E20) + c02221c4 (apply), min 0, max 30). Draw c022ceb0: snprintf(buf, 8, "%d dB" c0270514, value-15),
  c0218814(layer, "USB REC GAIN" c027051a, buf, 0, 1). Enter c022cea4 = c0218804.
- 32 key c0219e00 = c0218734(ev, c0219df0 -> c01f2224 (RAM 11F02E88), c0219de0 = c01f1f64 (store 11F02E88) +
  c02221f0 (apply), 0, 100). Draw c021a00c: "%d" c02707e8, title "USB MONITOR" c02707eb through a variant
  title drawer c0219e30, plus a balance bar c0219ef8 (value / 100.0, several primitives and bitmaps).
- 33 key c022a7b8 = c0218734(ev, c022a7ac -> c01f2238 (USB MODE 11F02E68), c022a7a0 -> c01cc420, 0, 1).
- MS-80 c01fa420 (counterpart of MS-60B+ c0203288 "back") adds ids 31-33 to the set of items that return to the
  MENU list (SUB 0x1f / CMPLTU 2 at c01fa45c) [V].
- Counterparts on the MS-60B+ [V by code]: c0218734/c0218804/c0218814 = c021fd74/c021fe44/c021fe54 (whole range
  c02185c0-c02188e0 vs c021fc00-c021ff20: 285 instructions identical except constants/targets);
  c01f220c/c01f1f4c = c01fc2ac/c01fbfec (field 8, 11F03F60); c01f2224/c01f1f64 = c01fc2c4/c01fc004 (11F03FC8);
  c02221c4 = c02289d0 and c02221f0 = c0228a00 (same sequence c0209de0(B14[342],-1); gain law; c02252e0);
  c0222040 = c0228840 (getter-15 dB) and c02220e4 = c02288f0 (balance law around 50).

Behaviour (both firmwares, same code) [V]: turning the knob calls the setter on every step (value applied
live, clamped min..max, c021fc00); a knob press (events 1/17, c0203580) on these items goes to c0203288, which
returns to the MENU list; the MENU/back knob also goes through c0203288. There is no separate cancel: the
manual's "press to confirm" is this return. The bottom-left hint icon is selected by the last draw argument
(1 -> icon 2, same as OUTPUT VOLUME and MS-80 USB REC GAIN).

## 3. MS-60B+ menu mechanics used [V]
- Descriptor 36 bytes {id, label 40x45 (240 B), alt (unused: c02038f8 is only called with 0/2), picture 78x77
  (780 B, 0x310 spacing), +0x10 enter, +0x14 exit, +0x18 draw, +0x1C tick, +0x20 key}. Field roles: c0203218
  (exit old +0x14, store B14[301], enter new +0x10), c02038c4 (draw +0x18 of B14[301]), c02035f8 (key +0x20),
  c02034b0 (+0x1C). Every caller checks the pointer for 0. (The 60x32 label size in notes/ui.md section 8 is
  the same byte count; the carousel table c0273f58 gives 40x45 for the label slot and 78x77 for pictures.)
- Item id -> descriptor: c0203108 (ids 0-30, table c0294F68); ids 2 (c0239840 -> c028B798, picture only) and
  3 (c022e750 -> c028B7BC, old USB AUDIO) are not in the stock list; nothing calls c0203218(2) or (3) (callers:
  c01d7478 26, c0203488/c02034da 0xFFF, c0203490/c0203672/c0220ef4 1, c02034e4 9) and c028B798 / c028B7BC are
  built only at c0239844 / c022e754 (no data pointers).
- Other id tests: c02035a4 (press closes the item) returns 1 for ids 2 and 3 like 24 OUTPUT VOLUME; c01f2848
  tests id 13 (why 13/15 were not used); c01e4788 / c0203568 / c02034ec test 9; c01d7438 tests 26.
- Single-value screen OUTPUT VOLUME (id 24, descriptor c028B678): enter c0232ca2 -> c021fe44; key c0232c78 ->
  c021fd74(ev, getter c0232c6c, setter c0232c40, 0, 120); draw c0232cac: snprintf "%d" c0274e2c, c021fe54(layer,
  "OUTPUT VOLUME" c0274e2f, buf, 0, 1). USB MIDI CH (29), CONTRAST (5), BPM (25), BATTERY TYPE (23), BACKLIGHT (4),
  LIBRARY SOUND (28) use the same three functions.
- MONITOR BALANCE: 11F03FC8, getter c01fc2c4, store c01fc004 (leaf), apply c0228a00; reset to 50 by c01fc608
  from table c0273f88 {min 0, max 100, default 50, count 1} (callers c01e3b70 start-up path [I], c01fc76a,
  c022c1b0); not in the saved block. RECORDING GAIN: field 8 at 11F03F60, getter c01fc2ac, store c01fbfec (leaf),
  apply c02289d0; saved like the other fields [I: same path as every menu setting; the old wrapper c022782c
  only adds an editor notification c020ea70 that the MS-80 item does not call either].

## 4. MENU list: extended to 22 (every reference proven) [V]
- List base 0xC028AF78 is built by exactly three MVK/MVKH pairs in the whole code (scan of all MVK lows
  0xaf70-0xafcf in code.dis/code2.dis/code3.dis): c0208054/58 (drawer c0208028), c02084c4/c8 (open entry
  c02084c0), c02085b4/b8 (+4, model filter c0208590). No data word equals c028AF78..c028AFC7 (image + cinit).
- Length B14[145] = 0xC0296664: all accesses are LDW/STW *+B14[145] inside c0208028..c02086f4 (c0208044,
  c02081f8, c0208468, c0208478, c02085d4, c0208698, c02086b4); no absolute build of c0296664, no data pointer;
  the only B14 copy (c022dcc6) is the exception context save. Initial value 20 is a literal byte of the .cinit
  record for c0296508 (delimiter 0x05) at file offset 0xD0F15.
- Cursor B14[144] wraps at -1 / count-2 (c02083e8); drawing and the scrollbar divide by the count; nothing is
  indexed by list position except the list itself.
- Model filter c0208590: only when c0291b30() != 1 (MS-60B+ = 1, notes/residue_ui.md): would delete index 3 and
  set count 19. Not executed on this pedal; its base was repointed too (its hard-coded 19 left as is).
- New list (22 u32 at c0203828): 25 BPM, 14 MOVE EFFECT, 9 PATCH NAME, 30 R OUT POSITION, 17 REVERT, 10 SAVE,
  18 NEW, 19 ERASE, 24 OUTPUT VOLUME, 6 AUTO SAVE, 22 PRESELECT, 28 LIBRARY SOUND, 29 USB MIDI CH, 23 BATTERY TYPE,
  4 BACKLIGHT, 5 CONTRAST, 16 ECO, **2 USB MONITOR, 3 USB REC GAIN**, 12 FACTORY RESET, 7 VERSION, 27 HELP.
  The fallback agreed with the user (replace 23 and 16) was not needed.

## 5. Implementation (choice b: new small handlers on the existing screen code)
Porting the MS-80 handlers would add nothing: their REC GAIN code is the same template as OUTPUT VOLUME, and
the MONITOR bar drawer (c0219ef8 + c0219e30) needs several more mappings. So the MONITOR screen shows the number
only (same layout as REC GAIN); everything else matches the MS-80IR+.
Source: build/usbmenu2/usbmenu.c (+ usbdata.asm from gen_data.py, link.cmd). Commands (from build/usbmenu2):
`cl6x -mv6740 --abi=eabi -O2 --mem_model:data=far --mem_model:const=far -k -c usbmenu.c`,
`cl6x -mv6740 --abi=eabi -c usbdata.asm`, `lnk6x -o usbmenu.out -m usbmenu.map usbmenu.obj usbdata.obj link.cmd`,
then from work/ `python -I build/usbmenu2/build.py` (checks every old byte before writing). No RTS helpers, no
DP-relative data (far model), all calls absolute-linked to firmware addresses.

| new | address | content |
|---|---|---|
| set_rec | c022e620 | c01fbfec(v), tail-call c02289d0 |
| set_mon | c022e62e | c01fc004(v), tail-call c0228a00 |
| key_rec | c022e640 | tail-call c021fd74(ev, c01fc2ac, c022e620, 0, 30) |
| key_mon | c022e65c | tail-call c021fd74(ev, c01fc2c4, c022e62e, 0, 100) |
| draw_val | c022e678 | snprintf c0236a00(buf, 8, fmt, v); c021fe54(layer, title, buf, 0, 1) |
| draw_rec | c022e6c0 | draw_val(layer, "USB REC GAIN", "%d dB", c01fc2ac()-15) |
| draw_mon | c022e6f8 | draw_val(layer, "USB MONITOR", "%d" (c0274e2c), c01fc2c4()) |
| desc_mon | c02037e0 | {2, c025d868, 0, c025d250, c021fe44, 0, c022e6f8, 0, c022e65c} |
| desc_rec | c0203804 | {3, c025d958, 0, c025d55c, c021fe44, 0, c022e6c0, 0, c022e640} |
| menu_list | c0203828 | 22 ids above |
| strings | c0203880 | "USB MONITOR", "USB REC GAIN", "%d dB" |
| bitmaps | c025d250 / c025d55c / c025d868 / c025d958 | pictures mon/rec 780 B, labels mon/rec 240 B (MS-80 c025f3c8, c025f6d8, c0266030, c0266120) |

Rendered from the built image: build/usbmenu2/{pic_mon,pic_rec,lab_mon,lab_rec}_*.png - pictures read
"USB MONITOR" / "USB REC GAIN" with a jack-and-meter (rec) or jack-and-headphone (monitor) symbol; labels read
"USB MONITOR" / "USB REC GAIN" in two lines with the small symbols [V by rendering].

## 6. Free space and why it is dead [V]
- R2 c022e620-c022e73f (288 B, 9 whole fetch packets; c022e600 FP ends the live c022e5d8, c022e740 FP holds
  c022e750 which stays): old USB AUDIO code c022e620 (rec apply), c022e62e (monitor apply), c022e63a (mode
  apply), c022e64c (dB formatter), c022e688 (key), c022e6ce (enter), c022e6e4 (draw). No CALLP/B into the range
  from outside, no MVK/MVKH constant in it. Data pointers only from the rows table c028AD20-c028ADA3 (built only
  at c022e6b0/c022e6f8, inside the range), from old descriptor c028B7BC (built only at c022e754, now repointed)
  and from literal copies inside the compressed .cinit stream (c0299138/c0299144, part of section c0297600, not
  live data). After the repoint nothing reaches it.
- R4 c02037e0-c020389f (192 of 224 B used): body of the rows engine c02037cc, called only from c022e6ac (old
  key, now overwritten); c02027c0 likewise only from c022e714. No data/MVK reference. The FP c02037c0 (epilogue
  of c0203684 ending in BNOP B3,5, plus the start of c02037cc) and c02038c0 (live c02038c4) are untouched.
- R3 c025d250-c025da5f (2,064 B; 2,040 used): the item-2 TUNER picture c025d250 and the item-3 picture c025d658;
  references only from old descriptors c028B7A4 / c028B7C8 (unreachable after the repoint) and a cinit literal
  copy; bounded by the item-8 picture c025ce48 (+0x408) and c025da60 (built at c02221d8).
- The user-IR loader area C01DC6C0-C01DC71F (dead, notes/ir_path.md) was not needed and is untouched.

## 7. Exact changes (file offsets in MAIN, from build.py; base build/usbaudio/main_usb.bin)
| addr | file | old -> new | what |
|---|---|---|---|
| c0239844 / 48 | 08b5c8 / cc | MVK 0xb798 / MVKH 0xc028 -> MVK 0x37e0 / MVKH 0xc020 | id-2 routine returns desc_mon |
| c022e754 / 58 | 0804d8 / dc | MVK 0xb7bc / MVKH 0xc028 -> 0x3804 / 0xc020 | id-3 routine returns desc_rec |
| c0208054 / 58 | 059dd8 / dc | 0xaf78 / 0xc028 -> 0x3828 / 0xc020 | list base (drawer) |
| c02084c4 / c8 | 05a248 / 4c | 0xaf78 / 0xc028 -> 0x3828 / 0xc020 | list base (open entry) |
| c02085b4 / b8 | 05a338 / 3c | 0xaf7c / 0xc028 -> 0x382c / 0xc020 | list base+4 (model filter) |
| c0203292 | 055016 | 8c00 ADD.L1 A0,-4,A0 -> cc00 ADD.L1 A0,-2,A0 | back set 4..6 -> 2..6 |
| c0203294 | 055018 | 00804bd8 CMPLTU 2 -> 00808bd8 CMPLTU 4 | (same) |
| c0296664 (cinit) | 0d0f15 | 0x14 -> 0x16 | list length 20 -> 22 (literal, delimiter 0x05) |
| c022e620-c022e73f | 0803a4 | 288 B | new code |
| c02037e0-c020389e | 055564 | 191 B | descriptors, list, strings |
| c025d250-c025da47 | 0aefe0 | 2,040 B | bitmaps |
All MVK/MVKH re-encodings only change the 16-bit constant field (bits 22..7); every patched word disassembles
as intended (build/usbmenu2/code_new.dis). The compact ADD encoding was found by disassembling all 65,536
halfwords in that fetch packet: only 0xcc00 gives ADD.L1 A0,-2,A0 [V]. Decoding all 21 .cinit records of the new
image gives the same data as phase 5 except c0296664 = 22; every record ends at the same stream offset. The AIS
stream still ends with JUMP_CLOSE entry c02358e0 at 0D13C4 (end 0D13CC); image length unchanged (857,036).
Changed flash sectors vs phase 5 (and vs the installed phase-6): 0BD000 0C1000 0C2000 0E8000 0F3000 116000 117000
138000.

## 8. Files (build/usbmenu2)
usbmenu.c, usbdata.asm (gen_data.py), link.cmd, usbmenu.obj/.out/.map, cinit_rle.py, build.py, render.py, PNGs,
code_new.o / code_new.dis (whole patched code section), main_usbmenu2.bin, container.bin,
"ZOOM_MS-60B Plus_USBMENU2_TEST_Updater.exe" (made with tools/zpack.py build / exe; unsigned).
SHA-256: main_usbmenu2.bin 53c7a776...6db1eb; container.bin 19b565b2...cba719; updater 9e9615ea...1e16c2.
Predicted VERSION checksum **D6E3** (pedal/post7_a.bin with MAIN replaced; post7 itself gives 43A0, the phase-6
value), provided no effect was installed or removed since post7.

## 9. Risks
- [I] The two screens run code paths never exercised with ids 2/3, but every path is the stock single-value
  screen; the id-specific places were checked (section 3). Ids 2/3 now get "press returns to the list".
- [I] RECORDING GAIN persistence: stored in field 8 by the leaf store; saving is the firmware's normal settings
  path (same as OUTPUT VOLUME). Not tested.
- [?] The MONITOR screen has no balance bar (MS-80 has one); the value is shown as a number.
- [I] The new list lives in a code section (RAM like the rest; never written on the MS-60B+ because the model
  filter does not run). If the model check ever returned != 1 the filter would rewrite the new list and set 19.
- Fetch-packet details (protected-load bit, compact slots) come from the TI assembler/linker and were re-read by
  dis6x; the phase-5 hook (C01DC6A0) and runner patch are unchanged.

## 10. How to test on the pedal (each step needs the user's go-ahead)
1. Same setup as phase 5 (batteries out, direct USB cable, Auto Save OFF, no MIDI tool open). Run
   "ZOOM_MS-60B Plus_USBMENU2_TEST_Updater.exe" the normal way (unsigned, Windows may warn).
2. VERSION: SYSTEM 1.20, CHECKSUM D6E3 (only if no effect changed since post7). USB audio must still work.
3. MENU: scroll to the end: ... CONTRAST, ECO MODE, USB MONITOR, USB REC GAIN, FACTORY RESET, VERSION, HELP
   (22 entries; BATTERY TYPE and ECO still present; HELP back). Labels/pictures must read cleanly.
4. Open USB MONITOR: title "USB MONITOR", value 50; turn: 0..100, playback/direct balance changes live
   (0 = only bass, 100 = only computer); press: back to the MENU list. Power-cycle: 50 again.
5. Open USB REC GAIN: value "0 dB" (field 8 = 15) or the stored value; turn: -15 dB..15 dB, record level changes
   live; press: back to the list. Power-cycle: value kept.
6. Open a few stock items (OUTPUT VOLUME, BPM, HELP, VERSION) to see nothing else moved.
7. Dump and `flashdiff.py` against post7_a.bin: only the 8 MAIN sectors listed above plus routine settings records.
Way back: the phase-5 or phase-6 updater, or Zoom's original updater (normal route or ADD + MENU recovery).
