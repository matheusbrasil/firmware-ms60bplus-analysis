# Impulse responses in MS-60B+ firmware 1.20

Static analysis of main_img.bin (fw_clean.c / code.dis) plus the pedal's files from pedal/backup_2026-11-28.
Tags: [V] read in code or files, [I] inferred, [?] open. No device access was used for this note.

## 1. Cabinet IRs of the bass amp models (active on the MS-60B+)
- Files [V]: 11 `<effect file>.ZIR` next to the amp effects (AC370_1U, AG750_1U, B15N_1U, BMN1001U, EBH3601U,
  MINIMARK, MNTONEAU, SUNN_AU, SVT_1U, SWR4001U, TE400_1U), 6,144 bytes each.
- Loading [V]: FUN_c01f89d4 runs over the 6 slots when the chain is (re)built (callers c01f8c94, c01f8e60,
  c0220e8c, c0291470). For each slot whose effect class byte has bit 7 set (FUN_c01cd444: class 0x80 = the 11 bass
  amp models), it calls FUN_c01dbbe4(slot descriptor). That builds "<file name>.ZIR" from the effect's installed
  file name (FUN_c01e8970 slot -> effect id, FUN_c01cb8e8 id -> 13-byte name table at 0xC018AAB8; format "%s.ZIR"
  at 0xC0273774) and reads it (FUN_c01dbbb8 -> FUN_c01dbb18) into the buffer at descriptor word 5.
- Size [V]: 3 x N floats, N = 512 when the model index (FUN_c0291b30) is 1 (MS-60B+), else 256. So the MS-60B+
  uses 1,536 floats = 6,144 bytes, matching the files; the other models' files would be 3,072 bytes.
- Missing or unreadable file [V]: the buffer is zeroed and 1.0 is written to the last float of each N-block, i.e.
  three unit impulses - a neutral cabinet.
- Data layout [V from the files, I meaning]: each file holds three separate 512-tap IRs, each stored
  time-reversed (the peak sits at index ~500 of each block and the last value is ~0, which is also why the
  fallback puts 1.0 at the end of each block). The three IRs of one amp have the same shape at slightly falling
  levels (AC370: peaks 0.208 / 0.199 / 0.196; SVT: 0.893 / 0.837 / 0.801), most likely three microphone or cabinet
  variants chosen by an amp parameter [?]. 512 taps = 11.6 ms at 44.1 kHz.
- Where the convolution runs (inside the amp ZD2 effect or in the host) is [?]; the buffer address reaches the
  effect through the slot descriptor (0x11F02C00 + k x 0x18, word 5).

## 2. User IRs (the MS-80IR+ feature; storage and import active, playback not connected)
- Files [V]: IR000.ZIR and IR001.ZIR (8,192 bytes = 2,048 floats each, all zero), IR_INFO.BIN (864 bytes, zero;
  names), DUMMY.WAV (81,920 bytes = 0x14000 of zeros, a space reservation for the upload).
- Boot [V]: task activation (c01e3b54) calls FUN_c01dc130, which clears the work buffers (0xC0113A00 0x14000 bytes,
  0xC0186AB8 0x2000 bytes) and creates IR_INFO.BIN, DUMMY.WAV and the IR%03d.ZIR files if missing (file table at
  0xC028B0A0 / +0x14 / +0x28). That is why these files exist on a pedal that never offers user IRs.
- Import protocol [V code, I order] (all in the MS-60B+ firmware):
  1. SysEx 64 21 (c01c1d24 + c01c1d80 -> FUN_c01dc468): enter remote mode and delete DUMMY.WAV (status 00/01).
  2. Upload SOURCE.WAV with the normal file-write commands (the same ones effect installs use) [I].
  3. SysEx 64 27 <slot 2x7> <name, up to 10 chars> (c01c1c0c; earlier notes called it "rename patch"; that was
     wrong): FUN_c01dcee0 reads SOURCE.WAV (max 0x14000 bytes, FUN_c01dc608), parses it (FUN_c01dc838), converts it
     (FUN_c01dcd90 into 0xC0186AB8), writes IR00<slot>.ZIR and the name into IR_INFO (FUN_c01dc4a0, names at
     0xC01AD834, 10 bytes each), then deletes SOURCE.WAV and recreates DUMMY.WAV (FUN_c01dceb8). Status 00 or 0E.
  - WAV accepted [V]: RIFF/WAVE, PCM (format 1) only, 1 or 2 channels, 44.1 / 48 / 88.2 / 96 / 176.4 / 192 kHz,
    16 / 24 / 32-bit, file at most 80 KB. This matches the MS-80IR+ manual (WAV, 44.1-192 kHz).
  - The import path in this build only accepts slot 0 (FUN_c01dcee0 returns -1 for slot != 0) [V].
