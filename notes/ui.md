# MS-60B+ firmware 1.20 - UI reverse engineering

Static analysis of the main firmware (work/fw_clean.c, code.dis, fw.lst). Nothing was sent to the pedal.
Tags: [V] read from code/data, [I] inferred, [?] unknown. Addresses are load addresses.
(Work in progress; sections are appended as they are verified.)

## 1. Display hardware and driver

### Panel and controller
- Panel: 160 x 128 pixels, 1 bit per pixel [V]. Clipping in FUN_c01afc64 / FUN_c01ae568 uses x < 0xA0, y < 0x80.
- Controller: Sitronix ST75256-family command set [V/I]. Commands seen:
  - 0x30 = EXT1 command page, 0x31 = EXT2 command page
  - 0x94 = sleep out, 0x20 + 1 byte = power control
  - 0x81 + 2 bytes = electronic volume (contrast), FUN_c028f028
  - 0x32 + 3 bytes (EXT2) = analog circuit set, 0x51 + 1 byte (EXT2) = booster level
  - 0xF0 + 1 = display mode, 0xCA + 3 = display control (duty), 0xBC + 1 = data scan direction,
    0x0C = data format, 0xA6 = normal (non-inverted) display, 0x40 (EXT2) internal power,
    0x76 (EXT1) [?]
  - 0x75 + 2 = page address set, 0x15 + 2 = column address set, 0x5C = write data (FUN_c028f0f0)
  The identification as ST75256 is from the command set match; the chip marking is not visible in firmware [I].
- Init sequence: FUN_c021f028 (called with the panel context) [V]. It clears both framebuffers
  (FUN_c021ef44 -> FUN_c028eea0), waits (FUN_c0218960 = Task_sleep-style delay in ms: 20, 50, 100),
  sends the commands above in order, then FUN_c028f76c (full-screen write).
- Default contrast word: 0x011D at c0273d24 [V], used by FUN_c028f078 at init.
  The menu's contrast setting calls FUN_c028f028 from c0233be4 / c0233bf4 [V].

### Bus
- Command byte: FUN_c028eeec(ctx, cmd); data bytes: FUN_c028ef98(ctx, buf, n) [V].
  Both take a lock (FUN_c02299c0 / FUN_c02391e0 on the handle at B14+0x540), drive chip-select low,
  set the D/C line (0 = command, 1 = data), transfer through FUN_c02901ec (SPI driver), release CS [V].
- GPIO: chip select = GPIO 0x5B (91, bank 5 pin 11), D/C (A0) = GPIO 0x5C (92, bank 5 pin 12),
  via the shared GPIO write helper FUN_c0290de8 [V].

### Framebuffers and refresh
- Two 2560-byte buffers (160 columns x 16 pages): main at 0xC0782000, overlay at 0xC0782A00 [V].
  Format: page-major, 160 bytes per 8-row page, each byte is a vertical 8-pixel column, bit 0 = top row [V]
  (FUN_c01ae60c set-pixel: fb[x + (y>>3)*160] |= 1 << (y & 7)).
- Dirty-page mask: 32-bit word at c028BA0C, one bit per page; every drawing primitive ORs in the pages it touched [V].
- Blink mask: c028BA10 marks pages whose overlay content blinks [V].
- Flush: FUN_c028f468 [V]. For each page from first to last whose dirty or blink bit is set:
  send 0x75 (page start/end) and 0x15 (column start/end), build a 160-byte line in c01ACD00 as
  main XOR overlay while the blink phase is on (system tick bit 9, i.e. about 512 ms on / 512 ms off),
  otherwise main only, send it with 0x5C + data, then clear the dirty bit.
  The overlay is therefore the blinking cursor / selection layer.
- Overlay inversion requests are queued in a 256-entry ring (c01AC0B8.. c01AC4B8, indices c028BA04 /
  c028BA08) and applied at flush time by FUN_c028f234 (XOR rectangle into the overlay) [V].

## 2. Graphics and text rendering

### Primitives (all clip to 160 x 128 and mark dirty pages)
| Address | Function |
|---|---|
| FUN_c01ae60c | set pixel in main framebuffer |
| FUN_c01ae2e0 | XOR-invert a rectangle (any framebuffer) |
| FUN_c01af678 | invert rectangle in the main framebuffer |
| FUN_c01ae664 | general line (Bresenham-like, optional dotted) |
| FUN_c01ae9a8 / FUN_c01aeacc | horizontal / vertical line |
| FUN_c01aee30 / FUN_c01aee98 | line dispatcher, with clipping wrapper |
| FUN_c01aeeec | larger shape drawer built from 16 line calls (circle/knob outline) [I] |
| FUN_c01b0298 | blit 1-bpp bitmap (x, y, w, h, src) into the main framebuffer |
| FUN_c01b0148 | blit core: clip, copy to temp c0199820, shift by y&7 and merge (FUN_c01afe00) |
| FUN_c01afc04 / FUN_c01afd44 | blit into an arbitrary buffer / scratch canvas |

