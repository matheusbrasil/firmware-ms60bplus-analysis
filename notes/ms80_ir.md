# MS-80IR+ firmware 1.10: user IR storage, import and playback (static, offline)

Source: ms80/main_img.bin only (no device, nothing executed except TI dis6x). Tags: [V] read in code (addresses are
MS-80IR+ load addresses), [I] inferred, [?] open. MS-60B+ counterparts are given as "60B:" with MS-60B+ addresses.

Tooling built for this note (all in ms80/): code.dis (C01A85E0, 0x8B020), code2.dis (C029A140), code3.dis (C029CE00),
code4.dis (C0292CA0, 0x44A0, holds the IR kernel and FIR core), mem80.py (mem.py on ms80/main_img.bin, no cinit),
x80.py (`xref <const..>`, `range lo hi`, `callers`, `calls`, `fn`, `dis lo hi`; function starts = call targets, so
functions only reached through pointers show the wrong FUN_ prefix). Initialised RAM (file table, names) was unpacked
from the ms80 .cinit records (table C02A50F0, all RLE24, run C028E600 holds the file table); the unpacker is not kept.

## 1. User IR storage

- IR1.ZD2..IR80.ZD2 are virtual [V]. Table at C024B628, 80 entries x 0x1C: u32 effect id 0x1B000010+n, 10-byte name
  "IR  n", 14-byte file name "IRn.ZD2". The effect loader (counterpart of 60B: FUN_c01cb9cc, here in the function
  around c01c4eec) matches the id against this table (c01c56f4..c01c57f0) and, without opening any file, sets
  class word 0x1B at 0xC01A8410[slot], id at 0xC01A8420[slot], flags 0x20 at 0xC01A8430[slot] and the entry
  point 0xC0219AC0 (built-in IR effect, section 3) at 0xC01A8448[slot]. No IRn.ZD2 file needs to exist [I: no
  open of these names anywhere; the name only goes into the effect-name table at c01c6a98].
- "IR-Empty" (C0268FF0) [V]: name put into the effect list for an IR id whose name cannot be read (c01c6a84);
  defensive only, since only present slots are listed.
- Real storage [V] (boot function c01cf1e8, called from c01dcc88; 60B: FUN_c01dc130):
  | File | Size | Content |
  |---|---|---|
  | IR000.ZIR..IR079.ZIR ("IR%03d.ZIR", C026EB7F) | 16,384 B each | 2 x 2,048 float32 LE, block 0 = left/mono, block 1 = right; time-reversed (section 2) |
  | IR_INFO.BIN (file table C0291E68: name, buf 0xC019BF24, size 0x6D0) | 1,744 B | 64-byte header with an 80-bit presence bitmap (words at 0xC019BF24) + 80 x 21-byte names (0xC019BF64 + n*21, 20 chars + NUL) |
  | INFBKUP.BIN (C0291E90, buf 0xC019C5F4, 0x6D0) | 1,744 B | previous IR_INFO.BIN, copied before every IR_INFO write (c01ceec4 -> c01ced6c); restored from if IR_INFO.BIN had to be recreated (c01cef8c) |
  | DUMMY.WAV (C0291E7C, buf 0xC00A0000, 0x28000) | 163,840 B | space reservation for SOURCE.WAV (60B: 81,920 B) |
  Boot creates any missing file with zeros (c01ceef0); for each IR file it clears the bit/name if the file was just
  created, and sets the bit if the file exists and the name is non-empty; writes IR_INFO when changed; sets the
  ready flag 0xC019BF20 = 1. Bitmap helpers: test c01cf094, set c01cf14c, clear c01cf184, name get c01cf0d4,
  name clear c01cf1c4.
- Not a ZD2 container [V]: the IR file is raw floats, read with a plain 0x4000-byte file read (c01cf6cc). No
  partitioning like the 60B 3x512 cab files; 2,048 taps per channel (46.4 ms at 44.1 kHz).
- Who writes: import (c01d0294 -> c01cf4e0 writes IR%03d.ZIR + name + bit + IR_INFO), rename (c01cf590),
  delete (c01cf420: clears bit and name only, the .ZIR file stays). Who reads: the IR effect loader c01d0470
  (section 3) and the effect-list builder (names/bitmap).