- Playback [V]: the loader that would hand a user IR to an effect (code at c01dd048: slot 0 only, reads
  IR000.ZIR, 0x2000 bytes, via FUN_c01dc698; return codes 0/3/5 like the cabinet loader) has no caller, no data
  pointer and no MVK/MVKH pair anywhere. No effect on the pedal can play a user IR; on the MS-80IR+ this is its
  library "IR" entry (category 0x1B, which here only selects the shared IR.ZIC icon in FUN_c01c3140).

## 3. Routes to custom IRs on the MS-60B+
1. Replace a stock cabinet file (no firmware change) [I, untested]: write a custom `SVT_1U.ZIR` (for example) of
   exactly 6,144 bytes: three 512-tap float32 little-endian IRs at 44.1 kHz, each time-reversed, peak level
   similar to the stock file. The SVT amp model would then play through it. Limits: 11.6 ms per IR (frequency
   resolution about 86 Hz, coarse for bass cabinets); needs the file-write protocol; restore from the backup.
   Unknown: which amp parameter picks among the three IRs, and the amp's own level scaling.
2. Connect the dormant user-IR path (firmware patch): the import already works in code; what is missing is an
   effect that plays a 2,048-tap IR (46 ms) and a call to the loader at c01dd048. Either a custom ZD2 effect that
   gets the buffer through a new host hook, or the MS-80IR+'s own mechanism ported. DSP cost of a direct 2,048-tap
   FIR is large (on the order of 2,000+ cycles per sample of ~8,400); a partitioned or shorter IR is cheaper.
3. A custom ZD2 effect with its IR built in (possible today with the Duke toolchain): one effect per IR, any length
   the DSP budget allows, no firmware or file changes.
The MS-80IR+ updater would show the missing playback side (its IR effect and the loader call) for route 2.

## 4. Which effects get a cabinet file, and who convolves (2026-11-29)
- The class byte tested by FUN_c01cd444 (bit 7) is byte 0 of the ZD2's INFO section [V by table over all 99
  files]: 0x80 on exactly the 11 bass amps, 0x01 on BA_GEQ1U/STBGEQ1U, 0x02 on LINESEL, 0 elsewhere (Duke DI: 0).
  So any ZD2 with INFO[0] = 0x80 gets "<its file name>.ZIR" (3 x 512 float32) loaded into inst[5] (the
  12,304-B SDRAM buffer at 0xC0275900 + k*0x3010) at every chain rebuild, neutral impulses if the file is missing.
- The convolution runs inside the amp ZD2, not in the firmware [V, SVT_1U symbols]: Zoom's "DynIR" library is linked
  into each amp (Fx_DynIR, Fx_DynIR_DataMix(_core), _firProc, Fx_UpdateIR, Fx_CabMix_edit, Fx_Blend_edit): the
  three IRs are blended by a parameter into one working IR and filtered by a direct FIR.
- The descriptor +0x20 handler (called with the OUTPUT AMP/LINE flag) is skipped when zero (FUN_c01f8990 [V]).
- Consequence: a custom ZD2 with INFO[0] = 0x80 and its own FIR can play a user IR file "<name>.ZIR" with no firmware
  change and without touching Zoom's cabinet files [I, untested]. Space in inst[5]: 6,144 B coefficients + 6,160 B,
  enough for a 1,536-float circular history (one 1,536-tap IR, 34.8 ms) [I].

## 5. Planned design: three fixed custom IR effects (2026-11-29, user's spec)
- Three ZD2 effects built once from one source, file names CUSTIR1/2/3 (8-char limit of the 13-byte name table [I]),
  INFO[0] = 0x80 so the firmware loads CUSTIRn.ZIR (6,144 B = 1,536 float32, time-reversed) into the slot's inst[5]
  at each chain rebuild. Zoom's .ZIR files are untouched. No extra RAM: every slot already owns its 12,304-B buffer.
- Automatic amp-cabinet bypass, copied from the MS-80IR+ rule (ms80_ir.md section 3, c01cb8ec/c01cb918/c01cb970):
  if an IR effect is in the chain, the amp's .ZIR is not loaded and the +0x10 handler gets "cab off". On the 60B the
  handler already receives 1 (OUTPUT = AMP, cabinet off) or 2 (LINE); patch FUN_c01f89d4 to pass 1 and skip the amp
  .ZIR when a CUSTIRn effect id is in the chain. Firmware patch, same pipeline as phase 7. Whether the MS-80IR+ also
  requires the IR effect to be switched on (c01cb860 checks) is [?].
- Loader: computer tool over class-compliant USB MIDI (no Zoom driver), MS-80IR+ conversion algorithm, writes
  CUSTIRn.ZIR with the file-write SysEx used by effect installs, then a patch reselect to rebuild the chain [I].
- BAL [V, traced]: IR/dry crossfade, screen -100..+100 (default +100 = 100 % IR, 0 = dry only, minus side =
  IR polarity inverted); full law in ms80_ir.md section 3.
- User decision (2026-11-29): a chain uses at most one amp + one custom IR. So IR length = 1,536 taps (the inst[5]
  maximum, ~62 load units): heaviest amp SUN CB 142 + 62 = 204 of 270, 66 units left for other effects.
  The 60B has no native "one IR per chain" rule; enforcing it needs an extra check in the firmware patch [I].
