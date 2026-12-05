# Adding a feature to the firmware: the method, with three worked examples

Read `docs/SAFE_PATH.md` first. This guide assumes you have extracted `main_img.bin` from your own updater
(`tools/extract_main.py`) and set up the analysis tools (`docs/TOOLS.md`).

## 1. Decide where the feature lives

| If the feature is... | Prefer |
|---|---|
| a new sound or processing | a custom .ZD2 effect (no firmware change; StompHacks pipeline) |
| a change to how existing code behaves (routing, menus, controls, USB) | a firmware patch |
| something the firmware already contains but leaves switched off | a firmware patch that switches it on: often the smallest change |

Check `docs/FEATURE_INDEX.md`: the code for many "new" features is already in the image. USB audio, the
built-in looper's memory, the rhythm machine and the patch-list mode are all shared code that the MS-60B+ never
uses. The MS-80IR+ firmware is a separate build of the same code base. When a feature exists there, its code is
a map of what to change (`notes/ms80ir.md`, `ms80_usb.md`, `ms80_ir.md`).

## 2. Understand the code path before touching it

- Find the entry points with the name tables (`notes/names_*.tsv`) and the per-area notes. Then confirm in the
  disassembly or decompiler that the code really does what the note says.
- Record your confidence for every claim: `[V]` read in code, `[D]` seen on the device, `[I]` inferred, `[?]`
  open. Never act on an `[I]` as if it were `[V]`.
- For behaviour you cannot settle statically, watch RAM live with the read-only SysEx 03 tools (`zwatch.py`,
  `zui.py`, `zpoll.py`, `zmem.py`; RAM addresses in `notes/residue_ui.md` section 7). Never write RAM to "try
  something".

## 3. Find space that is provably dead