## 2. Import path (on-pedal WAV conversion; same design as the MS-60B+, extended)

SysEx 0x64 sub-commands (dispatcher c01bc484, jump tables 0xC029F660/684/6E0; 60B: FUN_c01c2cd0) [V]:
| Cmd | Handler | Action | 60B |
|---|---|---|---|
| 64 21 | c01bc608 -> c01bb4f8, c01bb550 -> c01cf4a8 | state 0xC019BF20 = 2, delete DUMMY.WAV; status 00/01 | same |
| (file API) | | host writes SOURCE.WAV with the normal file-write commands [I] | same |
| 64 27 `<slot 2x7> <name 20 B>` | c01bb3e0 -> c01d0294 | convert SOURCE.WAV into IR%03d.ZIR, slot 0..79; status 00 or 0E; on 00 the effect list is refreshed (c01ce1e4) | slot 0 only, 10-char name |
| 64 4A `<slot 2x7>` | c01bab34 -> c01cf420 | delete IR slot (bit + name); status 00/0E | absent |

c01d0294(slot, name) [V]: slot >= 80 or name NULL -> -1; empty name -> " "; c01cf638 reads SOURCE.WAV (max
0x28000 bytes into 0xC00A0000; "not found" -> -2, which turns the command into a rename of an existing slot,
c01cf590); c01cf878 parses; each channel is converted by c01d0150 into 0xC015C7D0 + ch*0x2000; a mono file is
copied to the second block (memcpy at c01d03b0); c01cf4e0 writes the file; c01d0270 deletes SOURCE.WAV and
recreates DUMMY.WAV.
- Accepted WAV (c01cf878) [V]: RIFF/WAVE/"fmt "/"data"; format 1 (PCM 16/24/32-bit) or 3 (float, only with 32 bits);
  1 or 2 channels; 44,100 / 48,000 / 88,200 / 96,000 / 176,400 / 192,000 Hz; file <= 160 KB.
- Conversion c01d0150 [V]:
  1. c01cfbb4: one channel of PCM -> float (bytes packed into the top of a 32-bit word, INTSP, x 2^-31; float copied)
     into 0xC0146000, 10,240-sample work buffer [I for the exact frame cap].
  2. c01cfeec: 88.2/96 kHz -> /2, 176.4/192 kHz -> /4: 5th-order IIR low-pass (b tables 0xC02701B0..F8, a tables
     0xC0270550..98, transposed form, per rate) then keep every 2nd/4th sample.
  3. c01cf750 (only 48/96/192 kHz, i.e. 48 kHz after step 2): 48 -> 44.1 kHz by linear interpolation, step
     1.0884354 (0x3F8B51DA), 2,048 output samples, no anti-alias filter.
  4. Time reversal: out[i] = work[2047-i], i < 2048 (c01d01d4 loop). Same orientation as the 60B cab files.
  5. Truncation: if frames*44100/rate > 2048, a 128-sample linear fade (x (128-i)/128) is applied to out[0..127]
     = the last 128 kept taps (c01d020c..c01d0260).
  6. No normalisation anywhere in this path [V, none seen].
- Difference to 60B (FUN_c01dcee0/FUN_c01dcd90): same algorithm, but 60B accepts slot 0 only, converts one
  channel into an 8 KB IR000.ZIR, names are 10 chars, the WAV limit is 80 KB, and 64 4A does not exist [V].

## 3. Playback

