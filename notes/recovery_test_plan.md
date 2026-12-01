# Recovery and reflash test plan (stock firmware 1.20 only)

Goal: prove on this MS-60B+ that firmware can be written and recovered, before any modified firmware is
considered. Every phase writes only Zoom's own, unchanged 1.20 image. Each write step needs the user's explicit
go-ahead at that moment; phases are run one at a time, and the plan stops at the first unexpected result.

## What is already known (see REPORT.md 2, 4, 8 and notes/recovery_path.md)
- The updater package holds only MAIN (flash 068000-148FFF) and INFO (149000-149FFF). No BOOT section, so the
  bootloader (000000-030FFF) is never written by the official update [V].
- The official update itself already runs through the bootloader: MAIN arms the flag at 031FFC, the user
  replugs, and the bootloader's update task erases (0A) and writes (02) CRC-checked, read-back-verified blocks [V].
- The bootloader checks only the copyright string in INFO before starting MAIN; no checksum or signature over
  MAIN [V]. A bad MAIN or INFO therefore leads back to update mode instead of a dead pedal [V code, I outcome].
- ADD + MENU held while plugging in USB enters update mode without MAIN running [D, seen on this unit].
- The bootloader would accept writes over itself; only Zoom's updater (no BOOT section) or a tool with its own
  address limits keeps it safe [V]. The bootloader is the one thing whose loss would brick the pedal.

## Phase 0 - backups (read-only, no risk)
1. Note the VERSION screen values (SYSTEM, PRESET, BOOT, CHECKSUM).
2. Two full raw dumps with command 60 30: `python -I tools/zflash.py pedal/pre_a.bin` and `pre_b.bin`;
   `python -I tools/flashdiff.py pedal/pre_a.bin pedal/pre_b.bin` must report all regions identical
   (the Nov 25 dumps predate the Duke installs and are not current).
3. File backup: `python -I tools/zfiles.py getall` (all effects incl. MBDUKE, icons, patch files).
4. Copy the dumps and files to a second disk or cloud folder.
Result: a byte-exact image of the whole 8 MB, including settings, patches and the effect file system.
Done 2026-11-28 [D]: pedal/pre_a.bin and pre_b.bin identical in every region; MAIN equals main_img.bin; flag sector
erased; INFO "1.20". Against the 2025-11-25 dump only settings bank B (2 sectors) and the file system (59 sectors,
the Duke installs) changed. All 217 files (3,248,864 bytes, incl. MBDUKE.ZD2/ZIC) downloaded fresh into
pedal/backup_2026-11-28/files, with pre_a.bin and SHA256SUMS.txt (pre_a.bin 55a1a8ad...8f11). Note: tools/zfiles.py
VERSION screen before phase 1 [D]: SYSTEM 1.20, PRESET 1.00, BOOT 1.00, CHECKSUM 4372.
Note: tools/zfiles.py getall skips files that already exist with the same size, so a backup must go to an empty folder
(FLST_SEQ.ZT2 had changed at the same size). tools/zflash.py now retries the identity query.

## Phase 1 - official reflash of 1.20, normal route (Zoom's supported procedure)
Setup: batteries out, USB-C data cable straight to the computer (no hub), laptop on mains power, Auto Save OFF,
nothing else using the MIDI port (close any of our tools). Reason: the arm command writes the flag 1 only on
"computer USB, no adapter" power [I], and an interrupted write is the main risk.
1. Run `ZOOM_MS-60B Plus_System_v1.20_Updater.exe`, select "ZOOM MS Plus Series" for MIDI IN/OUT, start.
2. Pedal shows "Ready for firmware update!"; unplug and replug USB; wait for the LED to stop blinking and the
   updater to report completion; unplug and replug.
3. Check: the pedal boots, VERSION shows 1.20 with the same values as phase 0, patches and Duke still present.
4. Dump again (post1_a/b) and run `flashdiff.py pedal/pre_a.bin pedal/post1_a.bin --main main_img.bin`.
   Expected: MAIN and INFO identical (same image), flag sector erased again, bootloader and model data
   identical. Settings and file system expected identical [I] - any difference there is the most important
   finding of this phase and is written down before going on.
