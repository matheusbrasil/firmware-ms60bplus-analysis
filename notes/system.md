# MS-60B+ firmware 1.20 - system, settings and MIDI (static analysis)

Static analysis of the main firmware decompile (fw_clean.c, code.dis, fw.lst) and the flash dump
(pedal/flash_a.bin). Nothing was sent to the pedal. Tags: [V] read from code/bytes, [I] inferred, [?] unknown.
Names proposed for functions are in names_system.tsv.

## 1. Settings store API [V]
- Store = two-bank EEPROM emulation (see patch_format.md): bank table c028BAF0, sizes c02970D8
  (104 variables: ids 0-99 patches 848 B; id 100 = 24 B; 101 = 4 B; 102 = 4 B; 103 = 300 B).
- FUN_c01ec404(id, buf) = read current copy (address cache 11F032B0[id]; returns 2 not mounted, 4 bad id, 5 never written).
- FUN_c01ec298(id, buf) = append new copy (compacts via FUN_c01ec064 when the bank is full).
- FUN_c01ec4e4 = mount at boot; FUN_c01ecfa4 = erase both banks and re-format (called from startup FUN_c0221d10).
- Writes are not done by UI code directly: FUN_c0238ba0(code) posts a byte to the DataStore task's mailbox
  (_DAT_c02969d4); the task calls the writer. [V] post; [I] task body.
- Note: the directive called them ids 101-104; in the firmware they are ids 100-103.

## 2. Global settings record (id 100, 24 bytes) [V]
Bit-packed, LSB-first, 34 fields with widths from the firmware's table at c026E280; unpacked by
FUN_c0222c40 into 34 words at RAM 11F03F40 (FUN_c01fc488 reads id 100; FUN_c01fc608 loads at boot,
then forces field 2 from c0289C88 (=0) and copies the 0x88-byte block to c01ACF50). 172 of 192 bits used.
Decoder: tools/sys_settings.py. Setters are FUN_c01fbXXX (store the word), getters FUN_c01fc2XX;
"set and save" wrappers FUN_c0227xxx call the setter and then FUN_c020eXXX (queue the store write).

| # | bits | RAM word | Meaning | This pedal | Basis |
|---|---|---|---|---|---|
| 0 | 7 | 11F03F40 | OUTPUT VOLUME (0-100) | 100 | [V] getter c01fc328 used by menu FUN_c0232c6c ("OUTPUT VOLUME") |
| 1 | 8 | 11F03F44 | global tempo, BPM | 120 | [I] value/width; no direct accessor found |
| 2 | 1 | 11F03F48 | slot-order mode (6-entry map c028B158 when 0) | 0 | [V] FUN_c01fc0d0; forced from c0289C88 at load |
| 3 | 1 | 11F03F4C | AUTO SAVE | 0 (was 1) | [V] menu FUN_c0231700 -> wrapper c0227934; SysEx 64 20 00 64 0F; changed 1->0 when Auto Save was turned off |
| 4 | 4 | 11F03F50 | CONTRAST | 5 | [V] menu c0232b68 -> c02278ec; getter used by display driver c0233c18; SysEx sub 0x14 path |
| 5 | 1 | 11F03F54 | ECO MODE | 1 | [V] ECO menu c0231300 -> c0227818; SysEx sub 0x1E |
| 6 | 1 | 11F03F58 | PRESELECT | 0 | [V] menu FUN_c0231600 -> c0227888; SysEx sub 0x1F |
| 7 | 1 | 11F03F5C | EXTERNAL PEDAL (0 off / 1 on) | 0 | [V] read by the EXTERNAL PEDAL screen (c0233d64) and pedal-effect slot checks (section 12) |
| 8 | 8 | 11F03F60 | USB audio RECORDING GAIN (0-30) | 15 | [V] menu row c028AD58; SysEx sub 0x12 (c022782c) |
| 9 | 2 | 11F03F64 | tuner output BYPASS/MUTE | 1 | [V] SysEx sub 0x10 -> c0227750; [I] meaning (zoom-explorer: 10 = tuner bypass mode) |
| 10 | 5 | 11F03F68 | tuner CALIB (430 + v Hz) | 10 = 440 Hz | [V] SysEx sub 0x0C -> c0227774; [I] offset |
| 11 | 4 | 11F03F6C | tuner type (CHROMATIC/BASS/...) | 0 | [V] sub 0x0D -> c0227740; [I] meaning |
| 12 | 2 | 11F03F70 | flat tuning | 0 | [V] sub 0x0E -> c0227764; [I] meaning |
| 13-15 | 7 each | 11F03F74-7C | global output EQ Lo / Mid / Hi (0-100) | 50, 50, 50 | [V] menu rows c028AB58 (labels Lo/Mid/Hi) |
| 16 | 2 | 11F03F80 | BATTERY TYPE (0-2: ALKALINE / Ni-MH / LITHIUM) | 0 | [V] getter c01fc294 picks the threshold row in battery_level_update c0229670; [I] order of names |
| 17 | 2 | 11F03F84 | BACKLIGHT brightness: 0 NORMAL / 1 BRIGHT (palette c0267e30 / c0267ca0) | 0 | [V] menu id 4, FUN_c022e780 (notes/backlight_color.md) |
| 18 | 7 | 11F03F88 | phase 8E/8E2 only: LIGHT COLOR (0 AUTO, called DYNAMIC in 8E; 1-10 fixed colour); dormant in stock 1.20 | 0 | [V] build/ledcolor8e (notes/backlight_color.md) |
| 19-25 | 1-7 | 11F03F8C-A4 | dormant in 1.20 (no reader/writer except pack/unpack/reset); ranges fit rhythm/looper | 0,0,80,0,1,0,80,1 | [V] unused; [I] purpose |
| 27 | 1 | 11F03FAC | two-way option toggled with SCROLL left/right; re-runs slot order | 1 | [I] FUN_c0220e8c / FUN_c022102c |
| 28 | 1 | 11F03FB0 | OUTPUT SETTING (AMP/LINE) | 1 | [V] getter used by menu FUN_c0230074 ("OUTPUT SETTING") |
| 29 | 1 | 11F03FB4 | USB CONNECT power choice (USB bus power); drives GPIO 0x4E | 0 | [V] set by USB CONNECT pop-up FUN_c022c580 and by FUN_c01d7488 from GPIO17/84; read by update arm via FUN_c01fc36c |
| 30 | 1 | 11F03FB8 | ? read by c0223218 | 0 | [?] |
| 31 | 5 | 11F03FBC | USB MIDI CH (0 = OMNI, 1-16) | 0 | [V] getter c01fc310 used by menu FUN_c0232d2c (strings "USB MIDI CH", "OMNI") |
| 32-33 | 27, 32 | 11F03FC0-C4 | reserved / zero | 0 | [?] |