- Built-in effect in MAIN, not ZD2 code [V]. Entry c0219ac0 writes the descriptor: 6 parameters, table 0xC0263830,
  image info 0xC02913B0. Parameter records (56 B):
  | # | Name | Max | Default | Handler |
  |---|---|---|---|---|
  | 0 | OnOff | 1 | - | c01fe36c |
  | 1 | IR (type) | - | - | c01fea48 (`_init`), kernel pointer +0x20 = c0297120 (B c02936b4) |
  | 2 | LO | 100 | 50 | c01fe6e8 |
  | 3 | HI | 100 | 50 | c01fe7d8 |
  | 4 | BAL | 200 | 200 | c01fe908 (two gains from ctx[30], ramped into coeff+0x40/0x44) |
  | 5 | VOL | 510 | 270 | c01fe434 |
  Meaning of LO/HI (EQ shelves [I]), BAL (mix law centred at 100 [?]) and VOL scaling [?].
  Decoded 2026-11-29 [V math, I filter types] (defaults table is at 0xC026D35C, not C025D35C: MVK sign-extends):
  - LO c01fe6e8: gain = interp(-15, 0, +15 dB) over 0..100 (table C0270BB0, c021b830), 50 = 0 dB; frequency
    coeff[19] = 80 Hz below 50, coeff[18] = 80 Hz from 50; Q coeff[20] = 1.0, filter type coeff[21] = 9; designed by
    ctx[35] into coeff+0x18 - a low shelf at 80 Hz, +/-15 dB [I: type code meaning].
  - HI c01fe7d8: gain from an 11-point table (C026F808: -15, -12, -9, -6, -3, 0, +2.5, +5, +7.5, +10, +12.5 dB), Q
    from C026F838 (0.6 x6, 0.7, 0.8, 0.9); below 50 type 10 at coeff[23] = 3,200 Hz (cut), from 50 type 8 at
    coeff[22] = 4,000 Hz (boost).
  - BAL c01fe908 [V, traced 2026-11-29]: v = BAL (0..200, shown as v-100 = -100..+100), x = |v-100| / 100.
    ctx[30] = c021a880(endA4, startB4, steps, type, idx) returns startB4 + f(idx/(steps-1)) * (endA4 - startB4)
    (argument order checked in the routine). Curve type 2 (jump table C029562C[2] = c021a8d6): f(t) = 1.3 t for
    t <= 0.5, 0.65 + 0.7 (t - 0.5) above; f(1) = 1.
    gDry = 1 - f(x) -> coeff[17] (+0x44); gIR = f(x) -> coeff[16] (+0x40), negated when v < 100 (sign bit XOR).
    Kernel output loop (c0293f9c.., symbolic cycle trace, scratchpad balsim.py): per channel
    wet = gIR * FIR_out + gDry * input, where FIR_out is stack words 66../82.. and input is the effect's own
    input copied from ctx[1] into stack words 2../18..; then VOL (coeff[2]) and the OnOff crossfade with the
    input (coeff[0], 1 - coeff[0]); written back in place to ctx[1].
    | Screen | IR | Dry |
    |---|---|---|
    | +100 (default) | 1.0 | 0 |
    | +50 | 0.65 | 0.35 |
    | 0 | 0 | 1.0 |
    | -50 | -0.65 (inverted) | 0.35 |
    | -100 | -1.0 (inverted) | 0 |
    So BAL is an IR/dry crossfade (the two gains always sum to 1); the minus side inverts the IR's polarity
    against the dry signal. "Dry" here is the signal entering the IR effect (e.g. the amp without cabinet).
  - VOL c01fe434: v <= 150 -> dB = 0.2 v - 60; v > 150 -> dB = 0.1 v - 45; gain = 10^(dB/20) ramped into coeff+8:
    range -60..+6 dB, default 270 = -18 dB.
  - ctx[30] and ctx[35] are host services; the MS-60B+ ctx has the same layout around them (ctx[30] = c021a880, the
    curve routine also used by USB MONITOR), so a ZD2 on the 60B can call the same designers [I].
  - Manual: IR data is loaded with the iOS app Handy Guitar Lab; one IR (or one studio ambience) per patch; selecting
    an IR bypasses the amp model's cabinet.
- `_init` c01fea48 [V]: memcpy 100 B of default coefficients (0xC025D35C) into inst[1], memset 176 B of inst[2],
  then c01fe5c8 (IR loader) and the four edit handlers.
- IR loader c01fe5c8 (counterpart of the unconnected 60B loader c01dd048) [V]: buf = ctx[63]; id =
  get_param(slot, 1); n = index of id in table C024B628; if bit n set (c01cf0d4 == 0) -> c01d0470(n, buf) ->
  c01cf6cc reads IR%03d.ZIR, 0x4000 B (return codes 0/2/3/5 like 60B). On failure: zero 4,096 floats and put 1.0
  at [0x7FF] and [0xFFF] (two neutral time-reversed impulses). Then c01fe52c(inst, ctx, mode): ramp coeff+12 to 0,
  coeff[24] = mode, memset ctx[63]+0x4000, 0x4080 B (FIR history), schedule a timer callback (ctx[13], 50).
  mode = 1 if the word at 0xC01A8404 == 1, set once at init (c0222ecc) from GPIO bit 88 via c029c1f4 [V]; what
  that pin is [?].
