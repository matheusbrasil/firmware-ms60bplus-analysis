# Backlight colour and phase 8E (MENU > LIGHT COLOR), 2026-12-05

How the RGB display backlight is driven on the MS-60B+ 1.20, and the phase-8E patch that adds a fixed-colour
option. Built on top of 8D; **installed and confirmed 2026-12-05** (section 7). Tags: [V] read in code/data, [I] inferred, [?] open.

## 1. How the colour is set [V]
- **One setter:** `c022e780(0, idx)`, with idx < 33 (only 0-15 hold colours). It writes 3 channels through
  `c022c400(module, out, duty%)`:
  - the eHRPWM module's base comes from table c0275548;
  - duty = TBPRD (+0x0A) x % / 100, written to CMPA (+0x12, out != 0) or CMPB (+0x14, out == 0).
- **Channel map** at c0274b98, as (module, out) pairs: ch0 = (0, 1) = ePWM0 CMPA, ch1 = (2, 1) = ePWM2 CMPA,
  ch2 = (2, 0) = ePWM2 CMPB. The R/G/B order is [I]: it is the only order that makes the palette names below
  sensible.
- `c022c484` sets ePWM1 B to 50% at init (c0221d38). Its purpose is [?]; it is not part of the backlight table.
- **MENU > BACKLIGHT** (id 4, descriptor c028B60C) = settings field 17 (11F03F84): NORMAL (0) / BRIGHT (1),
  strings c0274a48 / c0274a4f. It picks the palette: NORMAL = c0267e30, BRIGHT = c0267ca0, about 2x the duty.
  This corrects the old [I] reading "display/indicator style" in system.md.
  - Its handlers: key c023535a = c021fd74(ev, get c023534e -> c01fc268, set c0235340 -> c01fbf90, 0, 1);
    draw c023538e = c021fe54(layer, "BACKLIGHT", strtab[v], 0, 1); enter c0235382 = c021fe44.

**Palette** (NORMAL duty % per channel, R/G/B order [I]):

| idx | colour | NORMAL | BRIGHT |
|---|---|---|---|
| 0 | off | 0/0/0 | 0/0/0 |
| 1 | pink / magenta | 22.5/2.5/22.5 | 45/5/45 |
| 2 | orange | 32.5/10.5/3 | 65/21/6 |
| 3 | red | 25.25/3/3 | 70/8.3/8.3 |
| 4 | cyan | 4/17/17 | 13/43/43 |
| 5 | yellow | 30/26.5/3 | 60/53/6 |
| 6 | blue | 8/10/40 | 20/20/80 |
| 7 | green | 6.5/30/6.5 | 13/60/13 |
| 8 | white | 30/30/30 | 60/60/60 |
| 9 | white 100% | 100/100/100 | 100/100/100 |
| 10-13 | pale greens, toward white | 11.2-25.3/30/same | 2x |
| 14 | teal | 0/19.2/13.6 | 0/38.4/27.2 |
| 15 | violet | 12/3.84/40 | 24/7.68/80 |

No code found uses 9-13.

**Callers** (every CALLP to c022e780; no data word points at it):

| site | function | colour |
|---|---|---|
| c0226740, c0226754 | c02266d8(slot) | effect category -> c0226540(category, c0291b58()) = 1-8/14/15; special slots 8 or 5 |
| c01f2440 | c01f2428 | current menu item 14 (MOVE EFFECT) -> slot colour (c02266d8), else 8 |
| c01f2480 | c01f2454 | 8 unless arg 4 |
| c01f26e0 | c01f266c | 8 |
| c0221278 | c02211c4 (start-up screen) | 8 |
| c0221d3c | c0221d10 (app init) | 8 |
| c0207614 / c0207620 | **tuner** c0207604 | 7 (green) in tune, 8 (white) otherwise |
| c022e8c0 | c022e8b8 | 0 (off) |

**Settings persistence:** c01fc830 compares the 0x88-byte settings RAM 11F03F40 with the copy at c01ACF50.
Its callers (c01d7514, c01e4a58, c01e4d64, c02210f0) then save through c01fc428 (pack + write record 100). So a
plain store into a field is saved by the firmware's own check; no explicit save call is needed.

## 2. Phase 8E design
- **Setting:** field 18 (11F03F88, 7 bits, range 0-64, default 0, dormant in 1.20). 0 = DYNAMIC, 1-10 = fixed.
- **Wrapper `led_color(zero, idx)`** (c01dc4c0): if idx != 0 and 1 <= f18 <= 10, idx = pal[f18]; then tail
  call c022e780. The 7 non-tuner CALLPs are retargeted to it. The tuner's two calls and the blank call
  c022e8c0 still go to c022e780, so the tuner keeps green/white and off stays off. Leaving the tuner goes
  through the wrapped callers, so the fixed colour comes back.