### Fonts
| Font | Drawer | Glyph data | Size | Notes |
|---|---|---|---|---|
| fixed small | FUN_c01b2678, string FUN_c01b2768 | 0xC0259138, 16 B/glyph | 8 x 13, advance 9 | chars 0x16-0x1C are symbols, 0x1F-0x7E ASCII; FUN_c01b2768 centers on x |
| large | FUN_c01b29d8, string FUN_c01b2a50 | 0xC0248668, 60 B/glyph | 15 x 25 | titles such as "USB CABLE" |
| proportional caps | FUN_c01b17f4, string FUN_c01b1904 | table {ptr,width} at 0xC0266690 | height 15 | lower case is drawn as upper case; FUN_c01b16f4 measures width for centering |
| proportional A | width FUN_c01ae484 | table at 0xC0265E6C | - | ASCII 0x20-0x7E |
| proportional B | width FUN_c01ae4e8 | table at 0xC0265B74 | - | ASCII 0x20-0x7E |
| fixed 10 px | width FUN_c01ae54c | - | advance 10 | |

Text entry alphabets (patch name edit): c0272C30 (with symbols) and c0273120 [V].

## 3. Input events and dispatch

### Event codes (one byte, queued in a SYS/BIOS mailbox) [V unless noted]
| Code | Meaning |
|---|---|
| 0x00-0x11 | key press/release: code = 2 x key + (1 if release). Keys: 0 footswitch, 1 MEMORY down, 2 MEMORY up, 3 SCROLL left, 4 SCROLL right, 5-8 knob 1-4 push [I for key order, from the GPIO scan bitmask and UI behaviour] |
| 0x12 | extra key event, handled like footswitch press on the home screen [?] |
| 0x13-0x16 | knob 1-4 turned; the step count is attached by the fetch routine (FUN_c0214200 / FUN_c0235054); a zero step becomes 0x24 |
| 0x18 | repeat slot 0: one-shot after a 1000 ms hold (footswitch long press) [I] |
| 0x19-0x1C | repeat slots 1-4: first after 1000 ms, then every 150 ms while held (MEMORY/SCROLL auto-repeat); handlers re-check that the key is still held [V timing, I key mapping] |
| 0x1D-0x23, 0x25-0x2A | system events (USB, popups, internal); 0x2A is posted when a queued parameter change is stored (FUN_c01c1378) [partly ?] |
| 0x24 | no event / timeout |
| 0x21, 0x17 | always delivered to the active mode, even while a popup is shown |

- Post: FUN_c0291c80(code) -> Mailbox_post (handle at B14+0x580). Fetch: FUN_c021422c (calls FUN_c02141a8 = Mailbox_pend), which also stores the previous code in _DAT_c0296844 and, for codes 0x26-0x2A, calls handlers at c0295078.
- Repeat generator: RepeatEventHandler task FUN_c0208780, 50 ms tick, up to 11 slots, 3 speed stages; per-slot 32-byte timing records at c028A5B0 (flag, delays 1000/150/150 ms, stage thresholds 0x0A/0x04) [V].
- Knob encoder read FUN_c0290d74 is a stub that returns 0; encoder steps come from another path [?].

### Main loop and modes
- MainApp task loop FUN_c01e4e4c: fetch an event, then FUN_c01e4a94 (normal) or FUN_c01e4d88 (during
  firmware-update / post-update states, FUN_c0230460 / FUN_c0230444, or USB state FUN_c0222294) [V].
- FUN_c01e4a94: if no popup is active (FUN_c020dfcc(0,0x14/0x15) both 0), or the event is 0x17/0x21,
  dispatch on the current mode byte at c01AE154 (read by FUN_c0291d80) through the table at c0294ED4 [V]:
  | Mode | Handler | Key table | Screen |
  |---|---|---|---|
  | 0 | FUN_c01da1d0 | c02951D4 | see section 4 |
  | 1 | FUN_c0201e8c | c0295220 | effect LIBRARY browser (MEMORY = +/-10, SCROLL = +/-1, footswitch confirms) |
  | 2 | FUN_c01e7464 | c029554C (keys 0-9) | see section 4 |
  | 3 | FUN_c02035f8 | - | see section 4 |
  | 4 | FUN_c021b0f0 | c0295574 (keys 0-9) | see section 4 |
  If a popup is shown, it is dismissed first (FUN_c020dfa8). In both cases the mode-handler stubs fall
  through (they do not return), so events 0x0B-0x2A then also go through the global table at
  c0294EE8: knob-push releases 0x0B/0x0D/0x0F/0x11 -> FUN_c01e47c0, 0x1D-0x27 system actions [V].
- Each mode handler is a switch on the event: keys 0-0x12 via its table, 0x13-0x16 knob turns,
  0x18 long press, 0x19-0x1C repeats [V]. FUN_c01da2f0 is only a shared epilogue, not a handler.
- Key tables can be shorter than 19 entries (mode 2 and 4 cover keys 0-9 only; the dump continues
  into the next switch table) [V].

## 4. Screens: modes, overlays and transitions

### Modes (base screens)
Mode byte c01AE154, set by FUN_c021f3f8 (normally via FUN_c01d6b50, which first calls
FUN_c022cbe8(0)); the previous mode is kept in c01AE158 / c01AD9D0 for "return" exits. Enter routines
come from the table at c02956C0 [V].