- Buffer [V]: ctx is at 0x11F00DD0 (getter c020a824, filler c020a498, 65 words). Word 63 = 0xC0284400 (SDRAM)
  is the shared IR/cab buffer, word 64 = 0x11F008C0 (on-chip, user [?]). 60B: ctx has 64 words, word 63 = 0.
  Layout: coefficients +0x0000..+0x3FFF, history +0x4000 (2 x (0x2000+0x40)).
- Kernel c02936b4 (hand-written, SPLOOP) [V]: reads ctx[63] (`LDW *+B11[63]`), runs EQ stages, then
  - coeff[24] == 0: one direct FIR, 2,048 taps, coefficients = block 0, via c02935c0 (mono);
  - coeff[24] != 0: two direct FIRs of 1,024 taps, coefficients ctx[63]+0x1000 and +0x3000 (= the last half, i.e. the
    first 1,024 taps, of each time-reversed 2,048 block), history stride 0x2040, via c0293638 (stereo).
  c02935c0/c0293638: memmove the history by 64 B (16 samples) with ctx[43] (moves 0x2000 / 0x1000 B every block),
  append 16 new samples, then call the FIR core c0292ca0(hist, coef, ntaps, 16). Direct time-domain FIR, no FFT or
  partitioning; inner loop c0292e60..c0292f30 does about 2 MPYSP + 2 ADDSP per cycle.
- DSP load [V]: the effect-list builder (c01c63a4) registers every present IR id with category 27, flag 1 and load
  83.0 (0x42A60000 into 0xC0199A80[]). Chain budget on the MS-80IR+ is 314.0 (constant at c01c03b8, c01c64b8,
  c01d3f48; 60B: 270.0).
- "IR replaces the cabinet" [V code, I meaning]. Chain rebuild c01f08cc (60B: FUN_c01f89d4) loops over 3 slots
  (60B: 6). For an amp slot (class flag bit 7, c01c6bc8; 60B FUN_c01cd444) it calls c01f0814, then loads the amp's
  "<name>.ZIR" into ctx[63] (c01cec74, 60B FUN_c01dbbe4) only if no active IR effect is in the chain (c01cb918:
  any slot with category 27 that passes c01cb860). It then calls every effect's descriptor +0x10 handler
  (c01f0888, 60B FUN_c01f8990) with flag = 0 when an IR is present, 2 when not (c01cb970). On the 60B the same
  handler gets 1 (OUTPUT = AMP) or 2 (LINE) from FUN_c01d5c94, so 2 = "cabinet on" in both builds and the
  MS-80IR+ amp ZD2s presumably switch their cabinet off on 0 [I]. The cab buffer is the same global ctx[63]
  (fallback: zero 0x1800 floats, 1.0 at the end of each 4 KB block = 6 x 1,024 taps [V]; real MS-80IR+ cab files
  not available [?]), so only one IR/cab buffer exists per patch; an explicit one-IR limit was not found [?].

## 4. What the MS-60B+ lacks, and cost

Already present in 60B: WAV upload/convert (64 21, 64 27, slot 0, 8 KB mono IR000.ZIR), the file-load routine
c01dd048 (reads exactly the 0x2000 B that the MS-80IR+ mono path uses: block 0), category 0x1B icon IR.ZIC.
Missing [V by absence of the strings/tables/code in main_img.bin, I for the integration steps]:
1. The built-in IR effect: entry (c0219ac0), 6-record parameter table (0xC0263830) with handlers c01fe36c,
   c01fea48, c01fe5c8, c01fe52c, c01fe6e8, c01fe7d8, c01fe908, c01fe434, display helpers c0219820/c0219958,
   default coefficients (0xC025D35C, 100 B), kernel c02936b4 plus FIR core c0292ca0 and wrappers
   c02935c0/c0293638 (about 4 KB code in total [I]).