Stop if: the updater refuses (wrong model / reply 0x65), the pedal does not show the ready screen, or anything
other than the flag sector differs in the protected regions.
If it fails midway: Zoom's guide says to repeat the procedure; failing that, go to phase 2.

Done 2026-11-28 [D]: the user ran the official 1.20 updater the normal way; it reported completion and the pedal
restarted normally. post1_a.bin and post1_b.bin are identical. Against pre_a.bin: bootloader, flag sector (erased
again), model data, MAIN (still equal to main_img.bin), INFO, settings bank A and the whole file system are
identical; only settings bank B changed, by two appended log records of store variable 101 (current patch number,
value 0x5F) at 1A0C27-1A0C53 and 1CB6C4-1CB6CB - ordinary settings-store writes from the restarts, not from the
update. So the official update touches only MAIN/INFO (rewritten with the same bytes) and leaves patches, effects
and settings alone. Caveat: because the bytes are identical, the dump cannot prove that MAIN was physically
re-programmed; the evidence for that is the updater's completion report and the flag-sector cycle.
VERSION screen after phase 1 [D]: SYSTEM 1.20, PRESET 1.00, BOOT 1.00, CHECKSUM 4372 - identical to before.

## Phase 2 - recovery route (MAIN not running)
1. Unplug. Hold ADD (leftmost knob) + MENU (rightmost knob), plug in USB, release after a few seconds:
   dark screen, blinking LED, the pedal still enumerates as "ZOOM MS Plus Series".
2. Run the same official updater against this state.
   Open question [?]: whether the updater accepts the bootloader's replies for identity, 64 44, 12 and 01
   directly (the bootloader implements 01, 12, 64), or expects the "Ready" step first. A read-only identity
   query (`zmidi` identity only) can be done first to see what the bootloader answers.
3. Same checks as phase 1 (boot, VERSION, dumps, flashdiff).
Result: proof that a pedal whose MAIN does not start can be restored with Zoom's own tool.
Fallback if the updater will not talk to recovery mode: unplug and replug without the knobs; the pedal should
start normally because MAIN is intact (the bootloader writes nothing unless commanded).

Done 2026-11-28 [D]: ADD + MENU gave the dark screen and blinking LED. In that state the identity query answered
F0 7E 00 06 02 52 6E 00 27 00 "1.20" F7, the same as the running firmware. The user ran the official updater
against recovery mode; it reported completion and the pedal restarted normally. post2_a/b are identical; against
post1: everything identical except one more variable-101 record (current patch 0x5F) in settings bank B
(1A0C57-1A0C6B, 1CB6C0-1CB6C3). So Zoom's updater works with the bootloader directly, without MAIN's arm step.
Same caveat as phase 1: identical bytes cannot prove the re-programming itself.

## Phase 3 - our own writer, still stock bytes (needed before any modified image)
Only if phases 1 and 2 pass. Two candidate routes, to be decided then:
- (a) Repack: rebuild the updater's BIN/144 container (INFO + MAIN, 0x100-byte headers, big-endian byte sums
  at +0xFC, model mask 0x01) and check that it reproduces the original payload byte for byte. Then a modified
  container could go through Zoom's own updater. Building it byte-identical is testable offline, no pedal.
- (b) Direct tool: a Python writer that talks to the bootloader in recovery mode (0A erase, 02 write in CRC'd
  blocks, 04 finish), with a hard address allowlist 068000-149FFF that refuses anything else (protects the
  bootloader, model data, settings and file system). First run writes the unchanged MAIN/INFO and verifies
  with a 60 30 read-back (if the bootloader serves 60 30 [?]) or after reboot with a dump.
Offline work for phase 3 (no pedal): the repack builder with a byte-identity self-test, and the direct tool
with a dry-run mode that prints every command it would send.

