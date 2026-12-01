# MS-60B+ firmware 1.20 - rhythm machine, tempo clock, tap tempo

Static analysis of the MAIN image (fw_clean.c, code.dis, fw.lst, tools/mem.py) and the backups (work/pedal/flash_a.bin, work/pedal/files). Nothing was sent to the pedal.
Tags: [V] read from code/data, [I] inferred, [?] unknown. Tools: tools/rhythm_tables.py (table dump), tools/rhythm_decode.py (stream decoder, step grids). Function names: names_rhythm.tsv.

## 1. Summary
- The rhythm machine is a built-in pseudo-effect with its own audio kernel (FUN_c021C25C), a 4-parameter table (OnOff, Rhythm, PATTERN 0-67, Count 0-1) and 68 patterns stored in MAIN. Each pattern names up to 9 drum samples (".raw" files) and points to a compact event stream. [V]
- The samples are loaded by filename through the normal file API at run time. This MS-60B+ has no .raw files anywhere in flash (file system, model data, MAIN), and its effect list has only BPM_MDL.ZIC. So the rhythm machine is shared code from the MS Plus family that this model ships without samples. If it ran, every slot would get the name "ERROR" and length 0, i.e. silence. [V absence, I interpretation]
- The tempo clock is fully decoded: a phase accumulator driven by the audio sample counter, giving exactly 12 ticks per beat at the current BPM. Tap tempo, the BPM screen, patch tempo, the beat indicator, the editor echo and the effect tempo services all hang off one variable (0x11F03FD0). [V]

## 2. Pattern table [V]
- 68 records of 0x7C bytes at 0xC026F194 (storage order), ending at 0xC0271284.
- Record layout:
  - +0x00 name, 9 bytes ASCII NUL-padded
  - +0x09 9 sample slots x 12 bytes, each a filename (empty = unused)
  - +0x75 numerator, +0x76 denominator
  - +0x77 bar count (2 for every pattern, 1 for "Metro")
  - +0x78 pointer to the event stream
- User-facing order is a pointer list of 68 entries at 0xC028A710:
  GUIDE, 8Beats1-3, 16Beats1-3, Rock1-3, ROCKABLY, R'n'R, HardRock, HeavyMtl, MtlCore, Punk, FastPunk, Emo, TomTomBt, Funk1, Funk2, FunkRock, JazzFunk, R&B1, R&B2, 70s Soul, 90s Soul, Motown, HipHop, Disco, Pop, PopRock, IndiePop, EuroPop, NewWave, OneDrop, Steppers, Rockers, Ska, 2nd Line, Country, Shuffle1, Shuffle2, Blues1, Blues2, Jazz1, Jazz2, Fusion, Swing1, Swing2, Bossa1, Bossa2, Samba1, Samba2, Breaks1-3, 12/8 Grv, Waltz, JzWaltz1, JzWaltz2, CtWaltz1, CtWaltz2, 5/4 Grv, Metro3, Metro4, Metro5, Metro.
  - PATTERN's maximum of 67 matches 68 entries.
  - Accessors: FUN_c022CA00 (denominator), FUN_c022CA20 (numerator), FUN_c022CB44 (bars), FUN_c022CA40 (record).
- Time signatures:
  - 4/4: most patterns
  - 3/4: Waltz, JzWaltz1/2, CtWaltz1/2, Metro3
  - 5/4: 5/4 Grv, Metro5
  - 12/8: 12/8 Grv
- Sample names (24, all ".raw"): Kik1, Kik2, KikAmb, Snr1-4, SnrAmb, HHC, HHCAmb, HHO, HHOAmb, HHF, Ride, Rim, RimAmb, Clap, ClapAmb, Tamb, TomH, TomL, TomF, TomFAmb, Click. Slot 8 is always Click.raw.