- **List:** DYNAMIC (previews white), WHITE 8, RED 3, ORANGE 2, YELLOW 5, GREEN 7, CYAN 4, TEAL 14, BLUE 6,
  VIOLET 15, PINK 1. The user chose these 11, with no off, 100% white or pale greens. BACKLIGHT NORMAL/BRIGHT
  still sets the brightness.
- **MENU > LIGHT COLOR** = item id 15, which was an empty slot sharing the "no item" case c0203128 with 13. Id 13
  is avoided because c01f2848 tests it.
  - Switch table c0294F68[15] -> case15 (c01dc640): MVKL/MVKH desc_col -> A4, then B c0203214, the epilogue
    of the switch c0203108.
  - Descriptor desc_col (c01dc614): {15, lab_col, 0, pic_col, c021fe44, 0, draw_col, 0, key_col}.
  - Key c021fd74(ev, get_col, set_col, 0, 10). set_col stores f18 and previews the colour at once.
  - Draw c021fe54(layer, "LIGHT COLOR", name, 0, 1).
  - Press: c02035a4 returns "close" for id 15. Back: c0203288 treats 15 like OUTPUT VOLUME (24).
- **MENU list** 22 -> 23 ids at c01dcb20, with 15 right after BACKLIGHT (4). The three MVK/MVKH pairs are
  repointed as in phase 7: c0208054/58, c02084c4/c8, and c02085b4/b8 at +4. The .cinit literal at file 0xD0F15
  changes 0x16 -> 0x17.
- **Bitmaps:** label 40x45 and picture 78x77, drawn by gen_data.py from our own 5x7 font and three rings. No
  ZOOM graphics.

## 3. Space: dead since 8D [V]
The helpers of the removed WAV import driver c01dcee0 have no callers left. Scan of code.dis, code2.dis and
code3.dis for branches, MVK pairs and data words:
- c01dc4a0, c01dc558 and c01dc608 are called only from c01dcee0;
- c01dc720 and c01dcb28 only from the converter c01dcd90 (8D code now occupies it);
- c01dc7f8 and c01dc824 only from c01dc838;
- c01dc838 only from c01dcee0.

Neither the 8D nor the phase-5/7 code references them. Only whole fetch packets are used:
- **R10 c01dc4a0-c01dc67f** (480 B; 0x1B7 used): .text 224 B, .const 147 B, descriptor 36 B, case stub 32 B.
  c01dc480 (end of the live c01dc468) and c01dc680 (c01dc698, the phase-5 hook and 8D cab_flag) are untouched.
- **R11 c01dc720-c01dcd7f** (1632 B; 0x458 used): bitmaps 1020 B, menu list 92 B. c01dcd80 holds the head of
  c01dcd90 and is untouched.

build.py checks that both regions still hold the stock bytes.

## 4. Result (build/ledcolor8e)
- Sources: ledcolor.c, gen_data.py -> leddata.asm, link.cmd; build.py; verify.py, which writes
  patched_regions.dis, the PNG renders, container.bin and the updater.
- Build:
  - `cl6x -mv6740 --abi=eabi -O2 --mem_model:data=far --mem_model:const=far -k -c ledcolor.c`;
  - `cl6x -mv6740 --abi=eabi -c leddata.asm`;
  - `lnk6x -o ledcolor.out -m ledcolor.map ledcolor.obj leddata.obj link.cmd`;
  - then, from work/: `python -I build/ledcolor8e/build.py && python -I build/ledcolor8e/verify.py`.
- 1,478 bytes of MAIN differ from 8D; the image length is unchanged (857,036).
- .cinit: all 21 records are identical to 8D except c0296664 (list length 23).
- Every patched CALLP and MVK re-read by dis6x from the built image. The tuner sites still call c022e780.

| file | sha256 |
|---|---|
| main_ledcolor8e.bin | 1baf2c8cdc002fb08bee6afbdd5cb41c12adefc86a7182da5fff0905fa0799d8 |
| container.bin | 884929d44c02719fee5e78cdcd012d0132c70731c3ae0cc73f548f629aa9e10a |
| ZOOM_MS-60B Plus_LEDCOLOR_8E_TEST_Updater.exe (unsigned zpack copy) | 9e46be8de3a5952c335cb5d9888e6021935de7cd0d45a0b40032ae5d701d69d7 |

