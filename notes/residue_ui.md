# UI residue: open UI questions from REPORT.md section 10 (firmware 1.20, static)

Tags: [V] read in code/data (addresses cited), [I] inferred, [?] unknown. Nothing was sent to the pedal.
Patch-edit buffer base used below: 0xC0295878 (PRM2 words at +0x39C..+0x41C). B14 = 0xC0296420.

## 7. RAM addresses for live (read-only) watching  [answered first: most important]

| What | Address | Type / encoding | Evidence |
|---|---|---|---|
| current UI mode | 0xC01AE154 | u32, 0 HOME, 1 patch list, 2 effect browser, 3 MENU, 4 TUNER | [V] only writers: c021f3f8 (STW + enter routine via table c02956C0), raw setter c021f3e4 (no callers), UI init c021f458 (memset 12 B, then mode 0); getter c0291d80 is an LDW (word, not byte) |
| mode whose leave-processing last ran | 0xC01AE158 | u32, same encoding; equals 0xC01AE154 when idle | [V] c021f2f4 (run after each event, called from c01e4764/c01e4ce8): if 158 != 154 it runs the exit routine of mode [158] (table c02956D4: 0 c01ef338, 1 c02017cc, 2 c01e657c, 3 c0203418, 4 c021b1b8), then copies 154 -> 158. MENU enter c0203478 receives it as "previous mode" |
| return ("base") mode | 0xC01AE15C | u32, only 0 or 1 | [V] c021f240 stores the new mode here only if it is in the list {1, 0} at c0275768; c021f504 (return-to-previous, e.g. tuner/menu exit) = c01d6b50(*0xC01AE15C) via getter c021f4c8 |
| overlay / pop-up mask (layer 0) | 0xC0296100 | u32, bit n = overlay id n shown | [V] getter c02172ac (only layer 0 exists: layer != 0 returns 0); show c02170cc ORs the bit, clear c0217044 ANDNs it |
| pop-up timers | 0xC0296108 + 4*id | u32 ms remaining; 0x7FFFFFFF = until cleared | [V] c02170cc stores the duration; PopUpTimeCounter c0216ec0 counts down (64 ms) and clears the bit at 0 |
| pop-up "changed" word | 0xC0296104 | set to -1 on every show/clear | [V] c02170cc / c0217044 |
| per-id word 2 | 0xC0296184 + 4*id | value written by c0217158 | [V store; ? meaning] |
| "any pop-up visible" test | - | (mask & 0x7E3FFFFF) != 0; bits 22-24 and 31 do not count | [V] c020dfcc(-1) returns 1 when NO counted pop-up is visible |
| current MENU screen | 0xC02968D4 (B14[301]) | u32 pointer to a 36-byte item descriptor; item id = first word; 0 = none | [V] c0203218 (switch item: old+0x14 exit, new+0x10 enter), c02030e0 returns *ptr or 0xFFF |
| MENU list cursor | 0xC0296660 (B14[144]) | s32, range -1 .. count-2; selected list index = value+1; selected item id = u32 at 0xC028AF78 + 4*(value+1) | [V] c02083e8 (step, wrap), c02084c0 (enter selected = LDW *A4[1] after ADDAW base 0xC028AF78), reset to 0 by c0208744 on MENU enter |
| MENU list length | 0xC0296664 (B14[145]) | u32, 20 on MS-60B+ (19 on the other models) | [V] c0208590 |
| last fetched UI event | 0xC0296844 (B14[265]); raw mailbox word 0xC01AE2B8 | u32 event code | [V] c021422c |
| knob k encoder state | 0xC0296338+4k (6-bit history), 0xC0296348+4k (current AB), 0xC0296358+4k (previous AB) | u32 | [V] c0294400 (STW/LDW) |

Check against the live diff from the coordinator (MENU opened, knob 4 turned to OUTPUT VOLUME):
- 0xC01AE154 0->3 and 0xC01AE158 0->3: current mode = MENU, leave-processing done (both equal). Previous base mode
  stays in 0xC01AE15C (0, HOME), which is why it did not change [V].