## 3. Event stream format [V]
- Byte 0 = initial delta, then repeating [event][delta] until event 0xF0.
- event = (slot + 1) << 4 | level: slot 0-8 into the record's sample list, level 0-15. Event 0xFF (used by the trigger code) silences all voices.
- delta = ticks to the next event, 12 ticks per quarter note (16th = 3, 8th = 6; swing written as 8+4).
- All 68 streams decode cleanly; each is exactly bars x bar length (2 bars, Metro 1).
- Dry hits are paired with their ambience sample at the same tick and a lower level (Kik1+KikAmb, Snr1+SnrAmb, HHC+HHCAmb).
- Example (16Beats1, 1 column = a 16th):
  ```
  Kik1   e......e..d.....e......e..d.....
  Snr1   ....e.......e.......e.......e...
  HHC    b8a8.8a8b8a8.8a8b8a8.8a8b8a8.8a8
  ```
- Quirk: JzWaltz1 triggers slot 4, whose name is empty (that voice would load as ERROR, i.e. silent).

## 4. Count-in [V]
- Count parameter (0-1, default 1): when the precount flag 0xC01AE1E7 is set, FUN_c01FD440 plays a one-bar click stream instead of the pattern. It is chosen by FUN_c022CA54 from the table at 0xC028B9A0 by time signature: 3/4, 4/4, 5/4, 6/8, 8/8, 12/8, default 4/4.
- 6/8 and 12/8 accent beats 1 and 4 (0x9E vs 0x9A).
- At the stream end (0xF0) with the flag still set, the sequencer calls FUN_c01FD764(0) to start the real pattern and clears the flag.

## 5. Samples and playback [V/I]
- Loading, FUN_c02234C0(pattern):
  - For each of the 9 slots, FUN_c02233C0(name, buffer, &len) calls filelength (FUN_c0214A98), opens read-only (FUN_c0214990, mode 0, which checks an in-RAM file table first), reads (FUN_c0214724) and closes (FUN_c0214B00).
  - Samples are packed upward from 0xC01AE2C0, each advancing by its even-rounded length.
  - A failed slot is named "ERROR" with length 0.
  - Per-slot records are 0x14 bytes at 0xC01ACAF8 {pointer, name, length}; FUN_c022344C copies {pointer, length} pairs to 0xC028B018 for the kernel.
- Note [I]: 0xC01AE2C0 is directly below the start of MAIN code (0xC01AE2E0). On a model with samples this area must be free; on this MS-60B+ nothing is ever loaded there.
- Trigger, FUN_c0230FE0(event):
  - slot = (event >> 4) - 1; gain = Q31 table[level] at 0xC02733A8 (16 entries rising along a curve, 0 to 0x694BA867, about 0.82).
  - FUN_c0213B20 writes the gain into the rhythm slot's coefficient words 6-14; FUN_c0213B38 writes 0 into the voice's state word, which restarts the sample.
  - The rhythm slot is found by FUN_c0213B90: feature flag 7 (table 0xC028B2A8, set at run time) and a chain slot holding the rhythm effect (FUN_c01F1A2C).
- Kernel FUN_c021C25C (installed through the Rhythm parameter record, audio pointer at 0xC0268E28):
  - FUN_c021C144 steps each voice through its sample (pointer/length from 0xC028B018, positions at 0xC028B3A8), reading signed 16-bit samples into 0xC01AB938.
  - The kernel loop then mixes 16 frames with the per-voice gains and writes to the bus and the firmware mailboxes 0x11F031D8 / 0x11F03180.
  - So the samples are mono 16-bit PCM played at the native 44.1 kHz with no resampling [I]. The rhythm runs inside the effect chain like the looper, not in a separate runner stage, so the runner's unexplained stages (c0292004/c0292780, 12/13) are not the drum mixer [I].
- Stored rhythm state:
  - The pattern and count-in are patch parameters of the rhythm effect.
  - The settings fields 18-25 that system.md calls dormant fit a rhythm/looper block (f23 0-67 = pattern index, f24 0-100 default 80 = level) [I]; no rhythm code reads them in 1.20.

## 6. Sequencer [V]
- RhythmService task (entry c0236580, ui.md) waits on the rhythm mailbox 0xC02969B8.
- FUN_c01FD440(start, ...) = select/start pattern:
  - reloads samples if the pattern changed;
  - sets the stream pointer 0xC02965F8 and position 0xC02965FC;
  - sets PPQ 12 (0xC02965ED), numerator (0xC02965EF), bars (0xC02965F1), current event/delta bytes (0xC019C962/63) and pending ticks 1 (0xC02965F4);
  - resets the beat counters (FUN_c01FD370) and posts to the task.