Other variables: id 101 = current patch number (96 on this pedal, read by FUN_c01e9434 at boot), id 102 = never
written, id 103 = 300-byte block read by FUN_c022b620 (all zero here) [V read; ? meaning].

## 3. Settings SysEx sub-commands (F0 52 00 6E 64 20 00 64 <sub> <value...>) [V]
Dispatcher at c01e3f..c01e4430 (index code at c01e4040): sub 0-18 -> table c0294C88[sub];
sub 20-25 -> c01e4150; sub 30-70 -> table c0294CD4[sub-30]; sub 110 (0x6E) -> c01e40a0 (delete effect);
anything else -> c01e4430 (ignored). Handled subs: 0,1,2,4,7,8,9,12-18,20-25,30,31,40,41,50-61.
Mapped so far: 0x0C calib, 0x0D tuner type, 0x0E flat tuning, 0x0F auto save, 0x10 tuner bypass/mute,
0x12 field 8, 0x14.. contrast group, 0x1E eco, 0x1F preselect, 0x6E delete effect.

## 4. MIDI reception: what the pedal acts on [V unless noted]
- One byte parser, FUN_c021576c (running status, per-status byte counts), with two instances:
  - USB MIDI: state struct at c0183E54, set up by FUN_c021dd68.
  - second source: state at c01811F4, set up by FUN_c0235178, fed by the stub at c02351CC. Most likely
    Bluetooth LE MIDI: the firmware has a g_MbxId_BleMsg mailbox [I; the caller of c02351CC is indirect].
- Callback slots in the state struct: +0x2C1C + 4*(status>>4 - 8) for channel messages, +0x2C38 SysEx,
  +0x2C3C clock (F8), +0x2C4C transmit. System real-time/common handlers: table at c02953D4 indexed by status
  (F0 c0215A96, F7 c02159FA, F8 c02159D4, FA c02159AC, FB c0215984, FC c0215958, F6 c0215A82).
- Registered callbacks (both instances): Control Change, Program Change and SysEx (Zoom dispatcher c021CCE0)
  only. No note, aftertouch, pitch-bend or clock callback is installed, so MIDI clock/start/stop and notes are
  ignored. USB instance also registers the transmit routine FUN_c021dd00 (chunks of at most 1024 bytes).