- 0xC02968D4 = 0xC028B3F0: that is item 1's descriptor. Item 1 is the MENU list itself (the carousel), not a hidden
  setting: MENU enter c0203478 does c0203218(0xFFF) then c0203218(1) [V]. It stays the current screen while you scroll;
  it changes to the setting's descriptor only when an entry is opened.
- 0xC0296660 = 7: selected entry = index 8 of the list at 0xC028AF78 = item 24 OUTPUT VOLUME [V]. So the cursor is
  "selected index - 1": it is reset to 0 on MENU enter, i.e. entry 1 (MOVE EFFECT) is selected first [V reset, I
  what is shown]; -1 selects entry 0 (BPM).
- 0xC0296344/54/64: knob index 3 (the MENU knob) encoder history/current/previous: history 0x34 -> 0x07 are exactly
  the decoder's -1/+1 patterns (c0294400) [V].
- 0xC01AE2B8 / 0xC0296844 0x25 -> 0x2A: last event codes; 0x2A is the "queued change stored" system event [V code, I here].

## 1. What switches into mode 1 (patch list)

- Every mode change goes through c021f3f8 [V]. Its callers: c01d6b50 and the UI init (mode 0) only; c021f3e4 (raw
  store) and c021f3c0 have no callers; no data word or MVK/MVKH pair points to c01d6b50, c021f3f8 or c021f504 [V].
- All 14 c01d6b50 call sites, with the argument in the same execute packet: c01d164c 0, c01d7470 3, c01d9b90 4,
  c01da42c 2, c01e3e54 0, c01e4638 4, c01efed0 2, c0201a88 0, c020366c 3, c0209ba4 0, c0220708 0,
  c01e7268 / c01e7338 *0xC01AD9D0 (mode-2 return, set only by c01e6428 from c01da418 with 0), c021f508 *0xC01AE15C [V].
- 0xC01AE15C can only become 1 if mode 1 was already current (c021f240). So **no code path enters mode 1 in 1.20**;
  it is a dormant alternative base screen (patch list) that the return logic still supports [V for the absence, I for
  the purpose: shared code of the MS Plus family]. Watching 0xC01AE154 for the value 1 would confirm on the unit.

## 2. Menu item 2, and which items the MS-60B+ menu shows

- Item 2 (c0239840 -> descriptor 0xC028B798) has only a picture, 0xC025D250, rendered at 86x80: the word "TUNER" over
  a tuning fork (notes/ui_bitmaps/c025d250_86x80.png) [V]. No label, no handlers, and it is not in the menu list:
  an unused TUNER entry (the tuner is reached by the footswitch hold, mode 4) [V absence, I purpose].
- The menu is a list of item ids at 0xC028AF78, 20 entries [V]: 25 BPM, 14 MOVE EFFECT, 9 PATCH NAME, 30 R OUT POSITION,
  17 REVERT PATCH, 10 SAVE/COPY PATCH, 18 NEW PATCH, 19 ERASE PATCH, 24 OUTPUT VOLUME, 6 AUTO SAVE, 22 PRESELECT,
  28 LIBRARY SOUND, 29 USB MIDI CH, 23 BATTERY TYPE, 4 BACKLIGHT, 5 CONTRAST, 16 ECO, 12 FACTORY RESET, 7 VERSION, 27 HELP.
- Model filter [V]: the list's enter routine c0208590 runs once (flag 0xC0296670); if c0291b30() != 1 it deletes
  entry 3 (R OUT POSITION) and sets the count to 19. c0291b30 returns 0xC02963AC, set by the model check c0226360:
  0 MS-50G+, 1 MS-60B+, 2 MS-70CDR+. So the MS-60B+ keeps all 20.
- Not in the list on any model: 0 (service item), 1 (the list itself), 2 TUNER, 3 USB AUDIO, 8 (EXIT bitmaps),
  11 OUTPUT AMP/LINE, 20 START-UP, 21 EXTERNAL PEDAL, 26 USB BUS POWER (13 and 15 are empty) [V]. This matches the
  pedal having no USB AUDIO item. Item 26 is opened directly on USB connection (c01d7424: mode 3 + c0203218(26)) [V];
  item 9 is also opened directly (c02034e4) [V]. How 11, 20, 21, 3 would be reached on this model: [?] (no static
  c0203218 call with those ids).