| Mode | Enter | Key handler | Screen | Evidence |
|---|---|---|---|---|
| 0 | FUN_c01d8e40 | FUN_c01da1d0 | HOME / patch screen | every "back" path sets mode 0; knob turns open the parameter overlay 0x0C; footswitch toggles the selected effect [V/I] |
| 1 | FUN_c02017e0 | FUN_c0201e8c | effect LIBRARY browser | list steps +/-1 (SCROLL) and +/-10 (MEMORY); footswitch confirms; enter sets a reduced key mask FUN_c02260c0(2) [V] |
| 2 | FUN_c01e65d0 | FUN_c01e7464 | a list screen with MEMORY/SCROLL auto-repeat that returns to the previous mode [I] | special-cased in the main loop and in FUN_c021f284 (calls FUN_c0223218 / FUN_c0223140 when entering/leaving) [?] |
| 3 | FUN_c0203478(prev) | FUN_c02035f8 | MENU | the MENU knob calls FUN_c0203660 -> set mode 3 [V]; item dispatcher (switch at c0203130, table c0294F68) reaches FACTORY RESET, VERSION, START-UP [V] |
| 4 | FUN_c021aee8 | FUN_c021b0f0 | TUNER | HOME long-press handler FUN_c01d9b64 (event 0x18 = 1 s footswitch hold, as in the manual) sets mode 4 [V]; any key release returns to the previous mode via FUN_c021f504 [V]; knob turns change a tuner setting (FUN_c021b0c4) [I] |

### Overlays (sub-screens and popups over a mode)
- Mechanism [V]: one 32-bit mask per layer, bit n = overlay n shown. Test FUN_c020dfcc(layer, id)
  (id -1 = any visible, mask 0x7E3FFFFF); set/clear FUN_c020dc40(layer, id, redraw) -> FUN_c0217044;
  timed show FUN_c020dbf0(layer, id, ms) behind wrappers FUN_c020dd**/c020de**; close all FUN_c020dfa8;
  FUN_c0291be0(mask) requests a redraw.
- IDs in use (tools/ui_overlays.py): 0x02, 0x04-0x07, 0x09, 0x0C-0x10, 0x12-0x18, 0x1A-0x1E.
- Identified: 0x0C = parameter edit view [V]; 0x14 / 0x15 = blocking popups that any key dismisses,
  most likely USB CABLE "Data OK" / "No data support" (drawn by FUN_c01db9b0) [I]; 0x16 = timed info
  overlay re-armed by FUN_c020e070 [V]; 0x1D = an overlay checked first by the MENU knob, MEMORY/SCROLL
  repeats and the footswitch, closed via FUN_c01e730c [I]. Others [?].

### Knob pushes (ADD / DELETE / LIBRARY / MENU)
- Translation (FUN_c021422c, table c02950C4) [V]: presses of knobs 1, 3, 4 are dropped (code -> 0x24),
  so they act on release; knob 2's press is kept. Event 0x12 is rewritten to 0x00. Key events get
  arg = 1 (down) / 0 (up).
- FUN_c01e47c0 [V]: knob index via FUN_c01d6788 (events 10/11 -> 0, 12/13 -> 1, 14/15 -> 2, 16/17 -> 3).
  Knob 3 (rightmost, MENU): close transient overlays, return from overlay 0x1D, else FUN_c0203660 ->
  MENU. Other knobs: per-mode table c0295738 (modes 0, 2 -> FUN_c01e490c; 1 none; 3 -> c01e48f2;
  4 -> c01e48e8).
- FUN_c01e490c (HOME knobs 0-2) [V]: closes open overlays, then runs the add/delete/library flows,
  including the 270 DSP-budget check FUN_c01d978c before adding. Which knob is ADD/DELETE/LIBRARY
  inside it follows the panel labels (knob 1 ADD, 2 DELETE, 3 LIBRARY) [I].

### Fixed screens and popups with text [V strings and call sites]
- USB CABLE / Data OK. / No data support. / Any key:Close: FUN_c01db9b0 (frame bitmap c0254638, 160x94 at y=17).
- Ready for firmware update! / Please restart.: FUN_c0236480 (8x13 font, centered x=80, y=36/56/76).
- PATCH MEMORY RECALLED, NEW PATCH MEMORY CREATED, No blank patch / Please erase / a patch.: FUN_c01dac34 area.
- SAVE PATCH, COPY PATCH, COPY FROM, Complete!, Are you sure?: FUN_c0201134 area.
- FACTORY RESET, Processing..., Complete!, ARE YOU SURE?: FUN_c02205e4 / FUN_c02207ac.
- VERSION: SYSTEM / PRESET / BOOT / CHECKSUM %04X: FUN_c0223ee8.
- START-UP: Show OUTPUT SETTING at start-up.: FUN_c0230074.
- EXTERNAL PEDAL: If OFF, all PEDAL-EFX will be deleted.
- USB AUDIO: MONITOR, BALANCE, RECORDING GAIN, %2d dB.
- Boot errors: File System Error, Info Err:%d, Init Err:%d.
- Tuner: types CHROMATIC, GUITAR, OPEN A/D/E/G, DADGAD, BASS (two lists); settings OUTPUT, CALIB,
  TYPE, FLAT; BYPASS/MUTE output; FUN_c01da300 uses the type strings.