- Channel filter (USB only): handlers LAB_c021daf0 (PC) and LAB_c021db48 (CC) compare the message channel
  with USB MIDI CH (getter c01fc310; 0 = OMNI) and a global mode flag (FUN_c0222288 -> _DAT_c02965AC, most
  likely the editor/PC mode set by SysEx 52/53) before calling the common handler [V calls; I exact predicate].
  The second (Bluetooth) instance calls the common handlers without a channel check [V].
- Control Change, FUN_c021cfc0: only CC 0 (Bank Select MSB, stored at state+0x2C00) and CC 32 (Bank Select
  LSB, state+0x2C04) are used; every other CC number is ignored. There is no CC map for effect parameters.
- Program Change, FUN_c021cf54: bank = LSB if set, else MSB (if only MSB was sent), combined as LSB + 128*MSB;
  patch = program + 10*bank; if patch < 100 it calls FUN_c01c1378(0xFF, 0, patch) = recall patch. So PC 0-99
  (bank 0) selects patches 1-100 directly, and Bank Select steps in groups of 10.
- MIDI output: SysEx replies through the +0x2C4C transmit routine and the SendUSB_MIDI task
  (g_MbxId_MidiUSBTx). No evidence of PC/CC/clock being transmitted. [I]

## 5. Power, battery and ECO auto-off
- Battery level [V]: FUN_c0234da0 reads a 10-bit converter over SPI (chip select by GPIO through
  FUN_c0290ea8, SPI lock _DAT_c0296960) and returns the top 8 bits; same routine as the bootloader's
  FUN_c0336100. A loop that sleeps 100 ms (code around c022e204-c022e244) feeds it to FUN_c0229670.
- FUN_c0229670 maps the reading to a level with hysteresis, using the BATTERY TYPE setting (field 16,
  getter c01fc294) to pick a row of two threshold tables (down c02727D0, up c0272830, 4 words per type).
  Only the first threshold per type is real (others 0xFF), so the level is effectively low / ok:
  type 0: low at <= 105, ok above 110; type 1: 126 / 131; type 2: 136 / 141 (raw 8-bit units). [V]
  Types per menu strings: ALKALINE, Ni-MH, LITHIUM (c02743D0) [I order].
- Side flags from the same reading [V]: _DAT_c0296798 = reading < 10 (no battery / empty);
  _DAT_c029679c = reading > 140 (0x8C). The update-arm check FUN_c022978c accepts external power or this
  flag, matching the bootloader's own 0x8D threshold.
- Power source [V code, I meaning]: GPIO 17 (FUN_c0290f04 returns 1 when low) and GPIO 84 (FUN_c0290fb8)
  are the external-power detects. FUN_c0229640 reports level 4 ("external power") when GPIO17 is low and
  field 29 is 0, or GPIO84 is low. FUN_c01d7488 sets field 29 at boot from the same pins.
- ECO auto-off [V]: ECO MODE (field 5) enables software timer 10 (FUN_c0208ab8 -> FUN_c02089a8(10, on)).
  Timer table c028A5C0 (11 timers, 32 bytes each): timer 10 reload = 36,000,000 ticks = 10 hours at the
  1 ms tick [I tick]. FUN_c0225a40 disables timer 10 when GPIO17 shows external power, so auto-off only
  applies on battery [I]. Expiry handler pointers c026FD34/c026F4F8/c026F400/c026F47C [?].

## 6. Settings ranges and factory defaults [V]
Table c0289C60, 34 rows of {min, max, default, count}; used by FUN_c01fc6c4 (reset) and clamping.
f0 OUTPUT VOLUME 0-120 def 100 | f1 tempo 40-250 def 120 | f2 slot-order mode 0-1 def 0 | f3 AUTO SAVE 0-1 def 1 |
f4 CONTRAST 1-13 def 8 | f5 ECO 0-1 def 1 | f6 PRESELECT 0-1 def 0 | f7 ? 0-1 def 0 | f8 ? 0-30 def 15 |
f9 tuner out BYPASS/MUTE 0-1 def 0 | f10 CALIB 0-20 def 10 (430-450 Hz, 440) | f11 tuner type 0-6 def 0 |
f12 flat tuning 0-3 def 0 | f13-f15 0-100 def 50 each | f16 BATTERY TYPE 0-2 def 0 | f17 ? 0-1 def 0 |
f18 0-64 def 0 | f19 0-2 def 0 (3 choices: looper stop mode INSTANT/FINISH/FADE OUT? [I]) | f20 0-100 def 80 |
f21 0-1 def 0 | f22 0-1 def 1 | f23 0-67 def 0 (68 choices: rhythm pattern? [I]) | f24 0-100 def 80 |
f25 0-1 def 1 | f26 0-0 | f27 0-1 def 1 | f28 OUTPUT SETTING 0-1 def 1 | f29 power state 0-1 def 0 |
f30 0-1 def 0 | f31 USB MIDI CH 0-16 def 0 (OMNI) | f32-f33 unused.
Fields 18-25 are written only through setters (no getter by name): most likely rhythm/looper state saved
with the globals (pattern, level, stop mode, precount) [I]; the Rhythm/Looper analysis should confirm.