- FUN_c01FDBB8 = sequencer step:
  - takes the pending tick count;
  - for each tick: runs the beat counter FUN_c01FD944 and counts down the current delta;
  - when the delta expires, it fires all events due now through FUN_c0230FE0 (gated on the rhythm slot existing and its level);
  - at 0xF0 it rewinds (and ends the count-in, section 4).
- FUN_c01FD944 = beat/bar counter:
  - counts ticks 0-11 (0xC01AE1E4), beats (0xC01AE1E5, wraps at the numerator) and bars;
  - on each beat it signals FUN_c0220240(_DAT_c0296930, 0x80) when the rhythm runs (0xC02965EC bit 0) or the precount is active;
  - posts UI/looper events 7/8/9 through FUN_c0238BA0, consumed by the looper (looper.md: armed -> REC at the bar, end recording at the bar, resume at the bar);
  - counts beats while the looper status is 5.

## 7. Tempo [V]
- Running tempo: 0x11F03FD0 (on-chip RAM), read by FUN_c01FC20C and written by FUN_c01FBEF0.
  - Patch load (FUN_c0216A94) sets it from the patch (+0x74, the PRM2 tempo field).
  - FUN_c02242A4(bpm) = "set tempo": if changed, it stores into the patch edit buffer (FUN_c01F12F0), sets 0x11F03FD0, echoes to an editor and marks the patch edited (FUN_c0224240(1)).
- Range: 40-250 BPM everywhere (clamps in FUN_c0204D30; settings field f1 40-250, default 120).
- Tempo clock (code at c0227BEC, not a Ghidra function):
  - elapsed = sample counter (0xC0296734, +16 per audio block via FUN_c01FF9B4 from the runner) minus the last value;
  - free-running mode: acc += elapsed x BPM; every 220,500 (= 44,100 x 5) one pending tick (0xC02965F4) is added and message 1 is posted to the rhythm mailbox. That is BPM/5 ticks per second = 12 ticks per beat;
  - synced mode (flag 0xC029667C, set by FUN_c0227B80): acc += elapsed x increment (0xC0296680) against a threshold (0xC0296678), both set by FUN_c0227B8C(length, ticks). The looper calls it with loop length in samples and beats x 12 (FUN_c0212458, FUN_c01F59B0), so the rhythm stays locked to the loop.
- Tap tempo, FUN_c02242E4 (from the footswitch handler c01EFD98 and a screen key c01D9D74):
  - ring of 4 millisecond timestamps (FUN_c0239FE0); a gap of 3 s or more restarts it;
  - BPM = n x 60,000 / span; span < n x 240 ms gives 250, span > n x 1500 ms gives 40;
  - clamps to 40-250, then FUN_c02242A4.
- BPM screen knob handlers: FUN_c01D7058 (step) and FUN_c01D7090 (accelerated encoder), both clamp to 40-250.
- Beat indicator: FUN_c022CC28 (1 ms task) flashes once per 60,000/BPM ms.
- Editor echo: FUN_c020ED98, when an editor connection is active (FUN_c0222288), sends parameter edit slot 100 param 2 = BPM through FUN_c01C0748. That is SysEx 64 20 00 64 02 (tempo).
- Tempo to effects: two host services in the effect context table:
  - ctx+132 (word 33) = FUN_c0212620(note index, max): note length in ms at the current tempo, from 6-byte note definitions at 0xC02672E0, halved until under max x 100;
  - ctx+136 (word 34) = c02126C8: the same in samples (x441/10).
  - This is how tempo-synced effect times follow the BPM.
- BPM_MDL.ZD2 / "Blank" / BLANK.ZD2 (version "1.00") are names added by the effect-list builder FUN_c01CCD64 as built-in entries; the pedal stores only BPM_MDL.ZIC. Likely the tempo pseudo-effect's list entry [I].

## 8. Extraction
- Patterns: fully extractable from the MAIN image (tools/rhythm_tables.py, tools/rhythm_decode.py grid N prints a step grid for any pattern).
- Samples: nothing to extract. No .raw data exists in flash_a.bin (file system, model data 0x32000-0x67FFF, MAIN) and DUMMY.WAV is 81,920 bytes of zeros. work/notes/rhythm_extract/ was therefore not created.

