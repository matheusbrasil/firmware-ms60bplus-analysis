# Feature index: what each part of the firmware does, and where it is documented

MS-60B+ firmware 1.20. Addresses are run-time addresses (MAIN loads at C01AE2E0; entry C02358E0; B14 = C0296420).
Function names are in `notes/names_*.tsv`, one table per area, as tab-separated address, name, confidence and
note, ready to import into Ghidra or another disassembler. Confidence tags: [V] read in code, [D] seen on the
device, [I] inferred, [?] open.

## Platform

| Area | How it works, in short | Read |
|---|---|---|
| Update package | Windows MFC updater; firmware is resource BIN/144, a "D382 System Data" container with INFO and MAIN sections, each with a byte sum. MAIN is a TI AIS boot stream. | `REPORT.md` 2, `tools/extract_main.py`, `tools/zpack.py` |
| Processor and memory | TI TMS320C6745 (C674x), about 372 MHz; 8 MB SDRAM; 8 MB SPI NOR flash; SYS/BIOS RTOS. RAM map, flash map, startup tables, .cinit. | `REPORT.md` 3, 4, 10 |
| Update and recovery | Official updater message sequence; bootloader commands and update flag; ADD + MENU recovery route; what an interrupted update leaves behind. | `REPORT.md` 8, `notes/recovery_path.md`, `notes/recovery_test_plan.md` |
| Operating system | SYS/BIOS task table, interrupts -> Swi -> Task wiring, mailboxes, memory map. | `notes/sysex_os.md` part B, `notes/audio_engine.md` 8b, `notes/ui.md` 7 |
| Boot checks, settings store | Settings store API (EEPROM emulation in two flash banks), the global settings record, ranges and factory defaults, factory reset, per-model data region, VERSION checksum. | `notes/system.md` |

## Audio

| Area | How it works, in short | Read |
|---|---|---|
| Audio I/O | McASP0 + EDMA3, 2-slot TDM, 16-frame blocks (about 363 us) at 44.1 kHz; float bus; dual-gain mono input combiner; fixed DAC output stage. | `notes/audio_engine.md` 1-3, 8, 9; `notes/residue_audio_system.md` |
| Effect chain runner | A per-block runner calls the six slot kernels strictly in slot order (A4 = instance, B4 = ctx) through a numbered stage dispatcher, then the post-chain stages (Line Selector, trim, output, tuner detector...). | `notes/audio_engine.md` 5-7 |
| Effect host (ABI) | Per-slot structures, parameter records and edit handlers, insertion order, the ctx service table (ramp, smooth, get_param, memcpy, memset), bypass crossfade. | `notes/effect_host_abi.md`, `notes/abi_ctx_slots.txt`, `REPORT.md` 6 |
| .ZD2 effects | Loader FUN_c01cb9cc; container layout and checks against the 99 stock effects; 6 slots of 80 KB. | `REPORT.md` 6 |
| DSP budget | The firmware sums each effect's declared load against 270. About 230 cycles per unit (fit over the stock effects, confirmed on the pedal). Per-effect table. | `notes/dsp_budget.md`, `notes/dsp_budget_table.txt`, `notes/dsp_fit.out` |
| Cabinet IRs | Amp-class effects get their .ZIR loaded into a per-slot buffer (3 x 512 taps) at chain rebuild; DynIR mixing and make-down gains. | `notes/ir_path.md` |
| Stock amp example: FLIPTOP | Structure of the stock B-15-style amp effect (B15N_1U.ZD2): mono input, pre-emphasis, 4x oversampled tone stack and single asymmetric clipper, DynIR cabinet; cost dspload 103.56. Structure only, no coefficient values. | `notes/fliptop_b15n.md` |
| User IRs | MS-80IR+ import path present but unconnected on the MS-60B+; custom-IR support added by the 8D test firmware. | `notes/ir_path.md`, `notes/ms80_ir.md`, `notes/ir_firmware_patch.md` |
| Tuner | Audio-side zero-crossing detector (stage 11), task-side estimator, needle and cents, tuner types, shared pitch service for effects. | `notes/tuner.md` |
| Looper (dormant) | A built-in "effect" with a state machine and per-slot memory; present in shared code but not offered on the MS-60B+. | `notes/looper.md` |
| Rhythm and tempo | Pattern table and event format; rhythm machine dormant on the MS-60B+; tempo clock, tap tempo, tempo SysEx. | `notes/rhythm.md` |
| USB audio | Complete USB Audio 1.0 code, dormant in 1.20 (getter returns 0, stages never called); enabled by the test firmware. | `notes/ms80_usb.md`, `notes/residue_audio_system.md` 3, `notes/recovery_test_plan.md` phase 5 |