## 7. Factory reset [V]
Menu FACTORY RESET (FUN_c02205e4, strings at c0273C00, "Are you sure?") -> FUN_c022c1d4(0, 1, 0):
1. FUN_c022c168: for patches 0-99, FUN_c0236400(n) returns the factory image in model data
   (0x32A00 + n*0x350 in flash) and FUN_c01e8d50 writes it as patch n.
2. FUN_c01fc6c4(0): all 34 settings back to the defaults above, EXCEPT CONTRAST, which mode 0 keeps;
   then FUN_c01fc428 (pack, queue store write of id 100) and FUN_c01fc608 (reload).
3. FUN_c01e8990(0), FUN_c022b5b4 (resets id 103 block [I]), FUN_c01ec358 (store flush [I]).
4. FUN_c01d7488 (re-read power state), current patch reloaded from id 101 (FUN_c01e9434), UI redrawn.
The screen then waits (1 s minimum, then 2 s) and restarts the UI. Installed .ZD2 effect files and the
file system are not touched by factory reset (no file-system calls in this path) [V].
Separately, at startup FUN_c0221d10 can call FUN_c01ecfa4, which erases and re-formats both store banks
(condition not decoded) [V call; ? condition].

## 8. Per-model data region 0x032000-0x067FFF [V]
Loaded to RAM c007E000 (0x35FF0 bytes, in <=64 KB pieces) by FUN_c0226360 at boot.
| Flash | Contents |
|---|---|
| 032000-0325FF | 1-bit bitmap data (806 non-zero bytes at +0x142..+0x592), most likely the model logo/start screen [I] |
| 032600-0329FF | zero |
| 032A00-0475FF | 100 factory patch images, 0x350 bytes each (used by factory reset and first boot) |
| 047600-0659FF | erased (0xFF) |
| 065A00-067FDB | zero |
| 067FDC-067FDF | MIDI identity family/model: 6E 00 27 00 (MS-60B+) |
| 067FE0-067FEF | model name "MS-60B Plus" |
| 067FFC-067FFF | "1.00", the PRESET version shown on the VERSION screen [I] |
Model selection [V]: FUN_c0226360 compares the name string with "MS-50G Plus" / "MS-60B Plus" /
"MS-70CDR Plus" (model index 0 / 1 / 2, the bit tested by the update compatibility mask; an unknown name
returns -1). It then confirms the choice against a 3-bit hardware ID from FUN_c0226314 = b0 + 2*b1 + 4*b2,
read through FUN_c0225d4c from GPIO pins 0x3D, 0x39, 0x3A (61, 57, 58; bit order [I]). Expected IDs:
MS-50G+ 0, MS-60B+ 1, MS-70CDR+ 3. A mismatch returns -2, which shows "Preset Error!" and halts at boot
(section 9). So the name selects the model and the strap confirms it; flashing another model's data onto
this board would stop at boot.

## 9. Boot-time checks and error handling [V]
Startup FUN_c0221d10: load model data (FUN_c0226360); if it fails, draw "Model different." or
"Preset Error!" (c02745EA / c02745DC) and stop in an endless loop (no recovery from MAIN; the bootloader's
ADD+MENU route still works). Otherwise mount the settings store (FUN_c01ec4e4); if it reports 7 (no usable
bank), format both banks (FUN_c01ecfa4) and restore factory patches and settings (FUN_c022c168(1)) - the
first-boot path. Then audio start (FUN_c01ff4e8), UI and task start.
DSP exceptions are handled by the standard SYS/BIOS Exception module (strings "Internal exception: IERR",
"Exception at 0x%x"); no firmware-specific exception hook or hardware watchdog programming was found
(no Timer64/watchdog base 0x01C2x000 constants in the code) [V absence of constants; I no watchdog].