- List key handler c0208534 [V]: events 6/8 (SCROLL left/right) and 0x16 (knob 4 turn, sign of the step) move the
  cursor with wrap and a 4-frame slide animation (c0208298, 30 ms per frame from 0xC029665C); events 1 (footswitch
  release) and 0x11 open the selected item (c02084c0; NEW PATCH first checks for a blank patch, else pop-up 19).
- Drawer c02086f4: up to 4 entries with their label/picture (c02038f8 picks descriptor +4/+8/+0xC), a 7x7 marker
  at (1,120) and a position bar at y 120..126, x 12..148 (c0208638) [V].

## 3. Pop-up bits 1, 3, 10, 11, 15  (show = c020dbf0 -> c02170cc; the tool's labels "set"/"timed_close" were swapped)

| Bit | Shown by | Duration | Drawer / content | Dismissed by | Status |
|---|---|---|---|---|---|
| 1 | c020df10(layer, value): value -> 0xC0296634 | 1500 ms | c01dba54: if value >= 0, looks up installed effect #value (c01e8970/c01f6460), blits its bitmap and name (c01f6a88), inverts: an effect-name pop-up | timer; close-all c020dfa8 | wrapper has no caller: dormant [V] |
| 3 | c020df30(layer, value): value -> 0xC029662C | 2000 ms | c01db788 is an empty function (draws nothing) | timer | no caller: dormant, no-op [V] |
| 10 | c020de14 | 2000 ms | c01da62c: full-screen list built from row table 0xC028AB58 (stride 0x14: label, min, max, getter, formatter): Lo, Mid, Hi (global EQ f13-15), Vol (f0), OUTPUT, CALIB, TYPE, FLAT | timer | no caller: dormant [V]; reading as a global/tuner settings page [I] |
| 11 | c020de40 | 1000 ms | c01db98c: bitmap 0xC026E4A0 22x46 at x = 0xEA (234), off the 160-px screen, so it is fully clipped | timer | no caller: dormant and invisible [V] |
| 15 | c020dee8 (layer from caller) | 1000 ms | c01db6a4: rounded frame at x 1, y 71, w 158 (c01e11b4) with the chain mini-map (c0204114 -> c0203ae4, section 4) at y 89, or 87 on the MS-60B+ when R OUT POSITION != 6 | timer (PopUpTimeCounter); cleared early by c01d9028 (c020dc40) | live [V] |

Bit 15 callers [V]: HOME SCROLL left/right press (events 6/8 -> c01d9ed8, table c02951D4) and SCROLL auto-repeat
(0x1B/0x1C -> c01d9958); leaving the effect browser (c01e657c exit routine, c01e7228, c01e730c). So it is the
"position in chain" strip shown for 1 s after you select another slot [V wiring, I wording].

## 4. HOME screen: layout, ZIC icons, battery and BPM

### Layout [V]
- HOME (FUN_c01fba24 -> c01fb698) draws ONE effect, not six: the slot loop runs once (A11 from 0 while 0 >= A11,
  c01fb914/c01fb920) for the scrolled position c01d8f58(). The effect is drawn by c01c4938(fb, effect, x = 80, ...).
- Empty slot: "SELECT EFFECT" 130x21 (0xC0268148) at (17,70), PUSH 35x17 (0xC0271EC8) at (74,5), LIBRARY 56x13
  (0xC02718B0) at (65,47), 0xC02736B8 at (81,23) h 21 [V coordinates from the CALLP packets].
- Left/right scroll arrows: c01fb940, shown when slots exist on that side, suppressed while pop-ups 14/15 are up.
  c01d6b70 always returns 1 here, which swaps the arrow sides and reverses the chain order (slot 1 drawn rightmost)
  [V constant; I that this means right-to-left display].
- Selected-slot parameter values: c01e1ec4 places 4 values from tables 0xC0273030/44/58/6C, each {x0, dx, x offset,
  y offset, width}: MS-60B+ uses 0xC0273058 = {2, 22, 0, 15, 72} (or 0xC027306C {15, 22, 6, 15, 86}) [V tables; I
  that these are the knob value positions].
