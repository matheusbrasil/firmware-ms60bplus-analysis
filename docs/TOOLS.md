# Tools

All tools are Python 3 (standard library) unless noted, run from the repository root, as in `REPORT.md`
section 12 ("How to reproduce this"), which has the full command list and the order. Most analysis tools read
files you create yourself from your own copy of ZOOM's updater. None of those files are in this repository.

## Setup

1. Download ZOOM's official MS-60B+ System 1.20 updater (and the MS-80IR+ 1.10 one if you want to compare).
2. `python tools/extract_main.py "ZOOM_MS-60B Plus_System_v1.20_Updater.exe"` writes `payload_BIN144.bin`,
   `main_img.bin` and `info.bin`. For the MS-80IR+, pass a second argument `ms80` to write into `ms80/`.
   Expected SHA-256 of the MS-60B+ 1.20 `main_img.bin`:
   `607ef906f8e81601431501eef478d14ea0187783dc95cac891215a9b860d872a`.
3. Install TI C6000 code generation tools 8.5.0 (`dis6x`, `cl6x`, `lnk6x`, `ofd6x`). For a disassembly listing,
   wrap the code section in an ELF (`tools/mkelf.py main_img.bin code.o 0xC01AE27C 0x64 0x8C340`) and run
   `dis6x code.o > code.dis`. `mkelf.py` needs `attr.bin`: the `.c6xabi.attributes` section bytes of any object
   built with `cl6x -mv6740 --abi=eabi`.
4. Optional: Ghidra with [ghidra-c6000](https://github.com/geepot/ghidra-c6000), headless with
   `tools/ghidra/C6Ais.java` (load the AIS sections, analyse, decompile everything) or `C6Import.java`;
   `AddEntries.java` adds entry points from a list. Optional: [REA](https://github.com/morluto/rea) for agent
   access (`docs/AI_AGENTS.md`).

## Pedal tools: read-only

Windows WinMM over the pedal's USB-MIDI port (no ZOOM driver). `tools/zmidi.py` refuses any command that is not
on its read-only allowlist, and opens files with the lookup-only flag. Close other MIDI programs first.

| Tool | What it does |
|---|---|
| `zmidi.py` | the read-only SysEx client the others use (identity, 7-bit packing, CRC) |
| `zmode.py` | which program is answering over USB (main firmware or bootloader) |
| `zflash.py` | raw 8 MB flash dump via `60 30` (read it twice and compare) |
| `zfiles.py` | list the file system and download files |
| `zprobe.py` | identity plus a file-system directory walk |
| `zmem.py` | DSP memory read via the undocumented SysEx 03; SDRAM and on-chip RAM only, peripheral registers refused |
| `zui.py`, `zpoll.py`, `zevents.py`, `zwatch.py`, `zslots.py` | live UI state, pop-ups, last key event, RAM snapshots and diffs, per-slot delay activity, all via 03 |
| `gr_probe.py`, `gr_record.py`, `gr_scan.py` | compressor gain-reduction study: print one slot's gain word live, record all slots' state and coefficient buffers (~10 frames/s), list gain-like words offline (`notes/gr_meter.md`) |

## Image and format tools (offline)

| Tool | What it does |
|---|---|
| `extract_main.py` | firmware container, MAIN and INFO out of an official updater, with byte-sum checks |
| `ais.py` | list the AIS boot stream (section loads, boot-ROM calls, entry) |
| `cinit.py` | unpack the TI .cinit (RLE24) records into an initialised-RAM image |
| `zpack.py` | rebuild the firmware container (`selftest`, `build`, `exe`); used for test firmware |
| `mkelf.py`, `pe.py` | wrap a raw section as a C674x ELF; read the updater's PE layout |
| `strings_ais.py`, `entries.py`, `flashmap.py`, `flashdiff.py` | strings, entry points, flash-dump region map, and dump comparison |
| `zd2.py` | summarise or split .ZD2 effect files (format per StompHacks) |
| `ptcf_parse.py`, `ptcf_bank.py`, `sys_settings.py` | patches, settings banks and the global settings record |
| `rhythm_tables.py`, `rhythm_decode.py` | rhythm pattern table and event decoding |
| `irconv.py` | WAV -> .ZIR converter (MS-80IR+ method, 1,536 taps for the CUSTOMIR effects) |

## Code analysis helpers (offline, on the `dis6x` listing or Ghidra output)

`xref.py`, `abi_consts.py`, `consts.py`, `tuner_consts.py` (who builds a constant: MVK/MVKH pairs), `xcall.py`,
`jt.py`, `fn.py`, `audio_fsum.py`, `audio_icalls.py`, `audio_tblcalls.py` (calls, jump tables, function
summaries), `mem.py` (read the image by run-time address), `c6dis.py`, `clean.py`, `updis.py`, `rec_x86.py`
(listing helpers; `rec_x86.py` searches the updater's x86 code), `hw.py` (peripheral register use), `cyc.py`,
`dsp_est.py`, `dsp_all.py`, `dsp_fit.py` (static cycle estimates and the load fit), `tuner_tasks.py` (the
SYS/BIOS task table), `ui_bitmaps.py`, `ui_sheet.py`, `ui_tables.py`, `ui_overlays.py`, `ui_strrefs.py` (render
UI bitmaps from your own image, key tables, overlays, string references).

Several helpers expect intermediate files (`code.dis`, `fw.lst`, `cinit_ram.pkl`) in the current folder; their
docstrings say which. `REPORT.md` section 12 shows how each is produced.