- TAP TEMPO; Please wait. / Saving settings...

### Menu (mode 3)
- Dispatcher [V]: ~40-case switch (stubs c0203130-c0203210, table c0294F68), one routine per item.
- String-confirmed items [V]: FACTORY RESET (FUN_c0220844 area), VERSION (FUN_c0223fcc area),
  START-UP (FUN_c0230120 area); contrast setting calls FUN_c028f028 from c0233be4 / c0233bf4.
- From the manual and update guide [I]: MOVE EFFECT, PATCH NAME, BATTERY TYPE, ECO, AUTO SAVE,
  PRESELECT, USB AUDIO, EXTERNAL PEDAL, HELP. Item names are bitmaps, so the remaining
  item-to-routine mapping is [?].

## 5. Looper and rhythm in the UI
- LOOPER and RHYTHM are built-in pseudo-effects with parameter tables like ZD2 effects [V tables, I role]:
  mono looper (OnOff, MONO-LP, Time, Undo, Stop) at c0268B30, stereo looper (OnOff, STEREO-LP, Time,
  Undo, Stop) at c0268C80, rhythm (OnOff, Rhythm, PATTERN, Count) at c0268DD0.
- Looper status texts FADE OUT, FINISH, ODUB, PLAY, STOP, PRECOUNT, NO_DATA: FUN_c02160c0 [V].
- Rhythm: about 70 patterns, each a name and a drum-sample list (Kik1.raw, Snr1.raw, HHC.raw, ...),
  table from c026F194; GUIDE and Metro/Metro3/4/5 are click patterns [V].

## 6. Coverage and remaining unknowns
Confirmed [V]:
- Display: 160x128 1-bpp panel, ST75256-style controller on SPI (CS GPIO 91, D/C GPIO 92), init
  sequence, contrast command and default, main + blinking-overlay framebuffers, dirty-page flush, the
  drawing primitives and six fonts.
- Input: event codes, post/fetch path, translation, long press (1000 ms) and auto-repeat (1000 ms then
  150 ms), MainApp loop, popup-aware dispatcher, five modes with enter routines and key tables,
  knob-push routing incl. MENU -> mode 3 and footswitch hold -> TUNER (mode 4), overlay mechanism.
Inferred [I]: key order of MEMORY/SCROLL and knob numbering (scan bits plus behaviour), mode 2's
purpose, overlay meanings other than 0x0C, ST75256 as the exact part.
Not yet done [?]:
- Encoder decoding: the scan stub returns 0; where knob steps are produced (1msTask,
  SwitchNrmlSpdRead or a GPIO interrupt) is not traced.
- UpdateUI and PopUpTimeCounter task bodies and the per-overlay draw dispatch.
- Per-screen drawing (HOME, parameter view, effect chain, .ZIC icon placement) and knob-to-parameter
  paging for effects with more than 4 parameters.
- Full menu item list with settings ranges; mode 2's exact identity; overlay IDs other than those above.


## 7. Second pass: knob encoders, key scan and task table [V unless noted]

### Task table
SYS/BIOS static task records at c0288100, stride 0x5C, in the order of the task-name strings:
| Task | Function | Task | Function |
|---|---|---|---|
| MainApp | c01e4ee8 (loop FUN_c01e4e4c) | RepeatEventHandler | c0208780 |
| SendUSB_MIDI | c021daa0 | PopUpTimeCounter | c0216ec0 |
| UsbMidi | c021dbb8 | RhythmService | c0236580 |
| UpdateUI | c01f29e0 | LooperUI | c01f45a0 |
| QFuncService | c0227da8 | AD | c022e200 |
| 1msTask | c02917a0 (second code area) | PreLoad | c02246a4 |
| TunerService | c0231900 | DataStore | c0238be0 |
| SwitchNrmlSpdRead | c02907c0 (second code area) | LooperAudioEv | c0236500 |
| | | AudioProcess | c0294384 (third code area) |
Code areas: main c01AE2E0-c023A620, second c028EEA0-c0291E00 (disassembled to work/code2.dis),
third c0291E00-c0294A80 (work/code3.dis). Ghidra missed several functions in the second area.

### Knob encoders (four quadrature encoders, read by polling)
- Decoder FUN_c0294400, called at the end of the per-block audio routine (c0294374), i.e. once per
  16-sample block, about every 0.36 ms. It reads two GPIO pins per knob through the read-pin
  callback (table c0275688 = {FUN_c0290eb8 read pin, FUN_c0291d20 add step}, reached via the call
  veneer c02379b0 with an index in B2):
  | Knob | Pins (B, A) | state = (B << 1) \| A |
  |---|---|---|
  | 0 | 83, 42 | |
  | 1 | 24, 18 | |
  | 2 | 0, 28 | |
  | 3 | 4, 1 | |
- Per knob a 6-bit history (three 2-bit states) is kept at c0296338[k]; on each change it is shifted
  and compared: 0x38 or 0x07 -> +1, 0x0B or 0x34 -> -1 (one step per detent). Current and previous
  raw states at c0296348 / c0296358.