## 10. Version screen checksum [V ranges; ? exact match]
VERSION screen FUN_c0223e78 shows "CHECKSUM" = 16-bit value from _DAT_c02968B0, computed by FUN_c022c364:
byte sum over the ranges in table c028B330, read in 4 KB blocks (FUN_c022c2b0, callback c0214490 per block):
000000+31000 (bootloader), 032000+36000 (model data), 068000+E1000 (MAIN), 149000+1000 (INFO),
1F0000+610000 (file system to end of chip); a sixth entry (0x8C, 0xC022EE60) is not a real range.
On this pedal's dump the first five ranges sum to 0x2CE7. Because the file system is included, the checksum
changes when effects are installed or removed. Comparing with the value on the pedal's VERSION screen would
confirm the range set.

## 11. Other menu items, partly mapped [I/?]
EXTERNAL PEDAL (FUN_c0233d20; help text "If OFF, all PEDAL-EFX will be deleted"), USB CONNECT (FUN_c022c678),
R OUT POSITION (FUN_c022c6e0), looper stop mode INSTANT/FINISH/FADE OUT (FUN_c02311a4), BATTERY TYPE
(FUN_c0235238). Their storage fields are among f7, f17, f19, f27, f30 (all 0/1 or 0-2) but were not tied
individually.

## Coverage and remaining unknowns
Confirmed [V]: settings store API and write path; global record layout (34 fields, widths, RAM block,
min/max/defaults); AUTO SAVE, CONTRAST, ECO, PRESELECT, OUTPUT VOLUME, OUTPUT SETTING, USB MIDI CH,
BATTERY TYPE, tuner calibration/type/flat/out-mode fields, tempo range; settings SysEx dispatcher and its
index scheme; MIDI reception (PC with bank select, CC 0/32 only, SysEx; no clock/notes), USB channel filter;
battery measurement, thresholds and update flag; ECO 10-hour timer; factory reset contents; model data map
and name-based model selection; boot error screens; checksum ranges.
Inferred [I]: second MIDI parser = Bluetooth LE; pin semantics (external power); tick = 1 ms; meaning of
fields 18-25 (rhythm/looper state); PRESET version location.
Unknown [?]: fields 7, 8, 13-15, 17, 27, 30 individually; EXTERNAL PEDAL / USB CONNECT / R OUT POSITION
storage; exact OMNI/PC-mode predicate; BLE adapter hardware and protocol below the parser; ECO timer
expiry action; checksum's sixth table entry; id 103 contents; condition for the startup re-format.

## 12. Second pass: remaining fields and menu storage
- f13, f14, f15 = global output EQ "Lo", "Mid", "Hi" (0-100, default 50) [V: menu rows at c028AB58 with labels
  Lo/Mid/Hi, max 100, getters c01fc1e0/c01fc1c8/c01fc1f4; a second table c028BCD8 lists the same three getters].
- f8 = USB audio "RECORDING GAIN" (0-30, default 15) [V: menu row c028AD58 {RECORDING, GAIN, 0, 30, getter
  c01fc2ac, setter wrapper c022782c}; SysEx settings sub 0x12].
- USB audio menu (rows c028AD2C..): MONITOR BALANCE 0-100 (RAM 11F03FC8, SysEx sub 0x11), RECORDING GAIN (f8),
  USB AUDIO mode (RAM 11F03FCC). MONITOR BALANCE and USB AUDIO mode sit after the saved 34-word block and are
  re-initialised every boot from c0273F90 (balance 50, mode 0), so they are not saved [V].
- R OUT POSITION is per patch, not global [V]: screen code at c022c6e0.. reads the position with FUN_c0231834
  (patch value 0 means "after slot 6", else position+1), stores it with FUN_c0231800 -> FUN_c01f1294 (patch)
  + FUN_c020eb84 (SysEx notify), and applies it with FUN_c0231864 -> FUN_c022b0c0(position), i.e. the chain
  tap P at 0x11F03254 (audio_engine.md section 7). Settings SysEx sub 0x04 (c01e4220/c01e4230) uses the same
  functions = zoom-explorer's "split after position".
- f27 [I]: a two-way option toggled with SCROLL left/right in one screen (handler FUN_c0220e8c sets f27 =
  (key event == 6)); FUN_c022102c draws the two choices; changing it re-runs the slot-order code FUN_c01f89d4.
  Exact menu label not tied.