## User interface and rendering

| Area | How it works, in short | Read |
|---|---|---|
| Display | 160 x 128, 1-bpp, ST75256-family controller over SPI; two page-major framebuffers (main + overlay); a dirty-page mask and a blink mask; flush sends only changed pages, with the overlay XORed in on the blink phase (the cursor layer). | `notes/ui.md` 1 |
| Graphics and text | Drawing primitives, fonts, bitmap format (page-major 1-bpp), how screens are composed. | `notes/ui.md` 2, 11; `tools/ui_bitmaps.py` |
| Input | Knob encoders, key scan every 1 ms, footswitch press/release and long-press events, per-screen key tables. | `notes/ui.md` 3, 7; `tools/ui_tables.py` |
| Screens and modes | Mode word (HOME, patch list, effect browser, MENU, TUNER), overlays and pop-up bits, transitions, parameter view and paging, HOME layout. | `notes/ui.md` 4, 9, 11; `notes/residue_ui.md` |
| MENU | The item list (20 entries on the MS-60B+; 22 with phase 7, 23 with 8E2), descriptors and the single-value setting screen. | `notes/ui.md` 8, `notes/usb_menu_port.md` 3-4 |
| Backlight colour | RGB backlight on three eHRPWM duties set by one function (c022e780) from a 16-colour palette; effect-type colour per slot, white in menus, green/white tuner; MENU > BACKLIGHT picks the brightness palette. The 8E2 test firmware adds MENU > LIGHT COLOR (fixed colour). | `notes/backlight_color.md` |
| Compressor gain reduction | Where each of the 9 compressors (8 stock + the user's FETCOMP) keeps its gain, per-slot state/coefficient memory, red LED (GPIO 25) and backlight control; study only, no meter built. | `notes/gr_meter.md`, `notes/ui.md` 14b |
| Live UI state | RAM words for read-only live watching over SysEx 03. | `notes/residue_ui.md` 7, `tools/zui.py`, `zpoll.py`, `zwatch.py` |

## Control and data

| Area | How it works, in short | Read |
|---|---|---|
| USB-MIDI / SysEx | Framing, 7-bit packing, CRC; the full command table with read / write / dangerous classes; file system commands (60 xx); undocumented DSP memory read (03). | `REPORT.md` 5, `notes/sysex_os.md` |
| MIDI control | Program Change / Bank Select only, everything else via SysEx; compared with the MS-80IR+; what a patch could add (CC map, clock). | `notes/midi_compare.md`, `notes/system.md` 4 |
| Patches | 848-byte PTCF records in the settings banks; parameter bit layout; how non-stock effects appear in saved patches. | `notes/patch_format.md`, `tools/ptcf_parse.py`, `tools/ptcf_bank.py` |
| File system | FAT-like, 4 KB sectors, 12-character names, from flash 0x1F0000 to the end. | `REPORT.md` 4, `tools/zfiles.py` |
| Power | Battery and ECO auto-off, power-down path. | `notes/system.md` 5, `notes/residue_audio_system.md` 4 |

## MS-80IR+ comparison

The MS-80IR+ 1.10 is a separate build of the same code base (456 MHz, different parts). Comparing it shows how
ZOOM implemented USB audio, user IRs and two MENU items: `notes/ms80ir.md`, `notes/ms80_usb.md`,
`notes/ms80_ir.md`, `notes/midi_compare.md`.

## What the test firmware changed

`notes/recovery_test_plan.md` (phases 0-7), `notes/usb_menu_port.md`, `notes/ir_firmware_patch.md`, and the
site-by-site list in the
[firmware repo](https://github.com/matheusbrasil/unofficial-zoom-ms60bplus-firmware/blob/main/docs/CHANGES.md).

## Still unknown

`REPORT.md` section 10 is the open-questions list: hardware identity details, some UI fields, free space, and
parked ideas (parallel amps, footswitch gestures). Start there if you want to contribute.