- FUN_c0291d20(knob, delta) adds the step to the counter array c02963B0[4].
- SwitchNrmlSpdRead task (FUN_c02907c0, 16 ms loop): for each knob with a non-zero counter, posts
  event 0x13 + knob (FUN_c0235020 -> FUN_c0291c80), or clears the counter silently while the
  suppress flag c02963CC is set. The UI fetch (FUN_c021422c) reads and clears the counter with
  FUN_c0235054(knob, 1) and attaches it to the event as the step count.
- The same task also polls GPIO 17, 84 (power source, FUN_c0225bc0 / FUN_c02327c4 on change) and the
  pin read by FUN_c0290f54 (GPIO 88, FUN_c022a44c on change).
- FUN_c0290d74, earlier taken for the encoder reader, only zeroes a word during key-scan init.

### Key scan
- FUN_c0290ac4 (second code area), called from the 1msTask loop (FUN_c02917a0): reads the 9-key
  bitmask with FUN_c02908c8, compares with the stored state at c02962A4 (masks at c02962CC/D0 from
  FUN_c02260c0 select which keys are active per mode), debounces using the per-key timestamps at
  c0296280 (20 ms threshold seen at c0290aa8), and posts the press/release events.

### Side finding for the audio analysis
The per-block audio routine (c02942F4-c0294330) loops over 6 entries and calls each through the
veneer c0238CE0 with the target in B31: this is very likely the effect-kernel caller per slot [I].


## 8. MENU item list (second pass) [V structure; V/I names]
- FUN_c0203108(item) (item 0-30) calls a per-item routine via table c0294F68; each routine returns a
  36-byte item descriptor (c028B3CC-c028B804): {item id, small label bitmap 60x32 (2-line name),
  0 / alt, large picture bitmap, key handler, enter, draw, exit, update} [V].
- Names were read by rendering the label bitmaps (tools/ui_bitmaps.py; sheet notes/ui_bitmaps/menu_small.png)
  and cross-checked against the handler addresses of the settings routines in system.md [V where both agree].

| Item | Routine | Descriptor | Label (bitmap) | Setting / global field |
|---|---|---|---|---|
| 0 | c0220b38 | c028B480 | none (hidden) | handlers c0220a00..; service item [?] |
| 1 | c0208750 | c028B3F0 | none (hidden) | handlers c0208590.. [?] |
| 2 | c0239840 | c028B798 | picture only | [?] |
| 3 | c022e750 | c028B7BC | USB AUDIO | MONITOR BALANCE (0-100, not saved), RECORDING GAIN f8 (0-30), USB AUDIO mode (not saved) |
| 4 | c02353c8 | c028B60C | BACKLIGHT | f17 NORMAL/BRIGHT = backlight palette brightness [V] (notes/backlight_color.md) |
| 5 | c0232c10 | c028B630 | CONTRAST | f4 (4 bits, default 5) -> lcd_set_contrast |
| 6 | c02317e4 | c028B774 | AUTO SAVE | f3 (0/1) |
| 7 | c0223fcc | c028B7E0 | VERSION | read-only (SYSTEM / PRESET / BOOT / CHECKSUM) |
| 8 | c0239820 | c028B5A0 | (two small bitmaps, no handlers) | non-selectable entry [?] |
| 9 | c01f108c | c028B3CC | PATCH NAME | patch name editor (alphabets c0272C30 / c0273120) |
| 10 | c0201648 | c028B4A4 / c028B4C8 | COPY PATCH / SAVE PATCH | patch store (one routine, two descriptors) |
| 11 | c0221110 | c028B6E4 | OUTPUT | two-way choice with SCROLL left/right = f27 [I]; re-runs slot order |
| 12 | c0220844 | c028B4EC | FACTORY RESET | confirm -> FUN_c022c1d4 |
| 13, 15 | - | - | empty (phase 8E uses 15 for LIGHT COLOR, notes/backlight_color.md) | |
| 14 | c01fa854 | c028B6C0 | MOVE EFFECT | effect order in the chain |
| 16 | c02313ec | c028B57C | ECO MODE | f5 (0/1) |
| 17 | c0210718 | c028B45C | REVERT PATCH [I reading] | reload the stored patch |
| 18 | c0209db4 | c028B438 | NEW PATCH | |
| 19 | c0217c10 | c028B414 | ERASE PATCH | |
| 20 | c0230120 | c028B72C | START-UP | "Show OUTPUT SETTING at start-up": f28 [V getter use] |
| 21 | c0233dcc | c028B5C4 | EXTERNAL PEDAL | f7 (0/1) |
| 22 | c02316e4 | c028B708 | PRESELECT | f6 (0/1) |
| 23 | c0235328 | c028B534 | BATTERY TYPE | f16 (ALKALINE / Ni-MH / LITHIUM) |
| 24 | c0232d00 | c028B678 | OUTPUT VOLUME | f0 (0-100) |
| 25 | c0233d00 | c028B510 | BPM | f1 (tempo) [I] |
| 26 | c022c6e0 | c028B558 | USB BUS POWER | f29 (USB CONNECT power choice) [I] |
| 27 | c02314d0 | c028B5E8 | HELP | help pages |
| 28 | c02315ec | c028B654 | LIBRARY SOUND [I reading] | [?] (f30 is a candidate) |
| 29 | c0232de0 | c028B69C | USB MIDI CH | f31 (0 = OMNI, 1-16) |
| 30 | c022c850 | c028B750 | R OUT POSITION | per patch (chain tap), not global |
Ranges and defaults for the fields: table c0289C60 (system.md section 2).