- The six-slot chain layout exists only in the mini-map c0203ae4, used by pop-up 15 (and 26) [V]: n blocks of
  16x22 (bitmaps 0xC0273E38/E68 state 2, 0xC0273E98/EC8 state 1, 0xC0273EF8 state 0, 0xC0273F28 other; two pedal
  shapes each), pitch 24 px. Row width n*24+2 centred: x0 = (160-(n*24+2))/2; first block at x0+5; line at y+10..y+11.
  For 6 slots: x0 = 7, blocks at x = 12, 36, 60, 84, 108, 132; y = 89 (87 on MS-60B+ with an R OUT tap). Slot numbers
  '1'+k (template 0xC0275890) via c01b31a0; the edit slot is inverted (c01af678); the R OUT tap is drawn by c0203940
  (dotted branch). Images: notes/ui_bitmaps/c0273e38..c0273f28_16x22.png [V; I for state meaning].

### ZIC icons [V]
- Name: c01c3140 builds "<effect file name>.ZIC" (sprintf "%s.ZIC", 0xC02748C3); effects of category 0x1B use the
  shared "IR.ZIC" (0xC02748BC).
- Load: c01c31b8 opens the file (c0214990), reads at most 0x1000 bytes (c0214724) into the fixed buffer 0xC0197BE8,
  closes it (c0214b00). No decompression.
- Format (checked on the pedal's 104 files in work/pedal/files): "ZBMP", u32 extra-header length L (0x18), then u16
  w1 at +8, h1 at +10, w2 at +12, h2 at +14, flag at +16 (c01c3218 reads these bytes). Data at 8+L: image 1 (w1 x h1,
  normally 72x97) then image 2 (w2 x h2, normally 102x128; THEVIBE 102x129), both 1 bpp page-major like the firmware
  bitmaps (ceil(h/8) pages of w bytes, bit 0 = top). 2600 = 32 + 13*72 + 16*102. IR.ZIC has L = 8 and one 74x97 image.
  Renders: notes/ui_bitmaps/zic_160_COMP_small_72x97.png and zic_160_COMP_large_102x128.png.
- Draw: c01c4538 blits image 2 (src = buf + 8 + L + ceil(h1/8)*w1, computed at c01c45b0..c01c45d4) with c01b0274 at
  x = 80 - w2/2 = 29, size 102x128 (defaults 102x128 if the file is missing); footswitch-mode markers 86x27
  (0xC02585D0 / 0xC0258728 / 0xC0258880, chosen by c01c4794: 1/2/3, "UnLATCH" compare) at (x+8, y+90). Built-ins
  without a ZIC use 102x128 pictures 0xC0258478 / 0xC0257E18 (c01c4838 / c01c48f4). Image 1 (72x97) is used by other
  callers of the c01c4094 family [I: browser/list].

### Battery [V]
- There is no small battery icon on HOME. When the battery level 0xC0296794 is 0 (low; c0229640 returns 4 on external
  power), a counter 0xC0296828 >= 1, at least 3000 ms (0xBB9) have passed since the last key (0xC0296800, set by
  c022f440) and the mode is not 4, the flush hook c022f48c (from c0239780) replaces the whole frame with the 160x128
  bitmap 0xC02512E8 "LOW BATTERY!" (notes/ui_bitmaps/c02512e8_160x128.png); flag 0xC0296804. The next key restores the
  screen (c022f4c4). UpdateUI tick c01f2bf4 polls the condition. Thresholds are the system.md ones (raw 8-bit ADC
  105/110, 126/131, 136/141 per BATTERY TYPE, c0229670). Meaning of 0xC0296828 (written in c01e3cec..): [?].

### BPM [V / ?]
- No dedicated BPM indicator on HOME was found. The tempo (getter c01fc20c -> 0x11F03FD0) is read on HOME only inside
  the selected-slot drawer c01e1ec4 (c01e2204), i.e. for tempo-synced parameter values [V call, I purpose]; the BPM
  module shows as an effect with its own BPM_MDL.ZIC. Pop-up 26 (c01da598, 2 s from c01e49d8) is a framed box (1,15,158x98)
  with the chain mini-map and 0xC02677D8, not a tempo readout [V drawer; earlier "BPM indicator" reading not supported].
- Looper/rhythm status on HOME (c020d6a4 when looper status 0xC0296644 is rec/play) is dormant on this model.

## 5. Settings field 27 and field 30

- f27 (0x11F03FAC; getter c01fc2e4, setter c01fc030) = OUTPUT AMP / LINE [V]: item 11 (descriptor 0xC028B6E4) draws two
  choices (c022102c -> c0220fc4, table 0xC028B8B0) whose bitmaps read "AMP" (amp picture, 0xC02569D8) and "LINE"
  (headphones and monitors, 0xC0257758) (rendered); the key handler c0220e8c sets f27 = (event == 6) and re-runs the
  chain set-up c01f89d4, which reads it through c01d5c94 (f27 = 0 -> 2, else 1). So f28 (default 1) is the START-UP
  option "Show OUTPUT SETTING at start-up", not the AMP/LINE value [V getter use, I relabel]. The small label bitmap
  0xC026AD20 did not render cleanly at 60x32: exact label text [?].
- f30 (0x11F03FB8; getter c01fc340, setter c01fc08c) = LIBRARY SOUND [V]: menu item 28 (descriptor 0xC028B654) draws the
  title "LIBRARY SOUND" (0xC0273C89) and three lines from table 0xC028B9E8 indexed by f30: 0 = "SINGLE / EFFECT / SOUND",
  1 = "PATCH / MEMORY / SOUND". Effect: when the effect browser (mode 2) opens, c0223218 saves every slot's on/off,
  forces the browsed slot (and LINESEL-class slots) on, and turns all other slots off if f30 == 0; c0223140 restores on
  exit. So 0 = hear only the browsed effect, 1 = hear it within the whole patch.

## 6. PRM2: full field map (packer c01f1eec -> c0222d64, 33 fields, widths at 0xC026EA78, source = 33 words at
patch+0x39C = 0xC0295C14..)

