# The safe path: working on the MS-60B+ without breaking it

Everything here was learned on one MS-60B+ (firmware 1.20, bootloader 1.00) between 2026-11-23 and 2026-12-01.
Follow the order. Each level only after the one before it works on your own unit.

## The rules that matter most

1. **Read-only first, always.** Most of the work needs no pedal at all: the firmware is studied from ZOOM's
   updater on your PC. When you do talk to the pedal, use read-only commands only (see below) until you have a
   backup and a tested way back.
2. **Every write is a separate, deliberate step.** That covers effect installs, file uploads and firmware
   updates. Never let a script or an AI agent chain several writes together, or write "while it's at it".
3. **Know the two ways a pedal gets bricked**, both documented by [StompHacks](https://github.com/thammer/stomphacks)
   (SAFETY.md):
   - a custom effect that crashes, saved into the patch the pedal loads at power-on, crashes it again on every
     boot;
   - a file transfer that stalls halfway can leave the file system damaged.
4. **Keep the way back ready before you go forward**: a full flash backup, ZOOM's official updater, and the
   ADD + MENU recovery route tested on your own unit.

## Level 0: backups (read-only, no risk)

- **Full flash read.** SysEx `60 30` reads the 8 MB SPI flash raw (`tools/zflash.py`). Read it twice and compare
  the two copies: they must be identical. Keep a copy off the PC. Reading past 0x800000 wraps to 0, so the chip
  is 8 MB.
- **Files.** `tools/zfiles.py` lists and downloads every file in the pedal's file system (effects, icons, IRs,
  system files) with a CRC check per chunk.
- **Patches.** The 100 patches live in the settings banks inside the flash backup (`notes/patch_format.md`).
- Every one of these tools goes through `tools/zmidi.py`, which only sends commands on a read-only allowlist
  and opens files with the lookup-only flag.

Command classes, read from the firmware's own handlers (`notes/sysex_os.md`, Part C):

| Class | Commands |
|---|---|
| Read-only | 03 (DSP memory read), 05, 07, 09, 12, 33, 44, 46, 48, 55; 60 02/05/11/22/25-29/30; several 64 xx reads |
| RAM state only | 2D/2E, 28, 50-53 (editor / PC modes), 56/57, 5A, most 64 xx UI and parameter events |
| Writes flash | 01 (arms the update flag), 45 (store patch), 64 27/32, settings writes, 60 10 / 20 / 23 / 24 (file system) |
| **Dangerous** | **2F**: writes any value into a live effect's coefficients and can crash the DSP. **60 20 "G6.ZUF" + 60 23**: copies data over live code. **60 10**: formats the file system. **60 24**: deletes files. |

## Level 1: official reflash and recovery (stock firmware only)

Do this before any modified firmware: it proves you can get back.

1. Run ZOOM's official updater for the firmware you already have (1.20) the normal way. Afterwards MENU >
   VERSION shows CHECKSUM 4372.
2. Recovery route: hold the **ADD and MENU** knobs together while plugging in USB. The bootloader starts in
   update mode (dark screen, blinking LED) without running the main firmware, and the official updater can then
   reflash it.

Why this is safe (`REPORT.md` section 8, `notes/recovery_path.md`):
- The 1.20 updater carries no BOOT section, so updates never rewrite the bootloader.
- The ADD + MENU check lives in the bootloader, so it works even when the main firmware is broken.
- The bootloader does not verify MAIN's contents before starting it.

Both routes were tested on the test unit, with flash dumps before and after.

If an updater run crashes partway, leave the pedal plugged in and run it again. On the test unit a first run
once crashed and left the pedal in the bootloader; a second run completed.

## Level 2: custom effects (no firmware change)

Custom .ZD2 effects are the lowest-risk way to add features. Use StompHacks' tools and rules:
- Build with its clean-room pipeline and follow its effect contract:
  - an init-written guard;
  - output clamping;
  - no reliance on the B14 data-page register, which the firmware does not set up for plug-ins;
  - never write context slots other than the output bus (doing so is reported to hard-freeze the pedal).

  Details: `notes/effect_host_abi.md`, `REPORT.md` section 6.
- Install with its fail-closed installer (`pedal_diy.py`): it forces Auto Save off (confirmed by the pedal's
  own acknowledgement), reads every write back, and closes a failed transfer cleanly.
- **Never save a patch that contains an untested effect.** Test in an unsaved scratch patch, not the start-up
  patch.
- Declare an honest DSP load. The firmware trusts the effect's own number against the 270 budget. Measure it on
  the pedal if you can (`notes/dsp_budget.md`: about 230 cycles per load unit).
- To replace an installed effect, uninstall it first.

## Level 3: modified firmware

The process used for every test firmware so far (phases 4, 5, 6, 7, 8, 8b, 8c, 8D, 8E and 8E2, all installed and
reverted or kept on the test unit):

1. **Offline first.** Every change is designed, built and checked on the PC against an image extracted from your
   own updater (`tools/extract_main.py`).
2. **Keep the image the same length.** New code only goes into regions proven dead, never by moving
   anything. "Proven dead" means:
   - no call or branch into the range from outside;
   - no MVK/MVKH constant that builds an address inside it;
   - no data pointer to it, other than unreachable tables and literal copies inside the compressed .cinit data.
   
   `docs/ADDING_FEATURES.md` lists the regions used so far.
3. **Check the old bytes before writing new ones.** Every build script asserts that the bytes it replaces are
   still the stock bytes, so two patches cannot silently overlap.
4. **Touch only MAIN** (and INFO if needed). Never put a BOOT section in a container. Recompute the section byte
   sum exactly as the format defines it (`tools/zpack.py`, `REPORT.md` section 2).
5. **Predict the result.** Before installing a test image:
   - its SHA-256 must match the build you reviewed;
   - its MENU > VERSION checksum can be predicted (a 16-bit byte sum over five flash areas, `notes/system.md`
     section 10). Phase 4 used a one-label change ("CHECKSUM" -> "TESTSUM") to prove the whole path, with the
     predicted checksum 4354.
6. **One change at a time on the pedal**, with the official updater and the recovery route ready. Write down
   what you expect to see before you look.
7. **Learn from failures.** Phase 6 reused an old, unused USB AUDIO screen and showed garbled graphics with dead
   knobs. It was restored with the next updater run, and phase 7 instead built new items on the firmware's own
   working single-value screen. Dormant code may be dormant for a reason.

## What never to do

- Do not run an updater on a pedal model it was not built for. The container carries a model mask; the patcher
  in [unofficial-zoom-ms60bplus-firmware](https://github.com/matheusbrasil/unofficial-zoom-ms60bplus-firmware)
  only accepts the MS-60B+ 1.20 updater.
- Do not unplug or power off during a transfer or update.
- Do not send the dangerous commands above to explore. Read the handler in the firmware first.
- Do not trust an unverified claim, from a person or an AI, about what an address does. Check it in the code
  (`docs/AI_AGENTS.md`).
