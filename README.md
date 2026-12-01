# ZOOM MS-60B+ firmware analysis (1.20)

An open reverse-engineering study of the ZOOM MS-60B+ bass multi-effects pedal, firmware 1.20. It covers how the
firmware is built, how its main functions work, and how to change it safely. It is for testers and community
members who want to add features, alone or with AI agents.

> **Unofficial, for testing and research only.** Not made, endorsed or supported by ZOOM Corporation. Changing
> your pedal's firmware or installing custom effects can make it misbehave, may void your warranty, and is at
> your own risk. Read [docs/SAFE_PATH.md](docs/SAFE_PATH.md) before touching a pedal. ZOOM's update guide says
> its terms restrict reverse engineering of the software; check what applies to you before you use or share
> anything built from this.

This repository contains **no ZOOM code or data**: no firmware images, updaters, effects, IR files, decompiled
code or extracted graphics. It holds our own notes, tables of addresses and names, and tools that work on the
copy of ZOOM's official updater you download yourself.

## Start here

| If you want to... | Read |
|---|---|
| understand the firmware as a whole | [REPORT.md](REPORT.md): the master summary, with sections 13-14 for the later rounds and section 10 for what is still unknown |
| find how a specific function works | [docs/FEATURE_INDEX.md](docs/FEATURE_INDEX.md): audio engine, effects host, UI and display rendering, tuner, looper, rhythm, MIDI/SysEx, patches, update and recovery |
| work on a pedal without breaking it | [docs/SAFE_PATH.md](docs/SAFE_PATH.md) |
| add a feature to the firmware | [docs/ADDING_FEATURES.md](docs/ADDING_FEATURES.md), with three worked examples |
| use AI agents for this | [docs/AI_AGENTS.md](docs/AI_AGENTS.md): briefing, rules, workflows, the mistakes agents made |
| set up the tools | [docs/TOOLS.md](docs/TOOLS.md) |

## What is known, in brief

- **Hardware.** TI TMS320C6745 DSP (C674x) at about 372 MHz, with 8 MB SDRAM and 8 MB SPI flash. SYS/BIOS runs
  all of it: audio, UI, LCD, keys and USB, with no separate microcontroller.
- **Firmware.** One code base serves the MS-50G+, MS-60B+ and MS-70CDR+. The updater carries no signature or
  encryption, only byte sums and per-block CRCs. The bootloader is never rewritten by an update and has a
  button-held recovery mode.
- **Effects.** .ZD2 plug-ins (TI dynamic-load modules) run in 6 slots of 80 KB, against a DSP budget of 270
  units of about 230 cycles each.
- **Dormant features.** Much of the code is shared but unused on the MS-60B+: USB audio streaming, a built-in
  looper, a rhythm machine and an IR import path.
- **Proven on a pedal.** Modified firmware can be built, installed and reverted. Test firmware adding USB audio,
  two MENU items and custom-IR support is published as a patcher:
  [unofficial-zoom-ms60bplus-firmware](https://github.com/matheusbrasil/unofficial-zoom-ms60bplus-firmware). The
  matching custom IR effects are in [customir](https://github.com/matheusbrasil/customir).

## Repository layout

```
REPORT.md          master summary (sections 0-14)
notes/             one note per area (*.md), function-name tables (names_*.tsv), data tables
docs/              guides: safe path, adding features, AI agents, feature index, tools
tools/             our analysis and read-only pedal tools (Python); tools/ghidra/ loaders for Ghidra
```

The notes were written in a working folder called `work/`, which is this repository's root. Some notes mention
local files that are not published: firmware images, disassembly listings, decompiler output, flash dumps
(`pedal/`), MS-80IR+ extracts (`ms80/`) and builds (`build/`). You recreate them from your own updater with
[docs/TOOLS.md](docs/TOOLS.md). Dates are when each finding was made.

## Contributing

Corrections and new findings are welcome:
- tag every claim [V] (read in code, with the address), [D] (seen on a device), [I] (inferred) or [?];
- never add ZOOM's binaries, decompiled code or graphics;
- record device tests with the firmware version, what was run, and what was seen.

## Credits

- [thammer/stomphacks](https://github.com/thammer/stomphacks) (MIT, Thomas Hammer): the .ZD2 format, effect ABI,
  build pipeline and pedal safety rules. These were the starting point for the effect-host and ABI analysis.
- [thammer/zoom-explorer](https://github.com/thammer/zoom-explorer) (MIT): MS Plus SysEx protocol details, used
  and cross-checked in the protocol analysis.
- [mungewell/zoom-zt2](https://github.com/mungewell/zoom-zt2): the base of both projects above.
- [geepot/ghidra-c6000](https://github.com/geepot/ghidra-c6000): the Ghidra processor module for C6000.
- [morluto/rea](https://github.com/morluto/rea): the reverse-engineering MCP server used with AI agents.

## License and trademarks

Our notes, tables and tools are under the MIT license (`LICENSE`). ZOOM, MS-60B+, MS-80IR+ and related names are
trademarks of ZOOM Corporation, used only to identify the hardware this describes.