- **VERSION checksum:** MAIN byte-sum delta is -51,875. The new CHECKSUM is the value shown with 8D plus
  0x355D (mod 0x10000), as long as no effect is installed or removed in between.

## 5. Risks and open points
- [I] The R/G/B channel order, and so the colour names, need the live preview to confirm them.
- [I] Id 15 has never been a real menu item. The id-specific places checked are c02035a4, c0203288, c01f2848
  (13 only) and the switch. Other code that tests item ids against 15 was not searched exhaustively.
- [I] The model filter c0208590 would rewrite the list with a hard-coded 19 if the model check ever returned
  != 1. It does not run on the MS-60B+ (same as phase 7).
- [?] Effects or SysEx paths that might set the colour without c022e780: none found (c022c400 has only these
  callers).

## 6. How to test on the pedal (each step needs the user's go-ahead; the user runs the updater)
1. Auto Save OFF, direct USB cable. Run "ZOOM_MS-60B Plus_LEDCOLOR_8E_TEST_Updater.exe" the normal way.
2. VERSION: CHECKSUM = previous value + 0x355D. USB audio, USB MONITOR / REC GAIN and CUSTOMIR still work.
3. MENU: ... BATTERY TYPE, BACKLIGHT, **LIGHT COLOR**, CONTRAST, ECO MODE ... (23 entries). The label and
   picture should read cleanly.
4. LIGHT COLOR shows DYNAMIC. Turn the knob: each value previews its colour; check that the names match. Press
   to return.
5. With a fixed colour, browse slots of different effect types and the MENU: the colour stays. BACKLIGHT
   NORMAL/BRIGHT changes its brightness.
6. Tuner: white out of tune, green in tune; after leaving, the fixed colour returns.
7. DYNAMIC brings back the stock behaviour. Power-cycle: the choice is kept.

Way back: the 8D test updater, or ZOOM's official 1.20 updater (normal or ADD+MENU route).

## 7. Installed 2026-12-05 [D]
- The user ran the 8E test updater. VERSION shows CHECKSUM **1292**, not the predicted 7280 (3D23 + 355D): the
  file system (1F0000-7FFFFF, part of the sum) changed after the 3D23 reading, so the old base no longer held.
- Two read-only dumps (`pedal/post8e_a.bin`, `post8e_b.bin`, tools/zflash.py) are identical. MAIN at flash
  0x68000 equals main_ledcolor8e.bin byte for byte (sha256 1baf2c8c...99d8), and the five-range sum of the
  dump gives 1292, matching the screen. So the pedal runs 8E; the implied pre-install value was DD35.
- Live test by the user (photos of every value): **all 10 colour names match the colours seen**, so the R/G/B
  channel order inferred in section 1 is confirmed [D]. Fault: "DYNAMIC" (7 letters) overruns the value line and
  collides with the arrows; 6 letters (ORANGE, YELLOW, VIOLET) is the most that fits that font.
- Rest of section 6 passed on the unit (user, 2026-12-05) [D]: a fixed colour stays across effect types and the
  MENU; BACKLIGHT NORMAL/BRIGHT changes only its brightness; the tuner shows white / green in tune and the fixed
  colour returns on exit; the choice survives a power cycle (field 18 is saved). Phase 8E is fully confirmed.

## 8. Phase 8E2: value 0 renamed AUTO (2026-12-05, installed, current)
- build/ledcolor8e2: same sources and build as 8E (from 8D), only names[0] = "AUTO". 142 bytes differ from the
  installed 8E, all inside R10 (the .const strings move; desc_col is now c01dc60c, case15 loads it). Every
  other check as in 8E (verify.py: CALLPs, list, cinit, length).
- main_ledcolor8e2.bin 1b387a824a061922b4edfc2ce560d5f4996c5eb341ec11a654e7862095614780;
  container 91c52b38...8b82; updater "ZOOM_MS-60B Plus_LEDCOLOR_8E2_TEST_Updater.exe"
  36585f8585e90189813bdf2721fbd1d6917b4763cfbb905654d0797db576df89.
- MAIN byte-sum delta vs 8E: +83, so VERSION should read **12E5** if nothing else in the file system changes
  (verify with a read-only dump otherwise). The stored setting is kept: same field, same values.
- Installed 2026-12-05 [D]: the user ran the 8E2 updater; VERSION shows CHECKSUM 12E5 as predicted and the value
  reads AUTO. The pedal now runs 8E2.