## Coverage and remaining unknowns
Confirmed [V]: pattern table and display order; record layout; event-stream grammar for all 68 patterns; count-in streams and selection; sample loading path and per-slot tables; voice trigger and gain table; rhythm kernel entry and parameter table; sequencer step and beat counter; tempo variable, setters, 40-250 range; tempo clock maths (12 PPQ from the sample counter) and its looper-synced mode; tap tempo algorithm; beat indicator; editor tempo echo (slot 100 param 2); effect tempo services ctx+132/136; absence of .raw sample data on this pedal.

Inferred [I]: sample format (mono 16-bit PCM at 44.1 kHz) from the kernel's 16-bit reads; level curve meaning; why this model has no samples (shared code, feature flag 7 set per model at run time); BPM_MDL.ZD2 as the tempo pseudo-effect list entry; settings fields 18-25 as a dormant rhythm block; the 0xC01AE2C0 sample area being free only on models that use it.

Unknown [?]: the run-time value of feature flag 7 on the MS-60B+ (and whether the rhythm can be selected at all on this model); the exact mixing maths inside FUN_c021C25C (gain format, stereo placement, clipping); the incoming SysEx path that sets tempo (the outgoing echo is confirmed); the full note table at 0xC02672E0 (index to note value); what the second mailbox writes in the kernel are for.

## 9. Tempo note table and the long-time rule (third pass) [V]

`FUN_c0212620(n, max)` (ctx+132) and `c02126c8` (ctx+136) read entry n of the table at `0xC02672E0`: three u16 words
{w0, w1, w2}, value = w0 x w1 / (100 x w2) quarter notes. The services compute `w0 x 60000 x w1 / BPM / w2`, i.e. the note
length in 1/100 ms at the current tempo (`FUN_c01fc20c` = 0x11F03FD0). 71 entries:

| n | note value | quarter notes |
|---|---|---|
| 0 | 1/16 | 0.25 |
| 1 | 1/8 triplet | 0.333 |
| 2 | dotted 1/16 | 0.375 |
| 3 | 1/8 | 0.5 |
| 4 | 1/4 triplet | 0.667 |
| 5 | dotted 1/8 | 0.75 |
| 6 | 1/4 (x1) | 1 |
| 7 | dotted 1/4 (x1.5) | 1.5 |
| 8..70 | x2 ... x64 | n - 6 |

Entries after 70 are unrelated data. This matches the Time lists of the stock delay/modulation effects (1/16 ... x64).

Long times: when the computed length exceeds the caller's limit (`max` x 100, i.e. `max` in ms for ctx+132; ctx+136 converts
`max` with x441/10 to samples), the service halves the result repeatedly until it fits [V]. The limit is passed by the effect
itself, so the host does not enforce the 4.0 s slot delay region (705,600 B = 176,400 float samples per slot, see REPORT.md
section 14); each effect passes its own buffer ceiling and a too-long note value folds down by octaves (x8 at 70 BPM = 6.86 s
becomes 3.43 s with a 4000 ms limit) [V mechanism, I that stock effects pass about their region length].

## 10. Incoming tempo SysEx path (third pass) [V]

`F0 52 00 6E 64 20 00 64 02 <value 7-bit LSB> <MSB> F7` (parameter edit, slot 100, parameter 2): MIDI parser -> Zoom
dispatcher (command 64) -> 64 20 parameter edit -> slot 100 settings dispatcher `FUN_c01e4014` (sub-commands 0-18 through the
table `0xC0294C88`) -> entry 2 = `c01e424c`, which calls the tempo setter `FUN_c02242a4(value)`; if the tempo changed it
redraws (`FUN_c022cb98`). `FUN_c02242a4` compares with the running tempo (`FUN_c01fc20c`), and on change stores it in the
patch edit buffer (`FUN_c01f12f0`), sets 0x11F03FD0 through `FUN_c0227924` -> `FUN_c01fbef0`, and marks the patch edited
(`FUN_c0224240(1)`). Neither `c01e424c` nor `FUN_c02242a4` checks the 40-250 range (tap tempo and the BPM screen clamp on
their own side) [V for these functions; whether an upstream generic check exists was not traced].