## 9. Overlay bits and their drawers (second pass) [V mapping, V/I names]
UpdateUI task (FUN_c01f29e0) pends on its event, then per layer FUN_c01f2880(mask): layer-0 redraw
(FUN_c01b38f4 clear, FUN_c01f2164 base screen per mode, FUN_c01f21a4 overlays), then FUN_c0239780 flush.
FUN_c01f21a4 tests the overlay mask (FUN_c0291d60) in priority order and calls one drawer:
| Bit | Drawer | Content (from rendered bitmaps / strings) |
|---|---|---|
| 1 | c01dba54 | [?] |
| 3 | c01db788 | [?] |
| 4 | (flag) | toggles FUN_c020ee54 / FUN_c020ee20 (indicator) [?] |
| 6 | c01db86c | left scroll arrow |
| 7 | c01db8e4 | right scroll arrow |
| 8 | c01db7b8 | small right arrow |
| 9 | c01dae60 | "OUTPUT" window (OUTPUT setting popup) |
| 10 | c01da62c | full-width framed box (uses overlay 5 state) [?] |
| 11 | c01db98c | two small icons (box / play) [?] |
| 12 | c01d8b40 | parameter edit view (overlay 0x0C) |
| 13 / 14 | c01dac8c(1/0) | patch number with "%03d" (patch select) [I] |
| 15 | c01db6a4 | [?] |
| 16 | c01db604 | "OUTPUT" / "NEXT" / "EFFECT" |
| 17 | c01dac34 | "PATCH MEMORY RECALLED" |
| 18 | c01db204 | "NEW PATCH MEMORY CREATED" |
| 19 | c01db180 | "No blank patch / Please erase / a patch." |
| 20 / 21 | c01db9b0(1/0) | USB CABLE ("Data OK." / "No data support.") |
| 22 | c01db760 | "EDITED" badge |
| 26 | c01da598 | [?] |
| 27 / 28 | c0228af8 / c0228a40 | wide arc/bar graphics (level or tempo display) [?] |
| 29 | c01dabf4 | "PROCESS OVERFLOW" (DSP budget exceeded) |
| 30 | c01db790 | 160x20 header bar [?] |
Rendered sheet: notes/ui_bitmaps/sheet1.png. Per-mode base drawers via table c02956E8.


## 10. Corrections and additions (second pass)
- Set-mode arguments: on C674x the instruction in parallel with CALLP (the "||" line after it) belongs
  to the call, so several arguments in the first pass were wrong. Corrected [V]:
  FUN_c01d1648 -> 0, FUN_c01d7424 -> 3 (MENU, e.g. at start-up), FUN_c01d9b64 -> 4 (TUNER),
  FUN_c01da300 -> 2, FUN_c01e3e28 -> 0, FUN_c01e4630 -> 4 (TUNER), FUN_c01efe48 -> 2,
  FUN_c0201a84 -> 0, FUN_c0203660 -> 3 (MENU), FUN_c0209ad8 -> 0, FUN_c02205e4 -> 0,
  FUN_c01e7228 / FUN_c01e730c -> saved previous mode.
- Mode 2 = effect-type browser for the selected slot [I, strong]: FUN_c01da300 reads the selected slot
  (FUN_c01d900c), finds its current effect's position in the installed-effect list (FUN_c01e8970,
  FUN_c01f6460), stores that as the browser's start position and switches to mode 2. Its key handler
  steps MEMORY +/-10 and SCROLL +/-1 with auto-repeat; exits return to the previous mode.
  Mode 1 is therefore not the effect library: no caller sets mode 1 through FUN_c01d6b50, so how it is
  entered and what it shows remain [?]; its handler FUN_c0201e8c also steps lists (FUN_c01cadcc +/-1,
  FUN_c01cb5b0 +/-10).
- Knob numbering [V/I]: knob index k (0-3, left to right) = key group B index k = push GPIO 38, 27, 3, 35
  (ADD + MENU at power-on = indices 0 and 3, confirmed on the unit). In the HOME knob-push handler
  FUN_c01e490c, index 2 is compared explicitly and calls FUN_c01da300 (LIBRARY -> mode 2) [V]; the path
  with the 270 DSP-budget check (FUN_c01d978c) and FUN_c02117c0 is ADD (index 0) [I]; the path with
  FUN_c01f1718 / FUN_c020e108 / FUN_c020dc14 is DELETE (index 1) [I]; index 3 is MENU (FUN_c01e47c0) [V].
  So knob 1 ADD, knob 2 DELETE, knob 3 LIBRARY, knob 4 MENU, as printed on the panel.
- Knob turn pins (section 7) are listed in the same index order [I].


## 11. Parameter view and paging [V unless noted]
- Overlay bit 12 (id 0x0C) drawer FUN_c01d8b40 -> FUN_c01d88a0(layer, slot, style).
- Layout: 4 parameter columns per page. Column k shows the parameter record at
  FUN_c01cd760(slot, first + k), stepping 0x38 bytes per column, i.e. the effect's 56-byte parameter
  records from its .ZD2 parameter table. first = FUN_c01d6344(...) (base 2: skips the OnOff and
  effect-type entries) + the page offset FUN_c01ef3a0(). Drawing stops when the effect's parameter
  count (FUN_c01cd95c + FUN_c01cd794) is reached.