2. A buffer and its pointer: >= 8 KB coefficients + 8.3 KB history (mono) in SDRAM, published as ctx[63]
   (60B ctx[63] is the 0 end marker; whether anything depends on it [?]). The 60B per-slot inst[5] buffer is
   12,304 B, too small for coefficients + history.
3. Loader hook: map ids 0x1B000010.. to the built-in entry in FUN_c01cb9cc, and an id table like C024B628.
4. Effect list: register present IRs with category 0x1B and DSP load 83 (60B list builder has no such loop).
5. Calling the loader: 60B c01dd048 has no caller; the MS-80IR+ calls it from the effect's `_init`.
6. Cabinet bypass: in FUN_c01f89d4 pass flag 1 ("cab off", as for OUTPUT = AMP) to the amp's +0x10 handler when an
   IR effect is active (60B cab buffers are per slot, so no buffer conflict).
7. Optional: 80 slots / stereo files / 20-char names / INFBKUP.BIN / 64 4A delete (MS-80IR+ storage code
   c01cf1e8..c01cf638), larger DUMMY.WAV.

Cycle estimate (direct 2,048-tap FIR, 16-sample blocks) [I]:
- MACs per block 2,048 x 16 = 32,768 (mono or stereo 2 x 1,024 alike); at ~2 MAC/cycle about 16,400 cycles, plus
  the 8 KB history memmove (~1-2k cycles) and EQ: about 18-19k cycles per block, about 1,150-1,200 cycles/sample.
- Available per sample: 60B 372 MHz / 44.1 kHz = 8,435 cycles; MS-80IR+ 456 MHz = 10,340.
  Ideal share: about 14 % on the 60B vs 11 % on the MS-80IR+.
- Zoom's own rating: 83 load units. Budget/clock gives ~31 cycles/sample per unit on the 60B (270 / 372 MHz) and ~33
  on the MS-80IR+ (314 / 456 MHz), so 83 units is about 2,600-2,700 cycles/sample (cache misses on SDRAM data
  included [I]), i.e. 31 % of the 60B budget vs 26 % on the MS-80IR+.
- Conclusion: not too expensive. IR (83) + the heaviest 60B amp (SUN CB 142.0) = 225 <= 270, leaving about 45
  units for other effects; bass amps would also still run their own 3 x 512 cab unless bypassed (item 6).

## Summary

| Question | MS-80IR+ answer | Tag |
|---|---|---|
| IR1..IR80.ZD2 | virtual effect ids 0x1B000010+n (table C024B628), mapped to built-in entry c0219ac0; no file | V |
| IR-Empty | fallback list name for an IR id without a name | V |
| Storage | IR000..IR079.ZIR, raw 2 x 2,048 float32 (L, R), time-reversed, 16 KB; IR_INFO.BIN + INFBKUP.BIN 1,744 B (bitmap + 80 x 21-B names) | V |
| Import | 64 21 (delete DUMMY.WAV) -> upload SOURCE.WAV -> 64 27 slot(0..79) name(20); 64 4A deletes | V (upload step I) |
| WAV | PCM 16/24/32 or float 32, 1-2 ch, 44.1-192 kHz, <= 160 KB, converted on the pedal | V |
| Resampling | 2x/4x decimation with 5th-order IIR, 48 -> 44.1 kHz linear interpolation, no normalisation, 2,048 taps, 128-tap fade if longer | V |
| Playback | built-in MAIN effect (OnOff, IR, LO, HI, BAL, VOL), kernel c02936b4, direct FIR c0292ca0: mono 2,048 taps or stereo 2 x 1,024 (mode from GPIO 88 at init) | V (GPIO meaning ?) |
| Buffer | ctx[63] = 0xC0284400, shared with the amp cab; loader c01fe5c8 -> c01d0470 (60B c01dd048 counterpart) from `_init` | V |
| Cab bypass | cab .ZIR not loaded and amp +0x10 handler gets 0 instead of 2 when an IR is in the chain | V / I |
| DSP load | 83.0 of 314 (MS-80IR+); ~31 % of the 60B's 270 | V / I |
| 60B gaps | IR effect code + params, ctx[63] buffer, loader id hook, list registration, loader call, cab-bypass flag | V absence / I |
| Clock | ~1,200 (ideal) to ~2,700 (rated) cycles/sample of 8,435 on the 60B: fits | I |