| Field | PRM2 bits (byte.bit) | RAM word | Meaning | Tag |
|---|---|---|---|---|
| 0 | 0-10 (0.0) | C0295C14 | per-slot bitmask (6 bits used); validator masks to 0x3F and clears following slots whose word +4 == 1 when it changes; tested by c01f1ad0 (param view, knob push, chain) | [V access, ? meaning] |
| 1 | 11-21 (1.3) | C0295C18 | per-slot bitmask; c01f14d0 set, c01f1730 test, c01f1790 get | [V access, ? meaning] |
| 2 | 22-32 (2.6) | C0295C1C | per-slot bitmask; c01f127c / c01f1514 (also code2 c028fe48) | [V access, ? meaning] |
| 3-6 | 33-76 | C0295C20..2C | slot masks, class index 4-7 of the mask table 0xC028B2A8 (accessors c01f12ac / c01f1558 / c01f1914) | [V access, ? class] |
| 7 | 77-84 (9.5) | C0295C30 | patch LEVEL 0-120 (validator c028f9xx resets > 120 to 100); 100 in all factory patches = byte 9 0x80 + byte 10 0x0C (the "always set" bits 2-3 of byte 10) | [V] |
| 8 | 85-88 (10.5) | C0295C34 | edit (selected) slot; reset to 0 when >= slot count (c01f16a0) | [V] |
| 9-12 | 89-104 (11.1) | C0295C38..44 | 5-entry slot sequence with field 8: reset to 0,1,2,3,4 by c01f16a0; factory patches hold 1,2,3,4 (the "2 x slot" nibbles in patch_format are these values shifted by one bit) | [V reset, I role] |
| 13 | 105-108 (13.1) | C0295C48 | R OUT POSITION (0 = after slot 6, else position + 1; > 6 reset to 0); setter c01f1294 from c0231800 and SysEx sub 4, getter c01f17cc from c0231834. The "byte 13 bit 3" of patches 088/089 = value 4 | [V] |
| 14 | 109-116 | C0295C4C | no reader/writer found | [?] |
| 15-18 | 117-160 | C0295C50..5C | slot masks, class 0-3 | [V access, ? class] |
| 19 | 161-171 (20.1) | C0295C60 | BASS AMP slot mask (class 8; validator sets it for the slot whose category equals 0xC02964A0) | [V] |
| 20 | 172-182 | C0295C64 | slot mask, class 9 (read by the DSP budget check c01d978c via c01f1908) | [V access, ? class] |
| 21 | 183-193 (22.7) | C0295C68 | LINESEL slot mask (class 10; validator sets it for slots where c01cd40c == 1) | [V] |
| 22 | 194-198 | C0295C6C | 0-2; written only by SysEx 64-sub-1 handler (c01e42f4 -> c01f1320), read by c01c0b8c group | [V access, ? meaning] |
| 23 | 199-203 | C0295C70 | 0-16; SysEx only (c01e42e4) | [V access, ? meaning] |
| 24-26 | 204-227 | C0295C74..7C | 0-128 each; SysEx only (c01e42d0, c01e4264) | [V access, ? meaning] |
| 27-30 | 228-243 | C0295C80..8C | 4-entry nibble list, 15 = empty, smallest-value search (c01f10a0, c01f1cc8) with loop bound 1 (only entry 0 used); reached from c01e4440 (SysEx area) | [V access, ? meaning] |
| 31 | 244-251 (30.4) | C0295C90 | tempo BPM (40-250, else 120); setter c01f12f0 | [V] |
| 32 | 252-255 | C0295C94 | no reader/writer found | [?] |

