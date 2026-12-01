# Phase 8: CUSTOMIR support in the firmware (irpatch, 2026-11-29 onwards)

**Current state (2026-12-01).** The pedal runs phase 8D (`build/irpatch8d`, CHECKSUM 3D23 with CUSTOMIR1; section
13). CUSTOMIR1-3 (ids 0900A002-4, SFX) are installed with the v2 FIR kernel at dspload 68 (section 16), confirmed
by ear. IRs: CUSTOMIR1 = Hartke45XL-D112-Cap-1in, CUSTOMIR2 = SL_Sunn_215_C, CUSTOMIR3 = SL_Ampeg_115-410_C.
They are managed with the CustomIR Manager (section 15). Both the effects and the firmware are published on
GitHub for community testing; the firmware only as a patcher, with no ZOOM code. The whole analysis is public too
(section 17). Nothing is open. Sections 1-12 are the history of how
phase 8 got there; where they disagree with later sections, the later ones hold.

Base: phase-7 image build/usbmenu2/main_usbmenu2.bin, so the USB audio interface (phase 5) and the USB MONITOR /
USB REC GAIN menu items (phase 7) are carried over unchanged. The CUSTOMIR effects (zoom firmware/customir) stay
separate files, installed apart from the firmware (user's choice).
Tags: [V] read in code (addresses given), [I] inferred, [?] open. Sections 1-7 were written offline, before
anything was run on or sent to the pedal.

## 1. What it does
1. **Automatic amp-cabinet bypass** (the MS-80IR+ rule, ms80_ir.md section 3).
   - While a CUSTOMIR effect (ids 0x0500A002..4) is anywhere in the chain, every amp-class slot gets the value
     1 ("OUTPUT = AMP", amp cabinet off) instead of 2 (LINE), passed to its descriptor +0x10 handler at chain
     rebuild.
   - Removing the CUSTOMIR (the next rebuild) gives the stock value back.
   - As on the MS-80IR+, it depends on the IR effect being in the chain, not on whether it is switched on.
   - The amps still load their own .ZIR files (per-slot buffers on the MS-60B+, so no conflict). Only the flag
     changes.
2. **One CUSTOMIR per chain.**
   - When the library offers a CUSTOMIR for a slot while another slot already holds one, the candidate's DSP load
     reads as about 1000.
   - The stock budget check (270) therefore refuses it, the same way it refuses any effect that does not fit.
   - Changing the CUSTOMIR slot itself to another CUSTOMIR, e.g. CUSTOMIR1 -> 2, stays allowed (that slot is
     skipped).

## 2. Code paths [V]
- Chain rebuild FUN_c01f89d4: for each of the 6 positions, k = c01fc0d0(pos), valid if c01d60e4(k).
  - Amp-class slots (C019E260[k] bit 7, FUN_c01cd444) get their .ZIR loaded (c01dbbe4).
  - Then every slot's handler is called: c01f8990(inst = c0211ab8(k), flag = c01d5c94(), ctx = c0211e50()).
  - c01d5c94 = c01fc2e4() ? 1 : 2, where c01fc2e4 reads the OUTPUT setting at 11F03FAC.
  - c01d5c94 has this single caller (CALLP at c01f8a40). c01f8990 is called only from here.
- Slot effect ids: C029587C + 84*k (FUN_c01e8970). Chain length: u16 at C0295CBA. Ids are matched against the id
  list C01A19B8 by c01cb8e8 / c01cdbc4, so these are the full 32-bit effect ids.
- Library type-change budget check (c01c3cxx, the 270.0 at c01c3d2c):
  - it sums c01cdbc4(id) over the chain slots except the slot being changed (C019D9D8, getter c01e6508);
  - it then adds c01cdbc4(candidate id) (CALLP at c01c3d18, candidate in B13 -> A4) and refuses above 270.0.
- The other 270.0 sites:
  - c01d978c (ADD): chain total + the smallest library load (B14[293], minimum taken at c01cc8d4) -> "can anything
    be added";
  - c0204fe8: chain total >= 270;
  - c01cce74: the initial value of that minimum.
  - None of them knows the candidate, so the type-change check is the place for the rule.

## 3. New code (TI cl6x 8.5, build/irpatch)
| function | address | size | source | what |
|---|---|---|---|---|
| cab_flag | c01dc6c0 | 96 B | irpatch.c (-O2 -ms3) | 1 if 11F03FAC != 0; else 1 if C019E260[inst[0]] bit 7 and cir_in_chain(-1); else 2 |
| cand_load | c01dd040 | 64 B | cand.asm | if id is CUSTOMIR and cir_in_chain(-2): return 0x447Axxxx (about 1000.0f); else tail-call c01cdbc4(id) |
| cir_in_chain | c02027c0 | 128 B | scan.asm | 1 if a slot j < min(n, 6), j != skip (-2 = C019D9D8), holds id 0x0500A002..4 |

- Register contract: cir_in_chain clobbers only A0, A4, A6-A8, B1, B2, B4-B6, B8, B9.
  - cand_load keeps the id in A3, its return address in B7 and the not-a-CUSTOMIR flag in A2.
  - cab_flag is plain compiled C: it saves B3 on the stack and assumes the standard convention.
- Retargeted calls (only the 21-bit displacement changes, verified by decoding old and new targets):
  - c01f8a40: CALLP c01d5c94 -> cab_flag (1fba4a93 -> 1fc79013);
  - c01c3d18: CALLP c01cdbc4 -> cand_load (1013d893 -> 10326813).

## 4. Free space used, and why it is dead [V]
- **R5 c01dc6c0-c01dc71f** (3 fetch packets): the rest of the user-IR file loader C01DC698.
  - Its only caller, c01dd048, is itself unreferenced.
  - The phase-5 hook occupies c01dc6a0-c01dc6bf and ends with BNOP B3,5 inside its own packet.
- **R7 c01dd040-c01dd07f**:
  - the tail of the getter c01dd030 (no CALLP, no B, no MVK pair, no data word);
  - the user-IR playback loader c01dd048 (no references, ir_path.md section 2).
  - The live c01dd020 ends inside the untouched packet c01dd020.
- **R6 c02027c0-c020283f**: the old USB AUDIO rows helper c02027c0.
  - Its only caller was c022e714, which the phase-7 code overwrote. No data word or MVK pair points at it.
  - The function before it returns at c02027b4, and c0202840 (live) starts the next packet.
- build.py checks that all three regions still hold the stock bytes, i.e. that phases 5-7 did not use them, before
  writing.

## 5. Result
| file | sha256 |
|---|---|
| build/irpatch/main_irpatch.bin (857,036 B; 268 B differ from phase 7) | 4e23bd72...b75ac63b |
| build/irpatch/container.bin (270 B differ from phase 7: code + MAIN byte sum) | 11c82334...829b6bf9 |
| build/irpatch/ZOOM_MS-60B Plus_IRPATCH_TEST_Updater.exe (unsigned copy, zpack exe) | ac088adf...1ca6ddf |

- Changed flash sectors vs phase 7: 07D000, 096000, 0B2000, 0BC000.
- Predicted VERSION checksum **C1BA**: D6E3 + MAIN byte-sum delta (-5,417). This holds only if no effect was
  installed or removed since D6E3; installing the CUSTOMIR effects changes it again.
- Disassembly of every patched region from the built image: build/irpatch/patched_regions.dis.

## 6. Risks and open points
- [I] On the MS-60B+, flag 1 is what OUTPUT = AMP sends. That it switches the amp models' cabinet off is the
  documented meaning of OUTPUT = AMP; check by ear first (OUTPUT = AMP on stock firmware).
- [I] Only amp-class slots get the forced flag. A CUSTOMIR is amp-class too, but its +0x10 handler is 0, so
  c01f8990 never calls it.
- [?] Patches saved earlier with two CUSTOMIRs still load (the rule only acts in the library).
- [?] Whether the chain rebuild runs when OUTPUT is changed in the menu (c0220eb8 is a caller; likely).
- Way back: the phase-7 updater, or Zoom's original updater (normal route or ADD + MENU recovery).

## 7. How to test on the pedal (each step needs the user's go-ahead)
1. Same setup as phase 7. Run "ZOOM_MS-60B Plus_IRPATCH_TEST_Updater.exe".
   - VERSION should show CHECKSUM C1BA.
   - USB audio and the two USB menu items still work.
2. Without any CUSTOMIR: amps sound as before (cabinet on with OUTPUT = LINE).
3. Install CUSTOMIR1 + MBCSTIR1.ZIR (separate step, StompHacks safe sequence). Add it after an amp: the amp's
   cabinet goes away (compare with OUTPUT = AMP). Remove CUSTOMIR1: the cabinet comes back.
4. With CUSTOMIR1 in the chain, try to set another slot to CUSTOMIR2/3: refused. Changing the CUSTOMIR1 slot to
   CUSTOMIR2: allowed.

## 8. Installed 2026-11-29
The user ran "ZOOM_MS-60B Plus_IRPATCH_TEST_Updater.exe" (completed without a crash); VERSION shows CHECKSUM C1BA,
exactly as predicted. The pedal now runs phase 8 (phase 7 + CUSTOMIR support). Not yet tested: the cabinet bypass
and the one-CUSTOMIR rule (need CUSTOMIR installed), and a recheck of the phase-7 menu items / USB audio.

## 9. CUSTOMIR1 installed 2026-11-29
- Read-only full backup first: work/pedal/backup_2026-11-29_pre_customir (217 files, 3.6 MB, all 100 patches).
- `pedal_diy.py install MBCSTIR1.ZD2` (StompHacks copy in C:\tmp\customir-build-20261129-195046): autosave OFF
  confirmed by the pedal, ZD2 + ZIC + effect list written and read back, 0 retries.
- `customir/tools/zir_upload.py MBCSTIR1.ZIR` (Hartke45XL-D112-Cap-1in, irconv.py): uploaded and read back
  identical; effect list untouched.
- Waiting for the user's audition (scratch patch, never saved): IR audible, amp cabinet off while CUSTOMIR1 is in
  the chain, back when removed. The VERSION checksum is no longer C1BA (file system changed).

## 10. Finding: one amp per patch is a stock rule; CUSTOMIR moved to SFX; phase 8b (2026-11-29)
- On the pedal (phase 8 + CUSTOMIR1 as group 05): an amp and CUSTOMIR1 exclude each other, preamps are fine, no
  PROCESS OVERFLOW; two stock amps are refused as well -> Zoom's own one-amp-per-patch rule [D]. Every stock effect
  has group 05 and INFO 0x80 together, so which marker the rule uses could not be told from the stock set; the rule
  itself was not found statically (no group-5 test next to the id lookups; the class bit 7 has one reader, the .ZIR
  loader).
- User's decision: CUSTOMIR belongs in the list with BPM and LoopRoll = group 09 SFX on the MS-60B+. New ids
  0x0900A002/3/4 (Cycle Probe's former 0900A002 is free by the user's decision; MBPROBE is not on the pedal),
  container category "SFX" (build.sh patches the temporary StompHacks copy's group-name table to the MS-60B+
  names), INFO word0 0x80 kept so the .ZIR still loads.
- Phase 8b firmware = phase 8 with the CUSTOMIR id base 0x0500A002 -> 0x0900A002 in cir_in_chain (MVKH at c02027ec)
  and cand_load (MVKH at c01dd04c): 2 bytes differ from 8a. Files: build/irpatch/main_irpatch.bin
  (sha256 9cae993c...), container.bin, "ZOOM_MS-60B Plus_IRPATCH_8B_TEST_Updater.exe"; 8a kept in build/irpatch/v8a.
- If the one-amp rule keys on INFO 0x80 rather than the group, CUSTOMIR in SFX will still exclude amps; then the
  rule has to be found and exempted in firmware.
- 2026-11-29 swap on the pedal: old MBCSTIR1 (0x0500A002) uninstalled (readback ABSENT; MBCSTIR1.ZIR kept, readback
  identical); user ran the 8b updater -> VERSION CHECKSUM 8729 (file system changed since C1BA, so not predicted);
  new MBCSTIR1 (0x0900A002, SFX) installed and read back, 0 retries. Waiting for the amp + CUSTOMIR1 test.

## 11. Live read-only diagnosis (2026-11-29, tools/zmem.py SysEx 03, patch: SUN CB amp + CUSTOMIR1, unsaved)
User report: both effects fit (SFX move works), but no IR is heard and the amp cabinet stays on.
- BUG (mine): MVK sign-extends, so the class table is 0xC01AE260 (not C019E260) and the "slot being changed" word
  is 0xC01AD9D8 (not C019D9D8). cab_flag read the wrong class byte and cir_in_chain the wrong skip slot. Same slip
  in ir_path.md sections 1/4 (C019E260 there means C01AE260).
- Live values: chain length 2; slot ids k0 = 050000A0 (SUN CB), k1 = 0900A002 (CUSTOMIR1); class C01AE260 =
  80 80 20 20 20 20 (both amp-class, so INFO word0 0x80 works in group 09); C01AD9D8 = 1; 11F03FAC = 1.
- 11F03FAC = 1 made cab_flag return 1 at once (stock value), so the bypass could not act. If the user's OUTPUT is
  LINE, then 1 = LINE (cabinet on) and the cabinet-off value is 2: my reading of c01d5c94 was inverted. [to confirm]
- IR buffers: k0 (amp) holds its cabinet IR; k1 (CUSTOMIR1, 0xC0278910) is all zero - not even the firmware's
  missing-file impulses - so the .ZIR loader did not run for k1 after the effect was added. [why: to find]
- Correction: the MS-60B+ MENU has no OUTPUT item. f27 (11F03FAC) is set from the OUTPUT AMP/LINE choice screen,
  item 11 (residue_ui.md section 5; "Show OUTPUT SETTING at start-up"), handler c0220e8c: f27 = (event == 6), then the
  chain set-up c01f89d4 runs. Which choice gives event 6 (AMP or LINE) is [?]; live f27 = 1 on the user's pedal.
- The OUTPUT SETTING item 11 is shared MS Plus code that the MS-60B+ never opens (not in its menu list, no
  c0203218(11) caller), so f27 stays at its default 1 and c01d5c94 always returns 1 on this model [V/I].
- The handler c01f8990 calls is descriptor word 8 (+0x20) = Fx_UpdateIR in the amp ZD2 (SVT_1U: Dll_SVT stores
  0x2E14 at desc[8]; param table has no other hook). Fx_UpdateIR(inst, flag, ctx) ignores the flag: it reloads/mixes
  the three cabinet IRs (Fx_DynIR_Data_LoadandMix) and opens the wet mute. So on the MS-60B+ the flag cannot switch
  the cabinet off; phase 8's cab_flag idea is void. [V]
- Workable route (the firmware's own missing-file behaviour): when a CUSTOMIR is in the chain, give amp slots the
  neutral cabinet (three unit impulses) instead of their .ZIR, then Fx_UpdateIR remixes it -> no cabinet colour.
  Hook the single loader call c01f8a2c (CALLP c01dbbe4) in the chain set-up. Amp level will change (unit impulse vs
  the stock IR's gain) [I].
- Chain set-up c01f89d4 runs from the slot-load routine (c01f8d28) only when bit 0 of a status word is clear, from
  c01f8f2e, from the OUTPUT handler c0220eb8 (unreachable here) and c02914c8. Why CUSTOMIR1's buffer stayed zero
  after it was added is still [?].

## 12. Phase 8c (prepared 2026-11-29, offline): what actually works on the MS-60B+
Live read after the user changed the amp model and back: the amp's buffer reloaded, CUSTOMIR1's stayed all zero
(no missing-file impulses either), so the chain set-up skipped slot k1 entirely.
- Cause [V code + live values]: the per-slot gate c01d60e4(k) needs c01f6ca0(k): C019FB68[k] (the slot effect's
  group: live 5, 9) == B14[32] (DP 0xC0296420 + 0x80; live 5 = BASS AMP), and not one of the special effects
  (c01d5e14). So .ZIR files load only for BASS AMP group effects with class 0x80 - the same group the one-amp rule
  covers. Hence a firmware hook is needed whatever group CUSTOMIR uses.
- 8c = phase 7 + (no cab_flag; 8a/8b's c01f8a40 hook is gone):
  - ir_gate (c01dcfc8) replaces CALLP c01d60e4 at c01f8a00: CUSTOMIR ids pass, everything else stock.
  - ir_load (c01dcf00) replaces CALLP c01dbbe4 at c01f8a2c: while a CUSTOMIR is in the chain, amp slots get the
    firmware's missing-file cabinet (zeros, 1.0 at floats 511/1023/1535) -> Fx_UpdateIR remixes it: no cabinet
    colour; CUSTOMIR slots and chains without one load as stock.
  - cand_load (c01dd040) at c01c3d18 and cir_in_chain (c02027c0) as before, now with the correct slot-being-changed
    address 0xC01AD9D8 and CUSTOMIR ids 0x0900A002..4.
  - Space: the on-pedal WAV import driver c01dcee0 (only caller c01c1ca8, SysEx 64 27) now returns -1 at once
    (its own error code -> status 0E); its body c01dcf00..c01dd02f and exclusive helpers are dead. Never used on
    the MS-60B+ (no app sends 64 27 to it; the MS-80IR+ loader binds only its own PID).
  - 526 bytes differ from phase 7. main_irpatch8c.bin sha256 78e8a6c4...; updater
    "ZOOM_MS-60B Plus_IRPATCH_8C_TEST_Updater.exe" (sha256 b4f8bf98...); hook sites disassembled from the image in
    build/irpatch8c/patched_regions.dis.
- Still [?]: whether the chain set-up runs when an effect is added/removed (it ran on an amp model change); whether
  c01c3d18 is the decisive one-CUSTOMIR check (it sits in a library drawing routine); amp level with a unit-impulse
  cabinet.

### 12.x 8C live check (2026-11-29, read-only zmem)
Chain amp (050000a0) + CUSTOMIR1 (0900a002): k0 buffer = 3 unit impulses (amp cabinet neutralised by ir_load),
k1 buffer = byte-exact MBCSTIR1.ZIR (ir_gate lets the SFX effect load its .ZIR). Both class 0x80. Removal test pending.
- Removal test passed (live read): with CUSTOMIR1 removed, the SUNN amp's buffer held its own SUNN_AU.ZIR again
  without any model change.
- User report: with CUSTOMIR1 in the chain the amp's Cabinet knob still changes the level (100 quieter, 0 louder).

## 13. Phase 8d (2026-11-29, offline): level-neutral amp cabinet
- Cause [V, amp ZD2 code + live state]: every amp links Zoom's DynIR library. The working IR (C0378000 = slot SDRAM
  region start, = w0*IR0+w1*IR1+w2*IR2, live fit w = 1,0,0) is convolved and the result multiplied by DynIR state
  word 1 (region + 0x81334; copied from the amp's _Fx_DynIR_Coe[1]); then the amp mixes
  dry*state[24] + cab*state[25], with Fx_CabMix_edit setting state[25] = Blend_Coe_tbl[v], state[24] =
  Blend_Coe_tbl[100-v] (0 .. 0.5012 at 50 .. 1.0). Coe[1] per amp (cabinet make-down): B15N -24, SVT -23.5,
  AG750 -4.5, SWR400 -16, EBH360 -15, MINIMARK -11.5, TE400 -11, B-MAN100 -18, AC370 -12, SUNN -11 (live 0.2818),
  MONOTONE -19.5 dB. With 8c's unit impulses the cab path is that much quieter than the dry path.
- Fix: ir_load writes impulses of height 1/Coe[1] (table by amp id 0x050000n0, n = 1..11; 1.0 for anything else),
  so cab path == dry path and the Cabinet knob no longer changes the sound or level while a CUSTOMIR is in the chain.
- Space: ir_load moved to R9 = c01dcda0-c01dce9f, the WAV converter c01dcd90 (only caller c01dcf8c inside the dead
  import driver; whole fetch packets only, c01dcd80 and c01dcea0 are shared with live code and untouched); table
  cab_inv at c01dcf80 (R8), ir_gate c01dcf00. ir_load disassembly checked by hand (irpatch8d.dis).
- Build: cl6x -mv6740 --abi=eabi -O2 --mem_model:data=far --mem_model:const=far -k; lnk6x link.cmd; python -I
  build/irpatch8d/build.py; zpack build/exe. 628 B differ from phase 7 (546 from 8c). main_irpatch8d.bin sha256
  8a707d67...; updater "ZOOM_MS-60B Plus_IRPATCH_8D_TEST_Updater.exe" sha256 45a6a366...
- 8D installed 2026-11-29, live read: table at c01dcf80 as built; chain SVT (05000020) + CUSTOMIR1: SVT buffer =
  impulses 14.9624 at 511/1023/1535, DynIR state[1] 0.0668 -> cab path gain 1.0000 (Cabinet at 100: dry 0, cab 1);
  CUSTOMIR1 buffer = MBCSTIR1.ZIR. User audition: Cabinet knob 0..100 makes no audible change. Phase 8D confirmed. MENU > VERSION CHECKSUM 3D23 (8D + CUSTOMIR1 installed).
- 2026-11-30: CUSTOMIR2 (0900a003) and CUSTOMIR3 (0900a004) installed with pedal_diy (autosave OFF ACK,
  read-back verified). No MBCSTIR2/3.ZIR yet -> firmware impulses -> kernel plays the EQ'd dry signal. Next: the
  one-CUSTOMIR-per-chain test (cand_load at c01c3d18).
- 2026-11-30 user test: with amp + CUSTOMIR1 in the chain, adding CUSTOMIR2 in another slot is refused. One-CUSTOMIR
  rule confirmed. (Swapping the CUSTOMIR slot 1->2/3 and CUSTOMIR3-alone not reported yet.)

## 14. CUSTOMIR DSP load, measured (2026-11-30)
CIR PROBE (customir/probe, XXCIRPRB id 0x09001100, kernel = customir.c with use_fir forced to 1, full 1,536-tap FIR)
alone in an unsaved scratch patch; USB recording dsp-probe/OutputL.wav (channel A) and OutputR.wav (channel B),
decoded with customir/probe/decode_probe.py (skip 3 s).
- Mean: 21,054 cycles per 16-frame call (very stable, 21,031-21,137 over 30 s) = ~91.5 load units at 230 cycles/unit.
- Peak: ~29,700-30,600 typical, up to 34,500 (= 132-150 units). Peak/mean = 1.44 (Duke DI: 1.42).
- Declared dspload 80 (= ~18,400 cycles) is ~14% low against the mean.
- 2026-11-30: dspload raised to 92 (customir/tools/make_manifests.py), CUSTOMIR1-3 rebuilt (0 FAIL, DIY-OK; load-80
  builds kept in customir/out/load80) and reinstalled (uninstall + install each, read-back verified). MBCSTIR1.ZIR
  survived the uninstall (read back byte-identical). CIR PROBE uninstalled.

## 15. CustomIR Manager (2026-11-30, exe rebuilt 2026-12-01)
App in `customir/manager` (tkinter + WinMM ctypes, no dependencies, no Zoom driver; README there).
- Shows per CUSTOMIR whether the effect and its .ZIR are on the pedal; the IR's source name comes from a local
  history keyed by SHA-256.
- Converts WAV/.ZIR with irconv and uploads through StompHacks file_session (free-space gate, read-back, clean abort).
  Writes only MBCSTIRn.ZIR, and only when that CUSTOMIR is installed.
- Mock self-test 14/14, including a dead or mute pedal mid-transfer.
- The Store Python virtualises %APPDATA%, so history written by it lands in its LocalCache, not where the exe looks.

Live results:
- 2026-11-30, first uploads (script version): SL_Sunn_215_C.wav -> CUSTOMIR2 and SL_Ampeg_115-410_C.wav ->
  CUSTOMIR3, both read back byte-identical (sha 9681854b..., ff0aaf7e...).
- 2026-11-30, buffer checks (tools/zmem.py): SVT (05000020) + CUSTOMIR2: buffer = SL_Sunn_215_C exactly, SVT cabinet
  neutral (impulses 14.9624 x cab gain 0.0668 = 1.0000). SVT + CUSTOMIR3: buffer = SL_Ampeg_115-410_C exactly,
  cabinet neutral. All three slots confirmed live.
- Exe, first build 2026-11-30: PyInstaller 6.22.3 onefile, 11.3 MB, sha dccf881c... (kept in C:	mp\cirm-old).
- Exe rebuilt 2026-12-01 from the same source (--clean): sha 6b6c8346...; self-test 14/14; read the pedal without
  errors. Write test through the GUI: Hartke45XL-D112-Cap-1in.wav reloaded into CUSTOMIR1, read back identical
  (b76b8173, the same IR as before). The README's build line had C:	mp written as a tab character; fixed.

## 16. FIR kernel v2: measured load (2026-12-01)

v2 kernel (4 outputs per pass, DOT4 at ii=8, 6-term correction for overwritten history; v1 kept in
`customir/archive/customir_v1.c`), probed with `customir/probe/build_v2/XXCIRPRB.ZD2`, decoded by `decode_probe.py`:

| | v1 | v2 |
|---|---|---|
| Mean cycles / 16-frame call (116 readings) | 21,054 | 15,471 (min 15,456, max 15,526) |
| Mean load units (~230 cycles/unit) | 91.5 | 67.3 |
| Peak channel, typical | ~30,000 | ~27,400 (mean 28,551) |
| Peak channel, max | 34,500 | 35,968 |

-27% mean. The MAC loops alone are 4 x 384 x 8 = 12,288 cycles; the ~3,200 rest is EQ/smoothers, loop setup and
cache traffic to the SDRAM slot buffer. Peaks are dominated by interrupts/cache misses, not the kernel's work.
Recordings: `dsp-probe/CIRPROBEV2OUTPUTL.wav` (mean), `CIRPROBEV2OUTPUTO.wav` (peak).

Rebuilt CUSTOMIR1-3 with v2 at `"dspload": 68` (build /c/tmp/customir-build-20261201-155155, all reports clean,
classify DIY-OK; old builds in `customir/out/load92`). Probe uninstalled, then uninstall+install of each effect,
all read-back-verified. The .ZIRs survived: CUSTOMIR1 Hartke b76b8173, 2 Sunn 9681854b, 3 Ampeg ff0aaf7e.
Confirmed by ear on the pedal 2026-12-01: v2 sounds the same as v1.
To measure again: see customir/README.md, DSP load.

## 17. Publication (2026-12-01)
Both are public on GitHub, for testing with the ZOOM pedal user community. User's rules: nothing that could make a
repository illegal (no ZOOM firmware, updaters, effects or IRs, no third-party IRs). Every README and release says,
near the top, that it is for testing, unofficial, not made or supported by ZOOM, and (for the effects) that they
only work on the community test firmware. Repositories are MIT (Matheus Brasil).

- https://github.com/matheusbrasil/customir (local `zoom firmware/customir`):
  - Contents: effect source, tools, the Manager source and tests, the probe source.
  - Git-ignored: build outputs, `tables.bin`, every .ZIR/.WAV and `tools/local.env` (local build paths).
  - Release v1.0: `CustomIR-v1.0-MS-60B-Plus.zip`, holding the Manager exe, the built MBCSTIR1-3 .ZD2/.ZIC at
    load 68, a README.txt with install steps and SHA-256 sums, and both licences (zip sha256 2b1ea944...). The exe
    is also attached on its own (sha256 6b6c8346...). Both uploads were downloaded back and match.
  - Tag v1.0 moved to the latest README commit at the user's request.
- https://github.com/matheusbrasil/unofficial-zoom-ms60bplus-firmware (local `zoom firmware/unofficial-zoom-ms60bplus-firmware`):
  - The built 8D updater and image are ZOOM's 1.20 firmware with about 3.2 KB changed, so they are not published.
  - `patcher/make_test_updater.py` (stdlib Python) instead takes the user's own official updaters, checking each
    by SHA-256: MS-60B+ 1.20 (2ea2ccf3...) and MS-80IR+ 1.10 (0a8693c4...).
  - It applies `patch_8d.json`: 20 runs of our bytes, 1,200 B. It also copies the four phase-7 menu pictures
    (2,040 B, which phase 7 had taken from the MS-80IR+ firmware) from the user's MS-80IR+ image.
  - It checks the patched MAIN (8a707d67...), the container (654f9a8f...) and the output updater (45a6a366...),
    and refuses to overwrite a file.
  - Run against the local official updaters, it reproduces build/irpatch8d's updater byte for byte.
  - None of the 1,200 literal bytes occurs as a run of 12 bytes or more in the stock image. They are our code, data
    records, CALLP/MVK re-encodings and the 22-entry menu list.
  - `docs/CHANGES.md` lists every site by phase. `src/` holds our phase 5/7/8D sources. Excluded: compiler-generated
    .asm, and `usbdata.asm`, which contains the MS-80IR+ bitmaps.
  - Container: the slot table is as zpack.py describes (name, offset in the container, length incl. header, flash
    address, flash length): INFO 0x100 / 0x1100, MAIN 0x1200 / 0xE1100, in both the MS-60B+ 1.20 and MS-80IR+
    1.10 updaters. There are only two slots (0x68 and 0xB8); 0x108 is already the INFO section header, which
    also starts with "INFO". An earlier patcher loop read that as a third slot, which is where a wrong
    "0x1000, 0x1" reading came from. Fixed 2026-12-01: slots are only read below +0xE0. MAIN was never affected. The fix is pushed (commit
    1d1b393); the output is still the tested 8D updater, byte for byte.
- Credits, in both READMEs:
  - thammer/stomphacks: the ZD2 pipeline, effect ABI contract, `pedal_diy.py`, the id scheme, safety rules, and
    the vendored `file_session.py` and `mock_pedal.py`, unchanged;
  - thammer/zoom-explorer: SysEx protocol facts used in the analysis (no code);
  - mungewell/zoom-zt2, which both build on;
  - `zic.py`, from the user's duke-di.
- Analysis (2026-12-01): https://github.com/matheusbrasil/firmware-ms60bplus-analysis (local
  `zoom firmware/firmware-ms60bplus-analysis`, MIT, commit a2bb4a7). It mirrors work/:
  - REPORT.md, the 22 notes, 14 names_*.tsv tables, the DSP tables and 60 tools plus the Ghidra loaders;
  - five new guides in docs/: SAFE_PATH, ADDING_FEATURES, AI_AGENTS, FEATURE_INDEX, TOOLS;
  - a new tools/extract_main.py, which takes payload, MAIN and INFO out of an official updater with byte-sum
    checks. Its output is identical to main_img.bin, payload_BIN144.bin and ms80/main_img.bin.

  Left out: decompiler output (notes/abi_loader.txt, fw*.c), disassembly listings, the 118 rendered UI bitmaps,
  the user's patch list, REPORT_history.md and every binary. The staged files were scanned for binaries,
  decompiled code and personal data: none found.
  - The repo is a snapshot of work/. When REPORT.md or the notes change here, it needs syncing.
- Cross-links: the firmware repo (020fe96) and customir (9d96e4e) link to the analysis repo. customir's tag v1.0
  was moved to 9d96e4e at the user's request; its release assets are unchanged.