Phase 3 offline, done 2026-11-28 [V]: tools/zpack.py rebuilds the BIN/144 container from main_img.bin and the INFO
sector, and the result is byte-identical to payload_BIN144.bin (`zpack.py selftest`). Layout confirmed: two 0x50-byte
slots at 0x68 {name, file offset, file length, flash address, flash length} = INFO {0x100, 0x1100, 0x149000, 0x1000}
and MAIN {0x1200, 0xE1100, 0x68000, 0xE1000}; each section = 0x100-byte header ("ZOOMD382" + name + body length +
used length, spaces, big-endian byte sum of the used bytes at +0xFC) + body padded with FF. INFO's used length is 1.
The MAIN AIS stream has no CRC commands (ais.py: function calls, section loads, jump only), and the bootloader walks
it without a checksum, so an in-place patch of MAIN needs only the container sum recomputed, which zpack does.
The updater exe holds the container raw at file offset 0x1DA658 (resource BIN/144). `zpack.py exe` makes a copy with
the container replaced in place (same size) and refuses anything but an INFO + MAIN container; with the rebuilt
container the copy is byte-identical to Zoom's exe. Findings: the updater also knows section types BOOT, PRST and
FILE (strings at 0x182060) - a BOOT section would rewrite the bootloader, so zpack never emits one. A modified copy
loses Zoom's Authenticode signature (Windows may warn; it still runs). Open [?]: whether the updater itself checks the
byte sums or anything else before sending (zpack keeps them correct, so a check would pass), and free code space for
patches in MAIN.