- Column drawers: FUN_c01d7da4 (knob-style value) or FUN_c01d79d4 (alternate style when
  FUN_c01cd428(slot) is set, matching the graphic-EQ effect class) [I for the class link].
  The column with the edit focus (overlay 5 state, FUN_c020e180, column = value & 3) is drawn last.
- Paging: while the parameter view is open, SCROLL left/right (events 6/8 and repeats 0x1B/0x1C) are
  consumed by FUN_c01d9160 -> FUN_c01ef5e4 (page step) instead of selecting another effect; other keys
  close the view. Knob k turns edit the parameter in column k of the current page (FUN_c01d9ba4) [I].
- Effects with more than 4 editable parameters therefore show pages of 4; the page indicator and
  arrows are the scroll-arrow overlays (bits 6-8) [I].
- Not traced: the HOME base screen drawer (per-mode table c02956E8 -> FUN_c01f2b74) and the effect-chain
  and .ZIC icon placement on it.

## 12. Second-pass summary: confirmed / inferred / unknown
Confirmed [V]:
- Knob encoders: polled quadrature decode FUN_c0294400 once per audio block (~0.36 ms), pins
  (42,83) (18,24) (28,0) (1,4), 6-bit history, +/-1 per detent, counters c02963B0, posted as events
  0x13-0x16 by the 16 ms SwitchNrmlSpdRead task; key scan FUN_c0290ac4 in the 1 ms task; full task table.
- MENU: 31 item slots, descriptors with label/picture bitmaps and handlers; 25 items named by their
  rendered labels and tied to global-settings fields where the handler addresses agree.
- Overlay draw dispatcher with the bit -> drawer map; PROCESS OVERFLOW, EDITED, OUTPUT, USB CABLE,
  patch-memory popups identified; parameter view layout and 4-per-page paging.
- Corrected set-mode arguments; LIBRARY knob (index 2) -> mode 2.
Inferred [I]: mode 2 = effect-type browser; ADD/DELETE paths for knobs 0/1; BACKLIGHT = f17, OUTPUT = f27,
BPM = f1, USB BUS POWER = f29; a few label readings (REVERT PATCH, LIBRARY SOUND).
Unknown [?]: what mode 1 is and how it is entered; menu items 0-2 and 8; overlays 1, 3, 10, 11, 15, 26,
27, 28, 30; HOME base-screen, chain and icon drawing; PopUpTimeCounter task internals (FUN_c0216ec0);
exact meaning of the 0x1D-0x23 system events.
Side finding for the audio analysis: per-block effect-kernel calls in the loop at c02942F4 (veneer c0238CE0).


## 13. Final wave: base screens [V unless noted]
Base-screen drawer FUN_c01f2100(layer, mode) -> table c0295760:
| Mode | Drawer | Content |
|---|---|---|
| 0 HOME | FUN_c01f20a8 -> FUN_c01fba60 -> FUN_c01fba24 | chain view FUN_c01fb698, indicators FUN_c01fb940, optional FUN_c020d6a4 |
| 1 | FUN_c0212330 -> FUN_c02122b0 | patch-memory list (see below) |
| 2 | FUN_c01f2058 | effect-type browser |
| 3 | FUN_c01f2048 | MENU |
| 4 | FUN_c01f1ff8 | TUNER |
- When the USB-mode flag (FUN_c0222294) is set, HOME and mode 1 draw FUN_c0237a40 instead: a large
  88x67 USB symbol (bitmap c02608E0) [V].
- FUN_c01fb698 (HOME/chain) draws "SELECT EFFECT" (130x21, c0268148), "PUSH" (c0271EC8), "LIBRARY" /
  "MOVE" labels (c02718B0, 56x17/21) and a separator (c0271BC0): the empty-slot hint
  "SELECT EFFECT - PUSH LIBRARY", plus "MOVE" for reordering [V bitmaps; I for when each is shown].
  Sheet: notes/ui_bitmaps/home.png.

### Mode 1 = patch-memory list [V content, ? entry]
- FUN_c01cadcc(step) takes the current patch (FUN_c0224098), wraps the target with FUN_c01d6860 into
  0-99, plays a 4-frame scroll animation of the list (FUN_c0212208 + FUN_c0211f10 + flush per frame,
  timed by FUN_c01cad2c) and loads the patch (FUN_c021242c). FUN_c01cb5b0 does the +/-10 jump. Its key
  handler: SCROLL +/-1, MEMORY +/-10, footswitch confirms.
- How mode 1 is entered was not found (no FUN_c01d6b50(1) call; it may be reached via the saved
  "previous mode" path) [?].
- On HOME, MEMORY down/up call FUN_c01d9a34(+/-1, FUN_c01fc1b0(), ...): with that flag set (PRESELECT [I])
  the target patch is only shown (overlay via FUN_c020dd84) and confirmed later; otherwise it is loaded
  at once (FUN_c0224000 / FUN_c022414c). Patch numbers wrap 0-99 (FUN_c0204d30) [V].