- f7 = EXTERNAL PEDAL (0 off / 1 on) [V]: read by the EXTERNAL PEDAL screen (c0233d64, help text
  "If OFF, all PEDAL-EFX will be deleted") and by FUN_c01d5ce4 / FUN_c01f66f0, where f7 == 0 makes the
  pedal-effect slot checks pass. No direct setter caller found (set through the screen's confirm path [I]).
- USB CONNECT (FUN_c022c678) is a status pop-up (cable/data check), not a stored setting [I].
- f17 [V] = MENU > BACKLIGHT NORMAL/BRIGHT: selects the backlight palette in FUN_c022e780 (c0267CA0 when 1,
  else c0267E30; 33 entries of 3 eHRPWM duties). See notes/backlight_color.md.
- f30 [?]: read by FUN_c0223218 (chain rebuild after an effect change).
- f18-f25: no reader or writer by name, and no data pointers to their setters: not used by the 1.20 code
  except through the generic pack/unpack and reset table [V]. Their ranges (0-64, 0-2, 0-100/80, 0-1, 0-1/1,
  0-67, 0-100/80, 0-1/1) fit rhythm/looper settings, but in this firmware they are dormant [I].
- f29 = USB CONNECT power choice (corrects "power state" above) [V code, I labels]: the USB CONNECT pop-up
  handler FUN_c022c580 sets f29 = 1 - choice (key event 6 or the knob value), and FUN_c01d7488 sets it at boot
  from GPIO17/GPIO84 (external power present -> 0). Both then drive GPIO 0x4E (78) through FUN_c0225cc4.
  GPIO 0x4E is a power-path switch (USB bus power vs battery/adapter): the bootloader sets the same pin to 1
  on its USB-update path (FUN_c0310fc8(1)), and the update arm writes flag 1 only when f29 == 1.
- USB MIDI channel filter, exact [V] (LAB_c021daf0 / LAB_c021db48): ch = USB MIDI CH (0 OMNI, 1-16);
  if the global flag _DAT_c02965AC is set, ch is forced to 0; the message is accepted if ch == 0, otherwise
  only if ch - 1 == (status & 0x0F). So setting 1 = MIDI channel 1 (nibble 0).
- Second MIDI parser feed [?]: the stub at c02351CC has no static reference (no data pointer, no MVK/MVKH
  pair, no direct call), so its source could not be traced statically. The USB parser's task loop is at
  c021DBB8 (Mailbox_pend on B14[355] -> parse -> free), and c021DC00 only drains the TX mailbox B14[354].
  The g_MbxId_BleMsg name suggests Bluetooth LE, but the transport (UART/SPI, pins) is not found.
- ECO expiry [V timing, ? action]: the software-timer task FUN_c0208780 ticks every 50 ms and subtracts 50,
  so units are ms and timer 10 = 36,000,000 ms = 10 h. On expiry it posts event (timer + 0x18) = 34 through
  FUN_c0291c80. The handler for event 34 (power-down sequence) was not located; GPIO 0x4E is not driven by
  the timer code itself.
- Checksum, exact [V]: FUN_c022c364 is called when the VERSION screen opens (c0223f90). It loops i = 0..4
  (bound "5 > i"), so exactly five ranges from c028B330 are summed; the sixth entry is never used. Each range
  is read in 4 KB blocks (FUN_c022c2b0) and every byte added to a 32-bit total (FUN_c022c28c); the screen
  shows the low 16 bits. From this pedal's dump: 0x5C9A0205 total over all six would be wrong; the five-range
  sum is 0x2CE7 (at the time of the dump, before later effect installs changed the file system).
  Per block it also calls FUN_c0214490 (shared with the effect loader; role [?]).

## Second-pass summary
Confirmed: model selection by name + 3-pin hardware ID check (MS-60B+ = 1); f7 EXTERNAL PEDAL; f8 RECORDING
GAIN; f13-15 output EQ Lo/Mid/Hi; f29 USB CONNECT power choice driving GPIO 0x4E; MONITOR BALANCE and USB
AUDIO mode not saved; R OUT POSITION per patch via FUN_c022b0c0 (chain tap) and SysEx sub 0x04; exact USB MIDI
channel rule; ECO = 10 h in ms ticks, expiry posts event 34; checksum = 16-bit byte sum of five ranges.
Inferred: f17 display/indicator style; f27 two-way routing-related option; fields 18-25 dormant rhythm/looper
settings; GPIO 0x4E = power-path switch; BLE for the second parser.
Unknown: f30 meaning; f27 label; second parser transport; event-34 power-down handler; FUN_c0214490's role in
the checksum loop.