The MAIN image must keep its exact length. New code goes into code or data that can never run or be read in
1.20. Prove it every time:
- there is no call or branch into the range;
- no MVK/MVKH pair builds an address inside it;
- no live data pointer refers to it (literal copies inside the compressed .cinit stream don't count);
- you use whole 32-byte fetch packets, so a live neighbour's packet is never split.

Regions already used (do not reuse them; they are taken by the published test firmware):

| Region | Size | Was | Now |
|---|---|---|---|
| c01dc6a0-c01dc6bf | 32 B | inside the never-called user-IR loader c01dc698 | phase 5 USB audio hook |
| c022e620-c022e73f | 288 B | old USB AUDIO menu routines, unreachable | phase 7 menu handlers |
| c02037e0-c020389f | 224 B | body of a rows engine only called from the old routines | phase 7 descriptors, list, strings |
| c025d250-c025da5f | 2,064 B | pictures of unreachable menu items | phase 7 item pictures |
| c01dcda0-c01dce9f, c01dcee0-c01dd07f | 672 B | the on-pedal WAV import driver and converter (SysEx 64 27, never used on the MS-60B+; the driver entry is now an error stub) and the dead user-IR playback loader c01dd048 | phase 8D custom-IR code |
| c02027c0-c020283f | 128 B | routine only called from the old menu code | phase 8D `cir_in_chain` |
| c01dc4a0-c01dc67f, c01dc720-c01dcd7f | 480 + 1,632 B | helpers of the WAV import driver, without callers since 8D | phase 8E2 LIGHT COLOR code, bitmaps, MENU list |

Still free and noted as dead: the rest of the user-IR loader c01dc698, c01dc6c0-c01dc71f (`notes/usb_menu_port.md`
section 6).
Finding more space is open work (`REPORT.md` section 10).

## 4. Write the code against fixed firmware addresses

- Write C or assembly for TI C6000 code generation tools 8.5.0: `cl6x -mv6740 --abi=eabi -O2
  --mem_model:data=far --mem_model:const=far`.
- Declare firmware functions and data as `extern` and pin them to absolute addresses in the linker command file
  (`fw_value_draw = 0xc021fe54;`). Place your sections in the dead regions (`.text > 0xc022e620`). Examples:
  `src/` of the firmware repo, mirrored in the phase notes.
- Respect the calling convention (A4/B4/A6... arguments, B3 return, B15 stack, A10-A15/B10-B15 callee-saved).
  Hand-written assembly that splices into an existing call must keep every register the caller still uses: see
  the register notes in `scan.asm` and `cand.asm` (phase 8D).
- Disassemble the linked output (`dis6x`) and read it before placing it.

## 5. Splice it in

Use a placement script (pattern: `build.py` in each phase folder of the firmware repo's `src/`). It must:
- verify the old bytes at every site;
- place the linked sections only inside the declared dead regions;
- re-encode instructions without changing their size:
  - **CALLP** retarget: change only the 21-bit displacement, and check the decoded target before and after;
  - **MVK/MVKH** constants: change only the 16-bit field (bits 22..7);
  - compact 16-bit instructions: phase 7 found the one encoding for `ADD.L1 A0,-2,A0` by disassembling all
    65,536 halfwords;
- **.cinit** (initialised RAM, RLE-packed): change a literal byte only where the record keeps its length.
  Decode every record before and after (`tools/cinit.py`, `cinit_rle.py`);
- write a log of every change, then check that the AIS stream still ends at the same offset with the same
  entry point.

## 6. Package, check, install, verify

1. Rebuild the container with the new MAIN (`tools/zpack.py build`), then copy the official updater with the
   container replaced in place (`zpack.py exe`). The copy loses ZOOM's signature.
2. Predict the MENU > VERSION checksum where possible, and record the SHA-256 of what you will install.
3. Install on a pedal with a backup and a tested way back (`docs/SAFE_PATH.md`, level 1). Check the predicted
   values, then the feature, then that the rest still works.
4. **To share it**, publish only your own bytes, as a patcher applied to each user's own copy of ZOOM's updater.
   [unofficial-zoom-ms60bplus-firmware](https://github.com/matheusbrasil/unofficial-zoom-ms60bplus-firmware) shows
   how: patch JSON, SHA-256 checks of inputs and outputs, and ZOOM-derived bytes copied from the user's own files.

## Worked example A: USB audio (phase 5, 33 bytes; `notes/recovery_test_plan.md` phase 5, `notes/ms80_usb.md`)

- **Finding.** The USB audio class code is complete in 1.20 but off: the mode getter c01fc2d8 returns 0, and the
  per-block runner never calls the three streaming stages. The MS-80IR+ runs the same code; its runner calls OUT
  read, mix and IN write after the trim.
- **Change.**
  - The getter returns 1 (one byte of an MVK).
  - A 32-byte hook in dead code calls the trim c0294520, then c021e894, c021e9f4 and c021e880, in the MS-80IR+
    order.
  - The runner's `CALLP c0294520` at c0294358 is retargeted to the hook.
- **Result.** Windows enumerates a 2-in/2-out 44.1 kHz USB Audio 1.0 interface next to MIDI; playback and
  recording work on Android. VERSION matched the predicted checksum.

## Worked example B: two MENU items (phase 7; `notes/usb_menu_port.md`)

- **First attempt (phase 6) failed.** It enabled an old, dormant USB AUDIO screen: garbled graphics, dead knobs.
- **Second approach.** Copy the MS-80IR+ design onto MS-60B+ mechanics that already work:
  - new descriptors use the firmware's own single-value screen (the code behind OUTPUT VOLUME);
  - the MENU list is rebuilt with 22 entries in dead space;
  - all three references to the old list are repointed;
  - the list length in .cinit goes from 20 to 22;
  - the back/confirm range is widened by one compact instruction.
- **Lesson.** Before reusing dormant UI code, check that its drawing and key handlers still match the current
  screen engine. Reusing a working engine is safer than reviving a dead one.

## Worked example C: custom IRs (phases 8-8D; `notes/ir_firmware_patch.md`, `notes/ir_path.md`)

- **Findings along the way.**
  - .ZIR files load only for BASS AMP group effects of class 0x80 (gate c01d60e4).
  - ZOOM allows only one amp per patch, so a user-IR effect in the amp group would exclude amps.
  - Amp cabinet paths are scaled by each amp's DynIR make-down gain.
- **Change.** Hooks at three CALLP sites:
  - the per-slot gate lets CUSTOMIR ids load their .ZIR;
  - the .ZIR loader gives amps neutral impulses scaled by 1/gain while a CUSTOMIR is present;
  - the library budget check refuses a second CUSTOMIR.
  
  The code sits in the space of the unused WAV import command.
- **How the iterations were found.** Each one (8 -> 8b -> 8c -> 8D) was driven by a live read-only RAM check
  (SysEx 03) of what the slot buffers really held. Read the device state rather than guessing.

## Worked example D: fixed backlight colour (phase 8E/8E2; `notes/backlight_color.md`)

- **Finding.** Every colour change goes through one setter, c022e780(0, idx); its callers were listed from all
  CALLPs to it (no data word points at it). The tuner calls it directly, so it can be left out by simply not
  redirecting its two call sites.
- **Change.** A 20-instruction wrapper replaces the colour unless it is 0 (off); the seven non-tuner CALLPs point
  to it. A new MENU item in the empty id 15 reuses the single-value screen, with the choice kept in the dormant
  settings field 18 (saved by the firmware's own changed-settings check). The menu list grows to 23 as in phase 7.
- **Lessons.** A predicted VERSION checksum only holds if the file system did not change in between: after the
  install, a read-only flash dump proved the image instead. A 7-letter value ("DYNAMIC") overran the value line;
  6 letters is the limit of that font, hence 8E2 with "AUTO".