## 14. Final wave: tuner screen, remaining overlays, timers
### Tuner screen (mode 4) [V]
- Base drawer FUN_c01f1ff8 -> FUN_c020762c:
  - scale: 160x50 bitmap c025C9E8, a -50 ... +50 cents dial (FUN_c02073e0);
  - needle: FUN_c0207404(layer, needle, 5) draws a 5-line-wide needle using a 101-entry coordinate
    table in RAM at 0xC01A2E88 (16-byte entries, index = smoothed needle value + 50, computed at
    start-up), from the dial point down 7 pixels;
  - note / string name: FUN_c0207224 (note index at c028BC94, name strings near c02753D7) and
    FUN_c02073a8 (flat / in-tune / sharp state at c028BC98, symbol bitmap c0274568 via FUN_c0207380);
  - two horizontal rules at y = 103 and 105 (FUN_c01b3a44);
  - bottom info line FUN_c02074cc: up to 3 text fields produced by a function table at c028BAA0
    (enable flags at c028BA60), e.g. tuner type and calibration [I];
  - FUN_c0207604 sets the front LED pattern: 7 when the deviation is 0 (in tune), else 8 (FUN_c022e780).
- FUN_c01eeee8 is not a drawer: it is the needle smoother (fixed-point one-pole on the needle value,
  coefficients at c0275748 / c027574C, result c028BC9C), reset when the note changes. The type logic
  (FUN_c01eef94) clamps the needle to 53 positions (0-52, 26 = in tune) per tuner.md.
- Sheet: notes/ui_bitmaps/sheet_final.png.

### Remaining overlays, rendered [V bitmap, I meaning]
| Bit | Drawer | Bitmap | Reading |
|---|---|---|---|
| 30 | c01db790 | c0252E78 160x20 | rounded header frame with dashed underlines: text-entry field (PATCH NAME edit) [I] |
| 27 / 28 | c0228af8 / c0228a40 | c025C548 103/130x17 | bracket with return arrow: insertion / move marker in the chain (MOVE EFFECT) [I] |
| 26 | c01da598 | c0274BE0 | note symbols with up/down arrows: tempo/BPM change indicator [I] |
| 11 | c01db98c | c026E4A0 22x46 | small box icon and play arrow [?] |
| 1, 3, 10, 15 | c01dba54, c01db788, c01da62c, c01db6a4 | - | not identified [?] |

### Menu items 0-2 and 8
- Items 0 and 1 have descriptors without label or picture (handlers c0220A00.. and c0208590..): hidden
  entries not shown in the list [I]. Item 2 has only a picture (c025D250) [?]. Item 8's two small bitmaps
  (c02721A8 / c02720D8) contain "EXIT" plus a USB symbol and it has no handlers: the menu's EXIT entry [I].

### PopUpTimeCounter task (FUN_c0216ec0) [V]
- 64 ms loop. Takes the UI lock (B14+349 handle), walks 31 overlay slots of the timer block at c0296100
  (per-slot flags and remaining-time words), decrements active timers and clears the overlay bit when
  a timer expires, then requests a redraw. This is the expiry side of FUN_c020dbf0 (show overlay for N ms).

## 14b. Red LED (2026-12-22, from notes/gr_meter.md section 2) [V code, D behaviour]
- The red LED between the MEMORY switches is GPIO 25, on/off only (no PWM). `c0225c84(0, on)` writes it.
- Wanted state = bit 0 of byte c02962e0, set by `c021d820(0, bit)` from the same screen routines that set the
  backlight (c01f2594, c01f2610, c01f26c8, c01f27e4, c0221244, c0221274, c022128c).
- The periodic `c021d734` (every >= 16 ticks, called from c02917b8) runs the blink table c02962e8 (`c021e520`,
  16-byte entries, type 2 = blink [I]) and writes GPIO 25 when the state changes.
- Behaviour seen by the user: shows the selected effect's on/off; blinks at the tempo while the SFX BPM effect is
  selected.

## 15. Final summary: confirmed / inferred / unknown
Confirmed [V]:
- Display controller, framebuffers, flush, primitives, fonts; input events, encoders (pins, decoder,
  timing), key scan, repeat/long press; task table; UI modes and their enter/key/draw routines;
  overlay mechanism, draw dispatcher, timed expiry (PopUpTimeCounter).
- Screens: HOME chain view and empty-slot hint, USB-mode screen, patch-memory list (mode 1),
  effect browser (mode 2), MENU with 25 named items and their settings fields, TUNER drawing
  (dial, 101-position needle table, note/state, LED), parameter view with 4 parameters per page.
Inferred [I]: mode 2 = effect-type browser; ADD/DELETE knob paths; several overlay meanings
(patch-name field, move marker, BPM indicator, EXIT entry); the PRESELECT link in HOME patch change.
Unknown [?]: how mode 1 is entered; overlays 1, 3, 10, 11, 15; menu item 2; the exact layout of the
6-slot chain and where .ZIC effect icons are decoded and blitted (not reached in this pass: the HOME
drawer's chain routine FUN_c01fb698 only showed the hint bitmaps); battery/BPM indicator placement on HOME.