## Phase 4 - first modified firmware (one visible text change)
VERSION checksum algorithm confirmed [D]: 16-bit sum of all bytes in flash 000000+31000, 032000+36000,
068000+E1000, 149000+1000 and 1F0000+610000 (FUN_c022c364, table c028B330), shown as hex. It reproduces 4372 from
pedal/post2_a.bin. It includes the file system, so installing or removing effects changes it too.
Test change (prepared 2026-11-28, offline): the VERSION screen label "CHECKSUM" (string at C027410F, image offset
0xC5E9F, used once, by MVK 0x410f at c0223e94 in the VERSION drawer) becomes "TESTSUM". Nothing else changes: the
container differs from Zoom's in those 8 bytes plus the 2 low bytes of MAIN's byte sum; the updater copy differs
from Zoom's exe in the same 10 bytes. AIS stream still ends with JUMP_CLOSE at D13CC.
Files in work/build/phase4: main_test.bin, info_120.bin, container_test.bin,
"ZOOM_MS-60B Plus_TEST_Updater.exe" (SHA-256 fc9bc244...0627a; unsigned).
Prediction: after installing, the pedal boots normally and VERSION shows SYSTEM 1.20 / PRESET 1.00 / BOOT 1.00 with
the label "TESTSUM" and the value 4354 (4372 - 30), provided no effect was installed or removed in between.
Steps on the pedal (each needs the user's go-ahead):
1. Same setup as phase 1. Run the TEST updater the normal way. Windows may warn about an unknown publisher.
2. Check VERSION: label TESTSUM and value 4354 = the modified firmware runs. Dump and run flashdiff against
   post2_a.bin: only MAIN should differ (one 4 KB sector at flash 0x12D000), plus routine settings records.
3. Restore with Zoom's original updater; VERSION must read CHECKSUM 4372 again, and a dump must equal post2_a in
   MAIN.
Step 1-2 done 2026-11-28 [D]: the TEST updater was accepted and completed; the pedal booted normally and VERSION
showed SYSTEM 1.20 / PRESET 1.00 / BOOT 1.00 / TESTSUM 4354, exactly as predicted. post4_a/b identical; against
post2_a only MAIN sector 0x12D000 changed (MAIN equals main_test.bin) plus routine settings-bank-B records.
So Zoom's updater accepts a repacked container and the pedal runs a modified MAIN; the first modified firmware
ever installed on this unit.
Step 3 done 2026-11-28 [D]: Zoom's original updater restored stock; VERSION reads CHECKSUM 4372 again; post5_a/b
identical, and against post2_a MAIN is identical to main_img.bin again (only routine settings records differ).
Phase 4 passed: install modified -> runs -> back to stock, all with the normal update route.
If the pedal does not start after step 1: ADD + MENU recovery mode and Zoom's original updater (phase 2 route).
If the TEST updater refuses: note its message; that answers whether the updater checks the package.

## Phase 5 - USB audio test firmware (prepared 2026-11-28, offline; not installed)
Based on notes/ms80_usb.md (the MS-80IR+ runs the same USB-audio code with three extra calls). Three changes to
MAIN, all checked by disassembling the patched image (work/build/usbaudio/code_usb.dis, s3.o):
1. Mode getter c01fc2da: MVK.L1 0,A4 -> MVK.L1 1,A4 (halfword 0x0626 -> 0x2626). The pedal then always picks the
   PID 07AF audio + MIDI profile. Other callers of the getter: the 64 0A settings snapshot (reports 1) and the
   dormant USB AUDIO menu setter c01d686c; nothing else.
2. A 32-byte hook over dead code at C01DC6A0 (one whole fetch packet inside the user-IR loader C01DC698, whose
   only caller c01dd048 is itself never referenced): STW B3; CALLP c0294520 (the original -3.8 dB trim);
   CALLP c021e894 (USB OUT read); CALLP c021e9f4 (mix); CALLP c021e880 (USB IN write); LDW B3; NOP 4; BNOP B3,5.
   Assembled with TI cl6x 8.5 (build/usbaudio/stub.asm, link.cmd) and cross-checked against hand encoding.
3. The per-block runner's call at c0294358: CALLP c0294520 -> CALLP c01dc6a0 (word 0x10003C12 -> 0x1E906C12).
Order matches the MS-80IR+ runner (trim, OUT, mix, IN, then volume c0294920 and the DAC stage c0293ac0).
The three USB stages take no arguments; the endpoint glue only calls its driver hook when the hook pointer
(B14[181]/[182]) is non-zero, so it is inert before the host opens the audio interface (same code as the
MS-80IR+, whose PROT fetch-packet bit covers the load delay). MONITOR BALANCE reads 50 and the USB gains 1.0 on
this pedal (live snapshot), so playback and record are both audible by default.
Files: build/usbaudio/main_usb.bin, container_usb.bin, "ZOOM_MS-60B Plus_USBAUDIO_TEST_Updater.exe"
(SHA-256 c853592e...1b047f; unsigned); 33 bytes of MAIN changed. Predicted VERSION checksum 43B8 (4372 + 70),
provided no effect was installed or removed.
Expected on the computer: the pedal enumerates as VID 1686 PID 07AF with MIDI plus a 2-in/2-out 44.1 kHz audio
interface on Windows' own USB audio driver; ASIO through ASIO4ALL. Risks: the host may not accept the profile, or
audio may glitch (ring sizes behind run-time driver pointers are not fully known); the pedal's audio path itself
only gains the mix stage. Way back: Zoom's original updater (normal route, or ADD + MENU recovery).
Installed 2026-11-28 [D]: the USBAUDIO TEST updater completed; VERSION shows CHECKSUM 43B8 as predicted. Windows
enumerates USB\VID_1686&PID_07AF (composite) with MI_00 (audio) and MI_03 (MIDI), both on the in-box usbaudio
driver (wdma_usb.inf, USB Audio 1.0 class), and creates two active endpoints named "Line" on device "ZOOM MS Plus
Series": render and capture, each 2 channels, 44,100 Hz, 32-bit PCM (WAVEFORMATEXTENSIBLE). MIDI still answers
the identity request. post6_a/b identical; against post5 only MAIN sectors 096000, 0B6000 and 134000 changed
(the three patch sites; MAIN equals main_usb.bin) plus routine settings records. No USB AUDIO menu (not added
by this patch, as planned).
Playback tested 2026-11-29 on an Android phone over USB-C [D]: YouTube audio plays from the pedal's outputs mixed
with the live bass; a left/right test track gives "left" on OUTPUT L and "right" on OUTPUT R, so host channel 1
goes to L and channel 2 to R (each output jack is mono, hence always the headphone's left earpiece). Recording
(pedal -> host) also works on the same phone (user, 2026-11-29). Phase 5 passed: the MS-60B+ works as a
2-in/2-out USB audio interface with this 33-byte patch. Still open: Windows/ASIO4ALL use, latency and long-run
glitch behaviour, and the USB AUDIO menu (monitor balance / record gain are fixed at 50 / 0 dB).

## Phase 6 - USB AUDIO menu (prepared 2026-11-29, offline; not installed)
On top of the phase-5 image, one byte: the MENU list (RAM 0xC028AF78, 20 u32 item ids, filled from an RLE24 .cinit
record where the list is stored literally at image offset 0xD0123) gets item 3 (USB AUDIO) in place of item 27
(HELP), the last entry; image byte 0xD016F 0x1B -> 0x03 (not the record's delimiter 0x47). The list cannot grow:
the words after it (0, 1, 2, 0) belong to other data, and its length 20 is also cinit data. Decoding the patched
cinit record gives [25,14,9,30,17,10,18,19,24,6,22,28,29,23,4,5,16,12,7,3] followed by the unchanged 0,1,2,0.
The user chose HELP as the item to give up.
USB AUDIO screen (descriptor c028B7BC, rows at c028AD2C) [V]: MONITOR BALANCE 0-100 (getter c01fc2c4 -> 11F03FC8,
setter c022784c, apply c022e62e -> c0228a00 recomputes the monitor gains), RECORDING GAIN 0-30 shown in dB
(formatter c022e64c = value - 15, getter c01fc2ac -> field 8, setter c022782c, apply c022e620 -> c02289d0 recomputes
the record gain), USB AUDIO mode (getter c01fc2d8, now fixed at 1; setter c01fc018 stores 0; apply c022e63a calls
c0237b0c and c0237b34, which restart USB with the getter's value - changing this row is expected to do nothing
except possibly a USB reconnect, so it should be left alone). MONITOR BALANCE is not saved (reset at boot);
RECORDING GAIN is settings field 8 and is saved.
Files: build/usbmenu/main_usbmenu.bin, container_usbmenu.bin, "ZOOM_MS-60B Plus_USBAUDIO_MENU_TEST_Updater.exe"
(SHA-256 2901e77a...df68ec5). Predicted VERSION checksum 43A0 (43B8 - 24). Risk: the USB AUDIO screen code has never
run on this model (its bitmaps and rows exist in this build). Way back: the phase-5 updater, or Zoom's original.

## Phase 7 - USB MONITOR / USB REC GAIN items like the MS-80IR+ (prepared 2026-11-29; details notes/usb_menu_port.md)
Built on the phase-5 image (HELP intact), 1,819 bytes changed: MENU list moved to C0203828 and extended to 22
entries [25,14,9,30,17,10,18,19,24,6,22,28,29,23,4,5,16,2,3,12,7,27] (USB MONITOR = id 2, USB REC GAIN = id 3, after
ECO; HELP back last; BATTERY TYPE and ECO kept); list length cinit 20 -> 22; new descriptors at C02037E0/C0203804
using the stock single-value screen (enter c021fe44) with new 288-byte handlers at c022e620-c022e73f; MS-80IR+
label (40x45) and picture (78x77) bitmaps copied to c025d250-c025da5f; press-to-return set widened to ids 2..6.
Checked by me [V]: the three list-base MVK/MVKH pairs, the two descriptor builders, c0203292 (ADD -2 / CMPLTU 4),
the decoded list and descriptors, the rendered bitmaps, 1,819 changed bytes, image length unchanged, predicted
VERSION checksum D6E3 (base pedal/post7_a.bin). The reused areas' only outside references are copies inside the
compressed .cinit stream (initial data of the old rows table and descriptors), not live pointers.
File: build/usbmenu2/"ZOOM_MS-60B Plus_USBMENU2_TEST_Updater.exe".
Installed 2026-11-29 [D]: the first run of the updater crashed partway (no Windows event logged); the pedal was then
on PID 07A1 and its identity query answered "1.00" instead of "1.20" (bootloader waiting, update interrupted).
Rerunning the same updater with the pedal left plugged in completed; VERSION shows CHECKSUM D6E3 as predicted. The
container in the exe was checked against the phase-5 one (same layout, sums valid), so the crash was not the file.
No flash dump taken (user's choice). Menu test by the user: both items appear with correct graphics after ECO MODE,
open, the knob changes the values, press returns. Android [D]: REC GAIN -15..+15 dB changes the recorded level
(same note, seen and heard); MONITOR works, phone muted only at 0 and bass only at 100, already well audible at 1 -
Zoom's linear-per-side law (a/50, b/50), not a patch fault. Still to check: REC GAIN kept across a power cycle.

## What success unlocks
Phases 1-2 make a failed custom MAIN recoverable with Zoom's tool; phase 3 gives a way to install a modified
MAIN. Only after that would a first harmless modification be tried (e.g. a changed version text), then the
parked ideas (USB audio, footswitch gestures). Bootloader writes stay out of scope throughout.