Factory patches (flash 0x32A00, 100 records) decoded with this layout: fields 7 = 100, 9-12 = 1/2/3/4 or 0, 19 = 1/2/4/8
or 0, 31 = tempo, all others 0 [V]. Correction to patch_format.md: byte 9 is 0x80 in every patch (part of the level).

## Summary

| Q | Answer | Tag | Key addresses |
|---|---|---|---|
| 1 | No code path enters mode 1 (patch list) in 1.20; only return-to-base could, and that needs mode 1 first | V | c021f3f8, c01d6b50 (14 calls), c021f240, 0xC01AE15C |
| 2 | Item 2 = unused "TUNER" picture entry; menu = 20-id list, USB AUDIO etc. not in it; R OUT POSITION removed on non-60B models | V | 0xC025D250, 0xC028AF78, c0208590, 0xC02963AC |
| 3 | Bits 1, 3, 10, 11 have show wrappers but no callers (dormant; 3 draws nothing, 11 is off-screen); bit 15 = 1 s chain-position strip after SCROLL / browser exit | V | c020df10, c020df30, c020de14, c020de40, c020dee8, c01db6a4 |
| 4 | HOME shows one effect: ZIC image 2 (102x128) at x 29; ZIC = ZBMP header + two raw 1-bpp images, buffer 0xC0197BE8; 6-slot layout only in the mini-map (x 12+24k, y 89); battery = full-screen LOW BATTERY! when level 0; no HOME BPM readout found | V (BPM ?) | c01fb698, c01c3140, c01c31b8, c01c4538, c0203ae4, c022f48c, 0xC02512E8 |
| 5 | f27 = OUTPUT AMP/LINE (f28 = START-UP show); f30 = LIBRARY SOUND (0 single effect, 1 patch) | V (f27 label text ?) | c0220e8c, c022102c, c0223218, 0xC028B9E8 |
| 6 | PRM2 = 33 packed fields; level, edit slot, slot sequence, R OUT position, class masks, tempo identified; fields 0-6, 14, 22-30, 32 meaning open | V/? | c0222d64, 0xC026EA78, 0xC0295C14, 0xC028B2A8, validator c028f9xx |
| 7 | mode 0xC01AE154 (u32 0-4); last-processed 0xC01AE158; return base 0xC01AE15C; pop-up mask 0xC0296100 (bit = id), timers 0xC0296108+4*id; menu item ptr 0xC02968D4 (id = *ptr), list cursor 0xC0296660 (+1 = index into 0xC028AF78) | V | see section 7 table |