- User decision (2026-11-29): enforce "one CUSTOMIR per chain" in firmware (same patch as the cab bypass).
- MS-80IR+ "IR present" test (c01cb8ec) [V code, I meaning]: a slot counts if its effect category is 27 and c01cb860
  returns 0. c01cb860 tests the slot's effect id against special cases and three per-slot bitmasks (C02A0814,
  C02A0818, C02A081C); it never reads the OnOff parameter, which lives in the patch as parameter record 0. So Zoom
  turns the amp cabinet off whenever an IR effect is in the chain, on or off; the check runs only at chain rebuild [I].
- Where to enforce one CUSTOMIR per chain on the 60B [V code]: FUN_c01d978c, the ADD-time budget check (caller
  c01e49a4). It adds the candidate effect's load (c0204f34(0x3F), c01cd720) to the chain total and refuses above
  270.0 (c01d97c8) unless c01f1908 says otherwise; a refusal shows PROCESS OVERFLOW. The patch adds: refuse when the
  candidate is CUSTIRn and another slot already holds a CUSTIRn. The other three 270.0 sites (effect type change in
  an existing slot) need the same test [I].

## 6. WAV -> CUSTIRn.ZIR converter: tools/irconv.py (2026-11-29, offline, no pedal access)
- Copies the MS-80IR+ import (ms80_ir.md section 2) with N = 1,536: PCM 16/24/32 or float32, 1-2 channels,
  44.1-192 kHz; Zoom's 5th-order IIR decimation (rate -> tables [V, c01cfeec]: 88.2k b C02701E0 / a C0270580, 96k
  C02701F8 / C0270598, 176.4k C02701B0 / C0270550, 192k C02701C8 / C0270568; transposed form, y = sum b x + sum a y;
  first sample of each group kept); 48 -> 44.1 kHz linear interpolation; time reversal; 128-tap fade when truncated;
  no normalisation (optional --normalize). Mono output, left channel by default like Zoom's mono mode (--channel R|mix).
  Output 6,144 B raw float32 LE. --info prints a .ZIR's length, peak and energy; --strict refuses what Zoom refuses
  (WAVE_FORMAT_EXTENSIBLE, > 160 KB); otherwise those are accepted with a note.
- Tests (synthetic IR, scratchpad irtest_run.py / irtest_bands.py): 44.1 kHz passthrough exact to float32 / 16-bit
  rounding for 16/24/32-bit PCM and float, mono and stereo (L, R, mix). Other rates vs the 44.1 kHz reference,
  third-octave levels: within 0.7 dB below 5 kHz; above 8 kHz the 48/96/192 kHz paths lose up to ~3 dB at 16 kHz
  from Zoom's linear interpolation (faithful to the MS-80IR+). IIR DC gain 0 dB, -3 dB at ~20.8-21.1 kHz.
- User's library (Downloads/Bass IRs, 1,171 files): all mono 48 kHz 24-bit PCM, 4-47 KB, all inside Zoom's rules.
  Energy beyond 1,536 taps (34.8 ms): median -31 dB, worst -12 dB (1,024 taps: median -27, worst -9).
  Example Hartke45XL-D112-Cap-1in: peak 0.97, energy +6.3 dB. Unnormalised IRs are loud, which is why Zoom's VOL
  default is -18 dB; CUSTOMIR keeps that default.
- Not yet: sending the file to the pedal (file-write SysEx, needs approval and the effect itself first).

## 7. CUSTOMIR1..3 built (2026-11-29, offline): zoom firmware/customir/
- MBCSTIR1/2/3.ZD2 + .ZIC, ids 0500A002/3/4 (group 05 BASS AMP, author range a000-a03f, prefix MB), INFO word0 0x80
  and group byte 05 like stock SVT_1U [V by container compare]; dspload 80; StompHacks clean-room build, all REPORT
  checks pass; kernel is a leaf (one return, no calls) and reads instance[5] [V disassembly].
- Filter designer decoded for this [V]: 60B ctx[35] = c0200d0c -> c02003e0 (fs 44,100, jump table C02954D0):
  type 9 = 1st-order low shelf, type 8 = 1st-order high shelf, type 10 = peaking (Zoelzer, K = tan(pi f/fs));
  output [b0 b1 b2 c3 c4], y = sum b x + c3 y1 + c4 y2. MS-80IR+ HI: gain/Q tables interpolated linearly at v/10
  (c021b830), Q table 0.6 x8, 0.7, 0.8, 0.9. Formulas in customir/tools/bake_tables.py.
- FIR: aligned LDDW only (non-aligned LDNDW is limited to one per cycle and gave ii 8 per 8 taps); odd window
  starts use the aligned pair below and pick halves; hist[1536] mirrors hist[0] in the slot buffer's 16 spare
  bytes. Index logic verified against numpy convolution (exact to 2e-13).
- Not done: install, ZIR upload, on-pedal cycle measurement, firmware cab-bypass/one-IR patch.
